"""Orquestrador do pipeline: executa os notebooks em ordem, de ponta a ponta.

    python pipeline.py                 # carga padrão (DIAS do .env, padrão 30)
    python pipeline.py --dias 3        # execução diária incremental
    python pipeline.py --amostra 10    # IA só para 10 proposições (medir custo)
    python pipeline.py --pular-extracao  # reprocessa o último JSON bruto sem chamar a API

Cada execução é registrada na tabela pipeline_execucoes (rodando → sucesso | erro) e os
notebooks executados (com as saídas) ficam em execucoes/<id>/ para auditoria.
"""
from __future__ import annotations

import argparse
import os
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


def engine():
    url = os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)


def executar(nome: str, saida: Path) -> None:
    nb = nbformat.read(NOTEBOOKS / nome, as_version=4)
    NotebookClient(nb, timeout=1800, kernel_name="python3",
                   resources={"metadata": {"path": str(NOTEBOOKS)}}).execute()
    nbformat.write(nb, saida / nome)


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int)
    ap.add_argument("--amostra", type=int)
    ap.add_argument("--pular-extracao", action="store_true")
    a = ap.parse_args()
    if a.dias:
        os.environ["DIAS"] = str(a.dias)
    if a.amostra:
        os.environ["AMOSTRA"] = str(a.amostra)

    eng = engine()
    with eng.begin() as con:   # a tabela pode não existir na 1ª execução: o notebook 03 cria
        existe = con.execute(text("select to_regclass('public.pipeline_execucoes') is not null")).scalar()
        exec_id = con.execute(text("insert into pipeline_execucoes default values returning id")).scalar() if existe else None
    if exec_id:
        os.environ["EXEC_ID"] = str(exec_id)
    saida = ROOT / "execucoes" / str(exec_id or "primeira")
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

    if exec_id:
        with eng.begin() as con:
            con.execute(text("update pipeline_execucoes set status = :s, erro = :e, finalizado_em = now() where id = :i"),
                        {"s": status, "e": erro, "i": exec_id})
    print(f"Pipeline {status} (execução {exec_id})")
    return 0 if status == "sucesso" else 1


if __name__ == "__main__":
    sys.exit(main())
