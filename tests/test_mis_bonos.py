"""Mis bonos y fondo NL (scripts/mis_bonos.py): el reporte privado de Alejandro, aparte del de los equipos.

Lee out/privado.json (lo deja build_data.py, no se sube) y escribe en out/ Mis_Bonos_NL_<fecha>.html (abre sin internet)
y Mis_Bonos_NL_<fecha>.pdf. Nunca escribe en data/ (lo que GitHub Pages publica). Los datos de aquí son de prueba.
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(RAIZ, "scripts"))
import mis_bonos as B  # noqa: E402
import pdf_reporte as R  # noqa: E402


def publico(tipo="semanal"):
    return {"generado": "2026-12-14 10:56", "fecha_corte": "2026-12-14", "tipo_corte": tipo,
            "compras": {"MTD": {"periodo": "CURRENT" if tipo == "semanal" else "202611"}}}


def privado():
    return {
        "bonos": [
            {"periodo": 202610, "overrides": 900.0, "ajuste": 0.0, "total": 900.0, "total_usd": 49.0, "tc": 18.3,
             "fecha_proceso": "2026-11-13", "procesando": False},
            {"periodo": 202611, "overrides": 1000.0, "ajuste": -50.0, "total": 950.0, "total_usd": 52.2, "tc": 18.2,
             "fecha_proceso": "2026-12-12", "procesando": False},
            {"periodo": 202511, "overrides": 800.0, "ajuste": 0.0, "total": 800.0, "total_usd": 40.0, "tc": 20.0,
             "fecha_proceso": "2025-12-12", "procesando": False},
            {"periodo": 202510, "overrides": 700.0, "ajuste": 0.0, "total": 700.0, "total_usd": 35.0, "tc": 20.0,
             "fecha_proceso": "2025-11-12", "procesando": False},
        ],
        "bono_estimado": [{"periodo": 202612, "reclutador": 100.0, "liderazgo": 200.0, "nivel_precio": 300.0,
                           "total": 600.0, "total_usd": 33.0}],
        "fondo": [
            {"periodo": 202610, "cargos": 250.0, "pagos": 0.0, "saldo": 4800.0, "saldo_usd": 262.0},
            {"periodo": 202611, "cargos": 300.0, "pagos": -100.0, "saldo": 5000.0, "saldo_usd": 274.7},
        ],
        "fondo_reembolsos": [{"fecha": "2026-11-20", "periodo": 202611, "monto": -100.0,
                              "desc": "Chasep Enterprise/Reemb Gtos PNL F.123", "recibos": True}],
        "fondo_cancelaciones": {},
    }


def detalle():
    return {"202611": {"conceptos": {"Purchase Discount": 400.0, "Leadership Bonus": 350.0, "Recruiter Bonus": 250.0}}}


def M(tipo="semanal", det=None):
    return B.calcular(publico(tipo), privado(), det)


def texto(doc):
    t = re.sub(r"<style>.*?</style>", " ", re.sub(r"data:image/[a-z]+;base64,[A-Za-z0-9+/=]+", "", doc), flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))


class Calculo(unittest.TestCase):
    def test_el_ultimo_bono_pagado_es_el_del_periodo_mas_nuevo(self):
        m = M()
        self.assertEqual(m["ultimo"]["periodo"], 202611)
        self.assertEqual(m["previo"]["periodo"], 202511)      # mismo mes del año pasado, como en el dashboard
        self.assertEqual(m["estimado"]["periodo"], 202612)

    def test_el_acumulado_del_ano_contra_el_mismo_tramo_del_ano_pasado(self):
        m = M()
        self.assertAlmostEqual(m["acumulado"], 1850.0)        # oct + nov 2026
        self.assertAlmostEqual(m["acumulado_ant"], 1500.0)    # oct + nov 2025
        self.assertEqual(m["mes_ultimo"], 11)

    def test_el_saldo_del_fondo_es_el_del_periodo_mas_nuevo(self):
        self.assertEqual(M()["fondo0"]["saldo"], 5000.0)

    def test_sin_bonos_ni_fondo_no_truena(self):
        m = B.calcular(publico(), {"bonos": [], "bono_estimado": [], "fondo": []})
        self.assertIsNone(m["ultimo"])
        self.assertIsNone(m["fondo0"])
        self.assertIn("Sin bonos", B.linea_kpi(m))
        B.html(m)


def bonos_varios_anios():
    """Bonos de prueba: 2024 desde octubre (incompleto), 2025 completo y 2026 hasta noviembre."""
    filas = []
    for y, meses in ((2024, range(10, 13)), (2025, range(1, 13)), (2026, range(1, 12))):
        for m in meses:
            filas.append({"periodo": y * 100 + m, "overrides": 0.0, "ajuste": 0.0, "total": float((y - 2023) * 100 + m),
                          "total_usd": 1.0})
    return filas


class PorAnio(unittest.TestCase):
    def setUp(self):
        priv = privado()
        priv["bonos"] = bonos_varios_anios()
        self.A = {a["anio"]: a for a in B.calcular(publico(), priv)["por_anio"]}

    def test_suma_cada_anio_completo_y_el_mismo_tramo_ene_al_ultimo_mes_pagado(self):
        a25 = self.A[2025]
        self.assertEqual(a25["total"], sum(200.0 + m for m in range(1, 13)))
        self.assertEqual(a25["tramo"], sum(200.0 + m for m in range(1, 12)))
        self.assertEqual(self.A[2026]["tramo"], sum(300.0 + m for m in range(1, 12)))

    def test_compara_contra_el_anio_anterior_solo_si_los_dos_tienen_todos_sus_meses(self):
        self.assertAlmostEqual(self.A[2026]["vs_tramo"], R.pct(self.A[2026]["tramo"], self.A[2025]["tramo"]))
        self.assertIsNone(self.A[2025]["vs_tramo"])      # 2024 empieza en octubre: no se compara
        self.assertIsNone(self.A[2025]["vs_total"])
        self.assertIsNone(self.A[2024]["vs_tramo"])

    def test_el_anio_en_curso_no_tiene_anio_completo_y_el_primero_dice_desde_que_mes(self):
        self.assertIsNone(self.A[2026]["total"])
        self.assertEqual(self.A[2024]["desde"], 10)
        self.assertIsNone(self.A[2025]["desde"])

    def test_va_del_anio_mas_nuevo_al_mas_viejo(self):
        priv = privado()
        priv["bonos"] = bonos_varios_anios()
        self.assertEqual([a["anio"] for a in B.calcular(publico(), priv)["por_anio"]], [2026, 2025, 2024])

    def test_en_el_html_va_la_tabla_por_anio(self):
        priv = privado()
        priv["bonos"] = bonos_varios_anios()
        t = texto(B.html(B.calcular(publico(), priv, detalle())))
        self.assertIn("Comparativo por año", t)
        self.assertIn("Ene–nov", t)
        self.assertIn("2024 (desde oct)", t)
        self.assertIn("en curso", t)
        self.assertIn("Bonos por concepto", t)

    def test_sin_bonos_no_hay_tabla_por_anio(self):
        priv = privado()
        priv["bonos"] = []
        self.assertEqual(B.calcular(publico(), priv)["por_anio"], [])
        self.assertNotIn("Comparativo por año", B.html(B.calcular(publico(), priv)))


class Cuentas(unittest.TestCase):
    """En pantalla (no en el PDF): Alejandro escoge meses y ve la suma contra el mismo periodo del año anterior."""
    def doc(self):
        return B.html(M())

    def test_lleva_dentro_todos_los_meses_de_bonos_y_fondo(self):
        m = re.search(r'<script type="application/json" id="datos-cuentas">(.*?)</script>', self.doc(), re.S)
        datos = json.loads(m.group(1))
        self.assertEqual(sorted(x["periodo"] for x in datos["bonos"]), sorted(x["periodo"] for x in privado()["bonos"]))
        self.assertEqual(len(datos["fondo"]), len(privado()["fondo"]))
        self.assertEqual(set(datos["bonos"][0]), {"periodo", "total"})
        self.assertEqual(set(datos["fondo"][0]), {"periodo", "cargos", "pagos", "saldo"})

    def test_guarda_los_reembolsos_y_cancelaciones_para_la_siguiente_corrida(self):
        # La tarea corre en la nube sin out/: el HTML de la tarjeta es la historia que lee muse_correo.py (31-dic-2026).
        pv = privado(); pv["fondo_cancelaciones"] = {"202609": -5.0}
        pv["fondo_reembolsos"].append({"fecha": "2025-03-02", "periodo": 202503, "monto": -9.0, "desc": "Reemb viejo", "recibos": False})
        doc = B.html(B.calcular(publico(), pv))
        datos = json.loads(re.search(r'id="datos-cuentas">(.*?)</script>', doc, re.S).group(1))
        self.assertEqual(datos["reembolsos"], pv["fondo_reembolsos"])
        self.assertEqual(datos["cancelaciones"], {"202609": -5.0})
        import muse_correo
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as t:
            t.write(doc)
        try:
            h = muse_correo.historia_previa(t.name)
        finally:
            os.remove(t.name)
        self.assertEqual(len(h["bonos"]), len(pv["bonos"]))
        self.assertEqual(h["fondo_reembolsos"], pv["fondo_reembolsos"])

    def test_marca_el_mes_que_va_a_medias_solo_en_un_corte_semanal(self):
        dato = lambda tipo: json.loads(re.search(r'id="datos-cuentas">(.*?)</script>', B.html(M(tipo)), re.S).group(1))
        self.assertEqual(dato("semanal")["en_curso"], 202612)
        self.assertIsNone(dato("cierre")["en_curso"])

    def test_el_codigo_va_dentro_del_archivo_sin_internet(self):
        doc = self.doc()
        self.assertIn('id="cuentas"', doc)
        self.assertIn("mesesEntre", doc)
        self.assertNotRegex(doc, r'<script[^>]+src=')
        self.assertNotIn("localStorage", doc)

    def test_no_sale_en_el_pdf(self):
        self.assertIn("@media print{.solo-pantalla{display:none!important}}", self.doc())
        self.assertRegex(self.doc(), r'<section class="pg solo-pantalla" id="cuentas">')

    def test_un_texto_con_cierre_de_script_no_rompe_la_pagina(self):
        priv = privado()
        priv["bonos"][0]["procesando"] = "</script>"
        doc = B.html(B.calcular(publico(), priv))
        self.assertEqual(doc.count("</script>"), doc.count("<script"))


class Textos(unittest.TestCase):
    def test_la_linea_del_kpi(self):
        self.assertEqual(B.linea_kpi(M()), "Bono noviembre: $950.00 MXN · Fondo NL: $5,000.00 MXN")

    def test_el_pie_trae_bonos_estimado_ano_y_fondo(self):
        pie = B.texto_pie(M())
        for trozo in ("Mis bonos y fondo NL", "Corte al 14 de diciembre 2026", "Bono noviembre 2026: $950.00 MXN",
                      "vs $800.00 de noviembre 2025", "Estimado diciembre: $600.00 MXN", "Año 2026: $1,850.00 MXN",
                      "+23.3% vs ene–nov 2025", "Fondo NL al cierre de noviembre 2026: $5,000.00 MXN", "entró $300.00"):
            self.assertIn(trozo, pie)

    def test_un_cierre_lo_dice_en_el_titulo(self):
        self.assertIn("Cierre de noviembre 2026", B.texto_pie(M("cierre")))


class ElHtml(unittest.TestCase):
    def test_trae_bonos_fondo_y_reembolsos_tal_cual(self):
        t = texto(B.html(M()))
        for trozo in ("$950.00", "$900.00", "-$50.00", "$600.00", "$5,000.00", "$300.00", "-$100.00", "F.123",
                      "Noviembre 2026", "Octubre 2025", "Bonos mensuales", "Fondo Network Leader"):
            self.assertIn(trozo, t)

    def test_dice_que_es_privado(self):
        self.assertIn("Privado", texto(B.html(M())))

    def test_abre_sin_internet(self):
        doc = B.html(M())
        self.assertIsNone(re.search(r'(src|href)="https?://', doc), "pide algo a internet")
        self.assertNotIn("@import", doc)
        self.assertNotRegex(doc, r"<script[^>]+src=")          # el código de las cuentas va dentro del archivo
        self.assertNotRegex(doc, r"fetch\(|XMLHttpRequest|https?://(?!www\.w3\.org)")  # y no pide nada

    def test_en_el_celular_las_tablas_se_desplazan_dentro_de_su_recuadro(self):
        doc = B.html(M(det=detalle()))
        self.assertEqual(doc.count('<div class="tabla"><table>'), doc.count("<table>"))
        self.assertIn(".tabla{overflow-x:auto", doc)
        self.assertIn('name="viewport"', doc)

    def test_para_el_pdf_puede_llevar_las_fuentes(self):
        self.assertIn("fonts.googleapis.com", B.html(M(), fuentes=True))

    def test_con_el_detalle_trae_los_bonos_por_concepto(self):
        t = texto(B.html(M(det=detalle())))
        for trozo in ("Bonos por concepto", "Purchase Discount", "$400.00", "Leadership Bonus", "$350.00"):
            self.assertIn(trozo, t)

    def test_trae_los_avisos_de_validacion_del_corte_y_del_fondo(self):
        d = publico()
        d["errores"] = ["ventas YTD: suma de prueba"]
        priv = privado()
        priv["avisos"] = ["fondo 202611: saldo no cuadra"]
        t = texto(B.html(B.calcular(d, priv)))
        self.assertIn("Avisos de validación", t)
        self.assertIn("ventas YTD: suma de prueba", t)
        self.assertIn("fondo 202611: saldo no cuadra", t)

    def test_sin_detalle_no_hay_seccion_de_conceptos(self):
        self.assertNotIn("Bonos por concepto", texto(B.html(M())))

    def test_colores_mosaico_f(self):
        doc = B.html(M())
        for viejo in ("E8A317", "9A6A00", "FDF3DC", "1E9E6A", "gold"):
            self.assertNotIn(viejo, doc)
        self.assertIn("--ink2:#3E4A62", doc)


class Archivos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "data"))
        os.makedirs(os.path.join(self.root, "out"))
        with open(os.path.join(self.root, "data", "latest.json"), "w", encoding="utf-8") as f:
            json.dump(publico(), f)

    def privado_en_out(self):
        with open(os.path.join(self.root, "out", "privado.json"), "w", encoding="utf-8") as f:
            json.dump(privado(), f)

    def correr(self, *args):
        salida = io.StringIO()
        with mock.patch.object(B, "ROOT", self.root), mock.patch.object(sys, "argv", ["mis_bonos.py", *args]), \
                contextlib.redirect_stdout(salida):
            r = B.main()
        return r, salida.getvalue()

    def test_sin_pdf_escribe_solo_el_html_en_out_y_nada_en_data(self):
        self.privado_en_out()
        antes = sorted(os.listdir(os.path.join(self.root, "data")))
        r, salida = self.correr("--sin-pdf")
        self.assertIsNone(r)
        info = json.loads(salida)
        self.assertEqual(os.path.basename(info["html"]), "Mis_Bonos_NL_2026-12-14.html")
        self.assertTrue(os.path.exists(info["html"]))
        self.assertTrue(info["html"].startswith(os.path.join(self.root, "out")))
        self.assertIsNone(info["pdf"])
        self.assertEqual(info["kpi"], "Bono noviembre: $950.00 MXN · Fondo NL: $5,000.00 MXN")
        self.assertIn("Fondo NL", info["pie"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "data"))), antes)

    def test_kpi_solo_imprime_la_linea_y_no_escribe(self):
        self.privado_en_out()
        r, salida = self.correr("--kpi")
        self.assertIsNone(r)
        self.assertEqual(salida.strip(), "Bono noviembre: $950.00 MXN · Fondo NL: $5,000.00 MXN")
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "out"))), ["privado.json"])

    def test_sin_out_privado_se_detiene_y_lo_dice(self):
        r, _ = self.correr("--sin-pdf")
        self.assertIsInstance(r, str)
        self.assertIn("out/privado.json", r)
        self.assertEqual(os.listdir(os.path.join(self.root, "out")), [])

    def test_usa_el_detalle_de_out_si_esta(self):
        self.privado_en_out()
        with open(os.path.join(self.root, "out", "bonos_detalle.json"), "w", encoding="utf-8") as f:
            json.dump(detalle(), f)
        _, salida = self.correr("--sin-pdf")
        with open(json.loads(salida)["html"], encoding="utf-8") as f:
            self.assertIn("Bonos por concepto", f.read())


if __name__ == "__main__":
    unittest.main()
