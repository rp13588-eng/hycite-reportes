"""Modo correo (scripts/muse_correo.py): de los Excel de Muse a los hycite_*.json. Datos inventados, sin xlrd."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import muse_correo as M  # noqa: E402


def hoja(tipo, filas, rango="2026-12-01 - 2026-12-21"):
    filas = dict(filas)
    total = (round(sum(v[1] for v in filas.values()), 2), round(sum(v[2] for v in filas.values()), 2))
    return {"rango": rango, "tipo": tipo, "filas": filas, "raiz": total, "total": total}


def datos(con_total=True):
    d = {}
    for per in ("MTD", "YTD"):
        d[f"compras_merch_{per}"] = hoja(per, {"13588": ("RAIZ", 100, 80), "20001": ("UNO", 50, 0)})
        d[f"compras_merchprem_{per}"] = hoja(per, {"13588": ("RAIZ", 110, 90), "20001": ("UNO", 55, 0), "20002": ("NUEVO", 7, 0)})
        if con_total:
            d[f"compras_total_{per}"] = hoja(per, {"13588": ("RAIZ", 112, 91), "20001": ("UNO", 55, 0), "20002": ("NUEVO", 7, 0)})
        d[f"ventas_territorio_{per}"] = hoja(per, {"13588": ("RAIZ", 300, 250), "20001": ("UNO", 20, 10)})
    return d


PREVIO = {"distribuidores": {"13588": {"p": "", "lv": "TD", "pn": "RAIZ"}, "20001": {"p": "13588", "lv": "DJ", "pn": "UNO"}},
          "compras": {"MTD": {"periodo": "CURRENT", "filas": []}, "meses": {f"2026{m:02d}": [["20001", 1, 2, 0, 3, 4, 0]] for m in range(1, 12)}},
          "ventas": {"MTD": {"periodo": "CURRENT", "filas": []}, "meses": {f"2026{m:02d}": [["20001", 5, 6]] for m in range(1, 12)}}}


class Armar(unittest.TestCase):
    def test_premiums_y_miscelaneos_por_diferencia_y_patrocinador_del_corte_anterior(self):
        s, avisos = M.armar(datos(), PREVIO, ahora="X")
        f = {x["EntityCode"]: x for x in s["hycite_compras_MTD.json"]["filas"]}
        self.assertEqual((f["13588"]["MerchUSD"], f["13588"]["PremUSD"], f["13588"]["MiscUSD"]), (100, 10, 2))
        self.assertEqual((f["13588"]["PMerchUSD"], f["13588"]["PPremUSD"], f["13588"]["PMiscUSD"]), (80, 10, 1))
        self.assertEqual(f["20001"]["ParentEntityCode"], "13588")
        self.assertEqual(f["20002"]["MerchUSD"], 0)  # no estaba en el de mercancía: todo es premium
        self.assertEqual(f["13588"]["TMerchUSD"], 150)
        self.assertEqual(f["13588"]["TPremUSD"], 22)
        self.assertTrue(any("20002 NUEVO" in a for a in avisos))
        self.assertEqual(s["hycite_compras_MTD.json"]["meta"]["periodo"], "CURRENT")

    def test_sin_el_total_los_miscelaneos_van_en_cero_y_se_avisa(self):
        s, avisos = M.armar(datos(con_total=False), PREVIO, ahora="X")
        self.assertTrue(all(x["MiscUSD"] == 0 for x in s["hycite_compras_YTD.json"]["filas"]))
        self.assertTrue(any("compras_total" in a for a in avisos))

    def test_ventas_y_total_del_territorio(self):
        s, _ = M.armar(datos(), PREVIO, ahora="X")
        r = s["hycite_ventas_YTD.json"]["filas"][0]
        self.assertEqual((r["EntityCode"], r["VolumeUSD"], r["TerrVolumeUSD"]), ("13588", 300, 320))

    def test_meses_cerrados_del_corte_anterior_y_cierre(self):
        s, avisos = M.armar(datos(), PREVIO, ahora="X")
        self.assertEqual(sorted(s["hycite_compras_meses.json"]["meses"]), [f"2026{m:02d}" for m in range(1, 12)])
        self.assertEqual(s["hycite_compras_meses.json"]["meses"]["202601"][0][-2:], ["13588", "UNO"])
        self.assertFalse([a for a in avisos if "faltan meses" in a])
        s, _ = M.armar(datos(), PREVIO, tipo="cierre", ahora="X")
        self.assertIn("202612", s["hycite_compras_meses.json"]["meses"])
        self.assertEqual(s["hycite_compras_MTD.json"]["meta"]["periodo"], "202612")

    def test_avisa_si_faltan_meses(self):
        previo = {**PREVIO, "compras": {"meses": {}}, "ventas": {"meses": {}}}
        _, avisos = M.armar(datos(), previo, ahora="X")
        self.assertTrue(any("compras: faltan meses cerrados 202601" in a for a in avisos))


CUERPO = """- bonos_mensuales.xls: no exporta. Cifras en pantalla, MXN 2026: ene $1,000.50 · feb $2,000.00 · nov $11,111.11. Diciembre 2026 aún no aparece.
- bono_estimado.xls: tampoco exporta. Diciembre 2026: $999.99 MXN.
- fondo_NL.xls: sin exportación."""


class Bonos(unittest.TestCase):
    def test_lee_los_totales_por_mes_y_el_estimado_del_cuerpo(self):
        meses, est = M.bonos_del_cuerpo(CUERPO)
        self.assertEqual(meses, {202601: 1000.5, 202602: 2000.0, 202611: 11111.11})
        self.assertEqual(est, (202612, 999.99))

    def test_sin_cuerpo_usa_los_bonos_y_el_fondo_del_corte_anterior(self):
        prev = {"bonos": [{"periodo": 202610, "overrides": 5, "ajuste": 1, "total": 6, "total_usd": 0.3, "tc": 20}],
                "fondo": [{"periodo": 202610, "cargos": 780, "pagos": 0, "saldo": 1560, "saldo_usd": 78}]}
        avisos = []
        s = M.privados("", prev, avisos)
        self.assertEqual(s["hycite_bonos.json"]["filas"][0]["TotalPayout"], 6)
        self.assertEqual(s["hycite_fondo_nl.json"]["filas"][0]["EndingBalance"], 1560)
        self.assertEqual(s["hycite_bono_estimado.json"]["filas"], [])
        self.assertTrue(any("corte anterior" in a for a in avisos))

    def test_con_cuerpo_los_bonos_salen_del_correo_mas_reciente_primero(self):
        s = M.privados(CUERPO, None, [])
        self.assertEqual([x["Period"] for x in s["hycite_bonos.json"]["filas"]], [202611, 202602, 202601])
        self.assertEqual(s["hycite_bono_estimado.json"]["filas"][0]["TotalOverride"], 999.99)


CUERPO_TABLAS = """COMPLEMENTO de la corrida semanal de hoy

