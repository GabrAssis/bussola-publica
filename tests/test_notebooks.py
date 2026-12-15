"""Funções puras dos notebooks 03 e 04, extraídas do código versionado."""
import ast
import json
import unittest
from pathlib import Path

NOTEBOOKS = Path(__file__).resolve().parent.parent / "notebooks"


def funcao(notebook, nome):
    for c in json.loads((NOTEBOOKS / notebook).read_text(encoding="utf-8"))["cells"]:
        fonte = "".join(c["source"])
        if c["cell_type"] == "code" and f"def {nome}(" in fonte:
            no = next(n for n in ast.parse(fonte).body if isinstance(n, ast.FunctionDef) and n.name == nome)
            ns = {}
            exec(compile(ast.Module([no], []), notebook, "exec"), ns)
            return ns[nome]
    raise AssertionError(f"{nome} não encontrada em {notebook}")


class Notebooks(unittest.TestCase):
    def test_so_votacao_completa_e_sem_rejeicao_e_reconciliada(self):
        f = funcao("03_transformacao_carga.ipynb", "votacoes_integras")
        self.assertEqual(f({"completa": 3, "com_rejeicao": 3, "vazia": 0}, {"completa": 3, "com_rejeicao": 2}), ["completa"])

    def test_rejeicao_que_pede_revisao(self):
        f = funcao("03_transformacao_carga.ipynb", "para_revisar")
        self.assertTrue(f("obrigatório nulo: ementa") and f("data fora do intervalo") and f("deputado fora da dimensão"))
        self.assertFalse(f("duplicado por ['id_deputado']") or f("valor_documento = 0"))

    def test_desempate_so_aceita_uma_das_opcoes(self):
        f, temas = funcao("04_camada_ia.ipynb", "interpretar_desempate"), ["Saúde", "Educação", "Trabalho e Emprego"]
        self.assertEqual([f(r, temas) for r in ("Saúde", "educação.", "3", " 2. ")], ["Saúde", "Educação", "Trabalho e Emprego", "Educação"])
        self.assertEqual([f(r, temas) for r in ("Agronegócio", "4", "0", "", "Nenhum destes")], [None] * 5)


if __name__ == "__main__":
    unittest.main()
