# Diário de bordo

## Etapa 1 — começar pela base

O ponto de partida foi o CSV principal. A regra explícita do desafio mandava remover todos os registros em que tipo_imovel = Terreno. Isso reduziu a base e mostrou que a análise precisava representar também a qualidade dos dados, não apenas o volume.

## Etapa 2 — inconsistências e ambiguidade

Durante a limpeza, encontrei vários pontos que não eram apenas ruído, mas parte crítica do diagnóstico:

- valores monetários em texto com prefixo R$
- canal de origem com capitalização e espaços diferentes
- datas em formatos misturados
- etapa_max_funil = 7, fora do dicionário
- nome da coluna taxa_juros_aa contradiz a descrição do dicionário em % a.m.

Esse tipo de cenário exige registro formal e não ocultação. A maturidade do trabalho está em documentar a regra e o motivo da correção.

## Etapa 3 — LTV e regra de negócio

O cálculo de LTV foi a peça central. A verificação posterior encontrou um erro importante no tratamento monetário: o separador decimal dos números do CSV estava sendo removido, inflando os valores em 100 vezes. O parser foi corrigido para aceitar tanto números decimais do CSV quanto valores em formato brasileiro. A conversão geral segue em 19,23%; 15,41% das propostas excedem 60% de LTV, e as faixas acima desse limite mostram conversão menor na amostra observada. Isso é uma associação descritiva, não uma conclusão causal.

## Etapa 4 — perda financeira por etapa

O cálculo inicial somava também propostas contratadas, portanto não representava corretamente os valores associados a propostas encerradas sem contratação. A métrica foi corrigida para considerar apenas status terminais negativos. Na etapa 3 são 1.131 perdas definitivas e 526 pendências; o valor solicitado associado às perdas terminais é R$ 442.157.182,21. Pendências não foram tratadas como perdas, e o valor não é prejuízo contábil realizado.

## Etapa 5 — hipóteses da liderança

A conversão observada do canal correspondente foi 13,71%, abaixo dos 19,23% gerais. As taxas por score e recorrência também apresentam diferenças. A variação mensal é volátil e os últimos meses têm menos observações; por isso não é apresentada como uma queda conclusiva no segundo semestre.

## Etapa 6 — extração dos laudos

O primeiro extrator não cobria as variações de escrita: alguns endereços eram truncados, matrículas perdiam dígitos e datas/áreas não eram reconhecidas. A revisão preservou as quebras de linha, ampliou as regras para os 17 documentos, exportou JSON/CSV e passou a marcar campos críticos ausentes e divergências (como os 95 m² e 92 m² do laudo 17). As regras e expressões regulares permanecem como comparação e alternativa determinística. A integração com modelo generativo usa evidências literais e os campos retornados ficam marcados para conferência humana.

## Aprendizado final

O maior ganho não foi conseguir um resultado bonito em um notebook isolado. Foi construir uma análise rastreável, explicitar o que a base permite inferir e manter os casos estranhos visíveis em vez de apagá-los.

## Ferramentas de IA e validação

Usei GitHub Copilot no VS Code para apoio à leitura, implementação e revisão do código e do texto, além dos diagnósticos do Pylance para localizar erro de tipo/sintaxe. Os testes automatizados foram executados localmente com Python; eles, e não a sugestão da IA, são a evidência de comportamento.

O primeiro conjunto de regex sugerido/implementado deixou passar o lote de 250 m² do laudo 02 e o ano 2010 do laudo 16, além de ter truncado campos de outros laudos. Uma revisão manual dos textos encontrou esses casos; passei a exigir evidência no texto, manter uma tabela de referência manual e executar testes de regressão. A conferência manual atual cobre área de terreno e ano dos 17 laudos (34 células), com 34/34 acertos exatos do extrator determinístico. Isso não equivale a acurácia de todos os campos nem de um LLM.

Implementei uma integração opcional com modelo de linguagem via API compatível com Chat Completions e exijo trecho literal como evidência. Não executei essa chamada contra um modelo real nesta etapa porque não havia endpoint/modelo configurado; portanto não reporto resultado nem acurácia de IA. Não foram adicionadas chaves ou credenciais ao projeto.

Na revisão final, passei a usar IA como modo padrão da rotina semanal, sem fallback silencioso para regex. Todos os campos retornados ou ausentes ficam marcados para revisão humana; a auditoria compara área do terreno e ano de construção com os 34 campos rotulados manualmente, exige os 17 laudos e exporta acurácia exata, precisão e recall. A extração dos laudos 02 (250 m²) e 16 (2010) segue coberta por testes de regressão.

Na retomada de 07/10/2026, o Ollama e `qwen2.5:7b-instruct` estavam instalados e o servidor local respondia, mas a inferência usou 100% de CPU (4 processadores lógicos, 6 GiB de RAM e sem GPU disponível). A extração real de um laudo excedeu o timeout de 90 segundos; até uma solicitação mínima no CLI levou mais de cinco minutos, e o teste da extração com timeout de 300 segundos também excedeu o limite. Por isso, não foi possível validar a extração completa por IA nem medir sua acurácia nesta máquina. A rotina foi concluída explicitamente com `-ModoLaudos regex`: auditoria manual com 34/34 acertos exatos (17/17 em cada campo) e 18 testes automatizados aprovados. Esse resultado é do extrator regex, não de IA.

## Anomalias, decisões e cautelas

- 109 propostas contratadas têm LTV acima de 60% após excluir terrenos: permanecem na análise e são sinalizadas para validar exceções de política/garantia, não são removidas nem reprovadas retroativamente.
- Uma assinatura antecede a data de entrada: o registro fica sinalizado; datas não são invertidas sem consultar a origem.
- Uma proposta registra idade 14: fica sinalizada para validar cadastro, data de referência da idade e regra aplicável; não se presume erro cadastral.
- `Sem retorno`, `Documentação pendente` e `Problema garantia` são pendências/status não terminais, não perdas definitivas. Apenas `Desistiu` e `Reprovada crédito` são classificados como perdas terminais, além de um eventual status exatamente `Não contratada`. Conversão só aceita `Contratada` exato; o texto negativo “Não contratada” jamais vira contrato.
- A etapa máxima permite aproximar chegadas/avanços por coorte, não reconstituir eventos individuais de transição.

## Se houvesse mais 40 horas

1. Rodaria o extrator LLM em ambiente autorizado, conferiria manualmente todos os campos de alto impacto e calcularia precisão/recall por campo em referência rotulada maior.
2. Obteria eventos com timestamp para reconstruir taxas reais de passagem e duração por etapa.
3. Validaria a comparação comercial com pareamento/ponderação adicional e variáveis de consultor, região, renda, garantia e documentação; depois desenharia um piloto controlado para canais e alertas de LTV.
4. Faria validação com usuários do processo, regras de acesso/segredo e execução agendada fora da estação local.

## Pergunta que eu faria ao negócio antes de começar

“Qual é a definição operacional de conversão/perda e quais status são terminais, e a etapa máxima representa evento realmente concluído ou somente a última etapa registrada?” Essa resposta muda denominadores do funil e o valor que pode ser chamado de perda.

## Tempo investido

Tempo efetivamente dedicado ao projeto: **4 horas**.
