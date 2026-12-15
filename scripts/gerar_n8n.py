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


def resistente(n, saida_de_erro=True):
    """Banco ou Gmail instável: tenta 3 vezes, com 5 s de intervalo; persistindo, segue pela saída de erro (2ª saída)."""
    n.update(retryOnFail=True, maxTries=3, waitBetweenTries=5000)
    if saida_de_erro:
        n["onError"] = "continueErrorOutput"
    return n


def liga_erro(con, origem, destino):
    saidas = con[origem]["main"]
    while len(saidas) < 2:
        saidas.append([])
    saidas[1].append({"node": destino, "type": "main", "index": 0})


def liga(*pares):
    con = {}
    for a, b in pares:
        con.setdefault(a, {"main": [[]]})["main"][0].append({"node": b, "type": "main", "index": 0})
    return con


GMAIL = {"gmailOAuth2": {"id": "SUBSTITUIR", "name": "Gmail"}}
PG_N8N = {"postgres": {"id": "SUBSTITUIR", "name": "Supabase Bússola (n8n)"}}   # usuário n8n_bussola (senha secreta), nos dois fluxos
GH = {"httpHeaderAuth": {"id": "SUBSTITUIR", "name": "GitHub token (Actions)"}}

VIG = """case when p.resumo_hash = md5(p.ementa || '|' || coalesce(p.situacao, '') || '|' || coalesce(p.regime, '') || '|' || p.id_tema)
       and p.resumo_verificado then p.resumo_executivo end"""   # resumo desatualizado não vai no e-mail: cai para a ementa

CSS = ("font-family:Arial,sans-serif;max-width:680px;margin:auto;color:#1a202c")

# ── 1. Pipeline diário 06h + alerta de tema crítico ──────────────────────────
# Fluxo: gera um id de disparo → dispara o Actions com esse id → consulta a cada 3 min o status DAQUELA execução
# (no máximo 15 vezes = 45 min, o mesmo limite do job) → se sucesso, envia os lotes de alerta ainda não enviados.
# Qualquer falha (disparo recusado, pipeline com erro, sem resposta em 45 min) cai no e-mail de aviso.

JS_ID = r"""// Um id por disparo: o pipeline grava esse id em pipeline_execucoes.disparo.
// Só o agendamento gera "n8n-..." (conta como carga automática do dia). Execução pelo botão de teste gera
// "n8nteste-...": roda igual, mas não impede o cron de segurança das 6h30 nem conta como a carga diária.
// No n8n, $execution.mode vale 'test' no botão de teste e 'production' no agendamento.
const prefixo = ['test', 'manual'].includes($execution.mode) ? 'n8nteste' : 'n8n';
return [{ json: { disparo: `${prefixo}-${$execution.id}-${Date.now()}` } }];"""

SQL_STATUS = """select coalesce(e.status, 'nao_iniciada') as status, e.id as id_execucao,
       coalesce((e.linhas ->> 'falhas_api')::int, 0) as falhas_api,  -- > 0: carga parcial
       left(split_part(e.erro, chr(10), 1), 300) as causa            -- a 1ª linha do erro diz o que houve
from (select 1) x
left join lateral (select id, status, linhas, erro from pipeline_execucoes where disparo = $1 order by id desc limit 1) e on true;"""

JS_DECIDE = r"""// Decide o próximo passo olhando o status da execução deste disparo
const MAX = 15;                                   // 15 consultas × 3 min = 45 min (timeout do job no Actions)
const entrada = $input.first().json;
// banco fora do ar: a consulta de status cai aqui pela saída de erro e conta como "ainda sem resposta" (tenta de novo em 3 min)
const r = entrada.status ? entrada : { status: 'banco indisponível: ' + (entrada.error?.message ?? entrada.error ?? 'sem detalhe') };
const tentativa = $runIndex + 1;
let decisao = 'esperar';
if (r.status === 'sucesso') decisao = 'ok';
else if (r.status === 'erro') decisao = 'falha';
else if (tentativa >= MAX) decisao = 'falha';
const motivo = decisao === 'falha' && r.status !== 'erro'
  ? `sem resposta depois de ${tentativa * 3} min (status: ${r.status})`
  : r.status === 'erro' ? `a carga terminou com erro: ${r.causa || 'sem detalhe'}` : r.status;
return [{ json: { ...r, tentativa, decisao, status: motivo } }];"""

