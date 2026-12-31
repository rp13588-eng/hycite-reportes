#!/usr/bin/env python3
"""Modo correo (21-dic-2026): arma los hycite_*.json de compras y ventas con los Excel que Muse manda por correo
("CHASEP interno – <fecha> – semanal"), para que build_data.py saque el corte sin entrar al portal.

Uso:
  python3 -I scripts/muse_correo.py --xls <carpeta con los .xls> --previo data/latest.json --salida <carpeta> \
      [--privado-previo out/privado.json | <historia>.json | Mis_Bonos_NL_<fecha>.html] [--tipo semanal|cierre]
  python3 -I scripts/muse_correo.py --historia ~/Claude/Reportes/salida   # en la Mac: imprime la historia de Mis bonos

Lee (hoja "MX" de cada archivo):
  compras_merch_{MTD,YTD}.xls       mercancía del distribuidor
  compras_merchprem_{MTD,YTD}.xls   mercancía + premiums
  compras_total_{MTD,YTD}.xls       mercancía + premiums + misceláneos (opcional: sin él, misceláneos en 0)
  ventas_territorio_{MTD,YTD}.xls   volumen de ventas
Columnas del Excel: 3 = "<id>-<nombre>", 9 y 10 = del distribuidor (actual, año anterior), 12 y 14 = del territorio
(solo se usan en la fila 13588, para la revisión de build_data.py). La última fila es el total ("CLIENT (ES) … TOTALS").
Premiums = merchprem − merch; misceláneos = total − merchprem.

El Excel no trae patrocinador ni nivel: salen del corte anterior (--previo). Un distribuidor que no estaba ahí va sin
patrocinador y se avisa. Los meses cerrados del año (hycite_*_meses.json) también salen del corte anterior; en un
cierre (--tipo cierre) el mes del Excel se suma como cerrado.

Bonos (privados): el portal no los deja bajar en Excel y Muse escribe en el cuerpo del correo el total de cada mes y
el bono estimado. La tarea guarda ese texto como cuerpo.txt junto a los .xls; de ahí salen hycite_bonos.json (solo el
total del mes, sin desglose) y hycite_bono_estimado.json. El fondo NL sale del corte anterior (--privado-previo, el
out/privado.json de la corrida pasada) porque el correo no trae su saldo. Lo que no se encuentre va vacío, con aviso.
Si falta un archivo o un total no cuadra, se detiene sin escribir nada.
"""
import argparse, html as html_mod, importlib, json, os, re, subprocess, sys
from datetime import datetime, timezone

R2 = lambda v: round(float(v or 0), 2)
OBLIGATORIOS = ["compras_merch", "compras_merchprem", "ventas_territorio"]
OPCIONALES = ["compras_total"]


class ErrorMuse(Exception):
    pass


# xlrd lee los .xls de Muse. La tarea corre en un espacio aparte que puede no traerla: si falta, se instala una vez en
# esta carpeta (fuera del repo) y se usa desde ahí. Con python3 -I no se ven los paquetes de --user, por eso --target.
XLRD = "xlrd==2.0.1"
CARPETA_XLRD = os.path.join(os.path.expanduser("~"), ".cache", "muse-correo", "py")


def _importar_xlrd():
    try:
        return importlib.import_module("xlrd")
    except ImportError:
        return None


def cargar_xlrd(_ya=_importar_xlrd):
    xl = _ya()
    if xl is not None:
        return xl
    if CARPETA_XLRD not in sys.path:
        sys.path.insert(0, CARPETA_XLRD)
    importlib.invalidate_caches()
    xl = _importar_xlrd()
    if xl is not None:
        return xl
    base = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--target", CARPETA_XLRD, XLRD]
    error = ""
    for extra in ([], ["--break-system-packages"]):
        r = subprocess.run(base + extra, capture_output=True, text=True, timeout=180)
        importlib.invalidate_caches()
        xl = _importar_xlrd() if r.returncode == 0 else None
        if xl is not None:
            return xl
        error = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or [""]
        error = error[0]
    raise ErrorMuse(f"Falta xlrd para leer los .xls de Muse y no se pudo instalar ({error[:160]})")


