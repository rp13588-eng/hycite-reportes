"""La línea de las tres redes del corte de CHASEP interno (scripts/pdf_reporte.py): va en el indicador y en el pie
de la tarjeta. Año a la fecha, mercancía + premiums, contra el año anterior; cifras tal cual del corte."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(RAIZ, 'scripts'))
import pdf_reporte as R  # noqa: E402


def corte(filas=None, dist=None, tipo='semanal'):
    #                 id       M     P   -   pM    pP
    filas = filas or [['13588', 800, 100.2, 0, 900, 100.4],     # CHASEP por su hoja
                      ['77', 2000, 100, 0, 1900, 100],          # CHASEP por patrocinador (sin pr)
                      ['29365', 400, 100, 0, 300, 100],         # MEJAB
                      ['88', 400, 50.6, 0, 450, 50]]            # MEJAB por patrocinador
    dist = dist or {'13588': {'p': '', 's': 'FORZA', 'pr': 'CHASEP'}, '77': {'p': '13588', 's': 'FORZA'},
                    '29365': {'p': '13588', 's': 'MEJAB', 'pr': 'MEJAB'}, '88': {'p': '29365', 's': 'CYCLICO'}}
    tot = {'M': sum(f[1] for f in filas), 'P': sum(f[2] for f in filas),
           'pM': sum(f[4] for f in filas), 'pP': sum(f[5] for f in filas)}
    per = lambda: {'periodo': '202612', 'totales': dict(tot), 'filas': [list(f) for f in filas]}
    return {'generado': '2026-12-07 10:24', 'fecha_corte': '2026-12-07', 'tipo_corte': tipo,
            'compras': {'MTD': per(), 'YTD': per()},
            'ventas': {'MTD': {'totales': {'V': 1, 'pV': 1}}, 'YTD': {'totales': {'V': 1, 'pV': 1}}},
            'distribuidores': dist, 'subterritorios': {}, 'errores': []}


LINEA = 'CHASEP Global: $3,951 (+1.3%) · CHASEP: $3,000 (0.0%) · MEJAB: $951 (+5.6%)'


class RedDe(unittest.TestCase):
    def test_usa_la_red_de_la_hoja_y_si_falta_sube_por_patrocinadores(self):
        d = corte()['distribuidores']
        self.assertEqual([R.red_de(i, d) for i in ('13588', '77', '29365', '88')], ['CHASEP', 'CHASEP', 'MEJAB', 'MEJAB'])

    def test_sin_cadena_hasta_una_raiz_no_tiene_red(self):
        self.assertIsNone(R.red_de('5', {'5': {'p': '6'}, '6': {'p': '5'}}))
        self.assertIsNone(R.red_de('9', {}))


class LineaRedes(unittest.TestCase):
    def test_tres_redes_anio_a_la_fecha_con_premiums(self):
        redes, linea, aviso = R.linea_redes(corte())
        self.assertEqual(linea, LINEA)
        self.assertIsNone(aviso)
        self.assertAlmostEqual(redes['CHASEP Global'][0], 3950.8, places=2)

    def test_global_es_el_total_del_portal(self):
        d = corte()
        t = d['compras']['YTD']['totales']
        redes, _, _ = R.linea_redes(d)
        self.assertAlmostEqual(redes['CHASEP Global'][0], t['M'] + t['P'], places=2)
        self.assertAlmostEqual(redes['CHASEP Global'][1], t['pM'] + t['pP'], places=2)

    def test_chasep_mas_mejab_es_global(self):
        redes, _, _ = R.linea_redes(corte())
        for k in (0, 1):
            self.assertAlmostEqual(redes['CHASEP'][k] + redes['MEJAB'][k], redes['CHASEP Global'][k], places=2)

    def test_si_no_suma_no_hay_linea_y_avisa(self):
        d = corte()
        d['compras']['YTD']['filas'].append(['999', 30, 0, 0, 0, 0])      # nadie sabe de quién es
        d['compras']['YTD']['totales']['M'] += 30
        redes, linea, aviso = R.linea_redes(d)
        self.assertIsNone(linea)
        self.assertIn('Las redes no suman CHASEP Global', aviso)
        self.assertIn('$30', aviso)

    def test_caida_lleva_guion_normal(self):
        d = corte(filas=[['13588', 100, 0, 0, 200, 0], ['29365', 50, 0, 0, 50, 0]])
        self.assertEqual(R.linea_redes(d)[1], 'CHASEP Global: $150 (-40.0%) · CHASEP: $100 (-50.0%) · MEJAB: $50 (0.0%)')


class EnElGuion(unittest.TestCase):
    def test_el_calculo_y_el_resumen_de_texto_traen_la_linea(self):
        A = R.calcular(corte())
        self.assertEqual(A['linea_redes'], LINEA)
        self.assertIn('\n' + LINEA + '\n', R.texto_resumen(A))

    def test_un_calculo_viejo_sin_linea_no_truena(self):
        A = R.calcular(corte())
        del A['linea_redes']
        self.assertNotIn('CHASEP Global:', R.texto_resumen(A))

    def test_linea_imprime_solo_la_linea_y_no_necesita_playwright(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, 'data'))
            with open(os.path.join(t, 'data', 'latest.json'), 'w') as f:
                json.dump(corte(), f)
            raiz, argv, R.ROOT, sys.argv = R.ROOT, sys.argv, t, ['pdf_reporte.py', '--linea']
            try:
                sal = io.StringIO()
                with contextlib.redirect_stdout(sal):
                    rc = R.main()
            finally:
                R.ROOT, sys.argv = raiz, argv
        self.assertEqual(sal.getvalue(), LINEA + '\n')
        self.assertFalse(rc)

    def test_linea_sale_con_error_si_no_suma(self):
        d = corte()
        d['compras']['YTD']['filas'].append(['999', 30, 0, 0, 0, 0])
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, 'data'))
            with open(os.path.join(t, 'data', 'latest.json'), 'w') as f:
                json.dump(d, f)
            raiz, argv, R.ROOT, sys.argv = R.ROOT, sys.argv, t, ['pdf_reporte.py', '--linea']
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    rc = R.main()
            finally:
                R.ROOT, sys.argv = raiz, argv
        self.assertIn('ERROR', str(rc))

    def test_con_el_corte_publicado_sale_una_linea_con_las_tres_redes(self):
        with open(os.path.join(RAIZ, 'data', 'latest.json')) as f:
            d = json.load(f)
        self.assertRegex(R.linea_redes(d)[1], r'^CHASEP Global: \$[\d,]+ \([+-]?\d+\.\d%\) · CHASEP: \$[\d,]+ \([+-]?\d+\.\d%\) · MEJAB: \$[\d,]+ \([+-]?\d+\.\d%\)$')


if __name__ == '__main__':
    unittest.main()
