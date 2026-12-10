# n8n local do NEXUS

O n8n Community roda em `127.0.0.1:5678` e consulta a API do NEXUS em `127.0.0.1:8765`. A instância e os workflows usam `America/Sao_Paulo`. O SQLite do n8n fica em `data/n8n/.n8n/database.sqlite`. As dependências privadas ficam em `data/n8n-tools/` e a instalação usa npm no Windows.

## Iniciar e parar

Mantenha a API local do NEXUS disponível conforme o [README](../README.md). Os workflows consultam somente leitura e podem funcionar com o worker parado.

Na primeira instalação, execute na pasta do NEXUS.

```powershell
.\scripts\n8n.ps1 install
.\scripts\n8n.ps1 import -Workflow health
.\scripts\n8n.ps1 import -Workflow report
.\scripts\n8n.ps1 publish -Workflow health
.\scripts\n8n.ps1 publish -Workflow report
.\scripts\n8n.ps1 start
```

Configure o proprietário no [editor local](http://127.0.0.1:5678/) ao acessá-lo pela primeira vez. As versões importadas são inativas. O comando `publish` registra o gatilho na instância local. `Ctrl+C` para o processo no terminal. Depois de parar, execute `start` para recuperar os workflows publicados e o histórico no mesmo SQLite. `import` pode substituir o workflow com o mesmo ID. Para alterar um fluxo pela CLI, pare o processo, importe, publique e inicie novamente. Para suspender um gatilho pela CLI, use `unpublish -Workflow health` ou `unpublish -Workflow report` com o processo parado.

## Workflows

| Workflow exportável | Gatilho | Operação |
| --- | --- | --- |
| [Saúde da API local](../workflows/nexus-health.json) | Cron no início de cada minuto | Consulta `GET /api/health`. Veja sucesso, código de falha ou timeout em **Executions**. |
| [Executive Report local](../workflows/nexus-office-report.json) | `GET /webhook/nexus-office-report` | Entrega o JSON atualizado de `GET /api/office/report`. |

Os dois arquivos podem ser importados pelo editor do n8n. O relatório mantém as respostas fora do histórico de payloads. O n8n mantém até sete dias e mil execuções de histórico de acordo com a rotina de limpeza. Os workflows usam apenas URLs de loopback fixas e não seguem redirecionamentos.

## Verificar

Em outro terminal, na pasta do NEXUS, consulte o estado da instância e acione o webhook publicado.

```powershell
.\scripts\n8n.ps1 status
Invoke-RestMethod 'http://127.0.0.1:5678/webhook/nexus-office-report' -TimeoutSec 15
```

Em **Executions**, verifique que **Saúde da API local** executou no minuto seguinte. Depois de reiniciar o n8n, repita a consulta do webhook e confira a próxima execução agendada. Para backup local, pare o n8n e copie a pasta `data/n8n/.n8n` inteira para armazenamento local protegido. Ela inclui o SQLite e a chave da instância. Para recuperar a instância, use a mesma pasta com o serviço parado e inicie o n8n.

Referências oficiais sobre [CLI](https://docs.n8n.io/deploy/host-n8n/configure-n8n/use-the-command-line.md), [configuração de banco](https://docs.n8n.io/deploy/host-n8n/configure-n8n/basic-configuration/use-environment-variables/database.md) e [fuso horário](https://docs.n8n.io/deploy/host-n8n/configure-n8n/basic-configuration/use-environment-variables/timezone-and-localization.md).
