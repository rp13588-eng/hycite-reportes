#!/usr/bin/env python3
"""El HTML sin internet de CHASEP interno: el archivo que la tarea manda en la tarjeta de la app.

  sin_internet.py <link de la página> <carpeta de evidencia>

1. Arma el archivo con el mismo guion que la tarea: `autocontenido.py <link> <salida.html>`. El guion es de
   chasep-app (variable VERIFICAR_AUTOCONTENIDO o ~/chasep-app/tools/); si no está, avisa y no bloquea.
2. Lo abre con la red cortada y compara todas las cifras en dólares que enseña contra las de la página.
   Así se nota si un archivo del que depende la página (assets/core.js, la gráfica) no quedó adentro.
Última línea: SIN INTERNET: VERDE | ROJO, o una línea que empieza con AVISO. Código 1 solo en rojo.
"""
import asyncio
import os
import re
import subprocess
import sys
import urllib.parse

CHROME_MAC = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
ESPERA = 240


def cifras(texto):
    return re.findall(r"-?\$[\d,]+(?:\.\d+)?", texto or "")


def donde_autocontenido(entorno=None, hay=os.path.isfile):
    entorno = os.environ if entorno is None else entorno
    for c in (entorno.get("VERIFICAR_AUTOCONTENIDO"), os.path.expanduser("~/chasep-app/tools/autocontenido.py")):
        if c and hay(c):
            return c
    return None


def comparar(pagina, archivo, errores, pedidos):
    """→ (ok, texto). Rojo si el archivo no enseña las mismas cifras que la página o truena con la red cortada."""
    nota = ""
    if pedidos:
        sitios = sorted({urllib.parse.urlsplit(u).netloc for u in pedidos})
        nota = f" Con la red cortada intentó pedir {len(pedidos)} cosa(s) a {', '.join(sitios)}; no las necesitó."
    if errores:
        return False, f"con la red cortada la página marca error: {errores[0][:200]}"
    if not pagina:
        return False, "la página no enseñó ninguna cifra: no hay contra qué comparar"
    if not archivo:
        return False, f"con la red cortada el archivo no enseña cifras (la página enseña {len(pagina)})"
    if pagina != archivo:
        i = next((k for k, (a, b) in enumerate(zip(pagina, archivo)) if a != b), min(len(pagina), len(archivo)))
        a = pagina[i] if i < len(pagina) else "nada"
        b = archivo[i] if i < len(archivo) else "nada"
        return False, (f"la página enseña {len(pagina)} cifras y el archivo {len(archivo)}; la primera distinta es la "
                       f"número {i + 1}: {a} en la página y {b} en el archivo")
    return True, f"con la red cortada enseña las mismas {len(pagina)} cifras que la página.{nota}"


async def leer(nav, destino, cortar, png=None):
    ctx = await nav.new_context(viewport={"width": 1280, "height": 1400})
    pedidos, errores = [], []
    if cortar:
        async def fuera(ruta):
            pedidos.append(ruta.request.url)
            await ruta.abort()
        await ctx.route(re.compile(r"^https?://"), fuera)
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errores.append(str(e)))
    await pg.goto(destino)
    await pg.wait_for_timeout(4000)
    texto = await pg.evaluate("document.body.innerText")
    if png:
        await pg.screenshot(path=png)
    await ctx.close()
    return cifras(texto), errores, pedidos


async def main(url, carpeta):
    guion = donde_autocontenido()
    if not guion:
        print("AVISO · HTML sin internet: no encontré autocontenido.py (es de chasep-app); no lo revisé")
        return 0
    os.makedirs(carpeta, exist_ok=True)
    out = os.path.join(carpeta, "CHASEP_interno_sin-internet.html")
    entorno = dict(os.environ)
    if not entorno.get("CHROME") and os.path.isfile(CHROME_MAC):
        entorno["CHROME"] = CHROME_MAC      # el Chromium de Playwright no termina el modo que usa autocontenido.py
    try:
        r = subprocess.run([sys.executable, guion, url, out], capture_output=True, text=True, timeout=ESPERA, env=entorno)
        ultima = (r.stdout.strip().splitlines() or [r.stderr.strip()[-200:]])[-1]
        rc = r.returncode
    except subprocess.TimeoutExpired:
        rc, ultima = 1, f"no terminó en {ESPERA} s"
    if rc != 0 or not ultima.startswith("OK ") or not os.path.isfile(out):
        print(f"FALLA · HTML sin internet: autocontenido.py no terminó en \"OK …\" (código {rc}): {ultima[:200]}")
        print("SIN INTERNET: ROJO")
        return 1
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        nav = await p.chromium.launch()
        pagina, _, _ = await leer(nav, url, False)
        archivo, errores, pedidos = await leer(nav, "file://" + os.path.abspath(out), True,
                                               os.path.join(carpeta, "CHASEP_interno_sin-internet.png"))
        await nav.close()
    ok, texto = comparar(pagina, archivo, errores, pedidos)
    print(f"{'OK' if ok else 'FALLA'} · HTML sin internet ({os.path.getsize(out) // 1024} KB): {texto}")
    print("SIN INTERNET: " + ("VERDE" if ok else "ROJO"))
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(asyncio.run(main(sys.argv[1], sys.argv[2])))
