"""Funções puras dos notebooks 03 e 04, extraídas do código versionado."""
import ast
import hashlib
import json
import re
import unittest
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

NOTEBOOKS = Path(__file__).resolve().parent.parent / "notebooks"


def funcao(notebook, nome, **nomes):
    for c in json.loads((NOTEBOOKS / notebook).read_text(encoding="utf-8"))["cells"]:
        fonte = "".join(c["source"])
        if c["cell_type"] == "code" and f"def {nome}(" in fonte:
            no = next(n for n in ast.parse(fonte).body if isinstance(n, ast.FunctionDef) and n.name == nome)
            ns = {"np": np, "pd": pd, "hashlib": hashlib, "re": re, "date": date, "timedelta": timedelta, **nomes}
            exec(compile(ast.Module([no], []), notebook, "exec"), ns)
            return ns[nome]
    raise AssertionError(f"{nome} não encontrada em {notebook}")


def ids(*linhas):
    """Ids de lançamentos que partem de um modelo completo; cada argumento só diz o que muda."""
    modelo = {"id_deputado": 1, "codDocumento": "77", "numDocumento": "A1", "parcela": 0, "tipo_lancamento": "despesa", "ano": 2026,
              "mes": 9, "tipo_despesa": "TELEFONIA", "nome_fornecedor": "Fornecedor", "valor_documento": 10.5, "codLote": 5,
              "numRessarcimento": None, "data_documento": "2026-09-10", "cnpj_cpf_fornecedor": "123", "url_documento": None,
              "valor_liquido_api": 10.5, "valor_glosa": 0.0}
    df = pd.DataFrame([{**modelo, **linha} for linha in linhas])
    df["data_documento"] = pd.to_datetime(df["data_documento"])
    nb = "03_transformacao_carga.ipynb"
    return list(funcao(nb, "ids_despesas", como_inteiro=funcao(nb, "como_inteiro"))(df))


class Notebooks(unittest.TestCase):
    def test_so_votacao_completa_e_sem_rejeicao_e_reconciliada(self):
        f = funcao("03_transformacao_carga.ipynb", "votacoes_integras")
        self.assertEqual(f({"completa": 3, "com_rejeicao": 3, "vazia": 0}, {"completa": 3, "com_rejeicao": 2}), ["completa"])

    def test_resposta_vazia_da_api_nao_apaga_despesas(self):           # perda real de 15/12/2026 (execução 34)
        f = funcao("03_transformacao_carga.ipynb", "suspeita")
        self.assertTrue(f(0, 19) and f(0, 1) and f(4, 20))
        self.assertFalse(f(0, 0) or f(5, 0) or f(18, 19) or f(1, 3) or f(30, 20))

    def test_listagem_vazia_ou_cortada_deixa_a_carga_parcial(self):
        f = funcao("03_transformacao_carga.ipynb", "faltaram")
        self.assertEqual((f(range(100), []), f(range(100), range(50)), f(range(20), [])), (100, 50, 20))
        self.assertEqual((f([], []), f(range(100), range(93)), f(range(10), range(6))), (0, 0, 0))

    def test_rejeicao_que_pede_revisao(self):
        f = funcao("03_transformacao_carga.ipynb", "para_revisar")
        self.assertTrue(f("obrigatório nulo: ementa") and f("data fora do intervalo") and f("deputado fora da dimensão"))
        self.assertFalse(f("duplicado por ['id_deputado']") or f("valor_documento = 0"))

    def test_id_da_despesa_com_campos_vazios(self):                     # falha real da execução 31 (data_documento nula)
        vazios = {"data_documento": None, "codLote": None, "parcela": None, "valor_glosa": None, "nome_fornecedor": None}
        a, b, c = ids({}, vazios, {**vazios, "valor_documento": 11.0})
        self.assertEqual(len({a, b, c}), 3)
        self.assertEqual(ids(vazios), [b])

    def test_id_da_despesa_nao_depende_das_outras_nem_do_tipo(self):
        self.assertEqual(ids({"valor_documento": 99.0}, {})[1], ids({})[0])
        self.assertEqual(ids({"parcela": 1.0, "codLote": "5.0"}), ids({"parcela": 1, "codLote": 5}))

    def test_copia_identica_numerada_e_numero_do_documento_distingue(self):
        self.assertEqual(len(set(ids({}, {}))), 2)
        sem_codigo = {"codDocumento": None}
        self.assertNotEqual(ids(sem_codigo), ids({**sem_codigo, "numDocumento": "B2"}))

    def test_meses_de_despesa_buscam_notas_atrasadas(self):
        nb = "02_extracao.ipynb"
        f = funcao(nb, "meses_de_despesa", meses_entre=funcao(nb, "meses_entre"))
        self.assertEqual(f(date(2026, 12, 13), date(2026, 12, 15)), [(2026, 11), (2026, 12)])                        # terça
        self.assertEqual(f(date(2027, 1, 2), date(2027, 1, 4)), [(2026, 10), (2026, 11), (2026, 12), (2027, 1)])     # segunda, virada

    def test_saida_da_camara_usa_o_ultimo_despacho(self):
        f = funcao("03_transformacao_carga.ipynb", "saida_da_camara")
        senado = {"dataHora": "2026-11-25T13:55", "sequencia": 9, "despacho": "A matéria vai ao Senado Federal (PL 5.542-A/2026)."}
        sancao = {"dataHora": "2026-12-09T13:55", "sequencia": 3, "despacho": "A matéria vai à Sanção (PL 5.756/2026)."}
        depois = {"dataHora": "2026-12-10T18:23", "sequencia": 1, "despacho": None}
        self.assertEqual(f([sancao, depois, senado]), ("2026-12-09", "enviada à sanção"))
        self.assertEqual(f([senado, depois]), ("2026-11-25", "enviada ao Senado"))
        self.assertIsNone(f([depois, {"dataHora": "2026-12-01", "despacho": "Aprovado o requerimento de urgência."}]))

    def test_disputa_critica_olha_os_tres_primeiros(self):
        f, criticos = funcao("04_camada_ia.ipynb", "disputa_critica"), [False, True, False, False, False]
        self.assertTrue(f([0, 2, 1, 3, 4], criticos))
        self.assertFalse(f([0, 2, 3, 1, 4], criticos))

    def test_desempate_so_aceita_uma_das_opcoes(self):
        f, temas = funcao("04_camada_ia.ipynb", "interpretar_desempate"), ["Saúde", "Educação", "Trabalho e Emprego"]
        self.assertEqual([f(r, temas) for r in ("Saúde", "educação.", "3", " 2. ", "1. Saúde")],
                         ["Saúde", "Educação", "Trabalho e Emprego", "Educação", "Saúde"])
        self.assertEqual([f(r, temas) for r in ("Agronegócio", "4", "0", "", "Nenhum destes", "NENHUMA")], [None] * 6)


if __name__ == "__main__":
    unittest.main()