def leer_xls(ruta):
    """{ 'rango', 'tipo' (MTD|YTD), 'filas': {id: (nombre, actual, anterior)}, 'raiz': (terr. actual, terr. anterior), 'total': (a, b) }."""
    xlrd = cargar_xlrd()
    libro = xlrd.open_workbook(ruta, logfile=open(os.devnull, "w"))
    if "MX" not in libro.sheet_names():
        raise ErrorMuse(f"{os.path.basename(ruta)}: no trae la hoja MX")
    h = libro.sheet_by_name("MX")
    celda = lambda r, c: h.cell_value(r, c) if r < h.nrows and c < h.ncols else ""
    encabezado = " ".join(str(x) for r in range(0, 8) for x in h.row_values(r) if x)
    tipo = "MTD" if "MES HASTA LA FECHA" in encabezado else "YTD" if "AÑO HASTA LA FECHA" in encabezado else ""
    rango = str(celda(2, 17)).split("\n")[0].strip()
    filas, raiz, total = {}, None, None
    for r in range(12, h.nrows):
        txt = str(celda(r, 3)).strip()
        if not txt:
            continue
        if txt.upper().startswith("CLIENT"):
            total = (R2(celda(r, 9)), R2(celda(r, 10)))
            break
        m = re.match(r"^(\d+)-(.*)$", txt)
        if not m:
            raise ErrorMuse(f"{os.path.basename(ruta)}: renglón {r + 1} sin número de distribuidor: {txt[:40]!r}")
        i = m.group(1)
        filas[i] = (m.group(2).strip(), R2(celda(r, 9)), R2(celda(r, 10)))
        if i == "13588":
            raiz = (R2(celda(r, 12)), R2(celda(r, 14)))
    if total is None:
        raise ErrorMuse(f"{os.path.basename(ruta)}: no trae el renglón de total")
    if raiz is None:
        raise ErrorMuse(f"{os.path.basename(ruta)}: no trae el renglón de 13588")
    for k in (1, 2):
        s = R2(sum(v[k] for v in filas.values()))
        if abs(s - total[k - 1]) > 1:
            raise ErrorMuse(f"{os.path.basename(ruta)}: la suma de distribuidores (${s:,.2f}) no cuadra con su total (${total[k - 1]:,.2f})")
    return {"rango": rango, "tipo": tipo, "filas": filas, "raiz": raiz, "total": total}


def leer_carpeta(carpeta):
    """Lee los archivos y revisa que estén todos y sean del periodo que dice su nombre. Devuelve {nombre_per: datos}."""
    faltan, datos = [], {}
    for base in OBLIGATORIOS + OPCIONALES:
        for per in ("MTD", "YTD"):
            ruta = os.path.join(carpeta, f"{base}_{per}.xls")
            if not os.path.exists(ruta):
                if base in OBLIGATORIOS:
                    faltan.append(os.path.basename(ruta))
                continue
            d = leer_xls(ruta)
            if d["tipo"] != per:
                raise ErrorMuse(f"{os.path.basename(ruta)}: dice {d['tipo'] or 'otro periodo'}, no {per}")
            datos[f"{base}_{per}"] = d
    if faltan:
        raise ErrorMuse("Faltan en el correo: " + ", ".join(faltan))
    fines = {k: d["rango"].split(" - ")[-1] for k, d in datos.items()}
    if len(set(fines.values())) > 1:
        raise ErrorMuse("Los archivos no son del mismo corte: " + ", ".join(f"{k} al {v}" for k, v in sorted(fines.items())))
    return datos


def periodo_de(rango, tipo):
    """CURRENT en un corte semanal; en un cierre, AAAAMM del mes que cubre el Excel."""
    if tipo != "cierre":
        return "CURRENT"
    m = re.match(r"^(\d{4})-(\d{2})-\d{2}", rango or "")
    if not m:
        raise ErrorMuse(f"No entiendo el rango del Excel: {rango!r}")
    return m.group(1) + m.group(2)


