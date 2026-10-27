from __future__ import annotations

import numpy as np
import pandas as pd


ETAPAS_DICIONARIO = tuple(range(1, 7))


def _status(df: pd.DataFrame) -> pd.Series:
    if "status_classificado" in df.columns:
        return df["status_classificado"].astype(str)
    valores = df["status_final"].astype(str).str.strip().str.casefold()
    return valores.map(
        lambda valor: "contratada" if valor == "contratada"
        else "perdida_definitiva" if valor in {"desistiu", "reprovada crédito", "não contratada"}
        else "em_andamento" if valor in {"sem retorno", "documentação pendente", "problema garantia", "em análise", "pendente"}
        else "status_nao_classificado"
    )


def _contratada_mask(df: pd.DataFrame) -> pd.Series:
    return _status(df).eq("contratada")


def _wilson_intervalo(sucessos: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total <= 0:
        return (float("nan"), float("nan"))
    p = sucessos / total
    denominador = 1 + z * z / total
    centro = (p + z * z / (2 * total)) / denominador
    margem = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominador
    return max(0.0, centro - margem), min(1.0, centro + margem)


def calcular_conversao(df: pd.DataFrame) -> float:
    return float(_contratada_mask(df).mean()) if len(df) else float("nan")


def conversao_por_etapa(df: pd.DataFrame) -> pd.DataFrame:
    dados = df.copy()
    dados["contratada"] = _contratada_mask(dados)
    etapas = (
        dados.groupby("etapa_max_funil", dropna=False)
        .agg(
            propostas_com_etapa_maxima=("id_proposta", "count"),
            contratadas=("contratada", "sum"),
        )
        .reset_index()
    )
    etapas["conversao_no_coorte"] = etapas["contratadas"] / etapas["propostas_com_etapa_maxima"]
    return etapas.sort_values("etapa_max_funil")


def funil_progressao(df: pd.DataFrame) -> pd.DataFrame:
    """Counts stage reach and observed movement inferred from maximum stage."""
    etapa = pd.to_numeric(df["etapa_max_funil"], errors="coerce")
    registros = []
    for atual in ETAPAS_DICIONARIO:
        chegaram = int((etapa >= atual).sum())
        avancaram = int((etapa >= atual + 1).sum()) if atual < max(ETAPAS_DICIONARIO) else np.nan
        pararam = int((etapa == atual).sum())
        contratadas_etapa = int(((etapa == atual) & _contratada_mask(df)).sum())
        limite = int(((etapa == atual) & _status(df).eq("perdida_definitiva")).sum())
        em_andamento = int(((etapa == atual) & _status(df).isin(["em_andamento", "status_nao_classificado"])).sum())
        registros.append({
            "etapa": atual,
            "chegaram_a_etapa": chegaram,
            "avancaram_para_proxima": avancaram,
            "terminaram_observadas_nesta_etapa": pararam,
            "contratadas_com_etapa_maxima_aqui": contratadas_etapa,
            "perdidas_definitivas_nesta_etapa": limite,
            "ainda_em_andamento_ou_status_incerto": em_andamento,
            "taxa_avanco_observada": avancaram / chegaram if chegaram and atual < max(ETAPAS_DICIONARIO) else np.nan,
            "etapas_fora_dicionario_posteriores": int((etapa > 6).sum()) if atual == max(ETAPAS_DICIONARIO) else 0,
        })
    return pd.DataFrame(registros)


def resumo_status(df: pd.DataFrame) -> pd.DataFrame:
    dados = pd.DataFrame({"status_final": df["status_final"].astype(str), "situacao": _status(df)})
    return (
        dados.groupby(["situacao", "status_final"], dropna=False)
        .size().rename("propostas").reset_index()
        .sort_values(["situacao", "propostas"], ascending=[True, False])
    )


def perda_financeira_por_etapa(df: pd.DataFrame) -> pd.DataFrame:
    perdidas = df.loc[_status(df).eq("perdida_definitiva")]
    return (
        perdidas.groupby("etapa_max_funil", dropna=False)["valor_solicitado"]
        .agg(propostas_perdidas="size", valor_solicitado_perdido="sum")
        .reset_index()
        .sort_values("valor_solicitado_perdido", ascending=False)
    )


def conversao_por_canal(df: pd.DataFrame) -> pd.DataFrame:
    dados = df.assign(contratada=_contratada_mask(df))
    resultado = (
        dados.groupby("canal_origem", dropna=False)
        .agg(propostas=("id_proposta", "size"), contratadas=("contratada", "sum"))
        .reset_index()
    )
    resultado["conversao"] = resultado["contratadas"] / resultado["propostas"]
    intervalos = [_wilson_intervalo(int(r.contratadas), int(r.propostas)) for r in resultado.itertuples()]
    resultado["ic95_inferior"] = [par[0] for par in intervalos]
    resultado["ic95_superior"] = [par[1] for par in intervalos]
    return resultado.sort_values("conversao", ascending=False)


def faixa_ltv_conversao(df: pd.DataFrame) -> pd.DataFrame:
    dados = df.copy()
    bins = [float("-inf"), 0.40, 0.50, 0.60, 0.70, float("inf")]
    labels = ["<=40%", ">40-50%", ">50-60%", ">60-70%", ">70%"]
    dados["faixa_ltv"] = pd.cut(dados["ltv_calculado"], bins=bins, labels=labels)
    dados["contratada"] = _contratada_mask(dados)
    retorno = dados.groupby("faixa_ltv", observed=False).agg(
        propostas=("id_proposta", "count"), contratadas=("contratada", "sum")
    ).reset_index()
    retorno["conversao"] = retorno["contratadas"] / retorno["propostas"].replace(0, np.nan)
    return retorno


def score_vs_conversao(df: pd.DataFrame) -> pd.DataFrame:
    dados = df.copy()
    bins = [float("-inf"), 599, 649, 699, 749, 799, 850, float("inf")]
    labels = ["<=599", "600-649", "650-699", "700-749", "750-799", "800-850", ">850"]
    dados["faixa_score"] = pd.cut(dados["score_credito"], bins=bins, labels=labels)
    dados["contratada"] = _contratada_mask(dados)
    retorno = dados.groupby("faixa_score", observed=False).agg(
        propostas=("id_proposta", "count"), contratadas=("contratada", "sum")
    ).reset_index()
    retorno["conversao"] = retorno["contratadas"] / retorno["propostas"].replace(0, np.nan)
    return retorno


def conversao_por_recorrencia(df: pd.DataFrame) -> pd.DataFrame:
    dados = df.assign(contratada=_contratada_mask(df))
    retorno = dados.groupby("flag_cliente_recorrente", dropna=False).agg(
        propostas=("id_proposta", "size"), contratadas=("contratada", "sum")
    ).reset_index()
    retorno["conversao"] = retorno["contratadas"] / retorno["propostas"]
    return retorno


def conversao_por_mes(df: pd.DataFrame) -> pd.DataFrame:
    dados = df.loc[df["data_entrada"].notna()].copy()
    dados["mes"] = pd.to_datetime(dados["data_entrada"]).dt.to_period("M").astype(str)
    dados["contratada"] = _contratada_mask(dados)
    retorno = (
        dados.groupby("mes")
        .agg(propostas=("id_proposta", "size"), contratadas=("contratada", "sum"))
        .reset_index().sort_values("mes")
    )
    retorno["conversao"] = retorno["contratadas"] / retorno["propostas"]
    intervalos = [_wilson_intervalo(int(r.contratadas), int(r.propostas)) for r in retorno.itertuples()]
    retorno["ic95_inferior"] = [par[0] for par in intervalos]
    retorno["ic95_superior"] = [par[1] for par in intervalos]
    return retorno


def conversao_por_semestre(df: pd.DataFrame) -> pd.DataFrame:
    dados = df.loc[df["data_entrada"].notna()].copy()
    datas = pd.to_datetime(dados["data_entrada"])
    dados["periodo"] = datas.dt.year.astype(str) + "-S" + np.where(datas.dt.month <= 6, "1", "2")
    dados["contratada"] = _contratada_mask(dados)
    retorno = dados.groupby("periodo").agg(
        propostas=("id_proposta", "size"), contratadas=("contratada", "sum")
    ).reset_index().sort_values("periodo")
    retorno["conversao"] = retorno["contratadas"] / retorno["propostas"]
    intervalos = [_wilson_intervalo(int(r.contratadas), int(r.propostas)) for r in retorno.itertuples()]
    retorno["ic95_inferior"] = [par[0] for par in intervalos]
    retorno["ic95_superior"] = [par[1] for par in intervalos]
    return retorno


def comparacao_semestres_ano_a_ano(df: pd.DataFrame) -> pd.DataFrame:
    semestres = conversao_por_semestre(df).set_index("periodo")
    linhas = []
    for semestre in ("S1", "S2"):
        periodo_anterior, periodo_atual = f"2024-{semestre}", f"2025-{semestre}"
        if periodo_anterior not in semestres.index or periodo_atual not in semestres.index:
            continue
        anterior, atual = semestres.loc[periodo_anterior], semestres.loc[periodo_atual]
        diferenca = float(atual["conversao"] - anterior["conversao"])
        erro = float(np.sqrt(
            anterior["conversao"] * (1 - anterior["conversao"]) / anterior["propostas"]
            + atual["conversao"] * (1 - atual["conversao"]) / atual["propostas"]
        ))
        linhas.append({
            "semestre_comparado": semestre,
            "periodo_anterior": periodo_anterior,
            "propostas_anterior": int(anterior["propostas"]),
            "conversao_anterior": float(anterior["conversao"]),
            "periodo_atual": periodo_atual,
            "propostas_atual": int(atual["propostas"]),
            "conversao_atual": float(atual["conversao"]),
            "diferenca_pp_atual_menos_anterior": diferenca,
            "ic95_diferenca_inferior": diferenca - 1.96 * erro,
            "ic95_diferenca_superior": diferenca + 1.96 * erro,
            "leitura": "IC inclui zero: queda não confirmada" if diferenca - 1.96 * erro <= 0 <= diferenca + 1.96 * erro else "diferença observada; investigar composição e causalidade",
        })
    return pd.DataFrame(linhas)


def comparacao_correspondente_perfil(df: pd.DataFrame) -> pd.DataFrame:
    """Directly standardize channel rates over matched score/LTV/property/recurrence strata."""
    dados = df.copy()
    dados["grupo_canal"] = np.where(dados["canal_origem"].eq("correspondente"), "correspondente", "outros_canais")
    dados["contratada"] = _contratada_mask(dados)
    dados["faixa_score"] = pd.cut(dados["score_credito"], [-np.inf, 599, 649, 699, 749, 799, 850, np.inf])
    dados["faixa_ltv"] = pd.cut(dados["ltv_calculado"], [-np.inf, .4, .5, .6, .7, np.inf])
    chaves = ["faixa_score", "faixa_ltv", "tipo_imovel", "flag_cliente_recorrente"]
    validos = dados.dropna(subset=chaves)
    celulas = validos.groupby(chaves + ["grupo_canal"], observed=True).agg(
        n=("id_proposta", "size"), contratadas=("contratada", "sum")
    ).reset_index()
    tabela = celulas.pivot(index=chaves, columns="grupo_canal", values=["n", "contratadas"])
    required = [("n", "correspondente"), ("n", "outros_canais"), ("contratadas", "correspondente"), ("contratadas", "outros_canais")]
    if tabela.empty or any(col not in tabela.columns for col in required):
        return pd.DataFrame([{"metric": "sem suporte comum suficiente"}])
    comum = tabela.dropna(subset=required).copy()
    comum = comum[(comum[("n", "correspondente")] > 0) & (comum[("n", "outros_canais")] > 0)]
    ncor_total = int((dados["grupo_canal"] == "correspondente").sum())
    ncor_comum = int(comum[("n", "correspondente")].sum()) if len(comum) else 0
    if ncor_comum == 0:
        return pd.DataFrame([{"metric": "sem suporte comum suficiente", "n_correspondentes_total": ncor_total}])
    pesos = comum[("n", "correspondente")] / ncor_comum
    p_cor = comum[("contratadas", "correspondente")] / comum[("n", "correspondente")]
    p_out = comum[("contratadas", "outros_canais")] / comum[("n", "outros_canais")]
    cor_std = float((pesos * p_cor).sum())
    out_std = float((pesos * p_out).sum())
    var_cor = float((pesos.pow(2) * p_cor * (1 - p_cor) / comum[("n", "correspondente")]).sum())
    var_out = float((pesos.pow(2) * p_out * (1 - p_out) / comum[("n", "outros_canais")]).sum())
    diferenca = cor_std - out_std
    erro = float(np.sqrt(var_cor + var_out))
    return pd.DataFrame([{
        "correspondente_padronizado": cor_std,
        "outros_canais_padronizados": out_std,
        "diferenca_correspondente_menos_outros": diferenca,
        "ic95_diferenca_inferior": diferenca - 1.96 * erro,
        "ic95_diferenca_superior": diferenca + 1.96 * erro,
        "correspondentes_em_suporte_comum": ncor_comum,
        "correspondentes_total": ncor_total,
        "cobertura_correspondentes": ncor_comum / ncor_total if ncor_total else np.nan,
        "estratos_comuns": len(comum),
    }])


def impacto_recomendacoes(df: pd.DataFrame) -> pd.DataFrame:
    """Scenario estimates only; uplifts are explicit assumptions, not forecasts."""
    status = _status(df)
    ltv_alto = df["ltv_calculado"] > 0.60
    cohorts = [
        ("Investigar e reduzir abandono na etapa 3", (df["etapa_max_funil"] == 3) & status.eq("perdida_definitiva"), 0.03,
         "+3 p.p. de contratação no coorte de perdas definitivas da etapa 3"),
        ("Piloto de melhoria com correspondentes", df["canal_origem"].eq("correspondente"), 0.03,
         "+3 p.p. absolutos sobre o canal correspondente"),
        ("Alerta preventivo para LTV > 60%", ltv_alto & ~status.eq("contratada"), 0.03,
         "+3 p.p. absolutos entre propostas ainda não contratadas com LTV > 60%; inclui pendências ainda resolvíveis"),
    ]
    linhas = []
    for recomendacao, mascara, uplift, hipotese in cohorts:
        coorte = df.loc[mascara]
        n = len(coorte)
        incrementais = n * uplift
        ticket_medio = float(coorte["valor_solicitado"].mean()) if n else 0.0
        linhas.append({
            "recomendacao": recomendacao,
            "propostas_alvo": n,
            "uplift_assumido_pp": uplift,
            "contratos_incrementais_cenario": incrementais,
            "valor_solicitado_associado_cenario": incrementais * ticket_medio,
            "hipotese_nao_validada": hipotese + "; ticket médio atual permanece constante; sem efeito causal garantido",
        })
    return pd.DataFrame(linhas)


def resumo_execucao(df: pd.DataFrame) -> dict[str, float | int]:
    status = _status(df)
    perdas_etapa_3 = df.loc[
        (df["etapa_max_funil"] == 3) & status.eq("perdida_definitiva"), "valor_solicitado"
    ].sum()
    return {
        "registros_apos_tratamento": int(len(df)),
        "conversao_geral": float(calcular_conversao(df)),
        "ltv_acima_60": float((df["ltv_calculado"] > 0.60).mean()),
        "contratadas_com_ltv_acima_60": int(df.get("flag_contratada_ltv_acima_60", (status.eq("contratada") & (df["ltv_calculado"] > .6))).sum()),
        "perdidas_definitivas": int(status.eq("perdida_definitiva").sum()),
        "em_andamento": int(status.eq("em_andamento").sum()),
        "status_nao_classificado": int(status.eq("status_nao_classificado").sum()),
        "perda_etapa_3": float(perdas_etapa_3),
        "canal_correspondente_conversao": float(
            _contratada_mask(df.loc[df["canal_origem"] == "correspondente"]).mean()
        ),
    }
