-- Taxonomia de temas: única, versionada e igual para todos (fim do "cada analista chama do que quer").
-- A descrição é o que vira embedding: palavras do vocabulário legislativo melhoram a separação.
insert into temas (nome, descricao, critico) values
 ('Tributário e Fiscal', 'Tributos, impostos, contribuições, reforma tributária, IBS, CBS, ICMS, IPI, imposto de renda, isenção, incentivo fiscal, orçamento público, dívida, crédito tributário, Simples Nacional', true),
 ('Tecnologia e Inovação', 'Inteligência artificial, dados pessoais, LGPD, internet, plataformas digitais, telecomunicações, cibersegurança, startups, ciência, pesquisa e inovação, governo digital, criptoativos', true),
 ('Trabalho e Emprego', 'Relações de trabalho, CLT, jornada, salário mínimo, FGTS, direitos trabalhistas, sindicatos, terceirização, aplicativos de entrega e transporte, desemprego, aprendizagem', true),
 ('Saúde', 'Sistema Único de Saúde, SUS, hospitais, medicamentos, planos de saúde, vacinação, doenças, profissionais de saúde, saúde mental, vigilância sanitária, ANVISA', false),
 ('Educação', 'Escolas, ensino básico e superior, universidades, professores, FUNDEB, merenda escolar, alfabetização, bolsas de estudo, educação profissional', false),
 ('Meio Ambiente e Energia', 'Meio ambiente, clima, desmatamento, licenciamento ambiental, saneamento, recursos hídricos, energia elétrica, petróleo, gás, energias renováveis, mineração', false),
 ('Economia, Finanças e Comércio', 'Sistema financeiro, bancos, crédito, juros, mercado de capitais, comércio exterior, indústria, defesa do consumidor, concorrência, microempresas, agências reguladoras', false),
 ('Agronegócio', 'Agricultura, pecuária, agrotóxicos, defensivos agrícolas, crédito rural, reforma agrária, produtores rurais, pesca, segurança alimentar', false),
 ('Segurança Pública e Justiça', 'Código Penal, crimes, penas, polícia, sistema prisional, armas, violência, processo penal, Poder Judiciário, combate ao crime organizado e à corrupção', false),
 ('Direitos Sociais e Cidadania', 'Direitos humanos, mulheres, crianças e adolescentes, idosos, pessoas com deficiência, assistência social, programas de transferência de renda, igualdade racial, moradia', false),
 ('Infraestrutura e Transporte', 'Rodovias, ferrovias, portos, aeroportos, trânsito, mobilidade urbana, obras públicas, concessões, parcerias público-privadas, habitação, cidades', false),
 ('Administração Pública e Política', 'Servidores públicos, organização do Estado, eleições, partidos políticos, licitações e contratos, transparência, controle e fiscalização, regras do processo legislativo', false),
 ('Relações Exteriores e Acordos', 'Aprova o texto de acordo, tratado, convenção ou protocolo internacional entre a República Federativa do Brasil e outro país ou organismo internacional; cooperação internacional, diplomacia, comércio bilateral, defesa nacional', false),
 ('Radiodifusão (outorgas de rádio e TV)', 'Aprova o ato que outorga, renova ou transfere concessão, permissão ou autorização para explorar serviço de radiodifusão sonora, rádio comunitária, rádio FM ou televisão em município', false),
 ('Homenagens e Datas Comemorativas', 'Concede título de capital nacional a município, institui dia nacional, semana ou data comemorativa, inscreve nome no Livro dos Heróis e Heroínas da Pátria, denomina rodovia, viaduto ou bem público, declara patrono ou patrimônio cultural imaterial', false)
on conflict (nome) do update set descricao = excluded.descricao, critico = excluded.critico,
    -- descrição mudou → o embedding antigo do tema não vale mais: zera, e o notebook 04 gera de novo e reclassifica tudo
    embedding = case when temas.descricao is distinct from excluded.descricao then null else temas.embedding end;

