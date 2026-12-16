-- Dicionário de dados VIVO: a documentação fica no próprio banco (COMMENT ON).
-- O portal (docs/index.html) lê estes comentários via scripts/exportar_portal.py.

comment on table partidos is 'DIMENSÃO · Partidos políticos com representação na Câmara. Fonte: /partidos.';
comment on column partidos.id_partido is 'Identificador do partido na API da Câmara (chave primária).';
comment on column partidos.sigla is 'Sigla do partido (ex.: PT, PL, MDB). Única.';
comment on column partidos.nome is 'Nome completo do partido.';
comment on column partidos.atualizado_em is 'Quando a linha foi gravada/atualizada pela última vez pelo pipeline.';

comment on table deputados is 'DIMENSÃO · Deputados da legislatura 57 (2023–2027), incluindo licenciados e suplentes que assumiram. Fonte: /deputados?idLegislatura=57.';
comment on column deputados.id_deputado is 'Identificador do deputado na API da Câmara (chave primária).';
comment on column deputados.nome is 'Nome parlamentar.';
comment on column deputados.sigla_partido is 'Partido ATUAL do deputado (para o partido na data de um voto, ver votos.sigla_partido).';
comment on column deputados.id_partido is 'Chave estrangeira para partidos.';
comment on column deputados.sigla_uf is 'Estado (UF) pelo qual foi eleito.';
comment on column deputados.id_legislatura is 'Número da legislatura (57 = 2023–2027).';
comment on column deputados.url_foto is 'Foto oficial.';
comment on column deputados.email is 'E-mail institucional do gabinete (dado público).';
comment on column deputados.atualizado_em is 'Quando a linha foi gravada/atualizada pela última vez pelo pipeline.';

comment on table temas is 'DIMENSÃO · Taxonomia oficial de temas da Bússola Pública (única para todos os analistas). A descrição vira embedding.';
comment on column temas.id_tema is 'Identificador do tema (chave primária).';
comment on column temas.nome is 'Nome do tema exibido nos relatórios.';
comment on column temas.descricao is 'Vocabulário que caracteriza o tema; é o texto transformado em embedding.';
comment on column temas.critico is 'Tema crítico para os clientes: dispara resumo por IA, pontua relevância e entra no alerta.';
comment on column temas.embedding is 'Vetor de 1.536 dimensões (text-embedding-3-small) do texto "nome: descrição".';

