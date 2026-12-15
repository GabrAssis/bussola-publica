# Avaliação da camada de IA

Gerado por `scripts/avaliar_ia.py` em 14/12/2026 23:24. Juiz: `gpt-4.1-mini` (mais forte que o `gpt-4o-mini` do pipeline), temperatura 0. Custo da avaliação: US$ 0.0296 (70969 tokens de entrada, 782 de saída).

**Como ler:** é uma avaliação automática (LLM como juiz), feita sobre uma amostra estratificada. Ela não substitui uma rodada humana, mas mostra onde a classificação erra mais e se a margem é um bom sinal de dúvida. *Concordância* = o juiz, sem ver a resposta, escolheu o mesmo tema. *Aceitável* = o juiz considera o tema atribuído correto, mesmo que outro também sirva.

## Classificação de tema (72 proposições)

- **Estimativa para a base inteira** (1257 proposições classificadas, ponderada pelo tamanho real de cada faixa): concordância **80%** · tema aceitável **98%**. A amostra tem o mesmo número por faixa (quase empates são 30% da base e um terço da amostra); a estimativa corrige esse desenho.

- Taxa simples na amostra: concordância 78% (IC 95%: 67% a 86%) · aceitável 96% (IC 95%: 88% a 99%).

| Faixa de margem | Amostra | Concordância (IC 95%) | Aceitável (IC 95%) |
|---|---:|---:|---:|
| margem alta (≥ 0,08) | 24 | 92% (74% a 98%) | 100% (86% a 100%) |
| margem média (0,03 a 0,08) | 24 | 62% (43% a 79%) | 88% (69% a 96%) |
| quase empate (< 0,03, LLM decide) | 24 | 79% (60% a 91%) | 100% (86% a 100%) |

| Tema crítico? | Amostra | Concordância | Aceitável |
|---|---:|---:|---:|
| não | 36 | 78% | 97% |
| sim | 36 | 78% | 94% |

### Casos em que o juiz não aceitou o tema (3)

| Proposição | Faixa | Tema atribuído | Tema do juiz |
|---|---|---|---|
| PL 5775/2026 | margem média (0,03 a 0,08) | Homenagens e Datas Comemorativas | Direitos Sociais e Cidadania |
| PL 5769/2026 | margem média (0,03 a 0,08) | Tributário e Fiscal | Infraestrutura e Transporte |
| PL 5808/2026 | margem média (0,03 a 0,08) | Tributário e Fiscal | Administração Pública e Política |

## Fidelidade dos resumos publicados (40 de 157)

Amostra aleatória simples dos resumos que estão no ar (já aprovados pela checagem do pipeline). O juiz aqui é outro modelo e mais rígido: aponta qualquer detalhe que não esteja literalmente na fonte.

- Resumos sem afirmação fora da fonte: **88%** (IC 95%: 74% a 95%)

| Proposição | O que o juiz apontou |
|---|---|
| PEC 22/2026 | INVENTA: "aguardando implementação; monitorar regulamentações futuras." |
| PDL 1025/2026 | INVENTA: "a proposta suspende regras do Decreto que regulamenta a Contribuição Social sobre Bens e Serviços, especificamente sobre o split payment." A fonte apenas informa que há sustação, nos termos do art. 49, V, da CF |
| PL 6098/2026 | INVENTA: "não especifica quais mudanças" e "não informado" não estão explicitamente indicados na fonte. |
| PDL 1251/2026 | INVENTA: "empresas de diversos setores que operam com escalas de trabalho e descanso." |
| PL 5920/2026 | INVENTA: "detalhes específicos não foram informados" e "empresas que interagem com esse benefício" não estão explicitamente mencionados na fonte apresentada. |

## Como isso entra na operação
- A margem é usada como sinal de dúvida: quase empates vão para o desempate do LLM e os de tema crítico com menor margem ficam listados no dashboard para conferência por amostragem. Compare as faixas: o desempate por LLM levanta os quase empates; se a faixa média (sem desempate) ficar abaixo deles, é sinal para ampliar o limite do desempate.
- Os resumos só são publicados depois de duas travas: formato (3 linhas: o que muda · quem é afetado · status) e fidelidade (um segundo LLM confere com a ementa). Este juiz, mais rígido, mede o que ainda escapa.
- Rodar de novo: `python scripts/avaliar_ia.py` (só lê o banco; o custo aparece no topo deste arquivo).
