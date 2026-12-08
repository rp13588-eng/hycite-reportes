#!/usr/bin/env python3
"""Foto de las cifras que enseña la página de CHASEP interno, corte por corte.

Abre la página (local o publicada) como la abre Alejandro, recorre cada corte del historial, las pestañas
Compras, Ventas y Mi red, y un juego fijo de filtros; guarda en un JSON lo que se lee en pantalla: total,
variación, semáforo, tablas completas y la gráfica mes a mes. No calcula nada: solo copia lo que la página pinta.
Si la página trae los periodos nuevos (semana, varios meses, rango y "contra el periodo anterior") también los
lee, con el aviso que salga en pantalla y contra qué dice la página que compara.

Sirve para dos cosas:
  1. Antes de un cambio se guarda la foto "antes"; después, `comparar_fotos.py` dice qué cifra cambió.
  2. De ahí sale `pantalla.json` (totales por red) para el cuadre contra el dashboard de Compras.

Uso:  foto.py <url de la página> <salida.json> [--cortes N] [--captura carpeta]
Bonos y Fondo no entran: van cifrados con el PIN de Alejandro y aquí no se abren.
"""
import json
import re
import sys

LEER = r"""
() => {
  const txt = e => (e ? e.innerText.replace(/\s+/g, ' ').trim() : '');
  // cada fila con su clave (el nombre en negritas o, si no hay, la primera celda): así el orden no importa
  const tabla = id => [...document.querySelectorAll('#' + id + ' tbody tr')].map(tr =>
    ({ k: txt(tr.cells[0].querySelector('b')) || txt(tr.cells[0]), c: [...tr.cells].map(txt) }));
  const g = Chart.getChart('chMes');
  const hero = document.querySelector('#resumen .kpi.hero');
  return {
    total: txt(document.querySelector('#resumen .big')),
    variacion: txt(document.querySelector('#resumen .pill')),
    contexto: txt(document.querySelector('#resumen .contexto')),
    datos: [...document.querySelectorAll('#resumen .datos span')].map(txt).filter(Boolean),
    semaforo: [...document.querySelectorAll('#resumen .luz')].map(b => ({ k: b.dataset.sub || txt(b.children[0]), c: [...b.children].map(txt) })),
    avisos: txt(document.getElementById('avisos')),
    sub: tabla('tbSub'), comp: tabla('tbComp'), suc: tabla('tbSuc'), dist: tabla('tbDist'),
    cuenta: txt(document.getElementById('cntDist')),
    mes: g ? { etiquetas: g.data.labels, series: g.data.datasets.map(d => ({ nombre: d.label, valores: d.data })) } : null,
  };
}
"""

# Para los periodos nuevos: el aviso en pantalla y el encabezado de la base ("Año pasado" o "Periodo anterior")
LEER_BASE = r"""
() => {
  const txt = e => (e ? e.innerText.replace(/\s+/g, ' ').trim() : '');
  return { avisos: txt(document.getElementById('avisos')),
           base: txt(document.querySelector('#tbSub thead th:nth-child(3)')).replace(/[↑↓]/g, '').trim() };
}
"""

LEER_RED = r"""
() => {
  const txt = e => (e ? e.innerText.replace(/\s+/g, ' ').trim() : '');
  return {
    resumen: txt(document.getElementById('resumen')),
    premier: [...document.querySelectorAll('#arbol > details > summary')].map(txt),
    subterritorios: [...document.querySelectorAll('#arbol > details > details > summary')].map(txt),
    pendientes: [...document.querySelectorAll('#pendientes tbody tr')].map(tr => [...tr.cells].map(txt)),
  };
}
"""


def esperar_corte(pag, fecha):
    """La página termina de cargar un corte cuando el pie dice su hora y el total ya está pintado."""
    pag.wait_for_function(
        """f => { try { return (typeof D !== 'undefined' && D && D.fecha_corte === f)
                              || document.body.dataset.corte === f; } catch (e) { return false; } }""",
        arg=fecha, timeout=30000)
    pag.wait_for_selector('#resumen .big', timeout=30000)
    quieto(pag)


