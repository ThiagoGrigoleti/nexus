# NEXUS Fase 2 · Operação editorial

## Rodar localmente

A Fase 2 usa a mesma API, fila, SQLite e dashboard do MVP. Use uma pasta local dedicada para reproduzir a demonstração.

```powershell
Set-Location D:\Projetos\nocturne\nexus
.\.venv\Scripts\python.exe -m pip install -e '.[test,mcp]'
npm.cmd --prefix dashboard ci
npm.cmd --prefix dashboard run build

$env:NEXUS_DATA = Join-Path (Get-Location) 'data\phase2-local'
$env:NEXUS_PUBLIC_FEEDS = '1'
$env:NEXUS_REMOTE_MODELS = '0'
$env:NEXUS_LOCAL_MODELS = '0'
$env:NEXUS_PUBLISH_MODE = 'dry_run'
.\.venv\Scripts\python.exe -m nexus init
```

Copie as cinco variáveis para ambos os terminais. Execute `.\.venv\Scripts\python.exe -m nexus api --port 8768` no primeiro terminal e `.\.venv\Scripts\python.exe -m nexus worker` no segundo. Abra [Canais](http://127.0.0.1:8768/). Para repetir as pautas de referência enquanto os itens estiverem nos feeds:

```powershell
$batch = @{
  items = @(
    @{channel='tech-science'; topic='NASA Hybrid Jet Engine'; idempotency='fase2-ciencia-01'},
    @{channel='history-philosophy'; topic='Second Continental Congress'; idempotency='fase2-historia-01'}
  )
} | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8768/api/production' -ContentType 'application/json' -Body $batch
```

Abra os detalhes de cada execução. Confira as evidências, o roteiro, a avaliação, o vídeo e os frames. A aprovação grava o responsável e o destino mock. Alterar um perfil aplica-se a novas produções. Cada execução preserva seu snapshot. Rotinas recém-configuradas aguardam o intervalo indicado e enfileiram uma execução por slot. O campo de cadência editorial do perfil orienta a estratégia.

## Como o fluxo decide

| Papel | Entrada e saída | Critério e ferramentas |
| --- | --- | --- |
| Director | Evidência e perfil em `Plan`; observações em experimento versionado | Seleção determinística, variante de hook e janela comparável |
| Scout | Perfil e tema opcional em `Discovery` | Feeds públicos cadastrados, domínio validado, deduplicação lexical, data e trecho |
| Writer | Plano, um recorte da fonte e correções em `EditorialScript` | Português, hook específico e paráfrase original; inferência estruturada ou demonstração curada |
| Critic | Roteiro, fonte, MP4 e frames em `Gate` | Condições críticas bloqueantes, calendário de revisão e avaliação textual quando disponível |
| Producer | Roteiro e perfil em `VideoSpec`, áudio, legendas e MP4 | Três tipos de cena, identidade por perfil e render determinístico |
| Engineer | Sintomas em `Diagnosis` | Workflow `diagnose` emite verificações propostas; mudanças técnicas seguem aprovação fora do worker |

A descoberta extrai títulos e descrições de RSS e até três parágrafos ranqueados de um artigo primário. O ranking usa tema, recência e uso anterior no canal. A geração recebe só o trecho selecionado. A comparação lexical identifica repetições prováveis. Quando o modelo está indisponível, as duas demonstrações só usam suas paráfrases aprovadas em configuração se os trechos esperados estiverem presentes. O roteiro genérico de contingência falha no gate factual e registra as afirmações pendentes. Há até duas regenerações automáticas por ciclo, a partir da etapa afetada. O operador pode iniciar novo ciclo pela interface. A integridade do arquivo e o SHA-256 continuam vinculados à aprovação.

Os frames servem para conferir composição e legibilidade no dashboard. O QA automático testa resolução, codec, AAC, duração, hashes, diferenças entre frames, duração das legendas e licenciamento declarado. O alinhamento local por roteiro é estimado e a pronúncia fica para revisão humana. O teste com fonte correspondente e o teste com roteiro sem suporte calibram os dois caminhos do gate. A pontuação representa a proporção das verificações satisfeitas.

## Modelos e orçamento

`configs/editorial_models.json` controla os alvos por papel, sem segredos. Há orçamento mensal global de até US$ 15, limites mensais por agente, workflow e canal, e teto por execução. O gateway reserva atomicamente, limita a fila de fallback a quatro alvos e registra tokens informados pelo provedor. O OpenRouter registra o custo devolvido pelo serviço e filtra preço por token e tarifa por chamada. Em APIs compatíveis que retornam tokens, mas não fornecem um custo padronizado, o custo é calculado pelas tarifas configuradas. Resposta sem uso informado mantém a reserva conservadora no razão.

Em 04/12/2026, o catálogo público do OpenRouter listava Gemini 3.1 Flash Lite a US$ 0,25 / US$ 1,50 e GPT‑4.1 Mini a US$ 0,40 / US$ 1,60 por milhão de tokens de entrada / saída, ambos com saída estruturada. GPT‑5 Mini tinha expiração anunciada no catálogo e ficou fora das rotas padrão. A disponibilidade da conta e o faturamento só podem ser homologados com credenciais autorizadas. [Gemini](https://openrouter.ai/google/gemini-3.1-flash-lite) · [GPT‑4.1 Mini](https://openrouter.ai/openai/gpt-4.1-mini) · [Limites de preço](https://openrouter.ai/docs/guides/routing/provider-selection#price-limits) · [Uso e custo](https://openrouter.ai/docs/cookbook/administration/usage-accounting).

Para Ollama, deixe o serviço em loopback e configure o nome de um modelo já instalado no arquivo de rotas. Habilite `NEXUS_LOCAL_MODELS=1` no worker. Para um endpoint OpenAI-compatible, indique `endpoint_env` e `key_env` na rota, use uma base HTTPS e habilite `NEXUS_REMOTE_MODELS` somente após autorização de custo. [Chat Ollama](https://docs.ollama.com/api/chat) · [Chat Completions](https://platform.openai.com/docs/api-reference/chat/create).

## Produção e conectores opcionais

- **TTS.** O perfil seleciona a voz SAPI pt-BR pelo nome no Windows e usa eSpeak NG no Linux. `auto` seleciona a voz do ambiente. O FFmpeg aplica normalização e animação da legenda pelo tempo dos cues.
- **Faster Whisper.** Com um modelo CTranslate2 já instalado, rode `python -m pip install -e '.[asr]'` e defina `NEXUS_WHISPER_MODEL` como o caminho absoluto da pasta do modelo que contém `model.bin`. O adaptador roda em CPU e usa arquivos locais. A configuração padrão mantém o alinhador por roteiro. [Faster Whisper](https://github.com/SYSTRAN/faster-whisper).
- **ComfyUI.** Inicie uma instância local em loopback com um checkpoint aprovado. Exporte um workflow API local e grave um JSON com `graph` contendo esse objeto, `text_node`, `sampler_node`, `output_node` com os IDs de CLIPTextEncode, KSampler e SaveImage, além de `provenance` e `license` do modelo/configuração. Defina `NEXUS_COMFY_CONFIG` para o caminho absoluto desse JSON e, se necessário, `NEXUS_COMFY_URL` para o loopback correto. O adaptador limita os tipos de nós. As imagens são ilustrações e não evidências. Os dois vídeos usam formas procedurais. [API do servidor ComfyUI](https://docs.comfy.org/development/comfyui-server/comms_routes).
- **agentes.chat.** O self-hosted documenta servidores MCP personalizados. O adaptador NEXUS, testado pelo protocolo MCP, expõe `enqueue_production` e `production_status`. Instale `.[mcp]`, configure `NEXUS_MCP_ACCESS_TOKEN` com um token aleatório de pelo menos 32 caracteres e execute `python -m nexus mcp --port 8767` usando o mesmo diretório de dados. O endpoint é `http://127.0.0.1:8767/mcp` e usa cabeçalho Bearer. Para um servidor em contêiner ou outro host, use transporte privado autenticado e autorize apenas o endereço necessário na configuração outbound. A conexão a uma instalação real de agentes.chat ainda requer teste. [Self-hosting e MCP](https://github.com/agentes-chat/agentes-chat/blob/main/SELF_HOSTING.md).
- **YouTube.** O adaptador oficial existente valida metadados, OAuth, tamanho e horário antes de reservar o upload privado. A importação exige os sete dias completos do calendário do Pacífico e pondera a duração média por visualizações. O workflow experimental permanece em mock mesmo quando o modo real do MVP estiver habilitado. Upload e Analytics foram verificados com transporte simulado. [Upload oficial](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol) · [Dimensão day](https://developers.google.com/youtube/analytics/dimensions).

As métricas do dashboard desta demonstração são fixtures, excluídas de qualquer comparação com YouTube. A análise multimodal por modelo, a síntese neural, a trilha e os efeitos de áudio continuam pendentes.

