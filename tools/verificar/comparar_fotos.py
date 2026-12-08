#!/usr/bin/env python3
"""Compara dos fotos de la página (las saca foto.py) y dice qué cifra cambió y dónde.

Una "cifra" es cualquier número que se lee en pantalla: montos, porcentajes, conteos (7/13) y años. Si entre una
foto y otra solo cambia el texto que acompaña a la cifra (un nombre, una flecha), se anota aparte y no cuenta
como diferencia. El orden de las filas de una tabla tampoco cuenta: cada fila se busca por su nombre o número.

Uso:  comparar_fotos.py <antes.json> <despues.json> [--ignorar <trozo de la clave>]… [--tolerancia 1] [--todo]
--tolerancia 1 anota aparte (sin contarlo como diferencia) un monto que cambia en $1 por redondeo.
Sale con 0 si ninguna cifra cambió, faltó ni sobró; con 1 si hubo diferencias.
"""
import json
import re
import sys

RE_CIFRA = re.compile(r'[-+]?\$?\d[\d,]*(?:\.\d+)?(?:/\d+)?%?')
REDES = (('CHASEP Global', 'año a la fecha'), ('CHASEP', 'año a la fecha · CHASEP'), ('MEJAB', 'año a la fecha · MEJAB'))


def cifras(texto):
    return [c.lstrip('+') for c in RE_CIFRA.findall(str(texto))]


def _poner(plano, clave, valor):
    k, n = clave, 1
    while k in plano:
        n += 1
        k = f'{clave} #{n}'
    plano[k] = valor


def _campo(plano, base, valor):
    if isinstance(valor, str):
        _poner(plano, base, valor)
    elif isinstance(valor, dict) and 'series' in valor:            # gráfica mes a mes
        for s in valor['series']:
            for etq, v in zip(valor.get('etiquetas') or [], s['valores']):
                _poner(plano, f"{base} / {s['nombre']} / {etq}", f'{float(v or 0):.2f}')
    elif isinstance(valor, dict):
        for k, v in valor.items():
            _campo(plano, f'{base} / {k}', v)
    elif isinstance(valor, list):
        usadas = {}
        for i, x in enumerate(valor):
            if isinstance(x, dict) and 'c' in x:                    # fila de tabla: {k: nombre, c: [celdas]}
                fila, celdas = str(x.get('k')), x['c']
            elif isinstance(x, list):                               # fila sin clave: la primera celda la nombra
                fila, celdas = (str(x[0]) if x else str(i)), x
            else:
                _campo(plano, f'{base} / {i}', x)
                continue
            usadas[fila] = usadas.get(fila, 0) + 1
            if usadas[fila] > 1:
                fila = f'{fila} #{usadas[fila]}'
            for j, celda in enumerate(celdas):
                plano[f'{base} / {fila} / {j}'] = str(celda)


def aplanar(foto):
    """{ 'corte / pestaña / estado / campo [/ fila / columna]': texto en pantalla }"""
    plano = {}
    for corte, c in (foto.get('cortes') or {}).items():
        for pestana, estados in c.items():
            if not isinstance(estados, dict):
                continue
            for estado, datos in estados.items():
                for campo, valor in (datos or {}).items():
                    if valor is not None:
                        _campo(plano, f'{corte} / {pestana} / {estado} / {campo}', valor)
    return plano


def _es_redondeo(ca, cd, tolerancia):
    """Mismas cifras salvo montos en dólares que difieren en `tolerancia` o menos (la suma exacta acaba en .50)."""
    if not tolerancia or len(ca) != len(cd):
        return False
    for x, y in zip(ca, cd):
        if x == y:
            continue
        if '$' not in x or '$' not in y or '%' in x or '/' in x or '%' in y or '/' in y:
            return False
        val = lambda t: float(t.replace('$', '').replace(',', ''))
        if abs(val(x) - val(y)) > tolerancia + 1e-9:
            return False
    return True


def comparar(antes, despues, ignorar=(), tolerancia=0):
    a, d = aplanar(antes), aplanar(despues)
    fuera = lambda k: any(t in k for t in ignorar)
    r = {'iguales': 0, 'distintas': [], 'redondeo': [], 'textos': [], 'faltan': [], 'sobran': []}
    for k, va in a.items():
        if fuera(k):
            continue
        if k not in d:
            r['faltan'].append(k)
        elif cifras(va) != cifras(d[k]):
            r['redondeo' if _es_redondeo(cifras(va), cifras(d[k]), tolerancia) else 'distintas'].append((k, va, d[k]))
        elif va != d[k]:
            r['textos'].append((k, va, d[k]))
        else:
            r['iguales'] += 1
    r['sobran'] = [k for k in d if k not in a and not fuera(k)]
    return r


def totales_por_red(foto, pestana='compras'):
    """Total del año a la fecha de cada red, del corte más nuevo de la foto (para el cuadre con Compras)."""
    corte = max(foto['cortes'])
    estados = foto['cortes'][corte][pestana]
    out = {'corte': corte}
    for red, estado in REDES:
        if estado in estados:
            n = cifras(estados[estado]['total'])
            out[red] = float(n[0].replace('$', '').replace(',', '')) if n else None
    return out


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    antes, despues = (json.load(open(p, encoding='utf-8')) for p in argv[1:3])
    ignorar = tuple(argv[i + 1] for i, x in enumerate(argv) if x == '--ignorar')
    todo = '--todo' in argv
    tolerancia = float(argv[argv.index('--tolerancia') + 1]) if '--tolerancia' in argv else 0
    r = comparar(antes, despues, ignorar, tolerancia)
    print(f"Cifras iguales: {r['iguales']:,} · distintas: {len(r['distintas'])} · faltan: {len(r['faltan'])} · "
          f"sobran: {len(r['sobran'])} · cambios de puro texto: {len(r['textos'])}"
          + (f" · $1 de redondeo: {len(r['redondeo'])}" if tolerancia else ''))
    tope = None if todo else 25
    for nombre in ('distintas', 'faltan', 'sobran'):
        for x in r[nombre][:tope]:
            print(f'  {nombre.upper()} · ' + (f'{x[0]}: {x[1]!r} → {x[2]!r}' if isinstance(x, tuple) else x))
        if tope and len(r[nombre]) > tope:
            print(f'  … y {len(r[nombre]) - tope} más en {nombre} (usa --todo)')
    mal = bool(r['distintas'] or r['faltan'] or r['sobran'])
    print('FOTOS: ' + ('HAY DIFERENCIAS' if mal else 'MISMAS CIFRAS'))
    return 1 if mal else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
