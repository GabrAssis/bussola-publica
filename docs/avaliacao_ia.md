# Avaliação da camada de IA

Gerado por `scripts/avaliar_ia.py` em 15/12/2026 16:33. Juiz: `gpt-4.1` (fora do pipeline, que usa `gpt-4o-mini`, `gpt-4.1-mini` e, como árbitro, `gpt-4o`), temperatura 0. Custo da avaliação: US$ 0.7590 (369115 tokens de entrada, 2598 de saída).

**Como ler:** é uma avaliação automática (LLM como juiz), feita sobre uma amostra estratificada. Ela não substitui uma rodada humana, mas mostra onde a classificação erra mais e se a margem é um bom sinal de dúvida. *Concordância* = o juiz, sem ver a resposta, escolheu o mesmo tema. *Aceitável* = o juiz considera o tema atribuído correto, mesmo que outro também sirva; se ele próprio escolheu o mesmo tema, conta como aceitável.

## Classificação de tema (180 proposições)

- **Estimativa para a base inteira** (1269 proposições classificadas, ponderada pelo tamanho real de cada faixa): concordância **83%** (IC 95%: 76% a 87%) · tema aceitável **100%** (IC 95%: 95% a 99%). A amostra tem o mesmo número por faixa (quase empates são 30% da base e um terço da amostra); a estimativa corrige esse desenho.

- Taxa simples na amostra: concordância 80% (IC 95%: 74% a 85%) · aceitável 98% (IC 95%: 95% a 99%).

| Faixa de margem | Amostra | Concordância (IC 95%) | Aceitável (IC 95%) |
|---|---:|---:|---:|
| margem alta (≥ 0,08) | 60 | 97% (89% a 99%) | 100% (94% a 100%) |
| margem média (0,03 a 0,08) | 60 | 78% (66% a 87%) | 98% (91% a 100%) |
| quase empate (< 0,03, LLM decide) | 60 | 65% (52% a 76%) | 97% (89% a 99%) |

| Tema crítico? | Amostra | Concordância | Aceitável |
|---|---:|---:|---:|
| não | 90 | 80% | 100% |
| sim | 90 | 80% | 97% |

### Casos em que o juiz não aceitou o tema (3)

| Proposição | Faixa | Tema atribuído | Tema do juiz |
|---|---|---|---|
| PLP 332/2026 | quase empate (< 0,03, LLM decide) | Tributário e Fiscal | Administração Pública e Política |
| PLP 334/2026 | quase empate (< 0,03, LLM decide) | Tributário e Fiscal | Direitos Sociais e Cidadania |
| PL 6272/2026 | margem média (0,03 a 0,08) | Trabalho e Emprego | Administração Pública e Política |

## Temas críticos: alertas a mais e alertas perdidos

Crítico = Tributário e Fiscal, Trabalho e Emprego ou Tecnologia e Inovação. O juiz escolhe o tema sem ver a resposta do pipeline, e a conta é ponderada pelo tamanho de cada faixa na base. São duas medidas: com o juiz lendo **as mesmas regras de classificação do projeto** (ex.: crédito extraordinário é orçamento, seja qual for o ministério) e **sem elas**, só com a descrição dos temas. A primeira mede erro de classificação; a segunda inclui também a discordância de critério.

| Pergunta | Juiz com as regras (IC 95%) | Juiz sem as regras (IC 95%) |
|---|---:|---:|
| **Precisão:** das marcadas como críticas, quantas o juiz também põe num tema crítico | **89%** (81% a 94%) | 81% (71% a 87%) |
| **Cobertura:** das que o juiz põe num tema crítico, quantas foram marcadas | **77%** (57% a 86%) | 83% (60% a 91%) |

Na amostra, com as regras: 10 de 90 marcadas o juiz não considera críticas, e 5 de 90 não marcadas ele considera. A segunda conta pesa mais na base, porque a maioria das proposições não é crítica.

