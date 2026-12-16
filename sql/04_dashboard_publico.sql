-- Views AGREGADAS para o dashboard público (docs/index.html via GitHub Pages).
-- Sem security_invoker: executam com o dono (postgres) e por isso leem as tabelas apesar do RLS.
-- Permissões da chave pública (anon), em duas camadas:
--   1) GRANT: no fim deste script, anon e authenticated perdem TODO privilégio nas tabelas e views do schema
--      (inclusive os padrões que o Supabase concede a objetos novos) e recebem SELECT SOMENTE nas views dash_*;
--   2) RLS: ligado em todas as tabelas, sem policy para anon. Mesmo que um GRANT volte por engano, nada é lido.
-- Datas de apresentação são "timestamp sem fuso" no horário de Brasília: comparamos com now() convertido.
-- Nenhuma view expõe custo de chave, e-mail ou dado que não seja público na API da Câmara.

-- Duas janelas no mesmo dashboard: últimos 30 dias e últimos 3 meses (90 dias).
-- Cada view devolve as linhas das DUAS janelas, com a coluna "periodo" (30 ou 90); o portal filtra pelo botão escolhido.
-- drop + create (e não "create or replace") porque a coluna periodo muda a forma das views; as permissões são refeitas no fim.
drop view if exists dash_resumo, dash_temas, dash_tema_semana, dash_top, dash_partidos, dash_deputados, dash_despesas;

drop view if exists dash_janelas cascade;
-- auxiliar (não é exposta): N datas civis no horário de Brasília, hoje incluído. Intervalo [desde, ate): início inclusivo,
-- fim exclusivo (amanhã 00:00). Ex.: em 15/12, a janela de 30 dias vai de 16/11 00:00 até 15/12 23:59:59.
-- Despesas seguem o MÊS DE COMPETÊNCIA da cota: entram os meses que tocam a janela (o painel rotula assim).
create view dash_janelas as
select j.periodo,
       ((now() at time zone 'America/Sao_Paulo')::date - (j.periodo - 1))::timestamp as desde,
       ((now() at time zone 'America/Sao_Paulo')::date + 1)::timestamp as ate
from (values (30), (90)) as j (periodo);
revoke all on dash_janelas from anon, authenticated;

create view dash_resumo as
select
  j.periodo, j.desde::date as desde,
  (select count(*) from proposicoes p where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate)                         as proposicoes,
  (select count(*) from votacoes v where v.data >= j.desde::date and v.data < j.ate::date)                                   as votacoes,
  (select count(*) from votos vo join votacoes v using (id_votacao) where v.data >= j.desde::date and v.data < j.ate::date)  as votos,
  (select count(*) from despesas d where d.tipo_lancamento = 'despesa' and make_date(d.ano, d.mes, 1) >= date_trunc('month', j.desde) and make_date(d.ano, d.mes, 1) < j.ate) as despesas,
  (select round(sum(valor_liquido)) from despesas d where make_date(d.ano, d.mes, 1) >= date_trunc('month', j.desde) and make_date(d.ano, d.mes, 1) < j.ate) as gasto_cota,
  (select count(*) from proposicoes p join temas t using (id_tema) where t.critico and p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate) as criticas,
  (select count(*) from proposicoes p    -- só resumo PUBLICADO: passou na checagem de fidelidade e foi escrito para a ementa/situação/regime/tema atuais
     where p.resumo_executivo is not null and p.resumo_verificado
       and p.resumo_hash = md5(p.ementa || '|' || coalesce(p.situacao, '') || '|' || coalesce(p.regime, '') || '|' || p.id_tema)
       and p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate) as resumos_ia,
  (select round(sum(custo_usd), 4) from ia_custos)                                                  as custo_ia_usd,
  (select min(data_apresentacao)::date from proposicoes p where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate)     as janela_inicio,
  (select max(data_apresentacao)::date from proposicoes)                                            as janela_fim,
  (select status from pipeline_execucoes order by id desc limit 1)                                  as ultima_execucao_status,
  (select finalizado_em from pipeline_execucoes order by id desc limit 1)                           as ultima_execucao_em
from dash_janelas j;

