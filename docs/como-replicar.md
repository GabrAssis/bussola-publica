# Como avaliar e replicar o projeto

Passo a passo, com o resultado esperado em cada etapa. Escolha até onde quer ir:

| Caminho | Precisa de | Tempo |
|---|---|---|
| [A. Avaliar sem instalar](#a-avaliar-sem-instalar) | Navegador (e, se quiser, um cliente de banco) | 10 minutos |
| [B. Rodar os testes](#b-rodar-os-testes) | Python 3.12 e Git | 5 minutos |
| [C. Replicar do zero](#c-replicar-do-zero) | Conta no Supabase e na OpenAI | cerca de 1 hora |
| [D. Ligar a automação](#d-ligar-a-automação) | Conta no GitHub, no n8n e no Gmail | cerca de 1 hora |

No fim: [o que foi pedido e onde conferir](#o-que-foi-pedido-e-onde-conferir) e [problemas comuns](#problemas-comuns).

---

## A. Avaliar sem instalar

| Passo | O que fazer | O que deve aparecer |
|---|---|---|
| 1 | Abrir a [apresentação](https://gabrassis.github.io/bussola-publica/slides.html) | 6 slides: problema, solução, IA, demonstração, resultados e próximos passos |
| 2 | Abrir o [dashboard](https://gabrassis.github.io/bussola-publica/#dashboard) | Gráficos e indicadores lidos do banco na hora, com botão de 30 dias ou 3 meses |
| 3 | Conectar no banco com os dados de [Como acessar o banco](../README.md#-como-acessar-o-banco-somente-leitura) (DBeaver, pgAdmin ou `psql`) | Conexão aceita, com o usuário `leitor`, que só consulta |
| 4 | Rodar as consultas abaixo | Os resultados ao lado de cada uma |
| 5 | Abrir os [notebooks](../notebooks/) 01 e 05 no GitHub | Código explicado bloco a bloco, com as saídas |
| 6 | Abrir a aba [Actions](https://github.com/GabrAssis/bussola-publica/actions) | `testes` verde no último commit e as execuções do `pipeline-diario` |

```sql
-- Período e volume: pelo menos 30 dias (são 3 meses de proposições)
select min(data_apresentacao)::date, max(data_apresentacao)::date, count(*) from proposicoes;

-- A IA dentro do banco: tema, similaridade de cosseno e resumo em 3 linhas
select p.identificacao, t.nome, p.tema_similaridade, p.resumo_executivo
from proposicoes p join temas t using (id_tema)
where p.resumo_executivo is not null order by p.relevancia desc limit 5;

-- Nenhuma proposição sem tema nem repetida: deve dar 0 e 0
select count(*) filter (where id_tema is null), count(*) - count(distinct id_proposicao) from proposicoes;

-- Todas as cargas, inclusive as que falharam
select id, origem, status, iniciado_em, finalizado_em - iniciado_em as duracao, erro from pipeline_execucoes order by id desc;

-- Quanto a IA custou, por etapa
select etapa, modelo, sum(custo_usd) from ia_custos group by 1, 2 order by 3 desc;

-- Deve ser recusado: o usuário não altera nada
update proposicoes set ementa = 'x';
```

## B. Rodar os testes

```bash
git clone https://github.com/GabrAssis/bussola-publica.git && cd bussola-publica
python -m venv .venv                          # Python 3.12
source .venv/Scripts/activate                 # Git Bash · PowerShell: .venv\Scripts\Activate.ps1 · Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt -c requirements.lock
python -m ipykernel install --user --name python3
python -m unittest discover -s tests
```

**Deve aparecer:** `Ran 62 tests` e `OK (skipped=1)`. Não precisa de banco, API nem chave. A instalação levou 1min35 num clone limpo.

O teste pulado é o que cria o projeto num **banco vazio**. O GitHub roda esse também, a cada push. Para rodar na sua máquina, com Docker:

```bash
docker run -d --name bussola-teste -e POSTGRES_PASSWORD=descartavel -p 127.0.0.1:55432:5432 pgvector/pgvector:pg17
sleep 10                                      # o banco leva alguns segundos para aceitar conexão
export BANCO_DE_TESTE_URL=postgresql://postgres:descartavel@127.0.0.1:55432/postgres   # PowerShell: $env:BANCO_DE_TESTE_URL="..."
python -m unittest discover -s tests          # agora sem nenhum teste pulado
docker rm -f bussola-teste
```

## C. Replicar do zero

### C1. Contas e chaves

1. **Supabase** (plano gratuito): crie um projeto, com uma senha de banco forte, e guarde-a. Em *Connect*, copie a conexão do tipo **Session pooler** (porta 5432).
2. **OpenAI:** crie uma chave de API numa conta com saldo. Um dólar deve bastar para a parte C (estimativa).
3. Faça a instalação da parte B e crie o `.env`:

```bash
cp .env.example .env        # no cmd: copy
```

Preencha só `DATABASE_URL` (a conexão do Supabase, com a sua senha) e `OPENAI_API_KEY`. O `.env` está no `.gitignore`: as chaves nunca vão para o GitHub.

### C2. Primeira carga, pequena

```bash
python pipeline.py --dias 7 --amostra 10
```

Traz 7 dias de dados e usa a IA em só 10 proposições por etapa, para medir o custo antes de liberar para todas.

**Deve aparecer:**

```
▶ 02_extracao.ipynb
✔ 02_extracao.ipynb
▶ 03_transformacao_carga.ipynb
✔ 03_transformacao_carga.ipynb
▶ 04_camada_ia.ipynb
✔ 04_camada_ia.ipynb
Pipeline sucesso (execução 1)
```

**Medido em 15/12/2026**, num clone limpo com um PostgreSQL vazio e a API real:

| O que conferir | Resultado do ensaio |
|---|---|
| Tempo | 10min48, quase tudo na extração |
| Proposições | 819. São mais que as de 7 dias porque a carga também confere todas as dos últimos 30 dias e as mais antigas que tramitaram na semana |
| Votações e votos | 74 e 5.960 |
| Despesas | 28.199, de 4 meses |
| Deputados e partidos | 649 e 21 |
| Proposições com tema e com resumo | 10 e 10 (a amostra) |
| Custo da IA | US$ 0,03 |
| Chamadas da API que falharam | 0 |
| Segunda carga sobre o mesmo bruto (`--pular-extracao --amostra 10`) | 41 segundos, com as mesmas 819 proposições e 28.199 despesas: nada duplicou. Mais 10 proposições ganharam tema e resumo |

Os seus números serão outros, porque a Câmara publica todo dia. O que deve se repetir: `sucesso`, todas as tabelas com dados e só a amostra com tema. A segunda carga é um bom jeito de conferir.


Onde olhar depois: `data/raw/` tem o JSON bruto de cada endpoint, salvo antes de transformar; `execucoes/1/` tem os notebooks executados, com as saídas; e o banco já tem todas as tabelas, porque o próprio `pipeline.py` as cria.

### C3. Carga completa

```bash
python pipeline.py --dias 30
```

**Deve aparecer:** `Pipeline sucesso (execução 2)`. A primeira carga de 30 dias deste projeto levou 12 minutos; a de 3 meses (`--dias 92`), de 11 a 25. O tempo depende de quanto a API da Câmara demora. A classificação da base e os resumos devem custar menos de US$ 1 (a etapa de IA mais cara até hoje, com toda a base de 3 meses reclassificada, custou US$ 0,82).

Confira no SQL Editor do Supabase:

```sql
select count(*), count(id_tema), count(resumo_executivo) from proposicoes;   -- os dois primeiros iguais
select regra, sum(qtd) from dq_rejeicoes group by 1;                         -- o que a validação barrou, e por quê
select sum(custo_usd) from ia_custos;
```

Rodar o mesmo comando de novo **não duplica nada**: a carga atualiza o que já existe.

### C4. Usuário de leitura (opcional)

Só para dar acesso de consulta a outras pessoas:

1. No SQL Editor do Supabase: `create role leitor login password 'uma-senha-para-divulgar';`
2. No README do seu fork, troque a linha `postgresql://leitor.…` pela do seu projeto, com essa senha.
3. Rode o pipeline: ele aplica as permissões e os limites de [`sql/03_usuario_leitor.sql`](../sql/03_usuario_leitor.sql).

O pipeline regrava, a cada carga, a senha que estiver no README, mas só se a linha for do seu projeto. Se você pular o passo 2, vale a senha que você criou no passo 1.

### C5. Portal próprio (opcional)

1. Em `docs/index.html`, troque `SUPABASE_URL` e `SUPABASE_KEY` pelos do seu projeto (*Project Settings → API Keys → Publishable key*). Essa chave pode ser pública: ela só enxerga as views `dash_*`.
2. Rode `python scripts/exportar_portal.py`, que atualiza os dados de reserva e o dicionário.
3. No GitHub: *Settings → Pages → Deploy from a branch → main, pasta /docs*.

**Deve aparecer:** o portal em `https://SEU_USUARIO.github.io/bussola-publica/`, com o dashboard lendo o seu banco.

## D. Ligar a automação

O n8n dispara o pipeline no GitHub Actions, espera terminar e envia os e-mails.

### D1. GitHub

1. Faça um **fork** do repositório e, na aba *Actions*, habilite os workflows.
2. Em *Settings → Secrets and variables → Actions*, crie `DATABASE_URL` e `OPENAI_API_KEY`.
3. Teste: *Actions → pipeline-diario → Run workflow*. **Deve aparecer:** execução verde, em 3 a 10 minutos.
4. Crie um token em *Settings → Developer settings → Fine-grained tokens*, só para esse repositório, com a permissão **Actions: Read and write**.

### D2. Usuário do n8n no banco

```bash
python scripts/criar_usuario_n8n.py
```

**Deve aparecer:** `Usuário n8n_bussola criado e permissões aplicadas.` A senha é gerada e gravada no seu `.env` (`N8N_DB_PASSWORD`), sem ser mostrada. Esse usuário lê quatro tabelas e duas views, e só altera uma coluna: a que marca o alerta como enviado.

### D3. n8n

1. Crie três credenciais:

| Credencial | Tipo no n8n | Dados |
|---|---|---|
| `Supabase Bússola (n8n)` | Postgres | Host e porta do Session pooler, banco `postgres`, usuário `n8n_bussola.ID_DO_SEU_PROJETO`, a senha do `.env` e SSL `require` |
| `GitHub token (Actions)` | Header Auth | Nome `Authorization`, valor `Bearer SEU_TOKEN` |
| `Gmail` | Gmail OAuth2 | Entrar com a conta que vai enviar |

2. Importe [`01_pipeline_diario_alerta.json`](../n8n/01_pipeline_diario_alerta.json) e [`02_radar_semanal_email.json`](../n8n/02_radar_semanal_email.json) (*Import from File*).
3. Em cada nó com aviso, escolha a credencial correspondente.
4. Nos nós de Gmail, troque `SEU_EMAIL@exemplo.com` pelo destinatário.
5. No nó **Dispara pipeline (GitHub Actions)**, troque `GabrAssis/bussola-publica` pelo seu fork.

### D4. Testar e ativar

| Teste | O que fazer | O que deve acontecer |
|---|---|---|
| Fluxo diário | *Execute workflow* | O Actions inicia na hora. O n8n confere a cada 3 minutos e, com sucesso, envia o alerta com as proposições críticas novas. Sem alerta pendente, termina sem e-mail |
| Falha | Trocar a URL do nó de disparo por um repositório que não existe e executar | Chega o e-mail de aviso de falha. Desfaça a troca depois |
| Radar semanal | *Execute workflow* | Chega o e-mail com as 5 mais relevantes da semana e o volume por tema |

Depois ative os dois fluxos: o diário roda às 6h e o radar às segundas, às 8h (horário de Brasília). O teste pelo botão não conta como carga automática. Para conferir a primeira de verdade:

```sql
select id, disparo, status, iniciado_em from pipeline_execucoes where origem = 'n8n' order by id desc;
```

---

## O que foi pedido e onde conferir

| Pedido do projeto | Onde está |
|---|---|
| **Etapa 1.** Explorar os endpoints, levantar hipóteses, escolher campos | [Notebook 01](../notebooks/01_exploracao_api.ipynb): as saídas da API, 5 hipóteses com a resposta dos dados e a tabela de campos usados e ignorados |
| **Etapa 2.** `requests`, paginação com `while`, `try/except`, JSON bruto antes de transformar | [Notebook 02](../notebooks/02_extracao.ipynb); o bruto fica em `data/raw/` e na tabela `raw_api` |
| **Etapa 3.** Pandas, validações, fatos e dimensões, carga no PostgreSQL | [Notebook 03](../notebooks/03_transformacao_carga.ipynb) e [`sql/01_schema.sql`](../sql/01_schema.sql); o que a validação barrou fica em `dq_rejeicoes` |
| **Etapa 4.** IA: temas por embeddings e resumo em 3 linhas; teste com 10 e custo medido | [Notebook 04](../notebooks/04_camada_ia.ipynb); colunas `id_tema`, `tema_similaridade` e `resumo_executivo`; tabela `ia_custos` |
| **Etapa 5.** Automação no n8n | [Os dois JSON](../n8n/) e os [prints das execuções](../README.md#automação-testada-n8n-15122026) |
| Repositório com README, prints, `.gitignore` e `requirements.txt` | [README](../README.md) |
| Banco com pelo menos 30 dias e acesso de leitura | [Como acessar o banco](../README.md#-como-acessar-o-banco-somente-leitura) |
| Documentação: diagrama, tabelas, decisões e prompts | README, seções [2](../README.md#2-a-solução), [4](../README.md#4-modelo-de-dados), [5](../README.md#5-decisões-e-por-quê) e [6](../README.md#6-prompts-da-camada-de-ia) |
| Apresentação executiva de até 6 slides | [Slides](https://gabrassis.github.io/bussola-publica/slides.html) |

O que ainda não está provado ou tem limite conhecido está em [Limitações](../README.md#8-limitações-conhecidas).

## Problemas comuns

| O que aparece | Causa provável | O que fazer |
|---|---|---|
| `could not translate host name` ou tempo esgotado ao conectar | Foi usada a conexão direta do Supabase, que só atende IPv6 | Usar a do **Session pooler**, porta 5432 |
| `password authentication failed` | Senha com caractere especial (`@`, `#`, `/`) na URL | Codificar o caractere (`@` vira `%40`) ou usar só letras e números |
| `insufficient_quota` na etapa 04 | A conta da OpenAI está sem saldo | Pôr saldo e rodar de novo: os dados já estão gravados, e só a IA pendente é refeita |
| `No such kernel named python3` | Faltou registrar o kernel | `python -m ipykernel install --user --name python3` |
| O PowerShell recusa o `Activate.ps1` | Política de execução do Windows | `Set-ExecutionPolicy -Scope Process RemoteSigned` e ativar de novo |
| A extração caiu no meio | API da Câmara instável | `python pipeline.py --retomar` continua de onde parou |
| Carga com sucesso e `falhas_api` maior que 0 | Parte das chamadas falhou: carga parcial | Nada. A próxima carga automática busca de novo o que faltou |
| O nó de disparo do n8n responde 401, 403 ou 404 | Token vencido, sem permissão ou repositório errado na URL | Conferir o token (Actions: Read and write) e a URL do fork |
| A carga do dia não rodou no horário de reserva do GitHub | O GitHub atrasa ou descarta agendamentos | Nada. O n8n é o disparo principal, e a próxima carga cobre o período |

Para desfazer tudo: desative os dois fluxos no n8n, apague o token e os Secrets no GitHub e remova o projeto no Supabase.
