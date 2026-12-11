# NEXUS — Roadmap Estratégico e Operacional

**Objetivo final:** receita sustentável com máxima automação e orçamento adicional zero (`US$ 0`).

## Pilares Comerciais Permanentes

1. **Beyond Default** (`TESTED` / em operação controlada)
   - Documentários editoriais animados para crescimento orgânico e autoridade de marca.
   - 13 episódios prontos no Drive (`episode-001` a `013`), pipeline declarativo + autonomia 8B local + assets GPU locais.
2. **Persona Factory** (`PARTIAL` / pilotos `001` e `002` entregues)
   - Influenciadores virtuais originais e explicitamente fictícios (ex.: Maya Linwood) para UGC e demonstrações de produto.
3. **Shop Factory** (`PLANNED`)
   - Perfis destinados à monetização via TikTok Shop (catálogo, demonstrações curtas, hooks de conversão e compliance de plataforma).
4. **Creative Factory** (`PLANNED`)
   - Produção sob demanda para contratos remunerados por vídeo (briefing declarativo, variações de gancho e entrega padronizada).
5. **Commerce Factory** (`PLANNED`)
   - Operações de afiliados, CPA, VSLs e produtos digitais integradas ao loop de métricas e atribuição.

## Pendências Imediatas (Curto Prazo)

- **Revisão humana e ativação controlada do Beyond Default (`PLANNED`):**
  - Escuta humana da mixagem e aprovação explícita dos episódios `001–013` pelo operador antes de autorizar publicação no MUSE.
  - Ativar `editorial_scheduler.py` (1 episódio/dia, estoque máximo de 7 aprovados) somente após validação operacional do operador.
- **Fechar loop real de métricas no MUSE (`PARTIAL`):**
  - Substituir fixtures por importação real de snapshots `24h`/`72h`/`7d` assim que houver publicações autorizadas.

## Evolução Técnica (Médio Prazo)

- **Consistência facial fotorrealista (`PARTIAL`):**
  - Avaliar IP-Adapter CLIP (licença comercial verificada, sem InsightFace) ou LoRA sintético leve para reduzir deriva facial de Maya Linwood em 8 GB VRAM.
- **Animação facial / Lip-sync neural (`BLOCKED` -> `PLANNED`):**
  - Avaliar ambiente isolado Python 3.10 em `D:\` para MuseTalk (ou alternativa comercialmente limpa que não exija compilação pesada de `mmcv`/`mmpose` no Windows).
- **Templates das novas fábricas (`PLANNED`):**
  - Reaproveitar `doc_factory`, `asset_factory`, `browser_capture` e `persona_factory` para criar manifestos específicos de **Shop Factory**, **Creative Factory** e **Commerce Factory**, mantendo o mesmo Control Plane SQLite, gate de QA e contrato de handoff.
