# Fase 3 · Direção criativa e homologação

## Rodar a vertical

O dashboard da validação usa a porta 8771. Para reproduzir o teste com uma pasta SQLite própria:

```powershell
Set-Location D:\Projetos\nocturne\nexus
.\.venv\Scripts\python.exe -m pip install -e '.[test,measurement]'
npm.cmd --prefix dashboard ci
npm.cmd --prefix dashboard run build

$env:NEXUS_DATA = Join-Path (Get-Location) 'data\phase3-repro'
$env:NEXUS_PUBLIC_FEEDS = '1'
$env:NEXUS_LOCAL_MODELS = '0'
$env:NEXUS_REMOTE_MODELS = '0'
$env:NEXUS_PUBLISH_MODE = 'dry_run'
$env:NEXUS_ENABLE_PAID_VIDEO = '0'
```

Abra dois terminais com esse ambiente. Rode `.\.venv\Scripts\python.exe -m nexus api --port 8771` e `.\.venv\Scripts\python.exe -m nexus worker`. Em **Canais**, selecione **Órbita Curiosa**, **Economy** e o tema `NASA Hybrid Jet Engine`. A pauta de referência usa o feed público enquanto ele contiver o item. Em **Execuções**, os players A e B, o contact sheet, o roteiro, o shot list, o manifesto e o parecer ficam no mesmo registro. A aprovação do vídeo usa o mecanismo humano já existente e segue para o destino mock.

A pesquisa conserva o fluxo da Fase 2. O novo `CreativeDirector` gera conceito, lógica narrativa, paleta, iluminação, enquadramento, ritmo e continuidade por plano. A `StyleBible` vive em `configs/creative.json` e sua versão acompanha a execução. O Producer aplica a direção por composição de imagem, animação de tipografia, subtítulo, camadas e áudio. Economy combina acervo revisado e elementos procedurais. Balanced permite ComfyUI quando configurado, e Balanced/Cinematic aceitam um plano premium com aprovação separada. O orçamento textual continua em até US$ 15/mês. O audiovisual pago começa em US$ 0 e tem teto por cena, vídeo e mês.

## Princípios usados

