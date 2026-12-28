"""Cliente da API REST do SAPL da Assembleia Legislativa do Estado do Amazonas (ALEAM).

Base: https://sapl.al.am.leg.br/api/  (Django REST Framework, somente leitura, sem autenticação)

Só usa a biblioteca padrão do Python. O servidor da ALEAM limita a taxa de requisições
(responde 503/504 após poucas chamadas seguidas); por isso o cliente espaça as chamadas
e repete automaticamente com recuo exponencial.
"""
from __future__ import annotations

import json
import os
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterator

BASE_URL = os.environ.get("SAPL_ALEAM_URL", "https://sapl.al.am.leg.br").rstrip("/")
USER_AGENT = "sapl-aleam-client/1.0 (consulta legislativa)"

# Tabelas de referência da ALEAM (conferidas na API em 12/2026).
# Ficam aqui como atalho; o cliente pode recarregá-las com tipos_materia()/tipos_norma().
TIPOS_MATERIA = {
    "PL": 1, "PRL": 2, "REQ": 3, "PLC": 5, "PDL": 6, "IND": 8, "VET": 9,
    "PEC": 10, "OFI": 11, "MSGOV": 14, "DEN": 15, "REP": 16,
}
TIPOS_NORMA = {
    "LEI": 1, "LC": 2, "DL": 3, "RL": 4, "LPR": 5, "ECE": 6, "VET": 7,
    "CE": 8, "LD": 9, "RI": 10,
}
RESULTADOS_VOTACAO = {1: "Aprovado", 2: "Rejeitado", 3: "Retirado de Pauta"}
RESULTADO_POR_NOME = {"aprovado": 1, "rejeitado": 2, "retirado": 3}


class SaplError(RuntimeError):
    pass


def _resolve_tipo(valor: str | int | None, tabela: dict[str, int]) -> int | None:
    if valor in (None, ""):
        return None
    if isinstance(valor, int) or str(valor).isdigit():
        return int(valor)
    sigla = str(valor).upper()
    if sigla not in tabela:
        raise SaplError(f"Tipo desconhecido: {valor!r}. Use um de: {', '.join(tabela)}")
    return tabela[sigla]