def quieto(pag):
    """La página avisa mientras lee un corte del historial (la semana lo necesita): se espera a que termine."""
    pag.wait_for_timeout(40)
    pag.wait_for_function('() => !document.body.dataset.ocupado', timeout=30000)


def poner(pag, selector, valor):
    pag.select_option(selector, valor)
    quieto(pag)


def abrir_todo(pag):
    """Compañías y distribuidores completos (los botones 'Ver los N…')."""
    for boton in ('#masComp', '#masDist'):
        if pag.locator(boton).is_visible() and pag.inner_text(boton).startswith('Ver l'):
            pag.click(boton)
    pag.wait_for_timeout(40)


def limpiar(pag):
    pag.click('#limpiar', force=True)
    quieto(pag)


def periodos_nuevos(pag, pestana, out):
    """Semana, varios meses, rango y "contra el periodo anterior". Si la página no los trae, no agrega nada."""
    if not pag.locator('#fMes option[value="semana"]').count():
        return

    def leer(nombre):
        d = pag.evaluate(LEER)
        out[nombre] = {**{k: d[k] for k in ('total', 'variacion', 'contexto', 'datos', 'sub')}, **pag.evaluate(LEER_BASE)}

    def variantes(nombre, redes=True):
        leer(nombre)
        if redes:
            for red in ('CHASEP', 'MEJAB'):
                poner(pag, '#fPrem', red)
                leer(f'{nombre} · {red}')
            poner(pag, '#fPrem', '')
        if pestana == 'compras' and redes:
            pag.click('#segTipo button[data-v="M"]')
            quieto(pag)
            leer(f'{nombre} · solo mercancía')
            pag.click('#segTipo button[data-v="MP"]')
            quieto(pag)
        poner(pag, '#fContra', 'anterior')
        leer(f'{nombre} · contra periodo anterior')
        poner(pag, '#fContra', 'anio')

    limpiar(pag)
    poner(pag, '#fMes', 'semana')
    variantes('semana')
    # meses cerrados que trae el corte (el mes en curso lleva "(al …)" en su botón)
    pildoras = pag.eval_on_selector_all('#mesesPills .mes-pill', 'bs => bs.map(b => [b.dataset.k, b.textContent])')
    cerrados = [k for k, texto in pildoras if '(al' not in texto]
    if len(cerrados) >= 2:
        quiero = cerrados[-2:]
        poner(pag, '#fMes', 'meses')
        for k, _ in pildoras:
            puesto = pag.get_attribute(f'#mesesPills .mes-pill[data-k="{k}"]', 'aria-pressed') == 'true'
            if puesto != (k in quiero):
                pag.click(f'#mesesPills .mes-pill[data-k="{k}"]')
                quieto(pag)
        variantes('meses ' + '+'.join(quiero))
        desde, hasta = cerrados[-3] if len(cerrados) >= 3 else cerrados[0], cerrados[-1]
        poner(pag, '#fMes', 'rango')
        poner(pag, '#fDesde', desde)
        poner(pag, '#fHasta', hasta)
        variantes(f'rango {desde}-{hasta}', redes=False)
    if cerrados:
        ultimo = cerrados[-1]
        opciones = pag.eval_on_selector_all('#fMes option', 'os => os.map(o => o.value)')
        en_curso = any('(al' in texto for _, texto in pildoras)
        valor = ultimo if ultimo in opciones else None if en_curso else 'MTD'    # en el cierre, el mes del corte ya cerró
        if valor:
            poner(pag, '#fMes', valor)
            poner(pag, '#fContra', 'anterior')
            leer(f'mes {ultimo} · contra periodo anterior')
    limpiar(pag)


