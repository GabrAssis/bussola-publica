"""Avaliação da camada de IA: classificação de tema e fidelidade dos resumos.

Uso: python scripts/avaliar_ia.py [--por-faixa 24] [--resumos 40]
Só LÊ o banco. Usa um modelo mais forte (gpt-4.1) como juiz independente:
  1. Classificação: amostra estratificada por faixa de margem (quase empate decidido pelo LLM, margem média, margem alta)
     e por criticidade do tema. O juiz recebe a ementa e os 15 temas (com descrição), SEM ver o tema atribuído, e escolhe
     o melhor. Depois julga se o tema atribuído é aceitável. Medimos concordância exata e aceitabilidade por faixa.
  2. Resumos: o juiz compara cada resumo com a ementa, a situação e o regime e aponta afirmação sem apoio no texto.
Como a amostra é estratificada (o mesmo número por faixa, e quase empates são raros na base), a taxa simples super-
representa os casos difíceis. Por isso o número da BASE é ponderado pelo tamanho real de cada estrato (pós-estratificação),
e cada taxa vem com intervalo de confiança de 95% (Wilson), para deixar claro quanto a amostra pequena pesa.
Para os temas CRÍTICOS medimos o que importa a quem recebe o alerta: precisão (dos alertas, quantos são mesmo críticos) e
cobertura (das críticas, quantas foram marcadas), sempre segundo o juiz, que escolhe o tema sem ver a resposta.
O resultado vai para docs/avaliacao_ia.md. É uma avaliação automática (LLM como juiz), não substitui uma rodada humana;
serve para dizer ONDE a classificação erra mais e se a margem é um bom sinal de dúvida.
"""
import argparse
import json
import os
import math
import random
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from openai import OpenAI
from sqlalchemy import create_engine, text

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")
JUIZ = "gpt-4.1"                          # diferente (e mais forte) que os modelos do pipeline: o juiz não avalia a si mesmo
PRECO = (2.00, 8.00)                       # US$ por 1 milhão de tokens (entrada, saída)

ap = argparse.ArgumentParser()
ap.add_argument("--por-faixa", type=int, default=24)
ap.add_argument("--resumos", type=int, default=40)
a = ap.parse_args()

eng = create_engine(os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1))
cliente = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
tokens = [0, 0]


def perguntar(msg):
    r = cliente.chat.completions.create(model=JUIZ, temperature=0, max_tokens=120, messages=[{"role": "user", "content": msg}])
    tokens[0] += r.usage.prompt_tokens
    tokens[1] += r.usage.completion_tokens
    return r.choices[0].message.content.strip()


def wilson(acertos, n, z=1.96):
    """Intervalo de confiança de 95% para uma proporção (Wilson: não estoura 0% ou 100% com amostra pequena)."""
    if not n:
        return (float("nan"), float("nan"))
    p = acertos / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    meia = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centro - meia), min(1.0, centro + meia))


with eng.connect() as c:
    c.execute(text("set transaction read only"))
    temas = pd.read_sql(text("select id_tema, nome, descricao, critico from temas order by id_tema"), c)
    props = pd.read_sql(text("""select p.id_proposicao, p.identificacao, p.ementa, p.tema_margem as margem, p.tema_metodo as metodo,
                                       t.nome as tema, t.critico, p.situacao, p.regime, p.resumo_executivo
                                from proposicoes p join temas t using (id_tema)
                                where p.tema_margem is not null"""), c)
    # só resumos PUBLICADOS (aprovados na checagem de fidelidade): é o que chega ao leitor
    publicados = pd.read_sql(text("""select p.identificacao, p.ementa, p.situacao, p.regime, p.resumo_executivo
                                     from proposicoes p where p.resumo_executivo is not null and p.resumo_verificado
                                       -- mesmo predicado da view pública: resumo escrito para a ementa/situação/regime/tema ATUAIS
                                       and p.resumo_hash = md5(p.ementa || '|' || coalesce(p.situacao, '') || '|' || coalesce(p.regime, '') || '|' || p.id_tema)"""), c)