class SaplAleam:
    """Acesso de leitura ao SAPL da ALEAM."""

    def __init__(
        self,
        base_url: str = BASE_URL,
        intervalo_min: float = float(os.environ.get("SAPL_ALEAM_INTERVALO", "1.5")),
        tentativas: int = 6,
        timeout: float = 45.0,
    ) -> None:
        self.api = base_url + "/api"
        self.site = base_url
        self.intervalo_min = intervalo_min
        self.tentativas = tentativas
        self.timeout = timeout
        self._ultimo = 0.0
        self._lock = threading.Lock()
        self._cache: dict[str, Any] = {}

    # ------------------------------------------------------------------ HTTP
    def _esperar_vez(self) -> None:
        with self._lock:
            falta = self.intervalo_min - (time.monotonic() - self._ultimo)
            if falta > 0:
                time.sleep(falta)
            self._ultimo = time.monotonic()

    def get(self, caminho: str, params: dict[str, Any] | None = None) -> Any:
        """GET em /api/<caminho>/ com repetição automática em 429/5xx."""
        caminho = caminho.strip("/")
        limpos = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        url = f"{self.api}/{caminho}/"
        if limpos:
            url += "?" + urllib.parse.urlencode(limpos)
        if url in self._cache:
            return self._cache[url]

        espera = 4.0
        ultimo_erro: Exception | None = None
        for _ in range(self.tentativas):
            self._esperar_vez()
            req = urllib.request.Request(
                url, headers={"Accept": "application/json", "User-Agent": USER_AGENT}
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    dados = json.loads(resp.read().decode("utf-8"))
                    if caminho.startswith(("materia/tipo", "norma/tipo", "sessao/tipo")):
                        self._cache[url] = dados
                    return dados
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise SaplError(f"Não encontrado: {url}") from e
                if e.code not in (429, 500, 502, 503, 504):
                    raise SaplError(f"HTTP {e.code} em {url}") from e
                ultimo_erro = e
                retry_after = e.headers.get("Retry-After") if e.headers else None
                if retry_after and retry_after.isdigit():
                    espera = max(espera, float(retry_after))
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                ultimo_erro = e
            time.sleep(espera + random.uniform(0, 1.5))
            espera = min(espera * 2, 60)
        raise SaplError(f"Falha após {self.tentativas} tentativas em {url}: {ultimo_erro}")

    def listar(self, caminho: str, params: dict[str, Any] | None = None,
               limite: int | None = 50, page_size: int = 50) -> tuple[list[dict], int]:
        """Lista resultados paginados. Retorna (itens, total_no_servidor)."""
        params = dict(params or {})
        if limite is not None:
            page_size = min(page_size, max(limite, 1))
        params["page_size"] = page_size
        itens: list[dict] = []
        pagina, total = 1, 0
        while True:
            params["page"] = pagina
            dados = self.get(caminho, params)
            total = dados.get("pagination", {}).get("total_entries", 0)
            itens.extend(dados.get("results", []))
            if limite is not None and len(itens) >= limite:
                return itens[:limite], total
            if not dados.get("pagination", {}).get("next_page"):
                return itens, total
            pagina += 1

    def iterar(self, caminho: str, params: dict[str, Any] | None = None,
               page_size: int = 100) -> Iterator[dict]:
        """Itera por todas as páginas (útil para exportações completas)."""
        params = dict(params or {}, page_size=page_size)
        pagina = 1
        while True:
            params["page"] = pagina
            dados = self.get(caminho, params)
            yield from dados.get("results", [])
            if not dados.get("pagination", {}).get("next_page"):
                return
            pagina += 1

    def detalhe(self, caminho: str, id_: int) -> dict:
        return self.get(f"{caminho.strip('/')}/{int(id_)}")

    # ------------------------------------------------------- referência
    def tipos_materia(self) -> list[dict]:
        return self.listar("materia/tipomaterialegislativa", limite=None, page_size=100)[0]

    def tipos_norma(self) -> list[dict]:
        return self.listar("norma/tiponormajuridica", limite=None, page_size=100)[0]

    # ----------------------------------------------------------- normas
    def buscar_normas(self, texto: str | None = None, tipo: str | int | None = None,
                      numero: str | int | None = None, ano: int | None = None,
                      data_inicio: str | None = None, data_fim: str | None = None,
                      limite: int = 20) -> tuple[list[dict], int]:
        """Normas jurídicas (leis, decretos legislativos, resoluções...), mais recentes primeiro."""
        params = {
            "ementa__icontains": texto,
            "tipo": _resolve_tipo(tipo, TIPOS_NORMA),
            "numero": numero,
            "ano": ano,
            "data__gte": data_inicio,
            "data__lte": data_fim,
            "o": "-data",
        }
        return self.listar("norma/normajuridica", params, limite)

    def norma(self, id_: int) -> dict:
        return self.detalhe("norma/normajuridica", id_)

    def normas_da_materia(self, materia_id: int) -> list[dict]:
        return self.listar("norma/normajuridica", {"materia": materia_id}, limite=None)[0]

    # ---------------------------------------------------------- matérias
    def buscar_materias(self, texto: str | None = None, tipo: str | int | None = None,
                        numero: int | None = None, ano: int | None = None,
                        em_tramitacao: bool | None = None,
                        data_inicio: str | None = None, data_fim: str | None = None,
                        limite: int = 20) -> tuple[list[dict], int]:
        """Matérias legislativas (projetos, PECs, requerimentos...), mais recentes primeiro."""
        params = {
            "ementa__icontains": texto,
            "tipo": _resolve_tipo(tipo, TIPOS_MATERIA),
            "numero": numero,
            "ano": ano,
            "em_tramitacao": None if em_tramitacao is None else str(em_tramitacao).lower(),
            "data_apresentacao__gte": data_inicio,
            "data_apresentacao__lte": data_fim,
            "o": "-data_apresentacao",
        }
        return self.listar("materia/materialegislativa", params, limite)

    def materia(self, id_: int) -> dict:
        return self.detalhe("materia/materialegislativa", id_)

    def tramitacoes(self, materia_id: int, limite: int | None = None) -> list[dict]:
        return self.listar("materia/tramitacao",
                           {"materia": materia_id, "o": "-data_tramitacao"}, limite)[0]

    def autorias(self, materia_id: int) -> list[dict]:
        return self.listar("materia/autoria", {"materia": materia_id}, limite=None)[0]

    # ---------------------------------------------------------- votações
    def votacoes(self, data_inicio: str | None = None, data_fim: str | None = None,
                 resultado: str | int | None = None, materia_id: int | None = None,
                 limite: int = 20) -> tuple[list[dict], int]:
        """Registros de votação em plenário (o que foi votado na Casa), mais recentes primeiro.

        data_* no formato AAAA-MM-DD. resultado: 'aprovado', 'rejeitado', 'retirado' ou id.
        """
        if isinstance(resultado, str) and not resultado.isdigit():
            resultado = RESULTADO_POR_NOME.get(resultado.lower().split()[0])
        if data_fim and len(data_fim) == 10:
            data_fim += "T23:59:59"
        params = {
            "data_hora__gte": data_inicio,
            "data_hora__lte": data_fim,
            "tipo_resultado_votacao": resultado,
            "materia": materia_id,
            "o": "-data_hora",
        }
        return self.listar("sessao/registrovotacao", params, limite)

    def votos_nominais(self, votacao_id: int) -> list[dict]:
        """Voto de cada parlamentar em um registro de votação."""
        return self.listar("sessao/votoparlamentar", {"votacao": votacao_id}, limite=None)[0]

    def parlamentar(self, id_: int) -> dict:
        return self.detalhe("parlamentares/parlamentar", id_)

    def sessoes(self, data_inicio: str | None = None, data_fim: str | None = None,
                limite: int = 20) -> tuple[list[dict], int]:
        params = {"data_inicio__gte": data_inicio, "data_inicio__lte": data_fim,
                  "o": "-data_inicio"}
        return self.listar("sessao/sessaoplenaria", params, limite)

    # ------------------------------------------------- consultas compostas
    def votacoes_detalhadas(self, incluir_norma: bool = True, **filtros) -> tuple[list[dict], int]:
        """Votações já combinadas com a matéria votada e, se houver, a norma gerada."""
        regs, total = self.votacoes(**filtros)
        saida = []
        for r in regs:
            item = resumo_votacao(r)
            if r.get("materia"):
                m = self.materia(r["materia"])
                item["materia"] = resumo_materia(m, self.site)
                if incluir_norma:
                    item["normas_geradas"] = [resumo_norma(n) for n in
                                              self.normas_da_materia(r["materia"])]
            saida.append(item)
        return saida, total

    def ficha_materia(self, materia_id: int, com_votos_nominais: bool = False) -> dict:
        """Matéria + votações em plenário + normas geradas + últimas tramitações."""
        m = self.materia(materia_id)
        ficha = resumo_materia(m, self.site)
        ficha["observacao"] = m.get("observacao") or ""
        sufixo = " - " + (m.get("__str__") or "")
        ficha["autores"] = []
        for a in self.autorias(materia_id):
            nome = (a.get("__str__") or "").removeprefix("Autoria: ")
            ficha["autores"].append(nome[: -len(sufixo)] if nome.endswith(sufixo) else nome)
        votos = self.votacoes(materia_id=materia_id, limite=50)[0]
        ficha["votacoes"] = []
        for v in votos:
            rv = resumo_votacao(v)
            if com_votos_nominais:
                rv["votos"] = [resumo_voto(x) for x in self.votos_nominais(v["id"])]
            ficha["votacoes"].append(rv)
        ficha["normas_geradas"] = [resumo_norma(n) for n in self.normas_da_materia(materia_id)]
        ficha["ultimas_tramitacoes"] = [
            {"data": t.get("data_tramitacao"), "texto": t.get("texto"),
             "status": t.get("status")} for t in self.tramitacoes(materia_id, limite=5)
        ]
        return ficha


# ------------------------------------------------------------- formatação
def _absoluto(url: str | None) -> str | None:
    if url and url.startswith("http://sapl.al.am.leg.br"):
        return "https://" + url[len("http://"):]
    return url


def resumo_norma(n: dict) -> dict:
    return {
        "id": n.get("id"),
        "norma": n.get("__str__"),
        "ementa": n.get("ementa"),
        "data": n.get("data"),
        "publicacao": n.get("veiculo_publicacao"),
        "materia_origem_id": n.get("materia"),
        "texto_integral": _absoluto(n.get("texto_integral")),
        "link": f"{BASE_URL}/norma/{n.get('id')}",
    }


def resumo_materia(m: dict, site: str = BASE_URL) -> dict:
    return {
        "id": m.get("id"),
        "materia": m.get("__str__"),
        "ementa": m.get("ementa"),
        "apresentacao": m.get("data_apresentacao"),
        "em_tramitacao": m.get("em_tramitacao"),
        "texto_original": _absoluto(m.get("texto_original")),
        "link": f"{site}/materia/{m.get('id')}",
    }


def resumo_votacao(v: dict) -> dict:
    return {
        "id": v.get("id"),
        "descricao": v.get("__str__"),
        "resultado": RESULTADOS_VOTACAO.get(v.get("tipo_resultado_votacao"),
                                            v.get("tipo_resultado_votacao")),
        "data_hora": v.get("data_hora"),
        "sim": v.get("numero_votos_sim"),
        "nao": v.get("numero_votos_nao"),
        "abstencoes": v.get("numero_abstencoes"),
        "materia_id": v.get("materia"),
        "observacao": v.get("observacao") or "",
    }


def resumo_voto(x: dict) -> dict:
    s = x.get("__str__", "")
    nome = s.rsplit("Parlamentar:", 1)[-1].strip() if "Parlamentar:" in s else x.get("parlamentar")
    return {"parlamentar": nome, "voto": x.get("voto")}