create view dash_temas as
select j.periodo, t.nome as tema, t.critico, count(*) as qtd,
       sum((p.data_apresentacao >= (now() at time zone 'America/Sao_Paulo')::date - 7 and p.data_apresentacao < (now() at time zone 'America/Sao_Paulo')::date)::int) as qtd_7d,
       round(avg(p.tema_similaridade), 3) as similaridade_media,
       sum((p.tema_metodo like 'llm%')::int) as desempate_llm
from dash_janelas j
join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
join temas t using (id_tema)
group by 1, 2, 3;

create view dash_tema_semana as
select j.periodo, date_trunc('week', p.data_apresentacao)::date as semana, t.nome as tema, count(*) as qtd
from dash_janelas j
join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
join temas t using (id_tema)
group by 1, 2, 3;

create view dash_top as
select periodo, identificacao, sigla_tipo, data, tema, critico, relevancia, resumo_executivo, ementa, situacao, regime, link
from (
  select j.periodo, p.identificacao, p.sigla_tipo, p.data_apresentacao::date as data, t.nome as tema, t.critico,
         round(p.relevancia) as relevancia,
         case when p.resumo_hash = md5(p.ementa || '|' || coalesce(p.situacao, '') || '|' || coalesce(p.regime, '') || '|' || p.id_tema) and p.resumo_verificado then p.resumo_executivo end as resumo_executivo,   -- resumo desatualizado não aparece
         p.ementa, p.situacao, p.regime,
         'https://www.camara.leg.br/propostas-legislativas/' || p.id_proposicao as link,
         row_number() over (partition by j.periodo order by p.relevancia desc nulls last, p.data_apresentacao desc) as posicao
  from dash_janelas j
  join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
  join temas t using (id_tema)
  where coalesce(p.situacao, '') !~* '^(transformad|arquivad|retirad|prejudic|vetad|tramita[^ ]* finalizada)'   -- encerrada ou já norma não exige ação
) r
where posicao <= 30;

create view dash_partidos as
select j.periodo, vo.sigla_partido as partido, count(*) as votos,
       round(100.0 * avg((vo.tipo_voto = 'Sim')::int), 1) as pct_sim,
       round(100.0 * avg((vo.tipo_voto = 'Não')::int), 1) as pct_nao
from dash_janelas j
join votacoes v on v.data >= j.desde::date and v.data < j.ate::date
join votos vo using (id_votacao)
group by 1, 2 having count(*) >= 100;

create view dash_deputados as
select periodo, nome, partido, uf, url_foto, proposicoes
from (
  select j.periodo, d.nome, d.sigla_partido as partido, d.sigla_uf as uf, d.url_foto,
         count(distinct a.id_proposicao) as proposicoes,
         row_number() over (partition by j.periodo order by count(distinct a.id_proposicao) desc, d.nome) as posicao
  from dash_janelas j
  join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
  join proposicao_autores a using (id_proposicao)
  join deputados d on d.id_deputado = a.id_deputado
  group by 1, 2, 3, 4, 5
) r
where posicao <= 10;

create view dash_despesas as
select j.periodo, d.tipo_despesa, round(sum(d.valor_liquido)) as total, count(*) filter (where d.tipo_lancamento = 'despesa') as documentos
from dash_janelas j
join despesas d on make_date(d.ano, d.mes, 1) >= date_trunc('month', j.desde) and make_date(d.ano, d.mes, 1) < j.ate
group by 1, 2;

