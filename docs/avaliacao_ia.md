# Avaliação da camada de IA

Gerado por `scripts/avaliar_ia.py` em 15/12/2026 17:38. Juiz: `gpt-4.1` (fora do pipeline, que usa `gpt-4o-mini`, `gpt-4.1-mini` e, como árbitro, `gpt-4o`), temperatura 0. Custo da avaliação: US$ 0.7558 (367926 tokens de entrada, 2497 de saída).

**Como ler:** é uma avaliação automática (LLM como juiz), feita sobre uma amostra estratificada. Ela não substitui uma rodada humana, mas mostra onde a classificação erra mais e se a margem é um bom sinal de dúvida. *Concordância* = o juiz, sem ver a resposta, escolheu o mesmo tema. *Aceitável* = o juiz considera o tema atribuído correto, mesmo que outro também sirva; se ele próprio escolheu o mesmo tema, conta como aceitável.

## Classificação de tema (180 proposições)

- **Estimativa para a base inteira** (1271 proposições classificadas, ponderada pelo tamanho real de cada faixa): concordância **87%** (IC 95%: 81% a 91%) · tema aceitável **98,8%** (IC 95%: 94% a 99%). A amostra tem o mesmo número por faixa (quase empates são 30% da base e um terço da amostra); a estimativa corrige esse desenho.

- Taxa simples na amostra: concordância 83% (IC 95%: 77% a 88%) · aceitável 98% (IC 95%: 94% a 99%).

| Faixa de margem | Amostra | Concordância (IC 95%) | Aceitável (IC 95%) |
|---|---:|---:|---:|
| margem alta (≥ 0,08) | 60 | 98% (91% a 100%) | 100% (94% a 100%) |
| margem média (0,03 a 0,08) | 60 | 83% (72% a 91%) | 95% (86% a 98%) |
| quase empate (< 0,03, LLM decide) | 60 | 68% (56% a 79%) | 98% (91% a 100%) |

| Tema crítico? | Amostra | Concordância | Aceitável |
|---|---:|---:|---:|
| não | 90 | 87% | 99% |
| sim | 90 | 80% | 97% |

### Casos em que o juiz não aceitou o tema (4)

| Proposição | Faixa | Tema atribuído | Tema do juiz |
|---|---|---|---|
| PLP 334/2026 | quase empate (< 0,03, LLM decide) | Tributário e Fiscal | Direitos Sociais e Cidadania |
| PL 5845/2026 | margem média (0,03 a 0,08) | Radiodifusão (outorgas de rádio e TV) | Segurança Pública e Justiça |
| PL 6063/2026 | margem média (0,03 a 0,08) | Tributário e Fiscal | Administração Pública e Política |
| PL 6272/2026 | margem média (0,03 a 0,08) | Trabalho e Emprego | Administração Pública e Política |

## Temas críticos: alertas a mais e alertas perdidos

Crítico = Tributário e Fiscal, Trabalho e Emprego ou Tecnologia e Inovação. O juiz escolhe o tema sem ver a resposta do pipeline, e a conta é ponderada pelo tamanho de cada faixa na base. São duas medidas: com o juiz lendo **as mesmas regras de classificação do projeto** (ex.: crédito extraordinário é orçamento, seja qual for o ministério) e **sem elas**, só com a descrição dos temas. A primeira mede erro de classificação; a segunda inclui também a discordância de critério.

| Pergunta | Juiz com as regras (IC 95%) | Juiz sem as regras (IC 95%) |
|---|---:|---:|
| **Precisão:** das marcadas como críticas, quantas o juiz também põe num tema crítico | **94%** (87% a 97%) | 82% (73% a 88%) |
| **Cobertura:** das que o juiz põe num tema crítico, quantas foram marcadas | **74%** (56% a 84%) | 94% (68% a 97%) |