TABLA — Bonos mensuales 2026 (MXN, total pagado por mes):
ene $1,000.50
feb $2,000.00
nov $11,111.11
TOTAL ene–nov 2026: $14,111.61 MXN

TABLA — Bono estimado, diciembre 2026 (MXN):
Recruiter (Bono por Compras de Reclutas Directos): $100.25
Leadership (Bono de Liderazgo): $899.74
TOTAL: $999.99

TABLA — Fondo junta Network Leader 2026 (MXN) · Periodo | Cargos | Pagos | Saldo final:
202610 | $780.00 | -$10.00 | $1,560.00
202611 | $500.00 | -$2,000.50 | $59.50
Sumas del año: Cargos $1,280.00
"""


class BonosEnTablas(unittest.TestCase):
    def test_lee_bonos_y_estimado_con_desglose_del_correo_complemento(self):
        meses, est = M.bonos_del_cuerpo(CUERPO_TABLAS)
        self.assertEqual(meses, {202601: 1000.5, 202602: 2000.0, 202611: 11111.11})
        self.assertEqual(est, (202612, 999.99))
        self.assertEqual(M.desglose_estimado(CUERPO_TABLAS), (100.25, 899.74))

    def test_lee_el_fondo_nl_con_saldo_y_pagos_negativos(self):
        self.assertEqual(M.fondo_del_cuerpo(CUERPO_TABLAS),
                         [(202611, 500.0, -2000.5, 59.5), (202610, 780.0, -10.0, 1560.0)])

    def test_los_dos_correos_juntos_usan_el_fondo_del_correo_y_conservan_los_meses_de_antes(self):
        prev = {"fondo": [{"periodo": 202609, "cargos": 1, "pagos": 0, "saldo": 1, "saldo_usd": 0}]}
        avisos = []
        s = M.privados(CUERPO + "\n\n" + CUERPO_TABLAS, prev, avisos)
        fo = s["hycite_fondo_nl.json"]["filas"]
        self.assertEqual([x["Period"] for x in fo], [202611, 202610, 202609])   # 202609 solo venía del corte anterior
        self.assertEqual(fo[0]["TotalPayouts"], -2000.5)
        self.assertEqual(fo[0]["EndingBalance"], 59.5)
        e = s["hycite_bono_estimado.json"]["filas"][0]
        self.assertEqual((e["TotalOverride"], e["RecruiterBonus"], e["LeadershipBonus"]), (999.99, 100.25, 899.74))
        self.assertTrue(any("Fondo NL: del correo" in a for a in avisos))
        self.assertEqual(len(s["hycite_bonos.json"]["filas"]), 3)


class InstalaXlrd(unittest.TestCase):
    """Si falta xlrd (la tarea corre en un espacio aparte), la instala en su propia carpeta; sin internet, se detiene."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.carpeta = os.path.join(self.tmp.name, "py")
        self.llamadas = []
        self.antes = (M.CARPETA_XLRD, M.subprocess.run, sys.modules.get("xlrd"), list(sys.path))
        M.CARPETA_XLRD = self.carpeta
        sys.modules.pop("xlrd", None)

    def tearDown(self):
        M.CARPETA_XLRD, M.subprocess.run, xl, sys.path[:] = self.antes
        sys.modules.pop("xlrd", None)
        if xl is not None:
            sys.modules["xlrd"] = xl
        self.tmp.cleanup()

    def _pip(self, deja_modulo):
        def correr(cmd, **kw):
            self.llamadas.append(cmd)
            if deja_modulo:
                os.makedirs(os.path.join(self.carpeta, "xlrd"), exist_ok=True)
                with open(os.path.join(self.carpeta, "xlrd", "__init__.py"), "w") as f:
                    f.write("FALSO = True\n")
            return M.subprocess.CompletedProcess(cmd, 0 if deja_modulo else 1, "", "sin red")
        return correr

    def test_sin_xlrd_la_instala_en_su_carpeta_y_la_usa(self):
        M.subprocess.run = self._pip(True)
        xl = M.cargar_xlrd(_ya=lambda: None)
        self.assertTrue(getattr(xl, "FALSO", False))
        cmd = self.llamadas[0]
        self.assertIn("--target", cmd)
        self.assertIn(self.carpeta, cmd)
        self.assertTrue(any(c.startswith("xlrd==") for c in cmd))

    def test_si_no_se_puede_instalar_se_detiene_con_error_claro(self):
        M.subprocess.run = self._pip(False)
        with self.assertRaises(M.ErrorMuse) as e:
            M.cargar_xlrd(_ya=lambda: None)
        self.assertIn("xlrd", str(e.exception))
        self.assertEqual(len(self.llamadas), 2)  # reintenta con --break-system-packages

    def test_si_ya_esta_no_instala_nada(self):
        M.subprocess.run = self._pip(True)
        self.assertEqual(M.cargar_xlrd(_ya=lambda: "ya"), "ya")
        self.assertEqual(self.llamadas, [])


