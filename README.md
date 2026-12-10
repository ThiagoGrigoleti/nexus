# NEXUS

Plataforma local de operações com API FastAPI, worker persistente, plugins Python e dashboard React/TypeScript. A Media Factory produz shorts com voz local. Notas editoriais é uma segunda operação determinística. A configuração inicial usa SQLite em disco local, inferência simulada, limite de US$ 15/mês e aprovação humana antes da publicação simulada.

A [Fase 2](docs/phase2.md) adiciona o workflow editorial com canais, descoberta por RSS, lotes, rotinas, regeneração seletiva, MP4 em 1080p e experimentos. A interface **Canais** permite usar o fluxo editorial. O exemplo abaixo continua reproduzindo o workflow original.

A [Fase 3](docs/phase3.md) acrescenta direção criativa por canal, roteamento de arquivos com direitos, comparação A/B, inspeção anti-slop e orçamento audiovisual separado.

## Windows

Requer Python 3.11+, Node compatível com Vite, FFmpeg com libass e libx264, ffprobe e uma voz pt-BR no Windows Speech. Os comandos abaixo usam PowerShell.

```powershell
Set-Location D:\Projetos\nocturne\nexus
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[test]'
npm.cmd --prefix dashboard ci
npm.cmd --prefix dashboard run build
.\.venv\Scripts\python.exe -m nexus doctor
.\.venv\Scripts\python.exe -m nexus init
.\.venv\Scripts\python.exe -m nexus demo
```

Inicie dois terminais na pasta do projeto. Execute um comando em cada terminal.

```powershell
.\.venv\Scripts\python.exe -m nexus api
.\.venv\Scripts\python.exe -m nexus worker
```

Abra o [dashboard local](http://127.0.0.1:8765/). Selecione o short, confira o vídeo e aprove com seu nome. A fila simulada gera a identificação mock, o manifesto TikTok/Instagram e a análise de exemplo. A chave da demo é idempotente. Para criar outra execução, use `python -m nexus demo --key demo-02` ou o formulário do dashboard.

`NEXUS_DATA` recebe um caminho absoluto local. O padrão é a pasta `data` deste projeto. API, worker e CLI devem receber a mesma configuração. Use as variáveis de [.env.example](.env.example) como referência. No modo nativo, exporte os valores nos terminais antes de iniciar os processos.

### Testes

```powershell
$nexusTestDir = Join-Path (Get-Location) ('data\test-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -m pytest -q --basetemp $nexusTestDir
npm.cmd --prefix dashboard run build
docker compose config --quiet
```

O pytest usa um arquivo SQLite local novo por teste e bloqueia conexões externas. O teste de vídeo usa o FFmpeg e a voz local de verdade.

### Docker Compose

Com o daemon disponível, rode `docker compose up --build -d` e depois `docker compose exec worker python -m nexus demo`. O volume local é compartilhado entre API e worker e a porta é publicada no loopback. A imagem usa FFmpeg e eSpeak NG. Use `docker compose down` para parar os serviços e manter o volume.

## Arquitetura

```mermaid
flowchart LR
    UI[Dashboard React] --> API[FastAPI local]
    API --> DB[(SQLite local)]
    Worker --> DB
    Worker --> Registry[Registro de operações]
    Registry --> Media[Media Factory]
    Registry --> Notes[Notas editoriais]
    Media --> Gateway[Model Gateway]
    Gateway --> DB
    Gateway --> Mock[MockProvider]
    Gateway -. habilitação explícita .-> Providers[OpenRouter / OpenAI-compatible / Ollama]
    Media --> FFmpeg[Voz local e FFmpeg]
    FFmpeg --> Files[Artefatos versionados]
    Media --> Approval[Aprovação humana]
    Approval --> Queue[Fila de publicação]
    Queue --> Publisher[MockPublisher / YouTube privado]
```

A ordem na Media Factory é pesquisa, briefing, roteiro, revisão, storyboard, elementos visuais, narração, legendas, render, QA, aprovação, publicação, analytics e retorno à estratégia. Cada checkpoint tem versão própria. A reexecução de uma etapa recalcula as etapas seguintes e preserva os artefatos anteriores. A pausa de operação impede novas etapas. O cancelamento de uma etapa ativa é cooperativo. A parada de emergência impede novas etapas e interrompe o trabalho nos próximos pontos de verificação.

A pesquisa registra o resumo e os trechos entregues pelo operador. A revisão automática verifica a estrutura editorial. A revisão humana cobre a exatidão factual e a decisão de publicar. O render padrão usa CPU, fundos geométricos, narração pt-BR e legendas alinhadas ao texto. A pauta de 1–3 shorts por dia pode ser enfileirada com o campo de horário inicial do dashboard.

- [Criar uma operação](docs/operations.md)
- [Integrações, autorização e acesso remoto](docs/integrations.md)
- [Evidência e pendências](STATUS.md)

