# NEXUS · Fase 3 · 04/12/2026

## Entrega validada

- CreativeDirector, StyleBible por canal, presets Economy/Balanced/Cinematic, roteador de assets com cache por SHA-256, direitos por item, orçamento audiovisual separado e comparação A/B no dashboard. SQLite schema 4 mantém as fases anteriores e suas regressões.
- A/B real de 31,77 s em 1080 × 1920, 30 fps, H.264/AAC. Mesmo roteiro curado, WAVs e tempos de legenda. B insere arquivo NASA Glenn rotulado como outro ensaio e acrescenta mixagem procedural. O dashboard reproduziu ambas e aprovou a versão final em teste. SQLite passou na checagem de integridade, registrou uma publicação mock no banco final e zero ordens premium.
- [Relatório comparativo](docs/phase3-comparison.md) com MP4s, contact sheet e medições. O render final levou 18,47 s em A e 18,58 s em B. A árvore dos processos atingiu 347,1 e 364,3 MiB de RAM. A memória total amostrada no dispositivo foi 1.310 e 1.311 MiB. Zero falhas de render na execução final. Houve revisão e nova renderização para legibilidade do rótulo do acervo.
- 30 testes aprovados, incluindo as 25 regressões da Fase 2. Build React, pip check e validação de configuração Compose aprovados. Aviso conhecido do TestClient/httpx.
- Prova local com Ollama e Qwen 2.5 de 0,5B, CPU, sem cobrança. Scout classificou uma fonte real com ferramenta disparada por objeto estruturado. Writer produziu um rascunho real rejeitado pelo proxy de português. Critic respondeu em JSON e errou a naturalidade do português.
- Prova remota com credencial local, carregada em memória. A rota exclusivamente gratuita confirmou custo de US$ 0. O Scout chamou `inspect_terms` nativamente com Liquid e devolveu classificação estruturada. O Critic com ERNIE rejeitou um rascunho genérico e apontou uma referência sem suporte. O Writer remoto usou fallback nas tentativas realizadas. Evidência em `data/phase3-free-router/nexus.sqlite3`, execução `ae383eb259cb4dfa948e3f6133848a24` e histórico de checkpoints.
- Higgsfield respondeu à consulta de catálogo do plugin. O adaptador REST e a autorização de gasto foram exercitados com fixtures. Nenhuma geração premium ou publicação real foi executada.

## Em aberto

- Avaliação editorial multimodal, comparação perceptiva com TTS neural, mapa animado e homologação dos conectores opcionais Wikimedia, Pexels, ComfyUI e Higgsfield REST em conta real. Faster Whisper continua opcional. A legenda da demo usa alinhamento por roteiro.
- A homologação remota usa modelos gratuitos sob limites do provedor. Qualidade editorial exige revisão de rascunhos e verificação de evidência antes de uso em produção.
- [Comandos, desenho e integração](docs/phase3.md). Dashboard da prova em `http://127.0.0.1:8771/`.

# NEXUS · Autonomous Factory Sprint · 10/12/2026

## Entrega validada (branch `feat/autonomous-factory-sprint`)

- **Documentary Engine (`scripts/doc_factory/`):** 13 componentes procedurais declarativos (incluindo `evidence_board`, `media_frame` e suporte a `footage`), schema JSON estrito sem execução arbitrária de código, trilha com ducking sob voz e masterização mobile `-16 LUFS`.
- **Creative Intelligence (`creative_intelligence.py`):** seleção e deduplicação automática sobre `NEXUS_EXCHANGE/reports/opportunities.json`, verificação de ritmo/hook/diversidade visual e sonda não destrutiva do gateway Ollama local (com fallback declarativo explícito quando offline).
- **Browser Capture Engine (`browser_capture.py`):** captura Playwright em perfil isolado validada no piloto Squoosh (`3,991,720 bytes -> 161,424 bytes`, `-96.0%` em MozJPEG Q=75), exportando `squoosh-capture.mp4` inserido no compositor.
- **Quality Intelligence Gate (`quality_gate.py`):** validação determinística de resolução, FPS, decode integral, frames vazios, área segura, pausas, clipping/LUFS, ASR e direitos (`READY_FOR_REVIEW` / `REJECTED`), separada de aprovação humana (`publication_authorized: false`).
- **Autonomous Production & Distribution Loops (`production_loop.py`, `distribution_loop.py`):** execução SQLite idempotente, trava concorrente, retomada sem regenerar artefatos válidos, fila única por plataforma, reconciliação MUSE e snapshots `24h`/`72h`/`7d` preservando métricas ausentes como `null`.
- **Dashboard Operacional:** endpoint `/api/doc-factory/overview` e aba `Fábrica` integrados ao React/Vite existente (`npm run build` OK).
- **Episódios sincronizados no Drive (002–010):** episódios `005–008` (100% declarativos), `009` (`replace-one-tool`, via loop SQLite) e `010` (`one-tab-tool`, combinando animação editorial + footage real do Squoosh). Custo adicional: US$ 0. Publicação mantida desautorizada.

