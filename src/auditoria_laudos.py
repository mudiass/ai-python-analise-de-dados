from __future__ import annotations

import argparse
import math
from tempfile import gettempdir
from pathlib import Path
from typing import Any

import pandas as pd

try:
    from .extracao_laudos import executar_extracao
except ImportError:
    from extracao_laudos import executar_extracao


try:
    from .relatorio import exportar_csv_excel, exportar_tabelas_excel
except ImportError:
    from relatorio import exportar_csv_excel, exportar_tabelas_excel


PROJECT_ROOT = Path(__file__).resolve().parent.parent
REFERENCIA = PROJECT_ROOT / "data" / "auditoria_manual_areas_anos.csv"
CAMPOS_AUDITADOS = ("area_terreno_m2", "ano_construcao")


def _igual(valor: Any, esperado: Any) -> bool:
    esperado_ausente = esperado is None or pd.isna(esperado) or (isinstance(esperado, str) and not esperado.strip())
    valor_ausente = valor is None or pd.isna(valor) or (isinstance(valor, str) and not valor.strip())
    if esperado_ausente or valor_ausente:
        return bool(esperado_ausente and valor_ausente)
    try:
        return math.isclose(float(valor), float(esperado), rel_tol=0, abs_tol=1e-9)
    except (TypeError, ValueError):
        return str(valor).strip() == str(esperado).strip()


def comparar_com_referencia(
    registros: list[dict[str, Any]], referencia_path: str | Path = REFERENCIA
) -> tuple[pd.DataFrame, pd.DataFrame]:
    referencia = pd.read_csv(referencia_path)
    if referencia["arquivo"].duplicated().any():
        raise ValueError("A referência manual contém arquivos duplicados.")
    arquivos_registros = [registro["arquivo"] for registro in registros]
    if len(arquivos_registros) != len(set(arquivos_registros)):
        raise ValueError("A extração contém arquivos duplicados; não é possível auditar os resultados.")
    esperados = {linha["arquivo"]: linha for _, linha in referencia.iterrows()}
    ausentes = set(esperados) - set(arquivos_registros)
    inesperados = set(arquivos_registros) - set(esperados)
    if ausentes or inesperados:
        raise ValueError(
            "A extração precisa cobrir exatamente os arquivos da referência manual. "
            f"Ausentes: {sorted(ausentes)}; inesperados: {sorted(inesperados)}."
        )
    linhas = []
    for registro in registros:
        arquivo = registro["arquivo"]
        esperado = esperados[arquivo]
        for campo in CAMPOS_AUDITADOS:
            valor_extraido = registro.get(campo)
            valor_esperado = esperado[campo]
            linhas.append({
                "arquivo": arquivo,
                "campo": campo,
                "esperado_manual": valor_esperado,
                "valor_extraido": valor_extraido,
                "esperado_preenchido": not (
                    pd.isna(valor_esperado)
                    or (isinstance(valor_esperado, str) and not valor_esperado.strip())
                ),
                "extraido_preenchido": not (
                    valor_extraido is None
                    or pd.isna(valor_extraido)
                    or (isinstance(valor_extraido, str) and not valor_extraido.strip())
                ),
                "acerto_exato": _igual(valor_extraido, valor_esperado),
                "revisado_em": esperado.get("revisado_em"),
                "metodo_extracao": registro.get("metodo_extracao"),
                "modelo_ia": registro.get("modelo_ia"),
            })
    detalhes = pd.DataFrame(linhas)
    detalhes["verdadeiro_positivo"] = (
        detalhes["esperado_preenchido"]
        & detalhes["extraido_preenchido"]
        & detalhes["acerto_exato"]
    )
    detalhes["falso_positivo"] = detalhes["extraido_preenchido"] & (
        ~detalhes["esperado_preenchido"] | ~detalhes["acerto_exato"]
    )
    detalhes["falso_negativo"] = detalhes["esperado_preenchido"] & (
        ~detalhes["extraido_preenchido"] | ~detalhes["acerto_exato"]
    )
    metricas = detalhes.groupby("campo").agg(
        valores_auditados=("acerto_exato", "size"),
        acertos_exatos=("acerto_exato", "sum"),
        casos_presentes_na_fonte=("esperado_preenchido", "sum"),
        valores_extraidos=("extraido_preenchido", "sum"),
        verdadeiros_positivos=("verdadeiro_positivo", "sum"),
        falsos_positivos=("falso_positivo", "sum"),
        falsos_negativos=("falso_negativo", "sum"),
    ).reset_index()
    metricas["acuracia_exata"] = metricas["acertos_exatos"] / metricas["valores_auditados"]
    metricas["precisao_exata"] = metricas["verdadeiros_positivos"] / (
        metricas["verdadeiros_positivos"] + metricas["falsos_positivos"]
    ).replace(0, float("nan"))
    metricas["recall_exato"] = metricas["verdadeiros_positivos"] / (
        metricas["verdadeiros_positivos"] + metricas["falsos_negativos"]
    ).replace(0, float("nan"))
    metricas["f1_exato"] = (
        2 * metricas["precisao_exata"] * metricas["recall_exato"]
        / (metricas["precisao_exata"] + metricas["recall_exato"])
    )
    metodos = sorted(detalhes["metodo_extracao"].dropna().astype(str).unique())
    modelos = sorted(detalhes["modelo_ia"].dropna().astype(str).unique())
    metricas.insert(1, "metodo_extracao", ", ".join(metodos) or "não informado")
    metricas.insert(2, "modelo_ia", ", ".join(modelos) or "não informado")
    return detalhes, metricas


def main() -> None:
    parser = argparse.ArgumentParser(description="Mede acurácia exata de uma amostra auditada manualmente.")
    parser.add_argument("--modo", choices=("regex", "ia"), default="regex")
    parser.add_argument("--json", type=Path, help="Opcional: caminho para JSON já extraído; sem isso, executa o extrator.")
    args = parser.parse_args()

    if args.json:
        import json
        registros = json.loads(args.json.read_text(encoding="utf-8"))
    else:
        registros = executar_extracao(args.modo)

    detalhes, metricas = comparar_com_referencia(registros)
    candidatos = [PROJECT_ROOT / "output", Path(gettempdir()) / "desafio_bari_output"]
    destino = None
    for pasta in candidatos:
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            exportar_csv_excel(detalhes, pasta / "auditoria_laudos_detalhe.csv")
            exportar_csv_excel(metricas, pasta / "auditoria_laudos_metricas.csv")
            destino = pasta
            break
        except OSError:
            continue
    if destino is None:
        raise OSError("Não foi possível salvar os resultados da auditoria no projeto nem na pasta temporária.")
    referencia = pd.read_csv(REFERENCIA)
    exportar_tabelas_excel({
        "Métricas": metricas,
        "Conferência manual": detalhes,
        "Referência manual": referencia,
        "Laudos extraídos": pd.DataFrame(registros),
    }, destino / "auditoria_laudos.xlsx")
    print("Acurácia apenas nos campos revisados manualmente (área de terreno e ano):")
    print(metricas.to_string(index=False))
    print(f"Detalhes: {destino / 'auditoria_laudos_detalhe.csv'}")
    print(f"Métricas: {destino / 'auditoria_laudos_metricas.csv'}")
    print(f"Planilha de auditoria: {destino / 'auditoria_laudos.xlsx'}")


if __name__ == "__main__":
    main()