def armar(datos, previo, tipo="semanal", ahora=None):
    """Devuelve ({nombre de archivo: contenido}, [avisos])."""
    ahora = ahora or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    dist_prev = (previo or {}).get("distribuidores", {})
    avisos, nuevos, salida = [], set(), {}

    def ident(i, nombre):
        p = dist_prev.get(i)
        if p is None and i != "13588":
            nuevos.add(f"{i} {nombre}")
        return {"EntityCode": i, "EntityName": nombre, "ParentEntityCode": (p or {}).get("p", ""), "EntityLevel": (p or {}).get("lv", "")}

    for per in ("MTD", "YTD"):
        m, mp, t = datos[f"compras_merch_{per}"], datos[f"compras_merchprem_{per}"], datos.get(f"compras_total_{per}")
        if t is None and per == "MTD":
            avisos.append("Sin compras_total: misceláneos en 0 (Total = Merch + Prem)")
        ids = set(m["filas"]) | set(mp["filas"]) | (set(t["filas"]) if t else set())
        filas = []
        for i in sorted(ids, key=lambda x: (x != "13588", int(x))):
            nombre = (mp["filas"].get(i) or m["filas"].get(i) or t["filas"].get(i))[0]
            vm = m["filas"].get(i, ("", 0, 0))
            vmp = mp["filas"].get(i, ("", 0, 0))
            vt = t["filas"].get(i, ("", vmp[1], vmp[2])) if t else ("", vmp[1], vmp[2])
            f = ident(i, nombre)
            f.update(MerchUSD=vm[1], PremUSD=R2(vmp[1] - vm[1]), MiscUSD=R2(vt[1] - vmp[1]),
                     PMerchUSD=vm[2], PPremUSD=R2(vmp[2] - vm[2]), PMiscUSD=R2(vt[2] - vmp[2]))
            if i == "13588":
                f.update(TMerchUSD=m["raiz"][0], TPremUSD=R2(mp["raiz"][0] - m["raiz"][0]),
                         TPMerchUSD=m["raiz"][1], TPPremUSD=R2(mp["raiz"][1] - m["raiz"][1]))
            filas.append(f)
        salida[f"hycite_compras_{per}.json"] = {"meta": {"rango": per, "periodo": periodo_de(mp["rango"], tipo) if per == "MTD" else "CURRENT",
                                                         "extraido": ahora, "fuente": "correo Muse", "fechas": mp["rango"]}, "filas": filas}
        v = datos[f"ventas_territorio_{per}"]
        filas = []
        for i in sorted(v["filas"], key=lambda x: (x != "13588", int(x))):
            nombre, a, b = v["filas"][i]
            f = ident(i, nombre)
            f.update(VolumeUSD=a, PVolumeUSD=b)
            if i == "13588":
                f.update(TerrVolumeUSD=v["raiz"][0], PTerrVolumeUSD=v["raiz"][1])
            filas.append(f)
        salida[f"hycite_ventas_{per}.json"] = {"meta": {"rango": per, "periodo": "CURRENT", "extraido": ahora,
                                                        "fuente": "correo Muse", "fechas": v["rango"]}, "filas": filas}
    if nuevos:
        avisos.append("Sin patrocinador (no estaban en el corte anterior): " + ", ".join(sorted(nuevos)))
    salida.update(meses_cerrados(datos, previo, tipo, salida, avisos))
    return salida, avisos


