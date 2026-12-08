#!/usr/bin/env python3
"""Revisa la foto de la página (foto.py) contra los cortes del portal que la alimentan.

Por cada corte del historial comprueba que lo que se lee en pantalla sea lo que trae el archivo del corte:
  · total de compras del año y del mes = mercancía + premiums del portal; "solo mercancía" = mercancía del portal
  · total de ventas del año y del mes = volumen del portal
  · CHASEP + MEJAB = CHASEP Global, en compras y en ventas
  · los subterritorios suman el total
  · semana = acumulado del año de ese corte menos el del corte anterior del historial, sumando las filas crudas;
    si falta el corte anterior (hueco de una semana, cierre de mes que no está, corte más viejo) la página debe
    decir "Sin datos"
  · varios meses y rango = suma de las filas de esos meses
  · "contra el periodo anterior": la base es el tramo de antes (meses anteriores o semana anterior); si no hay
    tramo anterior comparable la página debe seguir comparando contra el año pasado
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


RE_FECHA = re.compile(r'^(\d{4})-(\d{2})-(\d{2})$')
RE_MES = re.compile(r'^\d{6}$')
RE_MESES = re.compile(r'^(?:meses (\d{6}(?:\+\d{6})*)|rango (\d{6})-(\d{6})|mes (\d{6}))$')
REDES = ('CHASEP', 'MEJAB')


def _dia(fecha):
    import datetime
    a, m, d = (int(x) for x in RE_FECHA.match(fecha).groups())
    return datetime.date(a, m, d).toordinal()


def semana_de(indice, fecha):
    """Corte anterior con el que se arma la semana de `fecha`, o por qué no se puede armar.

    Misma regla que la página: el corte anterior es el que sigue hacia atrás en el historial; no hay semana si
    entre los dos queda una semana de calendario (lunes a domingo) sin corte y pasaron más de 10 días ('hueco'; domingo →
    lunes de la semana siguiente son cortes seguidos) o si son de meses distintos
    y el anterior no es el cierre de su mes ('cierre')."""
    tipos = {}
    for x in indice or []:
        if isinstance(x, dict) and RE_FECHA.match(str(x.get('fecha') or '')):
            tipos.setdefault(x['fecha'], x.get('tipo'))
    fechas = sorted(tipos)
    if fecha not in tipos:
        return {'anterior': None, 'falta': 'no_esta'}
    i = fechas.index(fecha)
    if i == 0:
        return {'anterior': None, 'falta': 'sin_anterior'}
    anterior = fechas[i - 1]
    semana = lambda f: (_dia(f) - 1) // 7                      # el día ordinal 1 fue lunes
    mes_datos = lambda f: int(f[:4]) * 12 + int(f[5:7]) - (1 if tipos[f] == 'cierre' else 0)   # el cierre trae el mes anterior
    if semana(fecha) - semana(anterior) > 1 and _dia(fecha) - _dia(anterior) > 10:
        return {'anterior': anterior, 'falta': 'hueco'}
    if mes_datos(anterior) != mes_datos(fecha) and tipos[anterior] != 'cierre':
        return {'anterior': anterior, 'falta': 'cierre'}
    return {'anterior': anterior, 'falta': ''}


def _meses_del_corte(portal, rep):
    """{AAAAMM: (filas, parcial)}: los meses cerrados y el mes del corte (parcial salvo en el corte de cierre)."""
    C = (portal or {}).get(rep) or {}
    out = {k: (v, False) for k, v in (C.get('meses') or {}).items() if RE_MES.match(str(k))}
    M = C.get('MTD') or {}
    if M.get('filas'):
        cerrado = bool(RE_MES.match(str(M.get('periodo') or '')))
        k = str(M['periodo']) if cerrado else str(portal.get('fecha_corte') or '')[:7].replace('-', '')
        if RE_MES.match(k) and k not in out:
            out[k] = (M['filas'], not cerrado)
    return out


def meses_previos(portal, rep, claves):
    """Meses del tramo inmediatamente anterior, del mismo largo. None si los elegidos no van seguidos, si
    incluyen el mes en curso o si el corte no trae completos los meses de antes."""
    meses = _meses_del_corte(portal, rep)
    sel = sorted(set(claves or []))
    num = lambda k: int(k[:4]) * 12 + int(k[4:]) - 1
    clave = lambda n: f'{n // 12}{n % 12 + 1:02d}'
    if not sel or any(k not in meses or meses[k][1] for k in sel):
        return None
    if any(num(b) != num(a) + 1 for a, b in zip(sel, sel[1:])):
        return None
    previos = [clave(num(sel[0]) - len(sel) + i) for i in range(len(sel))]
    return previos if all(k in meses and not meses[k][1] for k in previos) else None


def _suma(listas, rep, solo_m=False):
    """(actual, año pasado) sumando filas crudas: compras [id, M, P, X, pM, pP, pX] · ventas [id, V, pV]."""
    a = b = 0.0
    for filas in listas:
        for r in filas or []:
            if rep == 'ventas':
                a += r[1] or 0
                b += r[2] or 0
            else:
                a += (r[1] or 0) + (0 if solo_m else r[2] or 0)
                b += (r[4] or 0) + (0 if solo_m else r[5] or 0)
    return a, b


def _anio_ytd(portal, rep):
    """(año, mes, cerrado) del acumulado de un corte: el del periodo si es cierre, si no el de la fecha."""
    per = str((((portal or {}).get(rep) or {}).get('YTD') or {}).get('periodo') or '')
    if RE_MES.match(per):
        return int(per[:4]), int(per[4:]), True
    m = RE_FECHA.match(str((portal or {}).get('fecha_corte') or ''))
    return (int(m.group(1)), int(m.group(2)), False) if m else None


def _semana(portal, anterior, rep, solo_m=False):
    """(actual, año pasado a las mismas fechas) de la semana: acumulado del corte menos el del corte anterior."""
    ya, yb = _anio_ytd(portal, rep), _anio_ytd(anterior, rep)
    filas = lambda c: [(((c or {}).get(rep) or {}).get('YTD') or {}).get('filas') or []]
    if not ya or not yb:
        return None
    a1, b1 = _suma(filas(portal), rep, solo_m)
    if ya[0] == yb[0]:
        a0, b0 = _suma(filas(anterior), rep, solo_m)
        return a1 - a0, b1 - b0
    if ya[0] == yb[0] + 1 and yb[2] and yb[1] == 12:
        return a1, b1                                         # el corte anterior cerró el año
    return None


def _base(estado):
    """La columna de la base (año pasado o periodo anterior) en el renglón Total de la tabla de subterritorios."""
    for x in estado.get('sub') or []:
        if x.get('k') == 'Total' and len(x.get('c') or []) > 2:
            return monto(x['c'][2])
    return None


def _partir(nombre):
    """'meses 202610+202611 · solo mercancía' → ('meses 202610+202611', {'solo mercancía'})."""
    trozos = [t.strip() for t in nombre.split(' · ')]
    return trozos[0], set(trozos[1:])


def revisar_corte(fecha, f, portal, portales=None, indice=None):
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

    # ---- periodos nuevos: semana, varios meses, rango y "contra el periodo anterior"
    portales = portales or {}
    avisados = set()

    def aviso(texto):
        if texto not in avisados:
            avisados.add(texto)
            lineas.append(f'AVISO · {fecha} · {texto}')

    def falla(texto):
        lineas.append(f'FALLA · {fecha} · {texto}')

    def etiqueta_base(que, e, debe_ser_anterior):
        """La página dice contra qué compara en el encabezado de la tabla de subterritorios."""
        dice_anterior = 'periodo anterior' in str(e.get('base') or '').lower()
        if debe_ser_anterior and not dice_anterior:
            falla(f'{que}: hay periodo anterior comparable y la página no compara contra el periodo anterior (dice «{e.get("base")}»)')
        elif dice_anterior and not debe_ser_anterior:
            falla(f'{que}: no hay periodo anterior comparable y la página dice que compara contra el periodo anterior; debe ser el año pasado')
        return debe_ser_anterior == dice_anterior

    for rep, estados in (('compras', compras), ('ventas', ventas)):
        sem = None
        for nombre in sorted(estados):
            e = estados[nombre] or {}
            raiz, extras = _partir(nombre)
            que = f'{rep}, {nombre}'
            solo_m = 'solo mercancía' in extras
            contra = 'contra periodo anterior' in extras
            red = bool(extras & set(REDES))
            sin_datos = 'sin datos' in str(e.get('total') or '').lower()
            if raiz == 'semana':
                if indice is None:
                    aviso('no pude leer el historial de cortes (data/historial/index.json); la semana no se revisó')
                    continue
                sem = sem or semana_de(indice, fecha)
                if sem['falta']:
                    if sin_datos:
                        bien += 1
                    else:
                        falla(f'{que}: la semana de este corte no se puede armar ({sem["falta"]}: falta el corte anterior) '
                              f'y la página no dice «Sin datos»: dice {e.get("total")!r}')
                    continue
                if sem['anterior'] not in portales:
                    aviso(f'no pude leer el corte anterior ({sem["anterior"]}); la semana no se revisó')
                    continue
                if sin_datos:
                    falla(f'{que}: la semana {sem["anterior"]} → {fecha} sí se puede armar y la página dice «Sin datos»')
                    continue
                if red:
                    continue
                anterior = portales[sem['anterior']]
                v = _semana(portal, anterior, rep, solo_m)
                if not v:
                    aviso(f'el corte anterior ({sem["anterior"]}) es de otro año; la semana no se revisó')
                    continue
                comparar(f'{que} (corte menos corte anterior)', monto(e.get('total')), v[0],
                         f'el portal ({fecha} menos {sem["anterior"]})')
                if not contra:
                    comparar(f'{que}: base, año pasado a las mismas fechas', _base(e), v[1], 'el portal')
                    continue
                s2 = semana_de(indice, sem['anterior'])
                if s2['falta']:
                    if etiqueta_base(que, e, False):
                        comparar(f'{que}: base, año pasado a las mismas fechas (no hay semana anterior)', _base(e), v[1], 'el portal')
                    continue
                if s2['anterior'] not in portales:
                    aviso(f'no pude leer el corte del {s2["anterior"]}; la semana anterior no se revisó')
                    continue
                previa = _semana(anterior, portales[s2['anterior']], rep, solo_m)
                if previa and etiqueta_base(que, e, True):
                    comparar(f'{que}: base, la semana anterior ({s2["anterior"]} → {sem["anterior"]}) como periodo anterior',
                             _base(e), previa[0], 'el portal')
                continue
            m = RE_MESES.match(raiz)
            if not m or (m.group(4) and not contra):          # el mes suelto contra el año pasado no entra aquí
                continue
            meses = _meses_del_corte(portal, rep)
            if m.group(1):
                claves = sorted(set(m.group(1).split('+')))
            elif m.group(2):
                a, b = sorted((m.group(2), m.group(3)))
                claves = [k for k in sorted(meses) if a <= k <= b]
            else:
                claves = [m.group(4)]
            faltan = [k for k in claves if k not in meses]
            if faltan or not claves:
                aviso(f'{que}: el corte no trae {", ".join(faltan) or "esos meses"}; no se revisó')
                continue
            if red or sin_datos:
                if sin_datos:
                    falla(f'{que}: el corte sí trae esos meses y la página dice «Sin datos»')
                continue
            v = _suma([meses[k][0] for k in claves], rep, solo_m)
            comparar(f'{que} (suma de los meses)', monto(e.get('total')), v[0], 'el portal')
            if not contra:
                comparar(f'{que}: base, año pasado', _base(e), v[1], 'el portal')
                continue
            previos = meses_previos(portal, rep, claves)
            if etiqueta_base(que, e, bool(previos)):
                if previos:
                    comparar(f'{que}: base, periodo anterior ({"+".join(previos)})', _base(e),
                             _suma([meses[k][0] for k in previos], rep, solo_m)[0], 'el portal')
                else:
                    comparar(f'{que}: base, año pasado (sin periodo anterior comparable)', _base(e), v[1], 'el portal')
        # CHASEP + MEJAB = CHASEP Global, en cada periodo nuevo que traiga las tres redes
        for nombre in sorted(estados):
            raiz, extras = _partir(nombre)
            if extras or not (raiz == 'semana' or RE_MESES.match(raiz)):
                continue
            g, c, mj = (_total(estados, nombre), _total(estados, f'{nombre} · CHASEP'), _total(estados, f'{nombre} · MEJAB'))
            if None not in (g, c, mj):
                comparar(f'{rep}, {nombre}: CHASEP + MEJAB', c + mj, g, 'CHASEP Global', 2.0)
            filas = (estados[nombre] or {}).get('sub') or []
            partes = [monto(x['c'][1]) for x in filas if x['k'] != 'Total']
            tot = [monto(x['c'][1]) for x in filas if x['k'] == 'Total']
            if partes and tot and None not in partes:
                comparar(f'{rep}, {nombre}: suma de subterritorios', sum(partes), tot[0], 'el total', float(len(partes)))

    g, c, m = (_total(compras, 'año a la fecha'), _total(compras, 'año a la fecha · CHASEP'), _total(compras, 'año a la fecha · MEJAB'))
    if bien:
        detalle = ' · '.join(f'{n} {usd(v)}' for n, v in (('CHASEP Global', g), ('CHASEP', c), ('MEJAB', m)) if v is not None)
        lineas.insert(0, f'OK · {fecha} · {bien} revisiones cuadran con el portal (compras del año: {detalle})')
    return lineas


def revisar(foto, portales, indice=None):
    lineas, rojo = [], False
    for e in foto.get('errores_de_pagina') or []:
        lineas.append(f'FALLA · la página tuvo un error: {e}')
        rojo = True
    for fecha in sorted(foto.get('cortes') or {}, reverse=True):
        if fecha not in portales:
            lineas.append(f'AVISO · {fecha} · no pude leer el archivo de ese corte; no se revisó contra el portal')
            continue
        nuevas = revisar_corte(fecha, foto['cortes'][fecha], portales[fecha], portales, indice)
        rojo = rojo or any(x.startswith('FALLA') for x in nuevas)
        lineas += nuevas
    return lineas, rojo


def leer_corte(raiz, fecha):
    return leer_json(raiz, f'data/historial/{fecha}.json')


def leer_json(raiz, ruta):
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
    indice = leer_json(argv[2], 'data/historial/index.json')
    indice = indice if isinstance(indice, list) else None
    # además de los cortes de la foto, los dos de atrás de cada uno: con ellos se arman la semana y la semana anterior
    pedir = set(foto.get('cortes') or {})
    for _ in range(2):
        pedir |= {s['anterior'] for s in (semana_de(indice, f) for f in list(pedir)) if s['anterior']} if indice else set()
    portales = {}
    for fecha in sorted(pedir):
        c = leer_corte(argv[2], fecha)
        if c:
            portales[fecha] = c
    lineas, rojo = revisar(foto, portales, indice)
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
