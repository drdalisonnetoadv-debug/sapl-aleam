"""Linha de comando: python -m sapl_aleam <comando> ...  (use --json para saída bruta)."""
from __future__ import annotations

import argparse
import json
import sys

from .client import (SaplAleam, SaplError, TIPOS_MATERIA, TIPOS_NORMA,
                     resumo_materia, resumo_norma)


def _saida(obj, como_json: bool, linhas) -> None:
    if como_json:
        json.dump(obj, sys.stdout, ensure_ascii=False, indent=2)
        print()
    else:
        for l in linhas:
            print(l)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="sapl_aleam", description="Consultas ao SAPL da ALEAM")
    p.add_argument("--json", action="store_true", help="saída em JSON")
    sub = p.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("normas", help="buscar normas jurídicas")
    n.add_argument("texto", nargs="?", help="trecho da ementa")
    n.add_argument("--tipo", help="sigla: " + ", ".join(TIPOS_NORMA))
    n.add_argument("--numero"); n.add_argument("--ano", type=int)
    n.add_argument("--de", help="data inicial AAAA-MM-DD"); n.add_argument("--ate")
    n.add_argument("--limite", type=int, default=20)

    m = sub.add_parser("materias", help="buscar matérias / projetos")
    m.add_argument("texto", nargs="?")
    m.add_argument("--tipo", help="sigla: " + ", ".join(TIPOS_MATERIA))
    m.add_argument("--numero", type=int); m.add_argument("--ano", type=int)
    m.add_argument("--tramitando", action="store_true", help="só em tramitação")
    m.add_argument("--de"); m.add_argument("--ate")
    m.add_argument("--limite", type=int, default=20)

    v = sub.add_parser("votacoes", help="o que foi votado em plenário")
    v.add_argument("--de"); v.add_argument("--ate")
    v.add_argument("--resultado", choices=["aprovado", "rejeitado", "retirado"])
    v.add_argument("--limite", type=int, default=20)
    v.add_argument("--sem-norma", action="store_true", help="não buscar a norma gerada (mais rápido)")

    f = sub.add_parser("ficha", help="ficha completa de uma matéria")
    f.add_argument("materia_id", type=int)
    f.add_argument("--nominal", action="store_true", help="incluir voto de cada deputado")

    a = p.parse_args(argv)
    api = SaplAleam()
    try:
        if a.cmd == "normas":
            itens, total = api.buscar_normas(a.texto, a.tipo, a.numero, a.ano, a.de, a.ate, a.limite)
            r = [resumo_norma(x) for x in itens]
            _saida({"total": total, "itens": r}, a.json,
                   [f"{total} norma(s) encontradas; exibindo {len(r)}"] +
                   [f"\n• {x['norma']}  [{x['data']}]\n  {x['ementa']}\n  {x['texto_integral'] or x['link']}" for x in r])
        elif a.cmd == "materias":
            itens, total = api.buscar_materias(a.texto, a.tipo, a.numero, a.ano,
                                               True if a.tramitando else None, a.de, a.ate, a.limite)
            r = [resumo_materia(x) for x in itens]
            _saida({"total": total, "itens": r}, a.json,
                   [f"{total} matéria(s) encontradas; exibindo {len(r)}"] +
                   [f"\n• [{x['id']}] {x['materia']}  (apres. {x['apresentacao']})\n  {x['ementa']}\n  {x['link']}" for x in r])
        elif a.cmd == "votacoes":
            r, total = api.votacoes_detalhadas(not a.sem_norma, data_inicio=a.de, data_fim=a.ate,
                                               resultado=a.resultado, limite=a.limite)
            linhas = [f"{total} votação(ões) no período; exibindo {len(r)}"]
            for x in r:
                mt = x.get("materia") or {}
                linhas.append(f"\n• {x['data_hora'][:16].replace('T', ' ')}  {x['resultado'].upper()}"
                              f"  (sim {x['sim']} · não {x['nao']} · abst. {x['abstencoes']})"
                              f"\n  [{mt.get('id')}] {mt.get('materia')}\n  {mt.get('ementa')}")
                for nn in x.get("normas_geradas", []):
                    linhas.append(f"  → gerou: {nn['norma']}  {nn['texto_integral'] or nn['link']}")
            _saida({"total": total, "itens": r}, a.json, linhas)
        elif a.cmd == "ficha":
            fc = api.ficha_materia(a.materia_id, a.nominal)
            linhas = [f"{fc['materia']}  (apres. {fc['apresentacao']})", fc["ementa"] or "",
                      f"Autoria: {'; '.join(fc['autores']) or '—'}",
                      f"Em tramitação: {'sim' if fc['em_tramitacao'] else 'não'}",
                      f"Texto: {fc['texto_original'] or '—'}", f"Página: {fc['link']}", "", "Votações:"]
            for x in fc["votacoes"] or []:
                linhas.append(f"  {x['data_hora'][:10]}  {x['resultado']}  (sim {x['sim']} · não {x['nao']} · abst. {x['abstencoes']})")
                for vt in x.get("votos", []):
                    linhas.append(f"      {vt['voto']:<10} {vt['parlamentar']}")
            if not fc["votacoes"]:
                linhas.append("  nenhuma votação registrada")
            linhas += ["", "Normas geradas:"] + ([f"  {nn['norma']}  {nn['texto_integral'] or nn['link']}"
                                                 for nn in fc["normas_geradas"]] or ["  nenhuma"])
            linhas += ["", "Últimas tramitações:"] + [f"  {t['data']}  {(t['texto'] or '')[:120]}"
                                                     for t in fc["ultimas_tramitacoes"]]
            _saida(fc, a.json, linhas)
    except SaplError as e:
        print(f"erro: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
