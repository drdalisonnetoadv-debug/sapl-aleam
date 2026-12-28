"""Conexão de consulta ao SAPL da ALEAM (Assembleia Legislativa do Estado do Amazonas)."""
from .client import (SaplAleam, SaplError, TIPOS_MATERIA, TIPOS_NORMA, RESULTADOS_VOTACAO,
                     resumo_materia, resumo_norma, resumo_votacao, resumo_voto)

__all__ = ["SaplAleam", "SaplError", "TIPOS_MATERIA", "TIPOS_NORMA", "RESULTADOS_VOTACAO",
           "resumo_materia", "resumo_norma", "resumo_votacao", "resumo_voto"]
