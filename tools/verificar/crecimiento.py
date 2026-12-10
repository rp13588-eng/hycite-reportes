#!/usr/bin/env python3
"""Pestaña Crecimiento de CHASEP interno: lo que enseña la página contra un conteo hecho aparte, aquí, en Python.

Cuenta otra vez, sin la base común, desde data/crecimiento.json y la red de cada distribuidor en data/latest.json:
  - con compra en el mes = compra neta (mercancía + premiums + otros) mayor que cero;
  - activos = con compra en ese mes o en los dos anteriores (si falta uno de esos meses, no hay cifra);
  - por año = distribuidores distintos con compra en el año.
Revisa en la página (escritorio y celular): la tabla mes por mes, el resumen de arriba con CHASEP Global, CHASEP y
MEJAB, la tabla por año, que CHASEP + MEJAB = CHASEP Global en cada mes y que los meses que faltan se avisan.

Uso:  crecimiento.py <url de la página> <carpeta o url de donde leer data/> [carpeta para capturas]
Salida: líneas OK / AVISO / FALLA y `CRECIMIENTO: VERDE` o `CRECIMIENTO: ROJO`. Código 0 = verde, 1 = rojo.
"""
import json
import os
import re
import sys
import urllib.request

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre']
RAICES = {'13588': 'CHASEP', '29365': 'MEJAB'}


def leer(fuente, ruta):
    if re.match(r'^https?://', fuente):
        with urllib.request.urlopen(fuente.rstrip('/') + '/' + ruta + '?v=verificar', timeout=60) as r:
            return json.loads(r.read().decode('utf-8'))
    with open(os.path.join(fuente, ruta), encoding='utf-8') as f:
        return json.load(f)


def menos(k, n):
    t = int(k[:4]) * 12 + int(k[4:]) - 1 - n
    return f'{t // 12}{t % 12 + 1:02d}'


def conteo_aparte(crec, corte):
    """{mes: {'mes': {global, CHASEP, MEJAB}, 'activos': {...} | None}} y {año: {...}} contados aquí."""
    D = corte.get('distribuidores', {})
    padres = {i: v[1] for i, v in crec.get('dist', {}).items()}

    def red(i):
        d = D.get(i) or {}
        if d.get('pr') in ('CHASEP', 'MEJAB'):
            return d['pr']
        cur, vistos = i, set()
        while cur and cur not in vistos:
            if cur in RAICES:
                return RAICES[cur]
            vistos.add(cur)
            cur = (D.get(cur) or {}).get('p') or padres.get(cur) or ''
        return 'sin'

    def cuenta(ids):
        c = {'global': len(ids), 'CHASEP': 0, 'MEJAB': 0, 'sin': 0}
        for i in ids:
            c[red(i)] += 1
        return c

    M = crec['meses']
    con = {k: {str(r[0]) for r in f if r[1] + r[2] + r[3] > 0.005} for k, f in M.items()}
    serie = {}
    for k in M:
        ventana = [menos(k, j) for j in range(3)]
        act = set().union(*(con[x] for x in ventana)) if all(x in con for x in ventana) else None
        serie[k] = {'mes': cuenta(con[k]), 'activos': cuenta(act) if act is not None else None}
    anios = {}
    for k in M:
        anios.setdefault(int(k[:4]), set()).update(con[k])
    return serie, {y: cuenta(s) for y, s in anios.items()}


LEER_PAGINA = r"""
() => {
  const t = e => (e ? e.innerText.replace(/\s+/g, ' ').trim() : '');
  return {
    big: t(document.querySelector('.kpi.hero .big')), contexto: t(document.querySelector('.kpi.hero .contexto')),
    avisos: t(document.getElementById('avisos')),
    meses: [...document.querySelectorAll('#tbCrecMes tbody tr')].map(r => [...r.cells].map(c => t(c))),
    anios: [...document.querySelectorAll('#tbCrecAnio tbody tr')].map(r => [...r.cells].map(c => t(c))),
    ancho: document.documentElement.scrollWidth, vista: innerWidth,
  };
}
"""


def numeros(celda):
    """'126 (87 · 39)' -> (126, 87, 39); '—' -> None."""
    n = [int(x) for x in re.findall(r'-?\d+', celda)]
    return tuple(n) if n else None


