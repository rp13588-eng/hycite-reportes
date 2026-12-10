# hycite-reportes

## Pruebas del dashboard CHASEP interno (index.html de la raíz)

- `tools/verificar.sh rapido` — pruebas de la lógica (~1 s). Equivale a
  `node --test tests/` (si hay) y `python3 -I -m unittest discover -s tests`.
- `tools/verificar.sh completo` — pruebas + la página local abierta de verdad (todos los cortes del historial; Compras,
  Ventas y Mi red) contra los archivos del portal + mismas cifras que la foto de referencia + copia de `assets/core.js`
  igual a la del repo de Compras + HTML sin internet de la tarjeta + el botón "Quitar todos" de cada filtro de selección
  múltiple + pestaña Crecimiento contra un conteo de distribuidores hecho aparte (escritorio y celular, las tres redes)
  + cuadre con las páginas de Compras y Reporte HyCite.
- `tools/verificar.sh publicado` — lo mismo que `completo`, leyendo el link publicado.
- `tools/verificar.sh referencia` — guarda la foto de la página publicada como referencia.
- `tools/verificar.sh preparar` — instala Playwright en `pruebas/.venv` (solo para los niveles que abren la página).

Los niveles que abren la página dejan `resumen.md`, `foto.json` e imágenes en `pruebas/evidencia/<fecha-hora>-<nivel>/`.
Si a una fuente le falta algo, la verificación avisa y sigue; solo una diferencia real la pone en rojo.

## Bonos y fondo NL: privados

Los bonos y el fondo NL de Alejandro nunca se publican ni se comparten con los equipos: no van en la página, en `data/`, en
el PDF del equipo (`scripts/pdf_reporte.py`, una página) ni en el mensaje al grupo. Van solo en `out/` (no se sube):
`out/privado.json` (lo deja `build_data.py`) y su reporte privado `scripts/mis_bonos.py` → `out/Mis_Bonos_NL_<fecha>.html`
y `.pdf`. `tests/test_sin_bonos_publicos.py` lo vigila.

## Definiciones de red

- **CHASEP Global** = todo: CHASEP + MEJAB.
- **CHASEP** = todos los subterritorios menos MEJAB (incluye Healthy, HLC, Avantra, Impact, Ventures).
  En HyCite es la fila 13588.
- **MEJAB** = MEJAB, Cyclico y Jonphilip. En HyCite es la fila 29365.
- **Subterritorios**: cada uno por separado.
- El total CHASEP (sin MEJAB) debe dar lo mismo en todos los reportes.
