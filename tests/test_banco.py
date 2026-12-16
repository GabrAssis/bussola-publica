"""O projeto nasce e grava num Postgres VAZIO: o mesmo caminho de quem clona o repositório e replica do zero.

Só roda com BANCO_DE_TESTE_URL apontando para um Postgres com pgvector nesta máquina (o GitHub sobe um a cada push, em testes.yml).
Recusa qualquer outro endereço, para nunca gravar no banco de verdade. Não usa a API da Câmara nem a OpenAI: o bruto é inventado.
"""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

URL = os.getenv("BANCO_DE_TESTE_URL", "")
RAIZ = Path(__file__).resolve().parent.parent
API = "https://dadosabertos.camara.leg.br/api/v2"


def despesa(dep, doc, valor, **muda):
    return {"idDeputado": dep, "ano": 2026, "mes": 11, "tipoDespesa": "TELEFONIA.", "codDocumento": doc, "numDocumento": f"N{doc}", "parcela": 0,
            "dataDocumento": "2026-11-10T00:00:00", "valorDocumento": valor, "valorLiquido": -valor, "valorGlosa": 0.0, "codLote": 1,
            "nomeFornecedor": "Fornecedor", "cnpjCpfFornecedor": "12345678901", "urlDocumento": None, "numRessarcimento": "", **muda}


def bruto():
    """Dois deputados, duas proposições, uma votação com três votos e cinco lançamentos da cota, no formato da API."""
    prop = lambda i, n, ementa: {"id": i, "siglaTipo": "PL", "numero": n, "ano": 2026, "ementa": ementa, "dataApresentacao": "2026-12-01T10:00"}
    detalhe = lambda i, situacao: {"id": i, "keywords": "tributo", "urlInteiroTeor": None, "statusProposicao": {
        "descricaoSituacao": situacao, "siglaOrgao": "PLEN", "regime": "Urgência", "apreciacao": None, "despacho": None}}
    autor = lambda d: [{"nome": f"Deputado {d}", "tipo": "Deputado(a)", "ordemAssinatura": 1, "proponente": 1, "uri": f"{API}/deputados/{d}"}]
    return {
        "_janela": {"inicio": "2026-12-01", "fim": "2026-12-03"}, "_falhas": {},
        "partidos": [{"id": 1, "sigla": "AAA", "nome": "Partido A"}],
        "deputados": [{"id": d, "nome": f"Deputado {d}", "siglaPartido": "AAA", "siglaUf": "SP", "idLegislatura": 57, "urlFoto": None, "email": None}
                      for d in (10, 20, 30, 10)],                                        # o 10 vem repetido, como na API
        "proposicoes": [prop(100, 1, "Altera imposto"), prop(200, 2, "Dispõe sobre saúde")],
        "proposicoes_detalhe": [detalhe(100, "Aguardando Apreciação pelo Senado Federal"), detalhe(200, "Pronta para Pauta")],
        "proposicoes_autores": {"100": autor(10), "200": autor(20)},
        "proposicoes_tramitacoes": {"100": [{"dataHora": "2026-12-02T10:00", "sequencia": 9, "despacho": "A matéria vai à Sanção (PL 1/2026)."}]},
        "votacoes": [{"id": "100-1", "data": "2026-12-02", "dataHoraRegistro": "2026-12-02T10:00:00", "siglaOrgao": "PLEN", "descricao": "Aprovado.", "aprovacao": 1}],
        "votos": {"100-1": [{"tipoVoto": "Sim", "dataRegistroVoto": "2026-12-02T10:00:00", "deputado_": {"id": d, "siglaPartido": "AAA"}} for d in (10, 20, 30)]},
        "despesas": [despesa(10, d, 100.0) for d in (1, 2, 3)] + [despesa(20, 4, 50.0), despesa(20, 5, -30.0)],       # o último é estorno
        "despesas_particoes": [[10, 2026, 11], [20, 2026, 11]],
    }


