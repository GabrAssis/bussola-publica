# 🧭 Bússola Pública: inteligência legislativa automatizada

> Um pipeline que lê a Câmara dos Deputados todo dia às 6h, classifica cada proposição por tema com IA,
> resume o que importa em linguagem de executivo e manda para o cliente. Hoje esse trabalho é feito por dois analistas lendo o site.

**Projeto Integrador · Fase 1 · Pós em Engenharia de Dados e IA (Xperiun)**
Stack: Python · requests · Pandas · PostgreSQL (Supabase + pgvector) · OpenAI · n8n · GitHub Actions

**🌐 Portal do projeto: https://gabrassis.github.io/bussola-publica/**
Apresentação executiva em **6 capítulos** (abertura, problema, solução, IA, resultados e impacto: o equivalente aos 6 slides, em rolagem e com dados reais), dashboard lendo o banco (carga diária agendada para as 6h) com recorte de **30 dias e 3 meses** e indicadores que apoiam a tomada de decisão, documentação técnica, dicionário de todas as tabelas e glossário para quem não é técnico.

> **Para quem vai avaliar, os atalhos:**
> **[como avaliar e replicar, passo a passo](docs/como-replicar.md)** ·
> [apresentação executiva em 6 slides](https://gabrassis.github.io/bussola-publica/slides.html) ·
> [relatório](https://gabrassis.github.io/bussola-publica/#apresentacao) ·
> [dashboard](https://gabrassis.github.io/bussola-publica/#dashboard) ·
> [como acessar o banco (somente leitura)](#-como-acessar-o-banco-somente-leitura) ·
> [workflows do n8n](n8n/) e [prints do teste](#automação-testada-n8n-15122026) ·
> [diagrama, modelo, decisões e prompts](#2-a-solução)

---

## 1. O problema

A **Bússola Pública** (consultoria fictícia) vende um relatório semanal de inteligência legislativa por **R$ 15 mil/mês por cliente**.
Dois analistas montam esse relatório lendo o site da Câmara à mão. O resultado tem cinco problemas:

| Gargalo | Consequência |
|---|---|
| Não há banco de dados, só planilhas pessoais | Nada é reaproveitado e o histórico se perde |
| Classificação por tema inconsistente | "Tecnologia" para um analista, "inovação financeira" para outro; as métricas não batem |
| Alertas dependem da memória do analista | Um projeto que entra na sexta à noite só chega ao cliente pelo jornal de segunda |
| Nenhum indicador medido | Ninguém sabe quantas proposições por tema entram por semana |
| Não escala | Cada cliente novo exige mais horas de analista |

**O problema não é falta de dado** (a API da Câmara é aberta e gratuita). **É falta de engenharia de dados.**

## 2. A solução

```mermaid
flowchart LR
    subgraph Fonte
        API[(API Dados Abertos<br/>Câmara dos Deputados)]
    end
    subgraph "Pipeline (GitHub Actions)"
        E[02 · Extração<br/>requests + paginação<br/>+ retry]
        R[(JSON bruto<br/>data/raw)]
        T[03 · Transformação<br/>Pandas + validações]
        IA[04 · Camada de IA<br/>embeddings + LLM]
    end
    subgraph "Supabase (PostgreSQL + pgvector)"
        DB[(Modelo estrela<br/>fatos + dimensões)]
        V[Views de negócio<br/>top 5 · KPIs]
    end
    subgraph "n8n Cloud"
        C[⏰ 06:00 diário] -->|workflow_dispatch| E
        AL[🚨 Alerta tema crítico]
        WK[📬 Radar semanal<br/>segunda 08:00]
    end
    API --> E --> R --> T --> DB
    DB --> IA --> DB
    DB --> V --> AL & WK
    AL & WK --> CLI[📧 Cliente / diretoria]
```


| Etapa | O que faz | Onde |
|---|---|---|
| 1 · Exploração | Volumes por tipo, formato das respostas, hipóteses e o que os dados responderam, campos usados × ignorados | [`notebooks/01_exploracao_api.ipynb`](notebooks/01_exploracao_api.ipynb) |
| 2 · Extração | `requests`, paginação seguindo `links.next` num `while`, retry com backoff, 404 tratado, JSON bruto salvo **antes** do transform | [`notebooks/02_extracao.ipynb`](notebooks/02_extracao.ipynb) |
| 3 · Transformação e carga | `pd.json_normalize`, validações (obrigatórios, datas, valores, duplicados), upsert idempotente no Postgres | [`notebooks/03_transformacao_carga.ipynb`](notebooks/03_transformacao_carga.ipynb) |
| 4 · IA | Tema por embeddings + similaridade de cosseno, LLM nos temas críticos e nos quase empates, score de relevância, resumo executivo, custo medido | [`notebooks/04_camada_ia.ipynb`](notebooks/04_camada_ia.ipynb) |
| 5 · Automação | Agendado: n8n dispara o pipeline às 06h, alerta tema crítico e envia o radar semanal; cron do Actions de reserva a partir das 06h30 (1ª carga agendada completa: 15/12/2026, 16h35) | [`n8n/`](n8n/) · [`.github/workflows/pipeline.yml`](.github/workflows/pipeline.yml) |
| Indicadores | Proposições por tema/semana, partidos, deputados mais ativos, cota parlamentar | [`notebooks/05_indicadores.ipynb`](notebooks/05_indicadores.ipynb) |

Todo o código Python está em **notebooks comentados**: cada bloco de código tem antes uma célula explicando o que faz e por quê.
O [`pipeline.py`](pipeline.py) executa os notebooks em ordem e registra cada execução no banco. Os notebooks são o código de produção, sem cópia em outro lugar.

## 3. Resultados

### Dashboard e modelo do banco

O [dashboard do portal](https://gabrassis.github.io/bussola-publica/#dashboard) consulta o Supabase direto pelo navegador, só nas views `dash_*` (as tabelas ficam bloqueadas por RLS).
Um botão troca o recorte entre **últimos 30 dias** e **últimos 3 meses**, e outro exporta o painel em PDF. Além dos gráficos de tema, partido, deputado e cota, ele traz **9 indicadores**, cada um ligado a uma dor do caso:

| Indicador | Dor que responde |
|---|---|
| Velocidade (horas da apresentação na Câmara até o banco; estimativa até haver 30 proposições medidas) | "O projeto da sexta chegava ao cliente pelo jornal de segunda" |
| Volume crítico da semana × média | "Ninguém sabia quantas proposições por tema entram por semana" |
| Urgência em tema crítico | "O que pode ser votado rápido e precisa ser lido primeiro?" |
| Funil de tramitação | "Em que pé está?" |
| Quem propõe (deputados, comissões, Executivo) e autores por tema crítico | "Com quem a equipe de relações governamentais deve conversar?" |
| Coesão partidária | "Este partido vota unido?" (retrato do período, não previsão) |
| Escala (horas de leitura poupadas e custo de IA por proposição) | "Cada cliente novo exige mais horas de analista" |
| Classificação da IA (% decidida direto pelos embeddings, % desempatada pelo LLM e casos para revisar) | "Posso confiar na classificação?" |
| Saúde da automação (sucesso e duração das execuções automáticas, horas desde a última carga) | "Não veio alerta porque não houve nada ou porque quebrou?" |

A identidade visual (marca própria em [`docs/img/marca/`](docs/img/marca/), cores do Brasil com azul como principal) está documentada na aba Documentação do portal.

![Dashboard lendo o banco](docs/img/dashboard-topo.png)

![Proposições críticas por semana](docs/img/dashboard.png)

![Modelo das tabelas no portal](docs/img/banco-modelo.png)

**O banco com dados.** Consulta de 15/12/2026 com o usuário público de leitura: volume e período de cada fato e, embaixo, o tema e o resumo gravados pela IA (a imagem mostra a saída do `psql`, sem edição dos valores):

![Consulta ao banco com o usuário de leitura](docs/img/banco-consulta.png)

### 🔎 Como acessar o banco (somente leitura)

O banco é um PostgreSQL no Supabase. Há **duas formas de acessar**, as duas só de leitura: ninguém consegue alterar ou apagar dados por elas.

**Forma 1: sem instalar nada (navegador).**
Abra o **[dashboard](https://gabrassis.github.io/bussola-publica/#dashboard)**. Ele consulta o banco na hora em que a página abre e mostra as proposições, os temas, as votações, as despesas e a saúde do pipeline.
A aba **[Banco de dados](https://gabrassis.github.io/bussola-publica/#banco)** do mesmo portal lista todas as tabelas e colunas, com a quantidade de linhas de cada uma.

**Forma 2: SQL direto nas tabelas (qualquer cliente Postgres: DBeaver, pgAdmin, psql, Metabase).**
Crie uma conexão PostgreSQL com estes dados:

| Campo | Valor |
|---|---|
| Host | `aws-2-us-east-1.pooler.supabase.com` |
| Porta | `5432` |
| Banco (database) | `postgres` |
| Usuário | `leitor.ygmxadoicyedbgsxktod` |
| Senha | `leitura-oioza7t46ph2` |
| SSL | `require` |

Ou, numa linha só (psql, Metabase, Python):

```
postgresql://leitor.ygmxadoicyedbgsxktod:leitura-oioza7t46ph2@aws-2-us-east-1.pooler.supabase.com:5432/postgres?sslmode=require
```

No DBeaver: *Nova conexão → PostgreSQL*, preencha a tabela acima e clique em *Testar conexão*. As tabelas ficam em `postgres → Schemas → public`.

O usuário `leitor` **só tem permissão de SELECT** nas tabelas do modelo e nas views (a camada bruta `raw_api` fica de fora): não pode inserir, alterar nem apagar dados, nem criar tabelas no banco.
A sessão começa em modo somente leitura, com limite padrão de 15 segundos por consulta e no máximo 3 conexões ao mesmo tempo.
Para ser exato sobre o que ele *consegue* fazer: como qualquer usuário Postgres, ele pode mudar o limite de tempo da própria sessão.
Também pode trocar a própria senha; por isso o pipeline regrava a senha publicada acima a cada execução, e os fluxos do n8n não usam este usuário. Nada disso altera os dados do projeto; o limite de
3 conexões, o encerramento de sessão parada (10 min) e de transação esquecida aberta (30 s) e uma tarefa do `pg_cron` (a cada minuto, cancela consulta do `leitor` com mais de 30 s e encerra transação aberta há mais de 1 min) seguram abuso. Ele também consegue criar **objetos grandes** (`lo_create`, `lo_put`): são funções do próprio Supabase, liberadas para todos, que o dono do projeto não consegue revogar; a mesma tarefa apaga a cada minuto o que ele criar. Tabela temporária, que o Postgres libera para todos, foi revogada. O pipeline também encerra transações abertas do `leitor` antes de mexer nas tabelas e espera no máximo 15 s por elas, com 3 tentativas, para ninguém prender a carga diária. Ainda assim, esses limites **não garantem
disponibilidade do acesso de leitura**: alguém com a senha ainda pode ocupar as 3 conexões com consultas pesadas. A senha é tratada como pública e
pode ser trocada a qualquer momento (`ALTER ROLE leitor PASSWORD '...'` e atualização deste README). É um risco aceito para uma base de dados públicos.
As permissões e os limites dele estão em [`sql/03_usuario_leitor.sql`](sql/03_usuario_leitor.sql). Para recriá-lo num banco novo, rode antes, uma vez, como dono: `create role leitor login password '...'`. A senha pode ser pública porque os dados também são: vêm da API aberta da Câmara.

> **Por que não um link do painel do Supabase?** O plano gratuito do Supabase não tem convite "somente leitura" para o painel: quem é convidado pode alterar e apagar tabelas.
> Por isso o acesso de avaliação é por essas duas formas, que não permitem alteração.

Consultas para começar:

```sql
select * from vw_top5_email;                                  -- o que vai no e-mail desta semana
select * from vw_kpi_tema_semana order by semana, qtd desc;   -- proposições por tema por semana
select * from vw_partido_votacoes order by votos_registrados desc;
select etapa, sum(custo_usd) from ia_custos group by 1;       -- quanto a IA custou
```

**Fotografia do banco em 15/12/2026, às 18h06 (execução 59)**. O mínimo pedido são 30 dias; o banco tem 3 meses de proposições e votações, de 15/09 a 15/12/2026 (a primeira votação é de 13/10, porque a API não registra votação no Plenário entre 15/09 e 12/10), e 5 meses de despesas, porque a carga também refaz os meses anteriores, que ainda recebem notas. Os números do portal são recalculados a cada carga e usam janelas de 30 e 90 dias, por isso diferem um pouco desta fotografia:

| Tabela | Últimos 30 dias | Banco inteiro (desde 15/09) | | Qualidade de dados | |
|---|---:|---:|---|---|---:|
| proposições (PL, PLP, PEC, MPV, PDL) | **571** | **1.276** | | deputados repetidos na API (1 linha por mandato) | deduplicados |
| votações do Plenário | **333** | **586** | | despesas com valor do documento = 0 | rejeitadas |
| votos nominais | **15.878** | **17.172** | | despesas com sinal invertido pela API | normalizadas |
| despesas da cota parlamentar | **8.977** (R$ 15,2 mi) | **42.029** (R$ 61,2 mi, desde agosto) | | estornos de passagem (valor negativo) | **812** guardados como estorno |
| deputados · partidos · autorias | | 649 · 21 · 2.184 | | votações simbólicas (sem lista em `/votos`) | tratadas como "sem dados" |

O bruto de cada etapa da extração fica na tabela `raw_api` (10 etapas, cerca de 6 MB na carga de 3 meses).

**Custo total da camada de IA: US$ 3,25 em 15/12/2026** (cerca de 17 reais), somando a carga de 30 dias, a de 3 meses, os reprocessamentos e a checagem de fidelidade dos resumos. A maior parte (cerca de US$ 2,80) é de reclassificações completas da base e de resumos refeitos, em 15/12, para melhorar a qualidade; uma carga diária costuma custar de frações de centavo a poucos centavos de dólar, conforme quantas proposições entram. A primeira carga de 30 dias, sozinha, custou US$ 0,011. Medido na tabela `ia_custos` (o valor atualizado aparece no dashboard). A avaliação de qualidade por LLM juiz (`scripts/avaliar_ia.py`, entre US$ 0,15 e US$ 0,76 por rodada, conforme a amostra) é medida à parte e não entra nessa soma:

| Etapa | Chamadas ou itens | Custo (US$) |
|---|---:|---:|
| Embeddings das proposições (`text-embedding-3-small`) | 1.863 | 0,0051 |
| Confirmação de tema crítico (`gpt-4.1-mini`; duas opiniões por proposição desde 15/12; inclui reclassificações completas) | 3.372 | 1,6304 |
| Árbitro do tema crítico (`gpt-4o`), só quando as duas opiniões discordam | 68 | 0,2361 |
| Desempate de tema por LLM (`gpt-4o-mini`), só nos casos ambíguos (inclui reclassificações completas) | 1.908 | 0,0474 |
| Resumo executivo (`gpt-4.1-mini`; antes, `gpt-4o-mini`), só em tema crítico e top 20 (inclui refeitos) | 1.405 | 0,3821 |
| Checagem de fidelidade dos resumos (`gpt-4o`; antes, o próprio modelo que escrevia) | 1.557 | 0,9476 |

> Seguindo a regra do guia, rodei primeiro **com 10 proposições** (US$ 0,0008), projetei o custo e só então liberei para todas.
> Esse teste também mostrou um erro sistemático de classificação: acordos internacionais caíam em "Trabalho".
> A correção foi o desempate híbrido descrito na seção 5.

**Proposições por tema, por semana (classificação por IA):**

![Proposições por tema](docs/img/kpi_tema_semana.png)

**18% das proposições normativas dos últimos 30 dias (100 de 571, em 15/12/2026) são renovações de outorga de rádio e TV.** A IA as separa automaticamente como ruído.
Esse é exatamente o tipo de leitura que hoje consome horas dos analistas.

**O produto: o top 5 da semana, como chega no e-mail do cliente** (tema e resumo gerados por IA; exemplo de 15/12/2026, o ranking muda a cada carga):

| # | Proposição | Tema | Relevância | Resumo executivo (IA), abreviado aqui |
|---|---|---|---:|---|
| 1 | [MPV 1406/2026](https://www.camara.leg.br/propostas-legislativas/2664149) | Tributário e Fiscal | 86 | **O que muda:** abre crédito extraordinário de R$ 15,4 bilhões para o Ministério de Minas e Energia. |
| 2 | [PLP 337/2026](https://www.camara.leg.br/propostas-legislativas/2662753) | Tributário e Fiscal | 65 | **O que muda:** ajusta regras do IBS e da CBS para produtores rurais, cooperativas e insumos agropecuários. |
| 3 | [PLP 340/2026](https://www.camara.leg.br/propostas-legislativas/2663695) | Tributário e Fiscal | 65 | **O que muda:** gestão fiscal, uso de créditos tributários e transferências federativas; protege o financiamento de ciência e exportação. |
| 4 | [PLP 338/2026](https://www.camara.leg.br/propostas-legislativas/2662773) | Tributário e Fiscal | 64 | **O que muda:** zera IBS e CBS na compra de veículo novo por instrutor de trânsito para uso profissional. |
| 5 | [PLP 341/2026](https://www.camara.leg.br/propostas-legislativas/2663719) | Tributário e Fiscal | 64 | **O que muda:** metas e mecanismos para revisar e reduzir despesas administrativas da União. |

Mais indicadores (partidos nas votações, deputados mais ativos, cota parlamentar por tipo) estão em [`notebooks/05_indicadores.ipynb`](notebooks/05_indicadores.ipynb).

### Automação testada (n8n, 15/12/2026)

Os dois workflows rodando no n8n Cloud. O diário disparou o GitHub Actions, esperou, confirmou `sucesso` em `pipeline_execucoes` e enviou o alerta; o semanal enviou o radar. O print do diário é de um teste manual de 15/12/2026, às 12h55; depois dele os JSON em [`n8n/`](n8n/) só ganharam a causa do erro no aviso de falha e três tentativas no disparo do GitHub. O do radar é da execução pelo relógio das 16h50; depois dela o fluxo só ganhou o aviso de carga parcial, testado nó a nó no n8n, sem novo envio de e-mail. O fluxo tem fila de alertas, id por disparo, aviso de carga parcial, três tentativas nos nós de banco e e-mail e saída de erro ligada ao aviso (a exceção é o envio do próprio radar: se o Gmail falhar nas três, a falha fica só no painel do n8n). No print do diário, o alerta saiu com 6 proposições críticas novas, numa carga sem falhas de API. O e-mail de alerta ao lado é o modelo com as 31 proposições críticas apresentadas desde 07/12, montado com o código do fluxo e os dados atuais. A operação agendada começou às 6h de 15/12/2026: veja **Status da operação** em Limitações.

| Pipeline diário 06h + alerta crítico | Radar semanal (segunda 08h) |
|---|---|
| ![Workflow diário executado no n8n](docs/img/n8n-workflow.png) | ![Workflow semanal executado no n8n](docs/img/n8n-radar-semanal.png) |
| ![Modelo do e-mail de alerta](docs/img/email-alerta.png) | ![Modelo do e-mail do radar semanal](docs/img/email-radar.png) |

**Cargas pelo relógio.** Na lista à esquerda, as execuções sem o ícone de frasco foram disparadas pelo horário (6h, 15h30 e 16h35); as demais são testes. A das 16h35, aberta no print, terminou completa e não tinha alerta pendente, por isso o envio não rodou:

![Execuções do fluxo diário no n8n](docs/img/n8n-agendado.png)

## 4. Modelo de dados

Modelo estrela simples. **Fatos** registram eventos com IDs e números; **dimensões** guardam o cadastro.

```mermaid
erDiagram
    partidos ||--o{ deputados : "id_partido"
    deputados ||--o{ votos : "id_deputado"
    deputados ||--o{ despesas : "id_deputado"
    deputados ||--o{ proposicao_autores : "id_deputado (nulo se autor é órgão)"
    proposicoes ||--o{ proposicao_autores : "id_proposicao"
    proposicoes ||--|| proposicao_embeddings : "vector(1536)"
    temas ||--o{ proposicoes : "id_tema (IA)"
    votacoes ||--o{ votos : "id_votacao"
    proposicoes ||--o| alertas : "fila de envio"
```

| Tabela | Tipo | Grão | Colunas principais |
|---|---|---|---|
| `partidos` | dimensão | 1 partido | `id_partido` PK, `sigla`, `nome` |
| `deputados` | dimensão | 1 deputado da legislatura 57 | `id_deputado` PK, `nome`, `sigla_partido`, `id_partido` FK, `sigla_uf` |
| `temas` | dimensão | 1 tema da taxonomia oficial | `id_tema` PK, `nome`, `descricao`, `critico`, `embedding vector(1536)` |
| `proposicoes` | fato | 1 proposição (PL, PLP, PEC, MPV, PDL) | `id_proposicao` PK, `sigla_tipo`, `ementa`, `data_apresentacao`, `situacao`, `regime`, **`id_tema` FK, `tema_similaridade`, `tema_margem`, `tema_metodo`, `relevancia`, `resumo_executivo`** |
| `proposicao_autores` | ponte N:N | 1 autor × proposição | `id_proposicao` FK, `ordem`, `nome_autor`, `tipo_autor`, `id_deputado` FK |
| `proposicao_embeddings` | apoio IA | 1 proposição | `id_proposicao` PK/FK, `modelo`, `embedding vector(1536)` |
| `votacoes` | fato | 1 votação do Plenário | `id_votacao` PK, `data`, `descricao`, `aprovacao`, `id_proposicao_votada` |
| `votos` | fato | 1 deputado × votação nominal | (`id_votacao`, `id_deputado`) PK, `tipo_voto`, `sigla_partido` (na data do voto) |
| `despesas` | fato | 1 documento da cota parlamentar | `id_despesa` PK (hash), `id_deputado` FK, `ano`, `mes`, `tipo_despesa`, `valor_documento`, `valor_liquido`, `valor_liquido_api`, `tipo_lancamento` (despesa ou estorno) |
| `raw_api` | bruto | 1 etapa da extração × dia | (`data_carga`, `etapa`, `janela_inicio`) PK, `id_execucao`, janela, `registros`, `conteudo jsonb` (os registros como a API devolveu, com as páginas juntadas) |
| `alertas` | operação | 1 proposição crítica na fila de envio | `id_proposicao` PK/FK, `id_execucao` FK, `criado_em`, `enviado_em` |
| `pipeline_execucoes` · `dq_rejeicoes` · `ia_custos` | operação | 1 execução / regra / chamada | status, linhas carregadas, rejeições de qualidade, tokens e custo em US$ |

**Views de negócio:** `vw_proposicoes_semana`, `vw_top5_email`, `vw_kpi_tema_semana`, `vw_partido_votacoes`, `vw_deputado_atividade`.
**Views públicas do dashboard** (únicas liberadas para a chave do navegador): `dash_*`, com a coluna `periodo` (30 ou 90 dias), em [`sql/04_dashboard_publico.sql`](sql/04_dashboard_publico.sql).
DDL completo: [`sql/01_schema.sql`](sql/01_schema.sql) · taxonomia e views: [`sql/02_temas_e_views.sql`](sql/02_temas_e_views.sql).

## 5. Decisões e por quê

| Decisão | Por quê |
|---|---|
| **Filtrar 5 tipos normativos** (PL, PLP, PEC, MPV, PDL) | Na exploração, ~93% das proposições não eram normas novas: pareceres, substitutivos, requerimentos, emendas (551 normativas de 7.813 entre 16/11 e a manhã de 15/12/2026). O filtro corta ruído e custo de IA |
| **Votações só do Plenário** | É onde se decide. Das 333 votações em 30 dias, só 35 (11%) foram nominais; as simbólicas respondem **404 ou lista vazia** em `/votos`, e isso é "sem dados", não erro. O placar na descrição ("Total: 490") separa as duas coisas: se ele existe e vieram menos votos, conta como falha |
| **Bruto salvo antes do tratamento, etapa por etapa** | Cada etapa da extração grava os registros sem transformação (páginas consolidadas, sem os envelopes de paginação) assim que termina, em arquivo (`data/raw/<data>/`, que vira artefato do Actions mesmo se a execução falhar) e na tabela **`raw_api`** do Supabase (camada bruta permanente). Se der erro no meio, as etapas concluídas são preservadas e só a que estava em andamento é refeita: `pipeline.py --retomar` continua de onde parou e `--pular-extracao` refaz o tratamento sem chamar a API |
| **Upsert idempotente** (`ON CONFLICT DO UPDATE`) | A execução diária reprocessa uma janela de 3 dias e atualiza a situação das proposições. Só funciona se a chave for **estável**: veja a linha abaixo |
| **Despesas: chave natural estável** (achado da auditoria) | A API não tem id de despesa. A 1ª versão fazia um hash com o valor e com colunas cujo tipo variava entre cargas (`1` × `1.0`), e **1.074 despesas foram gravadas duas vezes**. Corrigido: hash só de deputado + código do documento + parcela, normalizados como inteiro. Na carga de 3 meses apareceram poucos lançamentos legítimos que dividem essa combinação; por isso o id final é a chave base mais um hash do conteúdo do lançamento (todos os campos publicados), que não depende de nenhum outro lançamento. As duplicatas foram apagadas e os 30 dias recarregados |
| **Despesas: valor absoluto + original guardado** | A regra "valores monetários positivos" pegou **98% das despesas**. Investigando, vimos que a API publica `valorLiquido = −valorDocumento` (convenção de sinal), e não dados inválidos. Normalizamos e mantivemos `valor_liquido_api` para auditoria |
| **Despesas: estornos entram como estorno** (achado da carga de 3 meses) | Passagens aéreas canceladas vêm com `valorDocumento` negativo. Rejeitá-las inflava o gasto. Agora viram `tipo_lancamento = 'estorno'` com valor negativo (uma *check constraint* garante o sinal). Nos painéis, a **contagem** de documentos considera só as despesas e o **valor** é líquido (despesas menos estornos): **812 estornos, −R$ 1,2 milhão** em 5 meses de despesas. Telefonia vem com código de documento 0; nesses casos a chave usa o número do documento. Cada mês recebido de um deputado substitui o anterior, então um lançamento que a Câmara corrigiu não fica duplicado |
| **Partido na data do voto** no fato `votos` | Para analisar "como o partido X votou", vale o partido no dia, não o atual |
| **Embeddings como primeira leitura de toda proposição** | São consistentes (mesmo texto, mesmo tema), custam frações de centavo, a **margem** mede a dúvida e o vetor fica salvo no pgvector para busca semântica futura |
| **LLM nos casos sensíveis (mais da metade da base)** | O embedding sozinho errava onde custa caro: acordo internacional caía em "Trabalho" com margem de 0,003. Por isso o LLM decide quando há tema crítico entre os 3 mais próximos, quando a ementa traz um sinal de matéria crítica, e nos quase empates (margem abaixo de 0,03), sem poder inventar tema. No tema crítico são duas opiniões e um árbitro: medido em 150 casos difíceis contra a resposta do gpt-4.1, uma opinião só perdia de 12 a 16 críticas; as duas com árbitro, 8 |
| **Mesma matéria, mesmo tema** (achado da auditoria externa) | Classificadas uma a uma, 17 propostas contra a mesma portaria tinham 4 temas. Agora textos quase iguais ou que sustam o mesmo ato formam um grupo, com o tema da maioria (no empate, o crítico) |
| **Resumo por LLM só em tema crítico + top 20 da semana** | É o que vai no e-mail. O ranking do top 20 é calculado **só dentro da última semana**. Resumir homenagem a município seria "teatro de IA" |
| **Taxonomia versionada e reclassificação** | Mudou a descrição de um tema em `sql/02`? O embedding daquele tema é zerado, gerado de novo e **todas** as proposições são reclassificadas, reaproveitando os vetores do pgvector (sem novo custo de embedding). Também dá para forçar com `pipeline.py --reclassificar` |
| **Alerta sem perder nenhum (entrega pelo menos uma vez)** (achado da auditoria externa) | A 1ª versão filtrava "entrou nas últimas 20 h" com limite de 15, o que podia perder ou repetir alerta. Agora o pipeline põe cada proposição crítica dos últimos 30 dias (a partir de 07/12/2026, primeiro dia coberto pelos alertas), inclusive a que virou crítica depois, na fila **`alertas`**, cuja chave é a proposição (entra em **um** lote só, ligado à execução). O n8n envia, sem limite, tudo o que tem `enviado_em` nulo e, depois do e-mail, marca `enviado_em` só nas proposições que foram nele. O estado da entrega fica **no banco** (não no n8n): reimportar o workflow ou perder o estado não perde nem repete alerta, e um dia com e-mail falho é recuperado no seguinte. Para isso o fluxo diário usa o usuário `n8n_bussola`, que lê o necessário e só pode escrever a coluna `alertas.enviado_em`. A garantia é **pelo menos uma vez**: se o Gmail aceitar o e-mail e a marcação falhar logo depois, os mesmos itens saem de novo no dia seguinte (repetir é preferível a perder). O workflow roda uma vez por dia, sem execuções concorrentes |
| **O n8n acompanha a execução que ele disparou** (achado da auditoria externa) | O n8n gera um id por disparo e manda no `workflow_dispatch`; o pipeline grava esse id em `pipeline_execucoes.disparo`. O n8n consulta o status **daquela** execução a cada 3 minutos, por até 45 minutos (o limite do job). Disparo recusado pelo GitHub, erro ou falta de resposta caem no e-mail de aviso |
| **Falha da API não some** | Chamadas que falham mesmo após novas tentativas vão para `dq_rejeicoes`. Acima de 5% em qualquer etapa, a execução para com status `erro` e o n8n manda o e-mail de falha |
| **Relevância por regra transparente** | Tipo (PEC 40 · MPV 35 · PLP 30 · PL 20 · PDL 10) + urgência (+20) + tema crítico (+25) + similaridade com o tema × 15 (na prática, 5 a 10 pontos). O cliente entende por que algo está no topo |
| **n8n Cloud + GitHub Actions** | O n8n Cloud não executa Python; ele dispara o Actions via API às 06h, acompanha o status no banco e envia os e-mails |
| **RLS ligado em todas as tabelas** | O Supabase expõe o schema `public` via REST; sem policy, nada sai pela chave pública |

## 6. Prompts da camada de IA

Cada bloco traz só o texto do prompt. O que o código junta a ele (a ementa, as palavras-chave, a lista de temas) está explicado logo abaixo.

**Resumo executivo**, escrito pelo `gpt-4.1-mini`:
```text
Você é analista sênior de relações governamentais na consultoria Bússola Pública.
Quem vai ler o seu resumo é um executivo de empresa regulada, que tem 30 segundos para decidir se aquilo afeta o negócio dele.

Preciso que você resuma a proposição abaixo em 2 linhas curtas, em português simples, sem juridiquês.
Comece cada linha com estes rótulos, nesta ordem, e não escreva mais nada:
O que muda: o que a proposta faz na prática.
Quem é afetado: os setores, empresas ou públicos atingidos.

Tome estes cuidados, porque o cliente decide com base no que você escrever:
- Use só o que está no texto. Se faltar informação, escreva "não informado". Em vez de contar ("três ministérios"), diga quais são.
- Quando a ementa não deixar claro o efeito, diga isso e não escolha um lado. Por exemplo: "altera a Lei X para excluir benefícios do
  setor Y" pode ser acabar com os benefícios ou protegê-los de um corte. Nesse caso, escreva "altera a Lei X quanto a benefícios do
  setor Y; a ementa não diz se eles acabam ou se ficam fora de uma regra".
- Se a ementa só "dispõe sobre" ou "trata de" um assunto, diga que a proposta trata dele. Não afirme que ela obriga, proíbe, cria
  cobrança ou isenta. Por exemplo: "Dispõe sobre a incidência de imposto sobre X" vira "trata da incidência de imposto sobre X; a ementa
  não diz se passa a cobrar".
- Se a regra vale só para um grupo ou uma condição (só criança adotada, por exemplo), deixe isso claro nas duas linhas.
- Preste atenção em quem recebe o benefício: crédito ou isenção na compra é de quem compra, não de quem vende. E "incluir na isenção"
  quer dizer passar a isentar.
- Regulamentar um artigo da Constituição não é alterar a Constituição.
- Mantenha o termo técnico da ementa quando outra palavra mudaria o sentido ("intervalo de tolerância" não é prazo).
- Em "Quem é afetado", fique nos públicos ligados ao que a ementa diz. Não acrescente órgão ou grupo que ela não cita nem dá a entender.
- Se as palavras-chave mostrarem de que assunto é a lei alterada, diga qual é.
- Se a proposta suspende um ato do governo, diga o que deixa de valer, sem supor as consequências.
```
Depois do texto vão os dados da proposição: tipo, número e ano, tema, ementa e palavras-chave da Câmara.

A terceira linha, **Status**, não é do LLM: sai de uma regra fixa (`linha_status`, notebook 04) a partir do tipo, da situação, do regime e do órgão, e é recalculada em toda carga. Quando o LLM a escrevia, chegou a dizer "acompanhar para sanção" num projeto recém-apresentado.

**Confirmação de tema crítico**: duas opiniões do `gpt-4.1-mini`, com o mesmo prompt e finais diferentes. Na primeira, o final é só "Responda só com o número do tema."; na segunda, o modelo descreve a matéria antes, como abaixo. Se discordam, o `gpt-4o` decide, com o segundo final. Roda sempre que um tema crítico está entre os 3 mais próximos, ou a ementa traz um sinal de matéria crítica (crédito no orçamento, regra fiscal, exercício de profissão, conselho profissional, risco ocupacional, piso, telecomunicações):
```text
Você é especialista em processo legislativo e vai classificar proposições da Câmara por tema.
Escolha sempre pelo assunto principal, ou seja, por aquilo que a norma passa a regular. Não se deixe levar pelo meio usado
nem por uma palavra que só aparece de passagem.

Estes são os temas que mais geram dúvida. Separe assim:

Tributário e Fiscal: quando o centro é um tributo (alíquota, isenção, benefício de tributo), o Simples Nacional, o enquadramento de
MEI, o orçamento ou a dívida pública. Abertura de crédito extraordinário, suplementar ou especial é orçamento e fica aqui, não importa
qual ministério recebe o dinheiro. Regras fiscais e de gestão fiscal também (LC 200, Lei de Responsabilidade Fiscal, metas e limites de
despesa). Não é tributário: taxa de concurso, tarifa de serviço, emolumento de cartório e gratificação.

Trabalho e Emprego: relações de trabalho em geral, regulamentação de profissão (quem pode exercer, registro, atribuições) e piso
salarial ou de plantão, seja qual for a área da profissão. Concurso público, carreira, cargo e gratificação de servidor vão para
Administração Pública e Política.

Tecnologia e Inovação: quando o centro é tecnologia, dados, internet, pesquisa ou uma regra que permite, limita ou proíbe o uso de
inteligência artificial, em qualquer setor. Telecomunicações entram aqui, menos outorga de rádio e TV. Não basta a norma citar uma
plataforma ou um sistema: venda, aposta, investimento, correio, censo, sigilo bancário, acesso à informação e gasto com publicidade
ficam no tema da própria matéria.

Homenagens e Datas Comemorativas: homenagem, título, nome de lugar ou criação de dia, semana ou mês, seja qual for o assunto da data.
Norma que regula uma atividade não fica aqui.

Responda em duas linhas:
MATÉRIA: o que a norma passa a regular, obrigar ou proibir, em até 20 palavras
TEMA: só o número do tema
```
Antes da instrução final entram a lista dos 15 temas, numerados e com a descrição de cada um, a ementa e as palavras-chave.

Depois, proposições quase idênticas (cosseno de 0,95 ou mais) ou que sustam o mesmo ato formam um grupo, que fica com o tema da maioria; no empate, com o crítico. Por último, três regras fixas corrigem casos em que o LLM contrariou o próprio critério: norma que proíbe ou regula o uso de inteligência artificial é Tecnologia, norma que altera a Lei Geral de Telecomunicações também, e censo não é (`tema_por_regra`).

**Desempate de tema**, pelo `gpt-4o-mini`, quando não há tema crítico em disputa e a margem é menor que 0,03:
```text
Qual destes temas descreve melhor a proposição?
Responda APENAS com o nome exato de uma das opções ou, se nenhuma descrever o assunto, NENHUMA.
```
Com ele vão a ementa, identificada como de uma proposição legislativa brasileira, e os 3 temas mais parecidos.

Se nenhuma das três servir, a segunda pergunta vai com a ementa e os 15 temas numerados:
```text
Qual tema descreve melhor o assunto principal? Escolha obrigatoriamente um.
Responda APENAS com o número.
```

**Checagem de fidelidade do resumo**, com `gpt-4o` (outro modelo, e não o que escreveu), antes de publicar:
```text
Você confere resumos antes de irem para clientes. Compare o RESUMO com a FONTE.
Responda INVENTA: <o trecho> só se o resumo afirmar um FATO que a fonte não traz: número, valor, percentual, prazo, data,
nome de lei, órgão ou programa, ou um efeito concreto que a ementa não descreve; se trocar uma condição ou o alcance da
ementa (ex.: a ementa fala de quem JÁ TEM imóvel herdado e o resumo fala do imóvel herdado em si; a ementa fala de criança ADOTADA e o resumo fala de crianças); se trocar quem recebe o benefício (ex.: a ementa dá crédito a quem COMPRA de
coletores e o resumo dá o crédito aos coletores); se disser que altera a Constituição quando a ementa a REGULAMENTA; se trocar um termo técnico
por outro de sentido diferente (ex.: "intervalo de tolerância" da meta por "prazo"); se afirmar a direção de um efeito
que a ementa deixa em aberto (ex.: a ementa diz "altera a lei X para excluir incentivos", sem dizer de quê, e o resumo diz que os
incentivos acabam; a ementa "dispõe sobre a acessibilidade de aplicativos" e o resumo diz que "obriga os aplicativos"); ou se apontar como afetado um público
sem relação com o assunto da ementa.
São permitidos e NÃO contam como invenção: inferir na linha "Quem é afetado" os públicos diretamente ligados ao assunto
da ementa (ex.: ementa sobre jornada de trabalho → empregadores e trabalhadores) e "não informado".
Caso contrário responda FIEL. Responda numa linha só.
```
Depois do texto vão a fonte (proposição, tema, ementa e palavras-chave) e o resumo a conferir.

**Configuração dos modelos** (fica no código, fora do texto do prompt):

| Uso | Modelo | Temperatura | Limite de resposta (tokens) |
|---|---|---:|---:|
| Resumo executivo | `gpt-4.1-mini` | 0,2 | 220 |
| Tema crítico, 1ª opinião (só o número) | `gpt-4.1-mini` | 0 | 5 |
| Tema crítico, 2ª opinião (com a matéria) | `gpt-4.1-mini` | 0 | 90 |
| Tema crítico, árbitro | `gpt-4o` | 0 | 90 |
| Desempate de tema | `gpt-4o-mini` | 0 | 20 |
| Checagem do resumo | `gpt-4o` | 0 | 60 |

**Revisão dos dois primeiros prompts (15/12/2026, noite).** O do resumo e o do tema crítico foram reescritos em linguagem mais natural, com as mesmas regras. Antes da troca, rodei o texto antigo e o novo nas mesmas proposições:

| Comparação | Prompt anterior | Prompt atual |
|---|---:|---:|
| Resumos aprovados na primeira tentativa, em 100 | 97 | 97 |
| Mesma decisão de "é tema crítico?" que a gravada no banco, em 120 (metade, casos difíceis) | 119 | 116 |

Entre si, os dois concordam em 117 de 120. A diferença são casos de fronteira, como um projeto sobre bombeiros civis (Trabalho ou Segurança). Em ementas que só "dispõem sobre" um assunto, o atual é um pouco mais cauteloso. Os resumos publicados antes da troca e a avaliação da seção 8 são do texto anterior; o atual vale para os resumos escritos desde a noite de 15/12/2026.

**Embeddings:** `text-embedding-3-small` sobre `ementa + keywords` (proposições) e `"nome: descrição"` (temas).

## 7. Como rodar

> **Guia completo, com o resultado esperado em cada etapa:** [`docs/como-replicar.md`](docs/como-replicar.md). Vai de avaliar sem instalar nada até ter banco, automação e portal próprios. Abaixo, o resumo.

```bash
git clone https://github.com/GabrAssis/bussola-publica.git && cd bussola-publica
python -m venv .venv                                   # Python 3.12
source .venv/Scripts/activate                          # Git Bash · PowerShell: .venv\Scripts\Activate.ps1 · Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt -c requirements.lock
python -m ipykernel install --user --name python3
cp .env.example .env                                   # (no cmd: copy) preencha DATABASE_URL e OPENAI_API_KEY
```

| Comando | O que faz |
|---|---|
| `python pipeline.py --dias 7 --amostra 10` | Primeira execução: 7 dias de dados e IA em só 10 proposições (mede o custo) |
| `python pipeline.py --dias 30` | Carga completa de 30 dias |
| `python pipeline.py --pular-extracao` | Reprocessa o último JSON bruto sem chamar a API. Recusa bruto mais velho que o banco (`--forcar` passa por cima) |
| `python pipeline.py --retomar` | A extração caiu no meio? Reaproveita as etapas já salvas no dia e só busca o que falta |
| `python pipeline.py --reclassificar` | Reclassifica o tema de todas as proposições contra a taxonomia atual |
| `pip install notebook && jupyter notebook notebooks/` | Roda etapa por etapa, lendo as explicações (também abre no VS Code) |

O banco nasce do repositório: o `pipeline.py` aplica `sql/*.sql` antes de registrar a execução (por isso até a primeira fica em `pipeline_execucoes`), e todos os scripts são idempotentes.

**Automação:** rode `python scripts/criar_usuario_n8n.py` (cria o usuário `n8n_bussola`, senha só no `.env`), importe os dois JSON de [`n8n/`](n8n/) no n8n e crie as credenciais: Postgres com `n8n_bussola` (os dois fluxos: lê e marca `alertas.enviado_em`), Gmail e Header Auth `Authorization: Bearer <token GitHub fine-grained com Actions: write só neste repositório>`. Troque também, nos dois JSON, o destinatário `SEU_EMAIL@exemplo.com` e, no nó **Dispara pipeline**, a URL do repositório pela do seu fork. Depois ative os dois fluxos.
No GitHub, cadastre os Secrets `DATABASE_URL` e `OPENAI_API_KEY`.

**Geradores:** os notebooks e os fluxos do n8n são gerados por script, para manter as explicações e o código num só lugar. Para mudar um notebook, edite o gerador e rode de novo:

| Comando | O que gera |
|---|---|
| `python scripts/gerar_notebooks.py notebooks` | Os 6 notebooks comentados (sem saídas; o `05_indicadores` executado volta com `git checkout notebooks/05_indicadores.ipynb`) |
| `python scripts/gerar_n8n.py n8n` | Os 2 JSON de workflow do n8n, com credenciais e e-mail de exemplo |
| `python scripts/exportar_portal.py` | Os dados do portal (`docs/data/`): cópia das views do dashboard e dicionário do banco |

**Testes:** `python -m unittest discover -s tests` (62 testes, sem API nem chaves). Um deles cria o projeto num **PostgreSQL vazio** e confere esquema, gravação, carga repetida sem duplicar e views: roda no GitHub, e na sua máquina só com um banco local de teste ([como](docs/como-replicar.md#b-rodar-os-testes)). Os outros cobrem a recuperação de cargas ([`recuperacao.py`](recuperacao.py)), inclusive 300 históricos aleatórios, as regras de execução do `pipeline.py`, a paginação do notebook 02, o id das despesas, a proteção contra resposta vazia, a máscara de CPF e a escolha das votações a reconciliar, a listagem incompleta (03) e as regras de quando e como o LLM decide o tema (04). O que cada arquivo garante, as auditorias e os incidentes estão em [`docs/qa.md`](docs/qa.md). Rodam no GitHub a cada push ([`testes.yml`](.github/workflows/testes.yml)). Não cobrem a qualidade das respostas da IA, que é medida à parte.

## 8. Limitações conhecidas

- A IA lê a **ementa**, não o inteiro teor (PDF). Ementas vagas geram resumos com "não informado", e isso é intencional: o prompt proíbe inventar.
- **Qualidade da IA:** avaliada por um LLM juiz (`gpt-4.1`, diferente dos modelos do pipeline) numa amostra estratificada por faixa de margem e tema crítico (180 proposições), com resultado ponderado pelo peso real de cada faixa na base e intervalo de confiança de 95% ([`docs/avaliacao_ia.md`](docs/avaliacao_ia.md), `python scripts/avaliar_ia.py`). Em 15/12/2026: tema aceitável em 98% da amostra (concordância exata de 83%: 98% na margem alta, 83% na média e 68% nos quase empates; o juiz oscila alguns pontos entre rodadas) e 38 de 40 resumos sorteados sem afirmação fora da fonte (IC 95%: 83% a 99%), por um juiz mais rígido que a checagem do pipeline. Nos temas críticos, com o juiz lendo as mesmas regras do projeto, a precisão foi de 94% (IC 95%: 87% a 97%) e a cobertura de 74% (IC 95%: 56% a 84%); sem as regras, 82% e 94%. Ou seja: cerca de 1 alerta em 18 é discutível, e cerca de 1 proposição crítica em 4 pode ficar de fora. Nas duas rodadas anteriores do mesmo dia, a cobertura foi de 84% e 77%: a diferença cabe na margem de erro. A medição é anterior à carga das 18h06, que já corrigiu dois dos casos apontados (PL 5544 e PL 5771/2026). É avaliação automática, não rodada humana (a planilha para revisão por pessoas está em [`docs/revisao_resumos.csv`](docs/revisao_resumos.csv), ainda não preenchida); a margem baixa (`tema_margem`) segue como ponto de partida para conferência por amostragem.
- A carga diária confere a situação de todas as proposições dos últimos 30 dias (às segundas, dos últimos 90) e das que tramitaram nos 3 dias da janela: a Câmara às vezes muda a situação sem registrar tramitação. Mais antigas que isso só mudam numa recarga maior.
- **Votações × proposições:** a proposição votada sai do prefixo do id da votação (`votacoes.id_proposicao_votada`). Não há chave estrangeira porque a maioria das votações é de proposições de anos anteriores, fora do escopo do banco.
- **Situação mostrada:** a API informa o último ato administrativo, que pode ser "Pronta para Pauta" mesmo depois da aprovação. Quando a tramitação diz que a matéria saiu da Câmara, `situacao` mostra isso e `situacao_api` guarda o texto original. Se a matéria voltar do Senado, a situação só muda quando houver nova votação em Plenário.
- As despesas seguem o mês de competência da cota, e não a data do documento. Notas chegam até 90 dias depois: a carga diária refaz o mês anterior e, uma vez por semana (na segunda ou, se ela falhar, até uma fechar completa), os três anteriores. Os meses recentes sempre crescem um pouco.
- **Substituição do mês de despesas:** só acontece quando o deputado × mês veio com todas as páginas e nenhuma linha foi barrada na validação e o que veio é plausível perto do que já temos (mês que volta vazio nunca apaga). Caso contrário o mês só recebe upsert e nada é apagado. As despesas são buscadas para todos os deputados da legislatura, não só os em exercício hoje.
- **Detalhe da proposição que falha:** situação, regime e palavras-chave já gravados são preservados (a carga não grava nulo por cima) e o detalhe é buscado de novo na execução seguinte.
- **Tema entre uma etapa e outra:** quando a Câmara muda a ementa, a carga grava o texto novo e a etapa de IA, logo depois, refaz o tema. Se a IA falhar nesse intervalo, o dashboard mostra o tema antigo até a carga seguinte; o alerta não sai, porque o n8n só envia depois de uma carga com sucesso.
- **Mês de despesa suspeito isolado:** até 5 casos de deputado × mês que voltam muito menores que o banco não tornam a carga parcial, porque podem ser correção real da Câmara. Nada é apagado, os casos ficam em `dq_rejeicoes` e o mês é buscado de novo nas cargas seguintes.
- **Resumo desatualizado:** quando situação, regime, ementa ou tema mudam depois do resumo, as views e os e-mails mostram a ementa no lugar dele até o resumo ser refeito.
- **Custo da IA:** cada chamada paga vai primeiro para `execucoes/<id>/ia_chamadas.jsonl` (artefato do Actions) e depois para `ia_custos`. Se o banco falhar depois da chamada, o gasto continua no arquivo e pode ser conferido no painel da OpenAI.
- **Chave das despesas:** o id é deputado + código do documento + parcela + um hash do conteúdo do próprio lançamento; surgir ou sumir outro lançamento com a mesma chave base não altera o id. Se a própria Câmara corrigir um lançamento que colide, ele ganha id novo: num mês completo a substituição transacional remove a versão antiga; num mês incompleto as duas convivem até a próxima carga completa daquele mês.
- **Recuperação de cargas:** cada carga completa fecha os dias da janela dela, menos o último (visto só até a hora da carga); carga parcial reabre os dela. A próxima carga automática começa no primeiro dia aberto. Pendência acima de 90 dias é buscada em blocos de 90, alternados com a janela recente, para uma falha antiga não bloquear os dados de hoje.
- **Votos:** numa votação que voltou com a lista completa, voto retirado ou corrigido na origem também sai do banco. Se a lista voltar vazia, os votos existentes são mantidos. Se a descrição da votação traz placar e vieram menos votos que o total, a chamada conta como falha e a carga fica parcial. O mesmo vale para proposição sem nenhum autor.
- **API que responde "vazio" ou com lista velha:** acontece com sucesso (HTTP 200) e fica presa ao **endereço exato** da consulta. Por isso uma lista menor que o esperado é pedida de novo em outras duas URLs, e fica a maior (`get_paginado`, notebook 02). Se ainda assim o mês vier vazio ou com menos da metade do que já existe, nada é apagado; com mais de 5 casos, a carga fica parcial. A história desse incidente está em [`docs/qa.md`](docs/qa.md).
- **Rejeições de qualidade:** linha com campo obrigatório vazio, data impossível ou deputado desconhecido não entra, aparece em `dq_rejeicoes` com até 20 ids e conta em `rejeitadas_revisar` na execução. Não reabre a janela, porque buscar de novo traria o mesmo dado inválido.
- **Camada bruta:** `raw_api` guarda os registros (campo `dados` de todas as páginas, juntados), não os envelopes de paginação, e é consolidada por dia: reexecutar no mesmo dia substitui. Cada execução fica como artefato do Actions por 14 dias, menos o bruto das despesas (grande; está em `raw_api`).
- **Indicador de velocidade:** mede só proposições trazidas pela carga automática da manhã, com janela curta (até 4 datas civis). O valor medido só aparece a partir de 30 proposições; ainda **não há amostra suficiente**, e ela se forma com os dias de operação. Até lá, o cartão mostra uma **estimativa**, identificada como tal: a mediana entre o horário real de cada apresentação e a próxima carga das 6h, mais 10 minutos de execução. Ela supõe carga todos os dias e a API sem atraso. As "horas de leitura poupadas" são **estimativa** (premissa de 6 min por proposição), não tempo medido.
- **Cron de segurança:** se o n8n estiver fora do ar às 6h, o cron do Actions cobre a **carga**, com três horários (6h30, 9h07 e 10h30; com a carga do dia completa, não fazem nada). O GitHub não garante esses horários: pode atrasar ou descartar o disparo. Se nenhum rodar, a próxima carga automática busca o período que faltou; os alertas ficam na fila (`enviado_em` nulo) e saem na próxima execução do n8n com sucesso.
- **Status da operação (15/12/2026, 17h):** os dois fluxos estão **importados e ativos** no n8n Cloud (diário às 6h, radar às segundas 8h). Cargas pelo relógio do n8n até agora, todas em 15/12/2026:
  - **42, às 6h:** sucesso em 3 minutos, mas **parcial** (20 chamadas da API com resposta vazia). A causa foi corrigida no mesmo dia.
  - **52, às 15h30:** **erro** na etapa de IA, porque a conta da OpenAI ficou sem créditos. Extração e carga já estavam gravadas, e o aviso de falha saiu por e-mail.
  - **56, às 16h35:** **sucesso completo**, com 0 falhas de API, em 6 minutos.

  As das 15h30 e 16h35 usaram uma regra temporária de horário no n8n, criada para verificar a operação no mesmo dia; o horário normal é o das 6h. O cron de segurança do GitHub ainda não disparou nenhuma vez: em 15/12 falharam os horários das 6h30, 9h07 e 10h30 (os dois últimos criados no mesmo dia). O radar semanal também saiu pelo relógio em 15/12, às 16h50, com outra regra temporária; o primeiro no horário normal será na segunda, 21/12, às 8h. As duas regras temporárias já foram retiradas. O n8n Cloud está em período de teste, que termina por volta de 28/12/2026: para a operação seguir depois disso, é preciso assinar um plano ou hospedar o n8n e importar os mesmos JSON. Todas as outras execuções são testes ou cargas manuais. O botão de teste do n8n gera id `n8nteste-…`, que não conta como carga automática. A tabela `pipeline_execucoes` mostra a origem de cada uma, e os incidentes estão em [`docs/qa.md`](docs/qa.md).
- **Falhas pontuais da API:** acima de 5% numa etapa a execução para com erro. Abaixo disso a carga segue como **parcial** (`falhas_api` no registro da execução e o detalhe em `dq_rejeicoes`), e a próxima execução automática amplia a janela desde a última carga completa para buscar de novo o que falhou.
- **Resumos da IA:** o LLM escreve "o que muda" e "quem é afetado"; a linha "Status" é regra fixa. O texto do LLM passa por duas travas antes de publicar (formato e checagem de fidelidade por outro modelo, mais regras fixas contra contagem que a ementa não traz e condição da ementa que sumiu); recusado, é escrito mais uma vez com o motivo. A checagem também é automática: reduz, mas não elimina, o risco de afirmação fora da fonte; o e-mail traz o link da proposição para conferência.
- **Dependências:** as diretas estão fixadas em `requirements.txt` e todas as transitivas em `requirements.lock` (usado como *constraints* no Actions: `pip install -r requirements.txt -c requirements.lock`).
- O histórico do Git tem commits próximos no tempo: o projeto foi construído em sessões concentradas. Os commits não foram reescritos depois.
- O diagrama da arquitetura está em **Excalidraw** ([`docs/arquitetura.excalidraw`](docs/arquitetura.excalidraw): abra em excalidraw.com, menu *Abrir*) e também em **Mermaid**, que renderiza no próprio GitHub.

## 9. Próximos passos

- **Mais fontes:** Senado Federal e Diário Oficial da União, para acompanhar a norma até virar lei.
- **Perfil por cliente:** cada cliente escolhe seus temas críticos, e o alerta passa a ser personalizado.
- **Busca semântica:** "me mostre proposições parecidas com esta" usando os vetores já salvos no pgvector.
- **Análise livre** por quem não programa: ligar uma ferramenta de BI (Metabase ou Looker Studio) às views que hoje alimentam o dashboard.
- **A mesma arquitetura em dado privado:** contratos, PDFs e e-mails internos de uma empresa. Muda a fonte, e o ETL com classificação semântica continua igual.