comment on table proposicoes is 'FATO · Proposições normativas (PL, PLP, PEC, MPV, PDL) apresentadas na Câmara, enriquecidas por IA. Fonte: /proposicoes e /proposicoes/{id}.';
comment on column proposicoes.id_proposicao is 'Identificador da proposição na API da Câmara (chave primária).';
comment on column proposicoes.sigla_tipo is 'Tipo: PL (lei ordinária), PLP (lei complementar), PEC (emenda constitucional), MPV (medida provisória), PDL (decreto legislativo).';
comment on column proposicoes.numero is 'Número da proposição no ano.';
comment on column proposicoes.ano is 'Ano de apresentação.';
comment on column proposicoes.identificacao is 'Calculada: "TIPO número/ano" (ex.: PL 6155/2026).';
comment on column proposicoes.ementa is 'Resumo oficial do conteúdo da proposição (texto que a IA lê).';
comment on column proposicoes.data_apresentacao is 'Data e hora em que foi apresentada.';
comment on column proposicoes.situacao is 'Situação mostrada ao cliente: a da API (situacao_api), exceto quando a matéria já saiu da Câmara e a API ainda mostra um ato interno.';
comment on column proposicoes.situacao_api is 'Situação exatamente como a API informa (reflete o último ato administrativo).';
comment on column proposicoes.saida_camara_em is 'Data do último despacho de Plenário que mandou a matéria ao Senado, à sanção ou à promulgação.';
comment on column proposicoes.saida_camara_destino is 'Para onde a matéria foi: enviada ao Senado, à sanção ou à promulgação.';
comment on column votacoes.id_proposicao_votada is 'Proposição em votação (prefixo do id da votação). Sem FK: a maioria é de anos anteriores, fora do escopo do banco.';
comment on column proposicoes.orgao_atual is 'Sigla do órgão onde está agora (comissão, Plenário...).';
comment on column proposicoes.regime is 'Regime de tramitação (Urgência, Ordinário...). Urgência soma pontos na relevância.';
comment on column proposicoes.apreciacao is 'Quem aprecia: Plenário ou conclusiva nas comissões.';
comment on column proposicoes.ultimo_despacho is 'Texto do último despacho registrado.';
comment on column proposicoes.url_inteiro_teor is 'Link para o PDF do texto completo.';
comment on column proposicoes.keywords is 'Palavras-chave da indexação oficial (quando existem).';
comment on column proposicoes.id_tema is 'IA · Tema atribuído (FK para temas): maior similaridade de cosseno, ou escolha do LLM no desempate.';
comment on column proposicoes.tema_similaridade is 'IA · Similaridade de cosseno entre a ementa e o tema escolhido (0 a 1).';
comment on column proposicoes.tema_margem is 'IA · Diferença de similaridade entre o 1º e o 2º tema. Abaixo de 0,03 = ambígua.';
comment on column proposicoes.tema_metodo is 'IA · Como o tema foi decidido: embedding; llm_confirmacao (havia tema crítico entre os 3 mais próximos: duas opiniões de um modelo mais forte e um árbitro decide entre os 15); llm_gemea (texto quase igual ao de outra que ficou em tema crítico); llm_desempate (quase empate, margem < 0,03); regra_fixa (uso de IA e censo, onde o LLM errava o próprio critério); ou desempate_invalido (o LLM não escolheu uma das opções em 2 tentativas; fica o tema mais parecido).';
comment on column proposicoes.resumo_executivo is 'IA · Resumo em 3 linhas, só para tema crítico e top da semana. O LLM escreve "o que muda" e "quem é afetado"; a linha "Status" é montada por regra fixa.';
comment on column proposicoes.relevancia is 'Score 0–100: peso do tipo + urgência (+20) + tema crítico (+25) + confiança da IA (até +15).';
comment on column proposicoes.atualizado_em is 'Quando a linha foi gravada/atualizada pela última vez pelo pipeline.';

comment on table proposicao_embeddings is 'APOIO IA · Vetor da ementa de cada proposição (pgvector). Permite busca semântica futura.';
comment on column proposicao_embeddings.id_proposicao is 'Chave primária e estrangeira para proposicoes.';
comment on column proposicao_embeddings.modelo is 'Modelo de embedding usado.';
comment on column proposicao_embeddings.embedding is 'Vetor de 1.536 dimensões da ementa + keywords.';
comment on column proposicao_embeddings.gerado_em is 'Quando o vetor foi gerado.';

comment on table proposicao_autores is 'PONTE (N:N) · Autores de cada proposição. Uma proposição tem vários autores; um deputado assina várias. Fonte: /proposicoes/{id}/autores.';
comment on column proposicao_autores.id_proposicao is 'FK para proposicoes.';
comment on column proposicao_autores.ordem is 'Ordem de assinatura (1 = primeiro autor).';
comment on column proposicao_autores.nome_autor is 'Nome do autor (deputado, comissão ou órgão do Executivo).';
comment on column proposicao_autores.tipo_autor is 'Tipo do autor (Deputado(a), Comissão Permanente, Poder Executivo...).';
comment on column proposicao_autores.id_deputado is 'FK para deputados; nulo quando o autor não é deputado.';
comment on column proposicao_autores.proponente is 'Indica se o autor é proponente.';

comment on table votacoes is 'FATO · Votações realizadas no Plenário (órgão 180). Fonte: /votacoes?idOrgao=180.';
comment on column votacoes.id_votacao is 'Identificador da votação na API (chave primária, texto).';
comment on column votacoes.data is 'Data da votação.';
comment on column votacoes.data_hora_registro is 'Data e hora do registro.';
comment on column votacoes.sigla_orgao is 'Órgão que votou (PLEN = Plenário).';
comment on column votacoes.descricao is 'Descrição do que foi votado e do resultado.';
comment on column votacoes.aprovacao is '1 = aprovada, 0 = rejeitada (quando informado).';
comment on column votacoes.proposicao_objeto is 'Identificação da proposição votada (ex.: REQ 4636/2026).';
comment on column votacoes.id_proposicao_objeto is 'Id da proposição votada (sem FK: muitas são requerimentos fora do escopo).';
comment on column votacoes.atualizado_em is 'Quando a linha foi gravada/atualizada pela última vez pelo pipeline.';