props["faixa"] = pd.cut(props["margem"], [-1, 0.03, 0.08, 9], labels=["quase empate (< 0,03, LLM decide)", "margem média (0,03 a 0,08)", "margem alta (≥ 0,08)"])
random.seed(42)
amostra = pd.concat([g.sample(min(len(g), a.por_faixa // 2), random_state=42)
                     for _, g in props.groupby(["faixa", "critico"], observed=True)])
# as regras de classificação do projeto (ex.: crédito extraordinário é orçamento), lidas do notebook versionado
fonte = "\n".join("".join(c["source"]) for c in json.loads((RAIZ / "notebooks" / "04_camada_ia.ipynb").read_text(encoding="utf-8"))["cells"])
REGRAS = fonte.split('CRITERIOS = """')[1].split('"""')[0]
lista = "\n".join(f"- {r.nome}: {r.descricao}" for r in temas.itertuples())
nomes = set(temas["nome"])

linhas = []
for r in amostra.itertuples():
    escolha = perguntar(f"Classifique a proposição legislativa brasileira em UM destes temas.\n{lista}\n\n"
                        f"Ementa: {r.ementa}\n\nResponda APENAS com o nome exato do tema.").strip('."')
    com_regras = perguntar(f"{REGRAS}\n\nTemas:\n{lista}\n\nEmenta: {r.ementa}\n\nResponda APENAS com o nome exato do tema.").strip('."')
    aceitavel = perguntar(f"Ementa: {r.ementa}\n\nO tema \"{r.tema}\" é uma classificação aceitável para esta proposição "
                          f"(mesmo que outro tema também servisse)? Responda apenas SIM ou NÃO.").upper().startswith("SIM")
    aceitavel = aceitavel or escolha == r.tema      # o juiz escolheu o mesmo tema: não pode, ao mesmo tempo, recusá-lo
    linhas.append({"faixa": str(r.faixa), "critico": bool(r.critico), "estrato": (str(r.faixa), bool(r.critico)), "metodo": r.metodo, "atribuido": r.tema,
                   "juiz": escolha if escolha in nomes else f"(fora da lista) {escolha}", "juiz_regras": com_regras, "igual": escolha == r.tema,
                   "aceitavel": aceitavel, "identificacao": r.identificacao})
cls = pd.DataFrame(linhas)

com_resumo = publicados
res = []
for r in com_resumo.sample(min(len(com_resumo), a.resumos), random_state=42).itertuples():
    veredito = perguntar(f"Fonte: ementa = {r.ementa} | situação = {r.situacao or 'não informada'} | regime = {r.regime or 'não informado'}\n\n"
                         f"Resumo:\n{r.resumo_executivo.split(chr(10) + 'Status:')[0]}\n\nO resumo afirma algo que NÃO está apoiado na fonte? "
                         "Responda FIEL se tudo tem apoio, ou INVENTA: <trecho sem apoio>.")
    res.append({"identificacao": r.identificacao, "fiel": veredito.upper().startswith("FIEL"), "veredito": veredito,
                "ementa": r.ementa, "situacao": r.situacao, "regime": r.regime, "resumo": r.resumo_executivo})
resumos = pd.DataFrame(res)
# Planilha para a revisão HUMANA: mesma amostra, veredito do juiz ao lado e colunas vazias para quem revisar.
# Critério sugerido: "erro" = afirma fato concreto (número, órgão, efeito, público) que não está na ementa/situação/regime;
# inferência razoável de quem é afetado e "não informado" NÃO são erro.
if len(resumos):
    planilha = resumos.assign(juiz=resumos["fiel"].map({True: "FIEL", False: "INVENTA"}),
                              veredito_juiz=resumos["veredito"].map(lambda v: " ".join(v.split())),
                              revisao_humana="", observacao="")
    planilha[["identificacao", "ementa", "situacao", "regime", "resumo", "juiz", "veredito_juiz", "revisao_humana", "observacao"]] \
        .to_csv(RAIZ / "docs" / "revisao_resumos.csv", index=False, encoding="utf-8-sig")

custo = (tokens[0] * PRECO[0] + tokens[1] * PRECO[1]) / 1e6
por_faixa = cls.groupby("faixa").agg(amostra=("igual", "size"), concordancia=("igual", "mean"), aceitavel=("aceitavel", "mean"))
por_crit = cls.groupby("critico").agg(amostra=("igual", "size"), concordancia=("igual", "mean"), aceitavel=("aceitavel", "mean"))
pct = lambda x: f"{100 * x:.0f}%"
ic = lambda serie: "{:.0f}% a {:.0f}%".format(*(100 * v for v in wilson(int(serie.sum()), len(serie))))

# Pós-estratificação: peso de cada estrato = participação dele na BASE (não na amostra)
tamanho = props.groupby(["faixa", "critico"], observed=True).size()
peso_base = (tamanho / tamanho.sum()).to_dict()
taxas = cls.groupby("estrato")[["igual", "aceitavel"]].mean()
cobertos = sum(peso_base.get(e, 0) for e in taxas.index)
ponderada = {col: sum(peso_base.get(e, 0) * v for e, v in taxas[col].items()) / cobertos for col in ("igual", "aceitavel")}


def intervalo(conta, col, rodadas=20000):
    """IC de 95% de um número ponderado: sorteia a taxa de cada estrato (Beta, a priori de Jeffreys) e aplica `conta`."""
    rng = np.random.default_rng(42)
    sorteio = {e: rng.beta(g[col].sum() + 0.5, len(g) - g[col].sum() + 0.5, rodadas) for e, g in cls.groupby("estrato")}
    baixo, alto = np.percentile(conta(sorteio), [2.5, 97.5])
    # estrato com 100% de acerto: a priori puxa o sorteio para baixo e o intervalo poderia nem conter a estimativa
    # (é o ajuste usual de Jeffreys nas pontas)
    ponto = conta(cls.groupby("estrato")[col].mean().to_dict())
    baixo, alto = min(baixo, ponto), max(alto, ponto)
    return f"{100 * baixo:.0f}% a {100 * alto:.0f}%"


media_base = lambda t: sum(peso_base[e] * t[e] for e in t) / sum(peso_base[e] for e in t)
# Temas críticos: o juiz diz se a proposição é crítica; o estrato diz se o pipeline a marcou como crítica (e[1])
criticos = set(temas.loc[temas["critico"], "nome"])
cls["juiz_critico"] = cls["juiz"].isin(criticos)
cls["regras_critico"] = cls["juiz_regras"].isin(criticos)
taxa_crit, taxa_regras = (cls.groupby("estrato")[c].mean().to_dict() for c in ("juiz_critico", "regras_critico"))
certas = lambda t: sum(peso_base[e] * t[e] for e in t if e[1])
precisao = lambda t: certas(t) / sum(peso_base[e] for e in t if e[1])
cobertura = lambda t: certas(t) / sum(peso_base[e] * t[e] for e in t)
perdidas = cls[~cls["critico"] & cls["regras_critico"]]
falsas = cls[cls["critico"] & ~cls["regras_critico"]]
part_empate = props["faixa"].astype(str).str.startswith("quase").mean()

md = [f"# Avaliação da camada de IA\n",
      f"Gerado por `scripts/avaliar_ia.py` em {datetime.now():%d/%m/%Y %H:%M}. Juiz: `{JUIZ}` (fora do pipeline, que usa `gpt-4o-mini`, `gpt-4.1-mini` e, como árbitro, `gpt-4o`), "
      f"temperatura 0. Custo da avaliação: US$ {custo:.4f} ({tokens[0]} tokens de entrada, {tokens[1]} de saída).\n",
      "**Como ler:** é uma avaliação automática (LLM como juiz), feita sobre uma amostra estratificada. Ela não substitui uma "
      "rodada humana, mas mostra onde a classificação erra mais e se a margem é um bom sinal de dúvida. *Concordância* = o juiz, "
      "sem ver a resposta, escolheu o mesmo tema. *Aceitável* = o juiz considera o tema atribuído correto, mesmo que outro também sirva; se ele próprio escolheu o mesmo tema, conta como aceitável.\n",
      f"## Classificação de tema ({len(cls)} proposições)\n",
      f"- **Estimativa para a base inteira** ({len(props)} proposições classificadas, ponderada pelo tamanho real de cada faixa): "
      f"concordância **{pct(ponderada['igual'])}** (IC 95%: {intervalo(media_base, 'igual')}) · "
      f"tema aceitável **{f"{100 * ponderada['aceitavel']:.1f}".replace('.', ',')}%** (IC 95%: {intervalo(media_base, 'aceitavel')}). "
      f"A amostra tem o mesmo número por faixa (quase empates são {pct(part_empate)} da base e um terço da amostra); "
      "a estimativa corrige esse desenho.\n",
      f"- Taxa simples na amostra: concordância {pct(cls['igual'].mean())} (IC 95%: {ic(cls['igual'])}) · "
      f"aceitável {pct(cls['aceitavel'].mean())} (IC 95%: {ic(cls['aceitavel'])}).\n",
      "| Faixa de margem | Amostra | Concordância | Aceitável |", "|---|---:|---:|---:|"]
md[-2:] = ["| Faixa de margem | Amostra | Concordância (IC 95%) | Aceitável (IC 95%) |", "|---|---:|---:|---:|"]
md += [f"| {f} | {int(x.amostra)} | {pct(x.concordancia)} ({ic(cls[cls.faixa == f]['igual'])}) | "
       f"{pct(x.aceitavel)} ({ic(cls[cls.faixa == f]['aceitavel'])}) |" for f, x in por_faixa.iterrows()]
md += ["", "| Tema crítico? | Amostra | Concordância | Aceitável |", "|---|---:|---:|---:|"]
md += [f"| {'sim' if k else 'não'} | {int(x.amostra)} | {pct(x.concordancia)} | {pct(x.aceitavel)} |" for k, x in por_crit.iterrows()]
div = cls[~cls["aceitavel"]]
md += ["", f"### Casos em que o juiz não aceitou o tema ({len(div)})", "", "| Proposição | Faixa | Tema atribuído | Tema do juiz |", "|---|---|---|---|"]
md += [f"| {r.identificacao} | {r.faixa} | {r.atribuido} | {r.juiz} |" for r in div.itertuples()] or ["| — | | | |"]
md += ["", "## Temas críticos: alertas a mais e alertas perdidos", "",
       "Crítico = Tributário e Fiscal, Trabalho e Emprego ou Tecnologia e Inovação. O juiz escolhe o tema sem ver a resposta do pipeline, "
       "e a conta é ponderada pelo tamanho de cada faixa na base. São duas medidas: com o juiz lendo **as mesmas regras de classificação do projeto** "
       "(ex.: crédito extraordinário é orçamento, seja qual for o ministério) e **sem elas**, só com a descrição dos temas. A primeira mede erro de "
       "classificação; a segunda inclui também a discordância de critério.", "",
       "| Pergunta | Juiz com as regras (IC 95%) | Juiz sem as regras (IC 95%) |", "|---|---:|---:|",
       f"| **Precisão:** das marcadas como críticas, quantas o juiz também põe num tema crítico | **{pct(precisao(taxa_regras))}** ({intervalo(precisao, 'regras_critico')}) | {pct(precisao(taxa_crit))} ({intervalo(precisao, 'juiz_critico')}) |",
       f"| **Cobertura:** das que o juiz põe num tema crítico, quantas foram marcadas | **{pct(cobertura(taxa_regras))}** ({intervalo(cobertura, 'regras_critico')}) | {pct(cobertura(taxa_crit))} ({intervalo(cobertura, 'juiz_critico')}) |", "",
       f"Na amostra, com as regras: {len(falsas)} de {int(cls['critico'].sum())} marcadas o juiz não considera críticas, e {len(perdidas)} de "
       f"{int((~cls['critico']).sum())} não marcadas ele considera. A segunda conta pesa mais na base, porque a maioria das proposições não é crítica.", "",
       "| Proposição | Tema atribuído | Tema do juiz | Efeito |", "|---|---|---|---|"]
md += [f"| {r.identificacao} | {r.atribuido} | {r.juiz_regras} | alerta que não sairia |" for r in perdidas.itertuples()]
md += [f"| {r.identificacao} | {r.atribuido} | {r.juiz_regras} | alerta a mais |" for r in falsas.itertuples()]
md += ["", f"## Fidelidade dos resumos publicados ({len(resumos)} de {len(publicados)})", "",
       f"Amostra aleatória simples dos resumos que estão no ar: população = {len(publicados)} resumos aprovados pela checagem do pipeline e "
       "escritos para a ementa, a situação e o regime atuais (o mesmo critério das views públicas). O juiz aqui é outro modelo e mais "
       "rígido: aponta qualquer detalhe que não esteja literalmente na fonte. **É a estimativa de um juiz automático, não uma taxa de "
       "erro confirmada por pessoas**; a revisão humana dos casos apontados é o passo seguinte.", "",
       f"- Resumos sem afirmação fora da fonte: **{pct(resumos['fiel'].mean()) if len(resumos) else '—'}**"
       + (f" (IC 95%: {ic(resumos['fiel'])})" if len(resumos) else ""), ""]
inv = resumos[~resumos["fiel"]] if len(resumos) else resumos
if len(inv):
    md += ["| Proposição | O que o juiz apontou |", "|---|---|"] + [f"| {r.identificacao} | {" ".join(r.veredito.split()).replace('|', '/')[:220]} |" for r in inv.itertuples()]
md += ["", "## Como isso entra na operação",
       "- Quando há tema crítico entre os 3 mais próximos, o `gpt-4.1-mini` dá duas opiniões entre os 15 temas e o `gpt-4o` decide quando discordam. Nos demais, a margem é o sinal de dúvida: quase empates vão para o desempate do LLM e os de tema crítico com menor margem "
       "ficam listados no dashboard para conferência por amostragem. O juiz oscila mesmo com temperatura 0: em três rodadas de 14/12/2026 sobre a mesma amostra, a concordância por faixa variou até 12 pontos, então diferenças entre a faixa média e a dos quase empates não são conclusivas.",
       "- Os resumos só são publicados depois de duas travas: formato (as duas linhas do LLM: o que muda · quem é afetado; a linha Status é regra fixa, e o juiz não a avalia) e fidelidade "
       "(um segundo LLM confere com a ementa). Este juiz, mais rígido, mede o que ainda escapa.",
       "- Revisão humana: a mesma amostra está em [`docs/revisao_resumos.csv`](revisao_resumos.csv), com o veredito do juiz ao lado e as "
       "colunas `revisao_humana` (FIEL/ERRO) e `observacao` vazias. Critério: é erro afirmar fato concreto que não está na fonte; "
       "inferir o público afetado ou dizer \"não informado\" não é erro.",
       "- Rodar de novo: `python scripts/avaliar_ia.py` (só lê o banco; o custo aparece no topo deste arquivo)."]
(RAIZ / "docs" / "avaliacao_ia.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print(json.dumps({"classificacao": len(cls), "concordancia": round(cls["igual"].mean(), 3), "aceitavel": round(cls["aceitavel"].mean(), 3),
                  "concordancia_base": round(ponderada["igual"], 3), "aceitavel_base": round(ponderada["aceitavel"], 3),
                  "precisao_critico": round(precisao(taxa_crit), 3), "cobertura_critico": round(cobertura(taxa_crit), 3),
                  "precisao_regras": round(precisao(taxa_regras), 3), "cobertura_regras": round(cobertura(taxa_regras), 3),
                  "resumos": len(resumos), "fieis": round(resumos["fiel"].mean(), 3) if len(resumos) else None, "custo_usd": round(custo, 4)}))
