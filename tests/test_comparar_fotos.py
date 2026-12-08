"""Reglas para comparar dos fotos de la página (tools/verificar/comparar_fotos.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'verificar'))
from comparar_fotos import cifras, aplanar, comparar, totales_por_red  # noqa: E402


def foto(total='$50,386USD', sub=None, dist=None, extra=None):
    estado = {'total': total, 'variacion': '▼ -8.8%', 'contexto': 'Compras con premiums de diciembre 2026',
              'datos': ['-$4,843 de diferencia', '57 de 121 distribuidores con actividad'],
              'sub': sub or [{'k': 'MEJAB', 'c': ['MEJAB PNL', '$6,438', '$13,654', '-52.8%', '-$7,215', '7/13', '$920']}],
              'dist': dist or [{'k': '88069', 'c': ['88069', 'Santino', 'N1', 'Santino', 'HL IMPACT', '$4,822', '$4,184', '+15.2%', '$638']}]}
    estados = {'mes del corte': estado}
    estados.update(extra or {})
    return {'cortes': {'2026-12-07': {'etiqueta': '2026-12-07', 'compras': estados}}}


class Cifras(unittest.TestCase):
    def test_saca_solo_los_numeros_de_un_texto(self):
        self.assertEqual(cifras('▼ -8.8%'), ['-8.8%'])
        self.assertEqual(cifras('$13,654 año pasado · 7/13 activos'), ['$13,654', '7/13'])
        self.assertEqual(cifras('-$4,843 de diferencia'), ['-$4,843'])

    def test_un_texto_sin_numeros_no_trae_cifras(self):
        self.assertEqual(cifras('Nuevo'), [])

    def test_el_anio_del_periodo_cuenta_como_cifra(self):
        self.assertEqual(cifras('contra $55,229 de diciembre 2025.'), ['$55,229', '2025'])


class Aplanar(unittest.TestCase):
    def test_cada_celda_queda_con_su_corte_pestana_estado_tabla_y_fila(self):
        plano = aplanar(foto())
        self.assertEqual(plano['2026-12-07 / compras / mes del corte / total'], '$50,386USD')
        self.assertEqual(plano['2026-12-07 / compras / mes del corte / sub / MEJAB / 1'], '$6,438')
        self.assertEqual(plano['2026-12-07 / compras / mes del corte / dist / 88069 / 5'], '$4,822')

    def test_el_orden_de_las_filas_no_cambia_las_claves(self):
        a = [{'k': 'A', 'c': ['A', '$1']}, {'k': 'B', 'c': ['B', '$2']}]
        self.assertEqual(aplanar(foto(sub=a)), aplanar(foto(sub=list(reversed(a)))))


class Comparar(unittest.TestCase):
    def test_dos_fotos_iguales_no_tienen_diferencias(self):
        r = comparar(foto(), foto())
        self.assertEqual(r['distintas'], [])
        self.assertEqual(r['faltan'], [])
        self.assertEqual(r['sobran'], [])
        self.assertGreater(r['iguales'], 10)

    def test_una_cifra_distinta_sale_con_su_lugar_y_los_dos_valores(self):
        r = comparar(foto(), foto(total='$50,387USD'))
        self.assertEqual(r['distintas'], [('2026-12-07 / compras / mes del corte / total', '$50,386USD', '$50,387USD')])

    def test_un_cambio_de_puro_texto_no_es_diferencia_de_cifras(self):
        antes = foto(sub=[{'k': 'MEJAB', 'c': ['MEJAB PNL', '$6,438']}])
        despues = foto(sub=[{'k': 'MEJAB', 'c': ['MEJAB · PNL', '$6,438']}])
        r = comparar(antes, despues)
        self.assertEqual(r['distintas'], [])
        self.assertEqual(len(r['textos']), 1)

    def test_una_fila_que_desaparece_sale_en_faltan(self):
        dos = [{'k': 'A', 'c': ['A', '$1']}, {'k': 'B', 'c': ['B', '$2']}]
        r = comparar(foto(sub=dos), foto(sub=dos[:1]))
        self.assertEqual([c for c in r['faltan'] if '/ B /' in c],
                         ['2026-12-07 / compras / mes del corte / sub / B / 0', '2026-12-07 / compras / mes del corte / sub / B / 1'])

    def test_una_fila_nueva_sale_en_sobran(self):
        dos = [{'k': 'A', 'c': ['A', '$1']}, {'k': 'B', 'c': ['B', '$2']}]
        r = comparar(foto(sub=dos[:1]), foto(sub=dos))
        self.assertEqual(len(r['sobran']), 2)

    def test_con_tolerancia_un_peso_de_redondeo_se_anota_aparte(self):
        r = comparar(foto(), foto(total='$50,387USD'), tolerancia=1)
        self.assertEqual(r['distintas'], [])
        self.assertEqual(r['redondeo'], [('2026-12-07 / compras / mes del corte / total', '$50,386USD', '$50,387USD')])

    def test_la_tolerancia_no_perdona_dos_pesos_ni_un_conteo_distinto(self):
        self.assertEqual(len(comparar(foto(), foto(total='$50,388USD'), tolerancia=1)['distintas']), 1)
        a = foto(sub=[{'k': 'A', 'c': ['A', '7/13']}])
        b = foto(sub=[{'k': 'A', 'c': ['A', '8/13']}])
        self.assertEqual(len(comparar(a, b, tolerancia=1)['distintas']), 1)

    def test_la_tolerancia_no_aplica_a_los_porcentajes(self):
        a = foto(sub=[{'k': 'A', 'c': ['A', '-8.8%']}])
        b = foto(sub=[{'k': 'A', 'c': ['A', '-9.1%']}])
        self.assertEqual(len(comparar(a, b, tolerancia=1)['distintas']), 1)

    def test_se_puede_dejar_fuera_lo_que_cambia_a_proposito(self):
        r = comparar(foto(), foto(total='$1USD'), ignorar=('/ total',))
        self.assertEqual(r['distintas'], [])


class TotalesPorRed(unittest.TestCase):
    def test_saca_el_total_del_anio_de_cada_red_del_corte_mas_nuevo(self):
        est = lambda t: {'total': t, 'variacion': '', 'contexto': '', 'datos': [], 'sub': [], 'dist': []}
        f = foto(extra={'año a la fecha': est('$3,647,519USD'), 'año a la fecha · CHASEP': est('$2,486,161USD'),
                        'año a la fecha · MEJAB': est('$1,161,358USD')})
        self.assertEqual(totales_por_red(f, 'compras'),
                         {'corte': '2026-12-07', 'CHASEP Global': 3647519.0, 'CHASEP': 2486161.0, 'MEJAB': 1161358.0})


if __name__ == '__main__':
    unittest.main()
