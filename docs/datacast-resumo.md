# DataCast (Xperiun) × Bússola Pública — o que o áudio cobra e onde o projeto atende

Resumo do DataCast oficial do Projeto Integrador (Fase 1, "Radar Legislativo"), organizado como checklist de avaliação.

| # | O que o DataCast cobra | Onde está no projeto | Status |
|---|---|---|---|
| 1 | "Curiosidade primeiro, código depois": explorar endpoints antes de codar | `notebooks/01_exploracao_api.ipynb` (volumes por tipo, formatos, tabela de campos usados × ignorados) | ✅ |
| 2 | `requests` + paginação com `while` (100 por página) + try/except | `02_extracao.ipynb`: `get_paginado` segue o link `next`; `get_json` com retry e backoff exponencial | ✅ |
| 3 | Salvar o JSON bruto **antes** de transformar (resiliência; não sobrecarregar a API) | `data/raw/<data>/*.json`; `pipeline.py --pular-extracao` reprocessa sem chamar a API | ✅ |
| 4 | Começar com **7 dias**, depois ampliar (não baixar 4 anos) | Primeira carga com `--dias 7`, depois `--dias 30`; execução diária com 3 dias | ✅ |
| 5 | Pandas para limpar; exemplo: despesas com valor < 0 | `03_transformacao_carga.ipynb` — **e fomos além**: 98% vinham negativas por convenção de sinal da API, investigamos e normalizamos (ver abaixo) | ✅ |
| 6 | Fato = eventos com IDs e números; dimensão = cadastro | Fatos `proposicoes`, `votacoes`, `votos`, `despesas`; dimensões `deputados`, `partidos`, `temas` | ✅ |
| 7 | Postgres **na nuvem** (Supabase), link para mostrar ao recrutador | Supabase + acesso de leitura no README (usuário `leitor`, só SELECT) | ✅ |
| 8 | IA caminho A: embeddings + similaridade de cosseno contra lista oficial de temas | `04_camada_ia.ipynb`: 15 temas versionados em SQL, embeddings no pgvector, margem para o 2º tema | ✅ |
| 9 | IA caminho B: resumo em até 3 linhas para executivo, prompt restrito | Prompt fixo "o que muda · quem é afetado · status", `temperature=0.2`, `max_tokens` | ✅ |
| 10 | Custo: testar com **10 proposições**, olhar o custo, multiplicar, decidir | `AMOSTRA=10` + tabela `ia_custos` (custo calculado pelos tokens reais) | ✅ |
| 11 | Evitar "teatro de IA": o resultado tem que aparecer no relatório/alerta | Tema + resumo + relevância alimentam o alerta e o radar do n8n, as views e o dashboard do portal | ✅ |
| 12 | n8n às 06h executando o pipeline | n8n Cloud → GitHub Actions (`workflow_dispatch` com id de disparo) → `pipeline.py`; cron de segurança a partir das 6h30 | ✅ (1ª execução pelo relógio: 15/12/2026, 6h01) |
| 13 | Alerta de tema crítico (o áudio fala em imediato; aqui é diário, logo após a carga das 6h) | Alerta diário por e-mail logo após o pipeline, com fila `alertas` no banco (nada se perde) | ✅ |
| 14 | Git com commits frequentes; `.gitignore` protegendo chaves | Um commit por etapa; `.env` ignorado; segredos no GitHub Secrets e nas credenciais do n8n | ✅ |
| 15 | README com diagrama, prints e instruções | `README.md` (Mermaid, prints, instruções) + `docs/arquitetura.excalidraw` + `docs/img/` | ✅ |
| 16 | Pitch de 6 slides focado na dor de negócio, não na tecnologia | `docs/slides.html` (6 slides) e o Relatório em `docs/index.html` | ✅ |

## Pontos em que o projeto vai além do áudio (bons para a apresentação)

1. **"Despesa negativa não existe": no dado real, quase todas existem.** O áudio sugere filtrar `valor < 0`.
   Ao aplicar a regra, 98% das despesas caíram. Investigando, vimos que a API publica `valorLiquido = -valorDocumento`.
   Essa é uma convenção de sinal da API, e não um erro no dado. Normalizamos o sinal, guardamos o original da API e ficamos com duas regras: documento de valor 0 é inválido; documento de valor negativo é **estorno** (passagem cancelada) e entra como estorno, descontando do total.
   *Moral: validação sem investigação apagaria a base inteira.*
2. **93% das proposições não são normas novas** (pareceres, substitutivos, requerimentos, emendas). Filtrar 5 tipos normativos (PL, PLP, PEC, MPV e PDL) reduz o custo de IA e o ruído para o cliente.
3. **Votação simbólica não tem votos nominais.** A API responde 404 ou lista vazia, e tratamos isso como "sem dados". Se a descrição traz o placar e faltam votos, aí conta como falha.
4. **Partido na data do voto.** O áudio diz que a troca de partido se resolve na dimensão.
   Para análise de votação, porém, o correto é o partido **no momento do voto**, que gravamos no fato `votos`. A dimensão guarda o partido atual.
5. **Margem de classificação.** Além do tema, guardamos a distância para o 2º colocado. Margem baixa indica caso ambíguo: o LLM desempata, e os de tema crítico ficam listados para conferência por amostragem.
6. **Observabilidade.** As tabelas `pipeline_execucoes` e `dq_rejeicoes` mostram se o pipeline rodou, quanto carregou e o que foi rejeitado.

## Frases-âncora do áudio para usar no pitch
- O problema não é falta de dado, é falta de engenharia de dados.
- O tempo de resposta do alerta deve cair de **3 dias para a manhã seguinte**.
- O risco de uma chave vazada no GitHub é uma fatura de **US$ 5 mil** no dia seguinte, e por isso `.env` e Secrets.
- **Próximo passo** (provocação final do áudio): a mesma arquitetura (ETL + classificação semântica) serve para organizar documentos internos de empresas, como contratos, PDFs e e-mails. Só muda a fonte.