| Proposição | Tema atribuído | Tema do juiz | Efeito |
|---|---|---|---|
| PL 5595/2026 | Segurança Pública e Justiça | Trabalho e Emprego | alerta que não sairia |
| MPV 1407/2026 | Economia, Finanças e Comércio | Tributário e Fiscal | alerta que não sairia |
| PL 981/2022 | Direitos Sociais e Cidadania | Tecnologia e Inovação | alerta que não sairia |
| PL 6178/2026 | Segurança Pública e Justiça | Trabalho e Emprego | alerta que não sairia |
| PL 5738/2026 | Administração Pública e Política | Trabalho e Emprego | alerta que não sairia |
| PLP 332/2026 | Tributário e Fiscal | Administração Pública e Política | alerta a mais |
| PL 6222/2026 | Tecnologia e Inovação | Administração Pública e Política | alerta a mais |
| PL 6172/2026 | Trabalho e Emprego | Direitos Sociais e Cidadania | alerta a mais |
| PL 6150/2026 | Trabalho e Emprego | Direitos Sociais e Cidadania | alerta a mais |
| PL 6093/2026 | Tecnologia e Inovação | Segurança Pública e Justiça | alerta a mais |
| PL 5909/2026 | Trabalho e Emprego | Saúde | alerta a mais |
| PDL 1294/2026 | Tecnologia e Inovação | Administração Pública e Política | alerta a mais |
| PLP 336/2026 | Tributário e Fiscal | Administração Pública e Política | alerta a mais |
| PLP 272/2026 | Tributário e Fiscal | Segurança Pública e Justiça | alerta a mais |
| PL 5596/2026 | Tributário e Fiscal | Agronegócio | alerta a mais |

## Fidelidade dos resumos publicados (40 de 234)

Amostra aleatória simples dos resumos que estão no ar: população = 234 resumos aprovados pela checagem do pipeline e escritos para a ementa, a situação e o regime atuais (o mesmo critério das views públicas). O juiz aqui é outro modelo e mais rígido: aponta qualquer detalhe que não esteja literalmente na fonte. **É a estimativa de um juiz automático, não uma taxa de erro confirmada por pessoas**; a revisão humana dos casos apontados é o passo seguinte.

- Resumos sem afirmação fora da fonte: **98%** (IC 95%: 87% a 100%)

| Proposição | O que o juiz apontou |
|---|---|
| PL 5432/2026 | INVENTA: no agronegócio. Explicação: A fonte apenas menciona a alteração da lei para estabelecer diretrizes de tratamento diferenciado na cobrança da Guia de Trânsito Animal para aves das ordens Passeriformes e Psittacif |

## Como isso entra na operação
- Quando há tema crítico entre os 3 mais próximos, o `gpt-4.1-mini` dá duas opiniões entre os 15 temas e o `gpt-4o` decide quando discordam. Nos demais, a margem é o sinal de dúvida: quase empates vão para o desempate do LLM e os de tema crítico com menor margem ficam listados no dashboard para conferência por amostragem. O juiz oscila mesmo com temperatura 0: em três rodadas de 14/12/2026 sobre a mesma amostra, a concordância por faixa variou até 12 pontos, então diferenças entre a faixa média e a dos quase empates não são conclusivas.
- Os resumos só são publicados depois de duas travas: formato (as duas linhas do LLM: o que muda · quem é afetado) e fidelidade (um segundo LLM confere com a ementa; a linha Status é regra fixa, e o juiz não a avalia). Este juiz, mais rígido, mede o que ainda escapa.
- Revisão humana: a mesma amostra está em [`docs/revisao_resumos.csv`](revisao_resumos.csv), com o veredito do juiz ao lado e as colunas `revisao_humana` (FIEL/ERRO) e `observacao` vazias. Critério: é erro afirmar fato concreto que não está na fonte; inferir o público afetado ou dizer "não informado" não é erro.
- Rodar de novo: `python scripts/avaliar_ia.py` (só lê o banco; o custo aparece no topo deste arquivo).