SQL_ALERTA = """select a.id_proposicao, p.identificacao, t.nome as tema, round(p.relevancia) as relevancia,
       coalesce(""" + VIG + """, p.ementa) as texto, p.situacao,
       'https://www.camara.leg.br/propostas-legislativas/' || p.id_proposicao as link
from alertas a
join proposicoes p using (id_proposicao)
join temas t using (id_tema)
where a.enviado_em is null and t.critico and a.id_execucao <= $1   -- tudo o que ainda não foi entregue, até a execução de hoje
order by p.relevancia desc;"""

JS_ALERTA = r"""// Monta o HTML do alerta com TODAS as proposições críticas dos lotes pendentes
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));   // texto da API nunca vira HTML
const link = v => /^https:\/\/www\.camara\.leg\.br\//.test(String(v)) ? esc(v) : '#';   // só link da Câmara
const itens = $input.all().map(i => i.json).filter(r => r.identificacao);
const falhas = Number($('Decide').last().json.falhas_api || 0);   // carga parcial: algumas chamadas da API falharam
if (itens.length === 0 && falhas === 0) return [];   // nada crítico novo e carga completa → não envia e-mail
const aviso = falhas ? `<p style="background:#fffbea;border:1px solid #f6e05e;padding:8px;font-size:13px">⚠️ Carga parcial: ${falhas} consulta(s) à API da Câmara falharam ou vieram vazias hoje. O que faltou é buscado de novo na próxima execução; esta lista pode estar incompleta.</p>` : '';
const linhas = itens.map(r => `
  <tr><td style="padding:12px;border-bottom:1px solid #e2e8f0">
    <div style="font-size:12px;color:#c53030;font-weight:bold">${esc(String(r.tema).toUpperCase())} · relevância ${esc(r.relevancia)}</div>
    <div style="font-size:16px;font-weight:bold;margin:4px 0"><a href="${link(r.link)}">${esc(r.identificacao)}</a></div>
    <div style="white-space:pre-line;font-size:14px">${esc(r.texto)}</div>
    <div style="font-size:12px;color:#718096;margin-top:4px">Situação: ${esc(r.situacao || 'não informada')}</div>
  </td></tr>`).join('');
const html = `<div style="CSS">
  <h2 style="margin-bottom:0">🧭 Bússola Pública — Alerta de tema crítico</h2>
  <p style="color:#718096;margin-top:4px">${itens.length} proposição(ões) nova(s) em temas críticos, classificadas e resumidas por IA.</p>
  ${aviso}
  <table style="width:100%;border-collapse:collapse">${linhas}</table>
  <p style="font-size:12px;color:#a0aec0">Gerado automaticamente pelo pipeline das 06h · fonte: API de Dados Abertos da Câmara</p></div>`;
const assunto = itens.length ? `🚨 ${itens.length} proposição(ões) em tema crítico` : '⚠️ Carga parcial, sem proposição crítica nova';
return [{ json: { assunto: `${assunto} — ${new Date().toLocaleDateString('pt-BR')}`, html,
                  ids: itens.map(r => String(r.id_proposicao)).join(' ') || '0' } }];   // separador espaço: o n8n quebra parâmetros de consulta na vírgula; '0' = nenhuma, porque ele descarta parâmetro vazio""".replace("CSS", CSS)

SQL_MARCA = """-- E-mail enviado: marca como entregues exatamente as proposições que foram nele
update alertas set enviado_em = now()
where enviado_em is null and id_proposicao = any(string_to_array(nullif($1, ''), ' ')::bigint[])
returning id_proposicao;"""

JS_FALHA_DISPARO = r"""// O GitHub recusou o disparo (token, permissão, indisponibilidade)
return [{ json: { status: 'o GitHub recusou o disparo do pipeline: ' + ($json.message ?? $json.error?.message ?? (typeof $json.error === 'string' ? $json.error : 'erro desconhecido')) } }];"""

n_cron = node("Todo dia 06:00", "n8n-nodes-base.scheduleTrigger", [0, 300],
              {"rule": {"interval": [{"field": "days", "triggerAtHour": 6}]}}, 1.2)
n_id = node("Gera id do disparo", "n8n-nodes-base.code", [200, 300], {"jsCode": JS_ID}, 2)
n_dispara = node("Dispara pipeline (GitHub Actions)", "n8n-nodes-base.httpRequest", [400, 300], {
    "method": "POST",
    "url": f"https://api.github.com/repos/{REPO}/actions/workflows/pipeline.yml/dispatches",
    "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
    "sendHeaders": True,
    "headerParameters": {"parameters": [{"name": "Accept", "value": "application/vnd.github+json"}]},
    "sendBody": True, "specifyBody": "json",
    "jsonBody": '={{ JSON.stringify({ ref: "main", inputs: { dias: "3", disparo: $json.disparo } }) }}',
    "options": {}}, 4.2, GH)
