from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def exportar_csv_excel(df: pd.DataFrame, caminho: str | Path) -> None:
    """Write CSVs for direct opening in Excel with Portuguese regional settings."""
    df.to_csv(caminho, index=False, sep=";", decimal=",", encoding="utf-8-sig")


def exportar_tabelas_excel(tabelas: dict[str, pd.DataFrame], caminho: str | Path) -> None:
    with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
        for nome, tabela in tabelas.items():
            _preparar_para_excel(tabela).to_excel(writer, sheet_name=nome[:31], index=False)
        _formatar_workbook(writer.book)


def exportar_relatorio(
    df: pd.DataFrame,
    out_dir: str = "output",
    tabelas: dict[str, pd.DataFrame] | None = None,
    nome_arquivo_excel: str = "relatorio_funil.xlsx",
) -> str:
    pasta = Path(out_dir)
    fallback = Path.home() / "AppData" / "Local" / "Temp" / "desafio_bari_output"

    for candidate in [pasta, fallback]:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            excel_path = candidate / nome_arquivo_excel
            csv_path = candidate / f"{Path(nome_arquivo_excel).stem}.csv"
            with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
                _preparar_para_excel(df).to_excel(writer, sheet_name="Base tratada", index=False)
                for nome, tabela in (tabelas or {}).items():
                    _preparar_para_excel(tabela).to_excel(writer, sheet_name=nome[:31], index=False)
                _formatar_workbook(writer.book)
                if tabelas:
                    _adicionar_visao_executiva(writer.book, tabelas)
            exportar_csv_excel(df, csv_path)
            return str(excel_path)
        except OSError:
            continue

    raise OSError("Não foi possível escrever o relatório em nenhum diretório disponível.")


def _formatar_workbook(workbook) -> None:
    azul = "17365D"
    cinza_claro = "F2F6FA"
    largura_ampla = ("decisao", "hipotese", "observacao", "onus", "endereco", "revisao", "leitura")
    for worksheet in workbook.worksheets:
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        worksheet.sheet_view.showGridLines = False
        worksheet.sheet_properties.tabColor = azul
        for cell in worksheet[1]:
            cell.fill = PatternFill("solid", fgColor=azul)
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        linhas_cabecalho = 2
        for indice in range(1, worksheet.max_column + 1):
            titulo = str(worksheet.cell(1, indice).value or "").casefold()
            largura_amostra = min(worksheet.max_row, 250)
            maior = max(
                (len(str(worksheet.cell(linha, indice).value or "")) for linha in range(1, largura_amostra + 1)),
                default=0,
            )
            largura = min(max(maior + 2, min(len(titulo) + 2, 18), 12), 36)
            if any(palavra in titulo for palavra in largura_ampla):
                largura = min(max(largura, 32), 58)
            worksheet.column_dimensions[get_column_letter(indice)].width = largura

            eh_percentual = (
                "conversao" in titulo
                or "taxa_avanco" in titulo
                or titulo == "ltv_calculado"
                or any(palavra in titulo for palavra in (
                    "cobertura_correspondentes", "uplift_assumido", "padronizado",
                    "diferenca_", "ic95", "acuracia", "precisao", "recall", "f1_exato",
                ))
            )
            eh_data = "data" in titulo or titulo.endswith("_em")
            if eh_percentual:
                for linha in range(2, worksheet.max_row + 1):
                    celula = worksheet.cell(linha, indice)
                    celula.number_format = "0.00%"
            elif any(palavra in titulo for palavra in ("valor_", "ticket_medio", "solicitado", "renda_mensal")):
                for linha in range(2, worksheet.max_row + 1):
                    celula = worksheet.cell(linha, indice)
                    celula.number_format = 'R$ #,##0.00;[Red]-R$ #,##0.00'
            elif eh_data:
                for linha in range(2, worksheet.max_row + 1):
                    celula = worksheet.cell(linha, indice)
                    celula.number_format = "dd/mm/yyyy"

            for linha in range(2, worksheet.max_row + 1):
                celula = worksheet.cell(linha, indice)
                celula.alignment = Alignment(vertical="top", wrap_text=largura > 27)
                if linha % 2 == 0:
                    celula.fill = PatternFill("solid", fgColor=cinza_claro)
        worksheet.row_dimensions[1].height = min(max(36, 18 * linhas_cabecalho), 72)