comment on table votos is 'FATO · Voto de cada deputado em cada votação NOMINAL do Plenário (votações simbólicas não têm lista). Fonte: /votacoes/{id}/votos.';
comment on column votos.id_votacao is 'FK para votacoes (parte da chave primária).';
comment on column votos.id_deputado is 'FK para deputados (parte da chave primária).';
comment on column votos.tipo_voto is 'Sim, Não, Abstenção, Obstrução ou Artigo 17 (presidente).';
comment on column votos.sigla_partido is 'Partido do deputado NA DATA do voto (pode ser diferente do atual).';
comment on column votos.data_registro is 'Data e hora do registro do voto.';

comment on table despesas is 'FATO · Despesas da cota parlamentar (CEAP) por documento fiscal. Fonte: /deputados/{id}/despesas.';
comment on column despesas.id_despesa is 'Hash MD5 determinístico de deputado + documento (codDocumento, ou num:numDocumento quando o código é 0) + parcela, com marca de estorno, mais um hash de 12 caracteres do conteúdo do próprio lançamento (competência, tipo, fornecedor, valores, lote, ressarcimento, data, CNPJ, URL, glosa). Só cópias idênticas em tudo recebem sufixo numérico. A API não tem id único.';
comment on column despesas.id_deputado is 'FK para deputados.';
comment on column despesas.ano is 'Ano de competência.';
comment on column despesas.mes is 'Mês de competência (1–12).';
comment on column despesas.tipo_despesa is 'Categoria (passagens, combustível, divulgação...).';
comment on column despesas.data_documento is 'Data do documento fiscal.';
comment on column despesas.valor_documento is 'Valor do documento fiscal: positivo em despesa, negativo em estorno (ex.: passagem cancelada). Documento com valor 0 é rejeitado.';
comment on column despesas.valor_liquido is 'Valor efetivamente reembolsado, com sinal econômico: positivo para despesa, negativo para estorno (CHECK conforme tipo_lancamento).';
comment on column despesas.valor_liquido_api is 'Valor líquido como veio da API (sinal invertido: despesa = negativo). Mantido para auditoria.';
comment on column despesas.valor_glosa is 'Valor glosado (não reembolsado).';
comment on column despesas.nome_fornecedor is 'Fornecedor do produto/serviço.';
comment on column despesas.cnpj_cpf_fornecedor is 'CNPJ ou CPF do fornecedor.';
comment on column despesas.url_documento is 'Link para a nota fiscal.';
comment on column despesas.atualizado_em is 'Quando a linha foi gravada/atualizada pela última vez pelo pipeline.';

comment on table pipeline_execucoes is 'OPERAÇÃO · Uma linha por execução do pipeline: status, janela e linhas carregadas.';
comment on column pipeline_execucoes.id is 'Número da execução.';
comment on column pipeline_execucoes.iniciado_em is 'Início da execução.';
comment on column pipeline_execucoes.finalizado_em is 'Fim da execução.';
comment on column pipeline_execucoes.status is 'rodando, sucesso ou erro.';
comment on column pipeline_execucoes.janela_inicio is 'Primeiro dia da janela de dados processada.';
comment on column pipeline_execucoes.janela_fim is 'Último dia da janela.';
comment on column pipeline_execucoes.linhas is 'JSON com quantas linhas foram carregadas por tabela.';
comment on column pipeline_execucoes.erro is 'Mensagem do erro, quando houver.';

comment on table dq_rejeicoes is 'OPERAÇÃO · Qualidade de dados: quantas linhas cada regra rejeitou em cada execução.';
comment on column dq_rejeicoes.id is 'Identificador.';
comment on column dq_rejeicoes.id_execucao is 'FK para pipeline_execucoes.';
comment on column dq_rejeicoes.tabela is 'Tabela validada.';
comment on column dq_rejeicoes.regra is 'Regra violada (obrigatório nulo, data fora do intervalo, duplicado, valor inválido...).';
comment on column dq_rejeicoes.qtd is 'Quantidade de linhas rejeitadas.';
comment on column dq_rejeicoes.exemplos is 'Até 20 ids das linhas rejeitadas, para localizar o registro na origem.';
comment on column dq_rejeicoes.registrado_em is 'Quando foi registrado.';

