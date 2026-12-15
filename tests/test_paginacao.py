"""Paginação do notebook 02: testa o código que está no notebook versionado, com uma API falsa."""
import ast
import json
import unittest
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parent.parent / "notebooks" / "02_extracao.ipynb"


def carregar(paginas):
    """Extrai get_paginado e get_todas_paginas do notebook; get_json passa a ler de `paginas`."""
    celulas = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    codigo = next("".join(c["source"]) for c in celulas if c["cell_type"] == "code" and "def get_paginado" in "".join(c["source"]))
    funcoes = [n for n in ast.parse(codigo).body if isinstance(n, ast.FunctionDef) and n.name in ("get_paginado", "get_todas_paginas")]
    ns = {"API_BASE": "", "get_json": lambda url, params=None, ausente_ok=False: paginas[url]}
    exec(compile(ast.Module(funcoes, []), str(NOTEBOOK), "exec"), ns)
    return ns["get_paginado"], ns["get_todas_paginas"]


def pagina(dados, proxima=None):
    return {"dados": dados, "links": [{"rel": "next", "href": proxima}] if proxima else []}


class Paginacao(unittest.TestCase):
    def test_junta_todas_as_paginas(self):
        for buscar in carregar({"/a": pagina([1, 2], "/b"), "/b": pagina([3])}):
            self.assertEqual(buscar("/a"), [1, 2, 3])

    def test_link_repetido_e_erro(self):                                # 7ª auditoria
        for buscar in carregar({"/a": pagina([1], "/b"), "/b": pagina([2], "/b")}):
            with self.assertRaisesRegex(RuntimeError, "ciclo"):
                buscar("/a")


if __name__ == "__main__":
    unittest.main()
