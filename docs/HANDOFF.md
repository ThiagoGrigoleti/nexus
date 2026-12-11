# NEXUS — Session Handoff

**Data:** 11/12/2026 | **Branch:** `feat/autonomous-factory-sprint` | **Base:** `Operational Stabilization Sprint` | **Custo adicional:** US$ 0

## 1. Arquitetura e Responsabilidades
- **Control Plane & API (`nexus/`, `dashboard/`):** FastAPI + SQLite + Dashboard React/Vite (aba `Fábrica` alimentada por `/api/doc-factory/overview`).
- **Documentary Engine (`scripts/doc_factory/`):**
  - `schema.py`, `components.py`, `renderer.py`: 13 componentes procedurais declarativos (JSON sem execução arbitrária de código), `media_frame` e `footage`, masterização mobile `-16 LUFS`.
  - `creative_intelligence.py`, `blueprint_generator.py`, `component_catalog.json`: seleção/deduplicação via `NEXUS_EXCHANGE/reports/opportunities.json`, geração estruturada via Ollama 8B local com proveniência separada (`fact_numbers`) e validadores negativos.
  - `browser_capture.py`: captura Playwright em perfil isolado (validado no piloto Squoosh).
  - `quality_gate.py`: gate determinístico (`READY_FOR_REVIEW` / `REJECTED`), separado da aprovação humana.
  - `production_loop.py`, `editorial_scheduler.py`, `distribution_loop.py`: execução SQLite idempotente com trava concorrente, retomada sem regenerar artefatos válidos, fila editorial (1/dia, estoque 7) e reconciliação MUSE (`24h`/`72h`/`7d`, métricas ausentes como `null`).
- **Local Visual Intelligence (`scripts/visual_factory/`, `configs/local_visual_infra.json`):**
  - `gpu_worker.py`, `asset_factory.py`: adaptador CUDA local (`D:\nexus-visual-env\venv`) com `segmind/SSD-1B` (Apache 2.0), cache SHA-256, proveniência e fallback OOM.
  - `multimodal_qa.py`: avaliação visual consultiva (`auto_approve: false`) via `qwen2.5vl:3b` (Apache 2.0).
- **Persona Factory (`scripts/persona_factory/`, `configs/persona_factory_local.json`):**
  - `registry.py`: registro SQLite de personas fictícias (`Maya Linwood` / `persona-maya-001`) com sinalização sintética obrigatória.
  - `generate_maya_set.py`, `pilot001_maya.py`, `pilot002_photoreal.py`: geração de identidade visual e pilotos UGC virtuais.

## 2. Matriz de Status Real

