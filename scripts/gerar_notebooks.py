"""Gera os notebooks do projeto Bússola Pública (markdown explicativo + código comentado)."""
import sys
from pathlib import Path

import nbformat as nbf

DEST = Path(sys.argv[1])
DEST.mkdir(parents=True, exist_ok=True)


def nb(nome, celulas):
    n = nbf.v4.new_notebook()
    n.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    n.cells = [nbf.v4.new_markdown_cell(c[1].strip()) if c[0] == "md" else nbf.v4.new_code_cell(c[1].strip())
               for c in celulas]
    nbf.write(n, DEST / nome)
    print("ok", nome)


# ════════════════════════════════════════════════════════════════════════════
nb("00_config.ipynb", [
("md", '''
# 00 · Configuração compartilhada

Este notebook **não é rodado sozinho**: os outros notebooks começam com `%run ./00_config.ipynb`,
que executa este arquivo e deixa disponíveis as variáveis e funções abaixo.

Por que centralizar? Para que caminhos, parâmetros e a conexão com o banco existam **em um lugar só**.
Se amanhã mudarmos a janela de ingestão ou o modelo de IA, mudamos aqui e vale para o pipeline inteiro.
'''),
("md", '''
## 1. Bibliotecas e caminhos
- `Path` monta caminhos que funcionam no Windows e no Linux (o GitHub Actions roda em Linux).
- `load_dotenv` lê o arquivo `.env` (que **não vai para o GitHub**) e coloca as chaves secretas em variáveis de ambiente.
'''),
("code", '''
import os
import json
import logging
from pathlib import Path
from datetime import date, timedelta

from dotenv import load_dotenv

# Descobre a raiz do projeto: se o notebook está rodando dentro de /notebooks, a raiz é a pasta de cima
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
load_dotenv(ROOT / ".env")             # carrega DATABASE_URL, OPENAI_API_KEY etc.

RAW_DIR = ROOT / "data" / "raw"        # onde o JSON bruto é salvo (camada "bronze")
SQL_DIR = ROOT / "sql"                 # scripts que criam as tabelas e views
API_BASE = "https://dadosabertos.camara.leg.br/api/v2"
print("Raiz do projeto:", ROOT)
'''),
("md", '''
## 2. Parâmetros de negócio
Decisões que tomei na exploração (notebook 01):
- **`DIAS`**: janela de ingestão. Carga inicial = 30 dias; a execução diária usa uma janela curta (ex.: 3 dias), porque a carga é idempotente (rodar de novo não duplica).
- **`TIPOS_PROPOSICAO`**: só os tipos que **mudam regra para empresas** (PL, PLP, PEC, MPV, PDL). Os outros ~93% do volume (pareceres, substitutivos, requerimentos, emendas) não criam norma nova.
- **`ID_ORGAO_PLENARIO = 180`**: votações do Plenário são as que decidem; votações de comissão são numerosas e quase nunca nominais.
- **`AMOSTRA`**: se definida, a camada de IA roda só para N proposições em cada passo pago (embeddings novos, reclassificação, checagem de resumos antigos e resumos novos) — é como medimos custo antes de rodar para tudo.
'''),
("code", '''
DIAS = int(os.getenv("DIAS", "30"))
FIM = date.fromisoformat(os.getenv("DATA_FIM")) if os.getenv("DATA_FIM") else date.today()
INICIO = FIM - timedelta(days=DIAS - 1)          # DIAS datas civis, com início e fim incluídos (em /votacoes a API não devolve o último dia pedido: o notebook 02 compensa)

TIPOS_PROPOSICAO = ["PL", "PLP", "PEC", "MPV", "PDL"]
ID_ORGAO_PLENARIO = 180
ID_LEGISLATURA = 57                    # legislatura atual (2023–2027)

# Camada de IA
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")
CHAT_MODEL_FORTE = os.getenv("CHAT_MODEL_FORTE", "gpt-4.1-mini")   # onde o erro custa caro: tema crítico e resumo publicado
CHAT_MODEL_ARBITRO = os.getenv("CHAT_MODEL_ARBITRO", "gpt-4o")      # decide o tema crítico quando as duas opiniões discordam e confere os resumos
AMOSTRA = int(os.getenv("AMOSTRA")) if os.getenv("AMOSTRA") else None
RECLASSIFICAR = os.getenv("RECLASSIFICAR") == "1"   # refaz o tema de todas as proposições (sem novo custo de embedding)
RETOMAR = os.getenv("RETOMAR") == "1"               # extração: reaproveita as etapas já salvas hoje e busca só o que falta

# Id da execução do pipeline (preenchido pelo pipeline.py; vazio quando rodamos o notebook na mão)
EXEC_ID = int(os.getenv("EXEC_ID")) if os.getenv("EXEC_ID") else None

print(f"Janela: {INICIO} → {FIM} ({DIAS} dias) | tipos: {TIPOS_PROPOSICAO} | amostra IA: {AMOSTRA}")
'''),
("md", '''
## 3. Log e conexão com o banco
- O `logging` imprime data/hora + mensagem: quando o pipeline roda sozinho às 6h, é o log que conta o que aconteceu.
- `engine()` cria a conexão com o PostgreSQL do Supabase via **SQLAlchemy** usando o driver **psycopg 3**.
  A connection string vem do `.env` — a senha nunca aparece no código.
'''),
("code", '''
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", force=True)
log = logging.getLogger("bussola")


def engine():
    """Cria a conexão com o Postgres (Supabase) a partir da variável DATABASE_URL do .env."""
    from sqlalchemy import create_engine, event
    url = os.getenv("DATABASE_URL", "")
    if not url:
        raise RuntimeError("DATABASE_URL não definido no .env")
    # o SQLAlchemy precisa saber qual driver usar: postgresql+psycopg
    url = url.replace("postgresql://", "postgresql+psycopg://", 1).replace("postgres://", "postgresql+psycopg://", 1)
    eng = create_engine(url, pool_pre_ping=True)   # pre_ping: testa a conexão antes de usar

    @event.listens_for(eng, "connect")
    def limite(conexao, _):                        # se a rede cair no meio, o banco solta a transação órfã em 1 min (e as tabelas com ela)
        with conexao.cursor() as cur:
            cur.execute("set idle_in_transaction_session_timeout = '60s'")
        conexao.commit()
    return eng
'''),
])

# ════════════════════════════════════════════════════════════════════════════
nb("01_exploracao_api.ipynb", [
("md", '''
# 01 · Exploração da API da Câmara

> *Curiosidade primeiro, código depois.* Antes de construir o pipeline, entendemos o terreno:
> que endpoints existem, que formato devolvem, quanto volume há e quais campos valem a pena.

Documentação: https://dadosabertos.camara.leg.br/swagger/api.html
'''),
("code", '''
%run ./00_config.ipynb
import requests
import pandas as pd

def espiar(path, **params):
    """Faz uma chamada e devolve o JSON + o total de registros informado no cabeçalho X-Total-Count."""
    r = requests.get(f"{API_BASE}{path}", params=params, headers={"Accept": "application/json"}, timeout=30)
    r.raise_for_status()
    return r.json(), r.headers.get("X-Total-Count")
'''),
("md", '''
## 1. Formato da resposta
Toda resposta tem duas chaves: **`dados`** (os registros) e **`links`** (navegação: `self`, `next`, `first`, `last`).
A paginação é feita seguindo o link `next` até ele deixar de existir — é exatamente o `while` do notebook 02.
'''),
("code", '''
dados, total = espiar("/proposicoes", dataApresentacaoInicio=INICIO.isoformat(), dataApresentacaoFim=FIM.isoformat(), itens=2)
print("Total de proposições na janela (TODOS os tipos):", total)
print(json.dumps(dados, ensure_ascii=False, indent=1)[:1500])
'''),
("md", '''
## 2. Hipótese: a maior parte do volume é "ruído" para o cliente
Contamos o volume por tipo. Se a hipótese estiver certa, filtrar os tipos normativos reduz muito o custo de IA
sem perder o que importa.
'''),
("code", '''
volume = {}
for tipo in ["PL", "PLP", "PEC", "MPV", "PDL", "PRL", "REQ", "SBT", "RIC", "EMP", "INC"]:
    _, n = espiar("/proposicoes", siglaTipo=tipo, dataApresentacaoInicio=INICIO.isoformat(),
                  dataApresentacaoFim=FIM.isoformat(), itens=1)
    volume[tipo] = int(n or 0)
_, total = espiar("/proposicoes", dataApresentacaoInicio=INICIO.isoformat(), dataApresentacaoFim=FIM.isoformat(), itens=1)
total = int(total or 0)
normativos = sum(volume[t] for t in TIPOS_PROPOSICAO)
print(f"{normativos} normativas de {total} proposições de todos os tipos ({normativos / total:.0%})")
pd.Series(volume, name="qtd").sort_values(ascending=False).to_frame()
'''),
("md", '''
## 3. Detalhe de uma proposição
A listagem traz só ementa e data. O endpoint `/proposicoes/{id}` traz **situação, órgão atual e regime de tramitação**
(urgência!) — informação essencial para o alerta. Também existe `/proposicoes/{id}/autores`.
'''),
("code", '''
exemplo_id = dados["dados"][0]["id"]
det, _ = espiar(f"/proposicoes/{exemplo_id}")
pd.json_normalize(det["dados"]).T.head(30)
'''),
("md", '''
## 4. Votações, votos, deputados, partidos e despesas
'''),
("code", '''
vot, total_vot = espiar("/votacoes", dataInicio=INICIO.isoformat(), dataFim=FIM.isoformat(), idOrgao=ID_ORGAO_PLENARIO, itens=3)
print("Votações no Plenário na janela:", total_vot)
pd.json_normalize(vot["dados"])
'''),
("code", '''
deps, total_dep = espiar("/deputados", idLegislatura=ID_LEGISLATURA, itens=3)
parts, total_part = espiar("/partidos", itens=3)
print("Deputados na legislatura:", total_dep, "| Partidos:", total_part)
display(pd.json_normalize(deps["dados"]))
pd.json_normalize(parts["dados"])
'''),
("code", '''
mes_passado = FIM.replace(day=1) - timedelta(days=1)                 # o mês corrente ainda tem poucas notas
todos, _ = espiar("/deputados", itens=20)                            # em exercício
for d in todos["dados"]:
    desp, _ = espiar(f"/deputados/{d['id']}/despesas", ano=mes_passado.year, mes=mes_passado.month, itens=5)
    if desp["dados"]:                                                # nem todo deputado apresentou nota no mês
        break
pd.json_normalize(desp["dados"])[["tipoDespesa", "dataDocumento", "valorDocumento", "valorLiquido", "nomeFornecedor"]]
'''),
("md", '''
## 5. Hipóteses e o que os dados responderam

A 1 e a 3 se respondem com as chamadas acima. As outras pedem a base carregada: os números são do banco em 15/12/2026, com 1.276 proposições e 586 votações desde 15/09.

| Hipótese | O que os dados mostram | O que isso mudou no projeto |
|---|---|---|
| 1. A maior parte do volume é ruído para o cliente | **Confirmada.** Só 551 de 7.813 proposições (7%) são normas novas | Filtro de 5 tipos normativos |
| 2. Toda votação traz o voto de cada deputado | **Derrubada.** Só 38 das 586 votações (6%) têm lista de votos; as outras são simbólicas | Lista vazia é "sem dados", não erro. A coesão partidária usa só as 38 |
| 3. O valor da despesa vem positivo | **Derrubada.** Cerca de 98% vêm negativos | Valor normalizado na carga, com o original guardado |
| 4. Projeto importante entra fora do horário de trabalho ("sexta à noite") | **Confirmada em parte.** 33 das 193 proposições de tema crítico (17%) entraram depois das 18h, mas só 6 numa sexta. O pico de quinta à noite é quase todo de outorga de rádio e TV | Carga e alerta todo dia, e não só no relatório semanal |
| 5. Os temas que o cliente paga para acompanhar são minoria | **Confirmada.** 193 de 1.276 (15%) são de tema crítico | Alerta só para eles; resumo para eles e para as 20 mais relevantes da semana |
'''),
("md", '''
## 6. Conclusões da exploração → decisões de modelagem

| Endpoint | Uso | Campos que **uso** | Campos que **ignoro** (e por quê) |
|---|---|---|---|
| `/proposicoes` + `/{id}` | Fato `proposicoes` | id, tipo, número, ano, ementa, data, situação, órgão, regime, apreciação, despacho, url do inteiro teor, keywords | `uri*` (deriváveis do id), `texto`/`justificativa` (quase sempre nulos) |
| `/proposicoes/{id}/autores` | Ponte `proposicao_autores` | nome, tipo, ordem, proponente, id do deputado | — |
| `/votacoes?idOrgao=180` | Fato `votacoes` | id, data, descrição, aprovação, proposição objeto | `uriEvento` (sem uso no produto) |
| `/votacoes/{id}/votos` | Fato `votos` | deputado, partido na data, tipo de voto | — |
| `/deputados?idLegislatura=57` | Dimensão `deputados` | id, nome, partido, UF, foto, e-mail | — |
| `/partidos` | Dimensão `partidos` | id, sigla, nome | — |
| `/deputados/{id}/despesas` | Fato `despesas` | tipo, data, valores, fornecedor, CNPJ, url do documento | `codLote`, `numRessarcimento` (controle interno) |

**Armadilhas encontradas (e documentadas):**
1. **~93% das proposições não são normas novas**: são pareceres, substitutivos, requerimentos, emendas e documentos → filtramos 5 tipos normativos (551 de 7.813 entre 16/11 e 15/12/2026).
2. **A maioria das votações é simbólica** → `/votos` responde **404 ou lista vazia**; isso é esperado, não é erro.
3. **`valorLiquido` vem negativo em ~98% das linhas**: a API usa sinal invertido (despesa = saída) → normalizamos para valor absoluto e guardamos o original.
4. **`regime = "."`** significa "não informado" → vira nulo.
5. Deputados **licenciados** votam/aparecem em despesas → a dimensão usa a **legislatura inteira**, não só quem está em exercício.
'''),
])