def foto_pestana(pag, pestana):
    """Juego fijo de filtros de Compras o Ventas. Devuelve {nombre del estado: lo que se lee}."""
    out = {}
    pag.click(f'#tabs button[data-t="{pestana}"]')
    limpiar(pag)
    meses = pag.eval_on_selector_all('#fMes option', 'os => os.map(o => [o.value, o.textContent.trim()])')

    def leer(nombre, completo=True):
        if completo:
            abrir_todo(pag)
        d = pag.evaluate(LEER)
        if not completo:
            d = {k: d[k] for k in ('total', 'variacion', 'contexto', 'datos', 'sub')}
        out[nombre] = d

    leer('mes del corte')
    poner(pag, '#fMes', 'YTD')
    leer('año a la fecha')
    for red in ('CHASEP', 'MEJAB'):
        limpiar(pag)
        poner(pag, '#fPrem', red)
        leer(f'mes del corte · {red}')
        poner(pag, '#fMes', 'YTD')
        leer(f'año a la fecha · {red}')
    limpiar(pag)
    if pestana == 'compras':
        pag.click('#segTipo button[data-v="M"]')
        leer('mes del corte · solo mercancía')
        poner(pag, '#fMes', 'YTD')
        leer('año a la fecha · solo mercancía')
        limpiar(pag)
    for valor, texto in meses:
        if not re.match(r'^\d{6}$', valor):                   # solo los meses; el año, la semana y los demás van aparte
            continue
        poner(pag, '#fMes', valor)
        leer(f'mes {valor}', completo=False)
        poner(pag, '#fPrem', 'CHASEP')
        leer(f'mes {valor} · CHASEP', completo=False)
        poner(pag, '#fPrem', '')
    limpiar(pag)
    periodos_nuevos(pag, pestana, out)
    return out


def foto(url, cuantos=None, captura=None):
    from playwright.sync_api import sync_playwright
    errores = []
    with sync_playwright() as p:
        nav = p.chromium.launch()
        pag = nav.new_page(viewport={'width': 1280, 'height': 900})
        pag.on('pageerror', lambda e: errores.append(str(e)))
        pag.goto(url, wait_until='networkidle', timeout=60000)
        pag.wait_for_selector('#resumen .big', timeout=30000)
        cortes = pag.eval_on_selector_all('#selHist option', 'os => os.map(o => [o.value, o.textContent.trim()])')
        if cuantos:
            cortes = cortes[:cuantos]
        salida = {'url': url, 'cortes': {}}
        for valor, texto in cortes:
            fecha = texto.split(' ')[0]
            pag.select_option('#selHist', valor)
            esperar_corte(pag, fecha)
            c = {'etiqueta': texto, 'pie': pag.inner_text('#foot').strip()}
            for pestana in ('compras', 'ventas'):
                c[pestana] = foto_pestana(pag, pestana)
            pag.click('#tabs button[data-t="red"]')
            pag.wait_for_selector('#arbol details', timeout=10000)
            c['red'] = {'todo': pag.evaluate(LEER_RED)}
            for red in ('CHASEP', 'MEJAB'):
                poner(pag, '#fPrem', red)
                c['red'][red] = pag.evaluate(LEER_RED)
            poner(pag, '#fPrem', '')
            pag.click('#tabs button[data-t="compras"]')
            if captura and valor == '':
                pag.screenshot(path=f'{captura}/chasep-interno-compras.png', full_page=True)
            salida['cortes'][fecha] = c
            print(f'OK · corte {texto}: {sum(len(c[t]) for t in ("compras", "ventas"))} estados leídos')
        nav.close()
    salida['errores_de_pagina'] = errores
    return salida


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    url, destino = argv[1], argv[2]
    cuantos = int(argv[argv.index('--cortes') + 1]) if '--cortes' in argv else None
    captura = argv[argv.index('--captura') + 1] if '--captura' in argv else None
    salida = foto(url, cuantos, captura)
    with open(destino, 'w', encoding='utf-8') as f:
        json.dump(salida, f, ensure_ascii=False, indent=1)
    if salida['errores_de_pagina']:
        print('FALLA · la página tuvo errores:', '; '.join(salida['errores_de_pagina'][:3]))
        return 1
    print(f'FOTO: {len(salida["cortes"])} cortes en {destino}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
