# Proceso de actualización — Reportes Hycite CHASEP 13588

Dashboard: https://rp13588-eng.github.io/hycite-reportes/

## Cuándo corre
- **Semanal**: domingo ~9 pm (CDMX). Periodo `CURRENT` (mes y año a la fecha). `--tipo semanal`.
- **Cierre de mes**: día 1 de cada mes ~11 am. Periodo = mes recién cerrado `AAAAMM` (ej. 202610). `--tipo cierre`.

## Requisitos
- Chrome de la Mac mini = deviceId `a020add6-d2e4-434e-8d09-8a2a675c88f3` (si hay varios Chrome conectados, select_browser con ese).
- La tarea programada necesita acceso a la carpeta `~/Downloads/Hycite` (permiso de carpeta en la Mac).
- Mac mini encendida, Chrome abierto con la extensión Claude in Chrome y una pestaña de distributors.hycite.com con sesión iniciada.
- LaunchAgent `com.chasep.hycite-keepalive` recarga la pestaña cada 9 min (~/Claude/hycite-keepalive).
- Chrome: "Descargas automáticas" permitidas para distributors.hycite.com.
- Si el portal pide login (auth.hycite.com): NO escribir credenciales. Avisar a Alejandro y detenerse.

## Pasos
1. Chrome: abrir pestaña nueva en https://distributors.hycite.com (cerrar el modal de mensajes con "No").
2. En cada página pegar `scripts/extract.js` (define `IR`, `R`, `D`); tras cada `IR(...)` esperar ~7 s y volver a pegarlo.

| Paso | Página (`IR`) | Acción | Archivo |
|---|---|---|---|
| a | `Territory Purchases` | `R('MTD',P)` → esperar 8 s → `D('compras_MTD')`; `R('YTD',P)` → 10 s → `D('compras_YTD')` | compras |
| b | `Territory Volume` | igual → `D('ventas_MTD')`, `D('ventas_YTD')` | ventas |
| c | `Monthly Overrides` | `D('bonos')` (50 registros/página) | bonos |
| d | `Estimated Monthly Overrides` | `D('bono_estimado')` | bono estimado |
| e | `Network Leader Meeting Fund` | `D('fondo_nl')` | fondo |
| f | `Monthly Overrides` | `BONOS(3)` (cierre: 3; semanal: 1) → esperar ~20 s, revisar `window.__st` | `bono_AAAAMM.pdf` (estado de cuenta de bonos, MXN) |
| h | `Territory Purchases` y `Territory Volume` | `SERIE('compras_meses', [meses cerrados del año])` y `SERIE('ventas_meses', [...])` → ~10 s por mes; revisar `window.__se`. El build valida que la suma de meses + mes en curso = año a la fecha | `hycite_compras_meses.json`, `hycite_ventas_meses.json` |
| g | `TD Meeting Fund Payments` | `MOVS()` → esperar ~60 s, revisar `window.__fp` | `hycite_fondo_movimientos.json` (reembolsos y cancelaciones) |

`P` = `'CURRENT'` (semanal) o `'AAAAMM'` (cierre). Verificar que `meta.filas` > 0 y rango/periodo correctos.

3. Mac (osascript): `mkdir -p ~/Downloads/Hycite/<fecha> && mv ~/Downloads/hycite_*.json ~/Downloads/bono_*.pdf ~/Downloads/Hycite/<fecha>/`
4. Subir los 7 JSON al contenedor (device_stage_files) y correr:
   `python3 -I scripts/build_data.py --dir <carpeta> --fecha <AAAA-MM-DD> --tipo semanal|cierre`
   y luego `python3 -I scripts/parse_bonos.py <carpeta>` (lee los PDF de bonos; valida que el detalle por distribuidor cuadre con el resumen;
   deja `out/bonos_detalle.json`, privado).
   El script valida que la suma de distribuidores cuadre con el total del territorio (tolerancia $1) y que el saldo del fondo cuadre mes a mes.
   Los bonos y el fondo NL NO entran a `data/` (lo que publica GitHub Pages): van solo a `out/privado.json`, que no se sube.
5. Commit + push a `main` (GitHub Pages publica solo). Solo `data/`: nunca `out/`.
6. PDF del equipo: `python3 -I scripts/pdf_reporte.py` → `out/Reporte_Hycite_CHASEP_<fecha>[_cierre].pdf` (carta, 1 página: compras, ventas y subterritorios) y `out/resumen.txt`. Sin bonos ni fondo NL.
   `python3 -I scripts/pdf_reporte.py --linea` imprime solo la línea de las tres redes del corte para la tarjeta: compras del año a la fecha con premiums contra el año anterior ("CHASEP Global al 7 dic: $… (±x%) · CHASEP: … · MEJAB: …"; en un cierre, "CHASEP Global ene-nov: …"). `--linea-mes` imprime la del mes del corte (en un cierre, el mes cerrado contra el mismo mes del año anterior: "CHASEP Global nov: …"). No usan Playwright ni escriben nada. Si las redes no suman CHASEP Global terminan con ERROR.
