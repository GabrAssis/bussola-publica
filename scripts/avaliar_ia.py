"""Avaliação da camada de IA: classificação de tema e fidelidade dos resumos.

Uso: python scripts/avaliar_ia.py [--por-faixa 12] [--resumos 20]
Só LÊ o banco. Usa um modelo mais forte (gpt-4.1-mini) como juiz independente:
  1. Classificação: amostra estratificada por faixa de margem (quase empate decidido pelo LLM, margem média, margem alta)
     e por criticidade do tema. O juiz recebe a ementa e os 15 temas (com descrição), SEM ver o tema atribuído, e escolhe
     o melhor. Depois julga se o tema atribuído é aceitável. Medimos concordância exata e aceitabilidade por faixa.
  2. Resumos: o juiz compara cada resumo com a ementa, a situação e o regime e aponta afirmação sem apoio no texto.
O resultado vai para docs/avaliacao_ia.md. É uma avaliação automática (LLM como juiz), não substitui uma rodada humana;
serve para dizer ONDE a classificação erra mais e se a margem é um bom sinal de dúvida.
"""
import argparse
import json
import os
import random
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from openai import OpenAI
from sqlalchemy import create_engine, text

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")
JUIZ = "gpt-4.1-mini"
PRECO = (0.40, 1.60)                       # US$ por 1 milhão de tokens (entrada, saída)

ap = argparse.ArgumentParser()
ap.add_argument("--por-faixa", type=int, default=12)
ap.add_argument("--resumos", type=int, default=20)
a = ap.parse_args()

eng = create_engine(os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1))
cliente = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
tokens = [0, 0]


def perguntar(msg):
    r = cliente.chat.completions.create(model=JUIZ, temperature=0, max_tokens=120, messages=[{"role": "user", "content": msg}])
    tokens[0] += r.usage.prompt_tokens
    tokens[1] += r.usage.completion_tokens
    return r.choices[0].message.content.strip()


with eng.connect() as c:
    c.execute(text("set transaction read only"))
    temas = pd.read_sql(text("select id_tema, nome, descricao, critico from temas order by id_tema"), c)
    props = pd.read_sql(text("""select p.id_proposicao, p.identificacao, p.ementa, p.tema_margem as margem, p.tema_metodo as metodo,
                                       t.nome as tema, t.critico, p.situacao, p.regime, p.resumo_executivo
                                from proposicoes p join temas t using (id_tema)
                                where p.tema_margem is not null"""), c)

