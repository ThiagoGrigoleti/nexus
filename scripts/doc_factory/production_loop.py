"""Phase 5: Idempotent, SQLite-checkpointed Autonomous Production Loop (1 episode/run, zero budget, no auto-publish)."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .pipeline import (
    DRIVE_BASE,
    build_assets,
    build_audio,
    build_sheet,
    compile_metadata,
    load_blueprint,
    render_video,
    run_qa,
    sha256_file,
    sync_to_drive,
)

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data/doc_factory_ops.sqlite3"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_ops_db(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS factory_locks (
            lock_name TEXT PRIMARY KEY,
            owner_run_id TEXT NOT NULL,
            acquired_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS factory_runs (
            run_id TEXT PRIMARY KEY,
            episode_num TEXT NOT NULL,
            project_id TEXT NOT NULL,
            blueprint_sha256 TEXT NOT NULL,
            state TEXT NOT NULL,
            checkpoint TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            cost_usd REAL NOT NULL DEFAULT 0.0,
            cancel_requested INTEGER NOT NULL DEFAULT 0,
            blocker TEXT,
            started_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS episode_registry (
            episode_num TEXT PRIMARY KEY,
            project_id TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            duration_seconds INTEGER NOT NULL,
            gate_state TEXT NOT NULL,
            lufs REAL,
            asr_similarity REAL,
            mp4_sha256 TEXT,
            drive_path TEXT,
            publication_authorized INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    return conn


def acquire_lock(conn: sqlite3.Connection, run_id: str, lock_name: str = "production_loop") -> bool:
    try:
        conn.execute(
            "INSERT INTO factory_locks(lock_name, owner_run_id, acquired_at) VALUES (?, ?, ?)",
            (lock_name, run_id, _now()),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def release_lock(conn: sqlite3.Connection, run_id: str, lock_name: str = "production_loop") -> None:
    conn.execute("DELETE FROM factory_locks WHERE lock_name = ? AND owner_run_id = ?", (lock_name, run_id))
    conn.commit()


def request_cancel(db_path: Path, run_id: str) -> None:
    conn = init_ops_db(db_path)
    try:
        conn.execute("UPDATE factory_runs SET cancel_requested = 1, updated_at = ? WHERE run_id = ?", (_now(), run_id))
        conn.commit()
    finally:
        conn.close()


def _load_checkpoint_file(ep_dir: Path) -> dict[str, Any]:
    cp = ep_dir / ".factory-checkpoint.json"
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))
    return {"blueprint_sha256": None, "completed_stages": []}


def _save_checkpoint_file(ep_dir: Path, bp_sha: str, completed: list[str]) -> None:
    (ep_dir / ".factory-checkpoint.json").write_text(
        json.dumps({"blueprint_sha256": bp_sha, "completed_stages": completed, "updated_at": _now()}, indent=2),
        encoding="utf-8",
    )


def run_production_loop(
    blueprint_path: Path,
    *,
    db_path: Path = DEFAULT_DB,
    drive_base: Path = DRIVE_BASE,
    visual_note: str = "Pre-render contact sheet and thumbnail visually inspected.",
    max_retries: int = 2,
    stage_overrides: dict[str, Callable] | None = None,
) -> dict[str, Any]:
    """Execute one episode through checkpointed, idempotent, lock-protected stages."""
    bp = load_blueprint(blueprint_path)
    ep_dir = blueprint_path.resolve().parent
    bp_sha = sha256_file(blueprint_path)
    run_id = f"run-{bp.episode_num}-{uuid.uuid4().hex[:8]}"

    conn = init_ops_db(db_path)
    if not acquire_lock(conn, run_id):
        conn.close()
        raise RuntimeError("Concurrent production_loop execution blocked by active lock.")

    try:
        cp_state = _load_checkpoint_file(ep_dir)
        completed: list[str] = cp_state["completed_stages"] if cp_state.get("blueprint_sha256") == bp_sha else []

        conn.execute(
            """INSERT INTO factory_runs(run_id, episode_num, project_id, blueprint_sha256, state, checkpoint, attempts, cost_usd, started_at, updated_at)
               VALUES (?, ?, ?, ?, 'RUNNING', ?, 0, 0.0, ?, ?)""",
            (run_id, bp.episode_num, bp.project_id, bp_sha, ",".join(completed) or "init", _now(), _now()),
        )
        conn.commit()

        overrides = stage_overrides or {}
        stage_defs: list[tuple[str, Path, Callable]] = [
            ("metadata", ep_dir / "manifest.json", overrides.get("metadata", lambda: compile_metadata(bp, ep_dir))),
            ("assets", ep_dir / "thumbnail.png", overrides.get("assets", lambda: build_assets(bp, ep_dir))),
            ("audio", ep_dir / "mix.wav", overrides.get("audio", lambda: build_audio(bp, ep_dir))),
            ("sheet", ep_dir / "contact-sheet.png", overrides.get("sheet", lambda: build_sheet(bp, ep_dir))),
            ("render", ep_dir / "final.mp4", overrides.get("render", lambda: render_video(bp, ep_dir))),
            ("qa", ep_dir / "qa.json", overrides.get("qa", lambda: run_qa(bp, ep_dir, visual_note))),
            ("sync", drive_base / f"episode-{bp.episode_num}" / "final.mp4", overrides.get("sync", lambda: sync_to_drive(bp, ep_dir, drive_base=drive_base))),
        ]

        skipped: list[str] = []
        executed: list[str] = []

        for stage_name, expected_artifact, fn in stage_defs:
            row = conn.execute("SELECT cancel_requested FROM factory_runs WHERE run_id = ?", (run_id,)).fetchone()
            if row and row["cancel_requested"]:
                conn.execute("UPDATE factory_runs SET state='CANCELLED', updated_at=? WHERE run_id=?", (_now(), run_id))
                conn.commit()
                return {"run_id": run_id, "state": "CANCELLED", "completed": completed, "skipped": skipped}

            if stage_name in completed and expected_artifact.exists():
                skipped.append(stage_name)
                continue

            last_err = None
            for attempt in range(1, max_retries + 1):
                try:
                    conn.execute(
                        "UPDATE factory_runs SET attempts = attempts + 1, checkpoint = ?, updated_at = ? WHERE run_id = ?",
                        (stage_name, _now(), run_id),
                    )
                    conn.commit()
                    fn()
                    completed.append(stage_name)
                    executed.append(stage_name)
                    _save_checkpoint_file(ep_dir, bp_sha, completed)
                    last_err = None
                    break
                except Exception as exc:
                    last_err = str(exc)
            if last_err is not None:
                conn.execute(
                    "UPDATE factory_runs SET state='FAILED', blocker=?, updated_at=? WHERE run_id=?",
                    (f"{stage_name}: {last_err}", _now(), run_id),
                )
                conn.commit()
                raise RuntimeError(f"Stage {stage_name} failed after {max_retries} attempts: {last_err}")

        qa_file = ep_dir / "qa.json"
        qa_data = json.loads(qa_file.read_text(encoding="utf-8")) if qa_file.exists() else {}
        gate_state = qa_data.get("gate_state", "READY_FOR_REVIEW")
        audio_info = qa_data.get("audio", {})
        mp4_hash = qa_data.get("sha256", {}).get("final.mp4")

        conn.execute(
            "UPDATE factory_runs SET state=?, checkpoint='done', updated_at=? WHERE run_id=?",
            (gate_state, _now(), run_id),
        )
        conn.execute(
            """INSERT INTO episode_registry(episode_num, project_id, title, duration_seconds, gate_state, lufs, asr_similarity, mp4_sha256, drive_path, publication_authorized, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
               ON CONFLICT(episode_num) DO UPDATE SET
                 title=excluded.title, duration_seconds=excluded.duration_seconds, gate_state=excluded.gate_state,
                 lufs=excluded.lufs, asr_similarity=excluded.asr_similarity, mp4_sha256=excluded.mp4_sha256,
                 drive_path=excluded.drive_path, publication_authorized=0, updated_at=excluded.updated_at""",
            (
                bp.episode_num,
                bp.project_id,
                bp.title,
                bp.duration,
                gate_state,
                audio_info.get("integrated_lufs"),
                audio_info.get("final_mix_whisper_token_similarity"),
                mp4_hash,
                str(drive_base / f"episode-{bp.episode_num}"),
                _now(),
            ),
        )
        conn.commit()
        return {
            "run_id": run_id,
            "episode_num": bp.episode_num,
            "state": gate_state,
            "cost_usd": 0.0,
            "publication_authorized": False,
            "executed_stages": executed,
            "skipped_stages": skipped,
        }
    finally:
        release_lock(conn, run_id)
        conn.close()
