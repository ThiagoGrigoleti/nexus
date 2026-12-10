# NEXUS × Caju/Muse — contrato 1.0

- `inbox/caju/<job_id>/brief.json` contém a tarefa. Leia apenas pastas com esse arquivo. Referências de mídia ficam em `references/` dentro da tarefa.
- `outbox/caju/<job_id>/` recebe primeiro os arquivos de mídia e, por último, `result.json` finalizado. `response-metadata.json` é complementar e não altera o resultado nativo. Mantenha documentação e materiais extras fora de `artifacts`.
- `archive/<job_id>/` recebe o histórico terminal. `feedback/<job_id>/` recebe avaliações. O Nexus gerencia o arquivamento.

Use os schemas `brief.v1.json` e `result.v1.json` e os templates no diretório `inbox/caju/`. A tarefa tem identidade `schema_version`, `job_id`, `operation_id` e `campaign_id`, além de prazo, referências, requisitos, artefatos esperados e limites. Copie os quatro campos de identidade exatamente no resultado.

`completed` exige todos os IDs e tipos pedidos, uma vez cada. Use nome simples com extensão aceita, sem diretório, e SHA-256 hexadecimal minúsculo calculado sobre os bytes finais de cada arquivo. Vídeos, quando pedidos, têm alvo de 10 s e tolerância de 7–13 s. Use `licensing: pending` ou `internal_only`. Registre fontes, direitos e custo no complemento.

A tarefa nasce `pending`. O Nexus registra `processing`, `completed`, `failed` ou `expired`. Resultados nativos aceitam `completed` e `failed`. Para um bloqueio recuperável, registre `blockers` no complemento e aguarde correção sem gravar `result.json`. Para falha definitiva, envie `failed`, `artifacts: []` e o motivo em `notes`.

Reenvio do mesmo brief é idempotente. O mesmo ID com conteúdo diferente é conflito. Não sobrescreva tarefa nem reabra job terminal. O recebimento nunca autoriza publicação. Qualquer uso comercial ou publicação exige revisão humana separada e autorização explícita.
