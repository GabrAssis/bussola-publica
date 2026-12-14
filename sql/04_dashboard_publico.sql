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

create or replace view dash_janelas as   -- auxiliar (não é exposta): início de cada janela no horário de Brasília
select j.periodo, (now() at time zone 'America/Sao_Paulo') - make_interval(days => j.periodo) as desde
from (values (30), (90)) as j (periodo);
revoke all on dash_janelas from anon, authenticated;

create view dash_resumo as
select
  j.periodo,
  (select count(*) from proposicoes p where p.data_apresentacao >= j.desde)                         as proposicoes,
  (select count(*) from votacoes v where v.data >= j.desde::date)                                   as votacoes,
  (select count(*) from votos vo join votacoes v using (id_votacao) where v.data >= j.desde::date)  as votos,
  (select count(*) from despesas d where d.tipo_lancamento = 'despesa' and make_date(d.ano, d.mes, 1) >= date_trunc('month', j.desde)) as despesas,
  (select round(sum(valor_liquido)) from despesas d where make_date(d.ano, d.mes, 1) >= date_trunc('month', j.desde)) as gasto_cota,
  (select count(*) from proposicoes p join temas t using (id_tema) where t.critico and p.data_apresentacao >= j.desde) as criticas,
  (select count(*) from proposicoes p where p.resumo_executivo is not null and p.data_apresentacao >= j.desde) as resumos_ia,
  (select round(sum(custo_usd), 4) from ia_custos)                                                  as custo_ia_usd,
  (select min(data_apresentacao)::date from proposicoes p where p.data_apresentacao >= j.desde)     as janela_inicio,
  (select max(data_apresentacao)::date from proposicoes)                                            as janela_fim,
  (select status from pipeline_execucoes order by id desc limit 1)                                  as ultima_execucao_status,
  (select finalizado_em from pipeline_execucoes order by id desc limit 1)                           as ultima_execucao_em
from dash_janelas j;

create view dash_temas as
select j.periodo, t.nome as tema, t.critico, count(*) as qtd,
       sum((p.data_apresentacao >= (now() at time zone 'America/Sao_Paulo') - interval '7 days')::int) as qtd_7d,
       round(avg(p.tema_similaridade), 3) as similaridade_media,
       sum((p.tema_metodo = 'llm_desempate')::int) as desempate_llm
from dash_janelas j
join proposicoes p on p.data_apresentacao >= j.desde
join temas t using (id_tema)
group by 1, 2, 3;

create view dash_tema_semana as
select j.periodo, date_trunc('week', p.data_apresentacao)::date as semana, t.nome as tema, count(*) as qtd
from dash_janelas j
join proposicoes p on p.data_apresentacao >= j.desde
join temas t using (id_tema)
group by 1, 2, 3;

create view dash_top as
select periodo, identificacao, sigla_tipo, data, tema, critico, relevancia, resumo_executivo, ementa, situacao, regime, link
from (
  select j.periodo, p.identificacao, p.sigla_tipo, p.data_apresentacao::date as data, t.nome as tema, t.critico,
         round(p.relevancia) as relevancia, p.resumo_executivo, p.ementa, p.situacao, p.regime,
         'https://www.camara.leg.br/propostas-legislativas/' || p.id_proposicao as link,
         row_number() over (partition by j.periodo order by p.relevancia desc nulls last, p.data_apresentacao desc) as posicao
  from dash_janelas j
  join proposicoes p on p.data_apresentacao >= j.desde
  join temas t using (id_tema)
) r
where posicao <= 30;

create view dash_partidos as
select j.periodo, vo.sigla_partido as partido, count(*) as votos,
       round(100.0 * avg((vo.tipo_voto = 'Sim')::int), 1) as pct_sim,
       round(100.0 * avg((vo.tipo_voto = 'Não')::int), 1) as pct_nao
from dash_janelas j
join votacoes v on v.data >= j.desde::date
join votos vo using (id_votacao)
group by 1, 2 having count(*) >= 100;

create view dash_deputados as
select periodo, nome, partido, uf, url_foto, proposicoes
from (
  select j.periodo, d.nome, d.sigla_partido as partido, d.sigla_uf as uf, d.url_foto,
         count(distinct a.id_proposicao) as proposicoes,
         row_number() over (partition by j.periodo order by count(distinct a.id_proposicao) desc, d.nome) as posicao
  from dash_janelas j
  join proposicoes p on p.data_apresentacao >= j.desde
  join proposicao_autores a using (id_proposicao)
  join deputados d on d.id_deputado = a.id_deputado
  group by 1, 2, 3, 4, 5
) r
where posicao <= 10;

create view dash_despesas as
select j.periodo, d.tipo_despesa, round(sum(d.valor_liquido)) as total, count(*) filter (where d.tipo_lancamento = 'despesa') as documentos
from dash_janelas j
join despesas d on make_date(d.ano, d.mes, 1) >= date_trunc('month', j.desde)
group by 1, 2;

create or replace view dash_execucoes as
select id, iniciado_em, finalizado_em, status,
       extract(epoch from finalizado_em - iniciado_em)::int as segundos,
       (linhas ->> 'proposicoes')::int as proposicoes
from pipeline_execucoes order by id desc limit 15;

create or replace view dash_custos as
select etapa, modelo, sum(itens) as itens, round(sum(custo_usd), 5) as custo_usd
from ia_custos group by 1, 2;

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
                           'dash_deputados','dash_despesas','dash_execucoes','dash_custos']
  loop
    execute format('grant select on %I to anon', v);
    if exists (select 1 from pg_roles where rolname = 'leitor') then
      execute format('grant select on %I to leitor', v);
    end if;
  end loop;
end $$;
