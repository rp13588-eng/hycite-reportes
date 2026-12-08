"""Reglas que revisan la foto de la página contra el corte del portal (tools/verificar/revisar_foto.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'verificar'))
from revisar_foto import monto, revisar_corte, revisar, semana_de, meses_previos  # noqa: E402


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


# ------------------------------------------------------------------ periodos nuevos: semana, varios meses, rango
# y "contra el periodo anterior", contra las filas crudas de los cortes (sin pasar por la página ni por core.js)
INDICE = [{'fecha': '2026-12-07', 'tipo': 'semanal'}, {'fecha': '2026-12-01', 'tipo': 'cierre'}, {'fecha': '2026-11-26', 'tipo': 'semanal'},
          {'fecha': '2026-11-08', 'tipo': 'semanal'}, {'fecha': '2026-11-03', 'tipo': 'semanal'}, {'fecha': '2026-10-26', 'tipo': 'semanal'}]


def fc(i, m, p, pm=0.0, pp=0.0):
    return [i, m, p, 0, pm, pp, 0]


def corte_filas(fecha, ytd, tipo='semanal', periodo='CURRENT', meses=None, mtd=None, ventas_ytd=None, ventas_meses=None):
    """Corte con filas: compras [id, M, P, X, pM, pP, pX] y ventas [id, V, pV]."""
    return {'fecha_corte': fecha, 'tipo_corte': tipo,
            'compras': {'YTD': {'periodo': periodo, 'filas': ytd}, 'MTD': {'periodo': periodo, 'filas': mtd or []}, 'meses': meses or {}},
            'ventas': {'YTD': {'periodo': periodo, 'filas': ventas_ytd or []}, 'MTD': {'periodo': periodo, 'filas': []},
                       'meses': ventas_meses or {}}}


def est(total, base=None, etiqueta='Año pasado', avisos=''):
    sub = [{'k': 'Total', 'c': ['Total', total, base or '$0']}] if base is not None else []
    return {'total': total, 'variacion': '', 'contexto': '', 'datos': [], 'sub': sub, 'avisos': avisos, 'base': etiqueta}


# 7-dic: 1,000 + 100 (año pasado 800 + 80) · cierre 1-dic: 900 + 90 (700 + 70) · 26-nov: 850 + 85 (690 + 69)
C1207 = corte_filas('2026-12-07', [fc('1', 600, 60, 500, 50), fc('2', 400, 40, 300, 30)], ventas_ytd=[['1', 5000, 4000]],
                    meses={'202609': [fc('1', 10, 1, 7, 0)], '202610': [fc('1', 100, 10, 90, 9), fc('2', 50, 5, 40, 4)],
                           '202611': [fc('1', 200, 20, 150, 15)]},
                    mtd=[fc('1', 60, 6, 50, 5)], ventas_meses={'202610': [['1', 700, 600]], '202611': [['1', 900, 650]]})
C1201 = corte_filas('2026-12-01', [fc('1', 540, 54, 420, 42), fc('2', 360, 36, 280, 28)], tipo='cierre', periodo='202611',
                    ventas_ytd=[['1', 4400, 3600]])
C1126 = corte_filas('2026-11-26', [fc('1', 510, 51, 414, 41.4), fc('2', 340, 34, 276, 27.6)], ventas_ytd=[['1', 4000, 3300]])
CORTES = {'2026-12-07': C1207, '2026-12-01': C1201, '2026-11-26': C1126}
fallas = lambda lineas: [x for x in lineas if x.startswith('FALLA')]


class SemanaDe(unittest.TestCase):
    def test_el_corte_anterior_es_el_que_sigue_hacia_atras_en_el_historial(self):
        self.assertEqual(semana_de(INDICE, '2026-12-07'), {'anterior': '2026-12-01', 'falta': ''})
        self.assertEqual(semana_de(INDICE, '2026-12-01'), {'anterior': '2026-11-26', 'falta': ''})
        self.assertEqual(semana_de(INDICE, '2026-11-08'), {'anterior': '2026-11-03', 'falta': ''})

    def test_una_semana_de_calendario_sin_corte_es_un_hueco(self):
        self.assertEqual(semana_de(INDICE, '2026-11-26')['falta'], 'hueco')          # falta el del 16-nov

    def test_domingo_y_lunes_de_la_semana_siguiente_son_cortes_seguidos(self):
        # pasó de verdad: el corte salía el domingo en la noche (8-nov) y el siguiente salió el lunes 16-nov (8 días)
        con16 = INDICE + [{'fecha': '2026-11-16', 'tipo': 'semanal'}]
        self.assertEqual(semana_de(con16, '2026-11-16'), {'anterior': '2026-11-08', 'falta': ''})
        self.assertEqual(semana_de(con16, '2026-11-26'), {'anterior': '2026-11-16', 'falta': ''})

    def test_hay_hueco_solo_si_ademas_pasaron_mas_de_10_dias(self):
        de = lambda a, b: semana_de([{'fecha': a, 'tipo': 'semanal'}, {'fecha': b, 'tipo': 'semanal'}], b)['falta']
        self.assertEqual(de('2026-03-07', '2026-03-16'), '')        # sábado → lunes, 9 días: llegó tarde
        self.assertEqual(de('2026-03-05', '2026-03-16'), 'hueco')   # jueves → lunes, 11 días y una semana sin corte
        self.assertEqual(de('2026-03-02', '2026-03-14'), '')        # lunes → sábado, 12 días, semanas seguidas

    def test_de_un_mes_a_otro_sin_el_cierre_falta_el_cierre(self):
        self.assertEqual(semana_de(INDICE, '2026-11-03')['falta'], 'cierre')         # falta el cierre de octubre

    def test_el_corte_mas_viejo_no_tiene_anterior(self):
        self.assertEqual(semana_de(INDICE, '2026-10-26'), {'anterior': None, 'falta': 'sin_anterior'})
        self.assertEqual(semana_de([], '2026-10-26')['falta'], 'no_esta')


class MesesPrevios(unittest.TestCase):
    def test_el_tramo_anterior_del_mismo_largo(self):
        self.assertEqual(meses_previos(C1207, 'compras', ['202611']), ['202610'])
        self.assertEqual(meses_previos(C1207, 'compras', ['202610', '202611']), None)   # agosto no viene en este corte

    def test_el_mes_en_curso_o_meses_salteados_no_tienen_anterior(self):
        self.assertIsNone(meses_previos(C1207, 'compras', ['202612']))
        self.assertIsNone(meses_previos(C1207, 'compras', ['202609', '202611']))


class Semana(unittest.TestCase):
    def revisar(self, compras=None, ventas=None, fecha='2026-12-07'):
        return revisar_corte(fecha, {'compras': compras or {}, 'ventas': ventas or {}}, CORTES.get(fecha) or C1207, CORTES, INDICE)

    def test_la_semana_es_el_corte_menos_el_corte_anterior(self):
        lineas = self.revisar({'semana': est('$110USD', '$110'), 'semana · solo mercancía': est('$100USD', '$100')},
                              {'semana': est('$600USD', '$400')})
        self.assertFalse(fallas(lineas), lineas)
        self.assertTrue(any(x.startswith('OK') for x in lineas), lineas)

    def test_una_semana_con_otra_cifra_es_falla(self):
        lineas = self.revisar({'semana': est('$1,100USD', '$880')})        # el año a la fecha no es la semana
        self.assertTrue(any('semana' in x and '$1,100' in x and '$110' in x for x in fallas(lineas)), lineas)

    def test_la_base_de_la_semana_es_el_anio_pasado_a_las_mismas_fechas(self):
        lineas = self.revisar({'semana': est('$110USD', '$999')})
        self.assertTrue(any('semana' in x and 'año pasado' in x for x in fallas(lineas)), lineas)

    def test_si_falta_el_corte_anterior_la_pagina_debe_decir_sin_datos(self):
        huecos = dict(CORTES, **{'2026-11-26': C1126, '2026-11-08': C1126})
        bien = revisar_corte('2026-11-26', {'compras': {'semana': est('Sin datos')}, 'ventas': {}}, C1126, huecos, INDICE)
        self.assertFalse(fallas(bien), bien)
        mal = revisar_corte('2026-11-26', {'compras': {'semana': est('$5,000USD', '$1')}, 'ventas': {}}, C1126, huecos, INDICE)
        self.assertTrue(any('Sin datos' in x for x in fallas(mal)), mal)

    def test_una_semana_que_si_se_puede_armar_no_puede_salir_sin_datos(self):
        lineas = self.revisar({'semana': est('Sin datos')})
        self.assertTrue(any('semana' in x for x in fallas(lineas)), lineas)

    def test_contra_la_semana_anterior_la_base_es_la_semana_anterior(self):
        # semana anterior a la del 7-dic: cierre (990 / 900 mercancía) menos 26-nov (935): 55
        lineas = self.revisar({'semana · contra periodo anterior': est('$110USD', '$55', 'Periodo anterior')})
        self.assertFalse(fallas(lineas), lineas)
        lineas = self.revisar({'semana · contra periodo anterior': est('$110USD', '$110', 'Periodo anterior')})
        self.assertTrue(any('periodo anterior' in x for x in fallas(lineas)), lineas)

    def test_sin_semana_anterior_comparable_la_pagina_compara_contra_el_anio_pasado(self):
        # semana del cierre (26-nov → 1-dic): su semana anterior tiene hueco (8-nov → 26-nov)
        bien = self.revisar({'semana · contra periodo anterior': est('$55USD', '$11', 'Año pasado')}, fecha='2026-12-01')
        self.assertFalse(fallas(bien), bien)
        mal = self.revisar({'semana · contra periodo anterior': est('$55USD', '$11', 'Periodo anterior')}, fecha='2026-12-01')
        self.assertTrue(fallas(mal), mal)

    def test_chasep_mas_mejab_da_la_semana_completa(self):
        ok = self.revisar({'semana': est('$110USD', '$110'), 'semana · CHASEP': est('$70USD'), 'semana · MEJAB': est('$40USD')})
        self.assertFalse(fallas(ok), ok)
        mal = self.revisar({'semana': est('$110USD', '$110'), 'semana · CHASEP': est('$70USD'), 'semana · MEJAB': est('$10USD')})
        self.assertTrue(any('CHASEP + MEJAB' in x for x in fallas(mal)), mal)


class VariosMeses(unittest.TestCase):
    def revisar(self, compras=None, ventas=None):
        return revisar_corte('2026-12-07', {'compras': compras or {}, 'ventas': ventas or {}}, C1207, CORTES, INDICE)

    def test_varios_meses_es_la_suma_de_esos_meses(self):
        lineas = self.revisar({'meses 202610+202611': est('$385USD', '$308')}, {'meses 202610+202611': est('$1,600USD', '$1,250')})
        self.assertFalse(fallas(lineas), lineas)
        lineas = self.revisar({'meses 202610+202611': est('$165USD', '$143')})
        self.assertTrue(any('meses 202610+202611' in x for x in fallas(lineas)), lineas)

    def test_solo_mercancia_suma_solo_la_mercancia(self):
        lineas = self.revisar({'meses 202610+202611 · solo mercancía': est('$350USD', '$280')})
        self.assertFalse(fallas(lineas), lineas)

    def test_el_mes_del_corte_tambien_se_puede_sumar(self):
        lineas = self.revisar({'meses 202611+202612': est('$286USD', '$220')})
        self.assertFalse(fallas(lineas), lineas)

    def test_el_rango_suma_todos_los_meses_de_en_medio(self):
        lineas = self.revisar({'rango 202609-202611': est('$396USD', '$315')})
        self.assertFalse(fallas(lineas), lineas)
        lineas = self.revisar({'rango 202609-202611': est('$231USD', '$172')})        # le falta octubre
        self.assertTrue(any('rango 202609-202611' in x for x in fallas(lineas)), lineas)

    def test_contra_el_periodo_anterior_la_base_son_los_meses_de_antes(self):
        lineas = self.revisar({'mes 202611 · contra periodo anterior': est('$220USD', '$165', 'Periodo anterior')})
        self.assertFalse(fallas(lineas), lineas)
        lineas = self.revisar({'mes 202611 · contra periodo anterior': est('$220USD', '$165', 'Año pasado')})
        self.assertTrue(any('periodo anterior' in x for x in fallas(lineas)), lineas)
        lineas = self.revisar({'mes 202611 · contra periodo anterior': est('$220USD', '$999', 'Periodo anterior')})
        self.assertTrue(fallas(lineas), lineas)

    def test_sin_meses_de_antes_en_el_corte_se_compara_contra_el_anio_pasado(self):
        # oct + nov: el tramo anterior sería ago + sep y agosto no viene en el corte
        lineas = self.revisar({'meses 202610+202611 · contra periodo anterior': est('$385USD', '$308', 'Año pasado')})
        self.assertFalse(fallas(lineas), lineas)
        lineas = self.revisar({'meses 202610+202611 · contra periodo anterior': est('$385USD', '$308', 'Periodo anterior')})
        self.assertTrue(fallas(lineas), lineas)

    def test_un_mes_que_el_corte_no_trae_avisa_y_no_bloquea(self):
        lineas = self.revisar({'meses 202601+202602': est('$1USD', '$1')})
        self.assertFalse(fallas(lineas), lineas)
        self.assertTrue(any(x.startswith('AVISO') and '202601' in x for x in lineas), lineas)


class RevisarConHistorial(unittest.TestCase):
    def test_revisar_pasa_el_historial_a_cada_corte(self):
        foto = {'cortes': {'2026-12-07': {'compras': {'semana': est('$1USD', '$1')}, 'ventas': {}}}, 'errores_de_pagina': []}
        lineas, rojo = revisar(foto, CORTES, INDICE)
        self.assertTrue(rojo, lineas)

    def test_sin_historial_los_periodos_nuevos_avisan_y_no_bloquean(self):
        foto = {'cortes': {'2026-12-07': {'compras': {'semana': est('$110USD', '$110')}, 'ventas': {}}}, 'errores_de_pagina': []}
        lineas, rojo = revisar(foto, {'2026-12-07': C1207})
        self.assertFalse(rojo, lineas)
        self.assertTrue(any(x.startswith('AVISO') and 'historial' in x for x in lineas), lineas)


if __name__ == '__main__':
    unittest.main()
