"""Recuperação de cargas: os cenários apontados nas auditorias e uma varredura de históricos aleatórios."""
import random
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from recuperacao import MAX_DIAS, Carga, primeiro_dia_aberto, proxima_janela  # noqa: E402

HOJE = date(2026, 12, 14)


def d(n):
    return HOJE - timedelta(days=n)


def carga(ini, fim, completa=True, executada=None):
    """ini e fim em dias atrás; por padrão a carga rodou no último dia da janela."""
    return Carga(d(ini), d(fim), d(fim if executada is None else executada), completa)


def operar(cargas, dias, completa=lambda janela: True):
    """Roda uma carga automática por dia, a partir de HOJE, e devolve as janelas escolhidas."""
    cargas, janelas = list(cargas), []
    for n in range(dias):
        hoje = HOJE + timedelta(days=n)
        j = proxima_janela(cargas, hoje, 3)
        janelas.append(j)
        cargas.append(Carga(j.fim - timedelta(days=j.dias - 1), j.fim, hoje, completa(j)))
    return cargas, janelas


class Recuperacao(unittest.TestCase):
    def test_periodo_antigo_que_sempre_da_erro_nao_bloqueia_hoje(self):   # 3ª rodada
        antiga = [carga(400, 300), carga(150, 100, completa=False)]
        _, janelas = operar(antiga, 6, completa=lambda j: j.fim >= HOJE)
        self.assertGreaterEqual(sum(j.fim >= HOJE for j in janelas), 3)

    def test_sem_historico_usa_a_janela_pedida(self):
        self.assertEqual(proxima_janela([], HOJE, 3)[:2], (HOJE, 3))

    def test_rotina_diaria_nao_amplia(self):
        self.assertEqual(proxima_janela([carga(31, 1)], HOJE, 3)[:2], (HOJE, 3))

    def test_parada_curta_amplia_ate_a_ultima_carga(self):
        self.assertEqual(proxima_janela([carga(40, 10)], HOJE, 3)[:2], (HOJE, 11))

    def test_ultimo_dia_da_carga_continua_aberto(self):
        # a carga das 6h não viu o resto do dia: a seguinte, mesmo começando no dia depois, não fecha aquele dia
        self.assertEqual(primeiro_dia_aberto([carga(30, 10), carga(9, 0)], HOJE), d(10))

    def test_lacuna_entre_cargas_completas(self):                       # 8ª auditoria
        self.assertEqual(primeiro_dia_aberto([carga(60, 30), carga(2, 0)], HOJE), d(30))

    def test_parcial_reabre_e_completa_posterior_fecha(self):
        base = [carga(30, 1), carga(5, 1, completa=False)]
        self.assertEqual(primeiro_dia_aberto(base, HOJE), d(5))
        self.assertEqual(primeiro_dia_aberto(base + [carga(6, 0)], HOJE), HOJE)

    def test_parcial_que_cruza_90_dias_termina(self):                   # 7ª auditoria
        cargas, _ = operar([carga(400, 300), carga(150, 31, completa=False)], 12)
        hoje = HOJE + timedelta(days=12)
        self.assertGreaterEqual(primeiro_dia_aberto(cargas, hoje), hoje - timedelta(days=1))

    def test_falha_persistente_no_periodo_antigo_nao_bloqueia_o_presente(self):
        _, janelas = operar([carga(400, 300)], 10, completa=lambda j: j.fim > d(100))
        recentes = [j.fim == HOJE + timedelta(days=n) for n, j in enumerate(janelas)]
        self.assertTrue(all(a or b for a, b in zip(recentes, recentes[1:])), recentes)

    def test_historicos_aleatorios_sempre_convergem(self):
        rnd = random.Random(42)
        for caso in range(300):
            cargas = []
            for _ in range(rnd.randint(1, 8)):
                fim = rnd.randint(0, 300)
                cargas.append(carga(fim + rnd.randint(0, 89), fim, rnd.random() < 0.6))
            cargas, janelas = operar(sorted(cargas, key=lambda c: c.executada_em), 20)
            hoje = HOJE + timedelta(days=20)
            with self.subTest(caso=caso):
                self.assertTrue(all(1 <= j.dias <= MAX_DIAS for j in janelas))
                self.assertGreaterEqual(primeiro_dia_aberto(cargas, hoje), hoje - timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
