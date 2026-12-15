"""Qual janela a próxima carga automática deve buscar. Função pura: sem banco e sem relógio, testada em tests/.

Regra única, dia a dia, repassando as execuções na ordem em que aconteceram:
  - carga COMPLETA fecha os dias da janela dela, menos o último (a carga das 6h só viu o último dia até as 6h);
  - carga PARCIAL (alguma chamada da API falhou) ou que terminou em ERRO reabre todos os dias da janela dela;
  - a próxima carga começa no 1º dia que ficou aberto, desde o início do histórico.
Parada longa, lacuna entre cargas e parcial que cruza o limite de 90 dias são casos dessa mesma regra.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import NamedTuple

MAX_DIAS = 90


class Carga(NamedTuple):
    inicio: date
    fim: date
    executada_em: date
    completa: bool


class Janela(NamedTuple):
    fim: date
    dias: int
    motivo: str


def primeiro_dia_aberto(cargas: list[Carga], hoje: date) -> date | None:
    """`cargas` na ordem em que rodaram. None quando ainda não há histórico."""
    if not cargas:
        return None
    fechados: set[date] = set()
    for c in cargas:
        dias = {c.inicio + timedelta(days=n) for n in range((c.fim - c.inicio).days + 1)}
        fechados = fechados | (dias - {c.fim}) if c.completa else fechados - dias
    dia = min(c.inicio for c in cargas)
    while dia < hoje and dia in fechados:
        dia += timedelta(days=1)
    return dia


def proxima_janela(cargas: list[Carga], hoje: date, dias_pedidos: int) -> Janela:
    normal = Janela(hoje, dias_pedidos, "")
    aberto = primeiro_dia_aberto(cargas, hoje)
    if aberto is None:
        return normal
    necessarios = (hoje - aberto).days + 1
    if necessarios <= dias_pedidos:
        return normal
    if necessarios <= MAX_DIAS:
        return Janela(hoje, necessarios, f"Pendente desde {aberto}: janela ampliada de {dias_pedidos} para {necessarios} dias")
    # Pendência maior que o limite: busca os 90 dias mais antigos, alternando com a janela recente. Sem alternar, uma
    # falha persistente da API num período antigo impediria para sempre a carga dos dados de hoje.
    if cargas[-1].fim < cargas[-1].executada_em:
        return Janela(hoje, dias_pedidos, f"Pendência longa desde {aberto}: esta execução busca os dias recentes; a próxima volta ao período antigo")
    fim = aberto + timedelta(days=MAX_DIAS - 1)
    return Janela(fim, MAX_DIAS, f"Pendência longa desde {aberto}: esta execução cobre {aberto} a {fim}")
