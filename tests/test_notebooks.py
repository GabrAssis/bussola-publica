"""Funções puras dos notebooks 03 e 04, extraídas do código versionado."""
import ast
import hashlib
import json
import re
import unittest
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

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


class IAFalsa:
    """Responde como a OpenAI: uma função decide o texto a partir do modelo e do que foi perguntado."""
    def __init__(self, responder):
        self.chamadas = []

        def criar(model, messages, **_):
            self.chamadas.append(model)
            texto = responder(model, messages[-1]["content"])
            mensagem = SimpleNamespace(message=SimpleNamespace(content=texto))
            return SimpleNamespace(choices=[mensagem], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=1))
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=criar))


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

    def test_deputado_com_lancamento_sem_mes_ou_ano_nao_e_substituido(self):                                         # 7ª rodada
        f = funcao("03_transformacao_carga.ipynb", "sem_competencia")
        df = pd.DataFrame({"id_deputado": [1, 1, 2, 3, 4], "ano": [2026, 2026, None, "2026", 2026], "mes": [9, None, 9, "10", "x"]})
        self.assertEqual(f(df), {1, 2, 4})
        self.assertEqual(f(df.iloc[[0, 3]]), set())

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
        segunda, terca = date(2026, 12, 14), date(2026, 12, 15)
        self.assertEqual(f(date(2026, 12, 13), terca, segunda), [(2026, 11), (2026, 12)])                            # semana já refeita
        self.assertEqual(f(date(2027, 1, 2), date(2027, 1, 4), terca), [(2026, 10), (2026, 11), (2026, 12), (2027, 1)])  # segunda, virada

    def test_meses_antigos_que_falharam_na_segunda_voltam_na_terca(self):                                            # 3ª rodada
        nb = "02_extracao.ipynb"
        f = funcao(nb, "meses_de_despesa", meses_entre=funcao(nb, "meses_entre"))
        profunda = [(2026, 9), (2026, 10), (2026, 11), (2026, 12)]
        self.assertEqual(f(date(2026, 12, 20), date(2026, 12, 22), date(2026, 12, 14)), profunda)
        self.assertEqual(f(date(2026, 12, 20), date(2026, 12, 22), None), profunda)

    def test_cpf_no_nome_do_fornecedor_e_mascarado_e_cnpj_nao(self):                                                 # 3ª rodada
        f = funcao("03_transformacao_carga.ipynb", "mascarar_cpf")
        nomes = pd.Series(["FULANO 12345678901", "FULANO - 123.456.789-01", "LOJA 12.345.678/0001-90", "LOJA 12345678000190", None])
        self.assertEqual(f(nomes).fillna("-").tolist(),
                         ["FULANO ***456789**", "FULANO - ***456789**", "LOJA 12.345.678/0001-90", "LOJA 12345678000190", "-"])

    def test_ementa_que_deixa_o_efeito_em_aberto(self):
        f = funcao("04_camada_ia.ipynb", "efeito_em_aberto")
        self.assertTrue(f("Altera a Lei nº 224, para excluir determinados incentivos e benefícios fiscais destinados ao esporte"))
        self.assertFalse(f("Altera a Lei nº 224, para excluir determinados incentivos fiscais das reduções lineares previstas"))
        self.assertFalse(f("Altera a Lei nº 87, para excluir da incidência do ICMS a energia elétrica"))
        self.assertFalse(f("Altera a Lei nº 12.587, para incluir como diretriz o incentivo à gratuidade tarifária"))            # 4ª rodada
        self.assertFalse(f("Altera o Código Penal, para excluir do texto legal a causa de isenção de pena para furtos"))
        self.assertFalse(f("Altera a Lei nº 11.196, para incluir na isenção do imposto de renda o ganho na venda de imóveis"))     # 6ª rodada

    def test_votacao_nominal_sem_todos_os_votos_e_falha(self):                                                       # 4ª rodada
        nb = "02_extracao.ipynb"
        f = funcao(nb, "votos_esperados")
        self.assertEqual([f("Mantido o texto. Sim: 342; Não: 145; Abstenção: 3; Total: 490."), f("Aprovado. Sim: 3; Não: 1."),
                          f("Aprovado o Requerimento."), f(None)], [490, 1, 0, 0])
        listas = {"nominal": [1] * 491, "cortada": [1] * 100, "vazia": [], "simbolica": []}
        busca = funcao(nb, "votos_de", API_BASE="", ESPERADOS={"nominal": 490, "cortada": 490, "vazia": 490, "simbolica": 0},
                       get_todas_paginas=lambda url, ausente_ok=False: listas[url.split("/")[2]])
        self.assertEqual((len(busca("nominal")), busca("simbolica")), (491, []))
        for i in ("cortada", "vazia"):
            with self.assertRaises(RuntimeError):
                busca(i)

    def test_proposicao_sem_autor_e_falha(self):                                                                     # 4ª rodada
        with self.assertRaises(RuntimeError):
            funcao("02_extracao.ipynb", "autores_de", API_BASE="", get_todas_paginas=lambda url: [])(1)
        self.assertEqual(funcao("02_extracao.ipynb", "autores_de", API_BASE="", get_todas_paginas=lambda url: [7])(1), [7])

    def test_sinal_de_tema_critico_leva_ao_modelo_forte(self):                                                       # 4ª rodada
        sinal = {}
        nb = json.loads((NOTEBOOKS / "04_camada_ia.ipynb").read_text(encoding="utf-8"))
        fonte = next("".join(c["source"]) for c in nb["cells"] if "SINAL_CRITICO = " in "".join(c["source"]))
        exec("import re\n" + fonte[fonte.index("SINAL_CRITICO = "):fonte.index("def disputa_critica")], sinal)
        for ementa in ("Institui o Piso Nacional do Plantão Médico", "Altera a Lei Geral de Telecomunicações",
                       "Altera a Lei Complementar nº 200, de 30 de agosto de 2023", "Altera a Lei Complementar nº?200, de 2023",
                       "Dispõe sobre o exercício da profissão de podólogo", "Assegura o exercício da advocacia em todo o país",      # 6ª rodada
                       "Extingue a inscrição suplementar na Ordem dos Advogados do Brasil", "Gestão preventiva dos riscos ocupacionais",
                       "Base de cálculo do adicional de insalubridade", "Dispensa de inscrição suplementar para advogados"):       # 7ª rodada
            self.assertTrue(sinal["SINAL_CRITICO"].search(ementa), ementa)
        for ementa in ("Institui o Dia Nacional do Médico", "Inscrição de imóvel no cadastro rural", "No exercício da função pública"):
            self.assertIsNone(sinal["SINAL_CRITICO"].search(ementa), ementa)

    def test_contagem_que_a_ementa_nao_traz_reprova_o_resumo(self):                                                  # MPV 1392/2026
        extenso = {"dois": 2, "duas": 2, "três": 3}
        f = funcao("04_camada_ia.ipynb", "contagem_sem_fonte", EXTENSO=extenso)
        self.assertEqual(f("Abre crédito em favor dos Ministérios do Desenvolvimento e dos Povos Indígenas", "Crédito para três ministérios"), "três")
        self.assertIsNone(f("Altera 3 leis", "Altera três leis"))
        self.assertIsNone(f("Concede duas folgas", "Passa a haver dois dias de folga"))

    def test_condicao_da_ementa_que_some_reprova_o_resumo(self):                                                      # 6ª rodada
        f = funcao("04_camada_ia.ipynb", "limite_perdido", LIMITES=("adotad", "proprietári"))
        ementa = "Prorroga a licença quando o adolescente adotado for pessoa com deficiência"
        self.assertEqual(f(ementa, "O que muda: licença maior para mães de adolescentes.\nQuem é afetado: mães de adotados."), "adotad")
        self.assertIsNone(f(ementa, "O que muda: licença maior se o adolescente adotado tiver deficiência.\nQuem é afetado: mães."))
        self.assertIsNone(f("Altera a CLT", "O que muda: altera a CLT.\nQuem é afetado: empresas."))

    def test_linha_status_e_regra_fixa(self):                                                                        # 5ª rodada
        f = funcao("04_camada_ia.ipynb", "linha_status", pd=pd, so_texto=funcao("04_camada_ia.ipynb", "so_texto"))
        despacho = "Aguardando Despacho do Presidente da Câmara dos Deputados (Chancela)"
        inicial = f("PLP", despacho, None, "MESA")                                              # o LLM dizia "acompanhar para sanção"
        self.assertIn("Status: aguarda o despacho", inicial)
        self.assertIn("chegou à Câmara em 28/09/2026 e aguarda", f("PLP", despacho, None, "MESA", pd.Timestamp("2026-09-28 16:53")))   # 6ª rodada
        self.assertNotIn("NaT", f("PLP", despacho, None, "MESA", pd.NaT))
        self.assertNotIn("sanção", inicial)
        self.assertIn("Só produz efeito se for aprovada pela Câmara e pelo Senado", f("PDL", despacho, None, "MESA"))
        self.assertIn("não informa o resultado", f("PEC", "Tramitação Finalizada", None, "MESA"))      # o LLM dava como aprovada
        self.assertIn("medida provisória", f("MPV", None, "Urgência (Art. 62, CF)", "CN"))
        self.assertIn("sanção ou o veto", f("PL", "Aprovada pela Câmara em 09/12/2026 e enviada à sanção", None, "MESA"))
        self.assertIn("na comissão CTRAB", f("PL", "Aguardando Designação de Relator(a)", "Ordinário", "CTRAB"))
        self.assertNotIn("CCP", f("PL", "Aguardando Designação de Relator(a)", "Ordinário", "CCP"))   # coordenação, não comissão
        self.assertTrue(f("PL", "Pronta para Pauta", "Urgência (Art. 155, RICD)", "PLEN").endswith("Tramita em regime de urgência."))
        self.assertIn("não segue em tramitação", f("PDL", "Arquivada", None, "MESA"))
        self.assertNotIn("Só produz efeito", f("PDL", "Arquivada", None, "MESA"))
        for situacao in ("Situação Nova da Câmara", None, "", float("nan")):                # nulo do banco chega como NaN (execução 53)
            self.assertRegex(f("PL", situacao, float("nan"), float("nan")), r"^Status: .+\.$")

    def test_status_troca_so_a_terceira_linha(self):
        f = funcao("04_camada_ia.ipynb", "com_status")
        duas = "O que muda: x.\nQuem é afetado: y."
        self.assertEqual(f(duas, "Status: novo."), duas + "\nStatus: novo.")
        self.assertEqual(f(duas + "\nStatus: velho.", "Status: novo."), duas + "\nStatus: novo.")

    def test_regra_fixa_de_ia_e_censo(self):                                                                         # 5ª rodada: PL 5826 e PL 5698
        celula = next(c for c in ("".join(x["source"]) for x in json.loads((NOTEBOOKS / "04_camada_ia.ipynb").read_text(encoding="utf-8"))["cells"])
                      if "REGRA_IA = " in c)
        ns = {"re": re}
        exec(celula[:celula.index("atuais = ")], ns)
        f, tec = ns["tema_por_regra"], "Tecnologia e Inovação"
        publicidade = "Altera a Lei nº 8.078, para vedar a utilização de sistemas de inteligência artificial na publicidade de alimentos"
        self.assertEqual((f(publicidade, "Economia"), f(publicidade, tec)), (tec, None))
        self.assertEqual(f("Estabelece diretrizes para a cobertura universal do Censo Demográfico", tec), "outro")
        self.assertEqual(f("Altera a Lei nº 9.472, de 16 de julho de 1997, para vedar a exigência de prazo mínimo", "Economia"), tec)   # 7ª rodada
        self.assertIsNone(f("Altera a Lei nº 9.503, de 23 de setembro de 1997", "Infraestrutura"))
        self.assertIsNone(f("Cruza dados do Censo Escolar com as folhas de pagamento", "Educação"))
        for ementa in ("Aumenta a pena do estelionato praticado com o uso de inteligência artificial",
                       "Institui normas de proteção do trabalhador frente à vigilância por sistemas de inteligência artificial"):
            self.assertIsNone(f(ementa, "Trabalho e Emprego"), ementa)

    def test_mesmo_ato_sustado(self):
        f = funcao("04_camada_ia.ipynb", "ato_sustado")
        a = f("Susta os efeitos da Portaria MJSP nº 2.272, de 28 de outubro de 2026, do Ministério da Justiça")
        b = f("Susta, nos termos do art. 49 da Constituição, a Portaria nº 2272, de 28 de outubro de 2026")
        self.assertEqual((a, b), ("portaria 2272/2026",) * 2)
        self.assertNotEqual(a, f("Susta a Portaria nº 2.272, de 3 de maio de 2024"))
        self.assertIsNone(f("Altera a Lei nº 2.272, de 2026"))
        self.assertIsNone(f("Susta os efeitos da Portaria nº 2.272, do Ministério da Justiça"))          # sem ano não identifica o ato

    def test_grupo_fica_com_o_tema_da_maioria(self):
        agrupar = funcao("04_camada_ia.ipynb", "agrupar", defaultdict=defaultdict)
        tema = funcao("04_camada_ia.ipynb", "tema_do_grupo", Counter=Counter)
        self.assertEqual(sorted(map(sorted, agrupar([1, 2, 3, 4, 5], [(1, 2), (2, 3)]))), [[1, 2, 3]])
        self.assertEqual(tema([(7, False, .5), (7, False, .4), (1, True, .9)]), 7)
        self.assertEqual(tema([(7, False, .9), (1, True, .4)]), 1)                                                   # empate: crítico

    def test_saida_da_camara_usa_o_ultimo_despacho(self):
        f = funcao("03_transformacao_carga.ipynb", "saida_da_camara")
        senado = {"dataHora": "2026-11-25T13:55", "sequencia": 9, "despacho": "A matéria vai ao Senado Federal (PL 5.542-A/2026)."}
        sancao = {"dataHora": "2026-12-09T13:55", "sequencia": 3, "despacho": "A matéria vai à Sanção (PL 5.756/2026)."}
        depois = {"dataHora": "2026-12-10T18:23", "sequencia": 1, "despacho": None}
        self.assertEqual(f([sancao, depois, senado]), ("2026-12-09", "enviada à sanção"))
        self.assertEqual(f([senado, depois]), ("2026-11-25", "enviada ao Senado"))
        self.assertIsNone(f([depois, {"dataHora": "2026-12-01", "despacho": "Aprovado o requerimento de urgência."}]))

    def test_consulta_sem_text_nao_tem_porcento(self):               # a execução 39 caiu assim: o psycopg lê '%' como parâmetro
        for nb in sorted(NOTEBOOKS.glob("0*.ipynb")):
            for c in json.loads(nb.read_text(encoding="utf-8"))["cells"]:
                fonte = "".join(c["source"]) if c["cell_type"] == "code" else ""
                for sql in re.findall(r'read_sql\(\s*f?("""(?:.|\n)*?"""|"[^"\n]*")', fonte):
                    self.assertNotIn("%", sql, f"{nb.name}: use text(...) nesta consulta")

    def test_celula_do_llm_de_ponta_a_ponta(self):                    # a execução 38 caiu aqui: faltava a descrição dos temas
        celulas = ["".join(c["source"]) for c in json.loads((NOTEBOOKS / "04_camada_ia.ipynb").read_text(encoding="utf-8"))["cells"]]
        consulta = re.findall(r'temas = pd\.read_sql\("select (.+?) from temas', "\n".join(celulas))[-1]
        dados = {"id_tema": [10, 20, 30, 40, 50], "nome": ["Saúde", "Trabalho", "Educação", "Cultura", "Esporte"],
                 "descricao": ["SUS", "CLT", "escolas", "artes", "atletas"], "critico": [False, True, False, False, False]}
        temas = pd.DataFrame({c: dados[c] for c in (x.strip() for x in consulta.split(",")) if c in dados})
        # 0: crítico em 2º (confirma) · 1: quase empate sem crítico · 2: claro · 3: crítico, resposta inválida e margem alta
        ordem = np.array([[0, 1, 2, 3, 4], [2, 3, 0, 1, 4], [3, 4, 0, 2, 1], [1, 0, 2, 3, 4]])
        novas = pd.DataFrame({"ementa": list("abcd"), "keywords": [""] * 4, "margem": [.2, .01, .2, .2], "metodo": ["embedding"] * 4,
                              "id_tema": [10, 30, 40, 20], "similaridade": [.5] * 4})
        ia = IAFalsa(lambda modelo, texto: "MATÉRIA: jornada\nTEMA: 2" if modelo == "arbitro" else
                     (("MATÉRIA: jornada\nTEMA: 1" if "MATÉRIA" in texto else "2") if "Ementa: a" in texto else "não sei") if modelo == "forte" else
                     ("NENHUMA" if "Opções" in texto else "5. Esporte"))
        ns = {"np": np, "pd": pd, "re": re, "temas": temas, "novas": novas, "ordem": ordem, "similaridade": np.full((4, 5), .4), "cliente": ia,
              "CHAT_MODEL": "leve", "CHAT_MODEL_FORTE": "forte", "CHAT_MODEL_ARBITRO": "arbitro", "registrar_custo": lambda *a: None, "print": lambda *a: None}
        exec(next(c for c in celulas if "def confirmar_tema" in c), ns)
        self.assertEqual(list(novas["id_tema"]), [20, 50, 40, 20])
        self.assertEqual(list(novas["metodo"]), ["llm_confirmacao", "llm_desempate", "embedding", "embedding"])
        self.assertEqual(ia.chamadas, ["forte"] * 4 + ["arbitro", "leve", "leve"])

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