resistente(n_dispara)                                 # 3 tentativas; saída 2 = disparo recusado
n_falha_disp = node("Disparo recusado", "n8n-nodes-base.code", [640, 480], {"jsCode": JS_FALHA_DISPARO}, 2)
n_espera = node("Espera 3 min", "n8n-nodes-base.wait", [640, 300], {"amount": 3, "unit": "minutes"}, 1.1)
n_status = node("Status deste disparo", "n8n-nodes-base.postgres", [840, 300], {
    "operation": "executeQuery", "query": SQL_STATUS,
    "options": {"queryReplacement": "={{ $('Gera id do disparo').first().json.disparo }}"}}, 2.5, PG_N8N)
n_decide = node("Decide", "n8n-nodes-base.code", [1040, 300], {"jsCode": JS_DECIDE}, 2)


def se(nome, pos, valor):
    return node(nome, "n8n-nodes-base.if", pos, {
        "conditions": {"options": {"caseSensitive": True, "typeValidation": "loose"},
                       "conditions": [{"leftValue": "={{ $json.decisao }}", "rightValue": valor,
                                       "operator": {"type": "string", "operation": "equals"}}],
                       "combinator": "and"}, "options": {}}, 2.2)


n_ok = se("Pipeline OK?", [1240, 300], "ok")
n_rodando = se("Ainda rodando?", [1440, 420], "esperar")
n_busca = node("Busca alertas pendentes", "n8n-nodes-base.postgres", [1440, 200], {
    "operation": "executeQuery", "query": SQL_ALERTA,
    "options": {"queryReplacement": "={{ $json.id_execucao }}"}}, 2.5, PG_N8N)
n_busca["alwaysOutputData"] = True
n_monta = node("Monta e-mail de alerta", "n8n-nodes-base.code", [1840, 200], {"jsCode": JS_ALERTA}, 2)
n_mail = node("Envia alerta", "n8n-nodes-base.gmail", [2040, 200], {
    "sendTo": "SEU_EMAIL@exemplo.com", "subject": "={{ $json.assunto }}",
    "message": "={{ $json.html }}", "options": {"appendAttribution": False}}, 2.1, GMAIL)
n_marca = node("Marca alertas como enviados", "n8n-nodes-base.postgres", [2240, 200], {
    "operation": "executeQuery", "query": SQL_MARCA,
    "options": {"queryReplacement": "={{ $('Monta e-mail de alerta').first().json.ids }}"}}, 2.5, PG_N8N)
n_falha = node("Avisa falha do pipeline", "n8n-nodes-base.gmail", [1640, 520], {
    "sendTo": "SEU_EMAIL@exemplo.com",
    "subject": "⚠️ Bússola Pública — a rotina das 06h teve um problema",
    "message": "=Motivo: {{ String($json.message ?? $json.error?.message ?? (typeof $json.error === 'string' ? $json.error : null) ?? $json.status ?? 'erro sem detalhe').replace(/[&<>\"']/g, c => '&#' + c.charCodeAt(0) + ';') }}<br>Alerta que não foi enviado fica na fila e sai no próximo envio com sucesso. Se o problema foi só ao marcar o envio, os mesmos alertas podem chegar de novo amanhã.<br>Logs: https://github.com/" + REPO + "/actions",
    "options": {"appendAttribution": False}}, 2.1, GMAIL)

con = liga(("Todo dia 06:00", "Gera id do disparo"),
           ("Gera id do disparo", "Dispara pipeline (GitHub Actions)"),
           ("Espera 3 min", "Status deste disparo"),
           ("Status deste disparo", "Decide"),
           ("Decide", "Pipeline OK?"),
           ("Busca alertas pendentes", "Monta e-mail de alerta"),
           ("Monta e-mail de alerta", "Envia alerta"),
           ("Envia alerta", "Marca alertas como enviados"),
           ("Disparo recusado", "Avisa falha do pipeline"))
con["Dispara pipeline (GitHub Actions)"] = {"main": [[{"node": "Espera 3 min", "type": "main", "index": 0}],
                                                     [{"node": "Disparo recusado", "type": "main", "index": 0}]]}
con["Pipeline OK?"] = {"main": [[{"node": "Busca alertas pendentes", "type": "main", "index": 0}],
                                [{"node": "Ainda rodando?", "type": "main", "index": 0}]]}
con["Ainda rodando?"] = {"main": [[{"node": "Espera 3 min", "type": "main", "index": 0}],
                                  [{"node": "Avisa falha do pipeline", "type": "main", "index": 0}]]}
for n in (n_status, n_busca, n_mail, n_marca):
    resistente(n)
