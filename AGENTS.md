# AGENTS.md — Instruções Operacionais do NEXUS

Guia conciso para agentes iniciarem uma nova sessão sem depender do histórico anterior.

## 1. Repositório, Branch e Exchange
- **Workspace:** `D:\Projetos\nocturne\nexus`
- **Branch ativa:** `feat/autonomous-factory-sprint` (nunca fazer force push nem merge automático na `main`)
- **Remote:** `origin` (`https://github.com/ThiagoGrigoleti/nexus.git`)
- **Exchange (Google Drive):** `G:\Meu Drive\NEXUS_EXCHANGE`
- **Atenção:** Preservar alterações pré-existentes de outros agentes (ex.: `.gitignore`, `dashboard/src/main.tsx`, `nexus/api.py`) — nunca usar `git add -A` indiscriminadamente.

## 2. Ambientes Python (NÃO misturar nem corromper)
1. **Python do sistema (`C:\Python313\python.exe`):** Pillow, NumPy, Pydantic, Pytest, Playwright. Usado por `scripts/doc_factory/`, `scripts/persona_factory/`, `scripts/visual_factory/` e `pytest`.
2. **NEXUS Core (`.venv\Scripts\python.exe`):** FastAPI, Piper TTS, Faster Whisper, pacote `nexus`. Não possui Pillow nem PyTorch.
3. **Visual Local Isolado (`D:\nexus-visual-env\venv\Scripts\python.exe`):** `torch 2.6.0+cu124`, `diffusers 0.32.2`, `transformers 4.49.0`, `huggingface-hub 0.29.3`, `safetensors`, `psutil`. Todos os modelos e caches ficam estritamente em `D:\nexus-visual-env\` (`C:\` tem espaço limitado ~9 GB).

## 3. Modelos & Serviços Locais
- **Difusão (Imagem):** `segmind/SSD-1B` (**Apache 2.0**) em `D:\nexus-visual-env\models\SSD-1B.safetensors` + `SSD-1B-config` (`local_files_only=True`).
- **LLM local (Texto/Blueprints):** Ollama (`huihui_ai/qwen3-abliterated:8b`), sempre com `OLLAMA_NO_CLOUD=1` em porta local (`127.0.0.1:11440`).
- **VLM local (QA consultivo):** `qwen2.5vl:3b` (**Apache 2.0**) em `D:\nexus-visual-env\ollama-models` (iniciar Ollama apontando `OLLAMA_MODELS=D:\nexus-visual-env\ollama-models` quando necessário).

## 4. Comandos Essenciais
```powershell
# Regressão completa (sempre passar --basetemp no Windows)
Set-Location "D:\Projetos\nocturne\nexus"
python -m pytest tests/test_doc_factory.py tests/test_creative_intelligence.py tests/test_browser_capture.py tests/test_quality_gate.py tests/test_production_loop.py tests/test_distribution_loop.py tests/test_blueprint_generator.py tests/test_editorial_scheduler.py tests/test_persona_registry.py tests/test_asset_factory.py tests/test_multimodal_qa.py --basetemp=".pytest_cache/doc-factory-tmp" -q

# Smoke FastAPI
& ".\.venv\Scripts\python.exe" -c "from fastapi.testclient import TestClient; from nexus.api import create_api; c = TestClient(create_api(), base_url='http://127.0.0.1'); r = c.get('/api/doc-factory/overview'); assert r.status_code == 200; print(r.json().keys())"
```

## 5. Regras Inegociáveis
- **Orçamento adicional: US$ 0.** Sem APIs pagas, sem novas contas, sem serviços públicos.
- **Publicação desautorizada:** Manter `publication_authorized: false` e `auto_publish: false` até autorização explícita do operador. Nunca testar contra o X real.
- **Licenciamento comercial estrito:** Nunca presumir uso comercial por licença de código; bloquear InsightFace, FLUX.1-dev, Wav2Lip e qualquer peso sem licença comercial clara.
- **Imutabilidade:** Nunca alterar episódios já entregues (`episode-001` a `episode-013`) nem versionar pesos, mídia pesada, caches, bancos SQLite ou credenciais.
- **Leitura obrigatória no início da sessão:** `STATUS.md`, `docs/HANDOFF.md` e `docs/ROADMAP.md`.
