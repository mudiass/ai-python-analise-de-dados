

## Objetivo e estrutura

Projeto de diagnóstico do funil, automação repetível, extração estruturada dos laudos e documentação das decisões.

- `propostas_credito.csv` — base de propostas.
- `laudos_avaliacao/` — 17 laudos em texto.
- `src/` — tratamento, análise, extração por regras/IA e auditoria.
- `notebooks/analise_funil.ipynb` — análise exploratória completa.
- `scripts/rodar_semanal.ps1` — rotina semanal automatizada.
- `data/auditoria_manual_areas_anos.csv` — referência manual dos campos área de terreno e ano.
- `tests/` — testes de regressão.
- `DIARIO.md` e `resumo_executivo.md` — processo e síntese.

## Instalação e primeira execução

Na raiz do projeto, com Python 3.11+:

O comando do extrator usa IA por padrão e precisa de um endpoint/modelo disponível; veja a configuração local com Ollama na seção de rotina semanal abaixo. Sem esse serviço, escolha explicitamente `--modo regex`.

```powershell
py -m pip install -r requirements.txt
py src/main.py
py src/extracao_laudos.py
py src/auditoria_laudos.py --json output\laudos_extraidos.json
py -m unittest discover -s tests -v
```

O script do funil grava Excel, CSV, auditoria de qualidade e log; o extrator grava JSON/CSV. Os CSVs são exportados com `;` como separador, vírgula decimal e BOM UTF-8 para abrir em colunas no Excel em português; os arquivos `.xlsx` são as versões com formatação. `auditoria_laudos.xlsx` reúne as métricas, conferência, referência manual e extração. O terminal informa os caminhos efetivos. Se OneDrive bloquear a pasta do projeto, as saídas vão para `%TEMP%\desafio_bari_output`.

## Rotina semanal para outra pessoa

1. Receba a exportação semanal com o mesmo cabeçalho e coloque-a como `propostas_credito.csv` na raiz (arquive a cópia original com data antes de substituir).
2. Instale/inicie Ollama e disponibilize o modelo `qwen2.5:7b-instruct`, ou configure um endpoint autorizado compatível com Chat Completions. O padrão local é `http://localhost:11434/v1`; para outro provedor, defina `LAUDOS_AI_BASE_URL`, `LAUDOS_AI_MODEL` e, se necessário, `LAUDOS_AI_API_KEY` na sessão. Nunca grave a chave no repositório e só envie laudos a serviços aprovados pelo negócio.
3. Abra PowerShell na raiz do projeto e rode `scripts\rodar_semanal.ps1`. A rotina usa IA por padrão, gera extração, comparação regex x IA, auditoria contra a referência manual e testes; qualquer falha interrompe a execução. Se quiser executar somente IA sem gerar comparação com regex, use `scripts\rodar_semanal.ps1 -ModoLaudos ia`.
4. Sem endpoint/modelo disponível, a rotina não troca silenciosamente para regex: configure o serviço ou rode conscientemente `scripts\rodar_semanal.ps1 -ModoLaudos regex`, identificando a saída como determinística e não como resultado de IA.
5. Revise as abas de `auditoria_laudos.xlsx`, `auditoria_qualidade.csv`, `laudos_comparacao.csv`, todos os campos com `revisao_manual=true`, divergências e a planilha do funil. A IA marca todos os campos, preenchidos ou ausentes, para conferência humana. Confirme volume/cabeçalho e guarde os arquivos gerados junto ao período antes de encaminhá-los.

## Definições de funil e dados