comment on table ia_custos is 'OPERAÇÃO · Custo de cada etapa de IA por execução, calculado a partir dos tokens informados pela OpenAI.';
comment on column ia_custos.id is 'Identificador.';
comment on column ia_custos.id_execucao is 'FK para pipeline_execucoes.';
comment on column ia_custos.etapa is 'embedding_temas, embedding_proposicoes, desempate_tema ou resumo_executivo.';
comment on column ia_custos.modelo is 'Modelo da OpenAI usado.';
comment on column ia_custos.itens is 'Quantos itens foram processados.';
comment on column ia_custos.tokens_entrada is 'Tokens enviados.';
comment on column ia_custos.tokens_saida is 'Tokens gerados (0 para embeddings).';
comment on column ia_custos.custo_usd is 'Custo em dólares.';
comment on column ia_custos.registrado_em is 'Quando foi registrado.';

comment on view vw_proposicoes_semana is 'Proposições dos últimos 7 dias com tema, resumo e link, ordenadas por relevância.';
comment on view vw_top5_email is 'As 5 mais relevantes da semana: o conteúdo do e-mail semanal do n8n.';
comment on view vw_kpi_tema_semana is 'Quantidade de proposições por tema e por semana.';
comment on view vw_partido_votacoes is 'Participação e % de votos Sim por partido nas votações nominais.';
comment on view vw_deputado_atividade is 'Por deputado: proposições de autoria, votos no Plenário e gasto da cota.';
comment on view dash_resumo is 'Dashboard público · números gerais e status da última execução.';
comment on view dash_temas is 'Dashboard público · volume por tema (total e 7 dias), similaridade média e desempates.';
comment on view dash_tema_semana is 'Dashboard público · volume por tema e semana.';
comment on view dash_top is 'Dashboard público · 30 proposições mais relevantes com resumo da IA.';
comment on view dash_partidos is 'Dashboard público · % Sim/Não por partido nas votações nominais.';
comment on view dash_deputados is 'Dashboard público · 10 deputados com mais proposições de autoria.';
comment on view dash_despesas is 'Dashboard público · gasto líquido da cota por tipo de despesa (despesas menos estornos).';
comment on view dash_execucoes is 'Dashboard público · últimas 15 execuções do pipeline, com a origem (n8n, agendado ou manual).';
comment on view dash_custos is 'Dashboard público · custo acumulado da IA por etapa.';
comment on view dash_indicadores is 'Dashboard público · indicadores-síntese do período: velocidade, escala, custo, confiança da IA e saúde da automação.';
comment on view dash_funil is 'Dashboard público · em que etapa da tramitação estão as proposições (todas e temas críticos).';
comment on view dash_urgentes is 'Dashboard público · temas críticos em urgência ou prioridade, ainda em tramitação na Câmara.';
comment on view dash_autores_criticos is 'Dashboard público · os 3 deputados com mais proposições em cada tema crítico.';
comment on view dash_origem is 'Dashboard público · de onde vêm as proposições: deputados, comissões, Executivo ou outros órgãos.';
comment on view dash_coesao is 'Dashboard público · % dos votos iguais ao voto majoritário do próprio partido.';
comment on view dash_revisar is 'Dashboard público · temas críticos com a menor margem, para conferência por amostragem.';
comment on view dash_janelas is 'Auxiliar, não exposta · as janelas de 30 e 90 dias, no horário de Brasília.';
comment on view dash_etapa is 'Auxiliar, não exposta · traduz a situação da Câmara em etapas de tramitação.';

