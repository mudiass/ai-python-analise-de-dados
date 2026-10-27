import unittest
from unittest.mock import patch
from pathlib import Path
import json
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
from urllib.error import URLError

import pandas as pd

from src.analise import funil_progressao, perda_financeira_por_etapa, resumo_execucao
from src.auditoria_laudos import comparar_com_referencia
from src.extracao_laudos import _numero_ptbr, extrair_todos_laudos
from src.extracao_ia import CAMPOS, _ler_resposta, _coagir, extrair_laudo_com_ia
from src.relatorio import exportar_csv_excel, exportar_relatorio, exportar_tabelas_excel
from src.tratamento import auditoria_qualidade, parse_date, parse_moeda, tratar_base


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TratamentoMoedaTests(unittest.TestCase):
    def test_parse_moeda_accepts_csv_decimal_and_brazilian_currency(self):
        self.assertAlmostEqual(parse_moeda(461158.85), 461158.85)
        self.assertAlmostEqual(parse_moeda("461158.85"), 461158.85)
        self.assertAlmostEqual(parse_moeda("R$ 642.000,00"), 642000.0)
        self.assertAlmostEqual(parse_moeda("R$ 2.450.000"), 2450000.0)

    def test_supported_date_formats_and_invalid_date_are_visible(self):
        self.assertEqual(str(parse_date("31.01.2025").date()), "2025-01-31")
        self.assertEqual(str(parse_date("31-01-25").date()), "2025-01-31")
        self.assertTrue(pd.isna(parse_date("31/99/2025")))


class ExtracaoLaudosTests(unittest.TestCase):
    def test_ptbr_numbers_distinguish_decimal_and_thousands(self):
        self.assertAlmostEqual(_numero_ptbr("4,8"), 4.8)
        self.assertAlmostEqual(_numero_ptbr("1.020"), 1020.0)
        self.assertAlmostEqual(_numero_ptbr("3.900.000"), 3900000.0)

    def test_extracts_all_reports_and_retains_known_area_conflict(self):
        laudos = extrair_todos_laudos(PROJECT_ROOT / "laudos_avaliacao")
        self.assertEqual(len(laudos), 17)
        for campo in ("tipo_imovel", "endereco", "valor_avaliacao", "matricula", "onus", "responsavel_tecnico"):
            self.assertTrue(all(laudo[campo] is not None for laudo in laudos), campo)
        por_arquivo = {laudo["arquivo"]: laudo for laudo in laudos}
        self.assertEqual(por_arquivo["laudo_02.txt"]["valor_avaliacao"], 680000.0)
        self.assertEqual(por_arquivo["laudo_02.txt"]["area_terreno_m2"], 250.0)
        self.assertEqual(por_arquivo["laudo_16.txt"]["ano_construcao"], 2010)
        self.assertIn("sala comercial 503", por_arquivo["laudo_03.txt"]["endereco"])
        self.assertEqual(por_arquivo["laudo_05.txt"]["endereco"], "Sítio Boa Vista, Campinas/SP")
        self.assertEqual(por_arquivo["laudo_11.txt"]["area_terreno_m2"], 1020.0)
        self.assertEqual(por_arquivo["laudo_14.txt"]["area_construida_m2"], 1450.0)
        self.assertEqual(por_arquivo["laudo_15.txt"]["ano_construcao"], 2003)
        self.assertEqual(por_arquivo["laudo_17.txt"]["divergencia_area_total"], "95 m² | 92 m²")
        self.assertEqual(por_arquivo["laudo_17.txt"]["area_total_alternativa_m2"], 92.0)
        self.assertTrue(por_arquivo["laudo_17.txt"]["revisao_manual"])

    def test_manually_reviewed_area_and_year_fields_are_exact(self):
        laudos = extrair_todos_laudos(PROJECT_ROOT / "laudos_avaliacao")
        detalhes, metricas = comparar_com_referencia(
            laudos, PROJECT_ROOT / "data" / "auditoria_manual_areas_anos.csv"
        )
        self.assertEqual(metricas["valores_auditados"].sum(), 34)
        self.assertTrue((metricas["acuracia_exata"] == 1.0).all())
        self.assertTrue((metricas["precisao_exata"] == 1.0).all())
        self.assertTrue((metricas["recall_exato"] == 1.0).all())
        self.assertTrue(metricas["metodo_extracao"].eq("regex").all())
        self.assertTrue(detalhes["revisado_em"].notna().all())

    def test_manual_audit_rejects_an_incomplete_extraction(self):
        laudos = extrair_todos_laudos(PROJECT_ROOT / "laudos_avaliacao")
        with self.assertRaisesRegex(ValueError, "Ausentes"):
            comparar_com_referencia(
                laudos[:-1], PROJECT_ROOT / "data" / "auditoria_manual_areas_anos.csv"
            )


