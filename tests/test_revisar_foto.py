"""Reglas que revisan la foto de la página contra el corte del portal (tools/verificar/revisar_foto.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'verificar'))
from revisar_foto import monto, revisar_corte, revisar  # noqa: E402


def estado(total, sub=()):
    return {'total': total, 'variacion': '', 'contexto': '', 'datos': [],
            'sub': [{'k': k, 'c': [k, v]} for k, v in sub]}


def corte(ytd=(600.4, 400.2), mtd=(60, 40), ventas_ytd=5000.0, ventas_mtd=500.0):
    return {'fecha_corte': '2026-12-07',
            'compras': {'YTD': {'totales': {'M': ytd[0], 'P': ytd[1]}}, 'MTD': {'totales': {'M': mtd[0], 'P': mtd[1]}}},
            'ventas': {'YTD': {'totales': {'V': ventas_ytd}}, 'MTD': {'totales': {'V': ventas_mtd}}}}


def foto_corte(anio='$1,001USD', chasep='$700USD', mejab='$301USD', mes='$100USD', solo_m='$600USD', v_anio='$5,000USD'):
    sub = (('FORZA', '$700'), ('MEJAB', '$301'), ('Total', '$1,001'))
    return {'compras': {'mes del corte': estado(mes), 'año a la fecha': estado(anio, sub),
                        'año a la fecha · CHASEP': estado(chasep), 'año a la fecha · MEJAB': estado(mejab),
                        'año a la fecha · solo mercancía': estado(solo_m)},
            'ventas': {'mes del corte': estado('$500USD'), 'año a la fecha': estado(v_anio),
                       'año a la fecha · CHASEP': estado('$3,000USD'), 'año a la fecha · MEJAB': estado('$2,000USD')}}


class Monto(unittest.TestCase):
    def test_lee_el_monto_de_la_tarjeta(self):
        self.assertEqual(monto('$3,647,519USD'), 3647519.0)

    def test_lee_un_monto_negativo(self):
        self.assertEqual(monto('-$4,843'), -4843.0)

    def test_sin_monto_devuelve_none(self):
        self.assertIsNone(monto('Sin datos'))


class RevisarCorte(unittest.TestCase):
    def test_todo_cuadra_sale_sin_fallas(self):
        lineas = revisar_corte('2026-12-07', foto_corte(), corte())
        self.assertFalse([x for x in lineas if x.startswith('FALLA')], lineas)
        self.assertTrue(any(x.startswith('OK') for x in lineas))

    def test_el_total_del_anio_debe_ser_el_del_portal(self):
        lineas = revisar_corte('2026-12-07', foto_corte(anio='$1,050USD'), corte())
        self.assertTrue(any(x.startswith('FALLA') and 'año a la fecha' in x and '$1,050' in x for x in lineas), lineas)

    def test_solo_mercancia_debe_ser_la_mercancia_del_portal(self):
        lineas = revisar_corte('2026-12-07', foto_corte(solo_m='$999USD'), corte())
        self.assertTrue(any(x.startswith('FALLA') and 'solo mercancía' in x for x in lineas), lineas)

    def test_chasep_mas_mejab_debe_dar_chasep_global(self):
        lineas = revisar_corte('2026-12-07', foto_corte(chasep='$650USD'), corte())
        self.assertTrue(any(x.startswith('FALLA') and 'CHASEP + MEJAB' in x for x in lineas), lineas)

    def test_los_subterritorios_deben_sumar_el_total(self):
        f = foto_corte()
        f['compras']['año a la fecha']['sub'][0]['c'][1] = '$650'
        lineas = revisar_corte('2026-12-07', f, corte())
        self.assertTrue(any(x.startswith('FALLA') and 'subterritorios' in x for x in lineas), lineas)

    def test_las_ventas_tambien_se_revisan(self):
        lineas = revisar_corte('2026-12-07', foto_corte(v_anio='$4,000USD'), corte())
        self.assertTrue(any(x.startswith('FALLA') and 'ventas' in x for x in lineas), lineas)

    def test_un_peso_de_redondeo_no_es_falla(self):
        lineas = revisar_corte('2026-12-07', foto_corte(anio='$1,000USD'), corte(ytd=(600.2, 400.2)))
        self.assertFalse([x for x in lineas if x.startswith('FALLA') and 'portal' in x], lineas)


class Revisar(unittest.TestCase):
    def test_un_corte_sin_archivo_avisa_y_no_bloquea(self):
        lineas, rojo = revisar({'cortes': {'2026-12-07': foto_corte()}, 'errores_de_pagina': []}, {})
        self.assertFalse(rojo)
        self.assertTrue(any(x.startswith('AVISO') and '2026-12-07' in x for x in lineas), lineas)

    def test_un_error_de_la_pagina_es_rojo(self):
        lineas, rojo = revisar({'cortes': {}, 'errores_de_pagina': ['TypeError: x']}, {})
        self.assertTrue(rojo)

    def test_una_falla_en_un_corte_pone_rojo(self):
        lineas, rojo = revisar({'cortes': {'2026-12-07': foto_corte(anio='$9USD')}, 'errores_de_pagina': []},
                               {'2026-12-07': corte()})
        self.assertTrue(rojo)


if __name__ == '__main__':
    unittest.main()