comment on table raw_api is 'BRUTO · Camada bruta (landing zone): os registros como vieram da API da Câmara, gravados antes de qualquer tratamento, consolidados por dia e etapa (reexecutar no mesmo dia substitui). Cada execução também fica como artefato do GitHub Actions por 14 dias.';
comment on column raw_api.data_carga is 'Dia da carga (fim da janela). Junto com etapa, forma a chave.';
comment on column raw_api.etapa is 'Etapa da extração: partidos, deputados, proposicoes, proposicoes_detalhe, proposicoes_autores, votacoes, votos, despesas, _janela, _falhas.';
comment on column raw_api.id_execucao is 'FK para pipeline_execucoes: qual execução gravou.';
comment on column raw_api.janela_inicio is 'Início da janela de datas consultada na API.';
comment on column raw_api.janela_fim is 'Fim da janela de datas consultada na API.';
comment on column raw_api.registros is 'Quantidade de registros no JSON.';
comment on column raw_api.conteudo is 'Registros da API sem tratamento: o campo dados de todas as páginas, juntados (os envelopes de paginação não são guardados).';
comment on column raw_api.gravado_em is 'Quando o bruto foi gravado.';

comment on column despesas.tipo_lancamento is 'despesa (soma) ou estorno (subtrai: ex. passagem cancelada). O valor_liquido já vem com o sinal.';

-- rastreabilidade (auditoria externa)
comment on column pipeline_execucoes.disparo is 'Id enviado por quem disparou (o n8n manda um por execução). O n8n acompanha exatamente esta execução por ele.';
comment on column pipeline_execucoes.origem is 'n8n (disparo diário), agendado (cron de segurança do Actions) ou manual.';
comment on column proposicoes.id_execucao_criacao is 'Execução que trouxe a proposição pela primeira vez (base do indicador de velocidade). O upsert não altera.';
comment on column proposicoes.resumo_hash is 'md5(ementa, situação, regime, tema) quando o resumo foi escrito. Se mudar, o resumo é refeito.';
comment on column proposicoes.resumo_modelo is 'Modelo que escreveu o resumo. Se o modelo mudar, o resumo é refeito.';
comment on column proposicoes.resumo_verificado is 'true quando o resumo passou na checagem de fidelidade (2º chamado do LLM compara resumo e fonte). Só resumo verificado é publicado.';
comment on column proposicao_embeddings.hash_entrada is 'md5(ementa + keywords) usada no vetor. Se a ementa mudar na origem, o embedding e o tema são refeitos.';
comment on table alertas is 'OPERAÇÃO · Fila de alertas de tema crítico: cada proposição entra em UM lote (PK), ligado à execução que a encontrou. O n8n envia os lotes ainda não enviados.';
comment on column alertas.id_proposicao is 'PK e FK para proposicoes: garante um alerta por proposição.';
comment on column alertas.id_execucao is 'Execução que colocou a proposição no lote.';
comment on column alertas.criado_em is 'Quando entrou na fila.';
comment on column alertas.enviado_em is 'Quando o n8n confirmou o envio por e-mail. Nulo = pendente (sai no próximo envio com sucesso).';

comment on column proposicoes.criado_em is 'Quando a proposição entrou no banco pela primeira vez.';
comment on column proposicoes.tema_taxonomia is 'Versão da taxonomia (md5 dos temas) usada na classificação. Se os temas mudarem, a proposição é reclassificada.';
comment on column temas.embedding_modelo is 'Modelo que gerou o vetor do tema.';

