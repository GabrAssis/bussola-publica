"""Gera os workflows do n8n (importáveis) para a Bússola Pública."""
import json
import sys
import uuid
from pathlib import Path

DEST = Path(sys.argv[1])
DEST.mkdir(parents=True, exist_ok=True)
REPO = "GabrAssis/bussola-publica"


def node(name, type_, pos, params, version=1, creds=None):
    n = {"parameters": params, "id": str(uuid.uuid4()), "name": name, "type": type_, "typeVersion": version,
         "position": pos}
    if creds:
        n["credentials"] = creds
    return n


def liga(*pares):
    con = {}
    for a, b in pares:
        con.setdefault(a, {"main": [[]]})["main"][0].append({"node": b, "type": "main", "index": 0})
    return con


PG = {"postgres": {"id": "SUBSTITUIR", "name": "Supabase Bússola"}}
GMAIL = {"gmailOAuth2": {"id": "SUBSTITUIR", "name": "Gmail"}}
GH = {"httpHeaderAuth": {"id": "SUBSTITUIR", "name": "GitHub token (Actions)"}}

CSS = ("font-family:Arial,sans-serif;max-width:680px;margin:auto;color:#1a202c")

# ── 1. Pipeline diário 06h + alerta de tema crítico ──────────────────────────
SQL_ALERTA = """select p.identificacao, t.nome as tema, round(p.relevancia) as relevancia,
       coalesce(p.resumo_executivo, p.ementa) as texto, p.situacao,
       'https://www.camara.leg.br/propostas-legislativas/' || p.id_proposicao as link
from proposicoes p join temas t using (id_tema)
where t.critico
  and p.criado_em >= now() - interval '20 hours'   -- entrou no banco nesta execução: cada proposição é avisada uma vez só
  and p.data_apresentacao >= (now() at time zone 'America/Sao_Paulo') - interval '3 days'
order by p.relevancia desc limit 15;"""

JS_ALERTA = r"""// Monta o HTML do alerta com as proposições de tema crítico que entraram desde ontem
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));   // texto da API nunca vira HTML
const itens = $input.all().map(i => i.json).filter(r => r.identificacao);
if (itens.length === 0) return [];           // nada crítico hoje → não envia e-mail
const linhas = itens.map(r => `
  <tr><td style="padding:12px;border-bottom:1px solid #e2e8f0">
    <div style="font-size:12px;color:#c53030;font-weight:bold">${esc(r.tema.toUpperCase())} · relevância ${r.relevancia}</div>
    <div style="font-size:16px;font-weight:bold;margin:4px 0"><a href="${esc(r.link)}">${esc(r.identificacao)}</a></div>
    <div style="white-space:pre-line;font-size:14px">${esc(r.texto)}</div>
    <div style="font-size:12px;color:#718096;margin-top:4px">Situação: ${esc(r.situacao || 'não informada')}</div>
  </td></tr>`).join('');
const html = `<div style="CSS">
  <h2 style="margin-bottom:0">🧭 Bússola Pública — Alerta de tema crítico</h2>
  <p style="color:#718096;margin-top:4px">${itens.length} proposição(ões) nova(s) em temas críticos, classificadas e resumidas por IA.</p>
  <table style="width:100%;border-collapse:collapse">${linhas}</table>
  <p style="font-size:12px;color:#a0aec0">Gerado automaticamente pelo pipeline das 06h · fonte: API de Dados Abertos da Câmara</p></div>`;
return [{ json: { assunto: `🚨 ${itens.length} proposição(ões) em tema crítico — ${new Date().toLocaleDateString('pt-BR')}`, html } }];""".replace("CSS", CSS)

# Status da execução DISPARADA AGORA (começou nos últimos 30 min). Sem execução recente → 'nao_iniciada',
# para nunca aprovar o alerta olhando a execução de ontem.
SQL_STATUS = """select coalesce((select status from pipeline_execucoes
                 where iniciado_em >= now() - interval '30 minutes' order by id desc limit 1),
                'nao_iniciada') as status;"""

