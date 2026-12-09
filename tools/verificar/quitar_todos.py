#!/usr/bin/env python3
"""Prueba en la página real el botón "Quitar todos" de cada filtro de selección múltiple.

  listas    (Compras y CHASEP interno): cada lista desplegable y el semáforo. El botón va apagado sin nada elegido;
            al elegir dos opciones se prende; al tocarlo la lista queda sin marcas, el botón se apaga y la página
            vuelve a enseñar lo mismo que antes de elegir.
  territorios (Reporte HyCite): el botón va junto a los atajos; deja "0 seleccionados" y un atajo lo regresa.

Uso:  quitar_todos.py <listas|territorios> <url de la página> [carpeta para la captura] [nombre de la captura]
Salida: líneas OK / FALLA y `QUITAR TODOS: VERDE` o `QUITAR TODOS: ROJO`. Código 0 = verde, 1 = rojo.
Este archivo es el mismo en reportes-chasep y en hycite-reportes.
"""
import os
import sys

ROTULO = 'Quitar todos'

ESTADO_LISTAS = r"""
() => {
  const txt = e => (e ? (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim() : '');
  return {
    listas: [...document.querySelectorAll('.ms')].filter(m => m.querySelector('.ms-btn')).map(m => ({
      dim: m.dataset.dim, nombre: m.dataset.label, boton: txt(m.querySelector('.ms-btn')),
      quitar: txt(m.querySelector('.ms-quitar')), rotulo: (m.querySelector('.ms-quitar') || {}).ariaLabel || '',
      apagado: !!(m.querySelector('.ms-quitar') || {}).disabled,
      opciones: m.querySelectorAll('.ms-opt input').length, marcadas: m.querySelectorAll('.ms-opt input:checked').length,
      abierta: !m.querySelector('.ms-pop').hidden,
    })),
    sem: (() => { const b = document.querySelector('#semRow .ms-quitar'); return b ? {
      quitar: txt(b), apagado: b.disabled, colores: document.querySelectorAll('#semRow .sem').length,
      prendidos: document.querySelectorAll('#semRow .sem[aria-pressed=true]').length } : null; })(),
    viejos: /Quitar selección/.test(document.body.innerText),
    hash: location.hash.replace(/^#/, ''),
    pagina: txt(document.querySelector('main')).slice(0, 600),
  };
}
"""

ESTADO_TERRITORIOS = r"""
() => {
  const txt = e => (e ? (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim() : '');
  const b = document.querySelector('#presets .ms-quitar');
  return { quitar: txt(b), rotulo: b ? b.ariaLabel : '', apagado: b ? b.disabled : null, cuenta: txt(document.getElementById('selcount')),
           atajo: txt(document.querySelector('#presets .btn.on')), viejo: !!document.querySelector('#presets [data-p=none]'),
           fichas: document.querySelectorAll('#chips .chip').length, hash: location.hash.replace(/^#/, ''),
           tarjetas: [...document.querySelectorAll('#kpis .kpi')].map(txt).join(' | ') };
}
"""


def listas(pag, ok, falla):
    pag.wait_for_selector('.ms .ms-quitar', state='attached', timeout=30000)
    pag.wait_for_function("document.querySelectorAll('.ms .ms-opt input').length > 0", timeout=30000)
    pag.wait_for_timeout(1500)
    antes = pag.evaluate(ESTADO_LISTAS)
    if antes['viejos']:
        falla('todavía sale el rótulo viejo "Quitar selección"')
    if not antes['listas']:
        return falla('la página no tiene listas de selección múltiple')
    for i, l in enumerate(antes['listas']):
        nombre = l['nombre']
        if l['quitar'] != ROTULO or l['rotulo'] != f'{ROTULO}: {nombre}':
            falla(f'{nombre}: el botón dice "{l["quitar"]}" ({l["rotulo"]})'); continue
        if not l['apagado'] or l['marcadas']:
            falla(f'{nombre}: sin nada elegido el botón debería ir apagado'); continue
        if l['opciones'] < 2:
            ok(f'{nombre}: botón apagado; con {l["opciones"]} opción no hay qué elegir'); continue
        campo = pag.locator('.ms').filter(has=pag.locator('.ms-btn')).nth(i)
        campo.locator('.ms-btn').click()
        campo.locator('.ms-opt input').nth(0).check()
        campo.locator('.ms-opt input').nth(1).check()
        pag.wait_for_timeout(400)
        con = pag.evaluate(ESTADO_LISTAS)['listas'][i]
        if con['apagado'] or con['marcadas'] != 2 or con['boton'] == l['boton']:
            falla(f'{nombre}: con dos elegidas el botón no se prendió ({con})'); continue
        if i == 0 and CAPTURA:
            pag.screenshot(path=CAPTURA)
        campo.locator('.ms-quitar').click()
        pag.wait_for_timeout(400)
        pag.keyboard.press('Escape')
        pag.wait_for_timeout(200)
        fin = pag.evaluate(ESTADO_LISTAS)
        d = fin['listas'][i]
        if d['marcadas'] or not d['apagado'] or d['boton'] != l['boton']:
            falla(f'{nombre}: después de "{ROTULO}" quedó {d}')
        elif d['abierta']:
            falla(f'{nombre}: después de "{ROTULO}" la tecla Escape ya no cierra la lista (el foco se perdió)')
        elif fin['pagina'] != antes['pagina'] or fin['hash'] != antes['hash']:
            falla(f'{nombre}: después de "{ROTULO}" la página no volvió a lo de antes')
        else:
            ok(f'{nombre}: apagado sin elegir · prendido con 2 ("{con["boton"]}") · "{ROTULO}" deja "{d["boton"]}" y la página como antes')
    s = antes['sem']
    if s is None:
        return ok('la página no tiene filtro de semáforo')
    if s['quitar'] != ROTULO or not s['apagado']:
        return falla(f'Semáforo: sin color elegido el botón debería decir "{ROTULO}" y estar apagado ({s})')
    pag.locator('#semRow .sem').nth(0).click()
    pag.wait_for_timeout(300)
    pag.locator('#semRow .sem').nth(2).click()
    pag.wait_for_timeout(300)
    con = pag.evaluate(ESTADO_LISTAS)['sem']
    if con['apagado'] or con['prendidos'] != 2:
        return falla(f'Semáforo: con dos colores el botón no se prendió ({con})')
    pag.locator('#semRow .ms-quitar').click()
    pag.wait_for_timeout(400)
    fin = pag.evaluate(ESTADO_LISTAS)
    if fin['sem']['prendidos'] or not fin['sem']['apagado'] or fin['pagina'] != antes['pagina'] or fin['hash'] != antes['hash']:
        return falla(f'Semáforo: después de "{ROTULO}" quedó {fin["sem"]}')
    ok(f'Semáforo: apagado sin elegir · prendido con 2 colores · "{ROTULO}" los suelta y la página queda como antes')


