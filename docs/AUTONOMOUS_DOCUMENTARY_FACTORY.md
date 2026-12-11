# NEXUS — Autonomous Documentary Factory

Operational guide for the reusable Beyond Default documentary pipeline (`scripts/doc_factory/` + `scripts/doc_factory_cli.py`).

## Architecture & Stage Boundaries

| Stage | Execution Mode | Tool / Module |
| --- | --- | --- |
| 1. Fact Pack & Source Verification | **LLM + Web Search** | Verified authoritative URLs, zero invented statistics |
| 2. Script & Storyboard Blueprint (`blueprint.json`) | **LLM (authoring)** | Strict JSON validated against `episode_blueprint.schema.json` |
| 3. Metadata & Manifest Compilation | **Deterministic** | `doc_factory.pipeline.compile_metadata` → `manifest.json`, `script.txt`, `caption.txt`, `sources.json`, `rights.json` |
| 4. Procedural Assets & Thumbnail | **Deterministic** | `doc_factory.primitives` (12 reusable editorial components, no custom Python per episode) |
| 5. Voice, Captions & Mobile Mastering | **Deterministic** | `scripts/procedural_editorial.py audio` (Piper + Faster Whisper) + `doc_factory.audio_mix` (voice-ducked bed, 85Hz HPF, 3kHz presence, `-16 LUFS` mobile loudnorm) |
| 6. Contact Sheet & Visual Review | **Deterministic + Perceptual** | `procedural_editorial.py sheet` → inspect `contact-sheet.png` and `thumbnail.png` |
| 7. Render, Technical/ASR QA & Drive Sync | **Deterministic** | `procedural_editorial.py render` → `qa.json` (ffprobe, full decode, ebur128, Faster Whisper final-mix similarity, SHA-256) → `muse-publication-brief.json` (`publication_authorized: false`) → verified copy to `G:\Meu Drive\NEXUS_EXCHANGE\artifacts\beyond-default\episode-XXX\` |

## Preserved Components
- `scripts/procedural_editorial.py` (unmodified core compositor)
- Episodes `001`–`004`, MUSE contracts, Trend Radar, Monid, Gateway, operational database.

## Reusable Component Catalog (`sprites.*.kind`)
`dossier_card`, `split_compare`, `flow_diagram`, `grid_matrix`, `concentric_diagram`, `timeline_strip`, `bar_chart`, `torn_cutout`, `tech_device` (`floppy`, `shield`, `stamp`, `camera_lens`), `map_panel`, `checklist_card`, `evidence_board`, `media_frame` (safe relative local media only), plus `footage` (`.mp4`/`.mov` relative clips).

## Additional Factory Modules
- `scripts/doc_factory/creative_intelligence.py`: Trend Radar topic selection, deduplication, pacing/diversity checks, and local Ollama gateway probe.
- `scripts/doc_factory/browser_capture.py`: Isolated Playwright browser capture engine + verified Squoosh compression pilot.
- `scripts/doc_factory/quality_gate.py`: Deterministic Quality Intelligence Gate (`READY_FOR_REVIEW` / `REJECTED`), separated from multimodal and human approval.
- `scripts/doc_factory/production_loop.py`: SQLite-checkpointed, lock-protected, idempotent 1-episode production loop (`data/doc_factory_ops.sqlite3`).
- `scripts/doc_factory/distribution_loop.py`: Unique per-platform MUSE distribution queue, explicit operator authorization, result reconciliation, and `24h`/`72h`/`7d` performance snapshots.
- Dashboard integration: `GET /api/doc-factory/overview` + `Fábrica` tab in `dashboard/src/doc_factory.tsx`.

## CLI Usage

```powershell
# Export JSON schema
python scripts/doc_factory_cli.py schema > scripts/doc_factory/episode_blueprint.schema.json

# Validate blueprint
python scripts/doc_factory_cli.py validate data/beyond-default/episode-005/blueprint.json

# Prepare assets, mobile-mastered audio, thumbnail, and contact sheet (for visual inspection)
python scripts/doc_factory_cli.py prepare data/beyond-default/episode-005/blueprint.json

# After visual inspection: render, run QA, and sync to Google Drive
python scripts/doc_factory_cli.py render data/beyond-default/episode-005/blueprint.json
python scripts/doc_factory_cli.py qa data/beyond-default/episode-005/blueprint.json --visual-note "Inspected 12 frames and thumbnail."
python scripts/doc_factory_cli.py sync data/beyond-default/episode-005/blueprint.json
```

## Security & Governance
- Blueprints are strictly validated by Pydantic (`extra="forbid"`). No arbitrary code execution is possible.
- `publication_authorized` is locked to `false` in schema, `rights.json`, `qa.json`, and `muse-publication-brief.json`.