-- Colunas das views: descrição comum por nome; o que faltar herda o comentário da coluna de mesmo nome nas tabelas.
do $$
declare r record;
begin
  for r in
    with d(coluna, texto) as (values
      ('periodo', 'Janela em dias: 30 ou 90.'), ('tema', 'Tema atribuído pela IA.'), ('nome', 'Nome do deputado.'),
      ('partido', 'Sigla do partido.'), ('uf', 'Estado do deputado.'), ('qtd', 'Quantidade de proposições no período.'),
      ('qtd_7d', 'Quantidade de proposições nos últimos 7 dias.'), ('link', 'Página da proposição no site da Câmara.'),
      ('data', 'Data de apresentação.'), ('semana', 'Segunda-feira que inicia a semana.'), ('critico', 'Tema crítico para os clientes?'),
      ('coesao', 'Percentual médio dos votos iguais à maioria do próprio partido.'), ('votos', 'Votos nominais no período.'),
      ('votacoes', 'Votações do Plenário no período.'), ('pct_sim', 'Percentual de votos Sim.'), ('pct_nao', 'Percentual de votos Não.'),
      ('votos_registrados', 'Votos nominais do partido.'), ('votacoes_participou', 'Votações nominais com voto do partido.'),
      ('proposicoes', 'Quantidade de proposições.'), ('despesas', 'Quantidade de lançamentos da cota.'), ('gasto_cota', 'Soma líquida da cota parlamentar, em R$.'),
      ('total', 'Soma líquida em R$, já com os estornos.'), ('documentos', 'Documentos de despesa, sem os estornos.'),
      ('criticas', 'Proposições de tema crítico.'), ('todas', 'Proposições de qualquer tema.'), ('resumos_ia', 'Resumos publicados: verificados e em dia com a fonte.'),
      ('custo_ia_usd', 'Custo total da IA, em US$.'), ('custo_ia_total_usd', 'Custo total da IA, em US$.'), ('custo_por_proposicao_usd', 'Custo da IA por proposição classificada, em US$.'),
      ('ultima_execucao_status', 'Resultado da última execução do pipeline.'), ('ultima_execucao_em', 'Quando a última execução terminou.'),
      ('ordem', 'Etapa da tramitação, de 1 a 6.'), ('etapa', 'Etapa (da tramitação ou da camada de IA).'), ('origem', 'De onde vem: tipo de autor ou forma de disparo.'),
      ('segundos', 'Duração em segundos.'), ('falhas_api', 'Consultas à API que falharam ou vieram vazias sem explicação (acima de 0: carga parcial).'),
      ('latencia_mediana_h', 'Mediana de horas entre a apresentação e a entrada no banco, só em cargas automáticas.'), ('latencia_amostra', 'Proposições na conta da latência.'),
      ('espera_estimada_h', 'ESTIMATIVA, não medição: mediana de horas entre a apresentação e a próxima carga das 6h, mais 10 min de execução. Supõe carga todo dia e API sem atraso.'), ('espera_amostra', 'Proposições na conta da espera estimada (as sem hora de apresentação ficam fora).'),
      ('triadas', 'Proposições classificadas no período.'), ('minutos_por_leitura', 'Premissa: minutos de leitura por proposição.'), ('horas_poupadas', 'Estimativa: triadas × minutos por leitura.'),
      ('pct_desempate_llm', 'Percentual de temas que não saíram direto do embedding: passaram por LLM (tema crítico ou desempate), grupo ou regra fixa.'), ('desempate_llm', 'Temas decididos por LLM.'),
      ('margem', 'Diferença de similaridade entre os dois temas mais próximos.'), ('margem_media', 'Margem média no período.'), ('margem_baixa', 'Proposições com margem abaixo de 0,03.'),
      ('metodo', 'Como o tema foi decidido (ver proposicoes.tema_metodo).'), ('similaridade_media', 'Similaridade média com o tema.'),
      ('execucoes', 'Execuções automáticas concluídas.'), ('pct_sucesso', 'Percentual de execuções automáticas completas.'), ('execucoes_parciais', 'Execuções automáticas com falha em parte da API.'),
      ('execucoes_manuais', 'Testes e cargas manuais.'), ('duracao_media_s', 'Duração média das automáticas com sucesso, em segundos.'), ('horas_desde_ultima_carga', 'Horas desde a última carga com sucesso.'),
      ('proposicoes_autor', 'Proposições em que é autor.'), ('votos_plenario', 'Votos nominais do deputado.'), ('desde', 'Primeiro instante da janela.'), ('ate', 'Fim da janela (aberto).'))
    select v.relname, a.attname, coalesce(d.texto,
             (select min(col_description(t.oid, ta.attnum)) from pg_class t join pg_attribute ta on ta.attrelid = t.oid
               where t.relnamespace = v.relnamespace and t.relkind = 'r' and ta.attname = a.attname)) as texto
    from pg_class v join pg_attribute a on a.attrelid = v.oid and a.attnum > 0 and not a.attisdropped
    left join d on d.coluna = a.attname
    where v.relnamespace = 'public'::regnamespace and v.relkind = 'v'
  loop
    if r.texto is not null then execute format('comment on column %I.%I is %L', r.relname, r.attname, r.texto); end if;
  end loop;
end $$;
