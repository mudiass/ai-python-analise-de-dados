from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from analise import (
    conversao_por_canal,
    conversao_por_etapa,
    conversao_por_mes,
    conversao_por_semestre,
    conversao_por_recorrencia,
    comparacao_correspondente_perfil,
    comparacao_semestres_ano_a_ano,
    faixa_ltv_conversao,
    funil_progressao,
    impacto_recomendacoes,
    perda_financeira_por_etapa,
    resumo_execucao,
    resumo_status,
    score_vs_conversao,
)
from relatorio import exportar_csv_excel, exportar_relatorio
from tratamento import auditoria_qualidade, tratar_base


PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_CSV = PROJECT_ROOT / "propostas_credito.csv"
LOG_PATH = PROJECT_ROOT / "logs" / "execucao.log"
FALLBACK_LOG_PATH = Path.home() / "AppData" / "Local" / "Temp" / "desafio_bari_execucao.log"


def configurar_log() -> logging.Logger:
    candidate_paths = [LOG_PATH, FALLBACK_LOG_PATH]
    logger = logging.getLogger("desafio_bari")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    for path in candidate_paths:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
            logger.addHandler(handler)
            return logger
        except OSError:
            continue

    raise OSError("Não foi possível criar arquivo de log em nenhum caminho disponível.")


def validar_arquivo() -> None:
    if not RAW_CSV.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {RAW_CSV}")

    df = pd.read_csv(RAW_CSV, encoding="utf-8-sig")
    colunas_esperadas = {
        "id_proposta",
        "data_entrada",
        "canal_origem",
        "cidade",
        "uf",
        "tipo_imovel",
        "valor_imovel",
        "valor_solicitado",
        "prazo_meses",
        "score_credito",
        "idade_cliente",
        "renda_mensal_declarada",
        "flag_cliente_recorrente",
        "consultor_id",
        "etapa_max_funil",
        "status_final",
        "tempo_analise_dias",
        "data_assinatura_contrato",
        "taxa_juros_aa",
    }
    faltantes = colunas_esperadas - set(df.columns)
    if faltantes:
        raise ValueError(f"Colunas ausentes: {sorted(faltantes)}")
    if df.empty:
        raise ValueError("O CSV não contém propostas para processar.")
    if df["id_proposta"].isna().any():
        raise ValueError("Há linhas sem id_proposta; corrija a fonte antes do processamento.")


def main() -> None:
    logger = configurar_log()
    logger.info("Início da execução")

    try:
        validar_arquivo()
        df = pd.read_csv(RAW_CSV, encoding="utf-8-sig")
        df_limpo = tratar_base(df)

        resumo = resumo_execucao(df_limpo)
        logger.info(f"Resumo: {resumo}")
        print("Resumo:")
        print(resumo)

        print("\nConversão por canal:")
        print(conversao_por_canal(df_limpo))

        print("\nPerda financeira por etapa:")
        print(perda_financeira_por_etapa(df_limpo))
        print("\nFunil: chegaram, avançaram e terminaram por etapa:")
        print(funil_progressao(df_limpo).to_string(index=False))

        auditoria = auditoria_qualidade(df_limpo)
        logger.info("Resumo de qualidade: %s", auditoria["anomalia"].value_counts().to_dict() if not auditoria.empty else {})
        if not auditoria.empty:
            print("\nAnomalias de dados sinalizadas (mantidas na base):")
            print(auditoria.groupby("anomalia").size().to_string())
        invalidas = sum(int(df_limpo[coluna].sum()) for coluna in ["data_entrada_invalida", "data_assinatura_contrato_invalida"] if coluna in df_limpo.columns)
        if invalidas:
            logger.warning("%s valores de data não foram interpretados; revisar auditoria de qualidade", invalidas)

        perfil_correspondente = comparacao_correspondente_perfil(df_limpo)
        semestres = conversao_por_semestre(df_limpo)
        comparacao_periodos = comparacao_semestres_ano_a_ano(df_limpo)
        impactos = impacto_recomendacoes(df_limpo)
        print("\nComparação de conversão por semestre (IC de 95% da diferença):")
        print(comparacao_periodos.to_string(index=False))
        print("\nCorrespondentes vs. outros canais, padronizado por perfil observado:")
        print(perfil_correspondente.to_string(index=False))
        print("\nCenários de impacto (hipóteses, não previsão):")
        print(impactos.to_string(index=False))

        tabelas = {
            "Resumo": pd.DataFrame([resumo]),
            "Conversão por canal": conversao_por_canal(df_limpo),
            "Conversão por etapa": conversao_por_etapa(df_limpo),
            "Funil progressivo": funil_progressao(df_limpo),
            "Perda por etapa": perda_financeira_por_etapa(df_limpo),
            "Status": resumo_status(df_limpo),
            "Conversão por LTV": faixa_ltv_conversao(df_limpo),
            "Conversão por score": score_vs_conversao(df_limpo),
            "Recorrência": conversao_por_recorrencia(df_limpo),
            "Conversão mensal": conversao_por_mes(df_limpo),
            "Conversão semestre": semestres,
            "Comparação semestres": comparacao_periodos,
            "Correspondente ajustado": perfil_correspondente,
            "Impacto cenários": impactos,
            "Qualidade dados": auditoria,
        }
        output_excel = exportar_relatorio(
            df_limpo, str(PROJECT_ROOT / "output"), tabelas=tabelas
        )
        logger.info(f"Relatório exportado em {output_excel}")
        print(f"\nRelatório exportado em {output_excel}")
        pasta_saida = Path(output_excel).parent
        qualidade_csv = pasta_saida / "auditoria_qualidade.csv"
        exportar_csv_excel(auditoria, qualidade_csv)
        print(f"Auditoria de qualidade: {qualidade_csv}")
        for handler in logger.handlers:
            if isinstance(handler, logging.FileHandler):
                print(f"Log de execução: {handler.baseFilename}")
        logger.info("Execução finalizada com sucesso")
    except Exception as exc:  # pragma: no cover
        logger.exception("Erro na execução")
        raise RuntimeError(f"Falha no processamento: {exc}") from exc


if __name__ == "__main__":
    main()
