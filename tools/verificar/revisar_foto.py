#!/usr/bin/env python3
"""Revisa la foto de la página (foto.py) contra los cortes del portal que la alimentan.

Por cada corte del historial comprueba que lo que se lee en pantalla sea lo que trae el archivo del corte:
  · total de compras del año y del mes = mercancía + premiums del portal; "solo mercancía" = mercancía del portal
  · total de ventas del año y del mes = volumen del portal
  · CHASEP + MEJAB = CHASEP Global, en compras y en ventas
  · los subterritorios suman el total
No corrige nada. Si un corte no se puede leer, avisa y sigue; una diferencia real lo pone en rojo.

Uso:  revisar_foto.py <foto.json> <raíz del repo o del sitio publicado> [--pantalla <salida.json>]
"""
import json
import os
import re
import sys
import urllib.request

RE_MONTO = re.compile(r'(-?)\$([\d,]+(?:\.\d+)?)')
usd = lambda v: ('-' if v < 0 else '') + '${:,.0f}'.format(abs(v))


def monto(texto):
    m = RE_MONTO.search(str(texto or ''))
    return (-1 if m.group(1) else 1) * float(m.group(2).replace(',', '')) if m else None


def _total(estados, nombre):
    return monto((estados.get(nombre) or {}).get('total'))


def revisar_corte(fecha, f, portal):
    lineas, bien = [], 0

    def comparar(que, pagina, fuente, nombre_fuente, tolerancia=1.0):
        nonlocal bien
        if pagina is None or fuente is None:
            return
        if abs(pagina - fuente) <= tolerancia:
            bien += 1
        else:
            lineas.append(f'FALLA · {fecha} · {que}: la página dice {usd(pagina)} y {nombre_fuente} {usd(fuente)} '
                          f'(diferencia {usd(pagina - fuente)})')

    C, V = portal.get('compras') or {}, portal.get('ventas') or {}
    tc = lambda k: (C.get(k) or {}).get('totales') or {}
    tv = lambda k: (V.get(k) or {}).get('totales') or {}
    compras, ventas = f.get('compras') or {}, f.get('ventas') or {}
    for estado, k in (('año a la fecha', 'YTD'), ('mes del corte', 'MTD')):
        if tc(k):
            comparar(f'compras, {estado}', _total(compras, estado), tc(k).get('M', 0) + tc(k).get('P', 0), 'el portal')
            comparar(f'compras, {estado} · solo mercancía', _total(compras, f'{estado} · solo mercancía'), tc(k).get('M', 0), 'el portal')
        if tv(k):
            comparar(f'ventas, {estado}', _total(ventas, estado), tv(k).get('V', 0), 'el portal')
    for nombre, estados in (('compras', compras), ('ventas', ventas)):
        for estado in ('año a la fecha', 'mes del corte'):
            c, m, g = (_total(estados, f'{estado} · CHASEP'), _total(estados, f'{estado} · MEJAB'), _total(estados, estado))
            if None not in (c, m, g):
                comparar(f'{nombre}, {estado}: CHASEP + MEJAB', c + m, g, 'CHASEP Global', 2.0)
            filas = (estados.get(estado) or {}).get('sub') or []
            partes = [monto(x['c'][1]) for x in filas if x['k'] != 'Total']
            tot = [monto(x['c'][1]) for x in filas if x['k'] == 'Total']
            if partes and tot and None not in partes:
                comparar(f'{nombre}, {estado}: suma de subterritorios', sum(partes), tot[0], 'el total', float(len(partes)))
    g, c, m = (_total(compras, 'año a la fecha'), _total(compras, 'año a la fecha · CHASEP'), _total(compras, 'año a la fecha · MEJAB'))
    if bien:
        detalle = ' · '.join(f'{n} {usd(v)}' for n, v in (('CHASEP Global', g), ('CHASEP', c), ('MEJAB', m)) if v is not None)
        lineas.insert(0, f'OK · {fecha} · {bien} revisiones cuadran con el portal (compras del año: {detalle})')
    return lineas


def revisar(foto, portales):
    lineas, rojo = [], False
    for e in foto.get('errores_de_pagina') or []:
        lineas.append(f'FALLA · la página tuvo un error: {e}')
        rojo = True
    for fecha in sorted(foto.get('cortes') or {}, reverse=True):
        if fecha not in portales:
            lineas.append(f'AVISO · {fecha} · no pude leer el archivo de ese corte; no se revisó contra el portal')
            continue
        nuevas = revisar_corte(fecha, foto['cortes'][fecha], portales[fecha])
        rojo = rojo or any(x.startswith('FALLA') for x in nuevas)
        lineas += nuevas
    return lineas, rojo


def leer_corte(raiz, fecha):
    ruta = f'data/historial/{fecha}.json'
    try:
        if raiz.startswith('http'):
            with urllib.request.urlopen(raiz.rstrip('/') + '/' + ruta, timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        with open(os.path.join(raiz, ruta), encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return None


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    foto = json.load(open(argv[1], encoding='utf-8'))
    portales = {}
    for fecha in foto.get('cortes') or {}:
        c = leer_corte(argv[2], fecha)
        if c:
            portales[fecha] = c
    lineas, rojo = revisar(foto, portales)
    print('\n'.join(lineas))
    if '--pantalla' in argv:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from comparar_fotos import totales_por_red
        with open(argv[argv.index('--pantalla') + 1], 'w', encoding='utf-8') as fh:
            json.dump({'compras': totales_por_red(foto, 'compras'), 'ventas': totales_por_red(foto, 'ventas')}, fh, ensure_ascii=False, indent=1)
    avisos = any(x.startswith('AVISO') for x in lineas)
    print('PÁGINA: ' + ('ROJO' if rojo else 'VERDE CON AVISOS' if avisos else 'VERDE'))
    return 1 if rojo else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
