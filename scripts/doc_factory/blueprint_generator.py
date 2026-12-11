"""Phase 1: Staged Creative Autonomy — local Ollama constrained JSON generation -> deterministic composition -> strict validation."""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .creative_intelligence import analyze_blueprint_editorial
from .quality_gate import check_safe_area_and_clipping
from .schema import EpisodeBlueprint, SoundtrackPreset, SourceItem

CATALOG_PATH = Path(__file__).resolve().parent / "component_catalog.json"

SupportedAutoComponent = Literal[
    "dossier_card",
    "split_compare",
    "flow_diagram",
    "timeline_strip",
    "bar_chart",
    "concentric_diagram",
    "map_panel",
    "evidence_board",
    "checklist_card",
]


class StrictDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FactItem(StrictDraft):
    fact_id: Annotated[str, Field(min_length=2, max_length=24)]
    statement: Annotated[str, Field(min_length=10, max_length=220)]
    source_id: Annotated[str, Field(min_length=2, max_length=48)]


class FactPackInput(StrictDraft):
    episode_num: Annotated[str, Field(pattern=r"^[0-9]{3}$")]
    topic: Annotated[str, Field(min_length=5, max_length=120)]
    scope: Annotated[str, Field(min_length=10, max_length=350)]
    footer_category: Annotated[str, Field(min_length=3, max_length=30)]
    facts: list[FactItem] = Field(min_length=4, max_length=12)
    sources: list[SourceItem] = Field(min_length=2, max_length=8)


class SceneDraft(StrictDraft):
    section_label: Annotated[str, Field(min_length=3, max_length=28)]
    headline: Annotated[str, Field(min_length=3, max_length=28)]
    narration: Annotated[str, Field(min_length=20, max_length=95)]
    bottom_note: Annotated[str, Field(min_length=8, max_length=54)]
    component_kind: SupportedAutoComponent
    card_title: Annotated[str, Field(min_length=4, max_length=42)]
    bullet_1: Annotated[str, Field(min_length=4, max_length=44)]
    bullet_2: Annotated[str, Field(min_length=4, max_length=44)]
    bullet_3: Annotated[str, Field(min_length=4, max_length=44)]
    fact_numbers: list[int] = Field(min_length=1, max_length=3)
    evidence_ids: list[str] = Field(default_factory=list, max_length=3)


class StoryboardDraft(StrictDraft):
    title: Annotated[str, Field(min_length=6, max_length=90)]
    caption_body: Annotated[str, Field(min_length=20, max_length=260)]
    hashtags: list[Annotated[str, Field(pattern=r"^#[A-Za-z0-9]+$")]] = Field(min_length=3, max_length=3)
    soundtrack_preset: SoundtrackPreset
    thumbnail_top: Annotated[str, Field(min_length=3, max_length=18)]
    thumbnail_bottom: Annotated[str, Field(min_length=3, max_length=18)]
    thumbnail_pill: Annotated[str, Field(min_length=6, max_length=34)]
    scenes: list[SceneDraft] = Field(min_length=6, max_length=6)


