"""Gera o diagrama do pipeline no formato do Excalidraw (docs/diagrama-pipeline.excalidraw).

Abra o arquivo em https://excalidraw.com (menu > Abrir) para editar.
A imagem docs/img/diagrama-pipeline.png é exportada dele.

Uso:  python scripts/gerar_diagrama_excalidraw.py            -> grava o .excalidraw
      python scripts/gerar_diagrama_excalidraw.py --clipboard -> imprime no formato de colar no Excalidraw
"""
import json
import random
import sys
from pathlib import Path

random.seed(7)
ELEMENTOS = []

# Paleta: azul = etapas do pipeline, laranja = IA, verde = banco, roxo = automação, cinza = fontes/saídas
COR = {
    "etapa": ("#1971c2", "#d0ebff"),
    "ia": ("#e8590c", "#ffe8cc"),
    "banco": ("#2f9e44", "#d3f9d8"),
    "auto": ("#7048e8", "#e5dbff"),
    "fonte": ("#495057", "#f1f3f5"),
}


def _base(tipo, x, y, w, h, **extra):
    el = {
        "id": f"{tipo}-{len(ELEMENTOS)}", "type": tipo, "x": x, "y": y, "width": w, "height": h,
        "angle": 0, "strokeColor": "#1e1e1e", "backgroundColor": "transparent", "fillStyle": "solid",
        "strokeWidth": 2, "strokeStyle": "solid", "roughness": 1, "opacity": 100, "groupIds": [],
        "frameId": None, "roundness": None, "seed": random.randint(1, 2**31), "version": 1,
        "versionNonce": random.randint(1, 2**31), "isDeleted": False, "boundElements": [],
        "updated": 1, "link": None, "locked": False,
    }
    el.update(extra)
    ELEMENTOS.append(el)
    return el


def texto(x, y, conteudo, tamanho=20, cor="#1e1e1e", largura=None, alinhamento="left", container=None):
    linhas = conteudo.split("\n")
    w = largura or max(len(l) for l in linhas) * tamanho * 0.62
    h = len(linhas) * tamanho * 1.25
    return _base("text", x, y, w, h, strokeColor=cor, text=conteudo, originalText=conteudo,
                 fontSize=tamanho, fontFamily=1, textAlign=alinhamento,
                 verticalAlign="middle" if container else "top", containerId=container,
                 lineHeight=1.25, autoResize=True)


def caixa(x, y, w, h, rotulo, estilo, tamanho=18):
    borda, fundo = COR[estilo]
    r = _base("rectangle", x, y, w, h, strokeColor=borda, backgroundColor=fundo, roundness={"type": 3})
    t = texto(x, y, rotulo, tamanho=tamanho, largura=w - 20, alinhamento="center", container=r["id"])
    r["boundElements"].append({"type": "text", "id": t["id"]})
    return r


def seta(pontos, rotulo=None, ida_e_volta=False, tracejada=False, cor="#343a40", rotulo_xy=None):
    x0, y0 = pontos[0]
    rel = [[px - x0, py - y0] for px, py in pontos]
    xs, ys = [p[0] for p in rel], [p[1] for p in rel]
    a = _base("arrow", x0, y0, max(xs) - min(xs), max(ys) - min(ys), points=rel, strokeColor=cor,
              strokeStyle="dashed" if tracejada else "solid", roundness={"type": 2},
              startBinding=None, endBinding=None, lastCommittedPoint=None,
              startArrowhead="arrow" if ida_e_volta else None, endArrowhead="arrow", elbowed=False)
    if rotulo:
        lx, ly = rotulo_xy
        texto(lx, ly, rotulo, tamanho=14, cor="#495057")
    return a


# ---------- título ----------
texto(40, 10, "Bússola Pública · pipeline ETL com IA", tamanho=30)
texto(40, 52, "Todo dia: Câmara dos Deputados → dados limpos → IA → alerta e dashboard", tamanho=16, cor="#495057")

# ---------- GitHub Actions (contêiner tracejado) ----------
_base("rectangle", 250, 100, 760, 390, strokeColor="#868e96", strokeStyle="dashed", roundness={"type": 3})
texto(265, 110, "GitHub Actions · pipeline.py executa os notebooks 02 → 03 → 04", tamanho=16, cor="#495057")