-- Proposições classificadas antes de existir a coluna tema_taxonomia: a última reclassificação completa foi feita
-- com a taxonomia atual, então recebem a versão atual (só linhas legadas, com a coluna vazia).
update proposicoes set tema_taxonomia = (select md5(string_agg(nome || ':' || descricao || ':' || critico::text || ':' || coalesce(embedding_modelo, ''), '|' order by id_tema)) from temas)
where id_tema is not null and tema_taxonomia is null;
-- migração: a versão passou a incluir o modelo dos vetores dos temas; quem estava na versão anterior (mesmos temas,
-- mesmo modelo) só troca o rótulo, sem reclassificar
update proposicoes set tema_taxonomia = (select md5(string_agg(nome || ':' || descricao || ':' || critico::text || ':' || coalesce(embedding_modelo, ''), '|' order by id_tema)) from temas)
where tema_taxonomia = (select md5(string_agg(nome || ':' || descricao || ':' || critico::text, '|' order by id_tema)) from temas);

-- ───────────── Views de negócio (o "relatório de R$ 15 mil", agora uma query) ─────────────

-- Proposições da semana, já com tema e resumo da IA, ordenadas por relevância
create or replace view vw_proposicoes_semana with (security_invoker = true) as
select p.identificacao, p.data_apresentacao::date as data, t.nome as tema, t.critico,
       p.tema_similaridade, p.relevancia, p.ementa,
       -- resumo só se ainda vale: se situação, regime, ementa ou tema mudaram depois dele, sai nulo até ser refeito
       case when p.resumo_hash = md5(p.ementa || '|' || coalesce(p.situacao, '') || '|' || coalesce(p.regime, '') || '|' || p.id_tema) and p.resumo_verificado then p.resumo_executivo end as resumo_executivo,
       p.situacao, p.regime,
       'https://www.camara.leg.br/propostas-legislativas/' || p.id_proposicao as link
from proposicoes p
left join temas t on t.id_tema = p.id_tema
-- 7 dias FECHADOS, até ontem, no horário de Brasília (coluna sem fuso). Na segunda-feira, é a semana de segunda a domingo. Contar o
-- dia de hoje perdia as segundas: a carga das 6h ainda não viu o dia, e o radar seguinte já começava na terça.
where p.data_apresentacao >= (now() at time zone 'America/Sao_Paulo')::date - 7 and p.data_apresentacao < (now() at time zone 'America/Sao_Paulo')::date
order by p.relevancia desc nulls last, p.data_apresentacao desc, p.id_proposicao;   -- desempate estável

-- Indicador: quantas proposições por tema entram por semana
create or replace view vw_kpi_tema_semana with (security_invoker = true) as
select date_trunc('week', p.data_apresentacao)::date as semana, t.nome as tema, count(*) as qtd
from proposicoes p join temas t on t.id_tema = p.id_tema
group by 1, 2;

-- Indicador: presença/participação dos partidos nas votações nominais do Plenário
create or replace view vw_partido_votacoes with (security_invoker = true) as
select v.sigla_partido, count(*) as votos_registrados,
       count(distinct v.id_votacao) as votacoes_participou,
       round(100.0 * avg((v.tipo_voto = 'Sim')::int), 1) as pct_sim
from votos v group by 1;

-- Indicador: deputados mais ativos (autoria + votos + gasto)
create or replace view vw_deputado_atividade with (security_invoker = true) as
select d.id_deputado, d.nome, d.sigla_partido, d.sigla_uf,
       coalesce(a.autorias, 0) as proposicoes_autor,
       coalesce(vt.votos, 0)   as votos_plenario,
       coalesce(dp.gasto, 0)   as gasto_cota
from deputados d
left join (select id_deputado, count(distinct id_proposicao) autorias from proposicao_autores group by 1) a using (id_deputado)
left join (select id_deputado, count(*) votos from votos group by 1) vt using (id_deputado)
left join (select id_deputado, sum(valor_liquido) gasto from despesas group by 1) dp using (id_deputado);

-- Top 5 da semana para o e-mail do n8n
create or replace view vw_top5_email with (security_invoker = true) as
select * from vw_proposicoes_semana
where coalesce(situacao, '') !~* '^(transformad|arquivad|retirad|prejudic|vetad|tramita[^ ]* finalizada)'   -- o radar mostra o que ainda dá para acompanhar
order by relevancia desc nulls last, data desc, link limit 5;