@unittest.skipUnless(URL, "sem BANCO_DE_TESTE_URL (roda no GitHub)")
class BancoVazio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if urlsplit(URL).hostname not in ("localhost", "127.0.0.1"):
            raise RuntimeError("BANCO_DE_TESTE_URL precisa ser um banco local: este teste grava e apaga")
        os.environ.update(DATABASE_URL=URL, DIAS="3", DATA_FIM="2026-12-03")
        import pipeline
        from sqlalchemy import text
        cls.text, cls.pipeline, cls.eng = staticmethod(text), pipeline, pipeline.engine()
        cls.pasta = Path(tempfile.mkdtemp())
        for p in ("notebooks", "sql"):
            shutil.copytree(RAIZ / p, cls.pasta / p)
        cls.notebooks, pipeline.NOTEBOOKS = pipeline.NOTEBOOKS, cls.pasta / "notebooks"
        with cls.eng.begin() as con:
            for papel in ("anon", "authenticated"):                                     # o Supabase já traz estes dois
                if not con.execute(text("select 1 from pg_roles where rolname = :p"), {"p": papel}).scalar():
                    con.execute(text(f"create role {papel}"))
        pipeline.aplicar_schema(cls.eng)
        pipeline.aplicar_schema(cls.eng)                                                # reaplicar não pode quebrar: acontece em toda carga

    @classmethod
    def tearDownClass(cls):
        cls.pipeline.NOTEBOOKS = cls.notebooks
        cls.eng.dispose()
        shutil.rmtree(cls.pasta, ignore_errors=True)

    def um(self, sql):
        with self.eng.connect() as con:
            return con.execute(self.text(sql)).scalar()

    def carregar(self, dados):
        raw = self.pasta / "data" / "raw" / "2026-12-01_2026-12-03"
        raw.mkdir(parents=True, exist_ok=True)
        for nome, valor in dados.items():
            (raw / f"{nome}.json").write_text(json.dumps(valor, ensure_ascii=False), encoding="utf-8")
        with self.eng.begin() as con:
            os.environ["EXEC_ID"] = str(con.execute(self.text("insert into pipeline_execucoes (origem) values ('manual') returning id")).scalar())
        saida = self.pasta / "saida"
        saida.mkdir(exist_ok=True)
        self.pipeline.executar("03_transformacao_carga.ipynb", saida)

    def contar(self):
        return {t: self.um(f"select count(*) from {t}") for t in ("partidos", "deputados", "proposicoes", "proposicao_autores", "votacoes", "votos", "despesas")}

    def test_do_zero_a_carga_repetida_e_corrigida(self):
        self.assertEqual(self.um("select count(*) from pg_tables where schemaname = 'public' and rowsecurity"), 14)
        self.assertEqual(self.um("select count(*) from temas"), 15)
        self.assertFalse(self.um("select has_table_privilege('anon', 'proposicoes', 'select')"))
        self.assertTrue(self.um("select has_table_privilege('anon', 'dash_resumo', 'select')"))

        dados = bruto()
        self.carregar(dados)
        esperado = {"partidos": 1, "deputados": 3, "proposicoes": 2, "proposicao_autores": 2, "votacoes": 1, "votos": 3, "despesas": 5}
        self.assertEqual(self.contar(), esperado)
        self.assertEqual(float(self.um("select sum(valor_liquido) from despesas")), 320.0)                            # 3 × 100 + 50 − 30
        self.assertEqual(self.um("select count(*) from despesas where tipo_lancamento = 'estorno'"), 1)
        self.assertEqual(self.um("select min(cnpj_cpf_fornecedor) from despesas"), "***456789**")
        self.assertEqual(self.um("select situacao from proposicoes where id_proposicao = 100"), "Aprovada pela Câmara em 02/12/2026 e enviada à sanção")

        espera = self.um("select espera_estimada_h from dash_indicadores where periodo = 90")                         # apresentadas às 10h de 01/12
        self.assertIn(None if espera is None else float(espera), (20.2, None))          # até 6h10 de 02/12; None quando a data sai dos 90 dias

        self.carregar(dados)                                                            # a mesma carga de novo não duplica nada
        self.assertEqual(self.contar(), esperado)

        dados["votos"]["100-1"].pop()                                                   # voto retirado na origem sai
        dados["despesas"][0]["valorDocumento"], dados["despesas"][0]["valorLiquido"] = 90.0, -90.0                    # nota corrigida substitui
        self.carregar(dados)
        self.assertEqual(self.contar(), {**esperado, "votos": 2})
        self.assertEqual(float(self.um("select sum(valor_liquido) from despesas")), 310.0)

        dados["despesas"], dados["votos"] = [], {"100-1": []}                           # API respondeu vazio: nada é apagado
        self.carregar(dados)
        self.assertEqual(self.contar(), {**esperado, "votos": 2})

        for (view,) in self.views():                                                    # todas as views respondem
            self.um(f"select count(*) from {view}")

    def views(self):
        with self.eng.connect() as con:
            return con.execute(self.text("select table_name from information_schema.views where table_schema = 'public'")).all()


if __name__ == "__main__":
    unittest.main()