def meses_cerrados(datos, previo, tipo, salida, avisos):
    """hycite_<rep>_meses.json: los meses cerrados del año, del corte anterior (y el del Excel si es cierre)."""
    fin = datos["compras_merchprem_MTD"]["rango"].split(" - ")[-1]
    anio, mes = int(fin[:4]), int(fin[5:7])
    cerrado_aqui = f"{anio}{mes:02d}" if tipo == "cierre" else None
    dist_prev = (previo or {}).get("distribuidores", {})
    res = {}
    for rep in ("compras", "ventas"):
        prev = (previo or {}).get(rep, {})
        meses = {k: v for k, v in (prev.get("meses") or {}).items() if k.startswith(str(anio))}
        # El MTD de un corte de cierre anterior es ese mes ya cerrado.
        pm = str((prev.get("MTD") or {}).get("periodo") or "")
        if re.match(r"^\d{6}$", pm) and pm.startswith(str(anio)) and pm not in meses:
            meses[pm] = prev["MTD"]["filas"]
        if cerrado_aqui:
            meses[cerrado_aqui] = [[f["EntityCode"]] + ([f["MerchUSD"], f["PremUSD"], f["MiscUSD"], f["PMerchUSD"], f["PPremUSD"], f["PMiscUSD"]]
                                   if rep == "compras" else [f["VolumeUSD"], f["PVolumeUSD"]])
                                   for f in salida[f"hycite_{rep}_MTD.json"]["filas"]]
        hasta = mes if cerrado_aqui else mes - 1
        falta = [f"{anio}{m:02d}" for m in range(1, hasta + 1) if f"{anio}{m:02d}" not in meses]
        if falta:
            avisos.append(f"{rep}: faltan meses cerrados {', '.join(falta)} (no estaban en el corte anterior)")
        filas_de = {k: [list(r[:7] if rep == "compras" else r[:3]) + [dist_prev.get(str(r[0]), {}).get("p", ""),
                                                                      dist_prev.get(str(r[0]), {}).get("pn", "")]
                        for r in v] for k, v in sorted(meses.items()) if int(k[4:]) <= hasta}
        res[f"hycite_{rep}_meses.json"] = {"meses": filas_de}
    return res


MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MESES_LARGOS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DINERO = r"\$\s?(-?[\d,]+(?:\.\d{1,2})?)"
num = lambda t: R2(t.replace(",", ""))


def bonos_del_cuerpo(texto):
    """Del cuerpo del correo de Muse: ({AAAAMM: total MXN}, (AAAAMM, estimado MXN) | None).
    Entiende los dos formatos que ha usado Muse: en un renglón ("bonos_mensuales … MXN 2026: ene $… · feb $…") y en
    tabla ("TABLA — Bonos mensuales 2026 …" con un mes por renglón; "Bono estimado, diciembre 2026" con su TOTAL)."""
    crudo = texto or ""
    plano = re.sub(r"\s+", " ", crudo)
    meses = {}
    m = re.search(r"(?:bonos_mensuales|Monthly Overrides).*?MXN (\d{4}):(.*?)(?:\. [A-ZÁÉÍÓÚ]|$)", plano)
    if m:
        anio = int(m.group(1))
        for mes, monto in re.findall(r"\b(" + "|".join(MESES_CORTOS) + r")\b\s*" + DINERO, m.group(2), flags=re.I):
            meses[anio * 100 + MESES_CORTOS.index(mes.lower()) + 1] = num(monto)
    nombres = "|".join(MESES_LARGOS + MESES_CORTOS)   # los largos primero: "enero" antes que "ene"
    for anio, bloque in _bloques(crudo, r"Bonos mensuales\D{0,20}(\d{4})"):
        # "ene $1,000.50" o "Enero 2026: $1,000.50" (28-dic-2026), un mes por renglón
        for mes, y, monto in re.findall(r"^\s*(" + nombres + r")(?:\s+(\d{4}))?\s*:?\s*" + DINERO + r"\s*$", bloque, flags=re.I | re.M):
            meses[int(y or anio) * 100 + _num_mes(mes)] = num(monto)
    est = None
    m = re.search(r"(?:bono_estimado|Estimated Monthly Overrides).*?\b(" + "|".join(MESES_LARGOS) + r")\s+(\d{4})\s*:\s*" + DINERO, plano, flags=re.I)
    if m:
        est = (int(m.group(2)) * 100 + MESES_LARGOS.index(m.group(1).lower()) + 1, num(m.group(3)))
    for (mes, anio), bloque in _bloques(crudo, r"Bono estimado,?\s*(" + "|".join(MESES_LARGOS) + r")\s+(\d{4})"):
        t = re.search(r"^\s*TOTAL\s*:\s*" + DINERO, bloque, flags=re.I | re.M)
        if t:
            est = (int(anio) * 100 + MESES_LARGOS.index(mes.lower()) + 1, num(t.group(1)))
    return meses, est


