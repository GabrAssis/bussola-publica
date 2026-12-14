"""Exporta do banco os dados que o portal (docs/index.html) usa offline.

- docs/data/snapshot.js   → fotografia das views dash_* (o dashboard usa se o banco ao vivo não responder)
- docs/data/dicionario.js → dicionário de dados lido dos COMMENT ON do banco (aba "Banco de dados")

Arquivos .js (e não .json) para o portal abrir até com duplo clique (file://), sem servidor.

    python scripts/exportar_portal.py
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
SAIDA = ROOT / "docs" / "data"
DASH = ["dash_resumo", "dash_temas", "dash_tema_semana", "dash_top", "dash_partidos",
        "dash_deputados", "dash_despesas", "dash_execucoes", "dash_custos",
        "dash_indicadores", "dash_urgentes", "dash_funil", "dash_autores_criticos", "dash_origem", "dash_coesao", "dash_revisar"]


def conv(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return v


def linhas(cur, sql, params=None):
    cur.execute(sql, params)
    return [{k: conv(v) for k, v in r.items()} for r in cur.fetchall()]


def main():
    SAIDA.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as con, con.cursor() as cur:
        snap = {v: linhas(cur, f"select * from {v}") for v in DASH}
        snap["_gerado_em"] = datetime.now().isoformat(timespec="minutes")

        objetos = linhas(cur, """
            select c.relname as nome, case c.relkind when 'v' then 'view' else 'tabela' end as tipo,
                   obj_description(c.oid, 'pg_class') as descricao, c.reltuples::bigint as linhas_aprox
            from pg_class c join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relkind in ('r', 'v') order by c.relkind, c.relname""")
        colunas = linhas(cur, """
            select c.table_name as objeto, c.column_name as coluna, c.ordinal_position as ordem,
                   case when c.data_type = 'USER-DEFINED' then c.udt_name
                        when c.character_maximum_length is not null then c.data_type || '(' || c.character_maximum_length || ')'
                        when c.data_type = 'numeric' and c.numeric_precision is not null
                             then 'numeric(' || c.numeric_precision || ',' || c.numeric_scale || ')'
                        else c.data_type end as tipo,
                   c.is_nullable = 'YES' as nulo,
                   col_description(format('%I.%I', c.table_schema, c.table_name)::regclass, c.ordinal_position) as descricao
            from information_schema.columns c where c.table_schema = 'public'
            order by c.table_name, c.ordinal_position""")
        chaves = linhas(cur, """
            select tc.table_name as objeto, kcu.column_name as coluna, tc.constraint_type as tipo,
                   ccu.table_name as ref_tabela
            from information_schema.table_constraints tc
            join information_schema.key_column_usage kcu
              on kcu.constraint_name = tc.constraint_name and kcu.table_schema = tc.table_schema
            left join information_schema.constraint_column_usage ccu
              on ccu.constraint_name = tc.constraint_name and tc.constraint_type = 'FOREIGN KEY'
            where tc.table_schema = 'public' and tc.constraint_type in ('PRIMARY KEY', 'FOREIGN KEY')""")
        # contagem exata das tabelas (reltuples é estimativa)
        for o in objetos:
            if o["tipo"] == "tabela":
                cur.execute(f'select count(*) as n from "{o["nome"]}"')
                o["linhas"] = cur.fetchone()["n"]

    for c in colunas:
        ks = [k for k in chaves if k["objeto"] == c["objeto"] and k["coluna"] == c["coluna"]]
        c["pk"] = any(k["tipo"] == "PRIMARY KEY" for k in ks)
        c["fk"] = next((k["ref_tabela"] for k in ks if k["tipo"] == "FOREIGN KEY"), None)
    dic = {"objetos": objetos, "colunas": colunas, "_gerado_em": snap["_gerado_em"]}

    (SAIDA / "snapshot.js").write_text("window.SNAPSHOT = " + json.dumps(snap, ensure_ascii=False) + ";\n", encoding="utf-8")
    (SAIDA / "dicionario.js").write_text("window.DICIONARIO = " + json.dumps(dic, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"snapshot: {sum(len(v) for k, v in snap.items() if isinstance(v, list))} linhas · "
          f"dicionário: {len(objetos)} objetos, {len(colunas)} colunas")


if __name__ == "__main__":
    main()
