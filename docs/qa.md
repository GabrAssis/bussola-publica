# Qualidade e auditorias (QA)

Como o projeto foi testado, o que quebrou de verdade e o que mudou por causa disso.

## 1. Testes automáticos

`python -m unittest discover -s tests`: 62 testes, sem API nem chaves. Rodam no GitHub a cada push ([`testes.yml`](../.github/workflows/testes.yml)) e usam o código dos notebooks versionados, não uma cópia. Como rodar: [`como-replicar.md`](como-replicar.md#b-rodar-os-testes).

| Arquivo | O que garante |
|---|---|
| [`test_recuperacao.py`](../tests/test_recuperacao.py) | Qual período a próxima carga busca: parada, lacuna, carga parcial, período antigo que sempre falha e 300 históricos aleatórios |
| [`test_pipeline.py`](../tests/test_pipeline.py) | Quando a carga roda ou não, origem de cada execução e uso do cron de segurança; tabela ocupada não prende a carga; conexão que cai tenta mais uma vez |
| [`test_paginacao.py`](../tests/test_paginacao.py) | Todas as páginas são lidas; resposta vazia ou velha da API é conferida em outra URL |
| [`test_notebooks.py`](../tests/test_notebooks.py) | Id estável das despesas, proteção contra apagar dado bom, máscara de CPF, meses de despesa, votação e autoria incompletas contam como falha, regras do tema por LLM, do grupo de matérias iguais e da linha Status dos resumos |
| [`test_banco.py`](../tests/test_banco.py) | Num **PostgreSQL vazio**: o esquema nasce (e pode ser reaplicado), o notebook 03 grava, repetir a carga não duplica, correção na origem chega ao banco, resposta vazia não apaga nada, e todas as views respondem. Sobe no GitHub a cada push; na máquina, só com um banco local de teste |
| [`test_n8n.py`](../tests/test_n8n.py) | Ligações dos fluxos, novas tentativas, aviso de erro, semana do radar, aviso de carga parcial e nenhum segredo nos JSON |

**Não cobrem:** o comportamento real da API da Câmara e a qualidade das respostas da IA, que é medida à parte (item 3). Nos testes, o dado bruto é inventado.

**Ensaio de replicação (15/12/2026):** um clone limpo do repositório, ligado a um PostgreSQL vazio, rodou `python pipeline.py --dias 7 --amostra 10` com a API e a OpenAI de verdade: sucesso em 10min48, 0 falhas, 819 proposições, 28.199 despesas e US$ 0,03 de IA. A repetição sobre o mesmo bruto não duplicou nenhuma linha. O banco era local: o ensaio não incluiu criar um projeto novo no Supabase nem no n8n. Passo a passo em [`como-replicar.md`](como-replicar.md).

## 2. Qualidade dos dados

- **Na carga:** campo obrigatório vazio, data impossível, valor zerado e duplicado são barrados e contados em `dq_rejeicoes`.
- **Na exclusão:** nenhuma despesa é apagada se a lista recebida for muito menor que a do banco. Lista menor só vale depois de confirmada por três URLs.
- **Contra a origem:** as auditorias compararam amostras com a API da Câmara (proposições, votos, partidos e despesas). As diferenças encontradas viraram correção ou estão em *Limitações*, no [README](../README.md).

## 3. Qualidade da IA

Um modelo mais forte que os do pipeline (`gpt-4.1`) confere 180 temas e 40 resumos. Em 15/12/2026: tema aceitável em 98% da amostra, 38 de 40 resumos fiéis e, nos temas críticos, precisão de 94% e cobertura de 74% (82% e 94% se o juiz não recebe as regras do projeto). Resultado e método em [`avaliacao_ia.md`](avaliacao_ia.md). O juiz é do mesmo fornecedor dos modelos avaliados, e não houve revisão por pessoas: a planilha para isso, [`revisao_resumos.csv`](revisao_resumos.csv), ainda não foi preenchida.

Os prompts do resumo e do tema crítico foram reescritos depois dessa medição, com as mesmas regras, e comparados com os anteriores nas mesmas proposições: 97 de 100 resumos aprovados na primeira tentativa nos dois, e a mesma decisão de tema crítico em 117 de 120. Detalhe no [README](../README.md#6-prompts-da-camada-de-ia).

## 4. Auditorias

O projeto passou por rodadas sucessivas de auditoria de código, dados, IA, automação, comunicação e segurança, com acesso somente leitura. **Foram feitas por agentes de IA (Codex e Claude) e validadas pelo autor do projeto, que acompanhou as rodadas e aprovou as correções.** Cada rodada gerou correções, e os commits citam a rodada que as motivou. O que elas acharam de mais importante:

| Achado | Correção |
|---|---|
| 1.074 despesas gravadas duas vezes, porque o id dependia do tipo da coluna | Id calculado só com o conteúdo do lançamento, com teste |
| O alerta podia perder ou repetir proposições | Fila `alertas` no banco: cada proposição entra em um lote só |
| O n8n olhava "a última execução", que podia ser outra | Um id por disparo, gravado na execução |
| Teste manual contava como carga automática | Origem separada; só o agendamento conta |
| 17 propostas contra a mesma portaria com 4 temas diferentes | Matérias iguais formam um grupo com um só tema |
| O radar de segunda nunca mostrava o que entrava na própria segunda | Semana fechada, de segunda a domingo |
| CPF visível no nome de alguns fornecedores | Máscara também no nome, com e sem pontuação |
| A senha pública de leitura permitia segurar as tabelas e travar a carga diária | Transação do `leitor` é encerrada depois de 1 minuto e antes de cada carga, que espera no máximo 15 s. Reproduzido no banco: a carga seguiu em 6 s |
| Lei fiscal e piso profissional fora dos temas críticos | Duas opiniões do LLM e um árbitro, escolhidos depois de medir três alternativas em 150 casos difíceis |
| O modelo que escrevia o resumo era o mesmo que conferia | Outro modelo confere, e uma regra fixa barra contagem que a ementa não traz |
| A linha Status, escrita pelo LLM, dava próximos passos errados ("acompanhar para sanção" num projeto recém-apresentado) | Linha montada por regra fixa, com teste, e recalculada em toda carga |
| O usuário público podia gravar objetos grandes, por funções que o Supabase libera para todos | O que ele criar é apagado a cada minuto |
| O e-mail de falha dizia só "erro" | A 1ª linha do erro vai no e-mail, com teste |
| O cartão Velocidade mostrava 1,2 h com 5 proposições, de cargas em horário de verificação | A medição conta só a carga da manhã e aparece a partir de 30 proposições; até lá, o cartão mostra uma estimativa, com esse nome |
| Alguns resumos trocavam o sentido da ementa (quem recebe o crédito, "regulamenta" por "altera") | Instrução nova no prompt e na checagem, regra fixa para condição da ementa que some, segunda tentativa com o motivo da recusa e todos os resumos refeitos |
| "Recém-apresentada" em projeto de até 3 meses | A linha Status traz a data em que a proposição chegou à Câmara |
| 37 de 660 proposições com situação desatualizada: a Câmara muda o texto sem registrar tramitação | A carga diária confere todas as dos últimos 30 dias; às segundas, as dos últimos 90 |
| Projetos sobre exercício de profissão e risco ocupacional não passavam pelo modelo mais forte | Entraram no sinal de matéria crítica, com teste |
| Projeto já enviado à sanção aparecia como "em análise pelo Senado", porque a API da Câmara mantém a situação anterior | A situação passa a considerar também o último despacho registrado |
| Deputado com despesa sem mês ou ano tinha os lançamentos do período substituídos sem conferência possível | Esse deputado não é mais substituído na carga; fica o que já estava gravado, com teste |
| O radar semanal não avisava quando a carga do dia tinha sido parcial | O e-mail diz que pode faltar dado e mostra a data da última carga completa, com teste |
| O portal dizia que a orientação da liderança "antecipa" os votos; o dado mede só o passado | Texto corrigido: coesão é retrato do período, não previsão |
| Um fork que esquecesse de trocar o README recebia a senha pública deste projeto | A senha só é aplicada no projeto que o README cita, com teste |
| Lista de votos ou de autores vazia passava como carga completa | O placar na descrição da votação diz quantos votos esperar; faltando, conta como falha |

## 5. Incidentes

| Execução | O que aconteceu | Causa | O que evita repetir |
|---|---|---|---|
| 31 | A carga falhou | Despesa sem data de documento quebrava o cálculo do id | Id tolera campo vazio, com teste |
| 34 | 5.645 despesas boas apagadas, restauradas do bruto cinco minutos depois (35) | A API respondeu sucesso com listas vazias | Lista vazia ou muito menor nunca apaga, com teste |
| 38 e 39 | A carga parou na etapa de IA | Erros do autor ao trocar o modelo | Teste da etapa de ponta a ponta, com IA falsa |
| 42 | Primeira carga pelo relógio (6h01 de 15/12/2026) terminou parcial; nada foi apagado | Resposta vazia presa ao endereço exato da consulta | Lista menor que o esperado é pedida de novo em outras URLs, com teste |
| 52 | A carga agendada das 15h30 de 15/12/2026 parou na etapa de IA; extração e carga já estavam gravadas, e 4 proposições ficaram sem tema até a carga seguinte | A conta da OpenAI ficou sem créditos, gastos nas reclassificações do dia | O e-mail de falha diz a causa; a carga seguinte classifica o que ficou pendente. O saldo da conta ainda é acompanhado à mão |
| 53 e 54 | Cargas de teste com erro | Situação vazia no banco quebrava a regra nova do Status; queda de conexão no meio da gravação | Teste com campo vazio; o notebook roda mais uma vez se a conexão cair, e o banco solta a transação órfã em 60 s |
| Cron de segurança | O GitHub não disparou às 6h30 de 15/12/2026, nem nos horários extras criados no mesmo dia (9h07 e 10h30) | O GitHub não garante o horário do agendamento | Três horários de reserva; se nenhum rodar, a carga seguinte busca o que faltou |