n_cron = node("Todo dia 06:00", "n8n-nodes-base.scheduleTrigger", [0, 300],
              {"rule": {"interval": [{"field": "days", "triggerAtHour": 6}]}}, 1.2)
n_dispara = node("Dispara pipeline (GitHub Actions)", "n8n-nodes-base.httpRequest", [240, 300], {
    "method": "POST",
    "url": f"https://api.github.com/repos/{REPO}/actions/workflows/pipeline.yml/dispatches",
    "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
    "sendHeaders": True,
    "headerParameters": {"parameters": [{"name": "Accept", "value": "application/vnd.github+json"}]},
    "sendBody": True, "specifyBody": "json",
    "jsonBody": '{"ref": "main", "inputs": {"dias": "3"}}',
    "options": {}}, 4.2, GH)
n_espera = node("Espera o pipeline (5 min)", "n8n-nodes-base.wait", [480, 300], {"amount": 5, "unit": "minutes"}, 1.1)
n_status = node("Última execução do pipeline", "n8n-nodes-base.postgres", [720, 300], {
    "operation": "executeQuery",
    "query": SQL_STATUS,
    "options": {}}, 2.5, PG)
n_ok = node("Pipeline OK?", "n8n-nodes-base.if", [960, 300], {
    "conditions": {"options": {"caseSensitive": True, "typeValidation": "loose"},
                   "conditions": [{"leftValue": "={{ $json.status }}", "rightValue": "sucesso",
                                   "operator": {"type": "string", "operation": "equals"}}],
                   "combinator": "and"}, "options": {}}, 2.2)
n_busca = node("Busca proposições críticas", "n8n-nodes-base.postgres", [1200, 200],
               {"operation": "executeQuery", "query": SQL_ALERTA, "options": {}}, 2.5, PG)
n_monta = node("Monta e-mail de alerta", "n8n-nodes-base.code", [1440, 200], {"jsCode": JS_ALERTA}, 2)
n_mail = node("Envia alerta", "n8n-nodes-base.gmail", [1680, 200], {
    "sendTo": "SEU_EMAIL@exemplo.com", "subject": "={{ $json.assunto }}",
    "message": "={{ $json.html }}", "options": {"appendAttribution": False}}, 2.1, GMAIL)
n_falha = node("Avisa falha do pipeline", "n8n-nodes-base.gmail", [1200, 420], {
    "sendTo": "SEU_EMAIL@exemplo.com",
    "subject": "⚠️ Bússola Pública — pipeline das 06h não terminou com sucesso",
    "message": "=Status: {{ $json.status }}<br>Veja os logs em https://github.com/" + REPO + "/actions",
    "options": {"appendAttribution": False}}, 2.1, GMAIL)

con = liga(("Todo dia 06:00", "Dispara pipeline (GitHub Actions)"),
           ("Dispara pipeline (GitHub Actions)", "Espera o pipeline (5 min)"),
           ("Espera o pipeline (5 min)", "Última execução do pipeline"),
           ("Última execução do pipeline", "Pipeline OK?"),
           ("Busca proposições críticas", "Monta e-mail de alerta"),
           ("Monta e-mail de alerta", "Envia alerta"))
con["Pipeline OK?"] = {"main": [[{"node": "Busca proposições críticas", "type": "main", "index": 0}],
                                [{"node": "Avisa falha do pipeline", "type": "main", "index": 0}]]}
wf1 = {"name": "Bússola Pública — Pipeline diário 06h + alerta crítico",
       "nodes": [n_cron, n_dispara, n_espera, n_status, n_ok, n_busca, n_monta, n_mail, n_falha],
       "connections": con, "settings": {"executionOrder": "v1", "timezone": "America/Sao_Paulo"}, "active": False}

