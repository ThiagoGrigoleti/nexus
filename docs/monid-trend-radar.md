# Monid gratuito · Trend Radar

- `monid-inspect` consulta o schema e preço autenticados dos 11 caminhos explicitamente permitidos. O catálogo público confirma oferta de TikTok, YouTube e Reddit. O guia oficial de X identifica `sft:/free/x/search`. Sem execução autenticada, o preço e os schemas efetivos no workspace ficam pendentes.
- `monid-smoke` tenta até seis buscas pelos temas do piloto, somente em TikTok, YouTube e Reddit. A primeira falha encerra o lote e preserva os resultados parciais. O projeto veda teste real contra X. Perfil, comentários e transcrição têm inspeção de schema, sem coleta de conteúdo bruto.
- Cada execução exige provedor e caminho exatos, schema válido e preço USD zero. Se faltar custo calculado ou efetivo, consulta o custo cobrado em `GET /v1/runs/:runId`; valor ausente mantém o bloqueio. A inspeção autenticada é armazenada no SQLite por até uma hora. Use `monid-inspect --refresh` para renovar. Uma divergência invalida a inspeção.
- Limite local de 40 por janela móvel de uma hora e 80 por dia UTC, mais restrito que os 50/h e 200/dia divulgados para o grupo social. Inspeções são metadados. Chamadas previstas são reservadas no SQLite; um 429 pausa a execução com backoff persistente. O cache guarda somente itens normalizados por 15 minutos, sem recontar a observação como nova.
- O cliente guarda URLs, identificadores públicos, métricas disponíveis e proveniência, sem guardar corpos de posts, comentários ou transcrições. As métricas Monid são reportadas por intermediário, nunca evidência nativa. O smoke expurga cache vencido e snapshots Monid com mais de 30 dias. Exportações precisam do mesmo tratamento. A política do provedor pode exigir prazos menores, atualização e exclusão por solicitação.
- O [contrato do Monid](https://monid.ai/legal/terms) subordina o uso e a retenção aos termos do provedor. Oferta gratuita não é licença de redistribuição nem liberação comercial. Verifique os termos específicos associados ao endpoint antes de automatizar retenção em produção. Consulte [YouTube](https://developers.google.com/youtube/terms/developer-policies), [Reddit](https://redditinc.com/policies/data-api-terms), [TikTok](https://t.tiktok.com/legal/page/us/terms-of-service/en) e [X](https://docs.x.com/developer-terms/policy). A cadeia de termos específica dos endpoints e a origem autorizada dos dados continuam pendentes de confirmação autenticada.

## Execução
No PowerShell, configure `MONID_API_KEY` apenas no ambiente local que executará o comando. O cliente não lê arquivos de segredos. Use a virtualenv com `jsonschema` disponível (extra de projeto `monid`).

```powershell
$env:NEXUS_DATA = (Resolve-Path data/office).Path
.\.venv\Scripts\python.exe -m nexus trend-radar monid-inspect
# Para uma cobrança pendente, sem repetir a busca:
# .\.venv\Scripts\python.exe -m nexus trend-radar monid-reconcile RUN_ID
.\.venv\Scripts\python.exe -m nexus trend-radar monid-smoke
.\.venv\Scripts\python.exe -m nexus trend-radar rank
```

Fontes de operação: [Free Social API](https://monid.ai/lp/free-social-api), [guia da busca X](https://monid.ai/blog/guides/twitter-advanced-search), [Inspect](https://docs.monid.ai/api/inspect.html), [Run](https://docs.monid.ai/api/run.html).
