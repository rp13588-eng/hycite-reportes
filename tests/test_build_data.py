"""Cómo guarda build_data.py un corte: el vigente (data/latest.json) y los del historial.

Un corte viejo que faltaba se arma con --solo-historial: entra a data/historial/ y al índice
sin pisar data/latest.json ni out/privado.json, que son del corte vigente."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import build_data  # noqa: E402


def leer(*ruta):
    with open(os.path.join(*ruta), encoding="utf-8") as f:
        return f.read()


class Guardar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def corte(self, fecha, tipo="semanal"):
        return {"fecha_corte": fecha, "tipo_corte": tipo, "compras": {"MTD": {"totales": {"M": 1.5}}}, "nota": "año"}

    def indice(self):
        return json.loads(leer(self.root, "data", "historial", "index.json"))

    def test_el_corte_vigente_queda_en_latest_y_en_el_historial_con_el_mismo_texto(self):
        build_data.guardar(self.corte("2026-12-07"), self.root, "2026-12-07", "semanal")
        vigente = leer(self.root, "data", "latest.json")
        self.assertEqual(vigente, leer(self.root, "data", "historial", "2026-12-07.json"))
        self.assertEqual(json.loads(vigente)["fecha_corte"], "2026-12-07")
        self.assertIn("año", vigente)                      # sin escapar acentos, como siempre
        self.assertNotIn(", ", vigente)                    # compacto, como siempre
        self.assertEqual(self.indice(), [{"fecha": "2026-12-07", "tipo": "semanal"}])

    def test_el_indice_va_del_mas_nuevo_al_mas_viejo_y_no_repite_fechas(self):
        build_data.guardar(self.corte("2026-12-01", "cierre"), self.root, "2026-12-01", "cierre")
        build_data.guardar(self.corte("2026-12-07"), self.root, "2026-12-07", "semanal")
        build_data.guardar(self.corte("2026-12-07"), self.root, "2026-12-07", "semanal")
        self.assertEqual(self.indice(), [{"fecha": "2026-12-07", "tipo": "semanal"}, {"fecha": "2026-12-01", "tipo": "cierre"}])

    def test_solo_historial_no_toca_el_corte_vigente(self):
        build_data.guardar(self.corte("2026-12-07"), self.root, "2026-12-07", "semanal")
        antes = leer(self.root, "data", "latest.json")
        build_data.guardar(self.corte("2026-11-16"), self.root, "2026-11-16", "semanal", solo_historial=True)
        self.assertEqual(leer(self.root, "data", "latest.json"), antes)
        self.assertEqual(json.loads(leer(self.root, "data", "historial", "2026-11-16.json"))["fecha_corte"], "2026-11-16")
        self.assertEqual([x["fecha"] for x in self.indice()], ["2026-12-07", "2026-11-16"])

    def test_solo_historial_guarda_el_tipo_del_corte_en_el_indice(self):
        build_data.guardar(self.corte("2026-12-07"), self.root, "2026-12-07", "semanal")
        build_data.guardar(self.corte("2026-11-01", "cierre"), self.root, "2026-11-01", "cierre", solo_historial=True)
        self.assertEqual(self.indice()[-1], {"fecha": "2026-11-01", "tipo": "cierre"})


class RevisarSoloHistorial(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def vigente(self, fecha):
        os.makedirs(os.path.join(self.root, "data"), exist_ok=True)
        with open(os.path.join(self.root, "data", "latest.json"), "w", encoding="utf-8") as f:
            json.dump({"fecha_corte": fecha}, f)

    def test_un_corte_anterior_al_vigente_si_se_puede(self):
        self.vigente("2026-12-07")
        self.assertIsNone(build_data.revisar_solo_historial(self.root, "2026-11-16"))

    def test_el_corte_vigente_no_se_arma_como_solo_historial(self):
        self.vigente("2026-12-07")
        with self.assertRaises(SystemExit) as e:
            build_data.revisar_solo_historial(self.root, "2026-12-07")
        self.assertIn("--solo-historial", str(e.exception))

    def test_un_corte_mas_nuevo_que_el_vigente_tampoco(self):
        self.vigente("2026-12-07")
        with self.assertRaises(SystemExit):
            build_data.revisar_solo_historial(self.root, "2026-12-14")

    def test_sin_corte_vigente_no_hay_solo_historial(self):
        with self.assertRaises(SystemExit):
            build_data.revisar_solo_historial(self.root, "2026-11-16")

    def test_guardar_tambien_lo_revisa_y_no_escribe_nada(self):
        self.vigente("2026-12-07")
        with self.assertRaises(SystemExit):
            build_data.guardar({"fecha_corte": "2026-12-14"}, self.root, "2026-12-14", "semanal", solo_historial=True)
        self.assertFalse(os.path.exists(os.path.join(self.root, "data", "historial")))


class Argumentos(unittest.TestCase):
    def test_solo_historial_es_una_opcion_y_por_defecto_esta_apagada(self):
        ap = build_data.argumentos()
        self.assertFalse(ap.parse_args(["--dir", "x", "--fecha", "2026-12-07"]).solo_historial)
        a = ap.parse_args(["--dir", "x", "--fecha", "2026-11-16", "--solo-historial"])
        self.assertTrue(a.solo_historial)
        self.assertEqual(a.tipo, "semanal")


if __name__ == "__main__":
    unittest.main()


class Privado(unittest.TestCase):
    """Bonos y fondo NL salen del corte público: van solo a out/privado.json (no se sube), en claro, sin PIN."""

    def corte(self):
        return {"fecha_corte": "2026-12-14", "compras": {}, "errores": ["compras MTD: aviso público", "fondo 202611: saldo no cuadra"],
                "bonos": [{"periodo": 202611, "total": 1.0}], "bono_estimado": [{"periodo": 202612, "total": 2.0}],
                "fondo": [{"periodo": 202611, "saldo": 3.0}], "fondo_reembolsos": [], "fondo_cancelaciones": {}}

    def test_lo_privado_sale_del_corte_publico(self):
        out = self.corte()
        priv = build_data.separar_privado(out)
        for k in ("bonos", "bono_estimado", "fondo", "fondo_reembolsos", "fondo_cancelaciones"):
            self.assertNotIn(k, out)
            self.assertIn(k, priv)
        self.assertNotIn("privado", out)
        self.assertEqual(priv["bonos"], [{"periodo": 202611, "total": 1.0}])

    def test_los_avisos_del_fondo_tambien_son_privados(self):
        out = self.corte()
        priv = build_data.separar_privado(out)
        self.assertEqual(out["errores"], ["compras MTD: aviso público"])
        self.assertEqual(priv["avisos"], ["fondo 202611: saldo no cuadra"])

    def test_guardar_privado_escribe_en_out(self):
        with tempfile.TemporaryDirectory() as root:
            ruta = build_data.guardar_privado({"bonos": [{"periodo": 202611, "total": 1.0}]}, root)
            self.assertEqual(ruta, os.path.join(root, "out", "privado.json"))
            self.assertEqual(json.loads(leer(ruta))["bonos"][0]["total"], 1.0)
            self.assertFalse(os.path.exists(os.path.join(root, "data")))