# ── 2. E-mail semanal: top 5 da semana ───────────────────────────────────────
SQL_TOP5 = """select identificacao, tema, critico, round(relevancia) as relevancia,
       coalesce(resumo_executivo, ementa) as texto, situacao, link
from vw_top5_email;"""
SQL_KPI = """select t.nome as tema, count(*) as qtd
from proposicoes p join temas t using (id_tema)
where p.data_apresentacao >= (now() at time zone 'America/Sao_Paulo') - interval '7 days'
group by 1 order by 2 desc;"""
JS_SEMANAL = r"""// Junta o top 5 com o volume por tema da semana num e-mail executivo
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));   // texto da API nunca vira HTML
const top = $('Top 5 da semana').all().map(i => i.json);
const kpi = $('Volume por tema').all().map(i => i.json);
const total = kpi.reduce((s, r) => s + Number(r.qtd), 0);
const cards = top.map((r, i) => `
  <tr><td style="padding:14px;border-bottom:1px solid #e2e8f0">
    <div style="font-size:12px;color:${r.critico ? '#c53030' : '#2b6cb0'};font-weight:bold">#${i + 1} · ${esc(r.tema.toUpperCase())} · relevância ${r.relevancia}</div>
    <div style="font-size:16px;font-weight:bold;margin:4px 0"><a href="${esc(r.link)}">${esc(r.identificacao)}</a></div>
    <div style="white-space:pre-line;font-size:14px">${esc(r.texto)}</div>
  </td></tr>`).join('');
const barras = kpi.map(r => `<tr><td style="font-size:13px;padding:2px 8px 2px 0">${esc(r.tema)}</td>
  <td><div style="background:#2b6cb0;height:10px;width:${Math.max(4, 300 * r.qtd / kpi[0].qtd)}px"></div></td>
  <td style="font-size:13px;padding-left:6px">${r.qtd}</td></tr>`).join('');
const html = `<div style="CSS">
  <h2 style="margin-bottom:0">🧭 Bússola Pública — Radar semanal</h2>
  <p style="color:#718096;margin-top:4px">${total} proposições normativas entraram na Câmara nos últimos 7 dias. Estas são as 5 mais relevantes.</p>
  <table style="width:100%;border-collapse:collapse">${cards}</table>
  <h3>Volume por tema (classificação por IA)</h3><table>${barras}</table>
  <p style="font-size:12px;color:#a0aec0">Relevância = tipo da norma + urgência + tema crítico + similaridade com o tema · fonte: API de Dados Abertos da Câmara</p></div>`;
return [{ json: { assunto: `🧭 Radar semanal — ${total} proposições, top 5 da semana`, html } }];""".replace("CSS", CSS)

s_cron = node("Segunda 08:00", "n8n-nodes-base.scheduleTrigger", [0, 300],
              {"rule": {"interval": [{"field": "weeks", "triggerAtDay": [1], "triggerAtHour": 8}]}}, 1.2)
s_top = node("Top 5 da semana", "n8n-nodes-base.postgres", [240, 300],
             {"operation": "executeQuery", "query": SQL_TOP5, "options": {}}, 2.5, PG)
s_kpi = node("Volume por tema", "n8n-nodes-base.postgres", [480, 300],
             {"operation": "executeQuery", "query": SQL_KPI, "options": {}}, 2.5, PG)
s_kpi["executeOnce"] = True
s_monta = node("Monta e-mail semanal", "n8n-nodes-base.code", [720, 300], {"jsCode": JS_SEMANAL}, 2)
s_monta["executeOnce"] = True
s_mail = node("Envia radar semanal", "n8n-nodes-base.gmail", [960, 300], {
    "sendTo": "SEU_EMAIL@exemplo.com", "subject": "={{ $json.assunto }}",
    "message": "={{ $json.html }}", "options": {"appendAttribution": False}}, 2.1, GMAIL)
wf2 = {"name": "Bússola Pública — Radar semanal (top 5 por e-mail)",
       "nodes": [s_cron, s_top, s_kpi, s_monta, s_mail],
       "connections": liga(("Segunda 08:00", "Top 5 da semana"), ("Top 5 da semana", "Volume por tema"),
                           ("Volume por tema", "Monta e-mail semanal"), ("Monta e-mail semanal", "Envia radar semanal")),
       "settings": {"executionOrder": "v1", "timezone": "America/Sao_Paulo"}, "active": False}

for nome, wf in [("01_pipeline_diario_alerta.json", wf1), ("02_radar_semanal_email.json", wf2)]:
    (DEST / nome).write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ok", nome)
