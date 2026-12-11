# NEXUS — Catálogo de 20 Formatos Criativos (Backlog & Implementados)

Referência concisa do estudo de 20 formatos criativos orgânicos. Todos os formatos implementados compartilham os mesmos componentes declarativos (`scripts/doc_factory/primitives.py`, `carousel.py`, `scripts/procedural_editorial.py`) — zero renderizadores paralelos.

## Implementados (7 formatos compartilhados)

| ID | Formato | Mídia | Suporte Técnico | Status |
|---|---|---|---|---|
| **F01** | Slideshow problema-solução | 5–6 PNGs nativos (`1080×1920`) | `carousel.py` + `primitives.py` | `TESTED` |
| **F02** | Vitrine de aplicativo (captura real) | MP4 `10–30s` | `procedural_editorial.py` (`footage`) | `TESTED` |
| **F05** | Demonstração começando pelo resultado real | MP4 `10–30s` | `procedural_editorial.py` (`footage` + hook resultado) | `TESTED` |
| **F07** | Demonstração silenciosa de funcionalidade | MP4 `10–30s` (`narration=[]`) | `procedural_editorial.py` (trilha + SFX + texto cinético) | `TESTED` |
| **F08** | Quebra de expectativa com explicação causal | MP4 `10–30s` | `procedural_editorial.py` (`split_compare` / `flow_diagram`) | `TESTED` |
| **F10** | Lista de ferramentas ou soluções | 5–6 PNGs nativos (`1080×1920`) | `carousel.py` + `primitives.py` | `TESTED` |
| **F13** | Microtutorial guardável de 3 passos | MP4 `10–30s` | `procedural_editorial.py` (`flow_diagram` + `checklist_card`) | `TESTED` |

## Backlog (13 formatos — NÃO implementados neste sprint)

| ID | Formato | Notas de Priorização | Status |
|---|---|---|---|
| **F03** | Comparativo lado a lado de 2 soluções reais | Requer captura/amostra real dos 2 itens | `BACKLOG` |
| **F04** | Mito vs Fato em 15s | Reaproveita `split_compare` | `BACKLOG` |
| **F06** | Unboxing / primeira impressão real | Depende de amostra física real (nunca fabricar) | `BACKLOG` |
| **F09** | Pergunta da audiência respondida em vídeo | Ativar após volume real de comentários | `BACKLOG` |
| **F11** | Checklist de erros comuns ("Não faça isso") | Carrossel ou vídeo 15s | `BACKLOG` |
| **F12** | Antes e depois real de ambiente | Depende de captura real autorizada | `BACKLOG` |
| **F14** | Resumo de estudo/dado público em 1 gráfico | Reaproveita `bar_chart` | `BACKLOG` |
| **F15** | Bastidor / "como funciona por dentro" | Estoque Beyond Default | `BACKLOG` |
| **F16** | Teste de estresse / durabilidade física | Depende de amostra física real | `BACKLOG` |
| **F17** | Curadoria por faixa de preço ("até R$ 20") | Ativar somente com ofertas verificadas | `BACKLOG` |
| **F18** | Reação / comentário técnico sobre tendência | Requer fonte pública verificada | `BACKLOG` |
| **F19** | Guia rápido de compra (3 critérios) | Parcialmente coberto em Canto Funcional Vídeo C | `BACKLOG` |
| **F20** | Série episódica em 2 partes com gancho de continuidade | Avaliar após validação de retenção do `batch-001` | `BACKLOG` |