## Em aberto

- Escuta humana da mixagem final e aprovação explícita do operador antes de qualquer publicação.
- Avaliação multimodal (VLM) não executada por ausência de VLM gratuito local homologado.

# NEXUS · Creative Autonomy & Persona Factory · 10/12/2026

## Entrega validada (branch `feat/autonomous-factory-sprint`)

- **Autonomia Criativa Local (`blueprint_generator.py`, `component_catalog.json`):** Ollama local inicializado em `127.0.0.1:11440` com `OLLAMA_NO_CLOUD=1`. Episódio `011` ("Why airplane mode actually exists.") gerado integralmente via `huihui_ai/qwen3-abliterated:8b` com JSON Schema restrito (zero edições manuais), renderizado, aprovado no QA (`READY_FOR_REVIEW`) e sincronizado no Drive. Limitação real observada do 8B local: tendência a usar `snake_case` em campos de thumbnail e verbalizar IDs de citação na fala (exigindo revisão editorial antes da publicação).
- **Produção Editorial Recorrente (`editorial_scheduler.py`):** fila SQLite deduplicada, meta configurável de 1 episódio/dia e estoque de 7 aprovados, pausa automática com estoque cheio, retomada de jobs interrompidos, trava concorrente e registro de intervenções (`recurring_enabled: false`, `auto_publish: false`).
- **Persona Factory — Pesquisa, Registry e Pilot (`docs/PERSONA_FACTORY_RESEARCH.md`, `configs/persona_factory_local.json`, `scripts/persona_factory/`):** auditoria comercial para RTX 4060 Ti 8GB (bloqueando InsightFace/FLUX.1-dev/Wav2Lip; homologando SDXL 1.0 / FLUX.1-schnell + IP-Adapter CLIP + MuseTalk em `D:\`), Persona Registry em SQLite com persona fictícia adulta **Maya Linwood** (`persona-maya-001`) e piloto estilizado 2D (`pilot-001`) com 3 retratos consistentes, lip-sync reativo ao áudio, demo real do Squoosh, QA (`-16.7 LUFS`, ASR `0.882`), direitos e benchmark (`27.77s`, `1461 MiB` VRAM).
- **Inventário real no Drive (`G:\Meu Drive\NEXUS_EXCHANGE\artifacts\`):**
  - `beyond-default/episode-001` a `episode-011` (11 episódios completos, 9 arquivos cada).
  - `persona-factory/pilot-001` (10 arquivos completos).
- **Regressão:** `17 passed` + smoke FastAPI (`episodes=11, runs=5`) + build Vite OK.

## Intervenções / Bloqueios

- Difusão fotorrealista local (PyTorch CUDA + ComfyUI + SDXL/MuseTalk) ainda não instalada (~15 GB necessários em `D:\`; `C:\` tem apenas 9,1 GB livres).
- Escuta humana e aprovação explícita do operador continuam obrigatórias (`publication_authorized: false`).

# NEXUS · Local Visual Intelligence Sprint · 11/12/2026

## Entrega validada (branch `feat/autonomous-factory-sprint`)

- **Polimento da Autonomia Editorial (`blueprint_generator.py`, `test_blueprint_generator.py`):** proveniência separada da narração (`fact_numbers` resolvidos deterministicamente em Python) + validadores negativos bloqueando `snake_case`, IDs vazados, eco de prompt e glifos não-ASCII. **Episódio 012** (*Why Wi-Fi slows down through walls.*) gerado 100% via `huihui_ai/qwen3-abliterated:8b` local (`attempt 1`, `manual_edits: false`), `READY_FOR_REVIEW` e sincronizado no Drive (ep. 011 preservado intacto).
- **Infraestrutura Visual Local & Asset Factory (`configs/local_visual_infra.json`, `scripts/visual_factory/`):** venv isolado em `D:\nexus-visual-env\venv` (`torch 2.6.0+cu124`, `diffusers 0.32.2`, `transformers 4.49.0`) e modelo oficial `segmind/SSD-1B` (**Apache 2.0**, `D:\nexus-visual-env\models\`, zero writes em `C:\`). Benchmark real na RTX 4060 Ti 8GB: load `5.89s`, geração `3.43–3.62s` por imagem 768×512 (`7.78s` warm-up), pico VRAM `5.76 GB / 8 GB`, RAM `1.66 GB`, `oom_cpu_offload: false`. Três objetos originais Beyond Default gerados (`gps_satellite.png`, `atomic_clock.png`, `trilateration_globe.png`).
- **Persona Factory Fotorrealista & Pilot 002 (`scripts/persona_factory/generate_maya_set.py`, `pilot002_photoreal.py`):** 5 contextos fotorrealistas de Maya Linwood (`6.78–9.34s`, pico `6.49 GB` VRAM, zero InsightFace) com auditoria perceptiva em `consistency-review.json`. Teste de lip-sync 6s + UGC virtual 20s (`pilot-002`) com demo real do Squoosh (`-96.0%`), `-16.5 LUFS`, ASR `0.825`, 13 arquivos sincronizados no Drive.
- **QA Multimodal Local (`scripts/visual_factory/multimodal_qa.py`, `test_multimodal_qa.py`):** `qwen2.5vl:3b` (**Apache 2.0**, 3.2 GB em `D:\nexus-visual-env\ollama-models`), estritamente consultivo (`auto_approve: false`). Benchmark em 3 artefatos (`0.30–1.99s`): não detectou `snake_case` conhecido no ep. 011, confirmando empiricamente que validadores determinísticos e revisão humana seguem obrigatórios.
- **Demonstração Integrada — Episódio 013 (*How GPS knows where you are.*):** 42s combinando os 3 assets locais gerados na GPU via `media_frame` + diagramas procedurais Beyond Default (`-16.4 LUFS`, `-1.5 dBFS`, ASR `1.0`, `READY_FOR_REVIEW`, `publication_authorized: false`), sincronizado no Drive.
- **Inventário real no Drive (`G:\Meu Drive\NEXUS_EXCHANGE\artifacts\`):** `beyond-default/episode-001` a `episode-013` (13 episódios, 9 arquivos cada) + `persona-factory/pilot-001` (10 arquivos) e `pilot-002` (13 arquivos).
- **Regressão:** `21 passed in 1.93s` + smoke FastAPI (`episodes=13, runs=7`). Custo adicional: US$ 0.

## Limitações / Bloqueios reais

- **MuseTalk neural (`BLOCKED`):** exige Python 3.10 + `mmcv`/`mmpose` CUDA compilados no Windows; `pilot-002` utilizou animação facial/mandibular reativa ao áudio com limitação documentada em `rights.json`.
- **Consistência facial sem LoRA (`PARTIAL`):** boa coerência de estilo/vestuário nos 5 contextos de Maya Linwood, com deriva facial leve entre ângulos (IP-Adapter/LoRA sintético fica para etapa futura).
- **VLM 3B local (`PARTIAL`):** rápido (~2s), porém insuficiente para substituir validadores determinísticos de tipografia ou revisão humana (`publication_authorized: false`).
- **Handoff de sessão:** consulte [AGENTS.md](AGENTS.md), [docs/HANDOFF.md](docs/HANDOFF.md) e [docs/ROADMAP.md](docs/ROADMAP.md) para retomada completa em nova sessão.

# NEXUS · Creative Quality Sprint 01 · 11/12/2026

## Entrega validada (branch `feat/autonomous-factory-sprint`)

- **Diagnóstico Criativo (Baseline confirmado):** Episódio `001` (*What actually happens when you click a link?*, publicado no TikTok `@beyond.default` em `10/12/2026 19:12 -03`) auditado ao lado do Episódio `013`. Causas mapeadas: estética de slides planos, barra verde `wipe` repetida em 100% dos cortes, zoom achatado sem parallax, Piper `kathleen` monótono, legendas estáticas sem quebra por pontuação e SFX repetitivo.
- **Narration Engine (`scripts/doc_factory/narration_engine.py`, `benchmark_narration.py`):** ambientes isolados em `D:\nexus-tts-env\` (`venv-kokoro` e `venv-chatterbox`, `.venv` e `C:\` preservados). Benchmark real na RTX 4060 Ti 8GB (6 WAVs em `quality-sprint-01/narration-samples/`): **Kokoro-82M (Apache-2.0)** venceu tecnicamente (`3.76–4.59s`, `832–867 MB` VRAM, `1.000` Whisper ASR nas 4 vozes nativas `af_heart`, `am_michael`, `af_bella`, `am_fenrir`, sem clonagem de voz real) frente ao **Chatterbox Turbo 350M (MIT)** (`23.77s`, `3114 MB` VRAM, `0.968` ASR) e ao baseline **Piper** (`0.966` ASR, mantido como fallback automático).
- **Evolução do Renderer Procedural & Áudio (100% opt-in, retrocompatível):** `schema.py`, `procedural_editorial.py`, `primitives.py`, `audio_mix.py`, `pipeline.py` e `component_catalog.json` estendidos com temas (`dark_editorial`, `warm_slate`, `spotlight`, `paper`), `chrome: minimal`, parallax 2.5D por `depth`, pan/focus motivados, easings (`ease_out`, `expo_out`, `back_out`), animações (`pop`, `slide_left/right`, `wipe_x/y`, `zoom_in`, `pulse`, `typewriter`), transições conectadas (`dissolve`, `push_left`, `push_up`, `curtain`, `zoom_through`), legendas cinéticas com destaque ativo por palavra, `media_frame` frameless, trilhas harmônicas (`cinematic_doc`, `kinetic_pulse`), 5 novos SFX (`whoosh`, `thump`, `shutter`, `chime`, `riser`) e brickwall `alimiter` para true-peak mobile. Padrão global mantido intacto até avaliação do operador.
- **Piloto Comparativo (`NEXUS_EXCHANGE/artifacts/beyond-default/quality-sprint-01/`):**
  - `baseline-ep001-reference/`: referência intacta do Ep. 001 (original não sobrescrito).
  - `version-a-cinematic/`: 43s, 6 atos, Kokoro `am_michael`, 3 placas SSD-1B frameless, `-16.4 LUFS`, `-2.3 dBFS`, ASR `0.978`, `READY_FOR_REVIEW`.
  - `version-b-dynamic/`: 39s, 8 cenas rápidas, Kokoro `af_heart`, retenção cinética, `-16.6 LUFS`, `-1.4 dBFS`, ASR `0.988`, `READY_FOR_REVIEW`.
  - `narration-samples/` + `COMPARISON_REPORT.md` + `benchmark.json`.
- **Regressão:** `25 passed` + smoke FastAPI OK. Custo adicional: US$ 0. `publication_authorized: false`.

## Em aberto / Fronteira perceptiva

- Escuta humana obrigatória pelo operador das 6 amostras WAV e das mixagens finais das versões A e B antes de ativar Kokoro/direção cinematográfica como padrão global ou autorizar publicação.

# NEXUS · Shop Factory Launch 01 · 11/12/2026

## Entrega validada (branch `feat/autonomous-factory-sprint`)

- **Inteligência Comercial (`soldtrack.io`, coleta pública de 11/12/2026 06h BRT):** 12 candidatos reais de Casa no TikTok Shop Brasil exportados em `commercial-research.json`/`.md`, separando explicitamente crescimento mensal (`1–11/12/2026`: 904 produtos ativos, +384,8 mil un., preço típico `R$ 25,67`, 56% até `R$ 20`) de vendas acumuladas. Campos não públicos (`commission_pct`, `sample_available`, SKUs não explícitos e URLs de criadores) mantidos estritamente como `null`.
- **Nova Marca Independente (`configs/shop_factory_br.json`):** **Casa em Ordem** (`@casaemordem.br`, provisório, `account_created: false`, `publication_authorized: false`), mercado `BR`/`pt-BR`, paleta própria (linho `#f5f0e6`, grafite `#1e2421`, terracota `#d96b38`), foto de perfil original SSD-1B, bio, estratégia orgânica pré-elegibilidade e monetização pós-elegibilidade. Beyond Default preservada intacta.
- **Voz `pt-BR` homologada:** **Kokoro-82M** (`hexgrad/Kokoro-82M`, **Apache-2.0**, `lang_code="p"`, vozes nativas `pf_dora` e `pm_alex`, sem clonagem de voz real e bloqueio contra fallback em inglês). Amostras WAV salvas em `launch-001/narration-ptbr-samples/`.
- **Infraestrutura Comercial Mínima (`scripts/shop_factory/store.py`):** SQLite `data/shop_factory.sqlite3` com 6 tabelas (`shop_profiles=1`, `shop_products=12`, `shop_offers=12`, `shop_creatives=3`, `shop_metrics=0`, `shop_commissions=0`), zero integrações fictícias.
- **3 Vídeos Verticais Originais `pt-BR` (`NEXUS_EXCHANGE/artifacts/shop-factory/launch-001/`):**
  - **Vídeo A (`video-a-organizacao-cozinha/`, 26s, `pf_dora`):** `-17.6 LUFS`, `-3.3 dBFS`, ASR `0.928`, `READY_FOR_REVIEW`.
  - **Vídeo B (`video-b-apto-pequeno/`, 28s, `pm_alex`):** `-17.1 LUFS`, `-3.3 dBFS`, ASR `0.835`, `READY_FOR_REVIEW`.
  - **Vídeo C (`video-c-categoria-potes/`, 26s, `pf_dora`):** `-17.6 LUFS`, `-3.3 dBFS`, ASR `0.817`, `READY_FOR_REVIEW`.
  - Pacote completo com contact sheets, thumbnails, roteiros, legendas, QA, direitos, handoffs MUSE (`publication_authorized: false`) e calendário editorial de 7 dias.
- **Regressão:** `28 passed` + smoke FastAPI OK. Custo adicional: US$ 0.

## Em aberto / Fronteira perceptiva

- Escuta humana das amostras WAV `pt-BR` e dos 3 MP4s, criação manual da conta pelo operador e aprovação explícita antes de qualquer publicação ou afiliação.

# NEXUS · Organic Creative Experimentation Sprint · 11/12/2026

## Entrega validada (branch `feat/autonomous-factory-sprint`)

- **Fase 1 — Correções Muse & Rename (`Casa em Ordem` -> `Canto Funcional`, `@cantofuncional.br`):** originais preservados em `NEXUS_EXCHANGE/artifacts/shop-factory/launch-001-original-casa-em-ordem/`. `configs/shop_factory_br.json`, `brand-strategy.md`, `bio.txt` e os 3 vídeos (`launch-001`) corrigidos e re-renderizados com novos hashes + `asr-transcript.json` segmentado:
  - Vídeo A (`0.927` ASR, `-17.4 LUFS`): removida quantificação não medida ("metade"), citação `CONCEITO-ERGONOMIA` corrigida, cue 3 desacelerada, marca/hashtag atualizadas.
  - Vídeo B (`0.859` ASR, `-17.1 LUFS`): "alonga a parede visualmente", jargão "altura visual" removido, cue 5 desacelerada.
  - Vídeo C (`0.821` ASR, `-17.6 LUFS`): deixa final regravada ("siga o Canto Funcional"), sub-linhas reescritas como critérios genéricos de compra, arte `art_potes_hermeticos.png` regenerada (potes vazios de vidro transparente). Todos `READY_FOR_REVIEW`.
- **Fase 2 — Formatos Simples Compartilhados (`carousel.py`, `schema.py`, `procedural_editorial.py`, `docs/CREATIVE_FORMATS_BACKLOG.md`):** suporte declarativo unificado para `F01`, `F02`, `F05`, `F07` (silencioso `narration=[]`), `F08`, `F10`, `F13`, vídeos `10–30s` e carrosséis nativos de 5–6 PNGs (`~3s`/carrossel). Backlog completo dos 20 formatos documentado.
- **Fase 3 & 4 — Primeiro Lote Experimental & Tracking SQLite (`experiments.py`, `build_experiment_batch_001.py`, `NEXUS_EXCHANGE/artifacts/creative-experiments/batch-001/`):**
  - 6 criativos `READY_FOR_REVIEW` registrados em `data/doc_factory.sqlite3` (`creative_experiments` + `experiment_metrics` com `causal_claim_allowed=0` e `null` para dados indisponíveis):
    - Beyond Default: `bd-exp01-f10-tools-carousel` (`F10`, 6 PNGs, `2.96s`), `bd-exp02a-f02-squoosh-hook-a` (`F05`, captura real Squoosh, `ASR 0.877`), `bd-exp02b-f02-squoosh-hook-b` (`F08`, mesmo corpo/captura, hook variado, `ASR 0.932`).
    - Canto Funcional: `cf-exp03-f01-geladeira-carousel` (`F01`, 6 PNGs, `3.15s`), `cf-exp04a-f13-cabos-hook-a` (`F13`, `ASR 0.861`), `cf-exp04b-f13-cabos-hook-b` (`F13`, mesmo corpo, hook variado, `ASR 0.853`).
  - Calendário de distribuição (`distribution-calendar.md`/`.json`) combinando `batch-001` e estoque existente com espaçamento de 48h entre variantes A/B (`publication_authorized: false`).
- **Regressão:** `31 passed` + smoke FastAPI OK. Custo adicional: US$ 0.

## Em aberto / Fronteira perceptiva

- Escuta humana obrigatória pelo operador antes de qualquer publicação (`publication_authorized: false`); nenhum dado orgânico real coletado ainda (`experiment_metrics` permanece vazio até publicação autorizada).

# NEXUS · Operational Stabilization Sprint · 11/12/2026

## Entrega validada (branch `feat/autonomous-factory-sprint`, pós-auditoria Codex `codex-operational-audit-001.md`)

- **P0 — Reconciliação de Publicações (`scripts/doc_factory/distribution_loop.py`):** exige `publication_authorized=1`, `authorized_by`, `account_handle`, correspondência estrita de `sha256` e `external_post_id` verificável para `CONFIRMED`; diferencia `SCHEDULED`, `REPORTED` e `CONFIRMED`; aplica transições monotônicas (rejeita regressão pós-confirmação) e deduplicação via tabela `distribution_events`.
- **P0 — Retomada de Produção & Integridade (`scripts/doc_factory/production_loop.py`, `pipeline.py`):** checkpoint atômico com `stage_hashes` (revalida tamanho > 0, hash por estágio e `ffprobe` no `render`; nunca pula `render`/`qa`/`sync` com MP4 zerado ou corrompido), QA *fail-closed* (`{}` retorna `REJECTED`), trava com lease/expiração (`expires_at`), timeouts explícitos em subprocessos FFmpeg/render e `sync_to_drive` via staging atômico.
- **P1 — Autonomia Operacional & Auditoria (`scripts/doc_factory/editorial_scheduler.py`, `operational_stabilization_audit.py`):** `recurring_enabled` efetivamente bloqueia ticks recorrentes quando falso (`RECURRING_DISABLED`), claim transacional (`BEGIN IMMEDIATE` + `claimed_by`) evita dupla execução e `recover_stale_claims()` recupera falhas/reinicializações. Evidência controlada e inventário real (n8n `5678` e API `8765` offline; 0 execuções em Poll Muse/Office Report) salvos em `NEXUS_EXCHANGE/reports/operational-stabilization-001/p1-recurring-audit.json`.
- **P2 — Inventário de Estoque & Handoff Consolidado (`p2-stock-inventory-and-muse-handoff.json`, `muse-consolidated-handoff-7d.md`):** 24 ativos classificados (`PUBLISHED_CONFIRMED=1`, `SCHEDULED=3`, `READY_FOR_REVIEW=19`, `AWAITING_CORRECTION=1`, `APPROVED=0`), suficientes para >7 dias em Beyond Default e Canto Funcional sem produzir novos vídeos (`publication_authorized: false`).
- **P3 — Primeira Transação Rastreável (`p3-monetization-first-transaction.json`):** `BLOCKED_NO_APPROVED_OFFER` (`approved_offers=0`, `verified_revenue_brl=0.0`). Cadeia verificável e requisitos objetivos para desbloqueio pelo operador/Muse documentados, sem transações simuladas.
- **Regressão:** `34 passed` (inclui `tests/test_operational_stabilization.py` reproduzindo exatamente os defeitos P0/P1 do Codex) + smoke FastAPI OK. Custo adicional: US$ 0.

## Bloqueios Reais em Aberto

- Nenhuma conta comercial ativa para Canto Funcional (`@cantofuncional.br`), YouTube (`@beyonddefaultmedia`) ou Instagram (`@beyond.default`).
- Zero ofertas/programas de afiliação aprovados; nenhuma receita verificada (`R$ 0,00`); publicação automática mantida desligada (`publication_authorized: false`).




