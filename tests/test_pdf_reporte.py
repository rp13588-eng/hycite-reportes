"""El PDF de la tarjeta de CHASEP interno (scripts/pdf_reporte.py): nombres de red, colores Mosaico F y semáforo.

Se prueba el HTML que arma el guion (html_reporte) y sus funciones puras; convertirlo a PDF necesita Playwright
y eso lo revisa quien genera el PDF. Los datos de aquí son de prueba (subterritorios inventados).
Este PDF va a los equipos: nunca lleva los bonos ni el fondo NL de Alejandro (eso es scripts/mis_bonos.py, privado).
"""
import colorsys
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(RAIZ, 'scripts'))
import pdf_reporte as R  # noqa: E402

CORE_JS = os.path.join(RAIZ, 'assets', 'core.js')
INK2_MAS_CLARO_PERMITIDO = '#3E4A62'
COLORES_VIEJOS = ('1E9E6A', 'E4F4EC', 'E8A317', '9A6A00', 'FDF3DC', '7FD8B0', 'F5C45E')   # verdes, ámbar y dorado
NOMBRES_PROHIBIDOS = ('green', 'lime', 'olive', 'teal', 'gold', 'goldenrod', 'orange', 'yellow', 'khaki', 'amber',
                      'chartreuse', 'seagreen', 'forestgreen', 'darkgreen', 'limegreen', 'darkorange', 'tan', 'wheat')


# ---------- corte de prueba: un subterritorio por cada estado del semáforo ----------
def corte(tipo='semanal'):
    #        id    M    P   -  pM   pP
    filas = [['1', 100, 20, 0, 90, 10],     # SUBE        120 vs 100  → +20%  azul
             ['2', 90, 5, 0, 95, 5],        # BAJA POCO    95 vs 100  →  -5%  plata
             ['3', 45, 5, 0, 90, 10],       # BAJA MUCHO   50 vs 100  → -50%  rojo
             ['4', 30, 0, 0, 0, 0]]         # NUEVO        30 vs 0    → sin base
    tot = {'M': 265, 'P': 30, 'pM': 275, 'pP': 25}                    # 295 vs 300 → -1.7% (plata)
    periodo = lambda: {'periodo': '202612', 'totales': dict(tot), 'filas': [list(f) for f in filas]}
    return {'generado': '2026-12-07 10:24', 'fecha_corte': '2026-12-07', 'tipo_corte': tipo,
            'compras': {'MTD': periodo(), 'YTD': periodo()},
            'ventas': {'MTD': {'totales': {'V': 700, 'pV': 1000}}, 'YTD': {'totales': {'V': 7000, 'pV': 6000}}},
            'distribuidores': {'1': {'s': 'SUBE'}, '2': {'s': 'BAJA POCO'}, '3': {'s': 'BAJA MUCHO'}, '4': {'s': 'NUEVO'}},
            'subterritorios': {'SUBE': {'nivel': 'BLUE'}, 'BAJA POCO': {'nivel': 'ROYAL'},
                               'BAJA MUCHO': {'nivel': 'PNL'}, 'NUEVO': {'nivel': 'BLUE'}},
            'errores': []}


def sin_avisos(A):
    """El corte de prueba no trae redes y calcular() avisa que no suman CHASEP Global; aquí se quitan esos avisos."""
    return dict(A, avisos=[])


def html_de_prueba():
    return R.html_reporte(R.calcular(corte()))


def css(doc):
    return re.search(r'<style>(.*?)</style>', doc, re.S).group(1)


def sin_imagenes(doc):
    """El HTML sin el logo incrustado (base64), para buscar colores y palabras solo en lo que escribe el guion."""
    return re.sub(r'data:image/[a-z]+;base64,[A-Za-z0-9+/=]+', '', doc)


def texto(doc):
    """Lo que se lee en el PDF: sin estilos ni etiquetas."""
    t = re.sub(r'<style>.*?</style>', ' ', sin_imagenes(doc), flags=re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t))


