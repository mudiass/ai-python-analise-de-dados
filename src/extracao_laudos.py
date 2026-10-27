from __future__ import annotations

import json
import re
import argparse
from pathlib import Path
from tempfile import gettempdir
from typing import Any

import pandas as pd

try:
    from .relatorio import exportar_csv_excel
except ImportError:
    from relatorio import exportar_csv_excel


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def limpar_texto(texto: str) -> str:
    """Normalize line endings and whitespace without merging report lines."""
    linhas = [re.sub(r"[ \t]+", " ", linha).strip() for linha in texto.splitlines()]
    return "\n".join(linha for linha in linhas if linha)


def _capturar(padroes: list[str], texto: str, flags: int = re.IGNORECASE) -> str | None:
    for padrao in padroes:
        match = re.search(padrao, texto, flags)
        if match:
            valor = match.group(1).strip(" \t:;.-")
            if valor:
                return valor
    return None


def _numero_ptbr(valor: str) -> float | None:
    limpo = re.sub(r"[^0-9,.]", "", valor)
    if not limpo:
        return None
    if "." in limpo and "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")
    elif "." in limpo:
        partes = limpo.split(".")
        if all(len(parte) == 3 for parte in partes[1:]):
            limpo = "".join(partes)
        elif len(partes) > 2:
            limpo = "".join(partes[:-1]) + "." + partes[-1]
    try:
        return float(limpo)
    except ValueError:
        return None


def extrair_valor_avaliacao(texto: str) -> float | None:
    padrao = (
        r"(?:valor\s+(?:de\s+)?avaliação|valor\s+indicado|preço/valor\s+de\s+avaliação|"
        r"estimativa\s+de\s+mercado|avaliação\s+(?:final|apresentada)|valor\s+apurado|"
        r"avaliação|valor\s+estimado(?:\s+em)?|valor\s+de\s+mercado|valor\s+venal\s+adotado|"
        r"valor\s+total\s+da\s+avaliação|valor\s+indicado\s+pelo\s+método\s+comparativo)"
        r"\s*[:\-]?[^\n]*?R\$\s*([\d.,]+)"
    )
    bruto = _capturar([padrao], texto)
    return _numero_ptbr(bruto) if bruto else None


def extrair_endereco(texto: str) -> str | None:
    linhas = texto.splitlines()
    rural = re.search(
        r"^objeto:\s*imóvel rural denominado\s+(.+?)\.\s*município de\s+(.+?),\s*UF\s*([A-Z]{2})\b",
        texto,
        re.IGNORECASE | re.MULTILINE,
    )
    if rural:
        return f"{rural.group(1).strip()}, {rural.group(2).strip()}/{rural.group(3).upper()}"
    padroes = [
        r"^(?:endereço(?:\s+do\s+imóvel)?|localização\s+do\s+bem|local)\s*:\s*(.+)$",
        r"^(?:imóvel\s+residencial|apartamento|casa\s+geminada|casa|terreno\s+para\s+incorporação|bem\s+avaliando|objeto)\b.*?\b(?:na|no|à|à\s+rua|situado\s+à|localizado\s+na)\s+(.+)$",
        r"^imóvel\s+residencial\s*:\s*[^,]+,\s*(.+)$",
        r"^casa\s+geminada,\s*(.+)$",
        r"^apartamento,\s*(.+)$",
        r"^unidade\s+comercial\s+\d+[, ]+(.+)$",
        r"^em\s+.+?\s+vistoriamos\s+((?:a\s+)?sala\s+comercial\s+\d+,\s*.+)$",
        r"^bem\s+avaliando:\s*(.+)$",
        r"^objeto:\s*apartamento\s+residencial\s+na\s+(.+)$",
        r"^em\s+.+?\s+vistoriamos\s+(.+)$",
    ]
    for linha in linhas:
        for padrao in padroes:
            match = re.search(padrao, linha, re.IGNORECASE)
            if match:
                endereco = match.group(1).strip().rstrip(".")
                endereco = re.split(r"\s+(?:área\s|ano\s|valor\s|matrícula\s|ônus\s)", endereco, maxsplit=1, flags=re.IGNORECASE)[0]
                return endereco.strip(" ,;.") or None
    return None


def _extrair_area(texto: str, padroes: list[str]) -> float | None:
    bruto = _capturar(padroes, texto)
    return _numero_ptbr(bruto) if bruto else None


def extrair_area_privativa(texto: str) -> float | None:
    return _extrair_area(texto, [
        r"área\s+(?:privativa|útil)\s*:?\s*([\d.,]+)\s*m(?:²|2)",
    ])


