"""Histórico mensual por distribuidor (data/crecimiento.json) para la pestaña Crecimiento.

Lo alimenta cada corte (build_data.py, con el archivo de meses que ya baja la tarea) y, una sola vez, el relleno
de los años anteriores sacado del portal. Guarda las compras del mes tal cual del portal; nada se recalcula.
Reglas: un mes bajado directo manda sobre el que viene en las columnas de "año anterior" de otra consulta;
si las dos fuentes no dicen lo mismo, se avisa (no se bloquea)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import crecimiento  # noqa: E402


def leer(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def escribir(p, d):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)


def serie(meses):
    """Formato del archivo hycite_compras_meses.json que baja SERIE() en el portal."""
    return {"meta": {"nombre": "compras_meses", "meses": list(meses)}, "meses": meses}


class Acumular(unittest.TestCase):
    def test_mes_directo_y_mismo_mes_del_anio_anterior(self):
        acc = crecimiento.vacio()
        crecimiento.acumular(acc, serie({"202611": [["a", 10, 1, 0, 0, 0, 0, "13588", "ANA"],
                                                    ["b", 0, 0, 0, 7, 0, 0, "a", "BETO"]]}))
        self.assertEqual(acc["meses"]["202611"], [["a", 10, 1, 0]])          # b no compró en nov-26
        self.assertEqual(acc["meses"]["202511"], [["b", 7, 0, 0]])           # del año anterior
        self.assertEqual(acc["origen"], {"202611": "directo", "202511": "año siguiente"})
        self.assertEqual(acc["dist"], {"a": ["ANA", "13588"], "b": ["BETO", "a"]})
        self.assertEqual(acc["avisos"], [])

    def test_lo_directo_manda_y_si_no_cuadra_avisa(self):
        acc = crecimiento.vacio()
        crecimiento.acumular(acc, serie({"202511": [["a", 5, 0, 0, 0, 0, 0, "", "ANA"]]}))
        crecimiento.acumular(acc, serie({"202611": [["a", 1, 0, 0, 5, 0, 0, "", "ANA"], ["c", 1, 0, 0, 3, 0, 0, "", "CE"]]}))
        self.assertEqual(acc["meses"]["202511"], [["a", 5, 0, 0]])           # no lo pisa la columna de año anterior
        self.assertEqual(acc["origen"]["202511"], "directo")
        self.assertEqual(len(acc["avisos"]), 1)
        self.assertIn("nov 2025", acc["avisos"][0])
        self.assertIn("1 con compra", acc["avisos"][0])
        self.assertIn("2 con compra", acc["avisos"][0])

    def test_una_consulta_directa_nueva_reemplaza_la_anterior(self):
        acc = crecimiento.vacio()
        crecimiento.acumular(acc, serie({"202610": [["a", 5, 0, 0, 0, 0, 0, "", "ANA"]]}))
        crecimiento.acumular(acc, serie({"202610": [["a", 4, 0, 0, 0, 0, 0, "", "ANA"], ["b", 2, 0, 0, 0, 0, 0, "", "B"]]}))
        self.assertEqual(acc["meses"]["202610"], [["a", 4, 0, 0], ["b", 2, 0, 0]])
        self.assertEqual(acc["avisos"], [])                                   # el portal ajusta meses: no es error

    def test_columnas_del_anio_anterior_que_cuadran_no_avisan(self):
        acc = crecimiento.vacio()
        crecimiento.acumular(acc, serie({"202511": [["a", 5, 0, 0, 0, 0, 0, "", "ANA"]]}))
        crecimiento.acumular(acc, serie({"202611": [["a", 1, 0, 0, 5, 0, 0, "", "ANA"]]}))
        self.assertEqual(acc["avisos"], [])

    def test_renglones_repetidos_se_suman_y_ids_son_texto(self):
        acc = crecimiento.vacio()
        crecimiento.acumular(acc, serie({"202601": [[13588, 1, 0, 0, 0, 0, 0, "", "X"], ["13588", 2.5, 0, 0, 0, 0, 0, "", "X"]]}))
        self.assertEqual(acc["meses"]["202601"], [["13588", 3.5, 0, 0]])


class Archivo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.src = os.path.join(self.root, "hycite_compras_meses.json")
        escribir(self.src, serie({"202611": [["a", 10, 0, 0, 3, 0, 0, "13588", "ANA"]]}))

    def test_actualizar_crea_y_luego_agrega(self):
        crecimiento.actualizar(self.root, [self.src], "2026-12-07")
        p = os.path.join(self.root, "data", "crecimiento.json")
        d = leer(p)
        self.assertEqual(sorted(d["meses"]), ["202511", "202611"])
        self.assertEqual(d["actualizado"], "2026-12-07")
        escribir(self.src, serie({"202610": [["b", 1, 0, 0, 0, 0, 0, "", "B"]]}))
        crecimiento.actualizar(self.root, [self.src], "2026-12-08")
        self.assertEqual(sorted(leer(p)["meses"]), ["202510", "202511", "202610", "202611"])

    def test_sin_archivo_de_meses_avisa_y_no_truena(self):
        avisos = crecimiento.actualizar(self.root, [os.path.join(self.root, "no-existe.json")], "2026-12-07")
        self.assertTrue(avisos and "no encontré" in avisos[0])
        self.assertFalse(os.path.exists(os.path.join(self.root, "data", "crecimiento.json")))

    def test_build_data_lo_llama_con_el_archivo_de_la_tarea(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "build_data.py"), encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("crecimiento.actualizar(", texto)
        self.assertIn("hycite_compras_meses.json", texto)


if __name__ == "__main__":
    unittest.main()
