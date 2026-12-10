# Integrações

Consulte o [estado dos conectores e comandos da Fase 2](phase2.md) para MCP, Faster Whisper, ComfyUI e rotas por papel. Esta página descreve a configuração do workflow original.

| Componente | Estado | Caminho disponível |
| --- | --- | --- |
| MockProvider | Testado | Rotas cheap, standard e premium padrão |
| OpenRouter e OpenAI-compatible | Implementados, aguardam credenciais | HTTP, saída estruturada e ferramentas testados com respostas simuladas |
| Ollama | Adaptador local, aguardando validação | Chat compatível via loopback, com modelo configurado pelo operador |
| FFmpeg, ffprobe e SAPI pt-BR | Testados no Windows | MP4 H.264/AAC, verificação de streams e narração |
| eSpeak NG | Implementado, aguardando validação no contêiner | Voz local usada pela imagem Linux |
| MockPublisher e exportação TikTok/Instagram | Testados | MP4, metadados e manifesto local |
| YouTube Data API e Analytics | Implementados, aguardam credenciais | Upload privado, opção de agendar e importação manual de uma janela comparável |
| agentes.chat, Hermes, n8n e integração de Codex | Planejados | Operação independente pela API e pelo dashboard |
| Remotion, Chatterbox/Kokoro, ComfyUI e Faster Whisper | Planejados | Motores locais leves na vertical entregue |

## Inferência

Copie `configs/models.json` e selecione essa cópia com `NEXUS_MODEL_CONFIG`. Acrescente um alvo antes do mock em uma rota. Cada alvo declara provedor, nome de modelo, limite de contexto, limite de saída, preços de entrada e saída em milionésimos de dólar por milhão de tokens, tempo máximo e capacidades. Por exemplo, uma tarifa de US$ 0,25 por milhão de tokens corresponde a `250000`. Confirme preços e roteamento real do provedor antes de habilitar o tráfego. Ajuste `json_schema` e `tool_calling` à capacidade do modelo. Para OpenAI-compatible, a chave `endpoint_env` indica o nome da variável que contém a URL HTTPS base terminada em `/v1`.

Ative `NEXUS_REMOTE_MODELS=1` e a chave correspondente para tráfego remoto. Para Ollama, configure um modelo já instalado, `NEXUS_LOCAL_MODELS=1` e uma URL de loopback. Modelos e credenciais podem ficar ausentes no modo padrão. O gateway valida o schema, limita contexto e duração, faz cache por operação de completions sem ferramentas e reserva custo antes da chamada. Tentativas sem cobrança conhecida mantêm uma estimativa conservadora no razão. Reservas de processos interrompidos continuam bloqueando saldo no período UTC. O teto depende das tarifas e dos limites configurados, sujeitos à cobrança do provedor.

Referências oficiais do [OpenRouter](https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion), [OpenAI](https://developers.openai.com/api/reference/resources/chat) e [Ollama](https://docs.ollama.com/api/openai-compatibility).

## YouTube

Avalie qualidade, conta, OAuth e custos antes de ativar o destino. Use um cliente OAuth Google com acesso offline e escopo `https://www.googleapis.com/auth/youtube.upload`. Entregue client ID, secret e refresh token via ambiente. Configure `NEXUS_YOUTUBE_ENABLED=1` e `NEXUS_PUBLISH_MODE=youtube_private` nos processos. A aprovação da execução é vinculada ao destino exibido. Para agendar via campo `publish_at` da API, habilite também `NEXUS_YOUTUBE_SCHEDULE=1`. O agendamento pode disponibilizar o vídeo publicamente no horário escolhido, sujeito às regras do YouTube. Projetos de API não verificados estão sujeitos às restrições de privacidade do Google. O upload registra o SHA-256 por operação e canal. Se o processo perder a confirmação, a execução é bloqueada para conferência manual no YouTube Studio antes de qualquer nova tentativa.

O Analytics usa um conjunto OAuth separado. Combine os escopos da API de leitura e do YouTube Analytics. Depois de sete dias completos, use `python -m nexus import-youtube-analytics RUN_ID AAAA-MM-DD`, com a data de publicação no calendário do YouTube Analytics. Reexecute a etapa `analytics` pelo dashboard para atualizar a estratégia com a janela importada. A comparação agrupa fonte, formato e tamanho da janela. As métricas simuladas aparecem como tal.

Referências oficiais do [OAuth Google](https://developers.google.com/identity/protocols/oauth2/web-server), [upload](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol), [vídeos e agendamento](https://developers.google.com/youtube/data/reference/rest/v3/videos) e [Analytics](https://developers.google.com/youtube/analytics/reference/reports/query).

## Operação privada

A API é uma interface de operador único. Use somente um host confiável e limite acesso ao diretório local pelo sistema operacional. A API valida o Host, a origem de mutações no navegador e o destino dos arquivos. Mantenha API, volume de dados e socket Docker privados.

Para usar o dashboard de outro dispositivo, mantenha o serviço na porta de loopback do host NEXUS. Em uma tailnet já administrada, permita a porta SSH apenas aos operadores autorizados. Use o OpenSSH do host através do endereço privado da tailnet e mantenha o encaminhamento também em loopback.

```sh
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 operador@host-nexus
```

Abra `http://127.0.0.1:8765/` no cliente do túnel. [Controle de acesso Tailscale](https://tailscale.com/docs/features/access-control/acls).

O papel Engineer é registrado no plugin. Para manutenção, o operador abre uma branch em repositório isolado, fornece apenas o escopo aprovado à ferramenta de engenharia, roda a suíte e revisa o diff antes de integrar. O worker de mídia executa com os contratos e limites definidos pelo operador na inicialização.

