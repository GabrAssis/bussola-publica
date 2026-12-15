-- Usuário somente-leitura para avaliadores/recrutadores consultarem o banco.
-- A senha NÃO fica aqui: é definida por quem executa (ALTER ROLE leitor PASSWORD '...').
-- Este script só roda se o role já existir (criação feita uma vez, fora do pipeline).
do $$
declare t text;
begin
  if not exists (select 1 from pg_roles where rolname = 'leitor') then
    raise notice 'role leitor não existe; pulando permissões';
    return;
  end if;

  -- Proteções: nunca escreve, consulta curta, poucas conexões simultâneas
  alter role leitor set default_transaction_read_only = on;
  alter role leitor set statement_timeout = '15s';
  alter role leitor set idle_in_transaction_session_timeout = '30s';   -- transação esquecida aberta não segura conexão
  alter role leitor set idle_session_timeout = '10min';                -- sessão parada é encerrada
  alter role leitor connection limit 3;
  -- tabela temporária ocupa disco e vinha liberada para todos (PUBLIC); nada do projeto usa
  if has_database_privilege('leitor', current_database(), 'temp') then
    execute format('revoke temporary on database %I from public', current_database());
  end if;
  -- A senha do leitor é publicada no README de propósito (acesso para avaliação). Ela é tratada como pública:
  -- qualquer usuário Postgres pode trocar a PRÓPRIA senha; por isso o pipeline.py regrava a senha publicada e estes
  -- limites a cada execução. Nada do projeto depende do leitor (o n8n usa a role n8n_bussola).

  -- Menor privilégio: o leitor vê o modelo (tabelas do dicionário) e as views; NÃO vê a camada bruta raw_api
  -- (JSON grande, consulta cara e sem valor para quem avalia o modelo). Tabela nova não entra sozinha: precisa estar na lista.
  grant usage on schema public to leitor;
  revoke select on all tables in schema public from leitor;
  foreach t in array array['partidos','deputados','temas','proposicoes','proposicao_embeddings',
    'proposicao_autores','votacoes','votos','despesas','pipeline_execucoes','dq_rejeicoes','ia_custos','alertas']
  loop
    execute format('grant select on %I to leitor', t);
    -- RLS está ligado em todas as tabelas (bloqueia a API pública do Supabase): policy só de leitura para o leitor
    execute format('drop policy if exists leitor_select on %I', t);
    execute format('create policy leitor_select on %I for select to leitor using (true)', t);
  end loop;
  for t in select table_name from information_schema.views where table_schema = 'public' loop
    execute format('grant select on %I to leitor', t);
  end loop;
  drop policy if exists leitor_select on raw_api;
end $$;

-- Limite imposto DE FORA da sessão: o leitor pode mudar o próprio statement_timeout (qualquer usuário Postgres pode),
-- então um job do pg_cron, rodando como dono do banco, cancela a cada minuto consulta do leitor com mais de 30 s
-- e encerra sessão dele parada há mais de 10 min ou com transação aberta há mais de 1 min, mesmo que ela continue recebendo
-- consultas: transação aberta segura as tabelas e faria o pipeline esperar. Conta o início da TRANSAÇÃO, não o da última consulta.
-- Também apaga objeto grande (lo_create, lo_put) criado pelo leitor: essas funções são do Supabase, liberadas para todos, e o
-- dono do projeto não consegue revogá-las. Sem a limpeza, alguém com a senha pública poderia encher o disco do plano gratuito.
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'leitor') then
    return;
  end if;
  create extension if not exists pg_cron;
  execute format('grant leitor to %I with inherit true, set true', current_user);   -- só o dono do objeto pode apagá-lo
  perform cron.unschedule(jobid) from cron.job where jobname = 'limita_leitor';
  perform cron.schedule('limita_leitor', '* * * * *', $job$
    select pg_cancel_backend(pid) from pg_stat_activity
     where usename = 'leitor' and state = 'active' and now() - query_start > interval '30 seconds';
    select pg_terminate_backend(pid) from pg_stat_activity
     where usename = 'leitor' and ((state <> 'active' and now() - state_change > interval '10 minutes')
                                   or now() - xact_start > interval '1 minute');
    select lo_unlink(oid) from pg_largeobject_metadata where lomowner = 'leitor'::regrole;
  $job$);
exception when others then
  raise notice 'pg_cron indisponível (%): os limites do leitor ficam só nas configurações do role', sqlerrm;
end $$;
