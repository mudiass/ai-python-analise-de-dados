from __future__ import annotations

import re
from typing import Any

import pandas as pd


def limpar_canal(valor: Any) -> str:
    if pd.isna(valor):
        return ""
    texto = str(valor).strip().lower().replace("  ", " ")
    normalizacoes = {
        "organico": "orgânico",
        "orgânico": "orgânico",
        "indicação": "indicação",
        "indicacao": "indicação",
        "mídia paga": "mídia paga",
        "midia paga": "mídia paga",
        "parceria": "parceria",
        "correspondente": "correspondente",
    }
    texto = texto.strip()
    for chave, valor_padrao in normalizacoes.items():
        if texto == chave:
            return valor_padrao
    return texto


def parse_moeda(valor: Any) -> float:
    if pd.isna(valor):
        return float("nan")
    if isinstance(valor, (int, float)):
        return float(valor)
    s = str(valor).strip()
    if s in {"", "nan", "None", "NULL"}:
        return float("nan")

    negativo_parenteses = s.startswith("(") and s.endswith(")")
    s = re.sub(r"[^0-9,.\-]", "", s)
    if not s or s in {"-", ".", ","}:
        return float("nan")

    # Aceita tanto números já decimais (461158.85) quanto moeda pt-BR
    # (461.158,85), sem remover o ponto decimal dos valores numéricos do CSV.
    if "." in s and "," in s:
        separador_decimal = "." if s.rfind(".") > s.rfind(",") else ","
        separador_milhar = "," if separador_decimal == "." else "."
        s = s.replace(separador_milhar, "")
        if separador_decimal == ",":
            s = s.replace(",", ".")
    elif "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1:
        partes = s.split(".")
        if all(len(parte) == 3 for parte in partes[1:]):
            s = "".join(partes)
        else:
            s = "".join(partes[:-1]) + "." + partes[-1]
    elif "." in s:
        inteiro, decimal = s.split(".")
        if len(decimal) == 3 and len(inteiro.lstrip("-")) <= 3:
            s = inteiro + decimal

    try:
        resultado = float(s)
        return -resultado if negativo_parenteses else resultado
    except ValueError:
        return float("nan")


