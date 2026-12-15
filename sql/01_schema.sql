-- Bússola Pública — modelo dimensional simples (estrela)
-- Dimensões: partidos, deputados, temas
-- Fatos: proposicoes, votacoes (+ votos), despesas
-- Ponte: proposicao_autores (N:N proposição × autor)
-- Operação: pipeline_execucoes, dq_rejeicoes, ia_custos

create extension if not exists vector;

-- ───────────── Dimensões ─────────────
create table if not exists partidos (
    id_partido   integer primary key,
    sigla        text not null unique,
    nome         text not null,
    atualizado_em timestamptz not null default now()
);

create table if not exists deputados (
    id_deputado    integer primary key,
    nome           text not null,
    sigla_partido  text,
    id_partido     integer references partidos (id_partido),
    sigla_uf       char(2),
    id_legislatura integer,
    url_foto       text,
    email          text,
    atualizado_em  timestamptz not null default now()
);

create table if not exists temas (
    id_tema    serial primary key,
    nome       text not null unique,
    descricao  text not null,          -- texto que vira embedding (mais rico que o nome)
    critico    boolean not null default false,
    embedding  vector(1536)
);

-- ───────────── Fatos ─────────────
create table if not exists proposicoes (
    id_proposicao     bigint primary key,
    sigla_tipo        text not null,
    numero            integer not null,
    ano               integer not null,
    identificacao     text generated always as (sigla_tipo || ' ' || numero || '/' || ano) stored,
    ementa            text not null,
    data_apresentacao timestamp not null,
    situacao          text,
    orgao_atual       text,
    regime            text,
    apreciacao        text,
    ultimo_despacho   text,
    url_inteiro_teor  text,
    keywords          text,
    -- camada de IA
    id_tema           integer references temas (id_tema),
    tema_similaridade numeric(5,4),
    tema_margem       numeric(5,4),     -- distância para o 2º tema: baixa = classificação ambígua
    tema_metodo       text,             -- 'embedding', 'llm_confirmacao', 'llm_gemea', 'llm_desempate', 'regra_fixa' ou 'desempate_invalido'
    resumo_executivo  text,
    relevancia        numeric(6,2),
    atualizado_em     timestamptz not null default now()
);
create index if not exists ix_prop_data on proposicoes (data_apresentacao);
-- criado_em: quando a proposição ENTROU no banco (o upsert não mexe nela, ao contrário de atualizado_em).
-- É o que o alerta do n8n usa, para cada proposição crítica ser avisada uma única vez.
alter table proposicoes add column if not exists criado_em timestamptz;
update proposicoes set criado_em = least(atualizado_em, data_apresentacao at time zone 'America/Sao_Paulo')
where criado_em is null;
alter table proposicoes alter column criado_em set default now();
alter table proposicoes alter column criado_em set not null;
create index if not exists ix_prop_tema on proposicoes (id_tema);

create table if not exists proposicao_embeddings (
    id_proposicao bigint primary key references proposicoes (id_proposicao) on delete cascade,
    modelo        text not null,
    embedding     vector(1536) not null,
    gerado_em     timestamptz not null default now()
);

create table if not exists proposicao_autores (
    id_proposicao bigint not null references proposicoes (id_proposicao) on delete cascade,
    ordem         integer not null,
    nome_autor    text not null,
    tipo_autor    text,
    id_deputado   integer references deputados (id_deputado),  -- nulo quando o autor é órgão/Executivo
    proponente    boolean,
    primary key (id_proposicao, ordem, nome_autor)
);
create index if not exists ix_autor_dep on proposicao_autores (id_deputado);

create table if not exists votacoes (
    id_votacao          text primary key,
    data                date not null,
    data_hora_registro  timestamp,
    sigla_orgao         text,
    descricao           text,
    aprovacao           smallint,
    proposicao_objeto   text,
    id_proposicao_objeto bigint,           -- sem FK: muitas vezes é REQ/emenda fora do nosso escopo
    atualizado_em       timestamptz not null default now()
);
create index if not exists ix_vot_data on votacoes (data);

create table if not exists votos (
    id_votacao    text not null references votacoes (id_votacao) on delete cascade,
    id_deputado   integer not null references deputados (id_deputado),
    tipo_voto     text not null,
    sigla_partido text,                     -- partido NA DATA do voto (pode mudar depois)
    data_registro timestamp,
    primary key (id_votacao, id_deputado)
);

