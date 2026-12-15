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
  -- A senha do leitor é publicada no README de propósito (acesso para avaliação). Ela é tratada como pública:
  -- se houver abuso, troca-se com ALTER ROLE leitor PASSWORD '...' e atualiza-se o README.

  grant usage on schema public to leitor;
  grant select on all tables in schema public to leitor;

  -- RLS está ligado em todas as tabelas (bloqueia a API pública do Supabase).
  -- Para o leitor, liberamos SOMENTE leitura via policy específica.
  foreach t in array array['partidos','deputados','temas','proposicoes','proposicao_embeddings',
    'proposicao_autores','votacoes','votos','despesas','pipeline_execucoes','dq_rejeicoes','ia_custos','raw_api','alertas']
  loop
    execute format('drop policy if exists leitor_select on %I', t);
    execute format('create policy leitor_select on %I for select to leitor using (true)', t);
  end loop;
end $$;

-- Limite imposto DE FORA da sessão: o leitor pode mudar o próprio statement_timeout (qualquer usuário Postgres pode),
-- então um job do pg_cron, rodando como dono do banco, cancela a cada minuto consulta do leitor com mais de 30 s
-- e encerra sessão dele parada há mais de 10 min. Assim a senha pública não consegue prender as 3 conexões.
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'leitor') then
    return;
  end if;
  create extension if not exists pg_cron;
  perform cron.unschedule(jobid) from cron.job where jobname = 'limita_leitor';
  perform cron.schedule('limita_leitor', '* * * * *', $job$
    select pg_cancel_backend(pid) from pg_stat_activity
     where usename = 'leitor' and state = 'active' and now() - query_start > interval '30 seconds';
    select pg_terminate_backend(pid) from pg_stat_activity
     where usename = 'leitor' and state <> 'active' and now() - state_change > interval '10 minutes';
  $job$);
exception when others then
  raise notice 'pg_cron indisponível (%): os limites do leitor ficam só nas configurações do role', sqlerrm;
end $$;
