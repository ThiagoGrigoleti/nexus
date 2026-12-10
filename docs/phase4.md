# NEXUS · Operação da Fase 4

[Relatório das três produções, MP4s e evidências](phase4-results.md)

## Inferência

O OpenRouter respondeu com o saldo pré-pago existente. O Codex estava autenticado pelo ChatGPT e o Hermes CLI v0.18.2 estava disponível. A rota OpenAI-compatible existente continuou disponível para configuração. O OpenRouter atendeu ao benchmark e ao workflow pela interface existente do gateway. Codex e Hermes ficaram fora dessa cadeia.

| Modelo | Casos aprovados | Latência por caso | Custo efetivo | Entrada / saída por milhão |
|---|---:|---|---:|---|
| Gemini 3.1 Flash Lite | 3/3 | 2,47 / 1,75 / 2,99 s | US$ 0,000633 | US$ 0,25 / 1,50 |
| Mistral Small 2603 | 2/3 | 2,97 / 1,16 / 2,73 s | US$ 0,000289 | US$ 0,15 / 0,60 |
| GPT-4.1 mini | 3/3 | 3,14 / 1,98 / 2,81 s | US$ 0,000600 | US$ 0,40 / 1,60 |

Casos em ordem de roteiro bilíngue, pesquisa com crítica e storyboard, e tool calling nativo. Os três modelos devolveram schemas válidos e chamaram a ferramenta de inspeção. O Mistral perdeu um marcador que a rubrica exigia no caso bilíngue. O Gemini atende Writer, CreativeDirector e Critic visual. Mistral atende Director, Scout e Producer. GPT-4.1 mini faz crítica factual e serve de fallback para Writer. A rota usa até 24.000 tokens de contexto por chamada e limites de saída por agente. [Respostas e rubricagem](../data/phase4/model-benchmark.json) · [Roteamento](../configs/phase4_models.json) · [Gemini](https://openrouter.ai/google/gemini-3.1-flash-lite) · [Mistral](https://openrouter.ai/mistralai/mistral-small-2603) · [GPT-4.1 mini](https://openrouter.ai/openai/gpt-4.1-mini).

O provedor informou **US$ 0,012337** em 40 respostas. Foram US$ 0,009757 em produções, US$ 0,001522 no benchmark e US$ 0,001058 na calibração visual. O teto mensal da plataforma é US$ 15 e o banco desta prova rodou com teto global de US$ 1. O workflow usa US$ 0,065 por execução, US$ 0,12 por dia e US$ 0,975 por mês.

## Workflow e qualidade

O runtime coleta fontes públicas, deduplica, ranqueia e gera pesquisa, roteiro, direção, storyboard e crítica factual com rastros por etapa. O Producer executa TTS, legendas e render local V3. O Critic visual recebe contact sheets com três frames selecionados. A calibração comparou o original com uma versão borrada e de baixo contraste. A rubrica detectou perda de legibilidade e menor diferenciação entre cenas. O original ainda foi avaliado como visualmente genérico. As verificações técnicas incluem integridade, áudio, duração, resolução e sincronismo. [Calibração](../data/phase4/vision-calibration.json) · [API multimodal](https://openrouter.ai/docs/guides/overview/multimodal/image-understanding).

Piper CPU usa Faber em PT-BR e Kathleen em EN-US, com arquivos de aproximadamente 63 MB por voz, dados declarados CC0 e engine sob GPL-3.0. VoiceProfile, idioma e opções acompanham a síntese. O cache usa os pesos, parâmetros e texto. Há fallback de sistema em português. Inglês requer a voz Piper local. O Faster Whisper Tiny multilíngue roda em CPU int8, após decodificação PCM pelo FFmpeg. Palavras sem âncora acústica são interpoladas. QA exige alinhamento acústico para concluir a produção autônoma. [Piper](https://github.com/OHF-Voice/piper1-gpl) · [Faber](https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/faber/medium/MODEL_CARD) · [Kathleen](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/kathleen/medium/MODEL_CARD) · [Faster Whisper](https://github.com/SYSTRAN/faster-whisper).

Kokoro 82M oferece PT-BR e inglês com pesos sob Apache-2.0. Chatterbox oferece capacidades multilíngues e condicionamento expressivo, com repositório MIT arquivado. A seleção priorizou pesos pequenos por voz, uso de CPU e licença indicada para cada voz. Kokoro e Chatterbox foram comparados por documentação. A comparação perceptiva de naturalidade, pronúncia, expressividade, geração e RAM/VRAM entre os três motores ficou pendente. [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) · [Chatterbox](https://github.com/resemble-ai/chatterbox).

O V3 produziu motion graphics próprios e mixagem local. Artemis II inclui o mapa de rastreamento publicado pela NASA, com atribuição a NASA/Hannah Obremski. A prova usa gráficos e uma imagem de acervo estática. ComfyUI não estava ativo no ambiente local. Higgsfield permanece opcional e desligado. Remotion foi avaliado para render programático e o V3 existente foi mantido. [Política de mídia da NASA](https://www.nasa.gov/nasa-brand-center/images-and-media/) · [Remotion](https://www.remotion.dev/docs/) · [Higgsfield](https://docs.higgsfield.ai/).

Depois da correção do PyAV, a legendagem acústica precisou ser reexecutada nos três shorts. O recurso de acervo também foi revisado manualmente e o vídeo em inglês foi renderizado novamente. O texto editorial continuou proveniente dos agentes. O campo de tempo dos relatórios inclui fila e reexecuções. A decisão editorial humana continua pendente.

## Dashboard e rotina

A aba **Autonomia** mostra provedores, modelos, benchmark, agenda por canal e alertas. A aba **Execuções** mostra prévia, contact sheet, aprovações, histórico e controles de pausa e cancelamento. Use a aba **Operações** para pausa e kill switch. O limite é de três entradas autônomas por dia, inclusive pedidos manuais. A agenda usa horários de São Paulo. O worker tenta repor horários do mesmo dia após reiniciar, deduplica slots em SQLite, aplica orçamentos e retoma a fila. As duas agendas da prova estão desativadas. A conclusão de uma aprovação avança apenas para a publicação simulada.

Execute da raiz do projeto em cada terminal. Isto aponta para o SQLite local da prova e requer os pesos locais em data/phase4-models.

```powershell
Set-Location D:\Projetos\nocturne\nexus
$env:NEXUS_DATA = Join-Path (Get-Location) 'data\phase4'
$env:NEXUS_MODEL_CONFIG = Join-Path (Get-Location) 'configs\phase4_models.json'
$env:NEXUS_MONTHLY_USD = '1'
$env:NEXUS_PUBLISH_MODE = 'dry_run'
$env:NEXUS_ENABLE_PAID_VIDEO = '0'
$env:NEXUS_PUBLIC_FEEDS = '1'
$env:NEXUS_PIPER_PT = Join-Path (Get-Location) 'data\phase4-models\piper\pt_BR-faber-medium\pt_BR-faber-medium.onnx'
$env:NEXUS_PIPER_EN = Join-Path (Get-Location) 'data\phase4-models\piper\en_US-kathleen-medium\en_US-kathleen-medium.onnx'
$env:NEXUS_WHISPER_MODEL = Join-Path (Get-Location) 'data\phase4-models\whisper-tiny'
.\.venv\Scripts\python.exe -m nexus init
```

Para servir o dashboard local, use `npm.cmd --prefix dashboard run build` após alterações do frontend e execute `.\.venv\Scripts\python.exe -m nexus api --port 8772`. O painel de revisão pode rodar com `NEXUS_REMOTE_MODELS=0`. Para novas produções com inferência real, disponibilize `OPENROUTER_API_KEY` no ambiente do terminal do worker, execute `$env:NEXUS_REMOTE_MODELS='1'` e inicie `.\.venv\Scripts\python.exe -m nexus worker`. Para processar apenas uma aprovação já registrada com a agenda desativada, a etapa de publicação simulada dispensa o provedor. Em um ambiente novo, instale as dependências com `.\.venv\Scripts\python.exe -m pip install -e ".[test,voice,asr,measurement]"` e forneça FFmpeg e FFprobe no PATH.

## agentes.chat

A instalação oficial com Docker Compose foi investigada. O cliente Docker estava disponível, mas o daemon Linux do Docker Desktop não respondia. Quando estiver disponível, confirme com `docker info`, e então faça a instalação oficial em diretório isolado. O bridge MCP existente do NEXUS pode ser iniciado com `.\.venv\Scripts\python.exe -m nexus mcp --port 8767` para avaliar a integração. A autenticação, as permissões e os comandos de aprovação via agentes.chat ficaram sem homologação. O NEXUS conserva SQLite, fila, worker e aprovação. [Repositório do agentes.chat](https://github.com/agentes-chat/agentes.chat).

