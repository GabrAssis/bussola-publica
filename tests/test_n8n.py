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
                if n["type"].endswith((".postgres", ".gmail")):
                    self.assertTrue(n.get("retryOnFail"), n["name"])
                if n["type"].endswith(".postgres"):
                    self.assertEqual(n["onError"], "continueErrorOutput", n["name"])
                    self.assertTrue(f["connections"][n["name"]]["main"][1], n["name"])

    def test_botao_de_teste_nao_conta_como_carga_automatica(self):     # o n8n chama o modo de 'test'; 'manual' não existia
        codigo = next(n["parameters"]["jsCode"] for n in FLUXOS[0]["nodes"] if n["name"] == "Gera id do disparo")
        self.assertIn("['test', 'manual'].includes($execution.mode) ? 'n8nteste' : 'n8n'", codigo)
        yml = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "pipeline.yml").read_text(encoding="utf-8")
        self.assertIn('"$DISPARO" == n8n-*', yml)

    def test_json_nao_leva_segredo_nem_email(self):
        texto = json.dumps(FLUXOS, ensure_ascii=False)
        self.assertEqual({p for p in texto.split('"') if "@" in p and "." in p.split("@")[-1] and " " not in p}, {"SEU_EMAIL@exemplo.com"})


if __name__ == "__main__":
    unittest.main()
