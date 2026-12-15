"""Orquestrador do pipeline: executa os notebooks em ordem, de ponta a ponta.

    python pipeline.py                 # carga padrão (DIAS do .env, padrão 30)
    python pipeline.py --dias 3        # execução diária incremental
    python pipeline.py --amostra 10    # IA só para 10 proposições (medir custo)
    python pipeline.py --pular-extracao  # reprocessa o último JSON bruto sem chamar a API (recusa bruto mais velho que o banco; --forcar passa)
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
import time
import traceback
from datetime import timedelta
from pathlib import Path

import nbformat
import psycopg
from dotenv import load_dotenv
from nbclient import NotebookClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from recuperacao import Carga, proxima_janela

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


CONEXAO_CAIU = re.compile(r"server closed the connection|connection (?:timed out|reset|refused|is lost)|could not receive data|SSL (?:SYSCALL|connection)", re.I)


def executar_com_reserva(nome: str, saida: Path) -> None:
    """Conexão com o banco que cai no meio: roda o notebook mais uma vez. É seguro porque a gravação é idempotente (upsert e
    substituição em transação) e a IA só refaz o que ficou sem gravar. Qualquer outro erro sobe na hora."""
    try:
        executar(nome, saida)
    except Exception as exc:  # noqa: BLE001
        if not CONEXAO_CAIU.search(str(exc)):
            raise
        print(f"{nome}: a conexão com o banco caiu; tentando mais uma vez em 75 s", flush=True)
        time.sleep(75)                    # o banco solta em 60 s a transação que ficou órfã (limite definido em engine(), notebook 00)
        executar(nome, saida)


def senha_publicada(url_do_banco: str, readme: str) -> str | None:
    """Senha do usuário público `leitor`, lida do README: é publicada de propósito e só permite SELECT.

    Só vale se o README for DESTE projeto do Supabase: num fork que esqueceu de trocar a linha, a senha daqui não vai para o banco de lá."""
    m = re.search(r"postgresql://leitor\.(\w+):([\w-]+)@", readme)
    return m[2] if m and f".{m[1]}:" in url_do_banco else None


def aplicar_schema(eng, tentativas: int = 3) -> None:
    """Cria/atualiza o schema ANTES de registrar a execução: assim até a 1ª execução fica em pipeline_execucoes.

    `alter table` e `drop view` precisam da tabela livre. Quem usa a senha pública do `leitor` poderia segurá-la com uma
    transação aberta: por isso as sessões dele são encerradas antes e a espera por tabela ocupada é de no máximo 15 s."""
    for tentativa in range(1, tentativas + 1):
        try:
            with eng.begin() as con:
                _aplicar_sql(con)
            return
        except (OperationalError, psycopg.OperationalError) as exc:   # tabela ocupada (lock_timeout) ou conexão caída: nada foi aplicado
            if tentativa == tentativas:
                raise
            print(f"schema: tentativa {tentativa}/{tentativas} não conseguiu a tabela livre ({type(exc).__name__}); tentando de novo")
            time.sleep(5 * tentativa)


def _aplicar_sql(con) -> None:
    driver = con.connection.driver_connection
    con.execute(text("select pg_terminate_backend(pid) from pg_stat_activity where usename = 'leitor' and xact_start is not null"))
    con.execute(text("set local lock_timeout = '15s'"))
    for arq in sorted(SQL_DIR.glob("0*.sql")):
        driver.execute(arq.read_text(encoding="utf-8"))
    # Qualquer usuário Postgres pode trocar a própria senha. Quem usasse a senha pública para isso trancaria os
    # avaliadores: a cada execução ela volta a ser a do README. (senha_publicada só aceita letras, números, _ e -)
    senha = senha_publicada(os.environ.get("DATABASE_URL", ""), (ROOT / "README.md").read_text(encoding="utf-8"))
    if senha and con.execute(text("select 1 from pg_roles where rolname = 'leitor'")).scalar():
        driver.execute(f"alter role leitor password '{senha}'")


def descrever_erro(exc: BaseException) -> str:
    """1ª linha: a causa (é o que vai no e-mail de falha). Depois, o fim do rastro, sem os códigos de cor do Jupyter."""
    texto = re.sub(r"\x1b\[[0-9;]*m", "", str(exc)).strip()
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    causas = [l for l in linhas if re.match(r"[\w.]*(Error|Exception|Interrupt|Exit)\b", l)]     # o SQLAlchemy termina com o SQL e um link
    return f"{(causas or linhas or [type(exc).__name__])[-1][:300]}\n{type(exc).__name__}: {texto[-1500:]}"


AUTOMATICA = "(origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%'))"   # cron de segurança ou disparo AGENDADO do n8n (teste = 'n8nteste-')
COMPLETA = "status = 'sucesso' and coalesce((linhas ->> 'falhas_api')::int, -1) = 0"     # nenhuma chamada da API falhou; sem o registro (cargas antigas) não conta como completa


def bruto_velho(salvo_em, ultima_carga) -> bool:
    """O JSON bruto foi salvo antes de a última carga com sucesso começar? (segundos desde 1970; None = banco vazio)"""
    return ultima_carga is not None and salvo_em < float(ultima_carga)


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int)
    ap.add_argument("--amostra", type=int)
    ap.add_argument("--pular-extracao", action="store_true")
    ap.add_argument("--forcar", action="store_true")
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
        bruto = max(pastas, key=lambda p: p.stat().st_mtime) / "_janela.json"
        janela = json.loads(bruto.read_text())
        os.environ["DATA_FIM"], os.environ["DIAS"] = janela["fim"], str(janela["dias"])
        print(f"--pular-extracao: janela do bruto {janela['inicio']} a {janela['fim']}")

    eng = engine()
    if a.pular_extracao and not a.forcar:
        # bruto mais velho que a última carga traria de volta situações antigas e apagaria despesas mais novas
        with eng.connect() as con:
            ultima = con.execute(text("select extract(epoch from max(iniciado_em)) from pipeline_execucoes where status = 'sucesso'")).scalar() \
                if con.execute(text("select to_regclass('pipeline_execucoes')")).scalar() else None
        if bruto_velho(max(f.stat().st_mtime for f in bruto.parent.glob("*.json")), ultima):
            ap.error("--pular-extracao: o JSON bruto é mais velho que a última carga do banco; extraia de novo ou use --forcar")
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
        # Recuperação automática (a regra está em recuperacao.py). Só nas execuções automáticas: teste manual respeita o --dias
        janela = None
        if a.origem in ("n8n", "agendado"):
            hoje = con.execute(text("select (now() at time zone 'America/Sao_Paulo')::date as hoje")).scalar()
            # entram também as tentativas que terminaram em erro: sem elas, um período antigo que falha sempre seria
            # tentado todo dia e os dados de hoje nunca teriam a vez
            historico = con.execute(text("select janela_inicio, janela_fim, (iniciado_em at time zone 'America/Sao_Paulo')::date, "
                                         + COMPLETA + """ from pipeline_execucoes
                where status in ('sucesso', 'erro') and janela_inicio is not null and janela_fim is not null order by id""")).all()
            janela = proxima_janela([Carga(*linha) for linha in historico], hoje, a.dias or 3)
            if janela.motivo:
                print(janela.motivo)
            os.environ["DIAS"], os.environ["DATA_FIM"] = str(janela.dias), janela.fim.isoformat()
        os.environ["ORIGEM"] = a.origem
        fim = janela.fim if janela else None           # automática: a janela fica registrada já no início, mesmo que a carga falhe
        inicio = fim - timedelta(days=janela.dias - 1) if janela else None
        exec_id = con.execute(text("""insert into pipeline_execucoes (disparo, origem, janela_inicio, janela_fim)
                                      values (:d, :o, :i, :f) returning id"""),
                              {"d": a.disparo, "o": a.origem, "i": inicio, "f": fim}).scalar()
    os.environ["EXEC_ID"] = str(exec_id)
    saida = ROOT / "execucoes" / str(exec_id)
    saida.mkdir(parents=True, exist_ok=True)

    etapas = ETAPAS[1:] if a.pular_extracao else ETAPAS
    try:
        for etapa in etapas:
            print(f"▶ {etapa}", flush=True)
            executar_com_reserva(etapa, saida)
            print(f"✔ {etapa}", flush=True)
        status, erro = "sucesso", None
    except Exception as exc:  # noqa: BLE001
        status, erro = "erro", descrever_erro(exc)
        traceback.print_exc()

    with eng.begin() as con:
        con.execute(text("update pipeline_execucoes set status = :s, erro = :e, finalizado_em = now() where id = :i"),
                    {"s": status, "e": erro, "i": exec_id})
    print(f"Pipeline {status} (execução {exec_id})")
    return 0 if status == "sucesso" else 1


if __name__ == "__main__":
    sys.exit(main())
