"""Phase 2: Creative Intelligence — Trend selection, deduplication, fact-pack validation, repetition detection, and local gateway hook."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .schema import EpisodeBlueprint


def _norm_words(text: str) -> set[str]:
    stop = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "you", "your", "when", "what", "how", "why"}
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in stop}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def load_existing_episode_signatures(episodes_root: Path) -> list[dict[str, Any]]:
    sigs: list[dict[str, Any]] = []
    if not episodes_root.exists():
        return sigs
    for ep in sorted(episodes_root.glob("episode-*")):
        if not ep.is_dir():
            continue
        title = ""
        trend_ref = ""
        src_file = ep / "sources.json"
        bp_file = ep / "blueprint.json"
        if src_file.exists():
            data = json.loads(src_file.read_text(encoding="utf-8"))
            title = str(data.get("title", ""))
            trend_ref = str(data.get("trend_reference", ""))
        elif bp_file.exists():
            data = json.loads(bp_file.read_text(encoding="utf-8"))
            title = str(data.get("title", ""))
        sigs.append({
            "episode": ep.name,
            "title": title,
            "trend_ref": trend_ref,
            "tokens": _norm_words(title),
        })
    return sigs


def select_topic(opportunities_path: Path, episodes_root: Path, threshold: float = 0.45) -> dict[str, Any]:
    """Select highest-signal non-duplicate topic from Trend Radar opportunities without inventing metrics."""
    raw = json.loads(opportunities_path.read_text(encoding="utf-8"))
    existing = load_existing_episode_signatures(episodes_root)
    existing_refs = {e["trend_ref"].split("#")[-1] for e in existing if e["trend_ref"]}

    candidates = []
    skipped = []
    for opp in raw.get("opportunities", []):
        oid = str(opp.get("id", ""))
        hook = str(opp.get("original_hook", ""))
        title = str(opp.get("title", ""))
        opp_tokens = _norm_words(f"{title} {hook} {oid}")

        dup_reason = None
        if oid in existing_refs:
            dup_reason = f"already_referenced:{oid}"
        else:
            for ex in existing:
                sim = _jaccard(opp_tokens, ex["tokens"])
                if sim >= threshold:
                    dup_reason = f"similar_to:{ex['episode']}({sim:.2f})"
                    break

        refs = opp.get("references", [])
        observed_views = [int(r["views"]) for r in refs if isinstance(r.get("views"), int)]
        entry = {
            "id": oid,
            "title": title,
            "original_hook": hook,
            "narrative_mechanism": opp.get("narrative_mechanism", ""),
            "procedural_feasibility": opp.get("procedural_feasibility", ""),
            "reference_count": len(refs),
            "max_observed_views": max(observed_views) if observed_views else None,
            "data_limits": opp.get("data_limits", ""),
        }
        if dup_reason:
            skipped.append({**entry, "skip_reason": dup_reason})
        else:
            candidates.append(entry)

    candidates.sort(key=lambda c: (c["max_observed_views"] or 0, c["reference_count"]), reverse=True)
    return {
        "selected": candidates[0] if candidates else None,
        "candidates": candidates,
        "skipped_duplicates": skipped,
        "existing_episodes_checked": len(existing),
    }


def analyze_blueprint_editorial(bp: EpisodeBlueprint, episodes_root: Path | None = None) -> dict[str, Any]:
    """Deterministic editorial intelligence checks: hook, duration, speech pacing, evidence, visual diversity, dedup."""
    issues: list[str] = []
    warnings: list[str] = []

    # 1. Hook timing (first 2 seconds)
    if not bp.narration or bp.narration[0].start > 1.5:
        issues.append("First narration line starts after 1.5s; hook must land within first 2 seconds.")

    # 2. Speech pacing per slot
    pacing = []
    for idx, line in enumerate(bp.narration):
        next_start = bp.narration[idx + 1].start if idx + 1 < len(bp.narration) else float(bp.duration)
        slot = max(0.5, next_start - line.start)
        words = len(re.findall(r"[A-Za-z0-9']+", line.text))
        wps = round(words / slot, 2)
        pacing.append({"cue": idx + 1, "words": words, "slot_seconds": round(slot, 2), "wps": wps})
        if wps > 3.5:
            issues.append(f"Narration cue {idx + 1} is too dense ({wps} words/s > 3.5 wps).")
        elif wps > 3.1:
            warnings.append(f"Narration cue {idx + 1} is brisk ({wps} words/s).")

    # 3. Visual diversity / repetition detection across scenes
    primary_kinds: list[str] = []
    for sc in bp.scenes:
        kinds = [bp.sprites[el.asset].kind for el in sc.elements if el.type == "sprite" and el.asset in bp.sprites]
        if any(el.type == "footage" for el in sc.elements):
            kinds.append("footage")
        primary_kinds.append(kinds[0] if kinds else "text_only")

    consecutive_repeats = sum(1 for a, b in zip(primary_kinds, primary_kinds[1:]) if a == b)
    unique_ratio = round(len(set(primary_kinds)) / max(1, len(primary_kinds)), 2)
    if consecutive_repeats > 1:
        warnings.append(f"Consecutive scenes reuse the same primary visual kind {consecutive_repeats} times.")
    if unique_ratio < 0.5:
        issues.append(f"Low visual diversity across scenes ({unique_ratio} unique primary kinds).")

    # 4. Evidence presence
    if len(bp.sources) < 2:
        issues.append("At least 2 authoritative sources are required.")

    # 5. Thematic deduplication against existing episodes
    duplicate_matches = []
    if episodes_root and episodes_root.exists():
        my_tokens = _norm_words(bp.title)
        for ex in load_existing_episode_signatures(episodes_root):
            if ex["episode"] == f"episode-{bp.episode_num}":
                continue
            sim = _jaccard(my_tokens, ex["tokens"])
            if sim >= 0.55:
                duplicate_matches.append({"episode": ex["episode"], "title": ex["title"], "similarity": round(sim, 2)})
        if duplicate_matches:
            issues.append(f"Potential thematic duplicate detected: {duplicate_matches}")

    return {
        "status": "PASS" if not issues else "REJECTED",
        "issues": issues,
        "warnings": warnings,
        "pacing": pacing,
        "primary_visual_kinds": primary_kinds,
        "visual_diversity_ratio": unique_ratio,
        "duplicate_matches": duplicate_matches,
    }


def probe_local_gateway(url: str = "http://127.0.0.1:11440/api/tags", timeout: float = 2.0) -> dict[str, Any]:
    """Non-destructive check of homologated local Ollama gateway (zero cost, no remote calls)."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name") for m in payload.get("models", []) if isinstance(m, dict)]
            return {"available": True, "url": url, "models": models, "mode": "local_llm_ready"}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {
            "available": False,
            "url": url,
            "models": [],
            "mode": "manual_declarative_fallback",
            "blocker": f"Local Ollama gateway unreachable ({exc}); preserving manual declarative blueprint input.",
        }
