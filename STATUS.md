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