class Carpeta(unittest.TestCase):
    def test_si_falta_un_archivo_se_detiene_y_dice_cuales(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(M.ErrorMuse) as e:
                M.leer_carpeta(d)
        self.assertIn("compras_merch_MTD.xls", str(e.exception))
        self.assertNotIn("compras_total", str(e.exception))


if __name__ == "__main__":
    unittest.main()


CUERPO_LARGO = """BONOS MENSUALES 2026 (MXN, pago total, Monthly Overrides)
Enero 2026: $1,000.50
Febrero 2026: $2,000.00
Noviembre 2026: $11,111.11
Total ene–nov 2026: $14,111.61 MXN
Diciembre 2026 aún no aparece en Monthly Overrides (último mes pagado: noviembre 2026).

BONO ESTIMADO DICIEMBRE 2026 (MXN, Estimated Monthly Overrides)
Recruiter (Compras de Reclutas Directos): $100.25
Leadership (Bonos de Liderazgo): $899.74
Price Level Incentive: $0.00
Total: $999.99

FONDO JUNTA NETWORK LEADER 2026 (MXN, periodo | cargos | pagos | saldo final)
202611 | $500.00 | -$2,000.50 | $59.50
202612 | $100.00 | $0.00 | $159.50
"""

PREV_HIST = {"bonos": [{"periodo": 202511, "overrides": 90, "ajuste": 0, "total": 900, "total_usd": 45, "tc": 20},
                       {"periodo": 202601, "overrides": 1000.5, "ajuste": 0, "total": 1000.5, "total_usd": 50, "tc": 20}],
             "fondo": [{"periodo": 202510, "cargos": 7, "pagos": 0, "saldo": 70, "saldo_usd": 3.5},
                       {"periodo": 202611, "cargos": 1, "pagos": 0, "saldo": 1, "saldo_usd": 0}],
             "fondo_reembolsos": [{"fecha": "2026-11-05", "periodo": 202611, "monto": -340, "desc": "Reemb Gtos F.002", "recibos": True}],
             "fondo_cancelaciones": {"202609": -5}}


class Historia(unittest.TestCase):
    """28-dic-2026: el correo de Muse solo trae 2026 y el reporte perdió la comparación contra el año anterior."""

    def test_lee_los_bonos_con_el_mes_completo_y_el_anio(self):
        meses, est = M.bonos_del_cuerpo(CUERPO_LARGO)
        self.assertEqual(meses, {202601: 1000.5, 202602: 2000.0, 202611: 11111.11})
        self.assertEqual(est, (202612, 999.99))
        self.assertEqual(M.desglose_estimado(CUERPO_LARGO), (100.25, 899.74))

    def test_los_bonos_del_correo_se_suman_a_la_historia_y_no_la_borran(self):
        s = M.privados(CUERPO_LARGO, PREV_HIST, [])
        b = {x["Period"]: x for x in s["hycite_bonos.json"]["filas"]}
        self.assertEqual(sorted(b), [202511, 202601, 202602, 202611])
        self.assertEqual(b[202511]["TotalPayout"], 900)
        self.assertEqual(b[202601]["ExchangeRate"], 20)          # mismo total: se queda la fila completa de antes
        self.assertEqual(b[202611]["TotalPayout"], 11111.11)
        self.assertEqual([x["Period"] for x in s["hycite_bonos.json"]["filas"]], sorted(b, reverse=True))

    def test_el_fondo_del_correo_se_suma_a_la_historia_y_manda_en_sus_meses(self):
        s = M.privados(CUERPO_LARGO, PREV_HIST, [])
        f = {x["Period"]: x for x in s["hycite_fondo_nl.json"]["filas"]}
        self.assertEqual(sorted(f), [202510, 202611, 202612])
        self.assertEqual(f[202611]["EndingBalance"], 59.5)
        self.assertEqual(f[202510]["EndingBalance"], 70)

    def test_los_reembolsos_y_cancelaciones_de_antes_siguen(self):
        s = M.privados(CUERPO_LARGO, PREV_HIST, [])
        mv = s["hycite_fondo_movimientos.json"]["filas"]
        re_ = [x for x in mv if "Reemb" in x["Description"]]
        self.assertEqual((re_[0]["VoucherDate"], re_[0]["Amount"], re_[0]["Period"]), ("2026-11-05", -340, 202611))
        self.assertEqual([(x["Period"], x["Amount"]) for x in mv if "Reemb" not in x["Description"]], [(202609, -5)])

    def test_la_historia_sale_del_html_del_reporte_anterior(self):
        import tempfile
        datos = {"bonos": [{"periodo": 202511, "total": 900}, {"periodo": 202601, "total": 1000.5}],
                 "fondo": [{"periodo": 202510, "cargos": 7, "pagos": 0, "saldo": 70}], "en_curso": 202612}
        html = ('<h2>Reembolsos de 2026</h2><div class="tabla"><table><tbody>'
                '<tr><td>2026-11-05</td><td class="n">$1,234.00</td><td>Oficina/Reemb Gtos F.001</td></tr></tbody></table></div>'
                '<script type="application/json" id="datos-cuentas">' + M.json.dumps(datos).replace("</", "<\\/") + '</script>')
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as t:
            t.write(html)
        try:
            h = M.historia_previa(t.name)
        finally:
            os.remove(t.name)
        self.assertEqual([x["periodo"] for x in h["bonos"]], [202511, 202601])
        self.assertEqual(h["fondo"][0]["saldo"], 70)
        self.assertEqual(h["fondo_reembolsos"][0], {"fecha": "2026-11-05", "periodo": 202611, "monto": 1234.0,
                                                    "desc": "Oficina/Reemb Gtos F.001", "recibos": False})
        s = M.privados(CUERPO_LARGO, h, [])
        self.assertIn(202511, [x["Period"] for x in s["hycite_bonos.json"]["filas"]])

    def test_sin_historia_avisa_que_no_hay_anio_anterior(self):
        avisos = []
        M.privados(CUERPO_LARGO, None, avisos)
        self.assertTrue(any("sin historia" in a for a in avisos))


class HistoriaDeLaMac(unittest.TestCase):
    """La tarea corre en la nube: en la Mac, --historia <carpeta de salida> imprime la historia del último reporte."""

    def test_imprime_la_historia_del_reporte_mas_nuevo(self):
        import tempfile, contextlib, io
        with tempfile.TemporaryDirectory() as d:
            for fecha, p in (("2026-12-21", 202510), ("2026-12-28", 202511)):
                os.makedirs(os.path.join(d, f"bonos-{fecha}"))
                datos = {"bonos": [{"periodo": p, "total": 1}], "fondo": [], "reembolsos": [], "cancelaciones": {}}
                with open(os.path.join(d, f"bonos-{fecha}", f"Mis_Bonos_NL_{fecha}.html"), "w", encoding="utf-8") as f:
                    f.write('<script type="application/json" id="datos-cuentas">' + M.json.dumps(datos) + "</script>")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = M.main(["--historia", d])
        self.assertEqual(rc, 0)
        h = M.json.loads(out.getvalue())
        # junta todos los reportes: si el más nuevo salió sin un año (28-dic-2026), los de antes lo completan
        self.assertEqual([x["periodo"] for x in h["bonos"]], [202510, 202511])
        self.assertEqual(h["origen"], "Mis_Bonos_NL_2026-12-21.html … Mis_Bonos_NL_2026-12-28.html (2)")

    def test_en_un_mismo_mes_manda_el_reporte_mas_nuevo_y_los_reembolsos_no_se_repiten(self):
        import tempfile
        r = {"fecha": "2026-11-05", "periodo": 202611, "monto": 5.0, "desc": "Reemb A", "recibos": False}
        with tempfile.TemporaryDirectory() as d:
            for fecha, total, saldo in (("2026-12-21", 1, 10), ("2026-12-28", 2, 20)):
                os.makedirs(os.path.join(d, f"bonos-{fecha}"))
                datos = {"bonos": [{"periodo": 202611, "total": total}], "fondo": [{"periodo": 202612, "cargos": 1, "pagos": 0, "saldo": saldo}],
                         "reembolsos": [r], "cancelaciones": {}}
                with open(os.path.join(d, f"bonos-{fecha}", f"Mis_Bonos_NL_{fecha}.html"), "w", encoding="utf-8") as f:
                    f.write('<script type="application/json" id="datos-cuentas">' + M.json.dumps(datos) + "</script>")
            h = M.historia_de_carpeta(d)
        self.assertEqual(h["bonos"], [{"periodo": 202611, "total": 2}])
        self.assertEqual(h["fondo"][0]["saldo"], 20)
        self.assertEqual(h["fondo_reembolsos"], [r])

    def test_sin_reportes_lo_dice_y_no_truena(self):
        import tempfile, contextlib, io
        with tempfile.TemporaryDirectory() as d:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = M.main(["--historia", d])
        self.assertEqual(rc, 2)
        self.assertIn("no hay", err.getvalue())