# ════════════════════════════════════════════════════════════════════════════
nb("02_extracao.ipynb", [
("md", '''
# 02 · Extração (camada bruta / "bronze")

O que este notebook faz:
1. Chama a API da Câmara com `requests`.
2. **Trata paginação** seguindo o link `next` num `while`.
3. **Trata erros**: timeout, erro de conexão, HTTP 429 (muitas requisições) e 5xx são repetidos com espera crescente; 404 só vira "sem dados" nos votos de votação simbólica (em qualquer outro endpoint é erro).
4. **Salva o JSON bruto** em `data/raw/<data>/` **antes de qualquer transformação** — se o transform quebrar, não precisamos chamar a API de novo.
'''),
("code", '''
%run ./00_config.ipynb
import re
import time
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
'''),
("md", '''
## 1. Uma chamada HTTP robusta: `get_json`
- `requests.Session()` reaproveita a conexão TCP → bem mais rápido em centenas de chamadas.
- Até **5 tentativas** com *backoff exponencial* (espera 2s, 4s, 8s, 16s...) para erros temporários.
- **404** só é "sem dados" em `/votacoes/{id}/votos` (na votação simbólica a API responde ora 404, ora lista vazia), passando `ausente_ok=True`. Nos outros endpoints é erro e entra nas falhas.
- Outros 4xx (parâmetro errado) **não** são repetidos: repetir não resolve, então falhamos rápido com mensagem clara.
'''),
("code", '''
SESSION = requests.Session()
SESSION.headers.update({"Accept": "application/json", "User-Agent": "bussola-publica-pipeline/1.0"})
MAX_TENTATIVAS = 5


class ErroTemporario(Exception):
    """Erro que vale a pena tentar de novo (servidor sobrecarregado, instável...)."""


def get_json(url, params=None, ausente_ok=False):
    """ausente_ok=True só onde o 404 é comprovadamente "sem dados" (votos de votação simbólica).
    Em qualquer outro endpoint, 404 é erro: URL errada ou recurso sumido não pode passar como resposta vazia."""
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        try:
            resp = SESSION.get(url, params=params, timeout=30)
            if resp.status_code == 404:
                if ausente_ok:
                    return {"dados": [], "links": []}                 # votação simbólica: não há lista de votos
                raise RuntimeError(f"HTTP 404 em {url}")              # definitivo: não adianta repetir
            if resp.status_code == 429 or resp.status_code >= 500:
                raise ErroTemporario(f"HTTP {resp.status_code}")     # temporário → tenta de novo
            resp.raise_for_status()                                  # outros 4xx → erro definitivo
            return resp.json()
        except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError,
                requests.exceptions.JSONDecodeError, ErroTemporario) as exc:      # corpo cortado ou 200 sem JSON também são passageiros
            espera = 2 ** tentativa
            log.warning(f"Tentativa {tentativa}/{MAX_TENTATIVAS} falhou em {url} ({exc}). Esperando {espera}s")
            time.sleep(espera)
    raise RuntimeError(f"API não respondeu após {MAX_TENTATIVAS} tentativas: {url}")
'''),
("md", '''
## 2. Paginação: `get_paginado`
A API devolve no máximo 100 itens por página. O `while` segue o link `rel="next"` até ele não existir mais.
O link `next` já traz todos os parâmetros, por isso zeramos `params` depois da primeira página.

**Lista menor que o esperado só vale depois de confirmada.** Em 15/12/2026 a API respondeu 200 com lista vazia para 20 deputados que tinham
despesas e, para outros 3, com uma lista **velha**, sem os últimos lançamentos. A resposta errada fica presa ao **endereço exato** da consulta:
repetir a mesma URL trazia o erro de novo, e pedir outro tamanho de página trazia os dados certos. Duas defesas:
- `minimo`: quantos registros esperamos no mínimo (1, ou o que o banco já tem). Se vier menos, a lista é pedida de novo com outros dois
  tamanhos de página, e fica a **maior** das três;
- o tamanho de página muda a cada execução, então uma resposta velha guardada ontem não é lida hoje.
'''),
("code", '''
ITENS = 100 - int(EXEC_ID or 0) % 30            # 71 a 100: cada execução consulta endereços diferentes dos da anterior


def get_paginado(path, params=None, itens=None, minimo=1):
    """Lista completa. Se vier com menos que `minimo`, confirma por outras duas URLs e fica com a maior resposta."""
    itens = itens or ITENS
    melhor = primeira = None
    for tamanho in (itens, itens - 1, itens - 2):
        registros = listar_paginas(path, params, tamanho)
        primeira = len(registros) if primeira is None else primeira
        if melhor is None or len(registros) > len(melhor):
            melhor = registros
        if len(melhor) >= minimo:
            break
    if len(melhor) > primeira:
        log.warning(f"{path} {params or ''}: {primeira} registros com itens={itens} e {len(melhor)} em outra URL; ficou a maior lista")
    return melhor


def listar_paginas(path, params, itens):
    url = f"{API_BASE}{path}"
    params = {**(params or {}), "itens": itens}
    registros, vistas = [], set()
    while url:                                                   # enquanto houver próxima página...
        chave = (url, tuple(sorted((params or {}).items())))
        if chave in vistas:                                      # API repetiu o link: a lista estaria incompleta
            raise RuntimeError(f"paginação em ciclo em {path}: link next repetido ({url}); lista incompleta não é gravada")
        vistas.add(chave)
        payload = get_json(url, params)
        registros.extend(payload.get("dados", []))
        url = next((l["href"] for l in payload.get("links", []) if l.get("rel") == "next"), None)
        params = None
    return registros


def get_todas_paginas(url, ausente_ok=False):
    """Endpoints de detalhe (/votacoes/{id}/votos, /proposicoes/{id}/autores) também seguem links.next:
    se a API paginar a resposta, nada fica na 1ª página. Se a API repetir um link, é ERRO (não resultado completo):
    a chamada conta como falha da API, a carga fica parcial e a reconciliação não apaga autores ou votos daquele item."""
    registros, vistas = [], set()
    while url:
        if url in vistas:
            raise RuntimeError(f"paginação em ciclo: link next repetido ({url}); resposta incompleta")
        vistas.add(url)
        payload = get_json(url, ausente_ok=ausente_ok)
        registros.extend(payload.get("dados", []))
        url = next((l["href"] for l in payload.get("links", []) if l.get("rel") == "next"), None)
    return registros
'''),
("md", '''
## 3. Salvar o bruto ANTES de qualquer tratamento, e paralelizar com educação
- `salvar` grava os registros **sem transformação** (páginas consolidadas, sem os envelopes de paginação) assim que **cada etapa** termina, em dois lugares:
  1. **arquivo** `data/raw/<data>/<etapa>.json` (o notebook 03 lê daqui; no Actions vira artefato, mesmo se a execução falhar);
  2. **tabela `raw_api`** no Supabase (camada bruta permanente: o artefato do Actions some em 14 dias, o banco não).
- Se a extração cair no meio, **as etapas concluídas são preservadas** (a que estava em andamento é refeita). `python pipeline.py --retomar` reaproveita as etapas
  já salvas no dia e só chama a API para o que falta. `--pular-extracao` refaz o tratamento sem chamar a API.
- `etapa(nome, buscar)` aplica essa regra: com `RETOMAR`, reaproveita só a etapa **marcada como concluída** em `_concluidas.json` (a marca é gravada por último, depois dos dados, das partições e de `raw_api`) e a regrava em `raw_api`; etapa que caiu no meio é refeita inteira. Os arquivos são escritos de forma atômica (temporário + troca de nome).
- `em_paralelo` faz até **6 chamadas simultâneas** (detalhe de 500 proposições em segundos, não minutos) sem sobrecarregar a API pública.
  Se **uma** chamada falhar, registramos e seguimos: uma proposição com problema não derruba a ingestão inteira.
'''),
("code", '''
PASTA = RAW_DIR / f"{INICIO.isoformat()}_{FIM.isoformat()}"   # uma pasta por JANELA: a retomada nunca mistura janelas diferentes


from sqlalchemy import text

try:
    ENG = engine()
except RuntimeError:
    ENG = None                         # sem banco configurado: o bruto fica só em arquivo


def escrever(nome, dados):
    """Escrita atômica: grava num temporário e troca de nome. Um arquivo nunca fica pela metade."""
    PASTA.mkdir(parents=True, exist_ok=True)
    tmp = PASTA / f".{nome}.json.tmp"
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, PASTA / f"{nome}.json")


def salvar(nome, dados):
    # 1) arquivo primeiro: é o que o notebook 03 lê e não depende de rede
    escrever(nome, dados)
    log.info(f"Salvo {nome}.json ({len(dados)} registros)")
    gravar_bruto(nome, dados)


def gravar_bruto(nome, dados):
    """2) Camada bruta permanente no banco. É condição de sucesso: o artefato do Actions some em 14 dias.
    Tenta 3 vezes; se não gravar, a execução termina com erro (o n8n avisa) e o arquivo local já está salvo
    para `--retomar`, que chama esta função de novo (upsert: gravar duas vezes não duplica)."""
    if ENG is None:
        return
    for tentativa in range(1, 4):
        try:
            with ENG.begin() as con:
                con.execute(text("""insert into raw_api (data_carga, etapa, id_execucao, janela_inicio, janela_fim, registros, conteudo)
                                    values (:d, :e, :x, :i, :f, :n, cast(:c as jsonb))
                                    on conflict (data_carga, etapa, janela_inicio) do update set id_execucao = excluded.id_execucao,
                                      janela_fim = excluded.janela_fim,
                                      registros = excluded.registros, conteudo = excluded.conteudo, gravado_em = now()"""),
                            {"d": FIM, "e": nome, "x": EXEC_ID, "i": INICIO, "f": FIM, "n": len(dados),
                             "c": json.dumps(dados, ensure_ascii=False)})
            return
        except Exception as exc:                               # noqa: BLE001
            log.warning(f"raw_api: tentativa {tentativa}/3 de gravar {nome} falhou ({type(exc).__name__})")
            time.sleep(5 * tentativa)
    raise RuntimeError(f"raw_api: não gravou {nome} no banco após 3 tentativas; o arquivo está em {PASTA} (use --retomar)")


def ler_salvo(nome):
    arq = PASTA / f"{nome}.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else None


# A janela identifica o que está salvo na pasta do dia. Retomar só vale para a MESMA janela:
# uma retomada com outro DIAS misturaria dados de períodos diferentes sob o mesmo rótulo.
JANELA = {"inicio": INICIO.isoformat(), "fim": FIM.isoformat(), "dias": DIAS}
if RETOMAR and (anterior := ler_salvo("_janela")) is not None and anterior != JANELA:
    raise RuntimeError(f"Retomada recusada: a pasta {PASTA.name} é da janela {anterior}, e esta execução pede {JANELA}. "
                       "Rode sem --retomar (ou com o mesmo --dias).")

# Falhas por etapa. Ao retomar, começa com as falhas registradas na tentativa anterior
FALHAS = (ler_salvo("_falhas") or {}) if RETOMAR else {}
ETAPA_ATUAL = None
# Marcador de conclusão: uma etapa só entra aqui DEPOIS que todos os seus arquivos foram gravados (no disco e em raw_api).
# A retomada só reaproveita etapa marcada; qualquer queda no meio (inclusive depois de salvar _falhas) refaz a etapa inteira.
CONCLUIDAS = set(ler_salvo("_concluidas") or []) if RETOMAR else set()


def marcar(nome, concluida):
    (CONCLUIDAS.add if concluida else CONCLUIDAS.discard)(nome)
    escrever("_concluidas", sorted(CONCLUIDAS))


def etapa(nome, buscar):
    """Retomada: reaproveita a etapa SÓ se ela foi marcada como concluída e terminou sem nenhuma falha.
    Etapa com falhas, ou que caiu no meio, é buscada de novo inteira."""
    global ETAPA_ATUAL
    com_falha = any(f.get("etapa") == nome and f["falhas"] for f in FALHAS.values())
    if RETOMAR and nome in CONCLUIDAS and not com_falha and (salvo := ler_salvo(nome)) is not None:
        log.info(f"Retomada: {nome}.json reaproveitado ({len(salvo)} registros), sem chamar a API")
        gravar_bruto(nome, salvo)        # a tentativa anterior pode ter caído justamente ao gravar no banco
        return salvo
    if com_falha:
        log.info(f"Retomada: {nome} teve falhas na tentativa anterior; buscando de novo")
    ETAPA_ATUAL = nome
    marcar(nome, False)                  # a partir daqui a etapa está "em andamento": se cair, a retomada refaz
    dados = buscar()
    salvar(nome, dados)
    marcar(nome, True)                   # só agora: dados, partições e raw_api gravados
    return dados


def em_paralelo(func, itens, descricao, workers=6):
    resultado, falhas = {}, []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futuros = {pool.submit(func, item): item for item in itens}
        for futuro in as_completed(futuros):
            item = futuros[futuro]
            try:
                resultado[item] = futuro.result()
            except Exception as exc:
                falhas.append(item)
                log.error(f"{descricao}: falhou para {item}: {exc}")
    log.info(f"{descricao}: {len(resultado)} ok, {len(falhas)} falhas")
    FALHAS[descricao] = {"etapa": ETAPA_ATUAL, "falhas": len(falhas), "total": len(itens),
                         "itens": [str(i) for i in falhas]}             # lista completa: é o que precisa ser refeito
    salvar("_falhas", FALHAS)                                          # salva já: se cair depois, a retomada sabe
    return resultado


salvar("_janela", JANELA)
'''),
("md", '''
## 4. Dimensões: partidos e deputados
Deputados da **legislatura inteira** (inclui licenciados e suplentes que assumiram), para que todo voto e toda despesa tenham a quem se ligar.
'''),
("code", '''
partidos = etapa("partidos", lambda: get_paginado("/partidos"))
deputados = etapa("deputados", lambda: get_paginado("/deputados", {"idLegislatura": ID_LEGISLATURA}))
if len({d["id"] for d in deputados}) < 513 or not partidos:          # a API às vezes responde 200 com lista vazia ou cortada
    raise RuntimeError(f"cadastro incompleto na API: {len(deputados)} deputados e {len(partidos)} partidos; carga interrompida")
'''),
("md", '''
## 5. Fato proposições (+ detalhe + autores)
Filtramos os 5 tipos normativos na própria API (`siglaTipo=PL,PLP,...`) — menos dado trafegado, menos custo de IA depois.
São três buscas: as **apresentadas** na janela, as que **tramitaram** na janela (entre as apresentadas nos últimos 90 dias) e **todas as dos
últimos 30 dias** (às segundas, dos últimos 90). Sem a segunda, a situação ficaria parada no dia em que a proposição entrou; a terceira existe
porque a Câmara às vezes muda o texto da situação sem registrar tramitação nova.
'''),
("code", '''
def buscar_proposicoes():
    comum = {"siglaTipo": ",".join(TIPOS_PROPOSICAO), "ordem": "ASC", "ordenarPor": "id"}
    apresentadas = get_paginado("/proposicoes", {**comum, "dataApresentacaoInicio": INICIO.isoformat(),
                                                 "dataApresentacaoFim": FIM.isoformat()})
    # a API ignora o filtro de tramitação quando recebe os dois: o corte pela data de apresentação é feito aqui
    tramitaram = get_paginado("/proposicoes", {**comum, "dataInicio": INICIO.isoformat(), "dataFim": FIM.isoformat()})
    desde, ate = (FIM - timedelta(days=89)).isoformat(), FIM.isoformat()
    tramitaram = [p for p in tramitaram if desde <= (p.get("dataApresentacao") or "")[:10] <= ate]
    conferir = FIM - timedelta(days=89 if FIM.weekday() == 0 else 29)       # a situação pode mudar sem tramitação nova na API
    recentes = [] if INICIO <= conferir else get_paginado("/proposicoes", {
        **comum, "dataApresentacaoInicio": conferir.isoformat(), "dataApresentacaoFim": FIM.isoformat()})
    unicas = {p["id"]: p for p in recentes + tramitaram + apresentadas}
    print(f"{len(apresentadas)} apresentadas na janela + {len(unicas) - len({p['id'] for p in apresentadas})} mais antigas, para conferir a situação")
    return list(unicas.values())


proposicoes = etapa("proposicoes", buscar_proposicoes)

ids = sorted({p["id"] for p in proposicoes})


def detalhe(i):
    dados = get_json(f"{API_BASE}/proposicoes/{i}").get("dados")
    if not isinstance(dados, dict) or not dados.get("id"):          # 200 sem conteúdo: falha da API, não "proposição sem detalhe"
        raise RuntimeError("detalhe veio vazio")
    return dados


etapa("proposicoes_detalhe", lambda: list(em_paralelo(detalhe, ids, "detalhe das proposições").values()))


def autores_de(i):
    autores = get_todas_paginas(f"{API_BASE}/proposicoes/{i}/autores")
    if not autores:                                                  # toda proposição tem autor: vazio é falha da API
        raise RuntimeError("lista de autores veio vazia")
    return autores


etapa("proposicoes_autores", lambda: {str(k): v for k, v in em_paralelo(autores_de, ids, "autores").items()})
'''),
("md", '''
## 6. Fato votações do Plenário (+ votos nominais)
Para a votação simbólica a API responde ora 404, ora 200 com lista vazia. O que distingue "simbólica" de "falha" é o **placar na descrição**:
se ela diz "Total: 490" e vieram menos votos, a chamada conta como falha e a carga fica parcial.
'''),
("code", '''
def buscar_votacoes():
    # dataFim não inclui o último dia (pedir 10/12 a 10/12 devolve zero): pedimos um dia a mais e cortamos o excesso
    lista = get_paginado("/votacoes", {"dataInicio": INICIO.isoformat(), "dataFim": (FIM + timedelta(days=1)).isoformat(),
                                       "idOrgao": ID_ORGAO_PLENARIO})
    return [v for v in lista if (v.get("data") or "")[:10] <= FIM.isoformat()]


votacoes = etapa("votacoes", buscar_votacoes)
# O prefixo do id da votação é o id da proposição votada. A tramitação delas diz se a matéria já saiu da Câmara:
# a "situação" da API mostra só o último ato administrativo e pode dizer "Pronta para Pauta" depois da aprovação.
votadas = sorted({v["id"].split("-")[0] for v in votacoes if v["id"].split("-")[0].isdigit()})
etapa("proposicoes_tramitacoes", lambda: em_paralelo(
    lambda i: [{k: t.get(k) for k in ("dataHora", "sequencia", "despacho")} for t in get_todas_paginas(f"{API_BASE}/proposicoes/{i}/tramitacoes")],
    votadas, "tramitações das votadas"))


def votos_esperados(descricao):
    """Votação nominal traz o placar na descrição ("Sim: 342; Não: 145; Total: 490."): é o mínimo de votos que a lista deve ter.
    Votação simbólica não tem placar: 0."""
    total = re.search(r"\\bTotal:\\s*(\\d+)", descricao or "")
    return int(total[1]) if total else int(bool(re.search(r"\\bSim:\\s*\\d", descricao or "")))


def votos_de(i):
    votos = get_todas_paginas(f"{API_BASE}/votacoes/{i}/votos", ausente_ok=True)
    if len(votos) < ESPERADOS[i]:                       # vazia ou cortada: falha da API, não "votação simbólica"
        raise RuntimeError(f"{len(votos)} votos para um placar de {ESPERADOS[i]}")
    return votos


ESPERADOS = {v["id"]: votos_esperados(v.get("descricao")) for v in votacoes}


def buscar_votos():
    votos = em_paralelo(votos_de, list(ESPERADOS), "votos")
    return {k: v for k, v in votos.items() if v}       # só votações nominais têm lista de votos


votos = etapa("votos", buscar_votos)
print(f"{len(votos)} de {len(votacoes)} votações são nominais")
'''),
("md", '''
## 7. Fato despesas (cota parlamentar)
A API organiza despesas por **deputado × mês**. Geramos a lista de meses da janela e buscamos para **cada deputado da legislatura**
(a mesma lista da dimensão): um suplente que exerceu e gastou na janela, mas já saiu, também entra. Quem não gastou devolve lista vazia.

**Notas que chegam atrasadas:** o deputado tem até 90 dias para apresentar a nota, então um mês continua mudando depois de acabar
(em outubro/2026, 28% do valor veio em documentos com data de novembro em diante). Por isso toda carga busca também o **mês anterior**
e, **uma vez por semana**, os **três meses anteriores**: na segunda-feira e, se a carga de segunda falhar ou ficar parcial, nos dias seguintes
até uma fechar completa.
'''),
("code", '''
def meses_entre(inicio, fim):
    meses, d = [], date(inicio.year, inicio.month, 1)
    while d <= fim:
        meses.append((d.year, d.month))
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)   # avança um mês
    return meses


def meses_de_despesa(inicio, fim, ultima_profunda=None):
    """Meses da janela mais os anteriores que ainda recebem notas: 3 até uma carga completa da semana (que começa na segunda)
    ter buscado todos eles, 1 nos demais dias. `ultima_profunda`: dia da última carga completa com os 3 meses anteriores."""
    segunda = fim - timedelta(days=fim.weekday())
    primeiro = date(inicio.year, inicio.month, 1)
    for _ in range(1 if ultima_profunda and ultima_profunda >= segunda else 3):
        primeiro = (primeiro - timedelta(days=1)).replace(day=1)
    return meses_entre(primeiro, fim)


def despesas_no_banco():
    """{(deputado, ano, mês): lançamentos que já temos}: uma lista menor que isso é conferida por outras URLs antes de valer."""
    if ENG is None:
        return {}
    with ENG.connect() as con:
        return {(d, a, m): n for d, a, m, n in con.execute(text("select id_deputado, ano, mes, count(*) from despesas group by 1, 2, 3"))}


def ultima_carga_profunda():
    """Dia da última carga completa (nenhuma falha da API) que refez pelo menos 4 meses de despesas."""
    if ENG is None:
        return None
    with ENG.connect() as con:
        return con.execute(text("""select max((iniciado_em at time zone 'America/Sao_Paulo')::date) from pipeline_execucoes
                                   where status = 'sucesso' and (linhas ->> 'falhas_api')::int = 0
                                     and (linhas ->> 'meses_de_despesa')::int >= 4""")).scalar()


def buscar_despesas():
    # legislatura inteira (não só quem está em exercício hoje): cobre suplentes e licenciados que gastaram na janela.
    # A lista de deputados traz uma linha por mandato: sem tirar os repetidos, 35% das chamadas seriam em dobro.
    ids = list(dict.fromkeys(d["id"] for d in deputados))
    meses = meses_de_despesa(INICIO, FIM, ultima_carga_profunda())
    tarefas = [(i, ano, mes) for i in ids for ano, mes in meses]
    temos = despesas_no_banco()
    despesas = em_paralelo(lambda t: get_paginado(f"/deputados/{t[0]}/despesas", {"ano": t[1], "mes": t[2]}, minimo=temos.get(t, 1)),
                           tarefas, "despesas")
    # deputado × mês que vieram com TODAS as páginas: só esses podem substituir o que está no banco (notebook 03)
    salvar("despesas_particoes", sorted([list(t) for t in despesas]))
    return [{**registro, "idDeputado": tarefa[0]} for tarefa, regs in despesas.items() for registro in regs]


etapa("despesas", buscar_despesas)
'''),
("md", '''
## Falhas da API: registradas e com limite
Uma chamada que falha mesmo depois das novas tentativas **não pode sumir em silêncio**: o resultado ficaria incompleto
e a execução apareceria como "sucesso". Por isso as falhas vão para `_falhas.json` e para `dq_rejeicoes` (pelo notebook 03 ou, se a extração for interrompida, aqui mesmo)
e, se passarem de **5% das chamadas de qualquer etapa**, a extração para com erro e a execução fica registrada como `erro`.
Abaixo de 5% a carga segue, mas a execução grava `falhas_api` e **não conta como carga completa**: a próxima execução
automática amplia a janela desde a última carga completa e busca de novo tudo o que falhou (no máximo 90 dias).
'''),
("code", '''
salvar("_falhas", FALHAS)
LIMITE_FALHAS = 0.05
graves = {etapa: f for etapa, f in FALHAS.items() if f["total"] and f["falhas"] / f["total"] > LIMITE_FALHAS}
if graves:
    # o notebook 03 não vai rodar: as falhas vão para dq_rejeicoes AQUI, antes de interromper
    if ENG is not None:
        with ENG.begin() as con:
            for nome_etapa, f in FALHAS.items():
                if f["falhas"]:
                    con.execute(text("insert into dq_rejeicoes (id_execucao, tabela, regra, qtd) values (:e, 'extracao', :r, :q)"),
                                {"e": EXEC_ID, "r": f"falha na API: {nome_etapa} (extração interrompida)", "q": f["falhas"]})
    raise RuntimeError(f"Extração incompleta: mais de 5% de falhas em {list(graves)}. A carga foi interrompida.")
print("Falhas por etapa:", {etapa: f["falhas"] for etapa, f in FALHAS.items()})
'''),
("code", '''
# Resumo do que foi salvo nesta execução
for arq in sorted(PASTA.glob("*.json")):
    print(f"{arq.name:28s} {arq.stat().st_size/1024:8.0f} KB")
'''),
])