def _num_mes(nombre):
    n = nombre.lower()
    return (MESES_LARGOS.index(n) if n in MESES_LARGOS else MESES_CORTOS.index(n)) + 1


def _bloques(texto, titulo):
    """Cada aparición de `titulo` (regex con grupos) y el texto que le sigue hasta el siguiente renglón en blanco."""
    for m in re.finditer(titulo, texto, flags=re.I):
        resto = texto[m.end():]
        fin = re.search(r"\n\s*\n", resto)
        g = m.groups()
        yield (g[0] if len(g) == 1 else g), (resto[:fin.start()] if fin else resto)


def desglose_estimado(texto):
    """(Recruiter, Leadership) del bono estimado en tabla, o None si el correo no los trae."""
    for _, bloque in _bloques(texto or "", r"Bono estimado,?\s*(" + "|".join(MESES_LARGOS) + r")\s+(\d{4})"):
        r = re.search(r"^\s*Recruiter\b.*?" + DINERO + r"\s*$", bloque, flags=re.I | re.M)
        l = re.search(r"^\s*Leadership\b.*?" + DINERO + r"\s*$", bloque, flags=re.I | re.M)
        if r and l:
            return num(r.group(1)), num(l.group(1))
    return None


def fondo_del_cuerpo(texto):
    """Renglones "AAAAMM | $cargos | -$pagos | $saldo" del fondo NL, del más nuevo al más viejo: [(periodo, cargos, pagos, saldo)]."""
    dinero = r"(-?)\$\s?([\d,]+(?:\.\d{1,2})?)"
    filas = {}
    for m in re.finditer(r"^\s*(\d{6})\s*\|\s*" + dinero + r"\s*\|\s*" + dinero + r"\s*\|\s*" + dinero + r"\s*$", texto or "", flags=re.M):
        v = [num(m.group(2 * i + 3)) * (-1 if m.group(2 * i + 2) else 1) for i in range(3)]
        filas[int(m.group(1))] = tuple([int(m.group(1))] + [R2(x) for x in v])
    return [filas[k] for k in sorted(filas, reverse=True)]


def historia_previa(ruta):
    """La historia privada de la corrida anterior, con la forma de out/privado.json: bonos, fondo y reembolsos.
    Acepta el out/privado.json o el Mis_Bonos_NL_<fecha>.html del reporte anterior (la tarea corre en la nube, sin out/:
    el HTML de la tarjeta de la Mac es lo único que guarda la historia). Sin ruta o sin archivo: None."""
    if not ruta or not os.path.exists(ruta):
        return None
    texto = open(ruta, encoding="utf-8").read()
    if not ruta.lower().endswith((".html", ".htm")):
        return json.loads(texto)
    m = re.search(r'<script type="application/json" id="datos-cuentas">(.*?)</script>', texto, flags=re.S)
    if not m:
        raise ErrorMuse(f"{os.path.basename(ruta)} no trae los datos del reporte (datos-cuentas)")
    d = json.loads(m.group(1).replace("<\\/", "</"))
    reemb = d.get("reembolsos")
    if reemb is None:   # reportes de antes del 31-dic-2026: la tabla "Reembolsos de <año>"
        t = re.search(r"<h2>Reembolsos de \d{4}</h2>(.*?)</table>", texto, flags=re.S)
        reemb = [{"fecha": f, "periodo": int(f[:4] + f[5:7]), "monto": num(mo), "desc": html_mod.unescape(de), "recibos": False}
                 for f, mo, de in re.findall(r"<tr><td>(\d{4}-\d{2}-\d{2})</td><td[^>]*>\$([\d,.]+)</td><td>(.*?)</td></tr>",
                                             t.group(1) if t else "")]
    return {"bonos": d.get("bonos") or [], "fondo": d.get("fondo") or [], "fondo_reembolsos": reemb,
            "fondo_cancelaciones": d.get("cancelaciones") or {}}


