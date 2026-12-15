# Avaliação da camada de IA

Gerado por `scripts/avaliar_ia.py` em 15/12/2026 10:55. Juiz: `gpt-4.1` (mais forte que o `gpt-4o-mini` e o `gpt-4.1-mini` do pipeline), temperatura 0. Custo da avaliação: US$ 0.1462 (70713 tokens de entrada, 594 de saída).

**Como ler:** é uma avaliação automática (LLM como juiz), feita sobre uma amostra estratificada. Ela não substitui uma rodada humana, mas mostra onde a classificação erra mais e se a margem é um bom sinal de dúvida. *Concordância* = o juiz, sem ver a resposta, escolheu o mesmo tema. *Aceitável* = o juiz considera o tema atribuído correto, mesmo que outro também sirva; se ele próprio escolheu o mesmo tema, conta como aceitável.

## Classificação de tema (72 proposições)

- **Estimativa para a base inteira** (1257 proposições classificadas, ponderada pelo tamanho real de cada faixa): concordância **86%** · tema aceitável **98%**. A amostra tem o mesmo número por faixa (quase empates são 30% da base e um terço da amostra); a estimativa corrige esse desenho.

- Taxa simples na amostra: concordância 86% (IC 95%: 76% a 92%) · aceitável 99% (IC 95%: 93% a 100%).

| Faixa de margem | Amostra | Concordância (IC 95%) | Aceitável (IC 95%) |
|---|---:|---:|---:|
| margem alta (≥ 0,08) | 24 | 96% (80% a 99%) | 100% (86% a 100%) |
| margem média (0,03 a 0,08) | 24 | 92% (74% a 98%) | 100% (86% a 100%) |
| quase empate (< 0,03, LLM decide) | 24 | 71% (51% a 85%) | 96% (80% a 99%) |

| Tema crítico? | Amostra | Concordância | Aceitável |
|---|---:|---:|---:|
| não | 36 | 86% | 97% |
| sim | 36 | 86% | 100% |

### Casos em que o juiz não aceitou o tema (1)

| Proposição | Faixa | Tema atribuído | Tema do juiz |
|---|---|---|---|
| PL 5688/2026 | quase empate (< 0,03, LLM decide) | Infraestrutura e Transporte | Administração Pública e Política |

## Fidelidade dos resumos publicados (40 de 228)

Amostra aleatória simples dos resumos que estão no ar: população = 228 resumos aprovados pela checagem do pipeline e escritos para a ementa, a situação e o regime atuais (o mesmo critério das views públicas). O juiz aqui é outro modelo e mais rígido: aponta qualquer detalhe que não esteja literalmente na fonte. **É a estimativa de um juiz automático, não uma taxa de erro confirmada por pessoas**; a revisão humana dos casos apontados é o passo seguinte.

- Resumos sem afirmação fora da fonte: **100%** (IC 95%: 91% a 100%)


## Como isso entra na operação
- Quando há tema crítico entre os 3 mais próximos, o `gpt-4.1-mini` decide entre os 15 temas. Nos demais, a margem é o sinal de dúvida: quase empates vão para o desempate do LLM e os de tema crítico com menor margem ficam listados no dashboard para conferência por amostragem. O juiz oscila mesmo com temperatura 0: em três rodadas de 14/12/2026 sobre a mesma amostra, a concordância por faixa variou até 12 pontos, então diferenças entre a faixa média e a dos quase empates não são conclusivas.
- Os resumos só são publicados depois de duas travas: formato (3 linhas: o que muda · quem é afetado · status) e fidelidade (um segundo LLM confere com a ementa). Este juiz, mais rígido, mede o que ainda escapa.
- Revisão humana: a mesma amostra está em [`docs/revisao_resumos.csv`](revisao_resumos.csv), com o veredito do juiz ao lado e as colunas `revisao_humana` (FIEL/ERRO) e `observacao` vazias. Critério: é erro afirmar fato concreto que não está na fonte; inferir o público afetado ou dizer "não informado" não é erro.
- Rodar de novo: `python scripts/avaliar_ia.py` (só lê o banco; o custo aparece no topo deste arquivo).
