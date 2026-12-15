"""Los bonos y el fondo NL de Alejandro son privados: nunca salen a los equipos ni se publican en GitHub Pages.

Pedido de Alejandro (14-dic-2026): "quiero que mis bonos y mi fdt estén en un archivo y html aparte y que sea privado.
Ese nunca quiero que se comparta con los equipos en ningún reporte". Lo privado se arma con scripts/mis_bonos.py en out/
(no se sube). Aquí se revisa que lo público (la página, data/ y los guiones que escriben en data/) ya no los traiga.
"""
import glob
import json
import os
import re
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PRIVADOS = ("privado", "bonos", "bono_estimado", "fondo", "fondo_reembolsos", "fondo_cancelaciones")


def leer(*ruta):
    with open(os.path.join(RAIZ, *ruta), encoding="utf-8") as f:
        return f.read()


class LaPagina(unittest.TestCase):
    def setUp(self):
        self.html = leer("index.html")

    def test_no_hay_pestanas_de_bonos_ni_de_fondo(self):
        self.assertIsNone(re.search(r'data-t="(bonos|fondo)"', self.html))
        for id_ in ("vBonos", "vFondo", "vLock", "btnLock", "pinOk", "tbBD", "tbFR"):
            self.assertNotIn(f'id="{id_}"', self.html, id_)

    def test_no_pide_pin_ni_abre_datos_cifrados(self):
        for trozo in ("llave.json", "bonos_detalle.json", "crypto.subtle", "PBKDF2", "RSA-OAEP", "D.privado"):
            self.assertNotIn(trozo, self.html, trozo)

    def test_no_pinta_bonos_ni_fondo(self):
        for trozo in ("renderBonos", "renderFondo", "D.bonos", "D.fondo", "Fondo Network Leader", "Bonos y fondo"):
            self.assertNotIn(trozo, self.html, trozo)

    def test_un_link_viejo_con_la_pestana_de_bonos_no_la_acepta(self):
        m = re.search(r"tab:L\.uno\(L\.de\(([^)]*)\)\)", self.html)
        self.assertIsNotNone(m, "no encontré cómo lee el link la pestaña")
        self.assertNotIn("'bonos'", m.group(1))
        self.assertNotIn("'fondo'", m.group(1))


class LosDatosPublicados(unittest.TestCase):
    def test_no_se_publica_la_llave_ni_el_detalle_de_bonos(self):
        self.assertFalse(os.path.exists(os.path.join(RAIZ, "data", "llave.json")))
        self.assertFalse(os.path.exists(os.path.join(RAIZ, "data", "bonos_detalle.json")))

    def test_ningun_corte_publicado_trae_bonos_ni_fondo(self):
        cortes = [os.path.join(RAIZ, "data", "latest.json")] + sorted(glob.glob(os.path.join(RAIZ, "data", "historial", "2*.json")))
        self.assertGreater(len(cortes), 1, "no encontré los cortes de data/")
        for ruta in cortes:
            with open(ruta, encoding="utf-8") as f:
                corte = json.load(f)
            con_privado = [k for k in PRIVADOS if k in corte]
            self.assertEqual(con_privado, [], os.path.basename(ruta))

    def test_out_no_se_sube(self):
        self.assertIn("out/", leer(".gitignore").splitlines())


class LosGuiones(unittest.TestCase):
    def test_ya_no_hay_cifrado_con_pin(self):
        self.assertFalse(os.path.exists(os.path.join(RAIZ, "scripts", "cripto.py")))
        for guion in ("build_data.py", "parse_bonos.py", "pdf_reporte.py"):
            self.assertNotIn("cripto", leer("scripts", guion), guion)

    def test_el_detalle_de_bonos_se_escribe_en_out_y_no_en_data(self):
        src = leer("scripts", "parse_bonos.py")
        self.assertNotIn("'data', 'bonos_detalle.json'", src)
        self.assertIn("'out', 'bonos_detalle.json'", src)


if __name__ == "__main__":
    unittest.main()
