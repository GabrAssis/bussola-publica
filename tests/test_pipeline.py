"""pipeline.main() com banco e notebooks falsos: quem pode ser pulado, qual janela chega aos notebooks e o status final."""
import os
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pipeline  # noqa: E402


class BrutoVelho(unittest.TestCase):
    def test_bruto_anterior_a_ultima_carga_e_recusado(self):                                                        # 6ª rodada
        self.assertTrue(pipeline.bruto_velho(1000, 2000))
        self.assertFalse(pipeline.bruto_velho(2000, 1000))
        self.assertFalse(pipeline.bruto_velho(1000, None))


class Resultado:
    def __init__(self, valor=None, linhas=()):
        self.valor, self.linhas = valor, linhas

    def scalar(self):
        return self.valor

    def all(self):
        return list(self.linhas)


class Banco:
    """Responde só às consultas que o pipeline faz; guarda o que foi gravado."""
    def __init__(self, ja_rodou=0, historico=()):
        self.ja_rodou, self.historico, self.gravado = ja_rodou, historico, []

    def begin(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        s = str(sql)
        if s.startswith("insert into pipeline_execucoes"):
            self.gravado.append(("insert", params))
            return Resultado(99)
        if "set status = :s" in s:
            self.gravado.append(("fim", params))
        if "count(*) from pipeline_execucoes" in s:
            return Resultado(self.ja_rodou)
        if "janela_inicio" in s:
            return Resultado(linhas=self.historico)
        if "as hoje" in s:
            return Resultado(date(2026, 12, 14))
        return Resultado(None)


class Main(unittest.TestCase):
    def rodar(self, *args, banco=None, falha=None):
        banco = banco or Banco()
        executar = mock.Mock(side_effect=falha)
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(sys, "argv", ["pipeline.py", *args]), \
                mock.patch.object(pipeline, "load_dotenv"), mock.patch.object(pipeline, "engine", return_value=banco), \
                mock.patch.object(pipeline, "aplicar_schema"), mock.patch.object(pipeline, "executar", executar), \
                mock.patch.object(pipeline.Path, "mkdir"), mock.patch("traceback.print_exc"), mock.patch("builtins.print"):
            os.environ.pop("DATA_FIM", None)
            codigo = pipeline.main()
            return codigo, executar.call_count, os.environ.get("DIAS"), os.environ.get("DATA_FIM"), banco

    def test_cron_nao_repete_carga_ja_feita(self):
        codigo, etapas, *_ = self.rodar("--dias", "3", "--se-nao-rodou-hoje", "--origem", "agendado", banco=Banco(ja_rodou=1))
        self.assertEqual((codigo, etapas), (0, 0))

    def test_manual_e_n8n_rodam_mesmo_com_carga_do_dia(self):           # regressão de 14/12/2026
        for origem in ("manual", "n8n"):
            _, etapas, *_ = self.rodar("--dias", "3", "--origem", origem, banco=Banco(ja_rodou=1))
            self.assertEqual(etapas, len(pipeline.ETAPAS), origem)

    def test_automatica_recupera_e_manual_respeita_a_janela(self):
        hist = [(date(2026, 11, 1), date(2026, 12, 4), date(2026, 12, 4), True)]
        self.assertEqual(self.rodar("--dias", "3", "--origem", "n8n", banco=Banco(historico=hist))[2], "11")
        self.assertEqual(self.rodar("--dias", "3", "--origem", "manual", banco=Banco(historico=hist))[2], "3")

    def test_pendencia_longa_define_o_fim_da_janela(self):
        hist = [(date(2026, 1, 1), date(2026, 2, 1), date(2026, 2, 1), True)]
        _, _, dias, fim, _ = self.rodar("--dias", "3", "--origem", "agendado", banco=Banco(historico=hist))
        self.assertEqual((dias, fim), ("90", "2026-05-01"))

    def test_falha_num_notebook_vira_erro(self):
        codigo, _, _, _, banco = self.rodar("--dias", "3", falha=RuntimeError("API fora"))
        self.assertEqual(codigo, 1)
        self.assertEqual(banco.gravado[-1][1]["s"], "erro")

    def test_erro_gravado_comeca_pela_causa_e_sem_cores(self):                               # 5ª rodada: execução 52
        texto = pipeline.descrever_erro(ValueError("\x1b[31mrastro\x1b[39m\n\x1b[31mRateLimitError\x1b[39m: sem créditos\n"))
        self.assertEqual(texto.splitlines()[0], "RateLimitError: sem créditos")
        self.assertNotIn("\x1b", texto)
        sql = pipeline.descrever_erro(ValueError("OperationalError: conexão caiu\n[SQL: insert]\n(Background on this error at: https://x)"))
        self.assertEqual(sql.splitlines()[0], "OperationalError: conexão caiu")

    def test_conexao_que_cai_tenta_mais_uma_vez_e_outro_erro_nao(self):                      # 5ª rodada: execução 54
        queda = RuntimeError("OperationalError: server closed the connection unexpectedly")
        with mock.patch.object(pipeline, "executar", side_effect=[queda, None]) as executar, mock.patch.object(pipeline.time, "sleep"), \
                mock.patch("builtins.print"):
            pipeline.executar_com_reserva("03.ipynb", Path("."))
            self.assertEqual(executar.call_count, 2)
        with mock.patch.object(pipeline, "executar", side_effect=ValueError("429 sem créditos")) as executar:
            with self.assertRaises(ValueError):
                pipeline.executar_com_reserva("04.ipynb", Path("."))
            self.assertEqual(executar.call_count, 1)

    def test_senha_do_leitor_so_vale_para_o_projeto_do_readme(self):                        # 10ª do Codex: um fork herdava a senha daqui
        linha = "postgresql://leitor.abc123:publica-1@host:5432/postgres"
        self.assertEqual(pipeline.senha_publicada("postgresql://postgres.abc123:x@host:5432/postgres", linha), "publica-1")
        self.assertIsNone(pipeline.senha_publicada("postgresql://postgres.outro9:x@host:5432/postgres", linha))

    def test_tabela_ocupada_tenta_de_novo_e_nao_espera_para_sempre(self):                    # 4ª rodada: a senha pública podia travar a carga
        ocupada = pipeline.psycopg.errors.LockNotAvailable("canceling statement due to lock timeout")
        for efeito, vezes, passa in (([ocupada, None], 2, True), ([ocupada] * 3, 3, False)):
            with mock.patch.object(pipeline, "_aplicar_sql", side_effect=efeito) as aplicar, mock.patch("time.sleep"), mock.patch("builtins.print"):
                if passa:
                    pipeline.aplicar_schema(Banco())
                else:
                    with self.assertRaises(pipeline.psycopg.errors.LockNotAvailable):
                        pipeline.aplicar_schema(Banco())
                self.assertEqual(aplicar.call_count, vezes)


if __name__ == "__main__":
    unittest.main()