# ---------- linha 1: extração e carga ----------
api = caixa(20, 160, 210, 100, "API de Dados\nAbertos da Câmara", "fonte", 17)
ext = caixa(270, 160, 200, 100, "02 · Extração\nrequests · paginação\ntry/except", "etapa", 16)
raw = caixa(520, 160, 160, 100, "JSON bruto\ndata/raw/", "fonte", 17)
trf = caixa(730, 160, 260, 100, "03 · Transformação\nPandas: validações\ne deduplicação", "etapa", 16)
db = caixa(1080, 150, 270, 130, "Supabase · PostgreSQL\nfatos: votações, votos,\nproposições, despesas\ndimensões: deputados,\npartidos, temas", "banco", 15)

seta([(230, 210), (270, 210)])
texto(20, 272, "/deputados /proposicoes\n/votacoes /partidos", tamanho=13, cor="#495057")
seta([(470, 210), (520, 210)])
texto(455, 138, "salva antes", tamanho=13, cor="#495057")
seta([(680, 210), (730, 210)])
seta([(990, 210), (1080, 210)])
texto(1010, 180, "upsert", tamanho=14, cor="#495057")

# ---------- linha 2: IA ----------
ia = caixa(760, 350, 230, 110, "04 · Camada de IA\ntema por embeddings\n+ desempate por LLM\n+ resumo executivo", "ia", 15)
oai = caixa(470, 355, 220, 100, "OpenAI\ntext-embedding-3-small\ngpt-4o-mini", "ia", 15)
seta([(760, 405), (690, 405)], ida_e_volta=True)
texto(560, 465, "custo de cada chamada registrado em ia_custos", tamanho=13, cor="#495057")
seta([(990, 390), (1150, 280)], ida_e_volta=True)
texto(1060, 345, "lê ementas,\ngrava tema,\nresumo e\nrelevância", tamanho=13, cor="#495057")

# ---------- automação ----------
texto(20, 318, "dispara o Actions via API\n(workflow_dispatch) →", tamanho=13, cor="#495057")
n8n = caixa(20, 370, 210, 100, "n8n Cloud\n06:00 diário\nsegunda 08:00", "auto", 16)
seta([(230, 420), (250, 420)])
mail = caixa(20, 580, 210, 80, "Gmail\nalerta crítico ·\nradar semanal", "fonte", 15)
seta([(125, 470), (125, 580)])
texto(135, 510, "envia", tamanho=13, cor="#495057")
s = _base("arrow", 230, 455, 1, 1, points=[[0, 0], [30, 0], [30, 85], [985, 85], [985, -175]],
          strokeColor="#343a40", strokeStyle="dashed", roundness=None, startBinding=None, endBinding=None,
          lastCommittedPoint=None, startArrowhead=None, endArrowhead="arrow", elbowed=False)
s["width"], s["height"] = 985, 260
texto(420, 515, "n8n consulta as views no banco (usuário leitor, só leitura)", tamanho=13, cor="#495057")

# ---------- portal ----------
portal = caixa(1230, 370, 220, 110, "Portal (GitHub Pages)\napresentação ·\ndashboard ao vivo ·\ndicionário · glossário", "fonte", 14)
seta([(1330, 280), (1340, 370)])
texto(1350, 300, "views dash_*\nchave pública", tamanho=13, cor="#495057")

# ---------- legenda ----------
texto(270, 600, "Cron do Actions às 06:30 é a rede de segurança se o n8n estiver fora do ar.\n"
                "Cada execução fica em pipeline_execucoes; registros rejeitados em dq_rejeicoes.",
      tamanho=13, cor="#868e96")

doc = {"type": "excalidraw", "version": 2, "source": "https://excalidraw.com",
       "elements": ELEMENTOS, "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None}, "files": {}}

if "--clipboard" in sys.argv:
    print(json.dumps({"type": "excalidraw/clipboard", "elements": ELEMENTOS, "files": {}}, ensure_ascii=False))
else:
    raiz = Path(__file__).resolve().parent.parent
    destino = raiz / "docs" / "diagrama-pipeline.excalidraw"
    destino.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print("gravado:", destino.relative_to(raiz), "·", len(ELEMENTOS), "elementos")