def _preparar_para_excel(df: pd.DataFrame) -> pd.DataFrame:
    resultado = df.copy()
    for coluna in resultado.columns:
        titulo = str(coluna).casefold()
        if "data" in titulo or titulo.endswith("_em"):
            original = resultado[coluna]
            convertido = pd.to_datetime(original, format="ISO8601", errors="coerce")
            pendentes = convertido.isna() & original.notna()
            convertido.loc[pendentes] = pd.to_datetime(
                original.loc[pendentes], format="mixed", dayfirst=True, errors="coerce"
            )
            resultado[coluna] = convertido.where(convertido.notna(), original)
    for coluna in resultado.select_dtypes(include=["bool"]).columns:
        resultado[coluna] = resultado[coluna].map({True: "Sim", False: "Não"})
    return resultado


def _adicionar_visao_executiva(workbook, tabelas: dict[str, pd.DataFrame]) -> None:
    resumo = tabelas.get("Resumo")
    if resumo is None or resumo.empty:
        return

    valores = resumo.iloc[0].to_dict()
    funil = tabelas.get("Funil progressivo")
    perdas = tabelas.get("Perda por etapa")
    status = tabelas.get("Status")
    if funil is None or funil.empty:
        return

    contratadas = 0
    if status is not None and {"status_final", "propostas"}.issubset(status.columns):
        contratadas = int(status.loc[status["status_final"].eq("Contratada"), "propostas"].sum())

    perdas_etapa = None
    if perdas is not None and not perdas.empty and "propostas_perdidas" in perdas.columns:
        perdas_etapa = perdas.loc[perdas["propostas_perdidas"].idxmax()]

    if "Visão geral" in workbook.sheetnames:
        del workbook["Visão geral"]
    ws = workbook.create_sheet("Visão geral", 0)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = "16A6A1"
    ws.freeze_panes = "A8"
    for col in range(1, 13):
        ws.column_dimensions[get_column_letter(col)].width = 15

    ws.merge_cells("A1:L1")
    ws["A1"] = "DIAGNÓSTICO DO FUNIL DE CRÉDITO"
    ws["A1"].fill = PatternFill("solid", fgColor="17365D")
    ws["A1"].font = Font(name="Aptos Display", size=20, bold=True, color="FFFFFF")
    ws["A1"].alignment = Alignment(vertical="center", indent=1)
    ws.row_dimensions[1].height = 46
    ws.merge_cells("A2:L2")
    ws["A2"] = "Indicadores observados para orientar investigação; associações não comprovam causalidade."
    ws["A2"].font = Font(name="Aptos", size=11, italic=True, color="52657A")
    ws["A2"].alignment = Alignment(vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[2].height = 28

    cards = [
        ("PROPOSTAS ANALISADAS", valores.get("registros_apos_tratamento"), "#,##0"),
        ("CONVERSÃO GERAL", valores.get("conversao_geral"), "0.0%"),
        ("CONTRATADAS", contratadas, "#,##0"),
        ("PERDAS DEFINITIVAS", valores.get("perdidas_definitivas"), "#,##0"),
    ]
    for indice, (rotulo, valor, formato) in enumerate(cards):
        inicio = indice * 3 + 1
        fim = inicio + 2
        ws.merge_cells(start_row=4, start_column=inicio, end_row=4, end_column=fim)
        ws.merge_cells(start_row=5, start_column=inicio, end_row=6, end_column=fim)
        titulo = ws.cell(4, inicio, rotulo)
        titulo.fill = PatternFill("solid", fgColor="17365D")
        titulo.font = Font(name="Aptos", size=10, bold=True, color="FFFFFF")
        titulo.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        numero = ws.cell(5, inicio, valor)
        numero.number_format = formato
        numero.fill = PatternFill("solid", fgColor="E7F5F4")
        numero.font = Font(name="Aptos Display", size=20, bold=True, color="16A6A1")
        numero.alignment = Alignment(horizontal="center", vertical="center")
        for linha in range(4, 7):
            for coluna in range(inicio, fim + 1):
                ws.cell(linha, coluna).border = Border(bottom=Side(style="thin", color="D9E2F0"))
    ws.row_dimensions[4].height = 34
    ws.row_dimensions[5].height = 28
    ws.row_dimensions[6].height = 22

    ws.merge_cells("A8:L8")
    ws["A8"] = "PROGRESSÃO DO FUNIL"
    ws["A8"].fill = PatternFill("solid", fgColor="17365D")
    ws["A8"].font = Font(name="Aptos", size=11, bold=True, color="FFFFFF")
    ws["A8"].alignment = Alignment(vertical="center", indent=1)
    colunas = [
        ("etapa", "Etapa"),
        ("chegaram_a_etapa", "Chegaram"),
        ("avancaram_para_proxima", "Avançaram"),
        ("perdidas_definitivas_nesta_etapa", "Perdas definitivas"),
        ("ainda_em_andamento_ou_status_incerto", "Em andamento / incerto"),
        ("taxa_avanco_observada", "Taxa de avanço"),
    ]
    for indice, (_, titulo) in enumerate(colunas, 1):
        celula = ws.cell(9, indice, titulo)
        celula.fill = PatternFill("solid", fgColor="DCE8F3")
        celula.font = Font(name="Aptos", size=9, bold=True, color="17365D")
        celula.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[9].height = 34

    for linha, registro in enumerate(funil.to_dict("records"), 10):
        for coluna, (campo, _) in enumerate(colunas, 1):
            celula = ws.cell(linha, coluna, registro.get(campo))
            celula.font = Font(name="Aptos", size=10, color="23364D")
            celula.alignment = Alignment(horizontal="center", vertical="center")
            if linha % 2 == 0:
                celula.fill = PatternFill("solid", fgColor="F2F6FA")
            celula.border = Border(bottom=Side(style="hair", color="D9E2F0"))
        ws.cell(linha, 6).number_format = "0.0%"
    ws.conditional_formatting.add(
        f"F10:F{9 + len(funil)}",
        DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color="16A6A1"),
    )
    for coluna, largura in {1: 11, 2: 15, 3: 15, 4: 19, 5: 22, 6: 16}.items():
        ws.column_dimensions[get_column_letter(coluna)].width = largura

    grafico = BarChart()
    grafico.type = "bar"
    grafico.style = 10
    grafico.title = "Propostas que chegaram a cada etapa"
    grafico.y_axis.title = "Etapa"
    grafico.x_axis.title = "Propostas"
    grafico.height = 7
    grafico.width = 13
    grafico.legend = None
    grafico.add_data(
        Reference(ws, min_col=2, min_row=9, max_row=9 + len(funil)),
        titles_from_data=True,
    )
    grafico.set_categories(Reference(ws, min_col=1, min_row=10, max_row=9 + len(funil)))
    grafico.series[0].graphicalProperties.solidFill = "16A6A1"
    grafico.series[0].graphicalProperties.line.solidFill = "16A6A1"
    ws.add_chart(grafico, "H9")

    ws.merge_cells("A18:L18")
    ws["A18"] = "LEITURA E RESSALVAS"
    ws["A18"].fill = PatternFill("solid", fgColor="17365D")
    ws["A18"].font = Font(name="Aptos", size=11, bold=True, color="FFFFFF")
    ws["A18"].alignment = Alignment(vertical="center", indent=1)
    if perdas_etapa is not None:
        valor_perdido = perdas_etapa.get("valor_solicitado_perdido")
        etapa = perdas_etapa.get("etapa_max_funil")
        if pd.notna(etapa) and float(etapa).is_integer():
            etapa = int(etapa)
        valor_texto = (
            f"R$ {valor_perdido:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            if pd.notna(valor_perdido) else "valor não disponível"
        )
        quantidade = f"{int(perdas_etapa.get('propostas_perdidas', 0)):,}".replace(",", ".")
        leitura = (
            f"A etapa {etapa} teve "
            f"{quantidade} perdas definitivas "
            f"({valor_texto} em valores solicitados). Esse montante não representa perda contábil "
            "ou receita garantida; pendências não são contabilizadas como perdas."
        )
    else:
        leitura = "Os resultados são descritivos e não demonstram, isoladamente, efeito causal."
    ws.merge_cells("A19:L21")
    ws["A19"] = leitura + " Os cenários de impacto são hipóteses, não previsões."
    ws["A19"].fill = PatternFill("solid", fgColor="FFF6E5")
    ws["A19"].font = Font(name="Aptos", size=11, color="684B12")
    ws["A19"].alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    ws["A19"].border = Border(left=Side(style="thick", color="E6A23C"))
    for linha in range(19, 22):
        ws.row_dimensions[linha].height = 24
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.print_area = "A1:L21"
