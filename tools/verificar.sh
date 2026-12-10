#!/bin/bash
# Verificación del dashboard CHASEP interno (hycite-reportes). Siempre deja evidencia.
#
#   tools/verificar.sh rapido      Pruebas (node + python). ~1 s. Se corre en cada cambio.
#   tools/verificar.sh completo    Rápido + la página local abierta de verdad: todos los cortes del historial,
#                                  Compras, Ventas y Mi red, contra los archivos del portal; mismas cifras que la
#                                  foto de referencia; la copia de core.js contra la del repo de Compras; el HTML
#                                  sin internet de la tarjeta; y el cuadre con las páginas de Compras y HyCite.
#   tools/verificar.sh publicado   Lo mismo que completo, leyendo el link publicado. Después de publicar.
#   tools/verificar.sh referencia  Toma la foto de la página publicada y la guarda como referencia.
#   tools/verificar.sh preparar    Instala Playwright en pruebas/.venv (solo para los niveles que abren la página).
#
# Evidencia (no se sube al repo): pruebas/evidencia/<fecha-hora>-<nivel>/resumen.md, foto.json e imagen.
# Código de salida: 0 = verde (con o sin avisos) · 1 = rojo. Lo que falta de una fuente avisa y no bloquea.
set -u
cd "$(dirname "$0")/.." || exit 1
RAIZ="$PWD"
NIVEL="${1:-rapido}"
PUBLICADO="${VERIFICAR_URL:-https://rp13588-eng.github.io/hycite-reportes/}"
PUERTO="${VERIFICAR_PUERTO:-8767}"
REFERENCIA="${VERIFICAR_REFERENCIA:-$RAIZ/pruebas/fotos/referencia.json}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

