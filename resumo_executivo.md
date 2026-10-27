# Resumo executivo

## Contexto

A análise cobre o funil de crédito após a exclusão dos terrenos e os 17 laudos de avaliação. O objetivo é identificar gargalos e organizar evidências para orientar investigação operacional, sem atribuir causalidade aos dados observacionais.

## Diagnóstico

- **5.865 propostas** após o tratamento; conversão geral observada de **19,23%**.
- **Etapa 3:** **1.131 perdas terminais** e **526 propostas pendentes/não terminais**. O valor solicitado associado às perdas terminais é R$ **442.157.182,21**; não é perda contábil, e os valores de pendências não são somados como perdas.
- **LTV:** 15,41% das propostas excedem 60%. Conversão observada: 12,74% na faixa de 60–70% e 7,87% acima de 70%, contra taxas maiores nas faixas abaixo de 60%.
- **Canal correspondente:** conversão observada de 13,71%, abaixo dos 19,23% gerais.
- **Score e recorrência:** conversão aumenta entre faixas de score; clientes recorrentes apresentam 23,06% contra 18,32% dos demais. São associações descritivas, sem controle por outros fatores.

## Recomendações

1. **Atacar gargalo na etapa 3.** São 1.131 perdas terminais e 526 pendências/status não terminal cujo máximo observado foi etapa 3. Cenário: +3 p.p. nas perdas terminais resultaria em cerca de 34 contratos incrementais e R$ 13,26 milhões em valores solicitados associados, usando o ticket médio atual; não representa lucro nem prejuízo evitado.
2. **Executar piloto operacional com correspondentes.** Conversão bruta 13,71%; após padronização por score, faixa de LTV, tipo de imóvel e recorrência, 13,71% vs. 19,34% em outros canais, diferença de -5,63 p.p. (IC aproximado 95%: -7,62 a -3,63), cobrindo 99,08% do canal. Cenário de +3 p.p. no canal (hipótese, não previsão): aproximadamente 49 contratos e R$ 19,04 milhões em valores solicitados associados.
3. **Testar alerta preventivo para LTV >60%.** 109 propostas já contratadas acima do limite indicam exceções para investigar, não alvo a desfazer. No coorte ainda não contratado, um cenário de +3 p.p. produziria aproximadamente 24 contratos e R$ 12,29 milhões em valores solicitados associados.

Os três cenários não são causais, não foram testados e não devem ser somados. Usam uplift hipotético de 3 p.p., composição/ticket médio atuais e valores solicitados, não receita líquida.

## Tendência temporal e confiança

Conversão semestral: 17,93% (2024-S1, n=608), 21,07% (2024-S2, n=1.898), 19,00% (2025-S1, n=2.453) e 16,89% (2025-S2, n=906). A comparação 2025-S2 vs. 2024-S2 é aproximadamente -4,19 p.p. (IC normal aproximado de 95%: -7,24 a -1,13 p.p.). É um sinal de queda nesse comparativo, mas há volumes desiguais entre meses/períodos e fatores não controlados; requer investigação antes de afirmar tendência estrutural.

## Definições operacionais

Somente `Contratada` exato conta como contratação. `Desistiu`, `Reprovada crédito` e eventual `Não contratada` são terminais negativos; `Sem retorno`, `Documentação pendente` e `Problema garantia` ficam como pendências, não perdas realizadas. A progressão do funil é inferida de etapa máxima, não de eventos individuais. Os 109 contratos acima de 60% LTV, a assinatura anterior à entrada e o registro de cliente com 14 anos são sinalizados para validação, sem exclusão automática.

## Entrega e ressalvas

A rotina automatizada gera Excel/CSV e auditoria de qualidade. A extração por regex teve 34/34 acertos exatos nos campos manualmente auditados de área de terreno e ano; isso não se estende aos outros campos. A integração com modelo é o modo padrão da rotina, mas precisa ser executada em endpoint configurado e auditada; não há acurácia de IA medida neste relatório.
