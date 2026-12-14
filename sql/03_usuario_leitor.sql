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
  alter role leitor connection limit 5;

  grant usage on schema public to leitor;
  grant select on all tables in schema public to leitor;

  -- RLS está ligado em todas as tabelas (bloqueia a API pública do Supabase).
  -- Para o leitor, liberamos SOMENTE leitura via policy específica.
  foreach t in array array['partidos','deputados','temas','proposicoes','proposicao_embeddings',
    'proposicao_autores','votacoes','votos','despesas','pipeline_execucoes','dq_rejeicoes','ia_custos','raw_api']
  loop
    execute format('drop policy if exists leitor_select on %I', t);
    execute format('create policy leitor_select on %I for select to leitor using (true)', t);
  end loop;
end $$;
