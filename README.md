# Análise de crédito com Python

<p align="center">
  <strong>Do dado bruto a uma análise auditável do funil de crédito</strong><br>
  Tratamento, indicadores, cenários e extração estruturada de laudos com regras ou IA.
</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="Pandas" src="https://img.shields.io/badge/Pandas-an%C3%A1lise%20de%20dados-150458?logo=pandas&logoColor=white">
  <img alt="Status" src="https://img.shields.io/badge/status-estudo%20reproduz%C3%ADvel-16A6A1">
</p>

> Projeto de estudo para diagnosticar um funil de crédito e estruturar informações de laudos de avaliação. Os resultados são descritivos: associações e cenários não comprovam causalidade nem representam previsões financeiras.

## Navegação

- [Visão geral](#visão-geral)
- [Resultados em destaque](#resultados-em-destaque)
- [Começar](#começar)
- [Arquivos gerados](#arquivos-gerados)
- [Rotina semanal](#rotina-semanal)
- [Como a análise funciona](#como-a-análise-funciona)
- [Extração dos laudos e IA](#extração-dos-laudos-e-ia)
- [Limitações e cuidados](#limitações-e-cuidados)
- [Estrutura do projeto](#estrutura-do-projeto)

## Visão geral

O projeto combina análise exploratória e automação reproduzível para:

- medir conversão e progressão por etapa, canal, score, LTV e período;
- sinalizar problemas de qualidade sem apagar ou corrigir registros automaticamente;
- extrair campos de 17 laudos de avaliação usando regras ou um modelo compatível com Chat Completions;
- comparar resultados com uma referência manual e gerar relatórios Excel/CSV.

## Resultados em destaque

| Indicador | Resultado observado |
| --- | ---: |
| Propostas analisadas, excluindo terrenos | **5.865** |
| Conversão geral | **19,23%** |
| Perdas terminais na etapa 3 | **1.131** |
| Propostas não terminais na etapa 3 | **526** |
| Contratos sinalizados com LTV acima de 60% | **109** |
| Acertos do extrator regex na referência auditada | **34/34** |

<details>
<summary>Ver interpretação dos resultados e cenários</summary>

- O canal correspondente teve conversão bruta de **13,71%**. Na comparação padronizada por score, faixa de LTV, tipo de imóvel e recorrência, a estimativa foi de **13,71%** para correspondentes e **19,34%** para os demais canais comparáveis (diferença de **-5,63 p.p.**, IC aproximado de 95%: **-7,62 a -3,63 p.p.**). A cobertura foi de 99,08% das propostas do canal. Isso continua sendo uma associação observacional; fatores não medidos podem explicar parte da diferença.
- A conversão semestral foi **17,93%** (2024-S1), **21,07%** (2024-S2), **19,00%** (2025-S1) e **16,89%** (2025-S2). A diferença entre 2025-S2 e 2024-S2 foi de aproximadamente **-4,19 p.p.** (IC aproximado: **-7,24 a -1,13 p.p.**). É um sinal para investigação, não prova de tendência permanente.
- Três cenários ilustrativos assumem um aumento hipotético de **3 p.p.**: recuperação de perdas na etapa 3 (~34 contratos e R$ 13,26 milhões em valores solicitados associados), piloto com correspondentes (~49 e R$ 19,04 milhões) e alerta de LTV alto em propostas ainda não contratadas (~24 e R$ 12,29 milhões). **Não são previsões, não foram validados por experimento e não devem ser somados.** Os valores associados não são receita, lucro ou perdas contábeis evitadas.

</details>

## Começar

Requisitos: Windows, Python 3.11 ou superior e PowerShell. Na raiz do repositório:

```powershell
py -m pip install -r requirements.txt
py src/main.py
```

Para executar os testes:

```powershell
py -m unittest discover -s tests -v
```

O extrator usa IA quando executado sem modo explícito e precisa de um endpoint/modelo configurado. Para experimentar sem um serviço de IA, escolha as regras determinísticas:

```powershell
py src/extracao_laudos.py --modo regex
py src/auditoria_laudos.py --json output\laudos_extraidos.json
```

> **Atenção:** não envie laudos a serviços externos sem aprovação do negócio. Nunca coloque chaves de API no código ou no repositório.

## Arquivos gerados

O processamento do funil grava o relatório `output\relatorio_funil.xlsx`, CSVs de apoio, auditoria de qualidade e log. A extração de laudos gera JSON/CSV; a auditoria gera uma planilha com métricas, conferência, referência manual e dados extraídos.

- [Relatório do funil](output/relatorio_funil.xlsx)
- [Relatório de auditoria dos laudos](output/auditoria_laudos.xlsx)
- [Resumo executivo](resumo_executivo.md)
- [Notebook de análise](notebooks/analise_funil.ipynb)

Os CSVs usam `;` como separador, vírgula decimal e BOM UTF-8 para abrir corretamente no Excel em português. O terminal imprime os caminhos efetivos dos arquivos. Se o OneDrive impedir a gravação no projeto, as saídas são direcionadas para `%TEMP%\desafio_bari_output`.

## Rotina semanal

O script executa o funil, extrai e audita os laudos e roda os testes. Por padrão, compara os métodos regex e IA:

```powershell
scripts\rodar_semanal.ps1
```

1. Arquive a exportação original com a data do período e coloque a nova base, com o mesmo cabeçalho, como `propostas_credito.csv` na raiz.
2. Configure e inicie Ollama com `qwen2.5:7b-instruct`, ou use um endpoint aprovado compatível com Chat Completions. O padrão local é `http://localhost:11434/v1`.
3. Para outro provedor, defina `LAUDOS_AI_BASE_URL`, `LAUDOS_AI_MODEL` e, se necessário, `LAUDOS_AI_API_KEY` na sessão do PowerShell. Não grave credenciais no repositório.
4. Execute o script e confira todas as saídas. Para rodar somente IA, use `scripts\rodar_semanal.ps1 -ModoLaudos ia`; sem serviço de IA, escolha explicitamente `scripts\rodar_semanal.ps1 -ModoLaudos regex`.
5. Revise `auditoria_laudos.xlsx`, `auditoria_qualidade.csv`, `laudos_comparacao.csv` quando houver comparação, divergências e campos marcados para revisão. Confirme o volume e o cabeçalho e guarde as saídas junto ao período.

O modo regex é determinístico, não um resultado de IA. A rotina interrompe se qualquer etapa falhar; não considere os arquivos validados sem revisar as auditorias.

## Como a análise funciona

<details>
<summary>Definições e decisões de tratamento</summary>

- Terrenos são excluídos do funil de crédito, mas os 17 laudos de terreno permanecem na análise documental.
- **Chegaram à etapa N:** propostas com `etapa_max_funil >= N`. **Avançaram:** propostas com `etapa_max_funil >= N+1`. É uma aproximação baseada na etapa máxima, não um histórico de transições. Etapas acima do dicionário são mantidas e sinalizadas.
- Somente `Contratada` por correspondência exata conta como contratação. `Desistiu`, `Reprovada crédito` e `Não contratada` são perdas terminais. `Sem retorno`, `Documentação pendente`, `Problema garantia`, `Em análise` e `Pendente` ficam como não terminais.
- O valor solicitado associado a perdas definitivas não é perda contábil. Valores de propostas pendentes não são somados como perdas.
- Contratações com LTV acima de 60%, assinatura anterior à entrada, idade inferior a 18 anos, datas não interpretadas e etapas fora do dicionário são preservadas e sinalizadas para revisão; não são corrigidas ou removidas sem evidência.
- No arquivo atual, as propostas chegaram às etapas 1–6 em volumes de **5.865, 5.609, 4.700, 3.043, 1.892 e 1.128**, respectivamente. Na etapa 3, além das 1.131 perdas terminais, há 526 propostas com status não terminal.

</details>

## Extração dos laudos e IA

O modo `regex` usa regras determinísticas; o modo `ia` consulta o endpoint configurado. A saída da IA deve trazer JSON e trechos literais de evidência. Um campo sem evidência textual correspondente é rejeitado e marcado para revisão.

O benchmark manual em [`data/auditoria_manual_areas_anos.csv`](data/auditoria_manual_areas_anos.csv) cobre **34 valores**: área do terreno e ano nos 17 documentos. O extrator regex obteve 34/34 acertos nesses campos. A referência não cobre todos os demais campos; portanto, essa taxa não deve ser generalizada nem atribuída à IA. Só reporte métricas de IA depois de executar o modelo e comparar a saída com valores conferidos manualmente.

## Limitações e cuidados

- A etapa máxima não contém eventos de transição; taxas de avanço são aproximações por coorte.
- A classificação de perdas e pendências é uma convenção que precisa de validação operacional.
- Intervalos de confiança são aproximações binomiais; o ajuste por perfil controla somente atributos observados. Nenhum dos dois transforma a análise em estimativa causal.
- `taxa_juros_aa` tem conflito entre a unidade descrita no dicionário e o nome da coluna; o campo é mantido e sinalizado.
- Regex e IA podem falhar com documentos em novos formatos. Revisão humana é necessária, principalmente para divergências e campos com impacto financeiro.

## Estrutura do projeto

```text
.
├── propostas_credito.csv             # Base de propostas
├── laudos_avaliacao/                  # 17 laudos em texto
├── data/                              # Referência de auditoria manual
├── notebooks/analise_funil.ipynb      # Análise exploratória
├── src/                               # Tratamento, análise, extração e relatórios
├── scripts/rodar_semanal.ps1          # Rotina semanal automatizada
├── tests/                             # Testes de regressão
├── output/                            # Relatórios gerados
├── DIARIO.md                          # Diário do projeto
└── resumo_executivo.md                # Síntese dos resultados
```

---

<p align="center">
  Projeto de estudo — tempo dedicado: <strong>4 horas</strong>
</p>