def _call_ollama_json(
    prompt: str,
    schema: dict[str, Any],
    *,
    model: str = "huihui_ai/qwen3.5-abliterated:4B",
    endpoint: str = "http://127.0.0.1:11440/api/chat",
    timeout: int = 120,
) -> dict[str, Any]:
    body = {
        "model": model,
        "stream": False,
        "think": False,
        "format": schema,
        "options": {"temperature": 0.25, "num_ctx": 4096, "num_predict": 1800},
        "messages": [
            {"role": "system", "content": "You are a factual documentary storyboard generator for Beyond Default. Output valid JSON matching the schema strictly. Use ONLY facts provided in the Fact Pack. Keep each narration sentence concise (12-18 words) in natural US English."},
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data.get("message", {}).get("content", "")
    return {"raw": content, "parsed": json.loads(content), "model": data.get("model", model), "eval_count": data.get("eval_count")}


def _build_sprite_params(scene: SceneDraft) -> tuple[list[int], dict[str, Any]]:
    k = scene.component_kind
    t = _clean_ascii(scene.card_title).upper()[:40]
    b1, b2, b3 = _clean_ascii(scene.bullet_1).upper()[:42], _clean_ascii(scene.bullet_2).upper()[:42], _clean_ascii(scene.bullet_3).upper()[:42]
    if k == "dossier_card":
        return [904, 520], {"tab": scene.section_label.upper()[:16], "headline": t[:30], "box_title": "VERIFIED FIELD NOTES", "lines": [f"1. {b1}", f"2. {b2}", f"3. {b3}"], "footer": scene.bottom_note.upper()[:44]}
    if k == "split_compare":
        return [904, 520], {"orientation": "vertical", "panels": [{"title": t[:36], "dark": True, "lines": [b1, b2], "note": "PRIMARY MECHANISM"}, {"title": "PRACTICAL IMPACT", "dark": False, "lines": [b3, scene.bottom_note.upper()[:42]], "note": "EVIDENCE-BASED"}]}
    if k == "flow_diagram":
        return [904, 520], {"header": t, "orientation": "vertical", "steps": [{"badge": "01", "title": b1[:28], "sub": b1, "fill": "warm"}, {"badge": "02", "title": b2[:28], "sub": b2, "fill": "accent"}, {"badge": "03", "title": b3[:28], "sub": b3, "fill": "ink"}]}
    if k == "timeline_strip":
        return [904, 480], {"header": t, "items": [{"year": "PHASE 1", "label": b1[:16]}, {"year": "PHASE 2", "label": b2[:16]}, {"year": "TODAY", "label": b3[:16], "accent": True}], "footer": scene.bottom_note.upper()[:44]}
    if k == "bar_chart":
        return [904, 480], {"header": t, "bars": [{"label": b1[:28], "value": "HIGH", "ratio": 0.92, "accent": True}, {"label": b2[:28], "value": "MED", "ratio": 0.56, "color": "ink"}, {"label": b3[:28], "value": "LOW", "ratio": 0.24, "color": "muted"}], "footer": scene.bottom_note.upper()[:44]}
    if k == "concentric_diagram":
        return [904, 520], {"header": t, "rings": [{"r": 160, "color": "ink"}, {"r": 112, "color": "accent"}, {"r": 62, "color": "paper"}], "center_text": "CORE", "callouts": [{"title": b1[:22], "sub": b1}, {"title": b2[:22], "sub": b2}, {"title": b3[:22], "sub": b3}]}
    if k == "map_panel":
        return [904, 520], {"header": t, "nodes": [{"x": 150, "y": 265, "w": 175, "h": 84, "label": b1[:14], "sub": "ORIGIN", "color": "paper"}, {"x": 452, "y": 265, "w": 195, "h": 84, "label": b2[:14], "sub": "RELAY", "color": "accent"}, {"x": 754, "y": 265, "w": 175, "h": 84, "label": b3[:14], "sub": "TARGET", "color": "ink"}], "edges": [{"from": 0, "to": 1, "color": "accent", "width": 9, "label": "SIGNAL"}, {"from": 1, "to": 2, "color": "paper", "width": 6, "label": "PATH"}], "footer": scene.bottom_note.upper()[:44]}
    if k == "evidence_board":
        return [904, 520], {"header": t, "cards": [{"tag": "FACT 01", "title": b1[:20], "sub": b1}, {"tag": "FACT 02", "title": b2[:20], "sub": b2, "accent": True}, {"tag": "FACT 03", "title": b3[:20], "sub": b3}, {"tag": "NOTE", "title": "VERIFIED", "sub": scene.bottom_note.upper()[:24]}], "footer": "GROUNDED IN CITED SOURCES"}
    # checklist_card
    return [904, 460], {"header": t, "rows": [{"tag": "KEY 1", "title": b1[:30], "sub": b2, "accent": True}, {"tag": "KEY 2", "title": b3[:30], "sub": scene.bottom_note.upper()[:38]}], "footer": "FOLLOW BEYOND DEFAULT FOR THE NEXT FIELD NOTE"}


def _clean_ascii(text: str) -> str:
    return (
        text.replace("\u2011", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .strip()
    )


META_ECHO_PATTERNS = (
    "dossier_card",
    "checklist_card",
    "split_compare",
    "flow_diagram",
    "bar_chart",
    "timeline_strip",
    "evidence_board",
    "map_panel",
    "word hook",
    "in scene ",
    "scene 1",
    "scene 2",
    "scene 3",
    "scene 4",
    "scene 5",
    "scene 6",
    "case-file folder",
    "fact pack",
    "source_id",
    "evidence_id",
)

SNAKE_CASE_RE = re.compile(r"\b[A-Za-z0-9]+_[A-Za-z0-9_]+\b")


def _validate_public_copy(pack: FactPackInput, draft: StoryboardDraft) -> None:
    """Strictly reject source/fact IDs, snake_case, prompt meta-echo, and non-ASCII glyphs in public copy."""
    public_fields: list[tuple[str, str]] = [
        ("title", draft.title),
        ("caption_body", draft.caption_body),
        ("thumbnail_top", draft.thumbnail_top),
        ("thumbnail_bottom", draft.thumbnail_bottom),
        ("thumbnail_pill", draft.thumbnail_pill),
    ]
    for idx, sc in enumerate(draft.scenes, start=1):
        public_fields.extend([
            (f"scene[{idx}].section_label", sc.section_label),
            (f"scene[{idx}].headline", sc.headline),
            (f"scene[{idx}].narration", sc.narration),
            (f"scene[{idx}].bottom_note", sc.bottom_note),
            (f"scene[{idx}].card_title", sc.card_title),
            (f"scene[{idx}].bullet_1", sc.bullet_1),
            (f"scene[{idx}].bullet_2", sc.bullet_2),
            (f"scene[{idx}].bullet_3", sc.bullet_3),
        ])

    forbidden_ids = [s.id for s in pack.sources] + [f.fact_id for f in pack.facts]
    for field_name, raw_val in public_fields:
        val = _clean_ascii(raw_val)
        low = val.lower()
        # 1. No snake_case in public-facing text
        if SNAKE_CASE_RE.search(val):
            raise ValueError(f"snake_case token forbidden in public field {field_name}: '{val}'")
        # 2. No prompt/schema meta-echo
        for pat in META_ECHO_PATTERNS:
            if pat in low:
                raise ValueError(f"Prompt/schema metadata ('{pat}') forbidden in {field_name}: '{val}'")
        # 3. No provenance/source/fact IDs leaked into spoken or displayed text
        for fid in forbidden_ids:
            if re.search(rf"\b{re.escape(fid)}\b", val, flags=re.IGNORECASE):
                raise ValueError(f"Provenance ID '{fid}' leaked into public field {field_name}: '{val}'")
        # 4. Pure printable ASCII after normalization (prevents Consolas/Georgia tofu boxes)
        if any(ord(ch) < 32 or ord(ch) > 126 for ch in val):
            raise ValueError(f"Unsupported non-ASCII character in {field_name}: '{val}'")


def compose_blueprint(pack: FactPackInput, draft: StoryboardDraft) -> EpisodeBlueprint:
    """Deterministically compose a validated EpisodeBlueprint from FactPack + LLM StoryboardDraft."""
    _validate_public_copy(pack, draft)
    valid_ids = {s.id for s in pack.sources} | {f.fact_id for f in pack.facts}
    for idx, sc in enumerate(draft.scenes, start=1):
        # Resolve provenance deterministically from fact_numbers (1-based) or explicit evidence_ids
        resolved: list[str] = []
        for fn in sc.fact_numbers:
            if not (1 <= fn <= len(pack.facts)):
                raise ValueError(f"Scene {idx} cites out-of-range fact_number: {fn}")
            resolved.append(pack.facts[fn - 1].source_id)
        for eid in sc.evidence_ids:
            if eid not in valid_ids:
                raise ValueError(f"Scene {idx} cites unknown evidence_ids: [{eid}]")
            resolved.append(eid)
        if not resolved:
            raise ValueError(f"Scene {idx} has no grounded provenance")
        words = len(re.findall(r"[A-Za-z0-9']+", sc.narration))
        if words > 18:
            raise ValueError(f"Scene {idx} narration too long ({words} words > 18 max for 7.5s Piper slot)")

    sprites: dict[str, Any] = {}
    scenes_out: list[dict[str, Any]] = []
    narration_out: list[dict[str, Any]] = []
    audio_out: list[dict[str, Any]] = []

    slot = 7.5
    for i, sc in enumerate(draft.scenes):
        sp_name = f"scene_{i + 1}_{sc.component_kind}"
        size, params = _build_sprite_params(sc)
        sprites[sp_name] = {"kind": sc.component_kind, "size": size, "params": params}
        start = round(i * slot, 2)
        sp_y = 520 if size[1] >= 500 else 545
        scenes_out.append({
            "start": start,
            "duration": slot,
            "camera": 0.04 if i % 2 == 0 else 0.035,
            "transition": "cut" if i % 2 == 0 else "wipe",
            "elements": [
                {"type": "text", "position": [88, 224], "size": [900, 30], "text": f"0{i + 1}  /  {_clean_ascii(sc.section_label).upper()}", "animation": "rise", "face": "mono", "color": "muted"},
                {"type": "highlight", "position": [88, 382], "size": [700, 40], "color": "accent", "animation": "reveal", "delay": 0.25},
                {"type": "text", "position": [88, 286], "size": [904, 108], "text": _clean_ascii(sc.headline), "animation": "rise", "face": "serif"},
                {"type": "sprite", "position": [88, sp_y], "size": size, "asset": sp_name, "delay": 0.05, "animation": "rise"},
                {"type": "text", "position": [88, sp_y + size[1] + 55], "size": [890, 34], "text": _clean_ascii(sc.bottom_note).upper(), "animation": "rise", "face": "mono", "color": "muted", "delay": 1.3},
            ],
        })
        narration_out.append({"start": round(start + 0.25, 2), "text": _clean_ascii(sc.narration)})
        audio_out.append({"at": start if i > 0 else 0.25, "effect": "swipe" if i % 2 == 1 else "tick"})
        audio_out.append({"at": round(start + 1.1, 2), "effect": "stamp"})

    raw_bp = {
        "schema_version": "1.0",
        "episode_num": pack.episode_num,
        "project_id": f"beyond-default-episode-{pack.episode_num}",
        "title": draft.title,
        "scope": pack.scope,
        "footer": f"FIELD NOTES  /  {pack.footer_category.upper()}",
        "duration": 45,
        "fps": 30,
        "caption_body": draft.caption_body,
        "hashtags": draft.hashtags,
        "sources": [s.model_dump() for s in pack.sources],
        "notes": [
            "Script, storyboard, and component selection autonomously generated via local Ollama constrained JSON.",
            "Deterministically composed and validated by doc_factory.blueprint_generator.",
        ],
        "sprites": sprites,
        "thumbnail": {
            "kicker": f"{pack.episode_num}  /  {pack.footer_category.upper()}",
            "headline_top": _clean_ascii(draft.thumbnail_top),
            "headline_bottom": _clean_ascii(draft.thumbnail_bottom),
            "highlight_width": 700,
            "hero_sprites": [{"asset": f"scene_1_{draft.scenes[0].component_kind}", "position": [88, 635]}],
            "pill_text": _clean_ascii(draft.thumbnail_pill).upper(),
            "seed": int(pack.episode_num) + 100,
        },
        "scenes": scenes_out,
        "narration": narration_out,
        "audio": audio_out,
        "soundtrack": {"preset": draft.soundtrack_preset, "bed_gain": 0.011, "target_lufs": -16.0, "true_peak_db": -1.5},
        "publication_authorized": False,
    }
    bp = EpisodeBlueprint.model_validate(raw_bp)
    safe_issues = check_safe_area_and_clipping(bp)
    if safe_issues:
        raise ValueError(f"Safe-area violation: {safe_issues}")
    ed = analyze_blueprint_editorial(bp)
    if ed["status"] != "PASS":
        raise ValueError(f"Editorial validation rejected: {ed['issues']}")
    return bp


def generate_autonomous_blueprint(
    pack: FactPackInput,
    out_dir: Path,
    *,
    model: str = "huihui_ai/qwen3.5-abliterated:4B",
    endpoint: str = "http://127.0.0.1:11440/api/chat",
    max_attempts: int = 3,
    episodes_root: Path | None = None,
) -> dict[str, Any]:
    """Run local Ollama constrained JSON generation with bounded self-correction and full trace logging."""
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    allowed_kinds = list(SupportedAutoComponent.__args__)
    compact_catalog = {k: catalog["components"][k]["purpose"] for k in allowed_kinds}
    schema = StoryboardDraft.model_json_schema()

    clean_facts_text = "\n".join(f"{i}. {f.statement}" for i, f in enumerate(pack.facts, start=1))
    base_prompt = (
        f"Create a 6-scene Beyond Default vertical documentary storyboard for topic: {pack.topic}\n"
        f"Verified Facts (ONLY use these facts; reference them by integer number in fact_numbers, e.g. [1, 2]):\n"
        f"{clean_facts_text}\n"
        f"Available visual components (choose diverse kinds across the 6 scenes; use at least 4 distinct kinds; end with checklist_card):\n"
        f"{json.dumps(compact_catalog, indent=2)}\n"
        "Rules:\n"
        "- Write natural human-readable English in ALL titles, headlines, thumbnails, bullets, bottom_note, and narration. NEVER use snake_case or underscores.\n"
        "- Leave evidence_ids as an empty list [] and put ONLY integer fact numbers (1..6) in fact_numbers.\n"
        "- NEVER write 'Scene 1', component names, or prompt instructions in any text field.\n"
        "- Each scene narration MUST be 10 to 15 English words (concise, strong hook in opening, Follow Beyond Default CTA at the end).\n"
        "- thumbnail_top and thumbnail_bottom must be short 2-word editorial cover phrases (e.g. 'Why Wi-Fi' / 'hits walls.'), and thumbnail_pill a short 3-4 word phrase.\n"
        "- bottom_note must be a short plain-English takeaway subtitle (4-7 words).\n"
        "- No invented statistics. Hashtags must start with # and have no spaces (3 hashtags).\n"
    )

    attempts: list[dict[str, Any]] = []
    correction = ""
    bp: EpisodeBlueprint | None = None

    for attempt in range(1, max_attempts + 1):
        prompt = base_prompt if not correction else f"{base_prompt}\nCORRECTION FROM PREVIOUS ATTEMPT (fix strictly): {correction}"
        try:
            resp = _call_ollama_json(prompt, schema, model=model, endpoint=endpoint)
            draft = StoryboardDraft.model_validate(resp["parsed"])
            candidate = compose_blueprint(pack, draft)
            if episodes_root:
                ed = analyze_blueprint_editorial(candidate, episodes_root=episodes_root)
                if ed["status"] != "PASS":
                    raise ValueError(f"Deduplication/editorial check failed: {ed['issues']}")
            bp = candidate
            attempts.append({"attempt": attempt, "status": "VALID", "model": resp["model"], "eval_count": resp["eval_count"]})
            break
        except Exception as exc:
            correction = str(exc)
            attempts.append({"attempt": attempt, "status": "REJECTED", "error": correction})

    trace = {
        "episode_num": pack.episode_num,
        "model": model,
        "endpoint": endpoint,
        "autonomous_generation": True,
        "manual_edits": False,
        "status": "GENERATED" if bp else "REJECTED",
        "attempts": attempts,
    }
    (out_dir / "fact-pack.json").write_text(json.dumps(pack.model_dump(), indent=2), encoding="utf-8")
    (out_dir / "generation-trace.json").write_text(json.dumps(trace, indent=2), encoding="utf-8")
    if bp:
        (out_dir / "blueprint.json").write_text(json.dumps(bp.model_dump(exclude_none=True), indent=2), encoding="utf-8")
    return trace