# ════════════════════════════════════════════════════════════════════════════
nb("03_transformacao_carga.ipynb", [
("md", '''
# 03 · Transformação com Pandas e carga no PostgreSQL (Supabase)

Lê o JSON bruto (sem chamar a API), **normaliza**, **valida** e **carrega** no modelo estrela:

```
              partidos ─┐
                        ├─< deputados >─┬─< votos >── votacoes
 temas ─< proposicoes ──┘   (dimensão)  ├─< despesas
          (fato)  └─< proposicao_autores┘
```
Regras de qualidade aplicadas: **obrigatórios não nulos · datas em intervalo válido · valores monetários positivos · deduplicação**.
Toda linha descartada é **contada e gravada** na tabela `dq_rejeicoes` — qualidade de dado medida, não escondida.
'''),
("code", '''
%run ./00_config.ipynb
import hashlib
import re
import numpy as np
import pandas as pd
from sqlalchemy import MetaData, Table, text
from sqlalchemy.dialects.postgresql import insert

PASTA = RAW_DIR / f"{INICIO.isoformat()}_{FIM.isoformat()}"     # a mesma pasta (e janela) que o notebook 02 gravou
if not PASTA.exists():                                   # se não extraiu esta janela, usa a última extração feita
    PASTA = max((p for p in RAW_DIR.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime)
JANELA_BRUTA = json.loads((PASTA / "_janela.json").read_text())
INICIO, FIM = date.fromisoformat(JANELA_BRUTA["inicio"]), date.fromisoformat(JANELA_BRUTA["fim"])   # a janela registrada é a do bruto lido
DATA_MAX = pd.Timestamp(FIM) + pd.Timedelta(days=1)      # limite aberto: vale até 23:59:59 do último dia
DATA_MIN = pd.Timestamp("1988-10-05")                    # Constituição de 1988: nada legítimo antes disso


def ler(nome):
    arq = PASTA / f"{nome}.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else []

print("Transformando:", PASTA)
'''),
("md", '''
## 1. Funções de validação
Cada função recebe um DataFrame, remove as linhas que violam a regra e **anota quantas foram removidas e por quê**
na lista `REJEICOES`, com até 20 ids de exemplo. Campo obrigatório vazio, data impossível e deputado desconhecido contam em
`rejeitadas_revisar` na execução. Eles **não** reabrem a janela: buscar de novo traria o mesmo dado inválido da origem, então a
pendência é de revisão, não de recarga. É o mesmo raciocínio de `df[df["valor"] < 0]`, só que reaproveitável.
'''),
("code", '''
REJEICOES = []
for etapa, f in (ler("_falhas") or {}).items():            # falhas da API registradas pelo notebook 02
    if f["falhas"]:
        REJEICOES.append({"tabela": "extracao", "regra": f"falha na API: {etapa}", "qtd": f["falhas"]})


def rejeitar(tabela, regra, mascara, df):
    """Remove as linhas onde mascara == True e registra a rejeição."""
    qtd = int(mascara.sum())
    if qtd:
        id_linha = next((c for c in df.columns if c.startswith("id_")), None)     # até 20 ids, para achar o registro na origem
        exemplos = ", ".join(df.loc[mascara, id_linha].astype("string").fillna("sem id").head(20)) if id_linha else None
        REJEICOES.append({"tabela": tabela, "regra": regra, "qtd": qtd, "exemplos": exemplos})
    return df[~mascara]


def para_revisar(regra):
    """Rejeição que indica dado ruim ou faltando (e não limpeza esperada, como duplicata ou valor zero)."""
    return regra.startswith("obrigatório nulo") or "fora do intervalo" in regra or "fora da dimensão" in regra


def obrigatorios(tabela, df, colunas):
    """Campos obrigatórios: não podem ser nulos nem texto vazio."""
    for c in colunas:
        vazio = df[c].isna() | (df[c].astype("string").str.strip() == "")
        df = rejeitar(tabela, f"obrigatório nulo: {c}", vazio.fillna(True), df)
    return df


def deduplicar(tabela, df, chave):
    """Mantém a última ocorrência de cada chave (a mais recente)."""
    return rejeitar(tabela, f"duplicado por {chave}", df.duplicated(chave, keep="last"), df)


def datas_validas(tabela, df, coluna):
    """Datas não podem ser anteriores a 1988 nem posteriores ao fim da janela."""
    fora = df[coluna].notna() & ((df[coluna] < DATA_MIN) | (df[coluna] >= DATA_MAX))
    return rejeitar(tabela, f"{coluna} fora do intervalo", fora, df)


def normalizar(registros, colunas):
    """json_normalize que GARANTE as colunas esperadas. Num dia sem sessão a API devolve lista vazia
    ou omite campos (ex.: votação sem proposição) — sem isso o pipeline quebraria com KeyError."""
    df = pd.json_normalize(registros) if registros else pd.DataFrame()
    for c in colunas:
        if c not in df.columns:
            df[c] = pd.NA
    return df


def id_da_uri(serie):
    """Extrai o número final de uma URI: '.../deputados/204379' → 204379."""
    return pd.to_numeric(serie.astype("string").str.extract(r"/(\\d+)$")[0], errors="coerce").astype("Int64")
'''),
("md", '''
## 2. Dimensão `partidos`
`pd.json_normalize` transforma a lista de dicionários em tabela. Renomeamos para **snake_case em português** (padrão do banco).
'''),
("code", '''
partidos = normalizar(ler("partidos"), ["id", "sigla", "nome"]).rename(columns={"id": "id_partido"})[["id_partido", "sigla", "nome"]]
partidos = obrigatorios("partidos", partidos, ["id_partido", "sigla", "nome"])
partidos = deduplicar("partidos", partidos, ["id_partido"])
partidos.head()
'''),
("md", '''
## 3. Dimensão `deputados`
A API da lista de deputados não traz o id do partido, só a sigla → fazemos o "lookup" pela dimensão de partidos.
'''),
("code", '''
deputados = normalizar(ler("deputados"), ["id", "nome", "siglaPartido", "siglaUf", "idLegislatura", "urlFoto", "email"]).rename(columns={
    "id": "id_deputado", "siglaPartido": "sigla_partido", "siglaUf": "sigla_uf",
    "idLegislatura": "id_legislatura", "urlFoto": "url_foto"})
deputados["id_partido"] = deputados["sigla_partido"].map(dict(zip(partidos["sigla"], partidos["id_partido"]))).astype("Int64")
deputados = deputados[["id_deputado", "nome", "sigla_partido", "id_partido", "sigla_uf", "id_legislatura", "url_foto", "email"]]
deputados = obrigatorios("deputados", deputados, ["id_deputado", "nome"])
deputados = deduplicar("deputados", deputados, ["id_deputado"])
DEPUTADOS_VALIDOS = set(deputados["id_deputado"])
print(len(deputados), "deputados")
deputados.head()
'''),
("md", '''
## 4. Fato `proposicoes`
Juntamos a **listagem** (ementa, data) com o **detalhe** (situação, regime, órgão). Colunas aninhadas como
`statusProposicao.regime` viram colunas planas graças ao `json_normalize`.
Limpeza: espaços duplicados na ementa e `regime = "."` → nulo.
'''),
("code", '''
detalhe = normalizar(ler("proposicoes_detalhe"), ["id", "statusProposicao.descricaoSituacao", "statusProposicao.siglaOrgao",
    "statusProposicao.regime", "statusProposicao.apreciacao", "statusProposicao.despacho", "urlInteiroTeor", "keywords"]).rename(columns={
    "id": "id_proposicao",
    "statusProposicao.descricaoSituacao": "situacao", "statusProposicao.siglaOrgao": "orgao_atual",
    "statusProposicao.regime": "regime", "statusProposicao.apreciacao": "apreciacao",
    "statusProposicao.despacho": "ultimo_despacho", "urlInteiroTeor": "url_inteiro_teor"})
detalhe = detalhe[["id_proposicao", "situacao", "orgao_atual", "regime", "apreciacao", "ultimo_despacho",
                   "url_inteiro_teor", "keywords"]]

proposicoes = normalizar(ler("proposicoes"), ["id", "siglaTipo", "numero", "ano", "ementa", "dataApresentacao"]).rename(columns={
    "id": "id_proposicao", "siglaTipo": "sigla_tipo", "dataApresentacao": "data_apresentacao"})
proposicoes = proposicoes[["id_proposicao", "sigla_tipo", "numero", "ano", "ementa", "data_apresentacao"]]
proposicoes = proposicoes.merge(detalhe, on="id_proposicao", how="left")       # LEFT: não perde proposição sem detalhe
# Detalhe que FALHOU na extração não é o mesmo que campo nulo na API: para essas proposições a carga só atualiza a listagem,
# e situação, regime e palavras-chave já gravados ficam como estão (a próxima execução busca o detalhe de novo).
COLUNAS_DETALHE = [c for c in detalhe.columns if c != "id_proposicao"] + ["situacao_api"]
SEM_DETALHE = set(proposicoes["id_proposicao"]) - set(detalhe["id_proposicao"])
print(len(SEM_DETALHE), "proposições sem detalhe nesta extração (detalhe preservado no banco)")

proposicoes["data_apresentacao"] = pd.to_datetime(proposicoes["data_apresentacao"], errors="coerce", format="ISO8601")
proposicoes["ementa"] = proposicoes["ementa"].astype("string").str.strip().str.replace(r"\\s+", " ", regex=True)
proposicoes["regime"] = proposicoes["regime"].replace({".": None})
proposicoes["situacao_api"] = proposicoes["situacao"]      # `situacao` é ajustada na seção 9 para o que já saiu da Câmara

proposicoes = obrigatorios("proposicoes", proposicoes, ["id_proposicao", "sigla_tipo", "numero", "ano", "ementa", "data_apresentacao"])
proposicoes = datas_validas("proposicoes", proposicoes, "data_apresentacao")
# a base da Câmara tem cadastro de teste (ex.: PL 1/2026, "Teste de Comissão"): não é proposição
DE_TESTE = proposicoes["ementa"].str.match(r"(?i)teste\\b").fillna(False)
IDS_DE_TESTE = [int(i) for i in proposicoes.loc[DE_TESTE, "id_proposicao"]]
proposicoes = rejeitar("proposicoes", "cadastro de teste da Câmara", DE_TESTE, proposicoes)
proposicoes = deduplicar("proposicoes", proposicoes, ["id_proposicao"])
print(len(proposicoes), "proposições")
proposicoes["sigla_tipo"].value_counts()
'''),
("md", '''
## 5. Ponte `proposicao_autores`
Uma proposição pode ter vários autores e um deputado assina várias proposições (relação N:N).
Quando o autor é o Poder Executivo ou uma comissão, `id_deputado` fica nulo, mas o nome é preservado.
'''),
("code", '''
linhas = []
for id_prop, lista in ler("proposicoes_autores").items():
    for a in lista:
        linhas.append({"id_proposicao": int(id_prop), "ordem": a.get("ordemAssinatura") or 0,
                       "nome_autor": a.get("nome"), "tipo_autor": a.get("tipo"),
                       "uri": a.get("uri") or "", "proponente": bool(a.get("proponente"))})
autores = pd.DataFrame(linhas, columns=["id_proposicao", "ordem", "nome_autor", "tipo_autor", "uri", "proponente"])
autores["id_deputado"] = id_da_uri(autores["uri"]).where(autores["uri"].str.contains("/deputados/"))
autores.loc[~autores["id_deputado"].isin(DEPUTADOS_VALIDOS), "id_deputado"] = pd.NA
autores = autores[autores["id_proposicao"].isin(set(proposicoes["id_proposicao"]))].drop(columns="uri")
autores = obrigatorios("proposicao_autores", autores, ["nome_autor"])
autores = deduplicar("proposicao_autores", autores, ["id_proposicao", "ordem", "nome_autor"])
autores["tipo_autor"].value_counts()
'''),
("md", '''
## 6. Fato `votacoes` e fato `votos`
O id da proposição votada vem dentro de uma URI → extraímos o número.
Cada voto guarda o **partido na data do voto** (o deputado pode trocar de partido depois).
'''),
("code", '''
votacoes = normalizar(ler("votacoes"), ["id", "data", "dataHoraRegistro", "siglaOrgao", "descricao", "aprovacao",
    "proposicaoObjeto", "uriProposicaoObjeto"]).rename(columns={
    "id": "id_votacao", "dataHoraRegistro": "data_hora_registro", "siglaOrgao": "sigla_orgao",
    "proposicaoObjeto": "proposicao_objeto"})
votacoes["id_proposicao_objeto"] = id_da_uri(votacoes["uriProposicaoObjeto"])
votacoes["id_proposicao_votada"] = pd.to_numeric(votacoes["id_votacao"].astype("string").str.extract(r"^(\\d+)-")[0],
                                                 errors="coerce").astype("Int64")       # prefixo do id = proposição votada
votacoes["data"] = pd.to_datetime(votacoes["data"], errors="coerce", format="ISO8601")
votacoes["data_hora_registro"] = pd.to_datetime(votacoes["data_hora_registro"], errors="coerce", format="ISO8601")
votacoes["aprovacao"] = pd.to_numeric(votacoes["aprovacao"], errors="coerce").astype("Int64")
votacoes = votacoes[["id_votacao", "data", "data_hora_registro", "sigla_orgao", "descricao", "aprovacao",
                     "proposicao_objeto", "id_proposicao_objeto", "id_proposicao_votada"]]
votacoes = obrigatorios("votacoes", votacoes, ["id_votacao", "data"])
votacoes = datas_validas("votacoes", votacoes, "data")
votacoes = deduplicar("votacoes", votacoes, ["id_votacao"])
votacoes["data"] = votacoes["data"].dt.date

votos = pd.DataFrame(
    [{"id_votacao": id_vot, "id_deputado": (v.get("deputado_") or {}).get("id"), "tipo_voto": v.get("tipoVoto"),
      "sigla_partido": (v.get("deputado_") or {}).get("siglaPartido"), "data_registro": v.get("dataRegistroVoto")}
     for id_vot, lista in ler("votos").items() for v in lista],
    columns=["id_votacao", "id_deputado", "tipo_voto", "sigla_partido", "data_registro"])
votos["data_registro"] = pd.to_datetime(votos["data_registro"], errors="coerce", format="ISO8601")
votos = votos[votos["id_votacao"].isin(set(votacoes["id_votacao"]))]
votos = rejeitar("votos", "deputado fora da dimensão", ~votos["id_deputado"].isin(DEPUTADOS_VALIDOS), votos)
votos = obrigatorios("votos", votos, ["tipo_voto"])
votos = deduplicar("votos", votos, ["id_votacao", "id_deputado"])
print(len(votacoes), "votações |", len(votos), "votos")
votos["tipo_voto"].value_counts()
'''),
("md", '''
## 7. Fato `despesas` — a validação monetária (e uma armadilha real)
Ao aplicar a regra "valores monetários positivos" com `despesas[despesas["valor_liquido"] < 0]`, **98% das linhas** da primeira carga (nov. e dez./2026) caíram.
Investigando (comparando com meses de 2025), descobrimos que a API publica `valorLiquido` com **sinal invertido**
(`valorLiquido = -valorDocumento`): é uma convenção de "saída de caixa", não dado inválido.
Na carga de 90 dias apareceu o outro lado: **passagens canceladas** voltam como um segundo lançamento com `valorDocumento`
**negativo** (o estorno). Descartar o estorno inflava o gasto com passagens que não foram usadas. Decisões:
- **Sinal econômico = sinal do `valorDocumento`**: despesa soma, estorno subtrai. `valor_liquido` = |valorLiquido| com esse sinal,
  e `tipo_lancamento` diz qual é (`despesa` ou `estorno`). O valor original fica em `valor_liquido_api` para auditoria.
- **`valor_documento = 0` → rejeitado** (lançamento sem valor). **Líquido maior que o documento → rejeitado** (em módulo).
- **Chave natural** (a API não tem id de despesa): deputado + documento + parcela (+ `|estorno`). Quando `codDocumento = 0`
  (telefonia funcional, sem nota), o documento é o `numDocumento`. Cada parte vira texto de inteiro **só se for um inteiro**:
  o `codDocumento` às vezes é um GUID, e um GUID como `12E45` seria lido como número em notação científica.
- Poucos lançamentos legítimos dividem a mesma chave (passagem + taxa no mesmo bilhete; uma conta rateada entre dois tipos).
  Por isso **todo** lançamento leva, além da chave base, um hash de 12 caracteres do **próprio conteúdo** (competência, tipo,
  fornecedor, valores, lote, ressarcimento, data, CNPJ, URL, glosa). O id não depende de nenhum outro lançamento: surgir ou
  sumir uma colisão não muda nada. Só cópias idênticas em tudo (indistinguíveis) recebem sufixo numérico entre si.
  *Limite:* se a Câmara corrigir o próprio lançamento, ele ganha id novo; num mês completo a substituição transacional remove
  a versão antiga, num mês incompleto as duas convivem até a próxima carga completa daquele mês.
  *Achado da auditoria:* a primeira versão montava a chave com o valor e convertia colunas cujo tipo muda de um lote
  para outro (`1` em uma carga, `1.0` em outra). O mesmo documento ganhava ids diferentes e 1.074 despesas foram gravadas duas vezes.
'''),
("code", '''
despesas = normalizar(ler("despesas"), ["idDeputado", "tipoDespesa", "dataDocumento", "valorDocumento", "valorLiquido",
    "valorGlosa", "nomeFornecedor", "cnpjCpfFornecedor", "urlDocumento", "codDocumento", "numDocumento", "parcela", "ano", "mes",
    "codLote", "numRessarcimento"]).rename(columns={
    "idDeputado": "id_deputado", "tipoDespesa": "tipo_despesa", "dataDocumento": "data_documento",
    "valorDocumento": "valor_documento", "valorLiquido": "valor_liquido", "valorGlosa": "valor_glosa",
    "nomeFornecedor": "nome_fornecedor", "cnpjCpfFornecedor": "cnpj_cpf_fornecedor", "urlDocumento": "url_documento"})
despesas["data_documento"] = pd.to_datetime(despesas["data_documento"], errors="coerce", format="ISO8601")
despesas["tipo_despesa"] = despesas["tipo_despesa"].astype("string").str.strip().str.rstrip(".")
# quantos lançamentos cada deputado × mês trouxe da API, ANTES das validações (usado na substituição do mês, seção 9)
RECEBIDAS_POR_MES = despesas.groupby(["id_deputado", "ano", "mes"]).size()
# lançamento sem ano ou mês legível não dá para atribuir a um mês: nenhum mês desse deputado é substituído nesta carga
def sem_competencia(df):
    ilegivel = pd.to_numeric(df["ano"], errors="coerce").isna() | pd.to_numeric(df["mes"], errors="coerce").isna()
    return set(df.loc[ilegivel, "id_deputado"].dropna().astype(int))

SEM_COMPETENCIA = sem_competencia(despesas)

for c in ["ano", "mes", "valor_documento", "valor_liquido", "valor_glosa"]:      # texto não numérico vira nulo e cai na regra de obrigatório
    despesas[c] = pd.to_numeric(despesas[c], errors="coerce")
despesas = obrigatorios("despesas", despesas, ["id_deputado", "ano", "mes", "tipo_despesa", "valor_documento", "valor_liquido"])
despesas = rejeitar("despesas", "mês fora do intervalo", ~despesas["mes"].between(1, 12), despesas)
despesas[["ano", "mes"]] = despesas[["ano", "mes"]].astype("int64")
negativos = (despesas["valor_liquido"] < 0).mean()
print(f"valor_liquido negativo em {negativos:.0%} das linhas → convenção de sinal da API, não erro")
despesas = rejeitar("despesas", "valor_documento = 0", despesas["valor_documento"] == 0, despesas)
despesas = rejeitar("despesas", "valor_liquido maior que o documento",
                    despesas["valor_liquido"].abs() > despesas["valor_documento"].abs() + 0.01, despesas)
despesas["tipo_lancamento"] = np.where(despesas["valor_documento"] < 0, "estorno", "despesa")
despesas["valor_liquido_api"] = despesas["valor_liquido"]
despesas["valor_liquido"] = np.sign(despesas["valor_documento"]) * despesas["valor_liquido"].abs()
print("estornos (passagens canceladas etc.):", int((despesas["tipo_lancamento"] == "estorno").sum()))
despesas = datas_validas("despesas", despesas, "data_documento")

def como_inteiro(serie):
    """Texto de inteiro ("1", nunca "1.0") SÓ quando o valor é um inteiro; GUIDs e textos ficam como estão."""
    t = serie.astype("string").str.strip()
    inteiro = t.str.fullmatch(r"-?\\d+(\\.0+)?").fillna(False)
    return t.where(~inteiro, t.str.replace(r"\\.0+$", "", regex=True)).fillna("")


def ids_despesas(df):
    """Id de cada lançamento = md5(chave base + hash do CONTEÚDO). Não depende da presença de nenhum outro lançamento
    (surgir ou sumir uma colisão não muda nada); só cópias idênticas em tudo (indistinguíveis) são numeradas entre si.
    Se a Câmara corrigir o PRÓPRIO lançamento, ele ganha id novo: a substituição do deputado × mês completo remove o antigo."""
    def texto(serie):                            # campo vazio vira "": no pandas 3, um vazio na soma apagaria o texto inteiro
        return serie.astype("string").fillna("")

    def em_centavos(serie):
        return (serie.abs() * 100).round().astype("int64").astype("string")

    cod = como_inteiro(df["codDocumento"])
    documento = cod.where(~cod.isin(["0", ""]), "num:" + como_inteiro(df["numDocumento"]))
    chave = (como_inteiro(df["id_deputado"]) + "|" + documento + "|" + como_inteiro(df["parcela"])
             + np.where(df["tipo_lancamento"] == "estorno", "|estorno", ""))
    # o conteúdo usa TODOS os campos que a origem publica (competência, lote, ressarcimento, data, CNPJ, URL, valores)
    conteudo = (texto(df["ano"]) + texto(df["mes"]).str.zfill(2) + "|" + texto(df["tipo_despesa"])
                + "|" + texto(df["nome_fornecedor"]) + "|" + em_centavos(df["valor_documento"]).str.zfill(12)
                + "|" + como_inteiro(df["codLote"]) + "|" + como_inteiro(df["numRessarcimento"])
                + "|" + texto(df["data_documento"].dt.strftime("%Y-%m-%d")) + "|" + texto(df["cnpj_cpf_fornecedor"])
                + "|" + texto(df["url_documento"]) + "|" + em_centavos(df["valor_liquido_api"])
                + "|" + texto(df["valor_glosa"].astype("float64").fillna(0)))
    completa = chave + "|" + conteudo.map(lambda t: hashlib.md5(t.encode()).hexdigest()[:12])
    copia = completa.groupby(completa).cumcount()
    completa = completa + np.where(copia > 0, "|" + copia.astype(str), "")
    return completa.map(lambda t: hashlib.md5(t.encode()).hexdigest())


despesas["id_despesa"] = ids_despesas(despesas)
despesas = deduplicar("despesas", despesas, ["id_despesa"])
despesas = rejeitar("despesas", "deputado fora da dimensão", ~despesas["id_deputado"].isin(DEPUTADOS_VALIDOS), despesas)
despesas["data_documento"] = despesas["data_documento"].dt.date
# fornecedor pessoa física: o CPF é público na Câmara, mas aqui a senha de leitura também é pública → grava mascarado (o id já foi calculado)
doc = despesas["cnpj_cpf_fornecedor"].astype("string")
# nome empresarial de MEI traz o CPF no próprio nome, só com dígitos ou no formato 000.000.000-00: mascara ali também
def mascarar_cpf(nomes):
    return nomes.astype("string").str.replace(r"(?<!\\d)\\d{3}\\.?(\\d{3})\\.?(\\d{3})-?\\d{2}(?!\\d)", r"***\\1\\2**", regex=True)


despesas["nome_fornecedor"] = mascarar_cpf(despesas["nome_fornecedor"])
despesas["cnpj_cpf_fornecedor"] = doc.where(~doc.str.fullmatch(r"\\d{11}").fillna(False), "***" + doc.str[3:9] + "**")
despesas = despesas[["id_despesa", "id_deputado", "ano", "mes", "tipo_despesa", "tipo_lancamento", "data_documento", "valor_documento",
                     "valor_liquido", "valor_liquido_api", "valor_glosa", "nome_fornecedor", "cnpj_cpf_fornecedor", "url_documento"]]
print(f"{len(despesas)} despesas | total líquido R$ {despesas['valor_liquido'].sum():,.2f}")
despesas.groupby("tipo_despesa")["valor_liquido"].sum().sort_values(ascending=False).head(8)
'''),
("md", '''
## 8. Relatório de qualidade de dados
'''),
("code", '''
dq = pd.DataFrame(REJEICOES, columns=["tabela", "regra", "qtd"])
dq if not dq.empty else "Nenhuma linha rejeitada"
'''),
("md", '''
## 9. Carga no PostgreSQL
1. **Cria/atualiza o schema** rodando os scripts de `sql/` (todos idempotentes: `create ... if not exists`). O banco "nasce" do repositório.
2. **Upsert** (`INSERT ... ON CONFLICT DO UPDATE`): se a linha já existe, atualiza; se não, insere.
   Isso torna a carga **idempotente** — rodar 2x o mesmo dia não duplica nada, e a situação de uma proposição é atualizada.
3. A ordem respeita as chaves estrangeiras: **dimensões antes dos fatos**.
4. As colunas de IA (`id_tema`, `resumo_executivo`...) **não estão** no DataFrame → o upsert não as apaga.
'''),
("code", '''
eng = engine()
# No pipeline o schema já foi aplicado por aplicar_schema (com limite de espera e novas tentativas); aqui só quando o notebook roda sozinho
with eng.begin() as con:
    # Usamos a conexão "crua" do psycopg: ela executa o script inteiro de uma vez e não confunde
    # o '%' do SQL (ex.: format('%I')) com marcador de parâmetro, como o SQLAlchemy faria.
    driver = con.connection.driver_connection
    for arq in [] if EXEC_ID else sorted(SQL_DIR.glob("0*.sql")):
        driver.execute(arq.read_text(encoding="utf-8"))
        print("Schema aplicado:", arq.name)
'''),
("code", '''
def para_registros(df):
    """Converte o DataFrame em lista de dicts com tipos Python puros (NaN/NA → None)."""
    df = df.astype(object).where(pd.notna(df), None)
    return [{k: (v.item() if isinstance(v, np.generic) else v) for k, v in r.items()} for r in df.to_dict("records")]


def upsert(tabela, df, lote=1000, con=None):
    """Upsert em lotes. Sem `con`, abre uma transação só para a tabela; com `con`, participa da transação de quem chamou."""
    if df.empty:
        return 0
    t = Table(tabela, MetaData(), autoload_with=eng)                 # lê a estrutura da tabela no banco
    colunas = [c for c in df.columns if c in t.c]
    pk = [c.name for c in t.primary_key.columns]
    registros = para_registros(df[colunas])

    def gravar(c):
        for i in range(0, len(registros), lote):
            stmt = insert(t).values(registros[i:i + lote])
            atualizar = {col: stmt.excluded[col] for col in colunas if col not in pk}
            if "atualizado_em" in t.c:
                atualizar["atualizado_em"] = text("now()")
            stmt = stmt.on_conflict_do_update(index_elements=pk, set_=atualizar) if atualizar else stmt.on_conflict_do_nothing()
            c.execute(stmt)

    if con is None:
        with eng.begin() as nova:
            gravar(nova)
    else:
        gravar(con)
    log.info(f"upsert {tabela}: {len(registros)} linhas")
    return len(registros)


CARGA = {}
CARGA["falhas_api"] = sum(int(f["falhas"]) for f in (ler("_falhas") or {}).values())   # > 0: carga parcial, refeita pela próxima automática
CARGA["rejeitadas_revisar"] = sum(r["qtd"] for r in REJEICOES if para_revisar(r["regra"]))   # detalhe em dq_rejeicoes


def faltaram(no_banco, na_api):
    """Registros da janela que temos no banco e a listagem de hoje não trouxe. Até 5 (ou 10%) pode ser correção da origem;
    acima disso, a API respondeu com lista vazia ou cortada e o período não pode contar como completo."""
    perdidos = set(no_banco) - set(na_api)
    return len(perdidos) if len(perdidos) > max(5, .1 * len(no_banco)) else 0


with eng.connect() as con:
    janela = {"i": INICIO, "f": FIM}
    for tabela, chave, coluna, df in [("proposicoes", "id_proposicao", "data_apresentacao::date", proposicoes),
                                      ("votacoes", "id_votacao", "data", votacoes)]:
        conhecidos = con.execute(text(f"select {chave} from {tabela} where {coluna} between :i and :f"), janela).scalars().all()
        n = faltaram(conhecidos, df[chave].tolist())
        if n:
            CARGA["falhas_api"] += n
            REJEICOES.append({"tabela": "extracao", "regra": f"listagem de {tabela} veio sem registros que já temos", "qtd": n})
            log.warning(f"{tabela}: {n} registros da janela não vieram na listagem; carga parcial")
CARGA["partidos"] = upsert("partidos", partidos)
CARGA["deputados"] = upsert("deputados", deputados)
sem = proposicoes["id_proposicao"].isin(SEM_DETALHE)
CARGA["proposicoes"] = (upsert("proposicoes", proposicoes[~sem])
                        + upsert("proposicoes", proposicoes[sem].drop(columns=COLUNAS_DETALHE)))   # sem detalhe: não sobrescreve com nulo
CARGA["proposicoes_sem_detalhe"] = int(sem.sum())
if IDS_DE_TESTE:                                             # entrou antes de a regra existir: sai (autores, resumo e alerta vão junto)
    with eng.begin() as con:
        for t in ("alertas", "proposicao_embeddings", "proposicao_autores", "proposicoes"):
            con.execute(text(f"delete from {t} where id_proposicao = any(cast(:ids as bigint[]))"), {"ids": IDS_DE_TESTE})
# Autorias: para cada proposição cuja consulta de autores veio COMPLETA e sem linha barrada, o que está no banco e não
# veio mais (autor retirado, ordem ou nome corrigidos) sai. Consulta que falhou não aparece aqui: a autoria antiga fica.
# Lista vazia também não apaga: toda proposição tem autor, então vazio é resposta ruim da API.
recebidos = {int(k): len(v) for k, v in (ler("proposicoes_autores") or {}).items()}
finais = autores.groupby("id_proposicao").size().to_dict()
reconciliar = [k for k, n in recebidos.items() if n and finais.get(k, 0) == n and k in set(proposicoes["id_proposicao"])]
with eng.begin() as con:
    removidas_aut = 0
    if reconciliar:
        removidas_aut = con.execute(text("""delete from proposicao_autores where id_proposicao = any(cast(:ids as bigint[]))"""),
                                    {"ids": reconciliar}).rowcount
    CARGA["proposicao_autores"] = upsert("proposicao_autores", autores, con=con)
CARGA["autorias_reconciliadas"] = len(reconciliar)
CARGA["votacoes"] = upsert("votacoes", votacoes)


def votacoes_integras(recebidos, carregados):
    """Votações cuja lista de votos veio com todas as páginas e entrou inteira. Lista vazia fica fora de propósito: a API
    responde vazio tanto para votação simbólica quanto numa falha passageira, e apagar votos por isso perderia dado bom."""
    return sorted(k for k, n in recebidos.items() if n and carregados.get(k, 0) == n)


# Votos: numa votação íntegra, o voto que está no banco e não veio mais (corrigido ou retirado na origem) sai.
# Consulta que falhou, veio vazia ou teve linha barrada só recebe upsert. Tudo na mesma transação.
integras_vot = votacoes_integras({k: len(v) for k, v in (ler("votos") or {}).items()},
                                 votos.groupby("id_votacao").size().to_dict() if len(votos) else {})
with eng.begin() as con:
    CARGA["votos"] = upsert("votos", votos, con=con)
    CARGA["votos_substituidos"] = 0
    if integras_vot:
        CARGA["votos_substituidos"] = con.execute(text("""
            delete from votos v where v.id_votacao = any(cast(:vots as text[]))
              and not exists (select 1 from unnest(cast(:ids as text[]), cast(:deps as int[])) as n(id_votacao, id_deputado)
                              where n.id_votacao = v.id_votacao and n.id_deputado = v.id_deputado)"""),
            {"vots": integras_vot, "ids": list(votos["id_votacao"]), "deps": [int(x) for x in votos["id_deputado"]]}).rowcount
CARGA["votacoes_reconciliadas"] = len(integras_vot)


def saida_da_camara(tramitacoes):
    """(data, destino) do último despacho que manda a matéria para fora da Câmara, ou None se ela ainda está na Casa."""
    for t in sorted(tramitacoes, key=lambda t: (t.get("dataHora") or "", t.get("sequencia") or 0), reverse=True):
        m = re.search(r"mat[ée]ria vai (?:ao|à|a) (Senado|San[çc][ãa]o|Promulga[çc][ãa]o)", t.get("despacho") or "", re.I)
        if m:
            destino = {"s": "enviada ao Senado", "a": "enviada à sanção", "p": "enviada à promulgação"}
            return (t["dataHora"] or "")[:10], destino["p" if m[1][0] in "Pp" else "a" if m[1][1] in "Aa" else "s"]
    return None


saidas = {int(k): s for k, v in (ler("proposicoes_tramitacoes") or {}).items() if (s := saida_da_camara(v))}
with eng.begin() as con:
    for id_prop, (dia, destino) in saidas.items():
        con.execute(text("update proposicoes set saida_camara_em = :d, saida_camara_destino = :t where id_proposicao = :i"),
                    {"d": dia, "t": destino, "i": id_prop})
    # A situação que o cliente lê: a da API, exceto quando a matéria já saiu da Câmara e a API ainda mostra um ato interno,
    # ou diz "apreciação pelo Senado" de um projeto que a tramitação mandou à sanção (veio do Senado e foi aprovado sem mudança).
    CARGA["situacoes_corrigidas"] = con.execute(text("""
        with nova as (
          select id_proposicao,
                 case when saida_camara_em is not null and (coalesce(situacao_api, '') !~*
                           '^(transformad|vetad|arquivad|aguardando (san|envio|promulga|aprecia[^ ]* pelo senado))'
                           or (saida_camara_destino <> 'enviada ao Senado' and situacao_api ~* 'pelo senado'))
                      then 'Aprovada pela Câmara em ' || to_char(saida_camara_em, 'DD/MM/YYYY') || ' e ' || saida_camara_destino
                      else situacao_api end as situacao
          from proposicoes)
        update proposicoes p set situacao = n.situacao from nova n
        where n.id_proposicao = p.id_proposicao and p.situacao is distinct from n.situacao""")).rowcount
print(len(saidas), "matérias votadas já saíram da Câmara")

# proposições que entraram AGORA (criado_em depois do início desta execução) ganham o id desta execução.
# O upsert nunca mexe nessa coluna, então ela guarda a 1ª carga: é a base do indicador de velocidade.
if EXEC_ID:
    with eng.begin() as con:
        con.execute(text("""update proposicoes set id_execucao_criacao = :e
                            where id_execucao_criacao is null
                              and criado_em >= (select iniciado_em from pipeline_execucoes where id = :e)"""), {"e": EXEC_ID})

# Despesas: a API devolve o mês INTEIRO de cada deputado. Para um (deputado, ano, mês) que veio COMPLETO,
# o que está no banco e não veio mais (lançamento corrigido ou removido na origem) sai.
# "Completo" exige as duas coisas:
#   1. a extração trouxe todas as páginas daquele deputado × mês (lista despesas_particoes do notebook 02);
#   2. nenhuma linha daquele mês foi barrada nas validações (senão apagaríamos a versão antiga de uma linha
#      que só não entrou agora por um problema de dado).
#   3. o que veio é plausível perto do que já temos. Em 15/12/2026 a API respondeu 200 com lista VAZIA para centenas de
#      deputados que tinham despesas; sem esta regra, a carga apagou 5.645 lançamentos bons (restaurados do bruto).
# Mês incompleto ou suspeito só recebe upsert: nada é apagado. Upsert e substituição rodam na MESMA transação.
def por_mes(df):
    """{(deputado, ano, mês): quantidade de linhas}, com chaves inteiras."""
    return {tuple(int(x) for x in k): int(n) for k, n in df.groupby(["id_deputado", "ano", "mes"]).size().items()}


def suspeita(recebidas, no_banco):
    """A API devolveu muito menos do que já temos (nada, ou menos da metade com mais de 3 a menos)?"""
    return no_banco > 0 and (recebidas == 0 or (recebidas < no_banco / 2 and no_banco - recebidas > 3))


completas = {tuple(int(x) for x in p) for p in ler("despesas_particoes")}
recebidas = {tuple(int(x) for x in k): int(n) for k, n in RECEBIDAS_POR_MES.items()}
carregadas = por_mes(despesas)
with eng.connect() as con:
    no_banco = {(d, a, m): n for d, a, m, n in con.execute(text("select id_deputado, ano, mes, count(*) from despesas group by 1, 2, 3"))}
suspeitas = sorted(k for k in completas if suspeita(recebidas.get(k, 0), no_banco.get(k, 0)))
# recebido e carregado precisam bater (nenhuma linha barrada na validação)
integras = sorted(k for k in completas if carregadas.get(k, 0) == recebidas.get(k, 0) and k not in set(suspeitas) and k[0] not in SEM_COMPETENCIA)
CARGA["meses_suspeitos"] = len(suspeitas)
CARGA["meses_de_despesa"] = len({(a, m) for _, a, m in completas})      # 4 ou mais: a carga da semana já refez os meses antigos
if suspeitas:
    log.warning(f"despesas: {len(suspeitas)} deputado×mês vieram vazios ou muito menores que o banco; nada foi apagado neles")
if len(suspeitas) > 5:                  # caso isolado pode ser remoção real; vários juntos são falha da API: a carga fica parcial
    CARGA["falhas_api"] += len(suspeitas)
    integras = []                       # API instável: nem as respostas "quase iguais" são confiáveis, então hoje nada é apagado
    REJEICOES.append({"tabela": "extracao", "regra": "API devolveu despesas vazias ou muito menores que o banco (mantido o que havia)",
                      "qtd": len(suspeitas), "exemplos": ", ".join(f"{d}:{a}-{m:02d}" for d, a, m in suspeitas[:20])})
with eng.begin() as con:
    CARGA["despesas"] = upsert("despesas", despesas, con=con)
    removidas = 0
    if integras:
        dep, ano, mes = (list(c) for c in zip(*integras))
        removidas = con.execute(text("""
            delete from despesas d
            using (select unnest(cast(:dep as int[])) as dep, unnest(cast(:ano as int[])) as ano,
                          unnest(cast(:mes as int[])) as mes) p
            where d.id_deputado = p.dep and d.ano = p.ano and d.mes = p.mes
              and not (d.id_despesa = any(cast(:ids as text[])))"""),
            {"dep": dep, "ano": ano, "mes": mes, "ids": list(despesas["id_despesa"])}).rowcount
CARGA["despesas_substituidas"] = removidas
CARGA["meses_substituidos"] = len(integras)
CARGA["meses_vazios_reconciliados"] = sum(1 for k in integras if recebidas.get(k, 0) == 0)
CARGA["meses_so_upsert"] = len(set(recebidas) | completas) - len(integras)
print(f"despesas: {len(integras)} deputado×mês completos substituídos ({removidas} lançamentos antigos saíram); "
      f"{CARGA['meses_so_upsert']} incompletos só receberam upsert")
CARGA
'''),
("md", '''
## 10. Registro da execução (observabilidade)
Grava quantas linhas foram carregadas e o relatório de qualidade. Assim respondemos "o pipeline rodou hoje? carregou quanto?" com uma query.
'''),
("code", '''
with eng.begin() as con:
    if EXEC_ID:
        con.execute(text("update pipeline_execucoes set linhas = cast(:l as jsonb), janela_inicio = :i, janela_fim = :f where id = :id"),
                    {"l": json.dumps(CARGA), "i": INICIO, "f": FIM, "id": EXEC_ID})
    for r in REJEICOES:
        con.execute(text("insert into dq_rejeicoes (id_execucao, tabela, regra, qtd, exemplos) values (:e, :t, :r, :q, :x)"),
                    {"e": EXEC_ID, "t": r["tabela"], "r": r["regra"], "q": r["qtd"], "x": r.get("exemplos")})
pd.read_sql("select 'proposicoes' t, count(*) from proposicoes union all select 'votacoes', count(*) from votacoes "
            "union all select 'votos', count(*) from votos union all select 'despesas', count(*) from despesas "
            "union all select 'deputados', count(*) from deputados", eng)
'''),
])

