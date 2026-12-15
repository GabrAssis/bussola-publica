"""Cria (ou troca a senha de) o usuário n8n_bussola, usado pelo fluxo diário do n8n.

Roda UMA vez, fora do pipeline, por quem administra o banco:
    python scripts/criar_usuario_n8n.py
A senha vem de N8N_DB_PASSWORD no .env; se não existir, uma senha forte é gerada e gravada lá (nunca é impressa).
As permissões (só leitura + escrita em alertas.enviado_em) ficam em sql/06_usuario_n8n.sql, que o pipeline reaplica.
"""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

RAIZ = Path(__file__).resolve().parent.parent
ENV = RAIZ / ".env"
load_dotenv(ENV)

senha = os.getenv("N8N_DB_PASSWORD")
if not senha:
    senha = secrets.token_urlsafe(24)
    with ENV.open("a", encoding="utf-8") as f:
        f.write(f"\n# Senha do usuário n8n_bussola (credencial Postgres do fluxo diário no n8n)\nN8N_DB_PASSWORD={senha}\n")
    print("Senha nova gravada em .env (N8N_DB_PASSWORD).")

eng = create_engine(os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1))
with eng.begin() as con:
    existe = con.execute(text("select 1 from pg_roles where rolname = 'n8n_bussola'")).scalar()
    driver = con.connection.driver_connection
    # a senha vai como literal escapado pelo próprio psycopg (CREATE/ALTER ROLE não aceitam parâmetro)
    from psycopg import sql
    comando = "alter role n8n_bussola with login password {}" if existe else \
              "create role n8n_bussola with login nosuperuser nocreatedb nocreaterole noinherit password {}"
    driver.execute(sql.SQL(comando).format(sql.Literal(senha)))
    driver.execute((RAIZ / "sql" / "06_usuario_n8n.sql").read_text(encoding="utf-8"))
print("Usuário n8n_bussola", "atualizado" if existe else "criado", "e permissões aplicadas.")
