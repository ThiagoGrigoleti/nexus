# Criar uma operação

1. Crie um módulo em `nexus/operations/` com entradas e saídas que herdam de `Record`. O tipo rejeita campos desconhecidos.
2. Declare os objetos `Agent`, `Task`, `Workflow` e `Operation`. Cada tarefa informa o agente, o modelo de saída, o handler, o total de tentativas e o timeout. Use `Approval` como modelo de uma tarefa sem handler para inserir aprovação externa.
3. Registre o objeto na composição em `nexus/app.py`. Nos testes, também é possível passar uma `Registry` própria para `Nexus`.
4. Use `context.previous()` e `context.file()` para obter dados e arquivos de checkpoints anteriores. Grave saídas no diretório da tentativa obtido com `context.path()` e retorne `Result` para publicar arquivos como artefatos. A transação do checkpoint registra as referências após a validação.
5. Para ferramentas chamáveis por modelo, declare o schema da entrada, marque a ferramenta como `model_safe` e inclua seu nome na allowlist do agente. Limite tais ferramentas a transformações puras de dados. Para inferência, passe campos editoriais explicitamente ao gateway e deixe publicação, segredos, memória e banco fora do contexto do modelo.
6. Envie uma execução a `POST /api/runs` com `operation`, `workflow`, `input` e `idempotency`. A API valida o input da operação novamente a cada criação. O dashboard já exibe histórico e artefatos de operações registradas. Adapte seu formulário quando for preciso expor um novo schema de entrada nele.

`nexus/operations/example.py` contém uma implementação completa de organização de notas. A fila, leases, histórico, memória e reserva de orçamento são compartilhados. As consultas de memória, cache e orçamento recebem a operação explicitamente. A memória guarda registros JSON por chave e por tipo. A busca semântica vetorial está pendente.

O worker trata plugins Python como código confiável. Escreva handlers cooperativos, chame `context.check()` em loops e use `context.command()` para subprocessos permitidos pela própria operação. Efeitos externos precisam de idempotência própria e validação imediatamente antes da chamada. A renovação de capacidade depende da expiração da etapa. Um worker atrasado perde a capacidade de gravar seu checkpoint.