create or replace view dash_execucoes as
select id, iniciado_em, finalizado_em, status,
       extract(epoch from finalizado_em - iniciado_em)::int as segundos,
       (linhas ->> 'proposicoes')::int as proposicoes,
       -- automática = cron ou id gerado pelo n8n; testes disparados à mão pelo mesmo caminho contam como manual
       case when (origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%')) then origem else 'manual' end as origem,
       coalesce((linhas ->> 'falhas_api')::int, 0) as falhas_api   -- > 0: sucesso parcial, refeito pela próxima automática
from pipeline_execucoes order by id desc limit 15;

create or replace view dash_custos as
select etapa, modelo, sum(itens) as itens, round(sum(custo_usd), 5) as custo_usd
from ia_custos group by 1, 2;

-- ───────────── Indicadores de negócio (cada um responde a uma dor do caso) ─────────────
drop view if exists dash_indicadores, dash_urgentes, dash_funil, dash_autores_criticos, dash_origem, dash_coesao, dash_revisar;

-- Etapa de tramitação a partir da "situação" da Câmara (texto livre → 6 etapas legíveis)
create or replace view dash_etapa as   -- auxiliar (não é exposta)
select p.id_proposicao,
       case
         -- sem situação informada (comum em MPV), quem diz a etapa é o órgão: na MESA aguarda despacho; fora dela já foi distribuída
         -- (a MPV em 'PLEN' só teve o prazo prorrogado: não dá para dizer que está pronta para votar)
         when p.situacao is null and p.orgao_atual <> 'MESA' then 2
         when p.situacao is null or p.situacao ilike 'Ag. Análise%' or p.situacao ilike 'Aguardando Despacho%' or p.situacao ilike 'Aguardando Encaminhamento%'
              or p.situacao ilike 'Aguardando Autoriza%' or p.situacao ilike 'Aguardando Chancela%' then 1
         when p.situacao ilike 'Pronta para Pauta%' or p.situacao ilike 'Aguardando Delibera%' then 3
         when p.situacao ilike 'Aprovada pela Câmara%' or p.situacao ilike 'Aguardando Aprecia%Senado%' or p.situacao ilike 'Aguardando Autógrafos%'
              or p.situacao ilike 'Transformad%' or p.situacao ilike 'Aguardando Envio%' or p.situacao ilike 'Aguardando Sanção%' then 4
         when p.situacao ilike 'Prejudicialidade%' or p.situacao ilike 'Retirad%' or p.situacao ilike 'Arquivad%' then 5
         when p.situacao ilike 'Tramitação Finalizada%' then 6      -- a Câmara não informa o desfecho: não dá para dizer que foi aprovada
         else 2
       end as ordem
from proposicoes p;
revoke all on dash_etapa from anon, authenticated;

-- Dor "em que pé está?": funil de tramitação (todas × temas críticos)
create view dash_funil as
select j.periodo, e.ordem,
       (array['Protocolo e despacho','Nas comissões','Pronta para votar','Aprovada pela Câmara','Encerrada sem aprovação','Finalizada, resultado não informado'])[e.ordem] as etapa,
       count(*) as todas,
       count(*) filter (where t.critico) as criticas
from dash_janelas j
join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
join dash_etapa e using (id_proposicao)
left join temas t using (id_tema)
group by 1, 2, 3;

-- Dor "o que pode ser votado rápido?": tema crítico em regime de urgência ou prioridade e ainda em tramitação na Câmara
create view dash_urgentes as
select j.periodo, p.identificacao, t.nome as tema, p.regime, p.situacao, p.data_apresentacao::date as data,
       round(p.relevancia) as relevancia,
       'https://www.camara.leg.br/propostas-legislativas/' || p.id_proposicao as link
from dash_janelas j
join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
join temas t using (id_tema)
join dash_etapa e using (id_proposicao)
where t.critico and e.ordem < 4 and (p.regime ilike '%urg%' or p.regime ilike '%priorid%');

-- Dor "com quem conversar?": quem propõe em cada tema crítico (top 3 deputados por tema)
create view dash_autores_criticos as
select periodo, tema, nome, partido, uf, url_foto, qtd
from (
  select j.periodo, t.nome as tema, d.nome, d.sigla_partido as partido, d.sigla_uf as uf, d.url_foto,
         count(distinct p.id_proposicao) as qtd,
         row_number() over (partition by j.periodo, t.nome order by count(distinct p.id_proposicao) desc, d.nome) as posicao
  from dash_janelas j
  join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
  join temas t on t.id_tema = p.id_tema and t.critico
  join proposicao_autores a on a.id_proposicao = p.id_proposicao and a.proponente
  join deputados d on d.id_deputado = a.id_deputado
  group by 1, 2, 3, 4, 5, 6
) r
where posicao <= 3;

-- ...e de onde vêm as proposições (Legislativo × Executivo × comissões)
create view dash_origem as
select j.periodo,
       case when a.tipo_autor ilike 'Deputad%' then 'Deputados'
            when a.tipo_autor ilike '%Executivo%' then 'Poder Executivo'
            when a.tipo_autor ilike '%COMISS%' then 'Comissões'
            else 'Outros órgãos' end as origem,
       count(distinct p.id_proposicao) as qtd
from dash_janelas j
join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
join proposicao_autores a on a.id_proposicao = p.id_proposicao and a.ordem = 1
group by 1, 2;

-- Dor "dá para prever o voto?": coesão = % dos votos do partido iguais ao voto majoritário do próprio partido
create view dash_coesao as
with por_votacao as (
  select v.id_votacao, v.data, vo.sigla_partido, vo.tipo_voto, count(*) as n
  from votacoes v join votos vo using (id_votacao)
  where vo.tipo_voto in ('Sim', 'Não') and vo.sigla_partido is not null
  group by 1, 2, 3, 4
), maioria as (
  select id_votacao, data, sigla_partido, sum(n) as total, max(n) as alinhados
  from por_votacao group by 1, 2, 3
)
select j.periodo, m.sigla_partido as partido, count(*) as votacoes, sum(m.total) as votos,
       round(100.0 * sum(m.alinhados) / sum(m.total), 1) as coesao
from dash_janelas j
join maioria m on m.data >= j.desde::date and m.data < j.ate::date
group by 1, 2
having sum(m.total) >= 100;

-- Dor "posso confiar na IA?": fila de revisão humana (menor margem entre o 1º e o 2º tema)
create view dash_revisar as
select periodo, identificacao, tema, margem, metodo, link
from (
  select j.periodo, p.identificacao, t.nome as tema, p.tema_margem as margem, p.tema_metodo as metodo,
         'https://www.camara.leg.br/propostas-legislativas/' || p.id_proposicao as link,
         row_number() over (partition by j.periodo order by p.tema_margem nulls last, p.relevancia desc) as posicao
  from dash_janelas j
  join proposicoes p on p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
  join temas t using (id_tema)
  where t.critico
) r
where posicao <= 8;

-- Indicadores-síntese por período: velocidade, escala, custo, confiança da IA e saúde da automação
create view dash_indicadores as
select
  j.periodo,
  -- velocidade (dor: "o alerta chega pelo jornal de segunda"): horas da apresentação na Câmara até a entrada no banco.
  -- População: proposições cuja 1ª carga (id_execucao_criacao) foi uma execução AUTOMÁTICA de janela curta (até 4 datas
  -- civis) no horário normal, de manhã. Cargas em horário de verificação e testes manuais ficam fora: rodados logo depois da apresentação, dariam uma demora menor que a real. Cargas históricas e automáticas ampliadas por lacuna ficam fora: nelas a "demora" é a idade do dado.
  (select round(percentile_cont(0.5) within group (order by
          extract(epoch from p.criado_em - (p.data_apresentacao at time zone 'America/Sao_Paulo')) / 3600)::numeric, 1)
     from proposicoes p join pipeline_execucoes e on e.id = p.id_execucao_criacao
    where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
      and e.janela_fim - e.janela_inicio <= 3 and (e.origem = 'agendado' or (e.origem = 'n8n' and e.disparo like 'n8n-%'))
      and extract(hour from e.iniciado_em at time zone 'America/Sao_Paulo') between 5 and 11
      and p.criado_em >= (p.data_apresentacao at time zone 'America/Sao_Paulo')) as latencia_mediana_h,
  (select count(*)
     from proposicoes p join pipeline_execucoes e on e.id = p.id_execucao_criacao
    where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate
      and e.janela_fim - e.janela_inicio <= 3 and (e.origem = 'agendado' or (e.origem = 'n8n' and e.disparo like 'n8n-%'))
      and extract(hour from e.iniciado_em at time zone 'America/Sao_Paulo') between 5 and 11
      and p.criado_em >= (p.data_apresentacao at time zone 'America/Sao_Paulo')) as latencia_amostra,
  -- enquanto a amostra medida é pequena, o cartão mostra uma ESTIMATIVA: do horário real de cada apresentação até a próxima
  -- carga das 6h, mais 10 min de execução. Supõe carga todo dia e API sem atraso. Apresentação sem hora (00:00) fica fora
  (select round(percentile_cont(0.5) within group (order by
          extract(epoch from date_trunc('day', p.data_apresentacao - interval '6 hours') + interval '1 day 6 hours 10 minutes' - p.data_apresentacao) / 3600)::numeric, 1)
     from proposicoes p
    where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate and p.data_apresentacao::time <> '00:00') as espera_estimada_h,
  (select count(*) from proposicoes p
    where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate and p.data_apresentacao::time <> '00:00') as espera_amostra,
  -- escala (dor: "cada cliente novo exige mais horas de analista"): ESTIMATIVA com a premissa de 6 min de leitura
  -- por proposição; não é tempo medido
  (select count(*) from proposicoes p where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate and p.id_tema is not null) as triadas,
  6 as minutos_por_leitura,
  (select round(count(*) * 6 / 60.0) from proposicoes p where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate and p.id_tema is not null) as horas_poupadas,
  (select round(sum(custo_usd), 4) from ia_custos) as custo_ia_total_usd,
  (select round(sum(custo_usd) / nullif((select count(*) from proposicoes where id_tema is not null), 0), 6) from ia_custos) as custo_por_proposicao_usd,
  -- classificação da IA (dor: "posso confiar na classificação?")
  (select round(100.0 * avg((p.tema_metodo <> 'embedding')::int), 1) from proposicoes p where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate) as pct_desempate_llm,
  (select round(avg(p.tema_margem), 3) from proposicoes p where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate) as margem_media,
  (select count(*) from proposicoes p where p.data_apresentacao >= j.desde and p.data_apresentacao < j.ate and p.tema_margem < 0.03) as margem_baixa,
  -- saúde da automação (dor: "não chegou alerta porque não houve nada ou porque quebrou?")
  -- conta só as execuções automáticas: cron de segurança ou disparo com o id que o n8n gera (n8n-...).
  -- Testes manuais, inclusive os disparados à mão pelo caminho do Actions, ficam fora
  (select count(*) from pipeline_execucoes where (origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%')) and status <> 'rodando' and iniciado_em >= (j.desde at time zone 'America/Sao_Paulo')) as execucoes,
  -- sucesso = carga COMPLETA (nenhuma chamada da API falhou); carga parcial (sucesso com falhas_api > 0) é contada à parte
  (select round(100.0 * avg((status = 'sucesso' and coalesce((linhas ->> 'falhas_api')::int, -1) = 0)::int), 1) from pipeline_execucoes where (origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%')) and status <> 'rodando' and iniciado_em >= (j.desde at time zone 'America/Sao_Paulo')) as pct_sucesso,
  (select round(avg(extract(epoch from finalizado_em - iniciado_em))) from pipeline_execucoes
    where (origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%')) and iniciado_em >= (j.desde at time zone 'America/Sao_Paulo') and status = 'sucesso') as duracao_media_s,
  (select round(extract(epoch from now() - max(finalizado_em)) / 3600, 1) from pipeline_execucoes where status = 'sucesso') as horas_desde_ultima_carga,
  (select count(*) from pipeline_execucoes where not (origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%')) and iniciado_em >= (j.desde at time zone 'America/Sao_Paulo')) as execucoes_manuais,
  (select count(*) from pipeline_execucoes where (origem = 'agendado' or (origem = 'n8n' and disparo like 'n8n-%')) and iniciado_em >= (j.desde at time zone 'America/Sao_Paulo')
     and status = 'sucesso' and coalesce((linhas ->> 'falhas_api')::int, 0) > 0) as execucoes_parciais
from dash_janelas j;

-- Camada 1: fecha tudo para anon/authenticated (tabelas, views vw_* e objetos criados no futuro)
revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;

-- ...e abre só a leitura das views agregadas do dashboard
do $$
declare v text;
begin
  foreach v in array array['dash_resumo','dash_temas','dash_tema_semana','dash_top','dash_partidos',
                           'dash_deputados','dash_despesas','dash_execucoes','dash_custos',
                           'dash_indicadores','dash_urgentes','dash_funil','dash_autores_criticos','dash_origem',
                           'dash_coesao','dash_revisar']
  loop
    execute format('grant select on %I to anon', v);
    if exists (select 1 from pg_roles where rolname = 'leitor') then
      execute format('grant select on %I to leitor', v);
    end if;
  end loop;
end $$;