def extrair_area_construida(texto: str) -> float | None:
    return _extrair_area(texto, [
        r"área\s+(?:construída|edificada|coberta)(?:\s+aproximada)?\s*:?\s*([\d.,]+)\s*m(?:²|2)",
        r"área\s+construída\s+de\s+([\d.,]+)\s*m(?:²|2)",
        r"benfeitorias\s+construídas\s*:?\s*([\d.,]+)\s*m(?:²|2)",
        r"área\s+construída\s+([\d.,]+)\s*m(?:²|2)",
        r"área\s+edificada\s+([\d.,]+)\s*m(?:²|2)",
        r"\bcom\s+([\d.,]+)\s*m(?:²|2)\s+de\s+área\s+construída\b",
    ])


def extrair_area_terreno(texto: str) -> float | None:
    hectares = _capturar([r"área\s+do\s+terreno\s*:?\s*([\d.,]+)\s*ha\b"], texto)
    if hectares:
        valor = _numero_ptbr(hectares)
        return valor * 10000 if valor is not None else None
    return _extrair_area(texto, [
        r"(?:área\s+do\s+terreno|terreno|lote|área\s+do\s+lote|superfície)\s*:?\s*([\d.,]+)\s*m(?:²|2)",
        r"lote\s+de\s+([\d.,]+)\s*m(?:²|2)",
        r"terreno\s+com\s+([\d.,]+)\s*m(?:²|2)",
    ])


def extrair_area_total(texto: str) -> float | None:
    return _extrair_area(texto, [
        r"área\s+total\s*:?\s*([\d.,]+)\s*m(?:²|2)",
    ])


def extrair_area_comum_proporcional(texto: str) -> float | None:
    return _extrair_area(texto, [
        r"área\s+comum\s+proporcional\s*:?\s*([\d.,]+)\s*m(?:²|2)",
    ])


def extrair_ano_construcao(texto: str) -> int | None:
    bruto = _capturar([
        r"ano\s+de\s+construção[^\n]*?([12]\d{3})\b",
        r"(?:ano\s+(?:de\s+)?construção|ano\s+das\s+edificações|ano\s+informado|"
        r"construíd[ao]\s+em|construção)\s*:?\s*([12]\d{3})\b",
        r"\bcom\s+([12]\d{3})\s+de\s+construção\b",
        r"ano\s+de\s+conclusão\s*:?\s*([12]\d{3})\b",
        r"(?m)^ano\s*:?\s*([12]\d{3})\b",
    ], texto)
    return int(bruto) if bruto else None


def extrair_matricula(texto: str) -> str | None:
    bruto = _capturar([
        r"(?:matrícula|registro\s+imobiliário\s+n[ºo.]?|registro\s*:\s*matrícula)\s*:?\s*([\d.]+)",
    ], texto)
    if bruto:
        return bruto.rstrip(".")
    if re.search(r"matrícula\s+não\s+apresentada", texto, re.IGNORECASE):
        return "não apresentada"
    return None


def extrair_onus(texto: str) -> str | None:
    return _capturar([
        r"^(?:ônus\s+e\s+restrições|ônus\s+reais|ônus|gravames|certidão)\s*:?\s*(.+)$",
        r"^((?:não\s+consta\s+informação\s+sobre\s+ônus|a\s+certidão\s+consultada\s+informa|"
        r"a\s+certidão\s+indica|não\s+há\s+menção\s+a\s+ônus|há\s+penhora|consta\s+alienação).+)$",
        r"^consta\s+(.+ônus.+)$",
    ], texto, flags=re.IGNORECASE | re.MULTILINE)


def extrair_data_vistoria(texto: str) -> str | None:
    data = _capturar([
        r"(?:vistoria(?:\s+(?:realizada|efetuada))?|data\s+da\s+vistoria|data\s+da\s+inspeção|"
        r"inspeção(?:\s+presencial)?|data\s+da\s+visita\s+técnica|visita\s+técnica)\s*"
        r"(?:realizada|efetuada|em)?\s*:?\s*(\d{2}/\d{2}/\d{4}|\d{2}-\d{2}-\d{4})",
        r"em\s+(\d{1,2}\s+de\s+[a-zç]+\s+de\s+\d{4})\s+vistoriamos",
    ], texto)
    if not data:
        return None
    data_longa = re.fullmatch(r"(\d{1,2})\s+de\s+([a-zç]+)\s+de\s+(\d{4})", data, re.IGNORECASE)
    if data_longa:
        meses = {
            "janeiro": "01", "fevereiro": "02", "março": "03", "abril": "04",
            "maio": "05", "junho": "06", "julho": "07", "agosto": "08",
            "setembro": "09", "outubro": "10", "novembro": "11", "dezembro": "12",
        }
        mes = meses.get(data_longa.group(2).casefold())
        return f"{int(data_longa.group(1)):02d}/{mes}/{data_longa.group(3)}" if mes else data
    return data.replace("-", "/")


