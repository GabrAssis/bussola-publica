"""Gera docs/arquitetura.excalidraw (diagrama da arquitetura, editável em excalidraw.com).

Uso: python scripts/gerar_excalidraw.py
O arquivo é texto (JSON) e fica versionado; para editar, abra em https://excalidraw.com (menu Abrir).
"""
import json
import random
from pathlib import Path

random.seed(7)                      # ids e "seeds" estáveis: rodar de novo gera o mesmo arquivo
ELEMENTOS = []
AZUL, VERDE, AMARELO, CINZA, ROXO = "#1971c2", "#2f9e44", "#f08c00", "#495057", "#7048e8"
FUNDO = {AZUL: "#d0ebff", VERDE: "#d3f9d8", AMARELO: "#fff3bf", CINZA: "#f1f3f5", ROXO: "#e5dbff"}


def _id():
    return "".join(random.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(16))


def _base(tipo, x, y, w, h, cor):
    return {"id": _id(), "type": tipo, "x": x, "y": y, "width": w, "height": h, "angle": 0,
            "strokeColor": cor, "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 2,
            "strokeStyle": "solid", "roughness": 1, "opacity": 100, "groupIds": [], "frameId": None,
            "roundness": None, "seed": random.randint(1, 2**31), "version": 1, "versionNonce": random.randint(1, 2**31),
            "isDeleted": False, "boundElements": [], "updated": 1, "link": None, "locked": False}


def _texto(txt, x, y, w, h, tamanho=18, container=None, cor="#1e1e1e"):
    t = _base("text", x, y, w, h, cor)
    linhas = txt.count("\n") + 1
    t.update({"text": txt, "originalText": txt, "fontSize": tamanho, "fontFamily": 2, "textAlign": "center",
              "verticalAlign": "middle", "containerId": container, "lineHeight": 1.25, "autoResize": True,
              "height": linhas * tamanho * 1.25})
    if container is None:
        t["textAlign"] = "left"
    return t


def caixa(txt, x, y, w=210, h=90, cor=AZUL):
    r = _base("rectangle", x, y, w, h, cor)
    r["backgroundColor"] = FUNDO[cor]
    r["roundness"] = {"type": 3}
    t = _texto(txt, x + 10, y + 10, w - 20, h - 20, 17, container=r["id"])
    t["y"] = y + (h - t["height"]) / 2
    r["boundElements"].append({"type": "text", "id": t["id"]})
    ELEMENTOS.extend([r, t])
    return r


def seta(a, b, rotulo=None, lado="h"):
    """Liga a caixa a até a caixa b (horizontal ou vertical), com rótulo opcional."""
    if lado == "h":
        x1, y1 = a["x"] + a["width"], a["y"] + a["height"] / 2
        x2, y2 = b["x"], b["y"] + b["height"] / 2
    else:
        x1, y1 = a["x"] + a["width"] / 2, a["y"] + a["height"]
        x2, y2 = b["x"] + b["width"] / 2, b["y"]
    s = _base("arrow", x1, y1, x2 - x1, y2 - y1, CINZA)
    s.update({"points": [[0, 0], [x2 - x1, y2 - y1]], "lastCommittedPoint": None, "startArrowhead": None,
              "endArrowhead": "arrow", "roundness": {"type": 2}, "elbowed": False,
              "startBinding": {"elementId": a["id"], "focus": 0, "gap": 4},
              "endBinding": {"elementId": b["id"], "focus": 0, "gap": 4}})
    a["boundElements"].append({"type": "arrow", "id": s["id"]})
    b["boundElements"].append({"type": "arrow", "id": s["id"]})
    ELEMENTOS.append(s)
    if rotulo:
        ELEMENTOS.append(_texto(rotulo, (x1 + x2) / 2 + (8 if lado == "v" else -40), (y1 + y2) / 2 - (12 if lado == "h" else 0) - 18,
                                 200, 20, 14, cor=CINZA))
    return s


ELEMENTOS.append(_texto("Bússola Pública · arquitetura", 0, -110, 600, 40, 30))
ELEMENTOS.append(_texto("Dados abertos da Câmara → ETL em Python → Postgres (Supabase + pgvector) → IA → n8n e portal",
                        0, -62, 1100, 24, 16, cor=CINZA))

api = caixa("API de Dados Abertos\nda Câmara", 0, 0, cor=CINZA)
ext = caixa("02 · Extração\npaginação, retry, 5% de\nlimite de falhas", 300, 0)
bruto = caixa("JSON bruto\ndata/raw + raw_api", 600, 0, cor=AMARELO)
trf = caixa("03 · Transformação\ne carga (pandas,\nvalidações, upsert)", 900, 0)
banco = caixa("PostgreSQL · Supabase\nfatos, dimensões,\npgvector, RLS", 1200, 0, w=230, cor=VERDE)

seta(api, ext, "HTTPS")
seta(ext, bruto, "salva antes")
seta(bruto, trf)
seta(trf, banco, "upsert")

ia = caixa("04 · Camada de IA\nembeddings + cosseno,\ndesempate e resumo (LLM)", 1200, 190, w=230, cor=ROXO)
openai = caixa("OpenAI · embeddings\ngpt-4o-mini, gpt-4.1-mini\ne gpt-4o (árbitro)", 1530, 190, cor=CINZA)
seta(banco, ia, "lê e grava tema/resumo", lado="v")
seta(ia, openai, "custo em ia_custos")

actions = caixa("GitHub Actions\npipeline.py executa\n02 → 03 → 04", 600, 190, w=230)
n8n = caixa("n8n Cloud · 06h\ndispara com id,\nacompanha o status", 300, 190, cor=AMARELO)
seta(n8n, actions, "workflow_dispatch")
seta(actions, ext, "roda os notebooks", lado="v")

email = caixa("E-mail\nalerta crítico (diário)\nradar semanal (top 5)", 300, 380, cor=AMARELO)
portal = caixa("Portal · GitHub Pages\nrelatório + dashboard\n(lê só as views dash_*)", 1530, 0, w=230, cor=AZUL)
seta(n8n, email, "fila alertas (enviado_em)", lado="v")
seta(banco, portal, "REST (anon)")

doc = {"type": "excalidraw", "version": 2, "source": "https://excalidraw.com", "elements": ELEMENTOS,
       "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None}, "files": {}}
saida = Path(__file__).resolve().parent.parent / "docs" / "arquitetura.excalidraw"
saida.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok", saida.name, len(ELEMENTOS), "elementos")
