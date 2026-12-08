#!/usr/bin/env python3
"""Avisa si la copia de core.js de este repo dejó de ser igual a la del otro repo.

core.js (la base común: redes, filtros, periodos, rankings, semáforos, formato) vive copiada en dos repos para
que cada página funcione sola y sin internet:
    reportes-chasep   assets/compras/core.js     (Compras y Reporte HyCite)
    hycite-reportes   assets/core.js             (CHASEP interno)
Este archivo es el mismo en los dos repos. Compara la copia de aquí contra la del otro clon en esta Mac
(~/dashboards-chasep, ~/dashboards-hycite) y, con --publicado, contra la que está publicada en el otro link.
Solo avisa: una diferencia no bloquea (un cambio en un repo no debe romper el otro), pero hay que copiarla.

Uso:  core_igual.py [--publicado]
"""
import difflib
import hashlib
import os
import sys
import urllib.request

COMPRAS = {'ruta': os.path.join('assets', 'compras', 'core.js'), 'clon': 'dashboards-chasep',
           'url': 'https://rp13588-eng.github.io/reportes-chasep/assets/compras/core.js', 'nombre': 'Compras (reportes-chasep)'}
INTERNO = {'ruta': os.path.join('assets', 'core.js'), 'clon': 'dashboards-hycite',
           'url': 'https://rp13588-eng.github.io/hycite-reportes/assets/core.js', 'nombre': 'CHASEP interno (hycite-reportes)'}


def donde_estoy(raiz, hay=os.path.isfile):
    """Cuál copia es la de este repo y dónde está la otra. None si este repo no tiene copia."""
    for yo, otro in ((COMPRAS, INTERNO), (INTERNO, COMPRAS)):
        mia = os.path.join(raiz, yo['ruta'])
        if hay(mia) and not (yo is INTERNO and hay(os.path.join(raiz, COMPRAS['ruta']))):
            return {'mia': mia, 'otra_local': os.path.join(os.path.expanduser('~'), otro['clon'], otro['ruta']),
                    'otra_url': otro['url'], 'otra_nombre': otro['nombre']}
    return None


def comparar(mia, otra, nombre):
    """Una línea OK o AVISO. `otra` es None si no se pudo leer."""
    if otra is None:
        return f'AVISO · core.js: no pude leer {nombre}; no se comparó'
    a, b = (x.replace(b'\r\n', b'\n').decode('utf-8', 'replace').split('\n') for x in (mia, otra))
    if a == b:
        return f'OK · core.js es igual a {nombre} (sha256 {hashlib.sha256(mia.replace(bytes([13, 10]), bytes([10]))).hexdigest()[:12]})'
    primera = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    distintas = sum(1 for x in difflib.ndiff(a, b) if x[:1] in '+-')
    aqui = (a[primera] if primera < len(a) else '(no existe)').strip()[:90]
    return (f'AVISO · core.js DIFIERE de {nombre}: {distintas} líneas distintas, la primera es la línea {primera + 1} '
            f'(aquí: {aqui!r}). Copia la versión buena al otro repo y corre sus pruebas.')


def leer(ruta):
    try:
        if ruta.startswith('http'):
            with urllib.request.urlopen(ruta, timeout=20) as r:
                return r.read()
        with open(ruta, 'rb') as f:
            return f.read()
    except Exception:
        return None


def main(argv):
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    yo = donde_estoy(raiz)
    if not yo:
        print('AVISO · este repo todavía no tiene copia de core.js')
        return 0
    mia = leer(yo['mia'])
    if os.path.isfile(yo['otra_local']):
        print(comparar(mia, leer(yo['otra_local']), f"la del clon de {yo['otra_nombre']}"))
    elif '--publicado' not in argv:
        print(f"AVISO · core.js: no está el otro clon ({yo['otra_local']}); usa --publicado para comparar con el link")
    if '--publicado' in argv:
        print(comparar(mia, leer(yo['otra_url']), f"la publicada de {yo['otra_nombre']}"))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
