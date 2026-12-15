-- Usuário do n8n: lê o necessário para os dois fluxos e só ESCREVE uma coisa: alertas.enviado_em.
-- A senha NÃO fica aqui (é definida fora do pipeline, a partir do .env, por scripts/criar_usuario_n8n.py).
-- Diferente do leitor (senha pública), a senha deste usuário é secreta: ele pode marcar alertas como enviados.
do $$
declare t text;
begin
  if not exists (select 1 from pg_roles where rolname = 'n8n_bussola') then
    raise notice 'role n8n_bussola não existe; pulando permissões';
    return;
  end if;

  alter role n8n_bussola set statement_timeout = '15s';
  alter role n8n_bussola set idle_in_transaction_session_timeout = '30s';
  alter role n8n_bussola connection limit 3;

  grant usage on schema public to n8n_bussola;
  revoke all on all tables in schema public from n8n_bussola;
  grant select on pipeline_execucoes, alertas, proposicoes, temas to n8n_bussola;
  grant select on vw_proposicoes_semana, vw_top5_email to n8n_bussola;   -- radar semanal
  grant update (enviado_em) on alertas to n8n_bussola;            -- a única escrita: marcar o que foi entregue

  foreach t in array array['pipeline_execucoes', 'alertas', 'proposicoes', 'temas'] loop
    execute format('drop policy if exists n8n_select on %I', t);
    execute format('create policy n8n_select on %I for select to n8n_bussola using (true)', t);
  end loop;
  drop policy if exists n8n_marca_envio on alertas;
  create policy n8n_marca_envio on alertas for update to n8n_bussola using (enviado_em is null) with check (enviado_em is not null);
end $$;
