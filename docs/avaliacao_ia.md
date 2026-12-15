# Avaliação da camada de IA

Gerado por `scripts/avaliar_ia.py` em 14/12/2026 21:42. Juiz: `gpt-4.1-mini` (mais forte que o `gpt-4o-mini` do pipeline), temperatura 0. Custo da avaliação: US$ 0.0150 (35644 tokens de entrada, 447 de saída).

**Como ler:** é uma avaliação automática (LLM como juiz), feita sobre uma amostra estratificada. Ela não substitui uma rodada humana, mas mostra onde a classificação erra mais e se a margem é um bom sinal de dúvida. *Concordância* = o juiz, sem ver a resposta, escolheu o mesmo tema. *Aceitável* = o juiz considera o tema atribuído correto, mesmo que outro também sirva.

## Classificação de tema (36 proposições)

- Concordância geral: **69%** · tema aceitável: **97%**

| Faixa de margem | Amostra | Concordância | Aceitável |
|---|---:|---:|---:|
| margem alta (≥ 0,08) | 12 | 100% | 100% |
| margem média (0,03 a 0,08) | 12 | 58% | 100% |
| quase empate (< 0,03, LLM decide) | 12 | 50% | 92% |

| Tema crítico? | Amostra | Concordância | Aceitável |
|---|---:|---:|---:|
| não | 18 | 72% | 94% |
| sim | 18 | 67% | 100% |

### Casos em que o juiz não aceitou o tema (1)

| Proposição | Faixa | Tema atribuído | Tema do juiz |
|---|---|---|---|
| PDL 1252/2026 | quase empate (< 0,03, LLM decide) | Meio Ambiente e Energia | Direitos Sociais e Cidadania |

## Fidelidade dos resumos (20 resumos)

- Resumos sem afirmação fora da fonte: **90%**

| Proposição | O que o juiz apontou |
|---|---|
| PDL 1025/2026 | INVENTA: "a proposta suspende regras do Decreto que regulamenta a Contribuição Social sobre Bens e Serviços, especificamente sobre o split payment."  

A fonte apenas informa que há sustação, nos termos do art. 49, V, da |
| PL 5852/2026 | INVENTA: "Pessoas jurídicas" e "setores que lidam com investimentos e bens de alto valor" não estão mencionados na fonte. |

## Como isso entra na operação
- A margem é usada como sinal de dúvida: quase empates vão para o desempate do LLM e os de tema crítico com menor margem ficam listados no dashboard para conferência por amostragem.
- Os resumos passam por validação de formato (3 linhas: o que muda · quem é afetado · status) antes de serem publicados.
- Rodar de novo: `python scripts/avaliar_ia.py` (só lê o banco; o custo aparece no topo deste arquivo).