def probar(url, fuente, carpeta):
    from playwright.sync_api import sync_playwright
    lineas, fallas = [], []
    ok = lambda t: lineas.append('OK · ' + t)   # noqa: E731
    aviso = lambda t: lineas.append('AVISO · ' + t)   # noqa: E731

    def falla(t):
        lineas.append('FALLA · ' + t); fallas.append(t)

    crec, corte = leer(fuente, 'data/crecimiento.json'), leer(fuente, 'data/latest.json')
    serie, anios = conteo_aparte(crec, corte)
    ks = sorted(serie)
    ult = max(k for k in ks if serie[k]['activos'])
    faltan = []
    k = ks[0]
    while k < ks[-1]:
        if k not in serie:
            faltan.append(k)
        k = menos(k, -1)
    ok(f'histórico: {len(ks)} meses de {ks[0]} a {ks[-1]}; último mes con activos {ult}'
       + (f'; faltan {", ".join(faltan)}' if faltan else ''))
    # CHASEP + MEJAB (+ sin red) = CHASEP Global en el conteo aparte
    malos = [k for k in ks for q in ('mes', 'activos') if serie[k][q]
             and serie[k][q]['CHASEP'] + serie[k][q]['MEJAB'] + serie[k][q]['sin'] != serie[k][q]['global']]
    (falla if malos else ok)('CHASEP + MEJAB + sin red = CHASEP Global en todos los meses' + (f': no cuadra en {malos[:5]}' if malos else ''))
    sinred = sum(1 for k in ks if serie[k]['activos'] and serie[k]['activos']['sin'])
    if sinred:
        aviso(f'{sinred} meses tienen activos sin red (no están en la hoja ni cuelgan de 13588 o 29365)')

    base = url.split('#')[0]
    with sync_playwright() as p:
        nav = p.chromium.launch()
        try:
            for nombre, vp in (('escritorio', {'width': 1280, 'height': 900}), ('celular', {'width': 375, 'height': 812})):
                for red in ('', 'CHASEP', 'MEJAB'):
                    pag = nav.new_context(viewport=vp).new_page()
                    errores = []
                    pag.on('pageerror', lambda e: errores.append(str(e)))
                    pag.goto(base + '#tab=crec' + ('&red=' + red if red else ''), wait_until='load', timeout=60000)
                    pag.wait_for_selector('#tbCrecMes tbody tr', timeout=30000)
                    L = pag.evaluate(LEER_PAGINA)
                    r = red or 'global'
                    et = f'{nombre} · {red or "CHASEP Global"}'
                    if errores:
                        falla(f'{et}: la página tuvo errores: ' + ' · '.join(errores[:3]))
                    espera = serie[ult]['activos'][r]
                    got = numeros(L['big'])
                    (ok if got and got[0] == espera else falla)(f'{et}: resumen {L["big"]!r}, contado aparte {espera} activos en {ult}')
                    if not red:
                        for q in ('CHASEP', 'MEJAB'):
                            m = re.search(q + r': (\d+)', L['contexto'])
                            (ok if m and int(m.group(1)) == serie[ult]['activos'][q] else falla)(
                                f'{et}: línea de redes {q} {m.group(1) if m else "no está"}, contado aparte {serie[ult]["activos"][q]}')
                    mal = []
                    vistos = 0
                    for fila in L['meses']:
                        nm, anio = fila[0].lower().split()[0], fila[0].split()[-1]
                        k = f'{anio}{MESES.index(nm) + 1:02d}'
                        if k not in serie:
                            if 'Sin datos' not in ' '.join(fila):
                                mal.append(f'{k} no está en el histórico y la página enseña cifras')
                            continue
                        vistos += 1
                        a, m = numeros(fila[1]), numeros(fila[4])
                        sa, sm = serie[k]['activos'], serie[k]['mes']
                        if (a[0] if a else None) != (sa[r] if sa else None):
                            mal.append(f'{k} activos {a} vs {sa[r] if sa else None}')
                        if m[0] != sm[r]:
                            mal.append(f'{k} con compra {m} vs {sm[r]}')
                        if not red:
                            for x, s in ((a, sa), (m, sm)):
                                if x and len(x) == 3 and (x[1] != s['CHASEP'] or x[2] != s['MEJAB'] or x[1] + x[2] + s['sin'] != x[0]):
                                    mal.append(f'{k} CHASEP · MEJAB {x} vs {s}')
                    (falla if mal else ok)(f'{et}: tabla mes por mes, {vistos} meses iguales al conteo aparte'
                                           + (': ' + '; '.join(mal[:6]) if mal else ''))
                    malA = []
                    for fila in L['anios']:
                        y = int(re.match(r'\d{4}', fila[0]).group(0))
                        if numeros(fila[2])[0] != anios[y][r]:
                            malA.append(f'{y}: {fila[2]} vs {anios[y][r]}')
                    (falla if malA else ok)(f'{et}: tabla por año ({len(L["anios"])} años)' + (': ' + '; '.join(malA) if malA else ''))
                    if faltan and red == '':
                        (ok if 'Faltan meses' in L['avisos'] else falla)(f'{et}: avisa los meses que faltan')
                    if nombre == 'celular' and L['ancho'] > L['vista'] + 2:
                        falla(f'{et}: la página se sale de la pantalla ({L["ancho"]} px en {L["vista"]} px)')
                    if carpeta and not red:
                        pag.screenshot(path=os.path.join(carpeta, f'crecimiento-{nombre}.png'), full_page=True)
                    pag.context.close()
        except Exception as e:   # noqa: BLE001 — cualquier tropiezo de la página es una falla de la verificación
            falla(f'no se pudo probar: {type(e).__name__}: {str(e).splitlines()[0][:200]}')
        finally:
            nav.close()
    return lineas, fallas


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(2)
    carpeta = sys.argv[3] if len(sys.argv) > 3 else ''
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    lineas, fallas = probar(sys.argv[1], sys.argv[2], carpeta)
    print('\n'.join(lineas))
    print('CRECIMIENTO: ' + ('ROJO' if fallas else 'VERDE'))
    sys.exit(1 if fallas else 0)
