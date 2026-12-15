"""Paginação do notebook 02: testa o código que está no notebook versionado, com uma API falsa."""
import ast
import json
import logging
import unittest
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parent.parent / "notebooks" / "02_extracao.ipynb"


def carregar(paginas=None, get_json=None):
    """Extrai get_paginado e get_todas_paginas do notebook; get_json passa a ler de `paginas` (ou é o informado)."""
    celulas = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    codigo = next("".join(c["source"]) for c in celulas if c["cell_type"] == "code" and "def get_paginado" in "".join(c["source"]))
    funcoes = [n for n in ast.parse(codigo).body if isinstance(n, ast.FunctionDef) and n.name in ("get_paginado", "listar_paginas", "get_todas_paginas")]
    ns = {"API_BASE": "", "log": logging.getLogger("teste"), "ITENS": 100,
          "get_json": get_json or (lambda url, params=None, ausente_ok=False: paginas[url])}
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

    def test_vazio_preso_na_url_e_recuperado(self):                     # carga das 6h de 15/12/2026
        pedidos = []

        def api(url, params=None, ausente_ok=False):
            pedidos.append(params["itens"])
            return pagina([] if params["itens"] == 100 else [1, 2])
        buscar, _ = carregar(get_json=api)
        with self.assertLogs("teste", "WARNING"):
            self.assertEqual(buscar("/a", {"mes": 11}), [1, 2])
        self.assertEqual(pedidos, [100, 99])

    def test_lista_velha_menor_que_o_banco_e_conferida(self):          # 3ª rodada: 9 lançamentos numa URL, 11 em outra
        tamanhos = {100: 9, 99: 11, 98: 11}

        def api(url, params=None, ausente_ok=False):
            return pagina(list(range(tamanhos[params["itens"]])))
        buscar, _ = carregar(get_json=api)
        with self.assertLogs("teste", "WARNING"):
            self.assertEqual(len(buscar("/a", minimo=11)), 11)

    def test_remocao_de_verdade_confirmada_em_tres_urls_vale(self):
        pedidos = []

        def api(url, params=None, ausente_ok=False):
            pedidos.append(params["itens"])
            return pagina([1, 2])
        buscar, _ = carregar(get_json=api)
        self.assertEqual(buscar("/a", minimo=3), [1, 2])
        self.assertEqual(len(pedidos), 3)

    def test_vazio_de_verdade_e_confirmado_tres_vezes(self):
        pedidos = []

        def api(url, params=None, ausente_ok=False):
            pedidos.append(params["itens"])
            return pagina([])
        buscar, _ = carregar(get_json=api)
        self.assertEqual(buscar("/a"), [])
        self.assertEqual(pedidos, [100, 99, 98])


if __name__ == "__main__":
    unittest.main()
