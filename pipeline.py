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
from datetime import timedelta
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


AUTOMATICA = "(origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%'))"   # cron de segurança ou disparo AGENDADO do n8n (teste = 'n8nteste-')
COMPLETA = "status = 'sucesso' and coalesce((linhas ->> 'falhas_api')::int, 0) = 0"     # nenhuma chamada da API falhou
PARCIAL = "status = 'sucesso' and coalesce((linhas ->> 'falhas_api')::int, 0) > 0"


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
        # A proteção do usuário público `leitor` depende do job `limita_leitor` do pg_cron: se ele sumir ou parar,
        # o aviso aparece no log de toda execução (o Actions guarda o log), em vez de a falha passar em silêncio.
        if con.execute(text("select 1 from pg_roles where rolname = 'leitor'")).scalar():
            job = "sem pg_cron"
            if con.execute(text("select to_regclass('cron.job') is not null")).scalar():   # consulta separada: sem pg_cron, cron.job nem existe
                job = con.execute(text("""select case when active then 'ativo' else 'inativo' end
                                          from cron.job where jobname = 'limita_leitor'""")).scalar() or "ausente"
            if job != "ativo":
                print(f"AVISO: job de proteção do leitor (pg_cron limita_leitor) está {job}; "
                      "o limite de 30 s por consulta do usuário público não está sendo imposto")
        if a.se_nao_rodou_hoje:
            # só conta execução AUTOMÁTICA e COMPLETA: teste manual não substitui a carga diária, e carga parcial
            # (algumas chamadas da API falharam) faz o cron rodar de novo
            ja_rodou = con.execute(text("""select count(*) from pipeline_execucoes where """ + COMPLETA + """
                and """ + AUTOMATICA + """
                and (iniciado_em at time zone 'America/Sao_Paulo')::date = (now() at time zone 'America/Sao_Paulo')::date""")).scalar()
            if ja_rodou:
                print("A carga automática de hoje já rodou completa (n8n ou cron). Nada a fazer.")
                return 0
        # Recuperação automática (só nas execuções automáticas; um teste manual respeita o --dias pedido):
        #  - cobertura = fim da última carga COMPLETA de qualquer origem (um teste manual completo também cobre o período);
        #  - dia sem nenhuma carga completa entre a mais antiga e a mais recente (lacuna na união das janelas) volta a ser buscado;
        #  - o trecho de uma carga PARCIAL que nenhuma carga completa posterior cobriu (união das janelas) volta a ser buscado;
        #  - a janela começa no ponto mais antigo pendente. Se passar de 90 dias, processa os 90 mais antigos primeiro e as
        #    execuções seguintes continuam de onde esta parou (janelas sucessivas, nada fica para trás).
        if a.origem in ("n8n", "agendado"):
            hoje = con.execute(text("select (now() at time zone 'America/Sao_Paulo')::date")).scalar()
            completas = con.execute(text("select id, janela_inicio, janela_fim from pipeline_execucoes where " + COMPLETA
                                         + " and janela_inicio is not null and janela_fim is not null")).all()
            parciais = con.execute(text("select id, janela_inicio, janela_fim from pipeline_execucoes where " + PARCIAL
                                        + " and janela_inicio is not null and janela_fim is not null")).all()
            cobertura = max((c.janela_fim for c in completas), default=None)
            pendentes = [cobertura] if cobertura else []
            # Lacuna ENTRE cargas completas (ex.: parada longa e depois um teste manual curto, que empurra o fim máximo
            # para hoje): percorre a união de TODAS as janelas completas, desde a mais antiga, e o 1º dia não coberto
            # volta a ser buscado. Sem lacuna, a cobertura contínua vai até `cobertura` e nada muda.
            d = None
            for ci, cf in sorted((c.janela_inicio, c.janela_fim) for c in completas):
                if d is not None and ci > d:
                    pendentes.append(d)
                    break
                d = cf + timedelta(days=1) if d is None else max(d, cf + timedelta(days=1))
            for p in parciais:
                # 1ª data da janela parcial que NENHUMA carga completa posterior cobriu. Usa a UNIÃO das janelas completas
                # (não exige uma única janela que contenha a parcial inteira): duas cargas de 90 dias seguidas fecham uma
                # parcial que cruza a divisa entre elas, e a recuperação não repete a mesma janela para sempre.
                d = p.janela_inicio
                for ci, cf in sorted((c.janela_inicio, c.janela_fim) for c in completas if c.id > p.id):
                    if ci > d:
                        break
                    d = max(d, cf + timedelta(days=1))
                if d <= p.janela_fim:
                    pendentes.append(d)
            inicio = min(pendentes, default=None)
            if inicio:
                pedidos = a.dias or 3
                necessarios = (hoje - inicio).days + 1
                if necessarios > 90:
                    fim = inicio + timedelta(days=89)
                    print(f"Lacuna longa desde {inicio}: esta execução cobre {inicio} a {fim}; as próximas seguem até hoje")
                    a.dias = 90
                    os.environ["DIAS"], os.environ["DATA_FIM"] = "90", fim.isoformat()
                elif necessarios > pedidos:
                    print(f"Pendente desde {inicio}: janela ampliada de {pedidos} para {necessarios} dias")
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