| Capacidade | Status | Evidência / Referência |
|---|---|---|
| Documentary Engine (13 componentes + extensão cinematográfica opt-in) | `TESTED` | `scripts/doc_factory/`, `episode-005` a `013`, `quality-sprint-01` (A/B) |
| Narration Engine (Kokoro-82M Apache-2.0 + Chatterbox MIT + fallback Piper) | `TESTED` | `narration_engine.py`, `D:\nexus-tts-env\`, `quality-sprint-01/narration-samples/` |
| Autonomia Editorial Local (Ollama 8B + validadores negativos) | `TESTED` | `blueprint_generator.py`, `episode-012` (100% autônomo) |
| Browser Capture Engine (Playwright isolado) | `TESTED` | `browser_capture.py`, Squoosh `-96.0%` (`episode-010`, `pilot-002`) |
| Quality Intelligence Gate determinístico | `TESTED` | `quality_gate.py`, `test_quality_gate.py` |
| Production Loop + Editorial Scheduler + Distribution Loop (P0/P1 estabilizados) | `TESTED` | `production_loop.py`, `editorial_scheduler.py`, `distribution_loop.py`, `test_operational_stabilization.py` |
| Local Visual Infra & Asset Factory (RTX 4060 Ti + SSD-1B) | `TESTED` | `asset_factory.py`, `episode-013` (`3.43–3.62s/img`, `5.76 GB` VRAM) |
| Persona Registry + Pilots 001 (2D) e 002 (Fotorrealista) | `TESTED` | `persona-factory/pilot-001` (10 arqs), `pilot-002` (13 arqs) |
| QA Multimodal Local (`qwen2.5vl:3b`) | `PARTIAL` | `multimodal_qa.py` roda em `0.3–2.0s`, mas não pegou `snake_case` do ep. 011 |
| Consistência facial fotorrealista multi-ângulo (sem LoRA) | `PARTIAL` | `consistency-review.json`: estilo coerente, deriva facial leve |
| Lip-sync neural local (MuseTalk) no Windows | `BLOCKED` | Exige Python 3.10 + `mmcv`/`mmpose` CUDA compilados; usado warp mandibular |
| Publicação automática / Produção recorrente ativa | `PLANNED` | Mantidos desligados (`publication_authorized: false`, `recurring_enabled: false`) |
| Shop Factory Brasil (`Canto Funcional`, `@cantofuncional.br`, `pt-BR`, v2 corrigido) | `TESTED` | `configs/shop_factory_br.json`, `scripts/shop_factory/`, `shop-factory/launch-001/` |
| Formatos Compartilhados (`F01/F02/F05/F07/F08/F10/F13`) + Carrossel Nativo + Experiment Tracking | `TESTED` | `carousel.py`, `experiments.py`, `creative-experiments/batch-001/` (6/6 `READY_FOR_REVIEW`) |
| Creative Factory e Commerce Factory | `PLANNED` | Ver `docs/ROADMAP.md` |

## 3. Banco Operacional e Contrato Google Drive / MUSE
- **SQLite operacional:** `data/doc_factory.sqlite3` (runs, checkpoints, fila editorial, distribuição/snapshots) e `data/persona_registry.sqlite3` (personas). Não versionados no Git.
- **Exchange (`G:\Meu Drive\NEXUS_EXCHANGE\artifacts\`):**
  - `beyond-default/episode-001` a `episode-013` (13 episódios completos, 9 arquivos cada: `final.mp4`, `contact-sheet.png`, `thumbnail.png`, `script.txt`, `caption.txt`, `sources.json`, `rights.json`, `qa.json`, `publish-handoff.json`).
  - `beyond-default/quality-sprint-01/` (piloto comparativo: `baseline-ep001-reference/`, `version-a-cinematic/`, `version-b-dynamic/`, `narration-samples/`, `COMPARISON_REPORT.md`, `benchmark.json`).
  - `shop-factory/launch-001/` (Canto Funcional v2 corrigido com `asr-transcript.json`, originais preservados em `launch-001-original-casa-em-ordem/`).
  - `creative-experiments/batch-001/` (6 novos criativos `READY_FOR_REVIEW`: 2 carrosséis nativos 6 PNGs + 4 vídeos curtos 18s A/B de hook, `experiment-manifest.json`, `distribution-calendar.md`/`.json`).
  - `reports/operational-stabilization-001/` (`p1-recurring-audit.json`, `p2-stock-inventory-and-muse-handoff.json`, `p3-monetization-first-transaction.json`, `muse-consolidated-handoff-7d.md`).
  - `persona-factory/pilot-001` (10 arquivos) e `pilot-002` (13 arquivos).
- **Contrato MUSE:** `publish-handoff.json` gerado em todo artefato com `publication_authorized: false`. Reconciliação e snapshots `24h`/`72h`/`7d` validados via fixtures isoladas (`test_distribution_loop.py`).

## 4. Decisões Arquiteturais e Justificativas
- **Venv visual isolado em `D:\nexus-visual-env\`:** evita corromper `.venv` do NEXUS e protege `C:\` (apenas ~9 GB livres).
- **`segmind/SSD-1B` (Apache 2.0) em vez de FLUX.1-dev/SDXL-Turbo:** cabe com folga em 8 GB VRAM (`5.76–6.49 GB`), gera em ~3.5–9s e tem licença comercial inequívoca.
- **Pinagem `diffusers==0.32.2` + `transformers==4.49.0` + materialização direta via `safetensors`:** resolve erro de meta-tensor em versões mais novas e evita rate limit HTTP 429 do Hugging Face (`local_files_only=True`).
- **Proveniência separada (`fact_numbers`):** impede o modelo 8B local de verbalizar IDs técnicos no roteiro.
- **QA Multimodal estritamente consultivo (`auto_approve: false`):** benchmark provou que VLM 3B não substitui validadores determinísticos nem aprovação humana.

## 5. Commits Relevantes (`origin/feat/autonomous-factory-sprint`)
- `ac1faf3` / `631b69d`: gerador de blueprints via Ollama local (ep. 011).
- `a2f20ff`: scheduler editorial recorrente e controle de estoque.
- `35d8c77` / `70afa86` / `6b7e4af`: auditoria de licenças/hardware, Persona Registry e `pilot-001`.
- `750fc5a`: proveniência separada + validadores negativos (ep. 012 100% autônomo).
- `f0b4556`: infra CUDA em `D:\`, `SSD-1B` e Asset Factory.
- `982d5ef` / `c92de4c`: set fotorrealista de Maya Linwood e `pilot-002`.
- `88f7507`: QA multimodal local (`qwen2.5vl:3b`) e benchmark de defeitos.
- `58c71f4`: Demonstração integrada (`episode-013`) e atualização de `STATUS.md`.

## 6. Retomada Rápida em Nova Sessão
1. Ler `AGENTS.md`, `STATUS.md` e `docs/ROADMAP.md`.
2. Rodar `git status -s` (confirmar branch `feat/autonomous-factory-sprint` e não tocar arquivos de outros agentes).
3. Rodar a suíte de regressão (`21 passed`) e o smoke FastAPI descritos em `AGENTS.md`.
4. Escolher o próximo marco em `docs/ROADMAP.md`.
