"""Servidor MCP (stdio) para o Claude consultar o SAPL da ALEAM.

Executar:  python -m sapl_aleam.mcp_server
Requer o pacote `mcp` (pip install mcp). Funciona com mcp 1.x (FastMCP) e 2.x (MCPServer).
"""
from __future__ import annotations

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from .client import SaplAleam, resumo_materia, resumo_norma

INSTRUCOES = (
    "Consulta de leitura ao SAPL da Assembleia Legislativa do Estado do Amazonas (ALEAM). "
    "Datas no formato AAAA-MM-DD. Tipos de norma: LEI, LC, DL, RL, LPR, ECE, CE, LD, RI, VET. "
    "Tipos de matéria: PL, PLC, PEC, PDL, PRL, REQ, IND, VET, MSGOV, OFI. "
    "O servidor da ALEAM limita a taxa: prefira limites pequenos (até 20). "
    "Cite sempre o link oficial devolvido em cada item."
)

mcp = _Server("sapl-aleam", instructions=INSTRUCOES)
api = SaplAleam()


@mcp.tool()
def buscar_normas(texto: str | None = None, tipo: str | None = None, numero: str | None = None,
                  ano: int | None = None, data_inicio: str | None = None,
                  data_fim: str | None = None, limite: int = 10) -> dict:
    """Busca normas jurídicas estaduais do Amazonas (leis, leis complementares, decretos
    legislativos, resoluções, emendas à Constituição) pela ementa, tipo, número, ano ou data."""
    itens, total = api.buscar_normas(texto, tipo, numero, ano, data_inicio, data_fim, min(limite, 50))
    return {"total": total, "itens": [resumo_norma(x) for x in itens]}


@mcp.tool()
def buscar_materias(texto: str | None = None, tipo: str | None = None, numero: int | None = None,
                    ano: int | None = None, em_tramitacao: bool | None = None,
                    data_inicio: str | None = None, data_fim: str | None = None,
                    limite: int = 10) -> dict:
    """Busca matérias legislativas da ALEAM (projetos de lei, PECs, requerimentos, vetos...)
    pela ementa, tipo, número, ano, situação de tramitação ou data de apresentação."""
    itens, total = api.buscar_materias(texto, tipo, numero, ano, em_tramitacao,
                                       data_inicio, data_fim, min(limite, 50))
    return {"total": total, "itens": [resumo_materia(x) for x in itens]}


@mcp.tool()
def votacoes_plenario(data_inicio: str | None = None, data_fim: str | None = None,
                      resultado: str | None = None, limite: int = 10,
                      incluir_norma: bool = True) -> dict:
    """Lista o que foi votado em plenário na ALEAM, do mais recente ao mais antigo, com o
    placar, a matéria votada e a norma que ela gerou. resultado: aprovado, rejeitado ou retirado."""
    itens, total = api.votacoes_detalhadas(incluir_norma, data_inicio=data_inicio,
                                           data_fim=data_fim, resultado=resultado,
                                           limite=min(limite, 30))
    return {"total": total, "itens": itens}


@mcp.tool()
def ficha_materia(materia_id: int, votos_nominais: bool = False) -> dict:
    """Ficha completa de uma matéria: ementa, autoria, votações em plenário (com o voto de cada
    deputado, se votos_nominais=True), normas geradas e últimas tramitações."""
    return api.ficha_materia(materia_id, votos_nominais)


@mcp.tool()
def consulta_bruta(endpoint: str, filtros: dict | None = None, limite: int = 10) -> dict:
    """Consulta direta a qualquer endpoint da API do SAPL (ex.: 'parlamentares/parlamentar',
    'sessao/sessaoplenaria', 'comissoes/comissao') com filtros do Django REST Framework."""
    itens, total = api.listar(endpoint, filtros or {}, min(limite, 50))
    return {"total": total, "itens": itens}


if __name__ == "__main__":
    mcp.run()