pruebas() {   # 0 = verde · 1 = alguna prueba falla · 3 = no se pudieron correr
  local rc=0
  if ! command -v node >/dev/null 2>&1 || [ ! -x /usr/bin/python3 ]; then
    echo "AVISO · no encontré node o python3: no corrí las pruebas"; return 3
  fi
  if ls tests/*.test.js >/dev/null 2>&1; then
    echo "\$ node --test tests/"
    node --test tests/ 2>&1 | grep -E '^(#|ℹ) (tests|pass|fail) |^not ok|^✖' ; [ "${PIPESTATUS[0]}" = 0 ] || rc=1
  fi
  echo "\$ python3 -I -m unittest discover -s tests"
  /usr/bin/python3 -I -m unittest discover -s tests 2>&1 | tail -4 ; [ "${PIPESTATUS[0]}" = 0 ] || rc=1
  return $rc
}

python_pagina() {   # python que tenga Playwright: el de este clon o el del clon de Compras
  local c
  for c in "${VERIFICAR_PY:-}" "$RAIZ/pruebas/.venv/bin/python" "$HOME/dashboards-chasep/pruebas/.venv/bin/python"; do
    [ -n "$c" ] && [ -x "$c" ] && "$c" -c 'import playwright' 2>/dev/null && { echo "$c"; return 0; }
  done
  return 1
}

case "$NIVEL" in
  rapido)
    salida="$(pruebas)"; rc=$?
    echo "$salida"
    [ -f tools/verificar/core_igual.py ] && /usr/bin/python3 -I tools/verificar/core_igual.py
    [ $rc = 0 ] && { echo "RÁPIDO: VERDE"; exit 0; }
    [ $rc = 3 ] && { echo "RÁPIDO: NO SE PUDO CORRER"; exit 3; }
    echo "RÁPIDO: ROJO"; exit 1 ;;

  preparar)
    /usr/bin/python3 -m venv pruebas/.venv && pruebas/.venv/bin/pip -q install --upgrade pip \
      && pruebas/.venv/bin/pip -q install 'playwright==1.60.0' pillow && pruebas/.venv/bin/playwright install chromium \
      && echo "Listo: pruebas/.venv"
    exit $? ;;

  referencia)
    PY="$(python_pagina)" || { echo "FALLA · no hay Playwright. Corre: tools/verificar.sh preparar"; exit 1; }
    mkdir -p "$(dirname "$REFERENCIA")"
    "$PY" tools/verificar/foto.py "$PUBLICADO" "$REFERENCIA" && echo "Referencia guardada: $REFERENCIA ($(git ls-remote origin main 2>/dev/null | cut -c1-7))"
    exit $? ;;

  completo|publicado) ;;
  *) sed -n '2,13p' "$0"; exit 2 ;;
esac

EVID="$RAIZ/pruebas/evidencia/$(date +%Y-%m-%d_%H%M)-$NIVEL"
mkdir -p "$EVID"
RES="$EVID/resumen.md"
ROJO=0; AVISOS=0
nota() { printf '%s\n' "$*" | tee -a "$RES"; }
bloque() { printf '\n```\n%s\n```\n' "$1" >> "$RES"; printf '%s\n' "$1"; }
paso() {   # paso "<salida>" <código>: la anota y lleva la cuenta de rojos y avisos
  bloque "$1"
  [ "$2" = 0 ] || ROJO=1
  printf '%s' "$1" | grep -q '^AVISO' && AVISOS=1
}

nota "# Verificación $NIVEL · CHASEP interno · $(date '+%Y-%m-%d %H:%M')"
nota ""
nota "- Versión: $(git log -1 --format='%h %s' 2>/dev/null) · rama $(git rev-parse --abbrev-ref HEAD 2>/dev/null)$( [ -n "$(git status --porcelain 2>/dev/null)" ] && echo ' · con cambios sin guardar')"

nota ""; nota "## 1. Pruebas"
salida="$(pruebas)"; rc=$?
bloque "$salida"
case $rc in
  0) nota "Resultado: VERDE" ;;
  3) nota "Resultado: AVISO · no se pudieron correr las pruebas"; AVISOS=1 ;;
  *) nota "Resultado: ROJO"; ROJO=1 ;;
esac

if [ "$NIVEL" = completo ]; then
  URL="http://127.0.0.1:$PUERTO/"
  /usr/bin/python3 -I tools/verificar/servidor.py "$PUERTO" >/dev/null 2>&1 &
  SERVIDOR=$!
  trap 'kill $SERVIDOR 2>/dev/null' EXIT
  for _ in 1 2 3 4 5 6 7 8 9 10; do curl -sf -o /dev/null "$URL" && break; sleep 0.3; done
  FUENTE="$RAIZ"
else
  URL="$PUBLICADO"; FUENTE="$PUBLICADO"
fi
nota "- Página revisada: $URL"

nota ""; nota "## 2. La página abierta: todos los cortes, Compras, Ventas y Mi red"
if PY="$(python_pagina)"; then
  salida="$("$PY" tools/verificar/foto.py "$URL" "$EVID/foto.json" --captura "$EVID" 2>&1)"; paso "$salida" $?
  if [ -f "$EVID/foto.json" ]; then
    nota ""; nota "## 3. Lo que se lee en pantalla contra los cortes del portal"
    salida="$(/usr/bin/python3 -I tools/verificar/revisar_foto.py "$EVID/foto.json" "$FUENTE" --pantalla "$EVID/pantalla.json" 2>&1)"; paso "$salida" $?
    nota ""; nota "## 4. Mismas cifras que la foto de referencia"
    if [ -f "$REFERENCIA" ]; then
      # shellcheck disable=SC2086
      salida="$(/usr/bin/python3 -I tools/verificar/comparar_fotos.py "$REFERENCIA" "$EVID/foto.json" ${VERIFICAR_IGNORAR:-} 2>&1)"; paso "$salida" $?
    else
      nota "AVISO · no hay foto de referencia ($REFERENCIA). Corre: tools/verificar.sh referencia"; AVISOS=1
    fi
  fi
else
  nota "FALLA · no hay Playwright para abrir la página. Corre: tools/verificar.sh preparar"; ROJO=1
fi

nota ""; nota "## 5. Copia de core.js igual a la del repo de Compras"
if [ -f tools/verificar/core_igual.py ]; then
  salida="$(/usr/bin/python3 -I tools/verificar/core_igual.py --publicado 2>&1)"; paso "$salida" $?
else
  nota "Todavía no hay copia de core.js en este repo."
fi

nota ""; nota "## 6. HTML sin internet (el archivo que va en la tarjeta de la app)"
if [ -n "${PY:-}" ]; then
  salida="$("$PY" tools/verificar/sin_internet.py "$URL" "$EVID" 2>&1)"; paso "$salida" $?
else
  nota "AVISO · no hay Playwright: no revisé el HTML sin internet"; AVISOS=1
fi

# El cuadre entre páginas vive en el repo de Compras (tools/verificar/cuadre_pantallas.py): aquí se le da la foto de
# esta corrida y lo último que su verificación leyó de Compras y del Reporte HyCite. Si no está ese clon, avisa.
nota ""; nota "## 6 bis. Botón \"Quitar todos\" en los filtros de selección múltiple"
if [ -n "${PY:-}" ]; then
  salida="$("$PY" tools/verificar/quitar_todos.py listas "$URL" "$EVID" quitar-todos 2>&1)"; paso "$salida" $?
else
  nota "AVISO · no hay Playwright: no revisé el botón"; AVISOS=1
fi

nota ""; nota "## 6 ter. Pestaña Crecimiento: la página contra un conteo de distribuidores hecho aparte"
if [ -n "${PY:-}" ]; then
  salida="$("$PY" tools/verificar/crecimiento.py "$URL" "$FUENTE" "$EVID" 2>&1)"; paso "$salida" $?
else
  nota "AVISO · no hay Playwright: no revisé la pestaña Crecimiento"; AVISOS=1
fi

nota ""; nota "## 7. Cuadre entre páginas: CHASEP interno, Compras y Reporte HyCite"
CLON_COMPRAS="${VERIFICAR_CLON_COMPRAS:-$HOME/dashboards-chasep}"
if [ -f "$CLON_COMPRAS/tools/verificar/cuadre_pantallas.py" ] && [ -f "$EVID/foto.json" ]; then
  P_COMPRAS="$(ls -t "$CLON_COMPRAS"/pruebas/evidencia/*/pantalla.json 2>/dev/null | head -1)"
  P_HYCITE="$(ls -t "$CLON_COMPRAS"/pruebas/evidencia/*/pantalla-hycite.json 2>/dev/null | head -1)"
  nota "- Compras: ${P_COMPRAS:-sin lectura} · Reporte HyCite: ${P_HYCITE:-sin lectura}"
  salida="$(/usr/bin/python3 -I "$CLON_COMPRAS/tools/verificar/cuadre_pantallas.py" --compras "${P_COMPRAS:-no-hay}" --hycite "${P_HYCITE:-no-hay}" --interno "$EVID/foto.json" 2>&1)"; rc=$?
  paso "$salida" $rc
  printf '%s' "$salida" | grep -q 'VERDE CON AVISOS' && AVISOS=1
else
  nota "AVISO · no encontré el clon de Compras ($CLON_COMPRAS) o la foto de esta corrida: no hubo cuadre entre páginas"; AVISOS=1
fi

nota ""; nota "## Resultado"
if [ $ROJO = 1 ]; then nota "**ROJO — no publicar.**"
elif [ $AVISOS = 1 ]; then nota "**VERDE CON AVISOS** (los avisos no bloquean; están arriba)."
else nota "**VERDE**"; fi
nota ""
nota "Evidencia: $EVID"
ls -1 "$EVID" | sed 's/^/  - /' | tee -a "$RES"
exit $ROJO