def _fila_bono(x):
    return {"Period": x["periodo"], "TotalOverrides": x.get("overrides", x.get("total", 0)), "TotalReserveAdjustment": x.get("ajuste", 0),
            "TotalPayout": x.get("total", 0), "TotalPayoutJSON": json.dumps({"USD": x["total_usd"]}) if x.get("total_usd") else None,
            "ExchangeRate": x.get("tc"), "ProcessDate": x.get("fecha_proceso", ""), "IsProcessing": x.get("procesando", False)}


def _fila_fondo(x):
    return {"Period": x["periodo"], "TotalCharges": x.get("cargos", 0), "TotalPayouts": x.get("pagos", 0), "EndingBalance": x.get("saldo", 0),
            "EndingBalanceJSON": json.dumps({"USD": x["saldo_usd"]}) if x.get("saldo_usd") else None}


def privados(cuerpo, privado_previo, avisos):
    """hycite_bonos.json, hycite_bono_estimado.json, hycite_fondo_nl.json y hycite_fondo_movimientos.json con el formato
    del portal. El correo solo trae el año en curso: lo de antes (años anteriores, reembolsos) sale de la historia previa
    y lo del correo manda en los meses que trae. Sin historia, el reporte no tiene contra qué comparar y se avisa."""
    meses, est = bonos_del_cuerpo(cuerpo)
    prev = privado_previo or {}
    bonos = {x["periodo"]: _fila_bono(x) for x in prev.get("bonos") or []}
    for p, t in meses.items():
        if p not in bonos or abs(bonos[p]["TotalPayout"] - t) > 0.005:
            bonos[p] = {"Period": p, "TotalOverrides": t, "TotalReserveAdjustment": 0, "TotalPayout": t, "TotalPayoutJSON": None,
                        "ExchangeRate": None, "ProcessDate": "", "IsProcessing": False}
    bonos = [bonos[p] for p in sorted(bonos, reverse=True)]
    if meses:
        avisos.append(f"Bonos del correo: solo el total de {len(meses)} meses, sin desglose")
    elif not bonos:
        avisos.append("Bonos: el correo no trae los totales; van vacíos")
    else:
        avisos.append("Bonos: el correo no trae los totales; van los del corte anterior")
    if est:
        rec, lid = desglose_estimado(cuerpo) or (0, 0)
        estimado = [{"Period": est[0], "TotalOverride": est[1], "RecruiterBonus": rec, "LeadershipBonus": lid, "PriceLevelIncentive": 0}]
    else:
        estimado = []
        avisos.append("Bono estimado: el correo no lo trae; va vacío")
    fondo = {x["periodo"]: _fila_fondo(x) for x in prev.get("fondo") or []}
    del_correo = fondo_del_cuerpo(cuerpo)
    for p, c, pg, sd in del_correo:
        fondo[p] = {"Period": p, "TotalCharges": c, "TotalPayouts": pg, "EndingBalance": sd, "EndingBalanceJSON": None}
    fondo = [fondo[p] for p in sorted(fondo, reverse=True)]
    if del_correo:
        avisos.append(f"Fondo NL: del correo ({len(del_correo)} periodos, en MXN, sin saldo en USD)")
    else:
        avisos.append("Fondo NL: " + ("el del corte anterior (el correo no trae el saldo)" if fondo else "vacío (sin corte anterior)"))
    movs = [{"Period": x.get("periodo"), "VoucherDate": x.get("fecha", ""), "Amount": x.get("monto", 0),
             "Description": x.get("desc", "") if "Reemb" in x.get("desc", "") else "Reemb " + x.get("desc", ""),
             "HasReceipts": x.get("recibos", False)} for x in prev.get("fondo_reembolsos") or []]
    movs += [{"Period": int(p), "VoucherDate": "", "Amount": v, "Description": "Cancelación", "HasReceipts": False}
             for p, v in sorted((prev.get("fondo_cancelaciones") or {}).items())]
    if not privado_previo:
        avisos.append("Bonos y fondo NL sin historia (falta --privado-previo): el reporte no tendrá el año anterior ni los reembolsos")
    return {"hycite_bonos.json": {"filas": bonos}, "hycite_bono_estimado.json": {"filas": estimado}, "hycite_fondo_nl.json": {"filas": fondo},
            "hycite_fondo_movimientos.json": {"filas": movs}}


