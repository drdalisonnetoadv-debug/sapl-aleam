# sapl-aleam

Conexão de consulta ao **SAPL da Assembleia Legislativa do Estado do Amazonas (ALEAM)**,
<https://sapl.al.am.leg.br>, para pesquisar **normas jurídicas**, **matérias/projetos** e
**o que foi votado em plenário** (placar, voto nominal e a norma gerada).

São três formas de uso, todas sobre o mesmo cliente:

| Camada | Arquivo | Uso |
|---|---|---|
| Biblioteca Python (só a biblioteca padrão) | `sapl_aleam/client.py` | `from sapl_aleam import SaplAleam` |
| Linha de comando | `sapl_aleam/cli.py` | `python -m sapl_aleam ...` |
| Servidor MCP (para o Claude) | `sapl_aleam/mcp_server.py` | `python -m sapl_aleam.mcp_server` |

## Linha de comando

```bash
# O que foi votado em plenário desde 15/12/2026, com a norma que cada matéria gerou
python -m sapl_aleam votacoes --de 2026-12-15 --limite 10

# Só os rejeitados de 2026
python -m sapl_aleam votacoes --de 2026-01-01 --resultado rejeitado

# Normas: leis ordinárias de dezembro/2026; ou busca na ementa
python -m sapl_aleam normas --tipo LEI --de 2026-12-01
python -m sapl_aleam normas "incentivos fiscais" --limite 5

# Matérias: projetos de lei de 2026 em tramitação que citam "saúde"
python -m sapl_aleam materias saúde --tipo PL --ano 2026 --tramitando

# Ficha de uma matéria (id do SAPL): autoria, votações, voto de cada deputado, norma, tramitação
python -m sapl_aleam ficha 185693 --nominal

# Qualquer comando aceita --json antes do subcomando
python -m sapl_aleam --json votacoes --de 2026-12-18
```

**Siglas de norma:** LEI, LC, DL, RL, LPR, ECE, CE, LD, RI, VET  
**Siglas de matéria:** PL, PLC, PEC, PDL, PRL, REQ, IND, VET, MSGOV, OFI, DEN, REP

## Biblioteca

```python
from sapl_aleam import SaplAleam

api = SaplAleam()
votos, total = api.votacoes_detalhadas(data_inicio="2026-12-01", resultado="aprovado", limite=20)
normas, total = api.buscar_normas("meio ambiente", tipo="LEI", ano=2026)
ficha = api.ficha_materia(185420, com_votos_nominais=True)

# Exportação completa (paginada) de qualquer endpoint:
for reg in api.iterar("sessao/registrovotacao", {"data_hora__year": 2026}):
    ...
```

## Servidor MCP (Claude Desktop / Claude Code)

```bash
pip install mcp
```

Configuração (`claude_desktop_config.json` ou `.mcp.json`):

```json
{
  "mcpServers": {
    "sapl-aleam": {
      "command": "python",
      "args": ["-m", "sapl_aleam.mcp_server"],
      "cwd": "/caminho/para/sapl-aleam"
    }
  }
}
```

Ferramentas expostas: `buscar_normas`, `buscar_materias`, `votacoes_plenario`,
`ficha_materia`, `consulta_bruta` (qualquer endpoint da API).

## Como os dados se ligam

```
sessao/registrovotacao  ── materia ──▶  materia/materialegislativa  ◀── materia ──  norma/normajuridica
   (placar, resultado,                    (projeto: ementa, PDF,                    (lei gerada: número,
    data e hora)                            tramitação, autoria)                      D.O.E., PDF)
        │
        └── votacao ──▶ sessao/votoparlamentar  (voto de cada deputado)
```

Resultados de votação na ALEAM: 1 = Aprovado, 2 = Rejeitado, 3 = Retirado de Pauta.

## Limite de taxa do servidor

O SAPL da ALEAM responde **503/504** quando recebe muitas chamadas seguidas. O cliente
espaça as requisições (padrão 1,5 s, ajustável com `SAPL_ALEAM_INTERVALO`) e repete com
recuo exponencial até 6 vezes. Por isso `votacoes` sem `--sem-norma` faz ~3 chamadas por
item: com 20 itens, conte cerca de 1 minuto. Para exportações grandes, aumente o intervalo.

Variáveis de ambiente: `SAPL_ALEAM_URL` (padrão `https://sapl.al.am.leg.br`),
`SAPL_ALEAM_INTERVALO` (segundos entre chamadas).