resistente(n_falha, saida_de_erro=False)
con["Marca alertas como enviados"] = {"main": [[]]}
liga_erro(con, "Status deste disparo", "Decide")
n_monta["onError"] = "continueErrorOutput"            # erro no código do e-mail também avisa; os alertas continuam na fila
for origem in ("Busca alertas pendentes", "Monta e-mail de alerta", "Envia alerta", "Marca alertas como enviados"):
    liga_erro(con, origem, "Avisa falha do pipeline")
wf1 = {"name": "Bússola Pública — Pipeline diário 06h + alerta crítico",
       "nodes": [n_cron, n_id, n_dispara, n_falha_disp, n_espera, n_status, n_decide, n_ok, n_rodando,
                 n_busca, n_monta, n_mail, n_marca, n_falha],
       "connections": con, "settings": {"executionOrder": "v1", "timezone": "America/Sao_Paulo"}, "active": False}

# ── 2. E-mail semanal: top 5 da semana ───────────────────────────────────────
SQL_TOP5 = """select identificacao, tema, critico, round(relevancia) as relevancia,
       coalesce(resumo_executivo, ementa) as texto, situacao, link
from vw_top5_email order by relevancia desc nulls last;"""
# 7 dias fechados até ontem: na segunda, de segunda a domingo. Uma linha sai sempre (left join), com a data da última carga.
# Carga com sucesso e falhas_api > 0 é PARCIAL: conta como carga de hoje, mas o e-mail avisa que pode faltar dado.
SQL_KPI = """with carga as (
  select max(em) as em, max(em) filter (where falhas = 0) as completa
  from (select finalizado_em at time zone 'America/Sao_Paulo' as em, coalesce((linhas->>'falhas_api')::int, 0) as falhas
        from pipeline_execucoes where status = 'sucesso') x),
volume as (
  select t.nome as tema, count(*) as qtd
  from proposicoes p join temas t using (id_tema)
  where p.data_apresentacao >= (now() at time zone 'America/Sao_Paulo')::date - 7 and p.data_apresentacao < (now() at time zone 'America/Sao_Paulo')::date
  group by 1)
select v.tema, v.qtd, to_char(c.em, 'DD/MM "às" HH24:MI') as ultima_carga,
       to_char(c.completa, 'DD/MM "às" HH24:MI') as ultima_completa,
       coalesce(c.em::date = (now() at time zone 'America/Sao_Paulo')::date, false) as carga_de_hoje,
       coalesce(c.completa::date = (now() at time zone 'America/Sao_Paulo')::date, false) as completa_hoje
from carga c left join volume v on true order by v.qtd desc nulls last;"""
JS_SEMANAL = r"""// Junta o top 5 com o volume por tema da semana num e-mail executivo
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));   // texto da API nunca vira HTML
const link = v => /^https:\/\/www\.camara\.leg\.br\//.test(String(v)) ? esc(v) : '#';   // só link da Câmara
// semana sem proposições: as consultas devolvem um item vazio (alwaysOutputData) e o e-mail diz isso, em vez de não sair
const top = $('Top 5 da semana').all().map(i => i.json).filter(r => r.identificacao);
const linhas = $('Volume por tema').all().map(i => i.json);
const kpi = linhas.filter(r => r.tema);
const carga = linhas[0] ?? {};
// a carga das 6h falhou ou veio parcial: o radar sai com o que há, mas diz isso
const alerta = carga.completa_hoje ? '' : carga.carga_de_hoje
  ? `a carga de hoje foi parcial: a API da Câmara não respondeu a tudo, e algum dado pode faltar. Última carga completa: ${esc(carga.ultima_completa ?? 'nenhuma até agora')}.`
  : `a carga de hoje não terminou. Os dados são de ${esc(carga.ultima_carga ?? 'data desconhecida')}.`;
const aviso = alerta && `<p style="background:#fffbeb;border:1px solid #f6e05e;padding:10px;font-size:13px">Atenção: ${alerta}</p>`;
const total = kpi.reduce((s, r) => s + Number(r.qtd), 0);
const cards = top.length ? top.map((r, i) => `
  <tr><td style="padding:14px;border-bottom:1px solid #e2e8f0">
    <div style="font-size:12px;color:${r.critico ? '#c53030' : '#2b6cb0'};font-weight:bold">#${i + 1} · ${esc(String(r.tema ?? 'Sem tema').toUpperCase())} · relevância ${r.relevancia}</div>
    <div style="font-size:16px;font-weight:bold;margin:4px 0"><a href="${link(r.link)}">${esc(r.identificacao)}</a></div>
    <div style="white-space:pre-line;font-size:14px">${esc(r.texto)}</div>
  </td></tr>`).join('') : '<tr><td style="padding:14px">Nenhuma proposição normativa nos últimos 7 dias.</td></tr>';
const barras = kpi.map(r => `<tr><td style="font-size:13px;padding:2px 8px 2px 0">${esc(r.tema)}</td>
  <td><div style="background:#2b6cb0;height:10px;width:${Math.max(4, 300 * r.qtd / Math.max(1, kpi[0].qtd))}px"></div></td>
  <td style="font-size:13px;padding-left:6px">${r.qtd}</td></tr>`).join('');
const html = `<div style="CSS">
  <h2 style="margin-bottom:0">🧭 Bússola Pública — Radar semanal</h2>
  <p style="color:#718096;margin-top:4px">${total} proposições normativas entraram na Câmara nos últimos 7 dias. ${top.length ? 'Estas são as mais relevantes.' : ''}</p>
  ${aviso}<table style="width:100%;border-collapse:collapse">${cards}</table>
  <h3>Volume por tema (classificação por IA)</h3><table>${barras}</table>
  <p style="font-size:12px;color:#a0aec0">Relevância = tipo da norma + urgência + tema crítico + similaridade com o tema · fonte: API de Dados Abertos da Câmara · última carga: ${esc(carga.ultima_carga ?? 'não informada')}</p></div>`;
return [{ json: { assunto: `🧭 Radar semanal — ${total} proposições, top 5 da semana`, html } }];""".replace("CSS", CSS)