create table if not exists despesas (
    id_despesa        text primary key,     -- md5 de deputado + documento + parcela + hash do conteúdo do lançamento (ver 05_comentarios)
    id_deputado       integer not null references deputados (id_deputado),
    ano               integer not null,
    mes               integer not null check (mes between 1 and 12),
    tipo_despesa      text not null,
    data_documento    date,
    valor_documento   numeric(12,2) not null,
    valor_liquido     numeric(12,2) not null,  -- com sinal econômico: despesa positiva, estorno negativo
    valor_glosa       numeric(12,2),
    valor_liquido_api numeric(12,2),        -- valor como veio da API (sinal invertido: despesa = negativo)
    nome_fornecedor   text,
    cnpj_cpf_fornecedor text,
    url_documento     text,
    atualizado_em     timestamptz not null default now()
);
create index if not exists ix_desp_dep on despesas (id_deputado, ano, mes);

-- ───────────── Operação / observabilidade ─────────────
create table if not exists pipeline_execucoes (
    id          bigserial primary key,
    iniciado_em timestamptz not null default now(),
    finalizado_em timestamptz,
    status      text not null default 'rodando',
    janela_inicio date,
    janela_fim  date,
    linhas      jsonb,
    erro        text
);

create table if not exists dq_rejeicoes (
    id          bigserial primary key,
    id_execucao bigint references pipeline_execucoes (id),
    tabela      text not null,
    regra       text not null,
    qtd         integer not null,
    registrado_em timestamptz not null default now()
);

create table if not exists ia_custos (
    id          bigserial primary key,
    id_execucao bigint references pipeline_execucoes (id),
    etapa       text not null,      -- embedding | resumo
    modelo      text not null,
    itens       integer not null,
    tokens_entrada integer not null,
    tokens_saida   integer not null default 0,
    custo_usd   numeric(10,6) not null,
    registrado_em timestamptz not null default now()
);

-- Camada bruta (landing zone): o JSON exatamente como veio da API, gravado ANTES de qualquer tratamento.
-- Uma linha por etapa da extração por dia de carga; reexecutar no mesmo dia substitui (não acumula cópias).
create table if not exists raw_api (
    data_carga    date not null,
    etapa         text not null,           -- partidos, deputados, proposicoes, votos, despesas...
    id_execucao   bigint references pipeline_execucoes (id),
    janela_inicio date not null,
    janela_fim    date,
    registros     integer not null,
    conteudo      jsonb not null,
    gravado_em    timestamptz not null default now(),
    primary key (data_carga, etapa, janela_inicio)
);

-- Supabase expõe o schema public via API REST: RLS ligado e sem policy = nada sai pela chave anon.
do $$
declare t text;
begin
  foreach t in array array['partidos','deputados','temas','proposicoes','proposicao_embeddings',
    'proposicao_autores','votacoes','votos','despesas','pipeline_execucoes','dq_rejeicoes','ia_custos','raw_api']
  loop
    execute format('alter table %I enable row level security', t);
  end loop;
end $$;

-- migrações idempotentes (bancos criados antes da coluna existir)
alter table proposicoes add column if not exists tema_metodo text;
alter table dq_rejeicoes add column if not exists exemplos text;
alter table votacoes add column if not exists id_proposicao_votada bigint;      -- sem FK: a maioria é de anos anteriores, fora do escopo
alter table proposicoes add column if not exists situacao_api text;
alter table proposicoes add column if not exists resumo_modelo text;
alter table proposicoes add column if not exists saida_camara_em date;
alter table proposicoes add column if not exists saida_camara_destino text;
update proposicoes set situacao_api = situacao where situacao_api is null and situacao is not null and saida_camara_em is null;
update votacoes set id_proposicao_votada = substring(id_votacao from '^(\d+)-')::bigint where id_proposicao_votada is null and id_votacao ~ '^\d+-';
-- CPF de fornecedor pessoa física: mascarado (o leitor tem senha pública)
update despesas set cnpj_cpf_fornecedor = '***' || substr(cnpj_cpf_fornecedor, 4, 6) || '**' where cnpj_cpf_fornecedor ~ '^\d{11}$';
update despesas set nome_fornecedor = regexp_replace(nome_fornecedor, '(^|[^0-9])[0-9]{3}\.?([0-9]{3})\.?([0-9]{3})-?[0-9]{2}([^0-9]|$)', '\1***\2\3**\4')
where nome_fornecedor ~ '(^|[^0-9])[0-9]{3}\.?[0-9]{3}\.?[0-9]{3}-?[0-9]{2}([^0-9]|$)';
-- bruto: a janela entra na chave, para a carga diária não substituir o bruto de uma carga longa do mesmo dia
do $$
begin
  if (select count(*) from information_schema.key_column_usage where table_schema = 'public' and table_name = 'raw_api'
        and constraint_name = 'raw_api_pkey') = 2 then
    update raw_api set janela_inicio = data_carga where janela_inicio is null;
    alter table raw_api drop constraint raw_api_pkey;
    alter table raw_api add primary key (data_carga, etapa, janela_inicio);
  end if;