# ---------- colores ----------
def rgb(color):
    c = color.strip().lstrip('#')
    if len(c) in (3, 4):
        c = ''.join(x * 2 for x in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def colores(doc):
    """Todos los colores escritos en el HTML/CSS: #hex y rgb()/rgba()."""
    d = sin_imagenes(doc)
    hexes = re.findall(r'#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b', d)
    funcs = re.findall(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)', d)
    return [(h, rgb(h)) for h in hexes] + [('rgb(%s,%s,%s)' % f, tuple(int(x) for x in f)) for f in funcs]


def es_verde_ambar_o_dorado(c):
    """Por tono: de 20° (naranja) a 170° (verde azulado) con algo de color. El rojo del semáforo (≈13°) y los
    azules y platas (≈220°) quedan fuera; blancos, grises y negros no tienen tono."""
    h, s, _ = colorsys.rgb_to_hsv(*(x / 255 for x in c))
    return s >= 0.05 and 20 <= h * 360 <= 170


def luminancia(c):
    lin = [x / 255 / 12.92 if x / 255 <= 0.03928 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def leer(ruta):
    with open(ruta, encoding='utf-8') as f:
        return f.read()


# ---------- la base común ----------
def semaforo_de_core_js():
    src = leer(CORE_JS)
    m = re.search(r'SEMAFORO_BASE\s*=\s*(?:Object\.freeze\()?\{([^}]*)\}', src)
    if not m:
        raise AssertionError('no encontré SEMAFORO_BASE en assets/core.js')
    return {k: float(v) for k, v in re.findall(r'(\w+)\s*:\s*(-?\d+(?:\.\d+)?)', m.group(1))}


def estados_de_core_js():
    src = leer(CORE_JS)
    m = re.search(r'COLORES_SEM\s*=\s*\[([^\]]*)\]', src)
    if not m:
        raise AssertionError('no encontré COLORES_SEM en assets/core.js')
    return re.findall(r"'(\w+)'", m.group(1))


class Semaforo(unittest.TestCase):
    def test_los_umbrales_del_pdf_son_los_de_la_base_comun(self):
        base = semaforo_de_core_js()
        self.assertEqual(set(base), {'azul', 'rojo'}, 'SEMAFORO_BASE de assets/core.js cambió de forma')
        self.assertEqual({k: float(v) for k, v in R.SEMAFORO.items()}, base,
                         'los umbrales del PDF (pdf_reporte.SEMAFORO) ya no son los de assets/core.js (SEMAFORO_BASE)')

    def test_los_estados_se_llaman_igual_que_en_la_base_comun(self):
        base = semaforo_de_core_js()
        dados = [R.luz(base['azul'] + 5), R.luz((base['azul'] + base['rojo']) / 2), R.luz(base['rojo'] - 5), R.luz(None)]
        self.assertEqual(dados, estados_de_core_js())
        self.assertEqual(dados, ['azul', 'plata', 'rojo', 'sinbase'])

    def test_la_regla_en_los_bordes_es_la_de_la_base_comun(self):
        # core.js: pct >= azul → 'azul' · pct < rojo → 'rojo' · si no, 'plata' · sin base → 'sinbase'
        base = semaforo_de_core_js()
        self.assertEqual(R.luz(base['azul']), 'azul')
        self.assertEqual(R.luz(base['azul'] - 0.01), 'plata')
        self.assertEqual(R.luz(base['rojo']), 'plata')
        self.assertEqual(R.luz(base['rojo'] - 0.01), 'rojo')
        self.assertEqual(R.luz(250.0), 'azul')
        self.assertEqual(R.luz(-100.0), 'rojo')
        self.assertEqual(R.luz(None), 'sinbase')

    def test_cada_subterritorio_trae_el_punto_de_su_estado(self):
        doc = html_de_prueba()
        for nombre, estado in (('SUBE', 'azul'), ('BAJA POCO', 'plata'), ('BAJA MUCHO', 'rojo'), ('NUEVO', 'sinbase')):
            self.assertIn(f'<span class="dot {estado}"></span><b>{nombre}</b>', doc)

    def test_la_variacion_de_la_tabla_y_la_tarjeta_usan_el_mismo_semaforo(self):
        doc = html_de_prueba()
        for chip in ('<span class="vc azul">+20.0%</span>', '<span class="vc plata">-5.0%</span>',
                     '<span class="vc rojo">-50.0%</span>', '<span class="vc sinbase">nuevo</span>'):
            self.assertIn(chip, doc)
        self.assertIn('<div class="kpi plata hero">', doc)        # 295 vs 300 = -1.7%
        self.assertIn('<div class="kpi rojo">', doc)              # ventas del mes 700 vs 1000 = -30%

    def test_el_css_pinta_los_cuatro_estados_en_punto_tarjeta_y_variacion(self):
        c = css(html_de_prueba())
        for estado in ('azul', 'plata', 'rojo', 'sinbase'):
            for regla in (f'.dot.{estado}{{', f'.kpi.{estado} .chip{{', f'.kpi.hero.{estado} .chip{{', f'.vc.{estado}{{'):
                self.assertIn(regla, c)

    def test_la_leyenda_explica_azul_plata_rojo_y_sin_base(self):
        t = texto(html_de_prueba())
        for trozo in ('azul: arriba del año pasado', 'plata: hasta 10% abajo', 'rojo: más de 10% abajo', 'sin base:'):
            self.assertIn(trozo, t)


class NombresDeRed(unittest.TestCase):
    def test_el_total_se_llama_chasep_global(self):
        doc = html_de_prueba()
        total = re.search(r'<tr class="tot"><td>(.*?)</td>', doc).group(1)
        self.assertIn('CHASEP Global', total)
        self.assertNotIn('Total territorio 13588', doc)
        self.assertNotIn('territorio', total.lower())

    def test_el_encabezado_dice_que_red_es(self):
        doc = html_de_prueba()
        subtitulos = re.findall(r'<div class="mark">[^<]*<small>(.*?)</small>', doc)
        self.assertEqual(len(subtitulos), 1)
        for s in subtitulos:
            self.assertEqual(s, 'CHASEP Global · territorio 13588 · Alejandro Sepúlveda')
        self.assertNotIn('Territorio 13588 ·', doc)

    def test_no_quedan_nombres_viejos_de_red(self):
        t = texto(html_de_prueba())
        for viejo in ('Premier', 'premier', 'CHASEP + MEJAB', 'CHASEP+MEJAB', 'CHASEP y MEJAB', 'Total territorio'):
            self.assertNotIn(viejo, t)


class MosaicoF(unittest.TestCase):
    def test_la_regla_de_tono_reconoce_los_colores_que_habia(self):
        for viejo in COLORES_VIEJOS:
            self.assertTrue(es_verde_ambar_o_dorado(rgb(viejo)), viejo)
        for bueno in ('1E5EFF', '0E2350', 'E9EDF3', 'C3CBD8', 'D9DFE8', 'E2552F', 'FDEBE5', '3E4A62', 'FFFFFF',
                      'A9BCE6', 'C8D4EE', '8FB2FF', 'FFB39C', '000000'):
            self.assertFalse(es_verde_ambar_o_dorado(rgb(bueno)), bueno)

    def test_no_queda_verde_ambar_ni_dorado(self):
        doc = html_de_prueba()
        encontrados = colores(doc)
        self.assertGreater(len(encontrados), 20, 'no estoy leyendo los colores del HTML')
        malos = sorted({escrito for escrito, c in encontrados if es_verde_ambar_o_dorado(c)})
        self.assertEqual(malos, [], 'colores verdes, ámbar o dorados en el PDF')
        plano = sin_imagenes(doc).upper()
        for viejo in COLORES_VIEJOS:
            self.assertNotIn(viejo, plano)
        for nombre in NOMBRES_PROHIBIDOS:
            self.assertIsNone(re.search(r':\s*%s\b' % nombre, css(doc), re.I), nombre)
        self.assertIsNone(re.search(r'hsla?\(', css(doc)), 'hsl(): esta prueba solo sabe leer #hex y rgb()')

    def test_no_quedan_estados_ni_variables_verde_o_ambar(self):
        plano = sin_imagenes(html_de_prueba()).lower()
        for palabra in ('verde', 'ambar', 'ámbar', 'dorado', '--amb'):
            self.assertNotIn(palabra, plano)

    def test_el_texto_secundario_no_es_mas_claro_que_3E4A62(self):
        m = re.search(r'--ink2:\s*(#[0-9a-fA-F]{3,8})', css(html_de_prueba()))
        self.assertIsNotNone(m, 'no encontré --ink2 en el CSS')
        self.assertLessEqual(luminancia(rgb(m.group(1))), luminancia(rgb(INK2_MAS_CLARO_PERMITIDO)) + 1e-9,
                             f'--ink2 es {m.group(1)}: más claro que {INK2_MAS_CLARO_PERMITIDO}')

    def test_conserva_azul_marino_y_rojo_del_tablero(self):
        c = css(html_de_prueba()).upper()
        for trozo in ('--BRAND:#1E5EFF', '--BAND:#0E2350', '--BAD:#E2552F', '--BADBG:#FDEBE5', '--BG:#E9EDF3',
                      '--LINE:#D9DFE8', '--PLATA:#C3CBD8'):
            self.assertIn(trozo, c)


class CifrasYContrato(unittest.TestCase):
    def test_el_formato_de_las_cifras_no_cambia(self):
        self.assertEqual(R.usd(3647519.4), '$3,647,519')
        self.assertEqual(R.usd(-7215.2), '-$7,215')
        self.assertEqual(R.mxn(1234567.891), '$1,234,567.89')
        self.assertEqual(R.mxn(-3333.33), '-$3,333.33')
        self.assertEqual(R.fp(-8.77), '-8.8%')
        self.assertEqual(R.fp(356.12), '+356.1%')
        self.assertEqual(R.fp(None), 'nuevo')
        self.assertAlmostEqual(R.pct(110, 100), 10.0)
        self.assertIsNone(R.pct(30, 0))

    def test_las_cifras_del_corte_salen_tal_cual_en_el_html(self):
        t = texto(html_de_prueba())
        for cifra in ('$295', 'vs $300 año pasado', '-1.7%', 'Solo mercancía: $265 (-3.6%)', '$700', 'vs $1,000 año pasado',
                      '-30.0%', 'Año: $7,000 (+16.7%)', '$120', '+20.0%', '$95', '-5.0%', '$50', '-50.0%', '$30', 'nuevo', '1/1'):
            self.assertIn(cifra, t)

    def test_el_agregado_que_intercambia_la_tarea_conserva_sus_llaves(self):
        A = R.calcular(corte())
        self.assertEqual(set(A), {'y', 'm', 'cierre', 'titulo', 'mes_txt', 'k', 'filas_sub', 'suben', 'bajan',
                                  'avisos', 'fecha_corte', 'generado', 'redes', 'linea_redes', 'linea_mes'})
        self.assertEqual(R.html_reporte(json.loads(json.dumps(A))), R.html_reporte(A))   # ida y vuelta por --agg-out / --agg-in

    def test_agg_out_solo_calcula_y_agg_in_lo_lee(self):
        with tempfile.TemporaryDirectory() as tmp:
            entrada, salida = os.path.join(tmp, 'entrada.json'), os.path.join(tmp, 'salida.json')
            with open(entrada, 'w', encoding='utf-8') as f:
                json.dump(R.calcular(corte()), f)
            argv, sys.argv = sys.argv, ['pdf_reporte.py', '--agg-in', entrada, '--agg-out', salida]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    R.main()
            finally:
                sys.argv = argv
            self.assertEqual(json.loads(leer(salida)), json.loads(leer(entrada)))

    def test_un_cierre_de_mes_tambien_es_de_una_pagina(self):
        doc = R.html_reporte(sin_avisos(R.calcular(corte('cierre'))))
        self.assertEqual(doc.count('<section class="pg">'), 1)
        self.assertIn('Cierre de diciembre 2026', doc)


# ---------- lo privado no sale a los equipos ----------
def corte_con_privado(tipo='semanal'):
    """Un corte como el de out/privado.json mezclado con el público (así lo leía antes el guion)."""
    d = corte(tipo)
    d.update(bonos=[{'periodo': 202611, 'overrides': 98765.43, 'ajuste': 0, 'total': 98765.43, 'total_usd': 5432.1, 'tc': 18.2},
                    {'periodo': 202610, 'overrides': 87654.32, 'ajuste': 0, 'total': 87654.32, 'total_usd': 4800.5, 'tc': 18.3}],
             bono_estimado=[{'periodo': 202612, 'total': 76543.21, 'total_usd': 4100.0}],
             fondo=[{'periodo': 202611, 'cargos': 6543.21, 'pagos': -1234.5, 'saldo': 65432.1, 'saldo_usd': 3600.0}],
             fondo_reembolsos=[{'fecha': '2026-11-20', 'periodo': 202611, 'monto': -1234.5, 'desc': 'Reemb Gtos PNL F.123'}])
    return d


CIFRAS_PRIVADAS = ('98,765', '87,654', '76,543', '6,543', '65,432', '1,234.5', '5,432', 'F.123')


class SinBonosNiFondo(unittest.TestCase):
    def test_el_pdf_del_equipo_es_de_una_pagina(self):
        doc = R.html_reporte(R.calcular(corte_con_privado()))
        self.assertEqual(doc.count('<section class="pg">'), 1)

    def test_los_avisos_de_validacion_no_van_en_el_pdf_del_equipo(self):
        d = corte()
        d['errores'] = ['compras MTD: suma de prueba']
        doc = R.html_reporte(R.calcular(d))
        self.assertEqual(doc.count('<section class="pg">'), 1)
        self.assertNotIn('compras MTD: suma de prueba', doc)
        self.assertNotIn('Avisos de validación', doc)

    def test_el_resumen_cuenta_los_avisos_sin_mandar_al_pdf(self):
        d = corte()
        d['errores'] = ['compras MTD: suma de prueba']
        t = R.texto_resumen(R.calcular(d))
        self.assertIn('⚠️ Avisos de validación:', t)
        self.assertNotIn('ver PDF', t)

    def test_el_html_no_trae_bonos_ni_fondo(self):
        for tipo in ('semanal', 'cierre'):
            t = texto(R.html_reporte(R.calcular(corte_con_privado(tipo))))
            for palabra in ('Bono', 'bono', 'Fondo', 'fondo NL', 'Network Leader', 'MXN', 'Documento privado'):
                self.assertNotIn(palabra, t, palabra)
            for cifra in CIFRAS_PRIVADAS:
                self.assertNotIn(cifra, t, cifra)

    def test_el_resumen_del_grupo_no_trae_bonos_ni_fondo(self):
        t = R.texto_resumen(R.calcular(corte_con_privado()))
        for palabra in ('Bono', 'bono', 'Fondo', 'MXN'):
            self.assertNotIn(palabra, t, palabra)
        for cifra in CIFRAS_PRIVADAS:
            self.assertNotIn(cifra, t, cifra)

    def test_el_agregado_no_lleva_bonos_ni_fondo(self):
        plano = json.dumps(R.calcular(corte_con_privado()), ensure_ascii=False)
        for cifra in ('98765', '87654', '76543', '6543', '65432'):
            self.assertNotIn(cifra, plano, cifra)

    def test_el_guion_ya_no_lee_out_privado(self):
        self.assertNotIn('privado.json', leer(os.path.join(RAIZ, 'scripts', 'pdf_reporte.py')))


if __name__ == '__main__':
    unittest.main()