s_cron = node("Segunda 08:00", "n8n-nodes-base.scheduleTrigger", [0, 300],
              {"rule": {"interval": [{"field": "weeks", "triggerAtDay": [1], "triggerAtHour": 8}]}}, 1.2)
s_top = node("Top 5 da semana", "n8n-nodes-base.postgres", [240, 300],
             {"operation": "executeQuery", "query": SQL_TOP5, "options": {}}, 2.5, PG_N8N)
s_kpi = node("Volume por tema", "n8n-nodes-base.postgres", [480, 300],
             {"operation": "executeQuery", "query": SQL_KPI, "options": {}}, 2.5, PG_N8N)
s_kpi["executeOnce"] = True
s_top["alwaysOutputData"] = True
s_kpi["alwaysOutputData"] = True
s_monta = node("Monta e-mail semanal", "n8n-nodes-base.code", [720, 300], {"jsCode": JS_SEMANAL}, 2)
s_monta["executeOnce"] = True
s_mail = node("Envia radar semanal", "n8n-nodes-base.gmail", [960, 300], {
    "sendTo": "SEU_EMAIL@exemplo.com", "subject": "={{ $json.assunto }}",
    "message": "={{ $json.html }}", "options": {"appendAttribution": False}}, 2.1, GMAIL)
s_falha = node("Avisa falha do radar", "n8n-nodes-base.gmail", [720, 520], {
    "sendTo": "SEU_EMAIL@exemplo.com", "subject": "⚠️ Bússola Pública — o radar semanal não saiu",
    "message": "=Motivo: {{ String($json.message ?? $json.error?.message ?? (typeof $json.error === 'string' ? $json.error : null) ?? 'erro sem detalhe').replace(/[&<>\"']/g, c => '&#' + c.charCodeAt(0) + ';') }}",
    "options": {"appendAttribution": False}}, 2.1, GMAIL)
con2 = liga(("Segunda 08:00", "Top 5 da semana"), ("Top 5 da semana", "Volume por tema"),
            ("Volume por tema", "Monta e-mail semanal"), ("Monta e-mail semanal", "Envia radar semanal"))
for n in (s_top, s_kpi):
    resistente(n)
    liga_erro(con2, n["name"], "Avisa falha do radar")
s_monta["onError"] = "continueErrorOutput"            # erro no código também avisa, em vez de o radar sumir em silêncio
liga_erro(con2, s_monta["name"], "Avisa falha do radar")
resistente(s_mail, saida_de_erro=False)               # se o próprio Gmail cair, não há outro canal: a execução fica com erro no n8n
resistente(s_falha, saida_de_erro=False)
wf2 = {"name": "Bússola Pública — Radar semanal (top 5 por e-mail)",
       "nodes": [s_cron, s_top, s_kpi, s_monta, s_mail, s_falha],
       "connections": con2,
       "settings": {"executionOrder": "v1", "timezone": "America/Sao_Paulo"}, "active": False}

for nome, wf in [("01_pipeline_diario_alerta.json", wf1), ("02_radar_semanal_email.json", wf2)]:
    (DEST / nome).write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ok", nome)