class ExtracaoIATests(unittest.TestCase):
    def test_model_response_requires_json_object(self):
        with self.assertRaises(ValueError):
            _ler_resposta("texto livre não estruturado")
        self.assertEqual(_coagir("valor_avaliacao", "R$ 642.000,00"), 642000.0)

    def test_model_values_without_verbatim_evidence_are_rejected(self):
        texto = (PROJECT_ROOT / "laudos_avaliacao" / "laudo_07.txt").read_text(encoding="utf-8")
        campos = {campo: None for campo in CAMPOS}
        campos["tipo_imovel"] = "casa"
        campos["valor_avaliacao"] = 372000
        resposta = {"choices": [{"message": {"content": json.dumps({
            "fields": campos,
            "evidence": {"tipo_imovel": "Casa geminada", "valor_avaliacao": "R$ 999.999,00"},
        })}}]}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self):
                return json.dumps(resposta).encode("utf-8")

        with patch("src.extracao_ia.urlopen", return_value=FakeResponse()):
            registro = extrair_laudo_com_ia(PROJECT_ROOT / "laudos_avaliacao" / "laudo_07.txt")
        self.assertEqual(registro["tipo_imovel"], "casa")
        self.assertIsNone(registro["valor_avaliacao"])
        self.assertIn("valor_avaliacao", registro["campos_para_revisao"])
        self.assertIn("tipo_imovel", registro["campos_para_revisao"])
        self.assertEqual(set(registro["campos_para_revisao"]), set(CAMPOS))
        self.assertTrue(registro["revisao_manual"])

    def test_api_key_is_sent_as_a_bearer_token(self):
        texto = (PROJECT_ROOT / "laudos_avaliacao" / "laudo_01.txt").read_text(encoding="utf-8")
        campos = {campo: None for campo in CAMPOS}
        resposta = {"choices": [{"message": {"content": json.dumps({"fields": campos, "evidence": {}})}}]}
        captured = []

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self):
                return json.dumps(resposta).encode("utf-8")

        def fake_urlopen(request, timeout):
            captured.append(request.get_header("Authorization"))
            return FakeResponse()

        with patch.dict("os.environ", {"LAUDOS_AI_API_KEY": "test-token"}):
            with patch("src.extracao_ia.urlopen", side_effect=fake_urlopen):
                extrair_laudo_com_ia(PROJECT_ROOT / "laudos_avaliacao" / "laudo_01.txt")
        self.assertEqual(captured, ["Bearer test-token"])

    def test_unavailable_ai_service_fails_with_actionable_message(self):
        with patch("src.extracao_ia.urlopen", side_effect=URLError("Connection refused")):
            with self.assertRaisesRegex(RuntimeError, "configure LAUDOS_AI_BASE_URL"):
                extrair_laudo_com_ia(PROJECT_ROOT / "laudos_avaliacao" / "laudo_01.txt")


class PerdaFinanceiraTests(unittest.TestCase):
    def test_only_non_contracted_values_count_as_loss(self):
        df = pd.DataFrame(
            {
                "etapa_max_funil": [3, 3, 4],
                "valor_solicitado": [100.0, 900.0, 50.0],
                "status_final": ["Desistiu", "Contratada", "Não contratada"],
            }
        )
        resultado = perda_financeira_por_etapa(df).set_index("etapa_max_funil")
        self.assertEqual(resultado.loc[3, "valor_solicitado_perdido"], 100.0)
        self.assertEqual(resultado.loc[4, "valor_solicitado_perdido"], 50.0)

    def test_negative_contract_status_is_never_counted_as_contract(self):
        df = pd.DataFrame({"status_final": ["Contratada", "Não contratada", "Desistiu"]})
        self.assertEqual(resumo_execucao(pd.DataFrame({
            "id_proposta": [1, 2, 3],
            "status_final": df.status_final,
            "etapa_max_funil": [6, 3, 2],
            "valor_solicitado": [10.0, 20.0, 30.0],
            "ltv_calculado": [0.5, 0.8, 0.9],
            "canal_origem": ["x", "x", "x"],
        }))['conversao_geral'], 1 / 3)

    def test_progression_counts_stage_reach_and_movement(self):
        df = pd.DataFrame({
            "id_proposta": [1, 2, 3],
            "etapa_max_funil": [1, 2, 3],
            "status_final": ["Desistiu", "Documentação pendente", "Contratada"],
        })
        funnel = funil_progressao(df).set_index("etapa")
        self.assertEqual(funnel.loc[1, "chegaram_a_etapa"], 3)
        self.assertEqual(funnel.loc[1, "avancaram_para_proxima"], 2)
        self.assertEqual(funnel.loc[1, "perdidas_definitivas_nesta_etapa"], 1)


