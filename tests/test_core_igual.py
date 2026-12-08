"""La copia de core.js de este repo contra la del repo de Compras (tools/verificar/core_igual.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'verificar'))
from core_igual import comparar, donde_estoy  # noqa: E402

A = b"const a = 1;\nfunction f() { return a; }\n"


class Comparar(unittest.TestCase):
    def test_dos_copias_iguales_dan_ok(self):
        linea = comparar(A, A, 'la del repo de Compras')
        self.assertTrue(linea.startswith('OK · '), linea)
        self.assertIn('la del repo de Compras', linea)

    def test_si_difieren_avisa_y_dice_en_que_linea_empieza_la_diferencia(self):
        linea = comparar(A, A.replace(b'return a', b'return a + 1'), 'la publicada de Compras')
        self.assertTrue(linea.startswith('AVISO · '), linea)
        self.assertIn('DIFIERE', linea)
        self.assertIn('línea 2', linea)

    def test_si_una_copia_trae_lineas_de_mas_tambien_avisa(self):
        linea = comparar(A, A + b"const b = 2;\n", 'la otra')
        self.assertTrue(linea.startswith('AVISO · '), linea)
        self.assertIn('línea 3', linea)

    def test_si_no_se_puede_leer_la_otra_avisa_sin_decir_que_son_iguales(self):
        linea = comparar(A, None, 'la publicada de Compras')
        self.assertTrue(linea.startswith('AVISO · '), linea)
        self.assertIn('no pude leer', linea)
        self.assertNotIn('igual', linea)

    def test_los_fines_de_linea_de_windows_no_cuentan_como_diferencia(self):
        self.assertTrue(comparar(A, A.replace(b'\n', b'\r\n'), 'la otra').startswith('OK · '))


class DondeEstoy(unittest.TestCase):
    def test_en_el_repo_de_chasep_interno_la_copia_es_assets_core_js(self):
        hay = lambda p: p.endswith(os.path.join('assets', 'core.js'))
        yo = donde_estoy('/x/dashboards-hycite', hay)
        self.assertEqual(yo['mia'], os.path.join('/x/dashboards-hycite', 'assets', 'core.js'))
        self.assertIn('reportes-chasep/assets/compras/core.js', yo['otra_url'])

    def test_en_el_repo_de_compras_la_copia_es_assets_compras_core_js(self):
        hay = lambda p: p.endswith(os.path.join('assets', 'compras', 'core.js'))
        yo = donde_estoy('/x/dashboards-chasep', hay)
        self.assertEqual(yo['mia'], os.path.join('/x/dashboards-chasep', 'assets', 'compras', 'core.js'))
        self.assertIn('hycite-reportes/assets/core.js', yo['otra_url'])

    def test_sin_copia_en_el_repo_devuelve_none(self):
        self.assertIsNone(donde_estoy('/x/otro', lambda p: False))


if __name__ == '__main__':
    unittest.main()
