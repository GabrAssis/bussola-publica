"""Estrutura dos workflows do n8n versionados: ligações válidas e nenhuma falha de banco ou e-mail em silêncio."""
import json
import unittest
from pathlib import Path

FLUXOS = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((Path(__file__).resolve().parent.parent / "n8n").glob("*.json"))]


class N8n(unittest.TestCase):
    def test_ligacoes_apontam_para_nos_existentes(self):
        for f in FLUXOS:
            nomes = {n["name"] for n in f["nodes"]}
            destinos = {d["node"] for c in f["connections"].values() for saida in c["main"] for d in saida}
            self.assertLessEqual(set(f["connections"]) | destinos, nomes)

    def test_banco_tem_nova_tentativa_e_saida_de_erro_ligada(self):
        for f in FLUXOS:
            for n in f["nodes"]:
                if n["type"].endswith((".postgres", ".gmail", ".httpRequest")):
                    self.assertTrue(n.get("retryOnFail"), n["name"])
                if n["type"].endswith(".postgres"):
                    self.assertEqual(n["onError"], "continueErrorOutput", n["name"])
                    self.assertTrue(f["connections"][n["name"]]["main"][1], n["name"])

    def test_erro_ao_montar_o_email_tambem_avisa(self):                # 4ª rodada: só o radar avisava
        for f, no in ((FLUXOS[0], "Monta e-mail de alerta"), (FLUXOS[1], "Monta e-mail semanal")):
            self.assertEqual(next(n for n in f["nodes"] if n["name"] == no)["onError"], "continueErrorOutput")
            self.assertTrue(f["connections"][no]["main"][1][0]["node"].startswith("Avisa falha"))

    def test_aviso_de_falha_diz_a_causa(self):                         # 5ª rodada: dizia só "erro" ou "[object Object]"
        consulta = next(n["parameters"]["query"] for n in FLUXOS[0]["nodes"] if n["name"] == "Status deste disparo")
        self.assertIn("as causa", consulta)
        for f in FLUXOS:
            aviso = next(n["parameters"]["message"] for n in f["nodes"] if n["name"].startswith("Avisa falha"))
            self.assertLess(aviso.index("$json.message"), aviso.index("'erro sem detalhe'"))
            self.assertIn("typeof $json.error === 'string'", aviso)

    def test_botao_de_teste_nao_conta_como_carga_automatica(self):     # o n8n chama o modo de 'test'; 'manual' não existia
        codigo = next(n["parameters"]["jsCode"] for n in FLUXOS[0]["nodes"] if n["name"] == "Gera id do disparo")
        self.assertIn("['test', 'manual'].includes($execution.mode) ? 'n8nteste' : 'n8n'", codigo)
        yml = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "pipeline.yml").read_text(encoding="utf-8")
        self.assertIn('"$DISPARO" == n8n-*', yml)

    def test_radar_usa_a_semana_fechada(self):                         # 3ª rodada: a segunda-feira ficava fora de todos os radares
        raiz = Path(__file__).resolve().parent.parent
        consulta = next(n["parameters"]["query"] for n in FLUXOS[1]["nodes"] if n["name"] == "Volume por tema")
        for sql in (consulta, (raiz / "sql" / "02_temas_e_views.sql").read_text(encoding="utf-8")):
            self.assertIn("::date - 7 and p.data_apresentacao < (now() at time zone 'America/Sao_Paulo')::date\n", sql)

    def test_radar_avisa_carga_parcial(self):                          # 10ª do Codex: só avisava quando não havia carga no dia
        nos = {n["name"]: n["parameters"] for n in FLUXOS[1]["nodes"]}
        self.assertIn("filter (where falhas = 0)", nos["Volume por tema"]["query"])
        self.assertIn("carga.completa_hoje ? '' : carga.carga_de_hoje", nos["Monta e-mail semanal"]["jsCode"])
        self.assertIn("foi parcial", nos["Monta e-mail semanal"]["jsCode"])

    def test_json_nao_leva_segredo_nem_email(self):
        texto = json.dumps(FLUXOS, ensure_ascii=False)
        self.assertEqual({p for p in texto.split('"') if "@" in p and "." in p.split("@")[-1] and " " not in p}, {"SEU_EMAIL@exemplo.com"})


if __name__ == "__main__":
    unittest.main()