# ════════════════════════════════════════════════════════════════════════════
nb("04_camada_ia.ipynb", [
("md", '''
# 04 · Camada de IA — classificação temática (A) + resumo executivo (B)

**Problema que resolve:** "cada analista chama do que quer" e "ninguém sabe quantas proposições por tema entram por semana".

**Caminho A — embeddings (todas as proposições).** Cada ementa vira um vetor de 1.536 números (`text-embedding-3-small`)
que representa seu *significado*. Fazemos o mesmo para a descrição de 15 temas. O tema da proposição é o de **maior similaridade de cosseno**.

**Por que embeddings e não pedir ao LLM "qual o tema?"**
1. **Consistente**: mesma ementa → mesmo vetor → mesmo tema. LLM pode variar a resposta.
2. **Barato**: ~US$ 0,02 por 1 milhão de tokens. 500 ementas ≈ fração de centavo.
3. **Mede a dúvida**: guardamos a *margem* para o 2º tema. Margem baixa = caso ambíguo (candidato a revisão humana).
4. **Reaproveitável**: o vetor fica salvo no pgvector → busca semântica ("proposições parecidas com esta") de graça no futuro.

**Caminho B — resumo por LLM (só onde agrega).** Resumo de 3 linhas para executivos **apenas** para proposições de tema crítico
e o top 20 da semana — é exatamente o que vai no e-mail. Resumir homenagem a município seria gastar token com teatro.

> 💡 **Controle de custo:** rode primeiro com `AMOSTRA=10`, veja o custo na tabela `ia_custos`, multiplique, decida.
'''),
("code", '''
%run ./00_config.ipynb
import re
import numpy as np
import pandas as pd
from openai import OpenAI
from sqlalchemy import text

if not OPENAI_API_KEY:
    raise RuntimeError("Defina OPENAI_API_KEY no .env")
cliente = OpenAI(api_key=OPENAI_API_KEY)
eng = engine()

# Preço público por 1 milhão de tokens (entrada, saída) — usado para calcular o custo de cada etapa
PRECO_POR_MILHAO = {"text-embedding-3-small": (0.02, 0.0), "gpt-4o-mini": (0.15, 0.60), "gpt-4.1-mini": (0.40, 1.60),
                    "gpt-4o": (2.50, 10.00)}
'''),
("md", '''
## 1. Funções de apoio
- `registrar_custo`: calcula o custo em dólar a partir dos tokens que a própria API informa e grava em `ia_custos`
  **a cada chamada ou lote**, logo que a resposta chega. Se o notebook cair no meio, o que já foi pago está registrado.
  Modelo sem preço cadastrado gera erro (nada de custo zero silencioso).
- `gerar_embeddings`: envia os textos em lotes de 100 (menos chamadas, mais rápido) e registra o custo de cada lote.
- `vetor_sql`: o pgvector recebe o vetor como texto `'[0.12, -0.03, ...]'`.
'''),
("code", '''
from datetime import datetime
LOG_CHAMADAS = ROOT / "execucoes" / str(EXEC_ID or "local") / "ia_chamadas.jsonl"


def registrar_custo(etapa, modelo, itens, tokens_in, tokens_out=0, con=None):
    """Grava o custo de UMA chamada (ou lote) assim que ela volta: se o notebook cair depois, o que já foi pago está registrado.
    Modelo sem preço cadastrado é erro: custo zero silencioso esconderia gasto."""
    if modelo not in PRECO_POR_MILHAO:
        raise ValueError(f"Modelo {modelo!r} sem preço em PRECO_POR_MILHAO: cadastre antes de usar")
    p_in, p_out = PRECO_POR_MILHAO[modelo]
    custo = (tokens_in * p_in + tokens_out * p_out) / 1_000_000
    # 1º um log em arquivo (vai para o artefato do Actions mesmo se a execução falhar): se a gravação no banco cair
    # depois de a chamada ter sido paga, o gasto continua registrado e pode ser reconciliado com o painel da OpenAI.
    LOG_CHAMADAS.parent.mkdir(parents=True, exist_ok=True)
    with LOG_CHAMADAS.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"em": datetime.now().isoformat(timespec="seconds"), "execucao": EXEC_ID, "etapa": etapa,
                            "modelo": modelo, "itens": itens, "tokens_entrada": tokens_in, "tokens_saida": tokens_out,
                            "custo_usd": round(custo, 8)}) + "\\n")
    sql = text("""insert into ia_custos (id_execucao, etapa, modelo, itens, tokens_entrada, tokens_saida, custo_usd)
                  values (:e, :et, :m, :i, :ti, :to, :c)""")
    params = {"e": EXEC_ID, "et": etapa, "m": modelo, "i": itens, "ti": tokens_in, "to": tokens_out, "c": custo}
    if con is None:
        with eng.begin() as nova:
            nova.execute(sql, params)
    else:
        con.execute(sql, params)
    return custo


def gerar_embeddings(textos, etapa, lote=100):
    """Embeddings em lotes de 100; o custo de cada lote é gravado logo que o lote volta."""
    vetores, tokens = [], 0
    for i in range(0, len(textos), lote):
        resp = cliente.embeddings.create(model=EMBEDDING_MODEL, input=textos[i:i + lote])
        vetores += [d.embedding for d in resp.data]
        tokens += resp.usage.total_tokens
        registrar_custo(etapa, EMBEDDING_MODEL, len(resp.data), resp.usage.total_tokens)
    print(f"[custo] {etapa}: {len(textos)} textos · {tokens} tokens")
    return np.array(vetores, dtype=np.float32), tokens


def vetor_sql(v):
    return "[" + ",".join(f"{x:.7f}" for x in v) + "]"
'''),
("md", '''
## 2. Embeddings dos temas
Os 15 temas e suas descrições estão em `sql/02_temas_e_views.sql` — **taxonomia única e versionada no Git**.
Embedamos `"nome: descrição"` (não só o nome): a descrição traz o vocabulário legislativo (ICMS, CLT, LGPD...) que melhora muito a separação.
Só gera para temas ainda sem embedding → roda uma vez, custo quase zero.
'''),
("code", '''
temas = pd.read_sql(text("""select id_tema, nome, descricao, critico,
                                embedding is null or embedding_modelo is distinct from :m as falta   -- sem vetor ou de outro modelo
                         from temas order by id_tema"""), eng, params={"m": EMBEDDING_MODEL})
faltando = temas[temas["falta"]]
if not faltando.empty:
    vets, tok = gerar_embeddings((faltando["nome"] + ": " + faltando["descricao"]).tolist(), "embedding_temas")
    with eng.begin() as con:
        for id_tema, v in zip(faltando["id_tema"], vets):
            con.execute(text("update temas set embedding = cast(:v as vector), embedding_modelo = :m where id_tema = :i"),
                        {"v": vetor_sql(v), "m": EMBEDDING_MODEL, "i": int(id_tema)})
    # a taxonomia mudou: as proposições já classificadas precisam ser reavaliadas contra os temas novos
    if pd.read_sql("select count(*) as n from proposicoes where id_tema is not null", eng)["n"][0] > 0:
        RECLASSIFICAR = True
        print("Taxonomia alterada → todas as proposições serão reclassificadas")

TAXONOMIA = pd.read_sql(text("select (select md5(string_agg(nome || ':' || descricao || ':' || critico::text || ':' || coalesce(embedding_modelo, ''), '|' order by id_tema)) from temas) as v"), eng)["v"][0]   # inclui o modelo dos vetores dos temas
desatualizadas = pd.read_sql(text("""select count(*) as n from proposicoes p join proposicao_embeddings e using (id_proposicao)
                                     where p.id_tema is not null and p.tema_taxonomia is distinct from :tx"""),
                             eng, params={"tx": TAXONOMIA})["n"][0]
if desatualizadas:          # reclassificação pendente (taxonomia mudou, inclusive numa execução que caiu no meio)
    RECLASSIFICAR = True
    print(desatualizadas, "proposições foram classificadas com outra versão da taxonomia → reclassificação")

temas = pd.read_sql("select id_tema, nome, descricao, critico, embedding::text as emb from temas order by id_tema", eng)
M = np.stack(temas["emb"].map(lambda s: np.array(json.loads(s), dtype=np.float32)))    # matriz 15 × 1536
temas[["id_tema", "nome", "critico"]]
'''),
("md", '''
## 3. Embeddings das proposições (incremental)
Gera embedding para proposições **que ainda não têm** e para as que **mudaram de texto** desde o último embedding:
guardamos `hash_entrada` = md5(ementa + palavras-chave) junto com o vetor; se a Câmara corrigir a ementa, o hash muda e a
proposição é embedada e classificada de novo. Na execução diária isso é só o que entrou ou mudou.

**Reclassificação reproduzível:** quando a taxonomia muda (descrição de um tema alterada em `sql/02`, o que zera o embedding
daquele tema) ou quando se roda `python pipeline.py --reclassificar`, todas as proposições são reavaliadas contra os temas atuais,
**reaproveitando os embeddings já guardados no pgvector** (sem custo novo de embedding; só os desempates por LLM são pagos).
'''),
("code", '''
sql = """select p.id_proposicao, p.ementa, coalesce(p.keywords, '') as keywords
         from proposicoes p left join proposicao_embeddings e using (id_proposicao)
         where e.id_proposicao is null
            or e.hash_entrada is distinct from md5(p.ementa || ' ' || coalesce(p.keywords, ''))   -- texto mudou na origem
            or e.modelo is distinct from :modelo                                                   -- trocou o modelo de embedding
            or (p.tema_metodo = 'embedding' and p.tema_margem < 0.03)                              -- quase empate que ficou sem desempate
         order by p.data_apresentacao desc"""
if AMOSTRA:
    sql += f" limit {AMOSTRA}"
novas = pd.read_sql(text(sql), eng, params={"modelo": EMBEDDING_MODEL})
novas["vetor_novo"] = True                                   # embedding gerado agora (só esses são gravados no pgvector)
print(len(novas), "proposições para classificar (novas ou com texto alterado)")

P = np.empty((0, M.shape[1]), dtype=np.float32)
if len(novas):
    textos = (novas["ementa"] + " " + novas["keywords"]).str.strip().tolist()
    P, tok = gerar_embeddings(textos, "embedding_proposicoes")
    P = np.asarray(P, dtype=np.float32)

if RECLASSIFICAR:
    # reaproveita só vetores do MESMO modelo e do texto ATUAL: vetor de outro modelo ou de ementa antiga não se compara
    # com os temas de agora (esses esperam a vez na fila de novos embeddings, acima)
    antigas = pd.read_sql(text("""select p.id_proposicao, p.ementa, coalesce(p.keywords, '') as keywords, e.embedding::text as emb
                             from proposicoes p join proposicao_embeddings e using (id_proposicao)
                             where e.modelo = :modelo
                               and e.hash_entrada = md5(p.ementa || ' ' || coalesce(p.keywords, ''))"""), eng,
                          params={"modelo": EMBEDDING_MODEL})
    antigas = antigas[~antigas["id_proposicao"].isin(novas["id_proposicao"])]
    if AMOSTRA:                                  # medição de custo: a amostra também limita a reclassificação
        antigas = antigas.head(AMOSTRA)
    antigas["vetor_novo"] = False
    if len(antigas):
        P_antigas = np.stack(antigas["emb"].map(lambda s: np.array(json.loads(s), dtype=np.float32)))
        novas = pd.concat([novas, antigas.drop(columns="emb")], ignore_index=True)
        P = np.vstack([P, P_antigas])
    print(len(antigas), "proposições já classificadas entram na reclassificação")
'''),
("md", '''
## 4. Similaridade de cosseno → tema
Similaridade de cosseno = produto escalar de vetores **normalizados** (comprimento 1).
Com álgebra matricial, `P @ M.T` calcula de uma vez a similaridade de **todas** as proposições com **todos** os temas.
- `tema` = coluna de maior similaridade (`argsort` decrescente, posição 0)
- `margem` = 1º colocado − 2º colocado
'''),
("code", '''
if len(novas):
    if P.shape[1] != M.shape[1]:                               # vetores de modelos diferentes não se comparam
        raise ValueError(f"dimensão das proposições ({P.shape[1]}) diferente da dos temas ({M.shape[1]})")
    Pn = P / np.linalg.norm(P, axis=1, keepdims=True)
    Mn = M / np.linalg.norm(M, axis=1, keepdims=True)
    similaridade = Pn @ Mn.T                                  # (n_proposicoes × n_temas)

    ordem = np.argsort(-similaridade, axis=1)                 # temas do mais ao menos parecido
    linhas = np.arange(len(Pn))
    novas["id_tema"] = temas["id_tema"].to_numpy()[ordem[:, 0]]
    novas["similaridade"] = similaridade[linhas, ordem[:, 0]]
    novas["margem"] = similaridade[linhas, ordem[:, 0]] - similaridade[linhas, ordem[:, 1]]
    novas["metodo"] = "embedding"
    print("Ambíguas (margem < 0,03):", int((novas["margem"] < 0.03).sum()), "de", len(novas))
'''),
("md", '''
## 4b. LLM onde o embedding não basta: tema crítico e quase empate
**Tema crítico (confirmação).** Um erro aqui vira alerta falso ou, pior, alerta que não sai. Num teste com 547 proposições que tinham
tema crítico entre os 3 mais próximos, o embedding sozinho marcava 21 fora do assunto (taxa de concurso, carreira de servidor) e
deixava de fora 48 que eram críticas (pela decisão do modelo mais forte, não por gabarito humano). Por isso, sempre que um tema crítico
está entre os 3 primeiros, ou a ementa tem um sinal de matéria crítica (crédito no orçamento, regra fiscal, profissão, piso, telecomunicações), o `CHAT_MODEL_FORTE` decide
entre os 15 temas, com a descrição de cada um e critérios explícitos. Método gravado: `llm_confirmacao`.

São **duas opiniões, em formatos diferentes**: uma responde só o número; a outra descreve a matéria antes de escolher. Se discordam, o
`CHAT_MODEL_ARBITRO` decide. Motivo, medido em 15/12/2026 nos 150 casos (90 deles escolhidos por serem instáveis), contra a resposta do
`gpt-4.1`: só o número marcava 13 críticas a mais e perdia 12; com a matéria, 3 a mais e 16 perdidas; as duas com árbitro, 5 a mais e 8 perdidas.

**Mesma matéria, mesmo tema (grupo).** Proposições quase idênticas (cosseno ≥ 0,95) ou que sustam o **mesmo ato** (ex.: 17 PDLs contra a
mesma portaria) formam um grupo, e o grupo inteiro fica com o tema da maioria; no empate, com o crítico. Quem muda é gravado como `llm_gemea`.

**Quase empate (desempate), nos demais casos.**
No teste com 10 proposições, um acordo internacional sobre serviços aéreos caiu em "Trabalho e Emprego" com **margem de 0,003**:
o embedding ficou em dúvida entre temas quase empatados. Em vez de mandar **tudo** para o LLM (caro e menos consistente),
usamos um modelo **híbrido**:
- margem ≥ 0,03 → fica o tema do embedding (custo ~zero);
- margem < 0,03 → o LLM escolhe **entre os 3 temas mais próximos** ou responde "nenhuma". Se nenhum servir, escolhe entre os
  **15 temas** da taxonomia (nunca inventa tema).

Se nem a segunda resposta for uma das opções, fica o tema mais
parecido e o caso é gravado como `desempate_invalido`. O método usado fica em `tema_metodo`, para auditar quantas foram decididas por cada caminho.
'''),
("code", '''
from concurrent.futures import ThreadPoolExecutor

MARGEM_AMBIGUA = 0.03
CRITERIOS = """Você é especialista em processo legislativo e vai classificar proposições da Câmara por tema.
Escolha sempre pelo assunto principal, ou seja, por aquilo que a norma passa a regular. Não se deixe levar pelo meio usado
nem por uma palavra que só aparece de passagem.

Estes são os temas que mais geram dúvida. Separe assim:

Tributário e Fiscal: quando o centro é um tributo (alíquota, isenção, benefício de tributo), o Simples Nacional, o enquadramento de
MEI, o orçamento ou a dívida pública. Abertura de crédito extraordinário, suplementar ou especial é orçamento e fica aqui, não importa
qual ministério recebe o dinheiro. Regras fiscais e de gestão fiscal também (LC 200, Lei de Responsabilidade Fiscal, metas e limites de
despesa). Não é tributário: taxa de concurso, tarifa de serviço, emolumento de cartório e gratificação.

Trabalho e Emprego: relações de trabalho em geral, regulamentação de profissão (quem pode exercer, registro, atribuições) e piso
salarial ou de plantão, seja qual for a área da profissão. Concurso público, carreira, cargo e gratificação de servidor vão para
Administração Pública e Política.

Tecnologia e Inovação: quando o centro é tecnologia, dados, internet, pesquisa ou uma regra que permite, limita ou proíbe o uso de
inteligência artificial, em qualquer setor. Telecomunicações entram aqui, menos outorga de rádio e TV. Não basta a norma citar uma
plataforma ou um sistema: venda, aposta, investimento, correio, censo, sigilo bancário, acesso à informação e gasto com publicidade
ficam no tema da própria matéria.

Homenagens e Datas Comemorativas: homenagem, título, nome de lugar ou criação de dia, semana ou mês, seja qual for o assunto da data.
Norma que regula uma atividade não fica aqui."""


SINAL_CRITICO = re.compile(r"cr[ée]dito (extraordin[áa]rio|suplementar|especial)\\b|regulament\\w+ (d?o exerc[íi]cio )?(d?as? )?profiss"
                           r"|exerc[íi]cio d[aeo]s? (profiss|advocacia)|inscri[çc][ãa]o [^.;]{0,40}(Ordem dos Advogados|conselhos? (regiona|federa|profissiona))"
                           r"|conselho seccional|inscri[çc][ãa]o suplementar|disp[õo]e sobre a profiss[ãa]o"
                           r"|riscos? (ocupaciona|psicossocia)|insalubridade|adicional de periculosidade|seguro-desemprego|Lei n\\S* 9\\.472"
                           r"|\\bpiso (salarial|nacional|do plant)|telecomunica|regime fiscal|gest[ãa]o fiscal|responsabilidade fiscal|Complementar n\\S*\\s*(101|200),", re.I)


def disputa_critica(ordem_temas, criticos):
    """True se algum tema crítico está entre os 3 mais próximos: errar aqui gera alerta falso ou esconde um alerta."""
    return any(bool(criticos[j]) for j in ordem_temas[:3])


def interpretar_desempate(resposta, candidatos):
    """Tema escolhido pelo LLM, ou None se a resposta não for uma das opções (pelo nome ou pelo número)."""
    r = resposta.strip().strip('."*').strip()
    numero = re.match(r"(\\d+)\\s*(?:[.):-]|$)", r)                  # "2", "2." ou "2. Saúde"
    if numero and 1 <= int(numero[1]) <= len(candidatos):
        return candidatos[int(numero[1]) - 1]
    return next((c for c in candidatos if c.casefold() == r.casefold()), None)


nomes = temas["nome"].to_numpy()
criticos = temas["critico"].to_numpy()
tokens_in = tokens_out = 0


SO_NUMERO = (5, "Responda só com o número do tema.")
COM_MATERIA = (90, "Responda em duas linhas:\\nMATÉRIA: o que a norma passa a regular, obrigar ou proibir, em até 20 palavras\\nTEMA: só o número do tema")


def confirmar_tema(pos, modelo, formato):
    """Uma opinião sobre o tema, entre os 15, com a descrição de cada um e os critérios. Devolve a resposta inteira, para o custo."""
    limite, instrucao = formato
    lista = "\\n".join(f"{n}. {t.nome}: {t.descricao}" for n, t in enumerate(temas.itertuples(), 1))
    return cliente.chat.completions.create(model=modelo, temperature=0, max_tokens=limite, messages=[
        {"role": "system", "content": f"{CRITERIOS}\\n\\nTemas:\\n{lista}"},
        {"role": "user", "content": f"Ementa: {novas.at[pos, 'ementa']}\\nPalavras-chave: {novas.at[pos, 'keywords'][:400]}\\n\\n{instrucao}"}])


def tema_respondido(texto):
    """O que vem depois de "TEMA:", ou a resposta toda quando o formato é só o número."""
    achado = re.search(r"TEMA:\\s*(.+)", texto or "")
    return achado[1] if achado else texto or ""


def opinioes(pedidos):
    """Até 6 chamadas ao mesmo tempo. O custo de todas as que voltaram é registrado antes de qualquer erro interromper."""
    with ThreadPoolExecutor(6) as pool:
        futuros = [pool.submit(confirmar_tema, *p) for p in pedidos]
    for (_, modelo, _), f in zip(pedidos, futuros):
        if f.exception() is None:
            registrar_custo("confirmacao_tema", modelo, 1, f.result().usage.prompt_tokens, f.result().usage.completion_tokens)
    return [interpretar_desempate(tema_respondido(f.result().choices[0].message.content), list(nomes)) for f in futuros]   # falha interrompe aqui


def confirmar_bloco(bloco):
    """{posição: tema ou None}. Duas opiniões do modelo forte, em formatos diferentes; se discordam, o árbitro decide."""
    a = opinioes([(pos, CHAT_MODEL_FORTE, SO_NUMERO) for pos in bloco])
    b = opinioes([(pos, CHAT_MODEL_FORTE, COM_MATERIA) for pos in bloco])
    duvida = [pos for pos, x, y in zip(bloco, a, b) if x != y]
    arbitro = dict(zip(duvida, opinioes([(pos, CHAT_MODEL_ARBITRO, COM_MATERIA) for pos in duvida])))
    return {pos: arbitro.get(pos) or x or y for pos, x, y in zip(bloco, a, b)}, len(duvida)


def aplicar(pos, escolha, metodo):
    j = int(np.where(nomes == escolha)[0][0])
    novas.at[pos, "id_tema"] = int(temas.at[j, "id_tema"])
    novas.at[pos, "similaridade"] = float(similaridade[pos, j])
    novas.at[pos, "metodo"] = metodo


if len(novas):
    em_disputa = [pos for pos in range(len(novas))
                  if disputa_critica(ordem[pos], criticos) or SINAL_CRITICO.search(novas.at[pos, "ementa"])]
    confirmadas, arbitradas = set(), 0
    for i in range(0, len(em_disputa), 6):
        escolhas, duvidas = confirmar_bloco(em_disputa[i:i + 6])
        arbitradas += duvidas
        for pos, escolha in escolhas.items():
            if escolha:                   # resposta inválida: segue para a regra comum (embedding ou desempate)
                aplicar(pos, escolha, "llm_confirmacao")
                confirmadas.add(pos)
    print(len(em_disputa), "com tema crítico em disputa;", len(confirmadas), "confirmadas pelo LLM;", arbitradas, "foram ao árbitro")
    for pos in np.where(novas["margem"].to_numpy() < MARGEM_AMBIGUA)[0]:
        if pos in confirmadas:
            continue
        candidatos = list(nomes[ordem[pos, :3]])                  # os 3 temas mais próximos
        pergunta = (f"Ementa de uma proposição legislativa brasileira:\\n{novas.at[pos, 'ementa']}\\n\\n"
                    f"Qual destes temas descreve melhor a proposição? Opções: {'; '.join(candidatos)}.\\n"
                    "Responda APENAS com o nome exato de uma das opções ou, se nenhuma descrever o assunto, NENHUMA.")
        # 2ª pergunta, só se nenhuma das 3 servir (ou a resposta for inválida): a taxonomia inteira, numerada
        todos = [nomes[j] for j in ordem[pos]]
        numerada = (f"Ementa de uma proposição legislativa brasileira:\\n{novas.at[pos, 'ementa']}\\n\\n"
                    "Qual tema descreve melhor o assunto principal? Escolha obrigatoriamente um:\\n"
                    + "\\n".join(f"{n}. {c}" for n, c in enumerate(todos, 1)) + "\\nResponda APENAS com o número.")
        escolha = None
        for texto, opcoes in ((pergunta, candidatos), (numerada, todos)):
            resp = cliente.chat.completions.create(model=CHAT_MODEL, temperature=0, max_tokens=20,
                                                   messages=[{"role": "user", "content": texto}])
            registrar_custo("desempate_tema", CHAT_MODEL, 1, resp.usage.prompt_tokens, resp.usage.completion_tokens)
            tokens_in += resp.usage.prompt_tokens
            tokens_out += resp.usage.completion_tokens
            escolha = interpretar_desempate(resp.choices[0].message.content or "", opcoes)
            if escolha:
                break
        if escolha is None:                                       # fica o tema mais parecido, mas marcado: não finge que houve desempate
            novas.at[pos, "metodo"] = "desempate_invalido"
        else:                                                     # só aceita resposta dentro da taxonomia
            aplicar(pos, escolha, "llm_desempate")
    print(f"[custo] desempate: {tokens_in} tokens entrada · {tokens_out} saída")
    print(novas["metodo"].value_counts())
'''),
("md", '''
## 4c. Grava os embeddings (pgvector) e o tema
'''),
("code", '''
if len(novas):
    with eng.begin() as con:
        for r, v in zip(novas.itertuples(), P):
            if r.vetor_novo:                                  # vetor reaproveitado já está gravado com o modelo certo
                con.execute(text("""insert into proposicao_embeddings (id_proposicao, modelo, embedding, hash_entrada)
                                select :i, :m, cast(:v as vector), md5(p.ementa || ' ' || coalesce(p.keywords, ''))
                                from proposicoes p where p.id_proposicao = :i
                                on conflict (id_proposicao) do update set embedding = excluded.embedding,
                                  modelo = excluded.modelo, hash_entrada = excluded.hash_entrada, gerado_em = now()"""),
                            {"i": int(r.id_proposicao), "m": EMBEDDING_MODEL, "v": vetor_sql(v)})
            con.execute(text("""update proposicoes set id_tema = :t, tema_similaridade = :s, tema_margem = :mg,
                                tema_metodo = :me, tema_taxonomia = :tx where id_proposicao = :i"""),
                        {"t": int(r.id_tema), "s": round(float(r.similaridade), 4), "mg": round(float(r.margem), 4),
                         "me": r.metodo, "tx": TAXONOMIA, "i": int(r.id_proposicao)})

if len(novas):
    amostra = novas.merge(temas[["id_tema", "nome"]], on="id_tema")
    display(amostra[["ementa", "nome", "similaridade", "margem", "metodo"]].head(10))
'''),
("md", '''
## 4d. Mesma matéria, mesmo tema
Classificadas uma a uma, 17 propostas contra a **mesma portaria** tinham recebido 4 temas diferentes. Aqui elas viram um grupo, por dois critérios:
textos quase iguais (cosseno ≥ 0,95, calculado pelo pgvector) ou o mesmo ato sustado (tipo, número e ano). O grupo fica com o tema da
maioria; no empate, com o crítico, porque na dúvida o alerta sai. Roda sobre a base toda: uma proposta nova entra no tema do grupo que já existe.
'''),
("code", '''
from collections import Counter, defaultdict


def ato_sustado(ementa):
    """'portaria 2272/2026' quando a ementa susta um ato numerado. Sem o ano, devolve None: o número sozinho pode ser de outro ato.
    O órgão fica de fora de propósito: a mesma portaria aparece com sigla, com o nome por extenso ou sem órgão nenhum."""
    if not re.match(r"\\s*susta", ementa or "", re.I):
        return None
    m = re.search(r"\\b(decreto|portaria|resolução|instrução normativa|deliberação|ato)\\b[^,;]{0,80}?\\bn[º°o.]*\\s*(\\d[\\d.]*)", ementa, re.I)
    if not m:
        return None
    ano = re.search(r"\\b(?:19|20)\\d\\d\\b", ementa[m.end():])
    return f"{m[1].lower()} {m[2].replace('.', '')}/{ano[0]}" if ano else None


def agrupar(ids, pares):
    """Junta em grupos os ids ligados direta ou indiretamente. Devolve só os grupos com 2 ou mais."""
    pai = {i: i for i in ids}

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i
    for a, b in pares:
        pai[raiz(a)] = raiz(b)
    grupos = defaultdict(list)
    for i in ids:
        grupos[raiz(i)].append(i)
    return [g for g in grupos.values() if len(g) > 1]


def tema_do_grupo(membros):
    """`membros`: (id_tema, crítico, similaridade). Vence a maioria; no empate, o crítico; depois, o de maior similaridade."""
    votos = Counter(t for t, _, _ in membros)
    return max(membros, key=lambda m: (votos[m[0]], bool(m[1]), m[2], -m[0]))[0]


base = pd.read_sql("""select p.id_proposicao, p.identificacao, p.ementa, p.id_tema, t.critico, coalesce(p.tema_similaridade, 0)::float as sim
                      from proposicoes p join temas t using (id_tema) order by p.id_proposicao""", eng).set_index("id_proposicao")
pares = [tuple(r) for r in pd.read_sql("""select a.id_proposicao as a, b.id_proposicao as b
                      from proposicao_embeddings a join proposicao_embeddings b
                        on a.id_proposicao < b.id_proposicao and a.embedding <=> b.embedding <= 0.05""", eng).itertuples(index=False)
         if r.a in base.index and r.b in base.index]
por_ato = defaultdict(list)
for i, ementa in base["ementa"].items():
    if ato := ato_sustado(ementa):
        por_ato[ato].append(i)
pares += [(g[0], outro) for g in por_ato.values() for outro in g[1:]]
mudancas = []
for grupo in agrupar(list(base.index), pares):
    tema = tema_do_grupo([(int(base.at[i, "id_tema"]), base.at[i, "critico"], base.at[i, "sim"]) for i in grupo])
    mudancas += [(int(i), tema) for i in grupo if int(base.at[i, "id_tema"]) != tema]
with eng.begin() as con:
    for i, tema in mudancas:
        con.execute(text("""update proposicoes p set id_tema = t.id_tema, tema_metodo = 'llm_gemea',
                              tema_similaridade = round((1 - (e.embedding <=> t.embedding))::numeric, 4)
                            from temas t, proposicao_embeddings e
                            where p.id_proposicao = :i and e.id_proposicao = p.id_proposicao and t.id_tema = :t"""), {"i": i, "t": tema})
print(len(mudancas), "alinhadas ao tema do grupo:", [base.at[i, "identificacao"] for i, _ in mudancas])
'''),
("md", '''
## 4e. Regra fixa onde o LLM já errou contra o próprio critério
O critério diz que regra sobre o uso de inteligência artificial é Tecnologia "em qualquer setor" e que censo fica no tema da matéria. Mesmo assim, o LLM
mandou a proibição de IA na publicidade para Economia, o Censo Demográfico para Tecnologia e uma mudança na Lei Geral de Telecomunicações para Economia.
Esses três casos viraram regra, com teste: `regra_fixa`.
'''),
("code", '''
TECNOLOGIA = "Tecnologia e Inovação"
REGRA_IA = re.compile(r"\\b(?:ved|pro[íi]b|limit|regul|disciplin)\\w*\\s+(?:[ao]\\s+)?(?:uso|utilização|emprego)\\s+d\\w+\\s+(?:\\w+\\s+d\\w+\\s+)?intelig[êe]ncia artificial", re.I)
REGRA_TELECOM = re.compile(r"\\balter\\w+ [^.;]{0,40}\\bLei n\\S* 9\\.472\\b", re.I)          # Lei Geral de Telecomunicações
REGRA_CENSO = re.compile(r"\\bcenso\\s+(?:demogr|escolar|agropec|populacional)", re.I)


def tema_por_regra(ementa, tema):
    """Nome do tema certo, "outro" (o mais próximo fora Tecnologia) ou None quando nenhuma regra se aplica."""
    if REGRA_IA.search(ementa or "") or REGRA_TELECOM.search(ementa or ""):
        return None if tema == TECNOLOGIA else TECNOLOGIA
    return "outro" if tema == TECNOLOGIA and REGRA_CENSO.search(ementa or "") else None


atuais = pd.read_sql("select p.id_proposicao, p.identificacao, p.ementa, t.nome as tema from proposicoes p join temas t using (id_tema)", eng)
for r in atuais.itertuples():
    if certo := tema_por_regra(r.ementa, r.tema):
        with eng.begin() as con:
            con.execute(text("""update proposicoes p set id_tema = n.id_tema, tema_metodo = 'regra_fixa', tema_similaridade = round(n.sim::numeric, 4)
                                from (select t.id_tema, 1 - (e.embedding <=> t.embedding) as sim from temas t, proposicao_embeddings e
                                      where e.id_proposicao = :i and (t.nome = :certo or (:certo = 'outro' and t.nome <> :tec))
                                      order by e.embedding <=> t.embedding limit 1) n
                                where p.id_proposicao = :i"""), {"i": int(r.id_proposicao), "certo": certo, "tec": TECNOLOGIA})
        print(f"{r.identificacao}: {r.tema} → {certo} (regra fixa)")
'''),
("md", '''
## 5. Score de relevância (regra transparente)
Para o e-mail escolher "as 5 mais relevantes" precisamos de um critério **explicável para o cliente** (nada de caixa-preta):

| Componente | Pontos |
|---|---|
| Tipo: PEC 40 · MPV 35 · PLP 30 · PL 20 · PDL 10 | peso normativo |
| Regime de **urgência** | +20 |
| Tema **crítico** para os clientes (Tributário, Tecnologia, Trabalho) | +25 |
| Similaridade de cosseno com o tema (0 a 1) × 15 | na prática, de 5 a 10 pontos |
'''),
("code", '''
with eng.begin() as con:
    con.execute(text("""
        update proposicoes p set relevancia =
            case p.sigla_tipo when 'PEC' then 40 when 'MPV' then 35 when 'PLP' then 30 when 'PL' then 20 else 10 end
          + case when p.regime ilike '%urg%' then 20 else 0 end
          + case when t.critico then 25 else 0 end
          + coalesce(p.tema_similaridade, 0) * 15
        from temas t where t.id_tema = p.id_tema"""))
print("Relevância recalculada")
'''),
("md", '''
## 6. Resumo executivo com LLM (Caminho B)
O resumo cita a situação e o regime. Por isso guardamos `resumo_hash` = md5(ementa, situação, regime, tema) do momento em que
ele foi escrito: se a proposição avançar (ex.: entrou em urgência), o hash muda e o resumo é refeito, para o "Status" não ficar velho.
O LLM escreve **duas** linhas (*o que muda · quem é afetado*). A terceira, **Status**, é montada por regra fixa a partir do tipo, da situação, do regime e
do órgão: quando o LLM a escrevia, dizia que um projeto recém-apresentado estava a caminho da sanção. Ela é recalculada em toda carga.
**Prompt** (versionado aqui e no README): papel de analista de RelGov, formato fixo, proibição de inventar fatos, `temperature=0.2` para respostas
estáveis e `max_tokens` para limitar custo.

**Duas travas antes de publicar:** (1) formato: exatamente as 2 linhas do LLM com os rótulos, nesta ordem; (2) **fidelidade**: um segundo
chamado (temperatura 0) compara o resumo com a fonte e barra fato concreto que a ementa não traz (número, prazo, órgão,
efeito específico) ou público afetado sem relação com o assunto. Duas regras fixas completam: contagem que a ementa não traz e condição da ementa
que sumiu (`limite_perdido`). Recusado, o resumo é escrito mais uma vez, com o motivo da recusa. Inferir quem é afetado a partir do assunto é o papel da 2ª linha. Barrado não é gravado:
views e e-mails mostram a ementa, e a proposição volta na próxima execução. Só resumo com `resumo_verificado` aparece.
'''),
("code", '''
PROMPT_SISTEMA = ("Você é analista sênior de relações governamentais na consultoria Bússola Pública. "
                  "Quem vai ler o seu resumo é um executivo de empresa regulada, que tem 30 segundos para decidir se aquilo afeta o negócio dele.")

PROMPT_USUARIO = """Preciso que você resuma a proposição abaixo em 2 linhas curtas, em português simples, sem juridiquês.
Comece cada linha com estes rótulos, nesta ordem, e não escreva mais nada:
O que muda: o que a proposta faz na prática.
Quem é afetado: os setores, empresas ou públicos atingidos.

Tome estes cuidados, porque o cliente decide com base no que você escrever:
- Use só o que está no texto. Se faltar informação, escreva "não informado". Em vez de contar ("três ministérios"), diga quais são.
- Quando a ementa não deixar claro o efeito, diga isso e não escolha um lado. Por exemplo: "altera a Lei X para excluir benefícios do
  setor Y" pode ser acabar com os benefícios ou protegê-los de um corte. Nesse caso, escreva "altera a Lei X quanto a benefícios do
  setor Y; a ementa não diz se eles acabam ou se ficam fora de uma regra".
- Se a ementa só "dispõe sobre" ou "trata de" um assunto, diga que a proposta trata dele. Não afirme que ela obriga, proíbe, cria
  cobrança ou isenta. Por exemplo: "Dispõe sobre a incidência de imposto sobre X" vira "trata da incidência de imposto sobre X; a ementa
  não diz se passa a cobrar".
- Se a regra vale só para um grupo ou uma condição (só criança adotada, por exemplo), deixe isso claro nas duas linhas.
- Preste atenção em quem recebe o benefício: crédito ou isenção na compra é de quem compra, não de quem vende. E "incluir na isenção"
  quer dizer passar a isentar.
- Regulamentar um artigo da Constituição não é alterar a Constituição.
- Mantenha o termo técnico da ementa quando outra palavra mudaria o sentido ("intervalo de tolerância" não é prazo).
- Em "Quem é afetado", fique nos públicos ligados ao que a ementa diz. Não acrescente órgão ou grupo que ela não cita nem dá a entender.
- Se as palavras-chave mostrarem de que assunto é a lei alterada, diga qual é.
- Se a proposta suspende um ato do governo, diga o que deixa de valer, sem supor as consequências.

Proposição: {identificacao}
Tema (classificado por IA): {tema}
Ementa: {ementa}
Palavras-chave da Câmara: {keywords}"""

# Checagem de fidelidade ANTES de publicar: um segundo chamado (temperatura 0) compara o resumo com a fonte.
PROMPT_VERIFICA = """Você confere resumos antes de irem para clientes. Compare o RESUMO com a FONTE.
Responda INVENTA: <o trecho> só se o resumo afirmar um FATO que a fonte não traz: número, valor, percentual, prazo, data,
nome de lei, órgão ou programa, ou um efeito concreto que a ementa não descreve; se trocar uma condição ou o alcance da
ementa (ex.: a ementa fala de quem JÁ TEM imóvel herdado e o resumo fala do imóvel herdado em si; a ementa fala de criança ADOTADA e o resumo fala de crianças); se trocar quem recebe o benefício (ex.: a ementa dá crédito a quem COMPRA de
coletores e o resumo dá o crédito aos coletores); se disser que altera a Constituição quando a ementa a REGULAMENTA; se trocar um termo técnico
por outro de sentido diferente (ex.: "intervalo de tolerância" da meta por "prazo"); se afirmar a direção de um efeito
que a ementa deixa em aberto (ex.: a ementa diz "altera a lei X para excluir incentivos", sem dizer de quê, e o resumo diz que os
incentivos acabam; a ementa "dispõe sobre a acessibilidade de aplicativos" e o resumo diz que "obriga os aplicativos"); ou se apontar como afetado um público
sem relação com o assunto da ementa.
São permitidos e NÃO contam como invenção: inferir na linha "Quem é afetado" os públicos diretamente ligados ao assunto
da ementa (ex.: ementa sobre jornada de trabalho → empregadores e trabalhadores) e "não informado".
Caso contrário responda FIEL. Responda numa linha só.

FONTE
{fonte}

RESUMO
{resumo}"""


def so_texto(valor, vazio=""):
    """O pandas devolve NaN (um número) onde o banco tem nulo, e `NaN or "x"` dá NaN."""
    return valor if isinstance(valor, str) and valor.strip() else vazio


def fonte_de(r):
    return (f"Proposição: {r.identificacao}\\nTema: {r.tema}\\n"
            f"Ementa: {r.ementa}\\nPalavras-chave da Câmara: {so_texto(r.keywords, 'não informadas')}")


RESUMO_VERSAO = f"{CHAT_MODEL_FORTE} · prompt 7"          # modelo + versão do prompt: se um dos dois muda, o resumo é refeito
# O prompt 7 é o 6 reescrito em linguagem mais natural, com as mesmas regras. Comparados em 15/12/2026 nas mesmas 100 proposições, cada um
# teve 97 resumos aprovados na primeira tentativa. Por isso o que o 6 escreveu continua valendo e só é refeito se a proposição mudar.
RESUMO_ACEITOS = [RESUMO_VERSAO, f"{CHAT_MODEL_FORTE} · prompt 6"]


def linha_status(tipo, situacao, regime, orgao, apresentada=None):
    """Linha "Status" por regra fixa. O LLM inventava o próximo passo ("acompanhar para sanção" num projeto que ainda nem foi distribuído)."""
    situacao, regime, orgao = so_texto(situacao), so_texto(regime), so_texto(orgao)
    s = " ".join(situacao.split())
    b = s.casefold()
    na_comissao = f" na comissão {orgao}" if orgao and orgao not in ("MESA", "PLEN", "CCP", "CN", "CMO") else ""
    encerrada = re.match(r"transformad|arquivad|retirad|prejudicad|vetad|tramitação finalizada|perdeu", b)
    if b.startswith("transformad"):
        frase = "já virou norma jurídica; acompanhe a aplicação e a regulamentação."
    elif b.startswith("tramitação finalizada"):
        frase = "tramitação finalizada; a Câmara não informa o resultado."
    elif encerrada:
        frase = f"{s[0].lower()}{s[1:]}; não segue em tramitação."
    elif b.startswith("aprovada pela câmara"):
        fim = "acompanhe a sanção ou o veto do presidente da República." if "sanção" in b else "acompanhe a análise do Senado."
        frase = f"{s[0].lower()}{s[1:]}; {fim}"
    elif "senado" in b:
        frase = "aprovada pela Câmara e em análise no Senado; acompanhe a votação por lá."
    elif tipo == "MPV" and not s:
        frase = "medida provisória em análise no Congresso; vale desde a publicação, mas só vira lei se a Câmara e o Senado aprovarem."
    elif b.startswith("ag. análise"):
        frase = "em análise de constitucionalidade na presidência da Câmara, antes da distribuição às comissões."
    elif re.match(r"aguardando (despacho|autoriza|chancela)", b) and not regime:
        # a data no lugar de "recém-apresentada": a fila do despacho chega a passar de 2 meses
        chegou = f"chegou à Câmara em {apresentada:%d/%m/%Y} e aguarda" if pd.notna(apresentada) else "aguarda"
        frase = f"{chegou} o despacho que define quais comissões vão analisá-la. Ainda não há votação marcada."
    elif b.startswith("aguardando encaminhamento"):
        frase = "já despachada; aguarda o envio à primeira comissão."
    elif b.startswith("aguardando designação de relator"):
        frase = f"aguarda a escolha de quem vai relatar{na_comissao}; o parecer vem depois."
    elif b.startswith("aguardando parecer"):
        frase = f"aguarda o parecer de quem relata{na_comissao}; a votação vem depois."
    elif b.startswith("tramitando em conjunto"):
        frase = "tramita junto com outra proposição de assunto semelhante; acompanhe a principal na página da Câmara."
    elif b.startswith("aguardando apensação"):
        frase = "aguarda ser juntada a outra proposição de assunto semelhante."
    elif b.startswith("pronta para pauta"):
        frase = f"pronta para votação{na_comissao or (' no Plenário' if orgao == 'PLEN' else '')}; acompanhe a inclusão na pauta."
    elif s:
        frase = f"{s[0].lower()}{s[1:]}{na_comissao}; acompanhe a próxima movimentação."
    else:
        frase = "a Câmara ainda não informa a situação; acompanhe a próxima movimentação."
    if not encerrada:
        if "urgência" in regime.casefold() and tipo != "MPV":
            frase += " Tramita em regime de urgência."
        if tipo == "PDL":
            frase += " Só produz efeito se for aprovada pela Câmara e pelo Senado."
    return f"Status: {frase}"


def com_status(resumo, status):
    """As duas linhas do LLM + a linha Status da regra."""
    return "\\n".join([l for l in resumo.split("\\n") if not l.startswith("Status:")][:2] + [status])


EXTENSO = {"dois": 2, "duas": 2, "três": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10}


def contagem_sem_fonte(fonte, resumo):
    """Número por extenso que só existe no resumo ("três ministérios", quando a ementa cita dois). Regra fixa: o LLM que confere
    já deixou passar um caso assim. Devolve a palavra, ou None."""
    na_fonte = set(re.findall(r"\\w+", fonte.lower()))
    for palavra in re.findall(r"\\w+", resumo.lower()):
        n = EXTENSO.get(palavra)
        if n and str(n) not in na_fonte and not na_fonte & {p for p, v in EXTENSO.items() if v == n}:
            return palavra
    return None


LIMITES = ("adotad", "proprietári", "desempregad", "gestante", "reincident", "aposentad", "terceirizad")


def limite_perdido(ementa, resumo):
    """Condição que a ementa impõe e a linha "O que muda" deixou de fora ("criança ADOTADA" virando "crianças"). Regra fixa: o prompt e
    a checagem citam esses casos e mesmo assim dois passaram. Devolve o radical que falta, ou None."""
    primeira = resumo.split("\\n")[0].casefold()
    return next((x for x in LIMITES if x in (ementa or "").casefold() and x not in primeira), None)


def verificar(fonte, resumo):
    """Devolve (fiel, veredito). Quem confere é outro modelo, e não o que escreveu. O custo entra em ia_custos como 'verificacao_resumo'."""
    if achado := contagem_sem_fonte(fonte, resumo):
        return False, f"INVENTA: a contagem '{achado}' não está na fonte"
    resp = cliente.chat.completions.create(model=CHAT_MODEL_ARBITRO, temperature=0, max_tokens=60,
                                           messages=[{"role": "user", "content": PROMPT_VERIFICA.format(fonte=fonte, resumo=resumo)}])
    registrar_custo("verificacao_resumo", CHAT_MODEL_ARBITRO, 1, resp.usage.prompt_tokens, resp.usage.completion_tokens)
    veredito = (resp.choices[0].message.content or "").strip()
    return veredito.upper().startswith("FIEL"), veredito
'''),
("code", '''
# Resumos publicados antes da checagem existir passam por ela uma vez. Reprovado: sai do ar (views e e-mails mostram
# a ementa) e é refeito logo abaixo, já com a checagem.
pendentes = pd.read_sql(text("""
    select p.id_proposicao, p.identificacao, t.nome as tema, p.situacao, p.regime, p.ementa, p.keywords, p.resumo_executivo
    from proposicoes p join temas t using (id_tema)
    where p.resumo_executivo is not null and not p.resumo_verificado
    order by p.relevancia desc nulls last""" + (f" limit {AMOSTRA}" if AMOSTRA else "")), eng)   # amostra limita o custo também aqui
reprovados = 0
for r in pendentes.itertuples():
    fiel, veredito = verificar(fonte_de(r), r.resumo_executivo.split("\\nStatus:")[0])      # a linha Status é regra, não é do LLM
    with eng.begin() as con:
        if fiel:
            con.execute(text("update proposicoes set resumo_verificado = true where id_proposicao = :i"), {"i": int(r.id_proposicao)})
        else:
            reprovados += 1
            log.info(f"{r.identificacao}: resumo antigo reprovado ({veredito[:120]}); será refeito")
            con.execute(text("update proposicoes set resumo_executivo = null, resumo_hash = null where id_proposicao = :i"),
                        {"i": int(r.id_proposicao)})
print(f"checagem dos resumos já publicados: {len(pendentes)} conferidos, {reprovados} reprovados (refeitos abaixo)")

# A linha Status é recalculada em toda carga: acompanha o órgão e qualquer mudança da regra, sem chamar o LLM
no_ar = pd.read_sql(text("""
    select id_proposicao, sigla_tipo, situacao, regime, orgao_atual, data_apresentacao, ementa, resumo_executivo from proposicoes
    where resumo_executivo is not null
      and resumo_hash = md5(ementa || '|' || coalesce(situacao, '') || '|' || coalesce(regime, '') || '|' || id_tema)"""), eng)
trocados = 0
with eng.begin() as con:
    for r in no_ar.itertuples():
        if limite_perdido(r.ementa, r.resumo_executivo):                 # publicado antes da regra: sai do ar e é refeito logo abaixo
            con.execute(text("update proposicoes set resumo_executivo = null, resumo_hash = null, resumo_verificado = false where id_proposicao = :i"), {"i": int(r.id_proposicao)})
            continue
        novo = com_status(r.resumo_executivo, linha_status(r.sigla_tipo, r.situacao, r.regime, r.orgao_atual, r.data_apresentacao))
        if novo != r.resumo_executivo:
            con.execute(text("update proposicoes set resumo_executivo = :r where id_proposicao = :i"), {"r": novo, "i": int(r.id_proposicao)})
            trocados += 1
print(f"linha Status: {len(no_ar)} resumos conferidos, {trocados} atualizados pela regra")
'''),
("code", '''
alvo = pd.read_sql(text("""
    with semana as (          -- posição no ranking calculada SÓ entre as proposições dos últimos 7 dias
        select id_proposicao, row_number() over (order by relevancia desc nulls last) as posicao
        from proposicoes
        where data_apresentacao >= (now() at time zone 'America/Sao_Paulo')::date - 7 and data_apresentacao < (now() at time zone 'America/Sao_Paulo')::date + 1)
    select p.id_proposicao, p.identificacao, p.sigla_tipo, p.orgao_atual, p.data_apresentacao, t.nome as tema, p.situacao, p.regime, p.ementa, p.keywords
    from proposicoes p join temas t using (id_tema) left join semana s using (id_proposicao)
    where (p.resumo_executivo is null or p.resumo_hash is distinct from
             md5(p.ementa || '|' || coalesce(p.situacao, '') || '|' || coalesce(p.regime, '') || '|' || p.id_tema)
           or not coalesce(p.resumo_modelo = any(:aceitos), false))        -- resumo de modelo ou prompt anterior é refeito
      and (t.critico or s.posicao <= 20 or p.resumo_executivo is not null)
    order by p.relevancia desc nulls last limit :limite"""), eng, params={"limite": AMOSTRA or 400, "aceitos": RESUMO_ACEITOS})
print(len(alvo), "proposições vão receber resumo")

import re
ROTULOS = ("O que muda:", "Quem é afetado:")          # a linha Status não é do LLM: entra depois, por linha_status


def efeito_em_aberto(ementa):
    """Ementa que manda excluir ou incluir benefício fiscal sem dizer DE QUÊ: pode ser acabar com ele ou protegê-lo de um corte.
    Só a instrução no prompt não bastou (o modelo escolhia um lado), então esses casos têm uma regra fixa."""
    m = re.search(r"para (?:excluir|incluir|retirar|suprimir)\\b(?!\\s+n[ao]s?\\b)([^.;]*(?:incentivo|benefício|isenç|subsídio)[^.;]*)", ementa or "", re.I)
    return bool(m) and bool(re.search(r"fisca|tribut|impost|ICMS|IPI|IBS|CBS", m[1])) and not re.search(r"\\bd[aeo]s?\\s+(?:reduç|limite|incidência|base|rol|lista|regra|meta|corte|vedaç|cálculo)", m[1], re.I)


AVISO_ABERTO = ("\\n\\nATENÇÃO: esta ementa deixa o efeito em aberto. Na linha \\"O que muda\\", diga que a proposta altera a lei quanto ao assunto "
                "e inclua exatamente: a ementa não diz se eles acabam ou se ficam fora de uma regra.")


def formato_ok(resumo):
    """Exatamente 2 linhas, cada uma com o seu rótulo (nesta ordem) e algum texto depois dele."""
    linhas = resumo.split("\\n")
    return len(linhas) == 2 and all(l.startswith(r) and l[len(r):].strip() for l, r in zip(linhas, ROTULOS))


invalidos = infieis = 0
tokens_in = tokens_out = 0


def escrever(r, mensagem):
    """Uma tentativa: (resumo, motivo da recusa ou None, se a recusa foi por fidelidade)."""
    global tokens_in, tokens_out
    resp = cliente.chat.completions.create(model=CHAT_MODEL_FORTE, temperature=0.2, max_tokens=220,
                                           messages=[{"role": "system", "content": PROMPT_SISTEMA},
                                                     {"role": "user", "content": mensagem}])
    # custo registrado JÁ (arquivo e banco), antes de qualquer validação ou do 2º chamado: chamada paga nunca fica de fora
    registrar_custo("resumo_executivo", CHAT_MODEL_FORTE, 1, resp.usage.prompt_tokens, resp.usage.completion_tokens)
    tokens_in += resp.usage.prompt_tokens
    tokens_out += resp.usage.completion_tokens
    resumo = "\\n".join(l.strip() for l in (resp.choices[0].message.content or "").strip().splitlines() if l.strip())
    if not formato_ok(resumo) or (efeito_em_aberto(r.ementa) and "ementa não diz" not in resumo):
        return resumo, "fora do formato pedido", False
    if falta := limite_perdido(r.ementa, resumo):
        return resumo, f'a linha "O que muda" deixou de fora uma condição da ementa: "{falta}..." precisa aparecer nela, com o sentido da ementa', True
    fiel, veredito = verificar(fonte_de(r), resumo)
    return resumo, None if fiel else veredito, not fiel


for r in alvo.itertuples():
    mensagem = PROMPT_USUARIO.format(identificacao=r.identificacao, tema=r.tema, ementa=r.ementa,
                                     keywords=so_texto(r.keywords, "não informadas"))
    if efeito_em_aberto(r.ementa):
        mensagem += AVISO_ABERTO
    resumo, recusa, por_fidelidade = escrever(r, mensagem)
    if recusa:                                  # segunda e última tentativa, dizendo ao modelo o que a checagem recusou
        resumo, recusa, por_fidelidade = escrever(r, f"{mensagem}\\n\\nUma versão anterior foi recusada na checagem. Motivo: {recusa[:300]}\\nEscreva de novo, corrigindo isso.")
    if recusa:                                  # não publica: aparece a ementa, e a proposição volta na próxima execução
        invalidos, infieis = invalidos + (not por_fidelidade), infieis + por_fidelidade
        log.info(f"{r.identificacao}: resumo barrado ({recusa[:120]})")
        continue
    with eng.begin() as con:                    # grava um a um: se cair no meio, o que já foi publicado fica
        con.execute(text("""update proposicoes set resumo_executivo = :r, resumo_verificado = true,
                              resumo_modelo = :m, resumo_hash = md5(ementa || '|' || coalesce(situacao, '') || '|' || coalesce(regime, '') || '|' || id_tema)
                            where id_proposicao = :i"""),
                    {"r": com_status(resumo, linha_status(r.sigla_tipo, r.situacao, r.regime, r.orgao_atual, r.data_apresentacao)), "m": RESUMO_VERSAO, "i": int(r.id_proposicao)})
print(f"[custo] resumos: {len(alvo)} · {tokens_in} tokens entrada · {tokens_out} saída · {invalidos} fora do formato · "
      f"{infieis} barrados na checagem de fidelidade (não publicados)")
if EXEC_ID:
    with eng.begin() as con:
        for regra, qtd in [("resumo da IA fora do formato pedido", invalidos),
                           ("resumo da IA com afirmação fora da fonte (checagem de fidelidade)", infieis + reprovados)]:
            if qtd:
                con.execute(text("insert into dq_rejeicoes (id_execucao, tabela, regra, qtd) values (:e, 'proposicoes', :r, :q)"),
                            {"e": EXEC_ID, "r": regra, "q": qtd})
'''),
("md", '''
## 6b. Lote de alertas desta execução
Cada proposição de **tema crítico** apresentada nos últimos 30 dias e que ainda não foi avisada entra na tabela `alertas`
com o id desta execução. São 30 dias, e não só a janela da carga, porque uma proposição pode virar crítica depois: a ementa muda ou a
classificação é refeita. O que é anterior a 07/12/2026, primeiro dia coberto pelos alertas, já era conhecido e não gera aviso. A chave primária é a proposição: ela entra em **um** lote só, então nunca é avisada duas vezes.
O n8n envia tudo o que tem `enviado_em` nulo (inclusive de um dia em que o e-mail falhou), sem limite de quantidade, e marca
`enviado_em` só nas proposições que foram no e-mail. O estado da entrega fica no banco, não no n8n.
'''),
("code", '''
if EXEC_ID:
    with eng.begin() as con:
        # ainda não enviada e deixou de ser crítica numa nova classificação: sai da fila (volta, se virar crítica de novo)
        con.execute(text("""delete from alertas a using proposicoes p join temas t using (id_tema)
                            where a.id_proposicao = p.id_proposicao and a.enviado_em is null and not t.critico"""))
        novos = con.execute(text("""
            insert into alertas (id_proposicao, id_execucao)
            select p.id_proposicao, :e
            from proposicoes p join temas t using (id_tema)
            where t.critico
              -- 30 dias; numa execução automática que cobriu uma lacuna maior, desde o início da janela (nada fica sem alerta)
              and p.data_apresentacao >= greatest(date '2026-12-07', least((now() at time zone 'America/Sao_Paulo')::date - 29,
                                                                           case when :auto then cast(:inicio as date) end))
              and p.data_apresentacao < (now() at time zone 'America/Sao_Paulo')::date + 1
            on conflict (id_proposicao) do nothing"""),
            {"e": EXEC_ID, "auto": os.getenv("ORIGEM") in ("n8n", "agendado"), "inicio": INICIO}).rowcount
    print(novos, "proposições críticas entraram no lote de alerta desta execução")
'''),
("md", '''
## 7. Resultado: a IA aparecendo no produto
'''),
("code", '''
pd.read_sql("""select t.nome as tema, t.critico, count(*) as proposicoes,
                      round(avg(p.tema_similaridade), 3) as similaridade_media,
                      sum((left(p.tema_metodo, 3) = 'llm')::int) as decididas_llm
               from proposicoes p join temas t using (id_tema) group by 1, 2 order by 3 desc""", eng)
'''),
("code", '''
pd.set_option("display.max_colwidth", 300)
pd.read_sql("select identificacao, tema, relevancia, resumo_executivo from vw_top5_email", eng)
'''),
("code", '''
pd.read_sql("""select etapa, modelo, sum(itens) itens, sum(tokens_entrada) tokens_in, sum(tokens_saida) tokens_out,
                      round(sum(custo_usd), 4) as custo_usd from ia_custos group by 1, 2""", eng)
'''),
])

