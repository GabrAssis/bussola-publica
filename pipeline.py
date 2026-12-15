"""Orquestrador do pipeline: executa os notebooks em ordem, de ponta a ponta.

    python pipeline.py                 # carga padrão (DIAS do .env, padrão 30)
    python pipeline.py --dias 3        # execução diária incremental
    python pipeline.py --amostra 10    # IA só para 10 proposições (medir custo)
    python pipeline.py --pular-extracao  # reprocessa o último JSON bruto sem chamar a API
    python pipeline.py --retomar         # extração caiu no meio? reaproveita o que já foi salvo hoje
    python pipeline.py --reclassificar   # reclassifica o tema de todas as proposições (reusa os embeddings)
    python pipeline.py --se-nao-rodou-hoje  # usado pelo cron de segurança: não roda se o n8n já rodou hoje
    python pipeline.py --disparo n8n-123 --origem n8n  # id do disparo: o n8n acompanha exatamente esta execução

Cada execução é registrada na tabela pipeline_execucoes (rodando → sucesso | erro) e os
notebooks executados (com as saídas) ficam em execucoes/<id>/ para auditoria.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import traceback
from pathlib import Path

import nbformat
from dotenv import load_dotenv
from nbclient import NotebookClient
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parent
NOTEBOOKS = ROOT / "notebooks"
ETAPAS = ["02_extracao.ipynb", "03_transformacao_carga.ipynb", "04_camada_ia.ipynb"]
SQL_DIR = ROOT / "sql"


def engine():
    url = os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)


def executar(nome: str, saida: Path) -> None:
    nb = nbformat.read(NOTEBOOKS / nome, as_version=4)
    try:
        NotebookClient(nb, timeout=1800, kernel_name="python3",
                       resources={"metadata": {"path": str(NOTEBOOKS)}}).execute()
    finally:
        nbformat.write(nb, saida / nome)   # grava mesmo se falhar: o notebook com o erro é a evidência


def aplicar_schema(eng) -> None:
    """Cria/atualiza o schema ANTES de registrar a execução: assim até a 1ª execução fica em pipeline_execucoes."""
    with eng.begin() as con:
        driver = con.connection.driver_connection
        for arq in sorted(SQL_DIR.glob("0*.sql")):
            driver.execute(arq.read_text(encoding="utf-8"))


AUTOMATICA = "(origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%'))"   # cron de segurança ou disparo com o id gerado pelo n8n


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int)
    ap.add_argument("--amostra", type=int)
    ap.add_argument("--pular-extracao", action="store_true")
    ap.add_argument("--retomar", action="store_true")
    ap.add_argument("--reclassificar", action="store_true")
    ap.add_argument("--se-nao-rodou-hoje", action="store_true")
    ap.add_argument("--disparo", help="id enviado por quem disparou (n8n), gravado na execução")
    ap.add_argument("--origem", default="manual", choices=["manual", "n8n", "agendado"])
    a = ap.parse_args()
    if a.disparo and not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", a.disparo):
        ap.error("--disparo: use só letras, números e _ . : - (até 80)")
    if a.retomar:
        os.environ["RETOMAR"] = "1"
    if a.reclassificar:
        os.environ["RECLASSIFICAR"] = "1"
    if a.dias:
        os.environ["DIAS"] = str(a.dias)
    if a.amostra:
        os.environ["AMOSTRA"] = str(a.amostra)
    if a.pular_extracao:
        # reprocessa o último bruto salvo: TODOS os notebooks usam a janela dele (a registrada é a que foi lida)
        import json
        pastas = [p for p in (ROOT / "data" / "raw").glob("*_*") if (p / "_janela.json").exists()]
        if not pastas:
            ap.error("--pular-extracao: não há JSON bruto em data/raw")
        janela = json.loads((max(pastas, key=lambda p: p.stat().st_mtime) / "_janela.json").read_text())
        os.environ["DATA_FIM"], os.environ["DIAS"] = janela["fim"], str(janela["dias"])
        print(f"--pular-extracao: janela do bruto {janela['inicio']} a {janela['fim']}")

    eng = engine()
    aplicar_schema(eng)
    with eng.begin() as con:
        # execução que morreu sem finalizar (máquina desligada, job cancelado) não pode ficar "rodando" para sempre:
        # passa a erro, e o painel de saúde e o n8n enxergam a falha. O job do Actions tem limite de 45 min; 2 h é folga.
        con.execute(text("""update pipeline_execucoes set status = 'erro', finalizado_em = now(),
                               erro = 'interrompida: não finalizou em 2 horas (processo encerrado antes do fim)'
                             where status = 'rodando' and iniciado_em < now() - interval '2 hours'"""))
        if a.se_nao_rodou_hoje:
            # só conta execução AUTOMÁTICA (n8n ou o próprio cron): um teste manual não substitui a carga diária
            ja_rodou = con.execute(text("""select count(*) from pipeline_execucoes where status = 'sucesso'
                and (origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%'))
                and (iniciado_em at time zone 'America/Sao_Paulo')::date = (now() at time zone 'America/Sao_Paulo')::date""")).scalar()
            if ja_rodou:
                print("A carga automática de hoje já rodou com sucesso (n8n ou cron). Nada a fazer.")
                return 0
        # Lacuna: se a última carga automática bem-sucedida terminou há mais dias que a janela pedida (n8n e cron fora do ar),
        # esta execução automática amplia a janela até cobrir o buraco (no máximo 90 dias). Nada fica sem extrair.
        if a.origem in ("n8n", "agendado"):
            # carga COMPLETA: sucesso e nenhuma chamada da API falhou. Uma carga parcial (falhas abaixo de 5%) não conta,
            # então a próxima automática busca de novo a janela dela e recupera o que faltou.
            ultimo_fim = con.execute(text("""select max(janela_fim) from pipeline_execucoes
                where status = 'sucesso' and coalesce((linhas ->> 'falhas_api')::int, 0) = 0 and """ + AUTOMATICA)).scalar()
            if ultimo_fim:
                hoje = con.execute(text("select (now() at time zone 'America/Sao_Paulo')::date")).scalar()
                necessarios = min(90, (hoje - ultimo_fim).days + 1)
                if necessarios > (a.dias or 3):
                    print(f"Lacuna desde {ultimo_fim}: janela ampliada de {a.dias or 3} para {necessarios} dias")
                    a.dias = necessarios
                    os.environ["DIAS"] = str(necessarios)
        os.environ["ORIGEM"] = a.origem
        exec_id = con.execute(text("insert into pipeline_execucoes (disparo, origem) values (:d, :o) returning id"),
                              {"d": a.disparo, "o": a.origem}).scalar()
    os.environ["EXEC_ID"] = str(exec_id)
    saida = ROOT / "execucoes" / str(exec_id)
    saida.mkdir(parents=True, exist_ok=True)

    etapas = ETAPAS[1:] if a.pular_extracao else ETAPAS
    try:
        for etapa in etapas:
            print(f"▶ {etapa}", flush=True)
            executar(etapa, saida)
            print(f"✔ {etapa}", flush=True)
        status, erro = "sucesso", None
    except Exception as exc:  # noqa: BLE001
        status, erro = "erro", f"{type(exc).__name__}: {str(exc)[-1500:]}"
        traceback.print_exc()

    with eng.begin() as con:
        con.execute(text("update pipeline_execucoes set status = :s, erro = :e, finalizado_em = now() where id = :i"),
                    {"s": status, "e": erro, "i": exec_id})
    print(f"Pipeline {status} (execução {exec_id})")
    return 0 if status == "sucesso" else 1


if __name__ == "__main__":
    sys.exit(main())