props["faixa"] = pd.cut(props["margem"], [-1, 0.03, 0.08, 9], labels=["quase empate (< 0,03, LLM decide)", "margem média (0,03 a 0,08)", "margem alta (≥ 0,08)"])
random.seed(42)
amostra = pd.concat([g.sample(min(len(g), a.por_faixa // 2), random_state=42)
                     for _, g in props.groupby(["faixa", "critico"], observed=True)])
lista = "\n".join(f"- {r.nome}: {r.descricao}" for r in temas.itertuples())
nomes = set(temas["nome"])

linhas = []
for r in amostra.itertuples():
    escolha = perguntar(f"Classifique a proposição legislativa brasileira em UM destes temas.\n{lista}\n\n"
                        f"Ementa: {r.ementa}\n\nResponda APENAS com o nome exato do tema.").strip('."')
    aceitavel = perguntar(f"Ementa: {r.ementa}\n\nO tema \"{r.tema}\" é uma classificação aceitável para esta proposição "
                          f"(mesmo que outro tema também servisse)? Responda apenas SIM ou NÃO.").upper().startswith("SIM")
    linhas.append({"faixa": str(r.faixa), "critico": bool(r.critico), "metodo": r.metodo, "atribuido": r.tema,
                   "juiz": escolha if escolha in nomes else f"(fora da lista) {escolha}", "igual": escolha == r.tema,
                   "aceitavel": aceitavel, "identificacao": r.identificacao})
cls = pd.DataFrame(linhas)

com_resumo = props[props["resumo_executivo"].notna()]
res = []
for r in com_resumo.sample(min(len(com_resumo), a.resumos), random_state=42).itertuples():
    veredito = perguntar(f"Fonte: ementa = {r.ementa} | situação = {r.situacao or 'não informada'} | regime = {r.regime or 'não informado'}\n\n"
                         f"Resumo:\n{r.resumo_executivo}\n\nO resumo afirma algo que NÃO está apoiado na fonte? "
                         "Responda FIEL se tudo tem apoio, ou INVENTA: <trecho sem apoio>.")
    res.append({"identificacao": r.identificacao, "fiel": veredito.upper().startswith("FIEL"), "veredito": veredito})
resumos = pd.DataFrame(res)

custo = (tokens[0] * PRECO[0] + tokens[1] * PRECO[1]) / 1e6
por_faixa = cls.groupby("faixa").agg(amostra=("igual", "size"), concordancia=("igual", "mean"), aceitavel=("aceitavel", "mean"))
por_crit = cls.groupby("critico").agg(amostra=("igual", "size"), concordancia=("igual", "mean"), aceitavel=("aceitavel", "mean"))
pct = lambda x: f"{100 * x:.0f}%"

md = [f"# Avaliação da camada de IA\n",
      f"Gerado por `scripts/avaliar_ia.py` em {datetime.now():%d/%m/%Y %H:%M}. Juiz: `{JUIZ}` (mais forte que o `gpt-4o-mini` do pipeline), "
      f"temperatura 0. Custo da avaliação: US$ {custo:.4f} ({tokens[0]} tokens de entrada, {tokens[1]} de saída).\n",
      "**Como ler:** é uma avaliação automática (LLM como juiz), feita sobre uma amostra estratificada. Ela não substitui uma "
      "rodada humana, mas mostra onde a classificação erra mais e se a margem é um bom sinal de dúvida. *Concordância* = o juiz, "
      "sem ver a resposta, escolheu o mesmo tema. *Aceitável* = o juiz considera o tema atribuído correto, mesmo que outro também sirva.\n",
      f"## Classificação de tema ({len(cls)} proposições)\n",
      f"- Concordância geral: **{pct(cls['igual'].mean())}** · tema aceitável: **{pct(cls['aceitavel'].mean())}**\n",
      "| Faixa de margem | Amostra | Concordância | Aceitável |", "|---|---:|---:|---:|"]
md += [f"| {f} | {int(x.amostra)} | {pct(x.concordancia)} | {pct(x.aceitavel)} |" for f, x in por_faixa.iterrows()]
md += ["", "| Tema crítico? | Amostra | Concordância | Aceitável |", "|---|---:|---:|---:|"]
md += [f"| {'sim' if k else 'não'} | {int(x.amostra)} | {pct(x.concordancia)} | {pct(x.aceitavel)} |" for k, x in por_crit.iterrows()]
div = cls[~cls["aceitavel"]]
md += ["", f"### Casos em que o juiz não aceitou o tema ({len(div)})", "", "| Proposição | Faixa | Tema atribuído | Tema do juiz |", "|---|---|---|---|"]
md += [f"| {r.identificacao} | {r.faixa} | {r.atribuido} | {r.juiz} |" for r in div.itertuples()] or ["| — | | | |"]
md += ["", f"## Fidelidade dos resumos ({len(resumos)} resumos)", "",
       f"- Resumos sem afirmação fora da fonte: **{pct(resumos['fiel'].mean()) if len(resumos) else '—'}**", ""]
inv = resumos[~resumos["fiel"]] if len(resumos) else resumos
if len(inv):
    md += ["| Proposição | O que o juiz apontou |", "|---|---|"] + [f"| {r.identificacao} | {r.veredito.replace('|', '/')[:220]} |" for r in inv.itertuples()]
md += ["", "## Como isso entra na operação",
       "- A margem é usada como sinal de dúvida: quase empates vão para o desempate do LLM e os de tema crítico com menor margem "
       "ficam listados no dashboard para conferência por amostragem.",
       "- Os resumos passam por validação de formato (3 linhas: o que muda · quem é afetado · status) antes de serem publicados.",
       "- Rodar de novo: `python scripts/avaliar_ia.py` (só lê o banco; o custo aparece no topo deste arquivo)."]
(RAIZ / "docs" / "avaliacao_ia.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print(json.dumps({"classificacao": len(cls), "concordancia": round(cls["igual"].mean(), 3), "aceitavel": round(cls["aceitavel"].mean(), 3),
                  "resumos": len(resumos), "fieis": round(resumos["fiel"].mean(), 3) if len(resumos) else None, "custo_usd": round(custo, 4)}))