# ════════════════════════════════════════════════════════════════════════════
nb("05_indicadores.ipynb", [
("md", '''
# 05 · Indicadores — o que o CEO nunca conseguiu medir

Perguntas do cenário que agora viram **uma query**:
1. Quantas proposições por tema entram por semana?
2. Qual partido vota mais?
3. Qual deputado é mais ativo?
4. Para onde vai a cota parlamentar?
'''),
("code", '''
%run ./00_config.ipynb
import pandas as pd
import matplotlib.pyplot as plt
eng = engine()
FIG = ROOT / "docs" / "img"
FIG.mkdir(parents=True, exist_ok=True)
'''),
("md", '''
## 1. Proposições por tema por semana
'''),
("code", '''
kpi = pd.read_sql("select * from vw_kpi_tema_semana", eng)
tabela = kpi.pivot_table(index="tema", columns="semana", values="qtd", fill_value=0)
tabela["total"] = tabela.sum(axis=1)
tabela = tabela.sort_values("total")
ax = tabela.drop(columns="total").plot.barh(stacked=True, figsize=(10, 6), colormap="tab20c")
ax.set_title("Proposições apresentadas por tema (classificação por IA) · por semana")
ax.set_xlabel("proposições")
plt.tight_layout(); plt.savefig(FIG / "kpi_tema_semana.png", dpi=150); plt.show()
'''),
("md", '''
## 2. Partidos nas votações nominais do Plenário
'''),
("code", '''
pd.read_sql("select * from vw_partido_votacoes order by votos_registrados desc limit 12", eng)
'''),
("md", '''
## 3. Deputados mais ativos (autoria de proposições normativas)
'''),
("code", '''
pd.read_sql("""select nome, sigla_partido, sigla_uf, proposicoes_autor, votos_plenario, gasto_cota
               from vw_deputado_atividade order by proposicoes_autor desc, votos_plenario desc limit 10""", eng)
'''),
("md", '''
## 4. Cota parlamentar por tipo de despesa
'''),
("code", '''
desp = pd.read_sql("""select tipo_despesa, sum(valor_liquido) as total from despesas group by 1 order by 2 desc limit 8""", eng)
ax = desp.set_index("tipo_despesa")["total"].sort_values().plot.barh(figsize=(10, 5), color="#2b6cb0")
ax.set_title("Cota parlamentar — gasto líquido por tipo (R$)")
plt.tight_layout(); plt.savefig(FIG / "despesas_tipo.png", dpi=150); plt.show()
'''),
("md", '''
## 5. Saúde do pipeline
'''),
("code", '''
pd.read_sql("select id, iniciado_em, finalizado_em, status, linhas from pipeline_execucoes order by id desc limit 5", eng)
'''),
])