class QualityAuditTests(unittest.TestCase):
    def test_reviewed_source_anomaly_counts_after_terrain_exclusion(self):
        source = pd.read_csv(PROJECT_ROOT / "propostas_credito.csv", encoding="utf-8-sig")
        treated = tratar_base(source)
        self.assertEqual(int(treated.flag_contratada_ltv_acima_60.sum()), 109)
        self.assertEqual(int(treated.flag_assinatura_antes_entrada.sum()), 1)
        self.assertEqual(int(treated.flag_idade_menor_18.sum()), 1)
        self.assertEqual(int(treated.etapa_max_funil.gt(6).sum()), 1)

    def test_anomalies_are_flagged_without_removing_records(self):
        source = pd.DataFrame({
            "id_proposta": ["a", "b", "c"],
            "tipo_imovel": ["Casa"] * 3,
            "canal_origem": ["Organico"] * 3,
            "valor_imovel": [100.0] * 3,
            "valor_solicitado": [70.0, 50.0, 50.0],
            "renda_mensal_declarada": [1.0] * 3,
            "data_entrada": ["2025-01-10", "not-a-date", "2025-01-10"],
            "data_assinatura_contrato": ["2025-01-09", "", ""],
            "idade_cliente": [30, 14, 30],
            "flag_cliente_recorrente": [0, 0, 0],
            "etapa_max_funil": [6, 2, 3],
            "score_credito": [700] * 3,
            "prazo_meses": [120] * 3,
            "tempo_analise_dias": [10] * 3,
            "taxa_juros_aa": [1.0] * 3,
            "status_final": ["Contratada", "Reprovada crédito", "Sem retorno"],
        })
        treated = tratar_base(source)
        audit = auditoria_qualidade(treated)
        self.assertEqual(len(treated), 3)
        self.assertEqual(int(treated.flag_contratada_ltv_acima_60.sum()), 1)
        self.assertEqual(int(treated.flag_assinatura_antes_entrada.sum()), 1)
        self.assertEqual(int(treated.flag_idade_menor_18.sum()), 1)
        self.assertEqual(int(treated.data_entrada_invalida.sum()), 1)
        self.assertEqual(set(audit.anomalia), {
            "contratada_ltv_acima_60", "assinatura_antes_entrada", "idade_menor_18", "data_entrada_nao_interpretada"
        })