end $$;
-- despesas: estornos (passagens canceladas) entram com valor negativo
alter table despesas add column if not exists tipo_lancamento text not null default 'despesa';
alter table despesas drop constraint if exists despesas_valor_liquido_check;
alter table despesas drop constraint if exists despesas_sinal_check;
alter table despesas add constraint despesas_sinal_check
    check ((tipo_lancamento = 'despesa' and valor_liquido >= 0) or (tipo_lancamento = 'estorno' and valor_liquido <= 0));

-- ───────────── Rastreabilidade das execuções e da IA (achados da auditoria externa) ─────────────
-- Cada disparo do n8n manda um id próprio; o pipeline grava esse id. Assim o n8n acompanha a SUA execução,
-- e não "a última que apareceu". origem: n8n | agendado (cron de segurança do Actions) | manual.
alter table pipeline_execucoes add column if not exists disparo text;
alter table pipeline_execucoes add column if not exists origem text not null default 'manual';
create index if not exists ix_exec_disparo on pipeline_execucoes (disparo);

-- Execução que trouxe a proposição pela primeira vez (base do indicador de velocidade).
alter table proposicoes add column if not exists id_execucao_criacao bigint references pipeline_execucoes (id);
update proposicoes p set id_execucao_criacao = e.id
from pipeline_execucoes e
where p.id_execucao_criacao is null
  and p.criado_em >= e.iniciado_em and p.criado_em <= coalesce(e.finalizado_em, e.iniciado_em + interval '2 hours');

-- Enriquecimentos com a "impressão digital" da entrada: se a entrada mudar, a IA refaz.
alter table proposicao_embeddings add column if not exists hash_entrada text;
update proposicao_embeddings e set hash_entrada = md5(p.ementa || ' ' || coalesce(p.keywords, ''))
from proposicoes p where p.id_proposicao = e.id_proposicao and e.hash_entrada is null;
alter table proposicoes add column if not exists resumo_hash text;
-- o resumo só é publicado depois da checagem de fidelidade (2º chamado do LLM compara resumo e fonte)
alter table proposicoes add column if not exists resumo_verificado boolean not null default false;
update proposicoes set resumo_hash = md5(ementa || '|' || coalesce(situacao, '') || '|' || coalesce(regime, '') || '|' || id_tema)
where resumo_executivo is not null and resumo_hash is null;

-- Fila de alertas: cada proposição crítica entra em UM lote (PK), ligado à execução que a encontrou.
-- O n8n envia os lotes das execuções ainda não enviadas; nada some se um dia falhar, e nada se repete.
create table if not exists alertas (
    id_proposicao bigint primary key references proposicoes (id_proposicao),
    id_execucao   bigint not null references pipeline_execucoes (id),
    criado_em     timestamptz not null default now()
);
create index if not exists ix_alertas_exec on alertas (id_execucao);
-- Entrega registrada NO BANCO (não no n8n): o n8n marca enviado_em só nas proposições que foram no e-mail.
-- Assim, nada se perde se o n8n for reimportado ou perder o estado, e o que já foi enviado não se repete.
alter table alertas add column if not exists enviado_em timestamptz;

-- Versão da taxonomia que classificou cada proposição (md5 de nome, descrição e criticidade de todos os temas).
-- Se a taxonomia muda, a diferença fica no banco até TODAS serem reclassificadas: uma execução que cai no meio
-- da reclassificação não a perde (antes ela era só uma variável em memória).
alter table proposicoes add column if not exists tema_taxonomia text;

-- Modelo que gerou o vetor de cada tema: trocar EMBEDDING_MODEL regenera os temas e reclassifica tudo
alter table temas add column if not exists embedding_modelo text;
update temas set embedding_modelo = 'text-embedding-3-small' where embedding is not null and embedding_modelo is null;   -- vetores atuais
create index if not exists ix_alertas_pendentes on alertas (id_execucao) where enviado_em is null;
alter table alertas enable row level security;
