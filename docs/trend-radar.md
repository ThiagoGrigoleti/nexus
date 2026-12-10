# Trend Radar

Use `python -m nexus trend-radar import FILE --source drive|muse|grok|vidiq|youtube-fixture` para importar e `python -m nexus trend-radar rank` para emitir JSON. O comando lê o SQLite configurado em `NEXUS_DATA`. A opção `rank --fixtures` consulta apenas dados sintéticos.

Para Muse, Grok e vidIQ, envie um JSON com `items`. Cada item precisa de `url` do vídeo e `observed_at` em ISO 8601. Campos opcionais: `published_at`, `channel_id` estável, `format` (`short` ou `long`), `views`, `source_url`, `title`, `limitations` e `quality` (`reported`, `approximate` ou `native`). Use `native` apenas para uma leitura direta registrada no URL original do vídeo, com horários e contagem exatos. Use `fixture: true` em lotes sintéticos. O radar aceita URLs completas de YouTube e TikTok, incluindo aliases do YouTube.

O baseline usa uma observação por vídeo do mesmo canal, formato e dia de vida, até o horário do alvo. Exige dez pares e mediana positiva para calcular a razão. A verificação a 3× exige observações nativas do alvo e de todos os pares selecionados. A velocidade recente usa o último intervalo de até sete dias da mesma fonte. A média histórica usa os intervalos anteriores. Datas sem hora ficam marcadas com precisão diária.

O ranking mostra cobertura por peso. Pontuações parciais são normalizadas pelos pesos disponíveis e ordenadas primeiro por cobertura. Velocidade é normalizada pela maior velocidade do lote quando há pelo menos duas observações elegíveis. Componentes semânticos ficam nulos até receberem pontuações explícitas de 0 a 1 em `semantic`, com `semantic_evidence`. Chaves aceitas: `niche_fit`, `commercial_potential`, `production_ease` e `novelty`. O importador do Drive lê o formato atual de `reports/trends.json` diretamente.