- **Fern** e **MagnatesMedia** inspiraram a transição de uma pergunta concreta para uma consequência, com uma mudança visual quando a narrativa muda. A abertura levanta uma pergunta sobre o teste do motor e o final distingue simulação e teste do conjunto. [Fern](https://www.youtube.com/watch?v=-Gnrp_caPvo) · [MagnatesMedia](https://www.youtube.com/@MagnatesMedia/videos).
- **LEMMiNO** orientou o uso de imagens para situar evidência e a separação entre material de arquivo e reconstituição. O B-roll foi marcado como outro ensaio da NASA e o manifesto identifica a origem de forma individual. [Referências e créditos de LEMMiNO](https://www.lemmi.no/p/the-search-for-d-b-cooper).
- **Vox** e **3Blue1Brown** orientaram a redução da hierarquia visual e a ligação de um diagrama a uma ideia central. A referência de composição foi editorial. As paletas, desenhos, efeitos e textos são do projeto. [Vox](https://www.vox.com/videos) · [3Blue1Brown](https://www.3blue1brown.com/lessons/linear-transformations).

O StyleBible tem dois tratamentos próprios. Órbita Curiosa aproxima o espectador de um mecanismo e Arquivo Vivo organiza evidência documental. O ritmo deriva da duração da fala, preservada entre os cortes. A versão B acrescenta sinais sonoros procedurais, usa recorte de acervo com in-point revisado, mantém o áudio do acervo mudo e preserva o nível da narração. Remotion e Manim ficaram fora do caminho de renderização porque FFmpeg/ASS resolveu a composição desta vertical.

## Roteamento e direitos

O roteador compara os termos do plano com candidatos aprovados individualmente, escolhe versões limitadas em tamanho, grava SHA-256, origem, autor, licença, atribuição e custo e reaproveita arquivos por hash. Um candidato ambíguo é descartado. O corte da demonstração é um ensaio MagniX/NEAT atribuído a NASA Glenn e Jordan Cochran, exibido como material de infraestrutura de pesquisa de contexto, com rótulo explícito de que se trata de outro ensaio. [Acervo](https://images.nasa.gov/details/MagniX%20Time-lapse) · [API](https://images.nasa.gov/docs/images.nasa.gov_api_docs.pdf) · [Direitos](https://www.nasa.gov/nasa-brand-center/images-and-media/).

`configs/creative_assets.json` contém o manifesto de itens revisados. NASA foi verificada ao vivo. Wikimedia Commons confere metadados de licença e crédito por arquivo. Pexels depende de `PEXELS_API_KEY` e de item revisado. Arquivos do operador devem ficar em `NEXUS_DATA/operator-assets` e incluir hash previamente conferido. ComfyUI usa o adaptador loopback da Fase 2 e rótulo de ilustração. Pexels, Commons e ComfyUI aguardam homologação nessa vertical. [Pexels](https://www.pexels.com/api/documentation/) · [Commons Imageinfo](https://www.mediawiki.org/wiki/API:Imageinfo).

## Higgsfield e gastos

O plugin conectado respondeu à consulta de catálogo. A autenticação, o catálogo e os créditos do plugin pertencem à superfície interativa. A API REST usa chave própria e saldo pré-pago em dólares. O repositório oficial oferece Skills e plugins para clientes compatíveis. Consultei a origem e a documentação e usei a integração instalada apenas para leitura. [API](https://higgsfield.ai/higgsfield-api) · [CLI e MCP](https://higgsfield.ai/enterprise-help-center/platform/integrations) · [Skills](https://github.com/higgsfield-ai/skills) · [Cobrança](https://higgsfield.ai/creator-hub/help-center/integrations/what-is-the-higgsfield-api).

O adaptador REST usa um catálogo local de preços-teto conferidos por operador, informado por `NEXUS_HIGGSFIELD_CATALOG`. Cada registro inclui `id`, `path` oficial do modelo, `resolution`, `durations`, `ceiling_per_second_micro_usd`, `scene_ceiling_micro_usd`, `pricing_source`, `rights_url` e `rights_credit`. O valor no dashboard é uma estimativa conservadora local. O operador confere o preço no console antes de aprovar. O envio posterior usa `python -m nexus higgsfield-run ID_DA_COTACAO` e só funciona com os tetos audiovisual mensal e por vídeo autorizados, `NEXUS_ENABLE_PAID_VIDEO=1`, a chave REST em `NEXUS_HIGGSFIELD_API_KEY` e o CDN aprovado em `NEXUS_HIGGSFIELD_OUTPUT_HOSTS`. A aprovação na interface reserva o teto. O job salva seu ID antes do polling. Se houver timeout, o mesmo comando recupera o job conhecido. Perda de confirmação ao enviar exige conciliação manual para evitar cobranças duplicadas. O resultado é registrado com SHA-256 e rotulado como ilustração sintética. [Fluxo da API](https://open.higgsfield.ai/quick-start).

## Inferência e voz

A prova local usou `qwen2.5:0.5b` em CPU, via Ollama com cloud desligada. O Scout classificou um feed real e recebeu o resultado de uma ferramenta allowlisted disparada por objeto estruturado. A tentativa de tool calling nativo ficou pendente. O Writer gerou um rascunho em inglês e a heurística de português o rejeitou. O Critic devolveu JSON mas aceitou incorretamente a naturalidade do rascunho. Essas saídas são evidência de transporte, esquema e limitação editorial. A versão A/B usa texto curado e publicado como tal nos artefatos.

Para repetir com serviço Ollama local:

```powershell
$env:NEXUS_DATA = Join-Path (Get-Location) 'data\phase3-inference'
$env:NEXUS_MODEL_CONFIG = Join-Path (Get-Location) 'configs\phase3_local.json'
$env:NEXUS_PHASE3_OLLAMA_URL = 'http://127.0.0.1:11436/v1'
$env:NEXUS_LOCAL_MODELS = '1'
$env:NEXUS_REMOTE_MODELS = '0'
$env:NEXUS_PUBLIC_FEEDS = '1'
.\.venv\Scripts\python.exe -m nexus creative-probe --key revisao-local-01
.\.venv\Scripts\python.exe -m nexus worker
```

A alternativa remota usa `configs/phase3_free_openrouter.json`, `NEXUS_REMOTE_MODELS=1` e `OPENROUTER_API_KEY` injetada localmente. Esse arquivo fixa alvos gratuitos e mock, com teto zero e filtro de preço por token e por chamada. Na prova remota, o modelo Liquid completou a chamada nativa a `inspect_terms` e a classificação estruturada. O Critic com ERNIE rejeitou um rascunho genérico de fallback e apontou a menção a um relatório ausente no trecho. As tentativas de Writer remoto recorreram ao fallback. O custo informado pela API foi US$ 0. Codex estava autenticado via ChatGPT e foi usado no desenvolvimento. A autenticação do Codex ficou fora do runtime. [Rota gratuita](https://openrouter.ai/openrouter/free) · [Liquid](https://openrouter.ai/liquid/lfm-3-1.7b:free) · [ERNIE](https://openrouter.ai/baidu/ernie-5.5-flash-preview:free).

O `VoiceProfile` registra motor, voz, velocidade e pausa. A prova preservou a mesma voz SAPI nas duas variantes para isolar a apresentação audiovisual. O alinhador usado estima posições pela extensão do texto. Faster Whisper pode usar um modelo local existente para tempos por palavra. Kokoro tem vozes pt-BR no catálogo e Chatterbox Multilingual oferece português e referências de voz. Ambos ficaram na análise documental, sem áudio comparativo nesta máquina. Para uma futura prova de voz própria/autorizada, guarde fora dos perfis públicos o consentimento explícito, o escopo, a referência e a possibilidade de revogação. A ativação depende de um motor isolado com esse registro conferido. [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) · [Chatterbox](https://github.com/resemble-ai/chatterbox).

## Rubrica anti-slop

`anti-slop-1` combina evidência editorial anterior, impressão digital, formato, timing de legendas, contraste, variação entre quadros, exposição no insert, nível de áudio e direitos. Falhas críticas bloqueiam o gate independentemente do total. A regeneração usa o limite existente de duas tentativas. O teste bom satisfaz o conjunto. Os exemplos ruins incluem licença vazia com pontuação alta, cartela escura no insert e rascunho em inglês avaliado como português. Naturalidade, continuidade narrativa, legibilidade perceptiva e rejeição humana permanecem critérios de revisão, sem previsão de audiência. A avaliação multimodal perceptiva por modelo ficou pendente.