def historia_de_carpeta(carpeta):
    """La historia de todos los Mis_Bonos_NL_<fecha>.html de <carpeta>/bonos-*/ (la carpeta de salida de la Mac), juntos:
    en cada mes manda el reporte más nuevo y los de antes completan lo que le falte (el del 28-dic-2026 salió solo con
    2026). Reembolsos sin repetir; cancelaciones del más nuevo que las traiga."""
    import glob
    rutas = sorted(glob.glob(os.path.join(os.path.expanduser(carpeta), "bonos-*", "Mis_Bonos_NL_*.html")),
                   key=os.path.basename)
    if not rutas:
        raise ErrorMuse(f"no hay ningún Mis_Bonos_NL_*.html en {carpeta}/bonos-*/")
    bonos, fondo, reemb, canc = {}, {}, {}, {}
    for ruta in rutas:                      # del más viejo al más nuevo: el nuevo pisa
        try:
            h = historia_previa(ruta)
        except (ErrorMuse, ValueError):
            continue                         # un reporte viejo sin datos no detiene a los demás
        bonos.update({x["periodo"]: x for x in h["bonos"]})
        fondo.update({x["periodo"]: x for x in h["fondo"]})
        reemb.update({(x["fecha"], x["monto"], x["desc"]): x for x in h["fondo_reembolsos"]})
        canc = h["fondo_cancelaciones"] or canc
    nombres = [os.path.basename(r) for r in rutas]
    return {"bonos": [bonos[p] for p in sorted(bonos)], "fondo": [fondo[p] for p in sorted(fondo)],
            "fondo_reembolsos": sorted(reemb.values(), key=lambda x: x["fecha"], reverse=True), "fondo_cancelaciones": canc,
            "origen": nombres[0] if len(nombres) == 1 else f"{nombres[0]} … {nombres[-1]} ({len(nombres)})"}


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ["--historia"]:
        # En la Mac (Python 3.9, sin xlrd): imprime la historia para que la tarea de la nube la guarde y la pase en
        # --privado-previo. Uso: python3 -I scripts/muse_correo.py --historia ~/Claude/Reportes/salida
        try:
            print(json.dumps(historia_de_carpeta(argv[1] if len(argv) > 1 else "~/Claude/Reportes/salida"), ensure_ascii=False))
        except ErrorMuse as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 2
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument("--xls", required=True)
    ap.add_argument("--previo", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--tipo", default="semanal", choices=["semanal", "cierre"])
    ap.add_argument("--privado-previo", default=None, help="historia privada: out/privado.json o el Mis_Bonos_NL_<fecha>.html del reporte anterior")
    a = ap.parse_args(argv)
    try:
        datos = leer_carpeta(a.xls)
        previo = json.load(open(a.previo, encoding="utf-8"))
        salida, avisos = armar(datos, previo, a.tipo)
        ruta_cuerpo = os.path.join(a.xls, "cuerpo.txt")
        cuerpo = open(ruta_cuerpo, encoding="utf-8").read() if os.path.exists(ruta_cuerpo) else ""
        privado_previo = historia_previa(a.privado_previo)
        salida.update(privados(cuerpo, privado_previo, avisos))
    except ErrorMuse as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    os.makedirs(a.salida, exist_ok=True)
    for nombre, contenido in salida.items():
        with open(os.path.join(a.salida, nombre), "w", encoding="utf-8") as f:
            json.dump(contenido, f, ensure_ascii=False)
    for x in avisos:
        print(f"AVISO: {x}")
    print(f"OK: {len(salida)} archivos en {a.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