Na amostra, com as regras: 5 de 90 marcadas o juiz não considera críticas, e 6 de 90 não marcadas ele considera. A segunda conta pesa mais na base, porque a maioria das proposições não é crítica.

| Proposição | Tema atribuído | Tema do juiz | Efeito |
|---|---|---|---|
| PL 5498/2026 | Direitos Sociais e Cidadania | Tecnologia e Inovação | alerta que não sairia |
| PL 5771/2026 | Segurança Pública e Justiça | Trabalho e Emprego | alerta que não sairia |
| PL 5616/2026 | Infraestrutura e Transporte | Tecnologia e Inovação | alerta que não sairia |
| PL 981/2022 | Direitos Sociais e Cidadania | Tecnologia e Inovação | alerta que não sairia |
| PL 6016/2026 | Saúde | Trabalho e Emprego | alerta que não sairia |
| PL 5544/2026 | Saúde | Trabalho e Emprego | alerta que não sairia |
| PL 6172/2026 | Trabalho e Emprego | Direitos Sociais e Cidadania | alerta a mais |
| PLP 320/2026 | Tributário e Fiscal | Saúde | alerta a mais |
| PL 6150/2026 | Trabalho e Emprego | Saúde | alerta a mais |
| PL 6222/2026 | Tecnologia e Inovação | Administração Pública e Política | alerta a mais |
| PL 5909/2026 | Trabalho e Emprego | Saúde | alerta a mais |

## Fidelidade dos resumos publicados (40 de 237)

Amostra aleatória simples dos resumos que estão no ar: população = 237 resumos aprovados pela checagem do pipeline e escritos para a ementa, a situação e o regime atuais (o mesmo critério das views públicas). O juiz aqui é outro modelo e mais rígido: aponta qualquer detalhe que não esteja literalmente na fonte. **É a estimativa de um juiz automático, não uma taxa de erro confirmada por pessoas**; a revisão humana dos casos apontados é o passo seguinte.

- Resumos sem afirmação fora da fonte: **95%** (IC 95%: 83% a 99%)

| Proposição | O que o juiz apontou |
|---|---|
| PL 6222/2026 | INVENTA: investidores estrangeiros Explicação: A ementa menciona apenas "realização de investimentos no País" e a oferta integrada de serviços públicos federais, sem especificar que investidores estrangeiros são afetados |
| MPV 1397/2026 | INVENTA: setores ligados a financiamento, exportação e Fundo de Garantia à Exportação; demais impactos não informados. Explicação: A fonte apenas menciona a abertura de crédito extraordinário para "Encargos Financeiros d |

## Como isso entra na operação
- Quando há tema crítico entre os 3 mais próximos, o `gpt-4.1-mini` dá duas opiniões entre os 15 temas e o `gpt-4o` decide quando discordam. Nos demais, a margem é o sinal de dúvida: quase empates vão para o desempate do LLM e os de tema crítico com menor margem ficam listados no dashboard para conferência por amostragem. O juiz oscila mesmo com temperatura 0: em três rodadas de 14/12/2026 sobre a mesma amostra, a concordância por faixa variou até 12 pontos, então diferenças entre a faixa média e a dos quase empates não são conclusivas.
- Os resumos só são publicados depois de duas travas: formato (as duas linhas do LLM: o que muda · quem é afetado; a linha Status é regra fixa, e o juiz não a avalia) e fidelidade (um segundo LLM confere com a ementa). Este juiz, mais rígido, mede o que ainda escapa.
- Revisão humana: a mesma amostra está em [`docs/revisao_resumos.csv`](revisao_resumos.csv), com o veredito do juiz ao lado e as colunas `revisao_humana` (FIEL/ERRO) e `observacao` vazias. Critério: é erro afirmar fato concreto que não está na fonte; inferir o público afetado ou dizer "não informado" não é erro.
- Rodar de novo: `python scripts/avaliar_ia.py` (só lê o banco; o custo aparece no topo deste arquivo).