def parse_date(value: Any) -> pd.Timestamp | pd.api.typing.NaTType:
    if pd.isna(value):
        return pd.NaT
    s = str(value).strip()
    if s in {"", "nan", "None", "NULL"}:
        return pd.NaT
    formatos = (
        (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"),
        (r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?", None),
        (r"\d{2}/\d{2}/\d{4}", "%d/%m/%Y"),
        (r"\d{2}/\d{2}/\d{2}", "%d/%m/%y"),
        (r"\d{2}-\d{2}-\d{4}", "%d-%m-%Y"),
        (r"\d{2}-\d{2}-\d{2}", "%d-%m-%y"),
        (r"\d{2}\.\d{2}\.\d{4}", "%d.%m.%Y"),
    )
    for padrao, formato in formatos:
        if re.fullmatch(padrao, s):
            return pd.to_datetime(s, format=formato, dayfirst=True, errors="coerce")
    return pd.NaT


def classificar_status(valor: Any) -> str:
    status = str(valor).strip().casefold()
    if status == "contratada":
        return "contratada"
    if status in {"desistiu", "reprovada crédito", "não contratada"}:
        return "perdida_definitiva"
    if status in {"sem retorno", "documentação pendente", "problema garantia", "em análise", "pendente"}:
        return "em_andamento"
    return "status_nao_classificado"


def tratar_base(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # Preserve source dates so a failed parse remains visible in the audit.
    for coluna in ["data_entrada", "data_assinatura_contrato"]:
        if coluna in df.columns:
            df[f"{coluna}_original"] = df[coluna]

    df = df[df["tipo_imovel"].astype(str).str.strip().str.lower() != "terreno"].copy()

    df["canal_origem"] = df["canal_origem"].apply(limpar_canal)
    df["tipo_imovel"] = df["tipo_imovel"].astype(str).str.strip()

    colunas_monetarias = [
        "valor_imovel",
        "valor_solicitado",
        "renda_mensal_declarada",
    ]
    for coluna in colunas_monetarias:
        if coluna in df.columns:
            df[coluna] = df[coluna].apply(parse_moeda)

    alertas: dict[str, pd.Series] = {}
    for coluna in ["data_entrada", "data_assinatura_contrato"]:
        if coluna in df.columns:
            original = df[f"{coluna}_original"]
            df[coluna] = original.apply(parse_date)
            alertas[f"{coluna}_invalida"] = original.astype(str).str.strip().ne("") & original.notna() & df[coluna].isna()
            df[f"{coluna}_invalida"] = alertas[f"{coluna}_invalida"]

    numericos = [
        "prazo_meses",
        "score_credito",
        "idade_cliente",
        "flag_cliente_recorrente",
        "etapa_max_funil",
        "tempo_analise_dias",
        "taxa_juros_aa",
    ]
    for coluna in numericos:
        if coluna in df.columns:
            df[coluna] = pd.to_numeric(df[coluna], errors="coerce")

    df["ltv_calculado"] = df["valor_solicitado"] / df["valor_imovel"]
    df["flag_ltv_acima_60"] = df["ltv_calculado"] > 0.60

    df["status_final"] = df["status_final"].astype(str).str.strip()
    df["status_classificado"] = df["status_final"].apply(classificar_status)
    df["observacao_dados"] = ""
    df.loc[df["status_classificado"].eq("em_andamento"), "observacao_dados"] = "status não terminal/pendência; não contar como perda definitiva"
    df.loc[df["status_classificado"].eq("status_nao_classificado"), "observacao_dados"] = "status precisa de classificação manual"
    if "etapa_max_funil" in df.columns:
        mascara_etapa_invalida = df["etapa_max_funil"] > 6
        df.loc[mascara_etapa_invalida, "observacao_dados"] = df.loc[mascara_etapa_invalida, "observacao_dados"].apply(
            lambda valor: "; ".join(item for item in [valor, "etapa_max_funil acima do dicionário"] if item)
        )

    for nome, mascara in alertas.items():
        df.loc[mascara, "observacao_dados"] = df.loc[mascara, "observacao_dados"].apply(
            lambda valor: "; ".join(item for item in [valor, f"{nome}: valor original não interpretado"] if item)
        )

    df["flag_contratada_ltv_acima_60"] = df["status_classificado"].eq("contratada") & df["flag_ltv_acima_60"]
    df["flag_assinatura_antes_entrada"] = (
        df["data_assinatura_contrato"].notna()
        & df["data_entrada"].notna()
        & (df["data_assinatura_contrato"] < df["data_entrada"])
    )
    df["flag_idade_menor_18"] = df["idade_cliente"].lt(18)

    for coluna, mensagem in [
        ("flag_contratada_ltv_acima_60", "contratação acima do limite de LTV; validar política/exceção"),
        ("flag_assinatura_antes_entrada", "assinatura anterior à entrada; verificar datas de origem"),
        ("flag_idade_menor_18", "idade inferior a 18 anos; validar cadastro/regras aplicáveis"),
    ]:
        df.loc[df[coluna], "observacao_dados"] = df.loc[df[coluna], "observacao_dados"].apply(
            lambda valor: "; ".join(item for item in [valor, mensagem] if item)
        )

    df["observacao_taxa_juros"] = ""
    if "taxa_juros_aa" in df.columns:
        df.loc[df["taxa_juros_aa"].notna(), "observacao_taxa_juros"] = "campo em % a.m. no dicionário, nome sugere aa"

    return df


def auditoria_qualidade(df_tratado: pd.DataFrame) -> pd.DataFrame:
    """Return one auditable record per anomaly without deleting source rows."""
    verificacoes = [
        (
            "contratada_ltv_acima_60",
            df_tratado["flag_contratada_ltv_acima_60"],
            "Revisar exceção de política e valores de garantia; manter o contrato e não reclassificar automaticamente.",
        ),
        (
            "assinatura_antes_entrada",
            df_tratado["flag_assinatura_antes_entrada"],
            "Conferir sistemas de origem/fuso e corrigir datas somente com evidência; manter o registro sinalizado.",
        ),
        (
            "idade_menor_18",
            df_tratado["flag_idade_menor_18"],
            "Validar identidade, idade na data da proposta e regra de elegibilidade; não inferir erro nem apagar o caso.",
        ),
        (
            "data_entrada_nao_interpretada",
            df_tratado.get("data_entrada_invalida", pd.Series(False, index=df_tratado.index)),
            "Verificar formato/data no arquivo-fonte; a data foi mantida na coluna *_original e não entra em análise temporal.",
        ),
        (
            "data_assinatura_nao_interpretada",
            df_tratado.get("data_assinatura_contrato_invalida", pd.Series(False, index=df_tratado.index)),
            "Verificar formato/data no arquivo-fonte; a data foi mantida na coluna *_original.",
        ),
        (
            "etapa_fora_dicionario",
            pd.to_numeric(df_tratado["etapa_max_funil"], errors="coerce").gt(6),
            "Preservar a etapa original e validar o dicionário com a área de negócio.",
        ),
    ]
    colunas_contexto = [
        coluna for coluna in [
            "id_proposta", "status_final", "status_classificado", "tipo_imovel", "idade_cliente",
            "ltv_calculado", "data_entrada_original", "data_assinatura_contrato_original", "etapa_max_funil",
        ] if coluna in df_tratado.columns
    ]
    registros: list[pd.DataFrame] = []
    for codigo, mascara, decisao in verificacoes:
        selecionados = df_tratado.loc[mascara.fillna(False), colunas_contexto].copy()
        if selecionados.empty:
            continue
        selecionados.insert(0, "anomalia", codigo)
        selecionados["decisao_tratamento"] = decisao
        registros.append(selecionados)
    if not registros:
        return pd.DataFrame(columns=["anomalia", *colunas_contexto, "decisao_tratamento"])
    return pd.concat(registros, ignore_index=True)
