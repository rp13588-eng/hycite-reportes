"""El HTML sin internet (el que la app manda en la tarjeta) debe enseñar lo mismo que la página
(tools/verificar/sin_internet.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "verificar"))
from sin_internet import cifras, comparar, donde_autocontenido  # noqa: E402


class Cifras(unittest.TestCase):
    def test_saca_los_dolares_en_orden_con_signo(self):
        self.assertEqual(cifras("Compras $50,386 USD · -$4,843 de diferencia · $884"), ["$50,386", "-$4,843", "$884"])

    def test_sin_dolares_lista_vacia(self):
        self.assertEqual(cifras("Sin datos"), [])


class Comparar(unittest.TestCase):
    def test_mismas_cifras_es_verde(self):
        ok, texto = comparar(["$1", "$2"], ["$1", "$2"], [], [])
        self.assertTrue(ok)
        self.assertIn("2 cifras", texto)

    def test_una_cifra_distinta_es_rojo_y_dice_cual(self):
        ok, texto = comparar(["$1", "$2"], ["$1", "$3"], [], [])
        self.assertFalse(ok)
        self.assertIn("$2", texto)
        self.assertIn("$3", texto)

    def test_archivo_sin_cifras_es_rojo(self):
        self.assertFalse(comparar(["$1"], [], [], [])[0])

    def test_pagina_sin_cifras_es_rojo(self):
        self.assertFalse(comparar([], [], [], [])[0])

    def test_error_de_la_pagina_con_la_red_cortada_es_rojo(self):
        ok, texto = comparar(["$1"], ["$1"], ["ReferenceError: ComprasCore is not defined"], [])
        self.assertFalse(ok)
        self.assertIn("ComprasCore", texto)

    def test_pedir_algo_a_internet_no_bloquea_pero_se_dice(self):
        ok, texto = comparar(["$1"], ["$1"], [], ["https://cdnjs.cloudflare.com/x.js"])
        self.assertTrue(ok)
        self.assertIn("cdnjs.cloudflare.com", texto)


class Donde(unittest.TestCase):
    def test_primero_la_variable_luego_chasep_app(self):
        hay = {"/a/autocontenido.py", os.path.expanduser("~/chasep-app/tools/autocontenido.py")}
        self.assertEqual(donde_autocontenido({"VERIFICAR_AUTOCONTENIDO": "/a/autocontenido.py"}, hay.__contains__), "/a/autocontenido.py")
        self.assertEqual(donde_autocontenido({}, hay.__contains__), os.path.expanduser("~/chasep-app/tools/autocontenido.py"))

    def test_si_no_esta_devuelve_none(self):
        self.assertIsNone(donde_autocontenido({}, lambda r: False))


if __name__ == "__main__":
    unittest.main()
