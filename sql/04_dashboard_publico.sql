-- Views AGREGADAS para o dashboard público (docs/index.html via GitHub Pages).
-- Sem security_invoker: executam com o dono (postgres) e por isso leem as tabelas apesar do RLS.
-- A chave pública (anon) recebe SELECT SOMENTE nestas views; as tabelas continuam fechadas.
-- Nenhuma view expõe custo de chave, e-mail ou dado que não seja público na API da Câmara.

create or replace view dash_resumo as
select
  (select count(*) from proposicoes)                                   as proposicoes,
  (select count(*) from votacoes)                                      as votacoes,
  (select count(*) from votos)                                         as votos,
  (select count(*) from despesas)                                      as despesas,
  (select round(sum(valor_liquido)) from despesas)                     as gasto_cota,
  (select count(*) from proposicoes p join temas t using (id_tema) where t.critico) as criticas,
  (select count(*) from proposicoes where resumo_executivo is not null) as resumos_ia,
  (select round(sum(custo_usd), 4) from ia_custos)                     as custo_ia_usd,
  (select min(data_apresentacao)::date from proposicoes)               as janela_inicio,
  (select max(data_apresentacao)::date from proposicoes)               as janela_fim,
  (select status from pipeline_execucoes order by id desc limit 1)     as ultima_execucao_status,
  (select finalizado_em from pipeline_execucoes order by id desc limit 1) as ultima_execucao_em;

create or replace view dash_temas as
select t.nome as tema, t.critico, count(*) as qtd,
       sum((p.data_apresentacao >= now() - interval '7 days')::int) as qtd_7d,
       round(avg(p.tema_similaridade), 3) as similaridade_media,
       sum((p.tema_metodo = 'llm_desempate')::int) as desempate_llm
from proposicoes p join temas t using (id_tema)
group by 1, 2;

create or replace view dash_tema_semana as
select date_trunc('week', p.data_apresentacao)::date as semana, t.nome as tema, count(*) as qtd
from proposicoes p join temas t using (id_tema)
group by 1, 2;

create or replace view dash_top as
select p.identificacao, p.sigla_tipo, p.data_apresentacao::date as data, t.nome as tema, t.critico,
       round(p.relevancia) as relevancia, p.resumo_executivo, p.ementa, p.situacao, p.regime,
       'https://www.camara.leg.br/propostas-legislativas/' || p.id_proposicao as link
from proposicoes p join temas t using (id_tema)
order by p.relevancia desc nulls last
limit 30;

create or replace view dash_partidos as
select v.sigla_partido as partido, count(*) as votos,
       round(100.0 * avg((v.tipo_voto = 'Sim')::int), 1) as pct_sim,
       round(100.0 * avg((v.tipo_voto = 'Não')::int), 1) as pct_nao
from votos v group by 1 having count(*) >= 100;

create or replace view dash_deputados as
select d.nome, d.sigla_partido as partido, d.sigla_uf as uf, d.url_foto,
       count(distinct a.id_proposicao) as proposicoes
from proposicao_autores a join deputados d using (id_deputado)
group by 1, 2, 3, 4
order by proposicoes desc limit 10;

create or replace view dash_despesas as
select tipo_despesa, round(sum(valor_liquido)) as total, count(*) as documentos
from despesas group by 1;

create or replace view dash_execucoes as
select id, iniciado_em, finalizado_em, status,
       extract(epoch from finalizado_em - iniciado_em)::int as segundos,
       (linhas ->> 'proposicoes')::int as proposicoes
from pipeline_execucoes order by id desc limit 15;

create or replace view dash_custos as
select etapa, modelo, sum(itens) as itens, round(sum(custo_usd), 5) as custo_usd
from ia_custos group by 1, 2;

do $$
declare v text;
begin
  foreach v in array array['dash_resumo','dash_temas','dash_tema_semana','dash_top','dash_partidos',
                           'dash_deputados','dash_despesas','dash_execucoes','dash_custos']
  loop
    execute format('revoke all on %I from anon, authenticated', v);
    execute format('grant select on %I to anon', v);
    if exists (select 1 from pg_roles where rolname = 'leitor') then
      execute format('grant select on %I to leitor', v);
    end if;
  end loop;
end $$;