def territorios(pag, ok, falla):
    pag.wait_for_selector('#kpis .kpi', timeout=30000)
    pag.wait_for_selector('#presets .ms-quitar', timeout=30000)
    a = pag.evaluate(ESTADO_TERRITORIOS)
    if a['viejo']:
        falla('todavía está el botón viejo "Limpiar"')
    if a['quitar'] != ROTULO or a['rotulo'] != f'{ROTULO}: Territorios':
        return falla(f'el botón dice "{a["quitar"]}" ({a["rotulo"]})')
    if a['apagado'] or not a['fichas']:
        return falla(f'al abrir hay territorios elegidos: el botón debería ir prendido ({a})')
    pag.locator('#presets .ms-quitar').scroll_into_view_if_needed()
    if CAPTURA:
        pag.screenshot(path=CAPTURA)
    pag.click('#presets .ms-quitar')
    pag.wait_for_timeout(400)
    b = pag.evaluate(ESTADO_TERRITORIOS)
    if not b['apagado'] or b['fichas'] or not b['cuenta'].startswith('0 '):
        return falla(f'después de "{ROTULO}" quedó {b}')
    ok(f'Territorios: de "{a["cuenta"]}" ({a["atajo"]}) a "{b["cuenta"]}", botón apagado')
    pag.click('#presets [data-p="all"]')
    pag.wait_for_timeout(400)
    pag.click('#presets .ms-quitar')
    pag.wait_for_timeout(400)
    c = pag.evaluate(ESTADO_TERRITORIOS)
    if not c['apagado'] or not c['cuenta'].startswith('0 '):
        return falla(f'con México completo, "{ROTULO}" dejó {c}')
    ok('Territorios: también quita todo desde "México completo"')
    pag.click('#presets [data-p="cm"]')
    pag.wait_for_timeout(400)
    d = pag.evaluate(ESTADO_TERRITORIOS)
    if d['apagado'] or d['cuenta'] != a['cuenta'] or d['tarjetas'] != a['tarjetas'] or d['hash'] != a['hash']:
        return falla(f'el atajo no regresó a lo de antes ({d["cuenta"]})')
    ok(f'Territorios: el atajo "{d["atajo"]}" regresa lo de antes, mismas cifras')


CAPTURA = None


def probar(tipo, url):
    from playwright.sync_api import sync_playwright
    lineas, fallas = [], []
    ok = lambda t: lineas.append('OK · ' + t)

    def falla(t):
        lineas.append('FALLA · ' + t); fallas.append(t)

    with sync_playwright() as p:
        nav = p.chromium.launch()
        try:
            pag = nav.new_context(viewport={'width': 1280, 'height': 900}).new_page()
            errores = []
            pag.on('pageerror', lambda e: errores.append(str(e)))
            pag.goto(url, wait_until='load', timeout=60000)
            (listas if tipo == 'listas' else territorios)(pag, ok, falla)
            if errores:
                falla('la página tuvo errores: ' + ' · '.join(errores[:3]))
        except Exception as e:   # noqa: BLE001 — cualquier tropiezo de la página es una falla de la verificación
            falla(f'no se pudo probar: {type(e).__name__}: {str(e).splitlines()[0][:200]}')
        finally:
            nav.close()
    return lineas, fallas


if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] not in ('listas', 'territorios'):
        print(__doc__); sys.exit(2)
    if len(sys.argv) > 3:
        os.makedirs(sys.argv[3], exist_ok=True)
        CAPTURA = os.path.join(sys.argv[3], (sys.argv[4] if len(sys.argv) > 4 else 'quitar-todos') + '.png')
    lineas, fallas = probar(sys.argv[1], sys.argv[2])
    print('\n'.join(lineas))
    print('QUITAR TODOS: ' + ('ROJO' if fallas else 'VERDE'))
    sys.exit(1 if fallas else 0)