6 bis. Reporte privado de Alejandro: `python3 -I scripts/mis_bonos.py` → `out/Mis_Bonos_NL_<fecha>.html` (abre sin internet) y
   `out/Mis_Bonos_NL_<fecha>.pdf`: bonos mensuales, estimado, acumulado del año, fondo NL, reembolsos del año, bonos por concepto
   (si `parse_bonos.py` dejó `out/bonos_detalle.json`), comparativo por año (mismo tramo ene–<último mes pagado> y año
   completo) y los avisos de validación del corte. El HTML trae además "Haz tus cuentas" (solo en pantalla, sin internet;
   código en `scripts/mis_bonos_cuentas.js`): rango de meses o atajos, suma de bonos o entradas/salidas/saldo del fondo
   contra el mismo periodo del año anterior. Imprime un JSON con `html`, `pdf`,
   `kpi` (una línea: "Bono <mes>: $… MXN · Fondo NL: $… MXN") y `pie` (resumen de bonos y fondo). `--kpi` imprime solo la línea;
   `--sin-pdf` arma solo el HTML. Si falta `out/privado.json` se detiene sin escribir nada. Nunca se sube ni se manda a un grupo.
7. WhatsApp (siempre, semanal y cierre): un mensaje de texto al grupo "Reporte crecimiento Hycite" (120363431292937289@g.us): compras y ventas USD mes/año vs año anterior + subterritorios >10% abajo + link. Los bonos y el fondo NL ya no van al grupo ni a ningún equipo. Revisar antes que no se haya enviado ya ese corte.
   Entrega del PDF: device_commit_files a `~/Downloads/Hycite/<carpeta del corte>/`, copiar con osascript a `~/.local/share/whatsapp-mcp/outbox/` y send_file al chat propio de Alejandro (12108151417@s.whatsapp.net) con el resumen como caption. Solo a Alejandro.

## Un corte viejo que faltó en el historial
Solo cuando Alejandro lo pida, y con los archivos que se bajaron ese día (carpeta `~/Downloads/Hycite/<carpeta>`):
`python3 -I scripts/build_data.py --dir <carpeta> --fecha <AAAA-MM-DD> --tipo semanal|cierre --solo-historial`
- Deja el corte en `data/historial/<fecha>.json` y en `data/historial/index.json`. No toca `data/latest.json` ni
  `out/privado.json`, que son del corte vigente. Si la fecha no es anterior a la del corte vigente, se detiene sin escribir.
- No se corre `parse_bonos.py` ni `pdf_reporte.py` para ese corte.
- La estructura (subterritorio, compañía) es la de la hoja de hoy, como en cualquier corte que se vuelve a armar.

## Dashboard
- Descargar (botón arriba): el usuario escoge secciones de la pestaña actual → imagen para WhatsApp (1080 px, una por sección; en el celular abre compartir) o PDF carta. Respeta los filtros puestos.

## Datos
- Compras: mercancía (Merch), premiums (Prem) y misc, USD, actual y año anterior, propias del distribuidor. Dashboard: "Mercancía + premiums" (default) o "Solo mercancía".
- Ventas: volumen USD.
- Bonos y fondo (solo en el reporte privado): MXN (con USD al TC del portal).
- Subterritorio: `data/organigrama.json`; distribuidores nuevos heredan el de su patrocinador (árbol del portal, `ParentEntityCode`).
- Crecimiento de distribuidores: `data/crecimiento.json` guarda, mes por mes, las compras de cada distribuidor tal cual del portal.
  `build_data.py` lo actualiza solo en cada corte con `hycite_compras_meses.json` (no hay paso nuevo en la tarea). Activos =
  con compra en el mes o en los dos anteriores; con compra = compra neta mayor que cero. Un mes que falta no se rellena.
  Para rellenar meses viejos (una vez): bajar `SERIE('compras_meses', [...])` de esos meses y correr
  `python3 -I scripts/crecimiento.py --fecha AAAA-MM-DD <archivos>`.

## Estructura de la red (fuente oficial)
- Hoja de Google **DISTRUBUCIONES CHASEP & MEJAB** (pestañas CHASEP, MEJAB, BAJAS). `scripts/estructura.py` la baja sola (export CSV).
- Compañía: columna COMPAÑÍA; si ese nombre cuenta a otro, se sube hasta el que se cuenta a sí mismo. Ximena Mejía es compañía propia. Pablo Partida → Alejandro Alcalá.
- Premier por subterritorio (Abdul 29365 cuenta en MEJAB).
- En el portal pero no en la hoja = baja (historial al subterritorio/compañía de su patrocinador). Si compró en el mes = aviso "falta en tu hoja".
- Niveles del portal: TD = Director de Territorio, L1–L4 = Distribuidor por nivel de precio, JV = Junior. Niveles de la hoja: PNL, ROYAL, BLUE, N1–N4, DJ.

## Bonos y fondo NL (privados de Alejandro)
- Nunca se publican ni se comparten con los equipos (pedido de Alejandro, 14-dic-2026). Desde ese día ya no van en el dashboard
  público (ni cifrados con PIN), ni en el PDF del equipo, ni en el mensaje al grupo.
- `build_data.py` los saca del corte y los deja solo en `out/privado.json` (no se sube); los avisos del fondo van ahí también.
- `scripts/mis_bonos.py` arma con eso el reporte privado (ver paso 6 bis).
- Lo publicado antes del 14-dic (cifrado con PIN) sigue en el historial de git; quedará tapado cuando el repo sea privado.
- Estado de cuenta de bonos: POST /Reports/Overrides (sessionid del mes, currency=true, exportformat=pdf|excel). Resumen por concepto en MXN con IVA; detalle por distribuidor en USD con IVA (× tipo de cambio del mes).
- Fondo NL: entra 1.75% de cada orden del territorio; salen reembolsos "Chasep Enterprise/Reemb Gtos PNL ... F.###" y cancelaciones de órdenes.

## Sesión del portal
- La sesión del portal vence aprox. 2 horas después de iniciar, aunque se recargue la página (el keep-alive solo evita el cierre por inactividad).
- Si al correr aparece la pantalla de login: no escribir credenciales; avisar a Alejandro y detenerse.