class ExcelPresentationTests(unittest.TestCase):
    def test_csv_exports_open_as_columns_in_portuguese_excel(self):
        with TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "relatorio_funil.csv"
            original = pd.DataFrame({
                "cidade": ["São Paulo"],
                "valor_solicitado": [1234.56],
                "observacao": ["contém; delimitador"],
            })
            exportar_csv_excel(original, caminho)

            conteudo = caminho.read_text(encoding="utf-8-sig")
            self.assertTrue(conteudo.startswith("cidade;valor_solicitado;observacao"))
            reaberto = pd.read_csv(caminho, sep=";", decimal=",", encoding="utf-8-sig")
            self.assertEqual(reaberto.loc[0, "cidade"], "São Paulo")
            self.assertAlmostEqual(reaberto.loc[0, "valor_solicitado"], 1234.56)
            self.assertEqual(reaberto.loc[0, "observacao"], "contém; delimitador")

    def test_excel_applies_readable_header_and_business_number_formats(self):
        with TemporaryDirectory() as diretorio:
            caminho = exportar_relatorio(
                pd.DataFrame({"id_proposta": ["a"]}),
                diretorio,
                {"Resumo": pd.DataFrame({
                    "conversao": [0.125],
                    "diferenca_pp_atual_menos_anterior": [-0.02],
                    "acuracia_exata": [0.95],
                    "flag_ltv_acima_60": [True],
                    "propostas_que_avancaram_para_a_proxima_etapa_no_periodo": [1],
                    "valor_solicitado": [1234.5],
                })},
            )
            workbook = load_workbook(caminho)
            worksheet = workbook["Resumo"]
            self.assertEqual(worksheet.freeze_panes, "A2")
            self.assertTrue(worksheet["A1"].alignment.wrap_text)
            self.assertEqual(worksheet["A2"].number_format, "0.00%")
            self.assertEqual(worksheet["B2"].number_format, "0.00%")
            self.assertEqual(worksheet["C2"].number_format, "0.00%")
            self.assertNotEqual(worksheet["D2"].number_format, "0.00%")
            self.assertGreater(worksheet.row_dimensions[1].height, 32)
            self.assertIn("R$", worksheet["F2"].number_format)

    def test_all_manual_audit_tables_export_to_a_formatted_workbook(self):
        with TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "auditoria_laudos.xlsx"
            exportar_tabelas_excel(
                {
                    "Métricas": pd.DataFrame({
                        "campo": ["area_terreno_m2"],
                        "acuracia_exata": [1.0],
                    }),
                    "Conferência manual": pd.DataFrame({
                        "arquivo": ["laudo_02.txt"],
                        "esperado_manual": [250],
                        "valor_extraido": [250],
                    }),
                },
                caminho,
            )
            workbook = load_workbook(caminho)
            self.assertEqual(workbook.sheetnames, ["Métricas", "Conferência manual"])
            self.assertEqual(workbook["Métricas"]["B2"].number_format, "0.00%")
            self.assertEqual(workbook["Conferência manual"].freeze_panes, "A2")

    def test_audit_workbooks_format_dates_booleans_and_wide_columns(self):
        with TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "auditoria.xlsx"
            exportar_tabelas_excel(
                {
                    "Conferência": pd.DataFrame({
                        "revisado_em": [pd.Timestamp("2026-10-06")],
                        "acerto_exato": [True],
                        "decisao_tratamento": ["Revisar exceção de política e valores de garantia."],
                    })
                },
                caminho,
            )
            worksheet = load_workbook(caminho)["Conferência"]
            self.assertEqual(worksheet["A2"].number_format, "dd/mm/yyyy")
            self.assertEqual(worksheet["B2"].value, "Sim")
            self.assertGreaterEqual(worksheet.column_dimensions["C"].width, 32)
            self.assertTrue(worksheet["C2"].alignment.wrap_text)

    def test_report_can_add_executive_dashboard_without_overwriting_standard_filename(self):
        with TemporaryDirectory() as diretorio:
            caminho = exportar_relatorio(
                pd.DataFrame({"id_proposta": ["p1"]}),
                diretorio,
                {
                    "Resumo": pd.DataFrame([{
                        "registros_apos_tratamento": 10,
                        "conversao_geral": 0.2,
                        "perdidas_definitivas": 3,
                    }]),
                    "Status": pd.DataFrame({
                        "status_final": ["Contratada", "Desistiu"],
                        "propostas": [2, 3],
                    }),
                    "Funil progressivo": pd.DataFrame({
                        "etapa": [1],
                        "chegaram_a_etapa": [10],
                        "avancaram_para_proxima": [8],
                        "perdidas_definitivas_nesta_etapa": [2],
                        "ainda_em_andamento_ou_status_incerto": [0],
                        "taxa_avanco_observada": [0.8],
                    }),
                    "Perda por etapa": pd.DataFrame({
                        "etapa_max_funil": [1],
                        "propostas_perdidas": [2],
                        "valor_solicitado_perdido": [1500.0],
                    }),
                },
                nome_arquivo_excel="relatorio_revisado.xlsx",
            )
            workbook = load_workbook(caminho)
            self.assertEqual(Path(caminho).name, "relatorio_revisado.xlsx")
            self.assertEqual(workbook.sheetnames[0], "Visão geral")
            dashboard = workbook["Visão geral"]
            self.assertEqual(dashboard["A5"].value, 10)
            self.assertEqual(dashboard["D5"].value, 0.2)
            self.assertEqual(dashboard["G5"].value, 2)
            self.assertEqual(len(dashboard._charts), 1)
            self.assertIn("1.500,00", dashboard["A19"].value)


if __name__ == "__main__":
    unittest.main()