def extrair_responsavel(texto: str) -> str | None:
    return _capturar([
        r"^(?:responsável\s+técnico|responsável\s+pelo\s+trabalho|avaliadora?\s+responsável|"
        r"avaliador|perita|perito\s+avaliador|elaborado\s+por|responsável|RT)\s*:?\s*(.+)$",
    ], texto, flags=re.IGNORECASE | re.MULTILINE)


def extrair_tipo_imovel(texto: str) -> str | None:
    texto_normalizado = texto.casefold()
    if "imóvel rural" in texto_normalizado or "sítio" in texto_normalizado:
        return "imóvel rural"
    if "galpão" in texto_normalizado:
        return "galpão industrial"
    if "loja" in texto_normalizado:
        return "loja"
    if "sala comercial" in texto_normalizado:
        return "sala comercial"
    if re.search(r"\bapartamento\b", texto_normalizado):
        return "apartamento"
    if re.search(r"\bcasa\b", texto_normalizado):
        return "casa"
    if "unidade comercial" in texto_normalizado:
        return "unidade comercial"
    if re.search(r"^tipo\s*:\s*terreno\b|\bterreno\s+para\s+incorporação\b", texto_normalizado, re.MULTILINE):
        return "terreno"
    return None


def _divergencia_area_total(texto: str) -> str | None:
    valores = re.findall(r"área\s+total\s*:?\s*([\d.,]+)\s*m(?:²|2)", texto, re.IGNORECASE)
    valores.extend(re.findall(
        r"(?:cabeçalho\s+consta\s+área\s+total|tabela\s+interna\s+registra)\s+([\d.,]+)\s*m(?:²|2)",
        texto,
        re.IGNORECASE,
    ))
    valores_parseados = [_numero_ptbr(valor) for valor in valores]
    valores_validos = list(dict.fromkeys(valor for valor in valores_parseados if valor is not None))
    if len(valores_validos) > 1:
        return " | ".join(f"{valor:g} m²" for valor in valores_validos)
    if re.search(r"manter\s+a\s+divergência", texto, re.IGNORECASE):
        return "O laudo informa divergência de área total; conferir no documento original."
    return None


def extrair_data_referencia(texto: str) -> str | None:
    return _capturar([
        r"data\s+do\s+levantamento\s*:?\s*(\d{2}/\d{2}/\d{4})",
    ], texto)


def parse_laudo(path: str | Path) -> dict[str, Any]:
    caminho = Path(path)
    texto_original = caminho.read_text(encoding="utf-8", errors="replace")
    texto = limpar_texto(texto_original)
    endereco = extrair_endereco(texto)
    area_privativa = extrair_area_privativa(texto)
    area_construida = extrair_area_construida(texto)
    tipo_imovel = extrair_tipo_imovel(texto)
    valor_avaliacao = extrair_valor_avaliacao(texto)
    divergencia_area_total = _divergencia_area_total(texto)
    areas_totais = re.findall(r"área\s+total\s*:?\s*([\d.,]+)\s*m(?:²|2)", texto, re.IGNORECASE)
    areas_totais.extend(re.findall(
        r"(?:cabeçalho\s+consta\s+área\s+total|tabela\s+interna\s+registra)\s+([\d.,]+)\s*m(?:²|2)",
        texto,
        re.IGNORECASE,
    ))
    area_total_alternativa = None
    if len(areas_totais) > 1:
        primeira_area = _numero_ptbr(areas_totais[0])
        area_total_alternativa = next(
            (_numero_ptbr(valor) for valor in areas_totais[1:] if _numero_ptbr(valor) != primeira_area),
            None,
        )
    campos_para_revisao = [
        nome
        for nome, valor in {
            "tipo_imovel": tipo_imovel,
            "endereco": endereco,
            "valor_avaliacao": valor_avaliacao,
        }.items()
        if valor is None
    ]
    if divergencia_area_total:
        campos_para_revisao.append("area_total_m2")
    if extrair_area_terreno(texto) is None and re.search(r"\b(?:lote|terreno|área do terreno)\b", texto, re.IGNORECASE):
        campos_para_revisao.append("area_terreno_m2")
    if extrair_ano_construcao(texto) is None and re.search(r"\b(?:ano|construção|construído|construída)\b", texto, re.IGNORECASE):
        campos_para_revisao.append("ano_construcao")
    return {
        "tipo_imovel": tipo_imovel,
        "endereco": endereco,
        "area_terreno_m2": extrair_area_terreno(texto),
        "area_privativa_m2": area_privativa,
        "area_construida_m2": area_construida,
        "area_total_m2": extrair_area_total(texto),
        "area_total_alternativa_m2": area_total_alternativa,
        "area_comum_proporcional_m2": extrair_area_comum_proporcional(texto),
        "divergencia_area_total": divergencia_area_total,
        "ano_construcao": extrair_ano_construcao(texto),
        "valor_avaliacao": valor_avaliacao,
        "matricula": extrair_matricula(texto),
        "onus": extrair_onus(texto),
        "data_vistoria": extrair_data_vistoria(texto),
        "data_referencia": extrair_data_referencia(texto),
        "responsavel_tecnico": extrair_responsavel(texto),
        "arquivo": caminho.name,
        "metodo_extracao": "regex",
        "campos_para_revisao": campos_para_revisao,
        "revisao_manual": bool(campos_para_revisao),
    }