- Exclui `tipo_imovel = Terreno` do funil, mantendo os 17 laudos de terreno na tarefa documental.
- **Chegaram à etapa N:** propostas cujo `etapa_max_funil >= N`. **Avançaram:** propostas com `etapa_max_funil >= N+1`; esta é uma aproximação, pois a base contém apenas etapa máxima, não eventos de transição. Propostas com etapa 7 são preservadas e sinalizadas, mas não usadas para inventar uma oitava etapa.
- Status terminal: `Contratada` (somente correspondência exata), `Desistiu` e `Reprovada crédito`; `Não contratada` seria terminal de perda, nunca contratação. `Sem retorno`, `Documentação pendente` e `Problema garantia` ficam como pendências/em andamento até confirmação operacional. Portanto, valor “perdido” soma somente os dois status terminais negativos observados; pendências não são chamadas de perda definitiva.
- A análise preserva e sinaliza contratações acima de LTV 60%, assinatura anterior à entrada, idade menor que 18, datas não interpretadas e etapa fora do dicionário. Esses registros não são removidos nem corrigidos sem evidência.
- Valores recalculados no arquivo presente: 5.865 propostas após exclusão de terrenos; 19,23% de conversão; 109 contratos com LTV >60%; uma assinatura anterior à entrada; um cliente de 14 anos.
- Chegaram às etapas 1–6, respectivamente: 5.865, 5.609, 4.700, 3.043, 1.892 e 1.128. “Avançaram” é inferido de etapa máxima (não há log de eventos). Na etapa 3 há 1.131 perdas terminais e 526 propostas com status ainda não terminal. Só o valor solicitado associado às perdas terminais é chamado de perdido; valores de pendências não entram nesse total.

## Conclusões comerciais e cenários

O canal correspondente teve conversão bruta de 13,71%; a padronização direta por score, LTV, tipo de imóvel e recorrência cobre 99,08% das propostas de correspondente e estima 13,71% para correspondentes contra 19,34% para os demais dentro da composição comparável, diferença de -5,63 p.p. (IC aproximado de 95%: -7,62 a -3,63 p.p.). Isso reduz preocupação de composição observada, mas continua associação, não causalidade; fatores como consultor, região, documentação e distribuição não observados podem explicar parte do gap.

A conversão semestral foi 17,93% (2024-S1), 21,07% (2024-S2), 19,00% (2025-S1) e 16,89% (2025-S2). A comparação de 2025-S2 com 2024-S2 sugere -4,19 p.p. (IC aproximado: -7,24 a -1,13 p.p.). O recorte de 2025-S2 tem 906 propostas e mistura meses com volumes muito distintos; trate como sinal para investigação, não prova de causa nem tendência permanente.

Três cenários ilustrativos usam uplift hipotético de +3 pontos percentuais, ticket médio atual e coortes indicadas na aba `Impacto cenários`. Não são previsões, não foram validados por experimento e **não devem ser somados**: (1) recuperação de perdas definitivas na etapa 3: cerca de 34 contratos e R$ 13,26 milhões em valores solicitados associados; (2) piloto no canal correspondente: cerca de 49 contratos e R$ 19,04 milhões; (3) alerta de LTV alto nas propostas ainda não contratadas: cerca de 24 contratos e R$ 12,29 milhões. Hipóteses: +3 p.p. absolutos em cada coorte, composição e ticket médio atuais constantes. Os valores são montantes solicitados associados aos contratos hipotéticos incrementais, não receita/lucro nem perdas contábeis evitadas.

## Laudos e uso de IA

`src/extracao_laudos.py --modo regex` usa regras determinísticas. `--modo ia` consulta endpoint compatível com Chat Completions configurado pelo ambiente. A IA deve devolver JSON com trechos literais de evidência; campo sem citação textual correspondente é rejeitado e marcado para revisão. Não fabrique acurácia da IA sem executar esse modo com modelo real e conferir manualmente cada campo.

O benchmark manual em `data/auditoria_manual_areas_anos.csv` cobre **34 células** (área de terreno e ano nos 17 laudos). A auditoria exige cobertura completa dos 17 documentos e mede acurácia exata, precisão e recall por campo, identificando o método e modelo avaliados. O extrator regex obteve 34/34 acertos nessa referência. A referência não cobre os demais campos: não generalize essa métrica e só reporte resultados da IA depois de executar o modelo e comparar sua saída com os valores conferidos manualmente.

## Limitações

- A etapa máxima não registra eventos: as taxas de avanço são aproximações de coorte, não um log do processo.
- A classificação de perdas vs. pendências segue convenção explícita e precisa ser validada pelo negócio.
- ICs são aproximações binomiais e a comparação ajustada controla somente atributos observados; não é estimativa causal.
- `taxa_juros_aa` conflita com a unidade descrita pelo dicionário; mantido com sinalização.
- Regex e saída de IA podem falhar em layouts/documentos futuros. A revisão humana é necessária, sobretudo em divergências e campos de impacto financeiro.

## Tempo investido

Tempo total dedicado ao projeto: **4 horas**.