def extrair_todos_laudos(pasta: str | Path = PROJECT_ROOT / "laudos_avaliacao") -> list[dict[str, Any]]:
    diretorio = Path(pasta)
    if not diretorio.exists():
        raise FileNotFoundError(f"Pasta de laudos não encontrada: {diretorio}")
    arquivos = sorted(diretorio.glob("*.txt"))
    if not arquivos:
        raise FileNotFoundError(f"Nenhum arquivo .txt encontrado em: {diretorio}")
    return [parse_laudo(arquivo) for arquivo in arquivos]


def exportar_extracao(laudos: list[dict[str, Any]], pasta_saida: str | Path = PROJECT_ROOT / "output") -> tuple[Path, Path]:
    candidatos = [Path(pasta_saida), Path(gettempdir()) / "desafio_bari_output"]
    erro: OSError | None = None
    for diretorio in candidatos:
        try:
            diretorio.mkdir(parents=True, exist_ok=True)
            json_path = diretorio / "laudos_extraidos.json"
            csv_path = diretorio / "laudos_extraidos.csv"
            json_path.write_text(json.dumps(laudos, ensure_ascii=False, indent=2), encoding="utf-8")
            exportar_csv_excel(pd.DataFrame(laudos), csv_path)
            return json_path, csv_path
        except OSError as exc:
            erro = exc
    raise OSError("Não foi possível salvar a extração na pasta do projeto nem na pasta temporária.") from erro


def executar_extracao(modo: str = "regex", pasta: str | Path = PROJECT_ROOT / "laudos_avaliacao") -> list[dict[str, Any]]:
    arquivos = sorted(Path(pasta).glob("*.txt"))
    if not arquivos:
        raise FileNotFoundError(f"Nenhum laudo .txt encontrado em {pasta}")
    if modo == "regex":
        return [parse_laudo(arquivo) for arquivo in arquivos]
    if modo != "ia":
        raise ValueError(f"Modo de extração inválido: {modo!r}. Use 'regex' ou 'ia'.")
    try:
        from .extracao_ia import extrair_laudo_com_ia
    except ImportError:
        from extracao_ia import extrair_laudo_com_ia
    return [extrair_laudo_com_ia(arquivo) for arquivo in arquivos]


def exportar_comparacao(regex: list[dict[str, Any]], ia: list[dict[str, Any]], pasta_saida: Path) -> Path:
    campos = [
        "tipo_imovel", "endereco", "area_terreno_m2", "area_privativa_m2", "area_construida_m2",
        "area_total_m2", "ano_construcao", "valor_avaliacao", "matricula", "onus",
        "data_vistoria", "responsavel_tecnico",
    ]
    por_arquivo_regex = {registro["arquivo"]: registro for registro in regex}
    linhas = []
    for registro_ia in ia:
        registro_regex = por_arquivo_regex[registro_ia["arquivo"]]
        for campo in campos:
            valor_regex = registro_regex.get(campo)
            valor_ia = registro_ia.get(campo)
            linhas.append({
                "arquivo": registro_ia["arquivo"],
                "campo": campo,
                "regex": valor_regex,
                "ia": valor_ia,
                "concordam": valor_regex == valor_ia,
                "evidencia_ia": registro_ia.get("evidencias", {}).get(campo),
            })
    destino = pasta_saida / "laudos_comparacao.csv"
    exportar_csv_excel(pd.DataFrame(linhas), destino)
    return destino


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extrai campos dos laudos usando regex ou modelo de IA compatível com Chat Completions.")
    parser.add_argument("--modo", choices=("regex", "ia", "comparar"), default="ia")
    argumentos = parser.parse_args()
    registros = executar_extracao("ia" if argumentos.modo in {"ia", "comparar"} else "regex")
    caminhos_saida = exportar_extracao(registros)
    if argumentos.modo == "comparar":
        resultados_regex = [parse_laudo(caminho) for caminho in sorted((PROJECT_ROOT / "laudos_avaliacao").glob("*.txt"))]
        comparacao_path = exportar_comparacao(resultados_regex, registros, caminhos_saida[0].parent)
        print(f"Comparação regex x IA: {comparacao_path}")
    print(json.dumps(registros, ensure_ascii=False, indent=2))
    print("\nArquivos gerados:")
    for caminho in caminhos_saida:
        print(caminho)
