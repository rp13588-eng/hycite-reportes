#!/usr/bin/env python3
"""Histórico mensual de compras por distribuidor: data/crecimiento.json (pestaña Crecimiento de CHASEP interno).

Cada corte lo alimenta solo: build_data.py llama a actualizar() con el archivo hycite_compras_meses.json que ya
baja la tarea (SERIE en Territory Purchases). Los años anteriores se rellenan una sola vez con el mismo archivo
bajado del portal para esos meses:

    python3 -I scripts/crecimiento.py --fecha AAAA-MM-DD <archivo de meses> [<otro> ...]

Formato de entrada (SERIE): {"meses": {"AAAAMM": [[id, merc, prem, otros, merc_ant, prem_ant, otros_ant, padre, nombre], ...]}}
Formato de salida:
    meses   {"AAAAMM": [[id, merc, prem, otros], ...]}  solo quien tuvo movimiento ese mes; montos USD tal cual del portal
    origen  {"AAAAMM": "directo" | "año siguiente"}     bajado ese mes, o tomado de las columnas de año anterior
    dist    {id: [nombre, padre]}                        para clasificar a quien ya no está en la hoja
    avisos  [texto]                                      cuando dos consultas del mismo mes no dicen lo mismo
Un mes bajado directo manda; nada se recalcula ni se rellena."""
import argparse
import json
import os
import sys

MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
FUENTE = "Portal Hycite · Territory Purchases, un mes a la vez (MTD AAAAMM). USD: mercancía, premiums y otros."


def vacio():
    return {"fuente": FUENTE, "actualizado": "", "meses": {}, "origen": {}, "dist": {}, "avisos": []}


def _r2(x):
    return round(float(x or 0), 2)


def _filas(rows, cols):
    """[[id, m, p, x]] con repetidos sumados, en el orden en que llegan; fuera los que no se movieron."""
    tot = {}
    for r in rows:
        i = str(r[0])
        v = [_r2(r[c]) for c in cols]
        a = tot.setdefault(i, [0.0, 0.0, 0.0])
        for j in range(3):
            a[j] = _r2(a[j] + v[j])
    return [[i] + v for i, v in tot.items() if any(abs(x) >= 0.005 for x in v)]


def _con_compra(filas):
    return {r[0] for r in filas if r[1] + r[2] + r[3] > 0.005}


def _etq(k):
    return f"{MES[int(k[4:]) - 1]} {k[:4]}"


def acumular(acc, datos):
    """Agrega al histórico lo que trae un archivo SERIE. Devuelve acc."""
    for k, rows in sorted((datos.get("meses") or {}).items()):
        k = str(k)
        for r in rows:
            if len(r) >= 9:
                acc["dist"][str(r[0])] = [str(r[8] or "").strip(), str(r[7] or "")]
        directo = _filas(rows, (1, 2, 3))
        previo = acc["meses"].get(k)
        acc["meses"][k] = directo
        if previo is not None and acc["origen"].get(k) == "año siguiente":
            _comparar(acc, k, directo, previo)
        acc["origen"][k] = "directo"
        ka = f"{int(k[:4]) - 1}{k[4:]}"
        ant = _filas(rows, (4, 5, 6))
        if ka in acc["meses"]:
            _comparar(acc, ka, acc["meses"][ka], ant)
        else:
            acc["meses"][ka] = ant
            acc["origen"][ka] = "año siguiente"
    return acc


def _comparar(acc, k, directo, otro):
    a, b = _con_compra(directo), _con_compra(otro)
    if a != b:
        acc["avisos"] = [x for x in acc["avisos"] if not x.startswith(_etq(k) + ":")]   # uno por mes, el más reciente
        acc["avisos"].append(f"{_etq(k)}: bajado directo da {len(a)} con compra; en las columnas de año anterior "
                             f"de {_etq(str(int(k[:4]) + 1) + k[4:])} da {len(b)} con compra. Se queda lo bajado directo.")


def actualizar(root, archivos, fecha):
    """Lee data/crecimiento.json, le suma los archivos y lo guarda. Devuelve avisos (no truena si falta algo)."""
    avisos = []
    p = os.path.join(root, "data", "crecimiento.json")
    acc = vacio()
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            acc = json.load(f)
    antes = set(acc["avisos"])
    leidos = 0
    for a in archivos:
        if not os.path.exists(a):
            avisos.append(f"crecimiento: no encontré {os.path.basename(a)}; el histórico de distribuidores no se actualizó con este corte")
            continue
        with open(a, encoding="utf-8") as f:
            acumular(acc, json.load(f))
        leidos += 1
    if not leidos:
        return avisos
    acc["actualizado"] = fecha
    acc["meses"] = dict(sorted(acc["meses"].items()))
    acc["origen"] = dict(sorted(acc["origen"].items()))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(acc, f, ensure_ascii=False, separators=(",", ":"))
    return avisos + [x for x in acc["avisos"] if x not in antes]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fecha", required=True, help="fecha de la extracción AAAA-MM-DD")
    ap.add_argument("archivos", nargs="+")
    a = ap.parse_args()
    root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    for x in actualizar(root, a.archivos, a.fecha):
        print("AVISO ·", x)
    with open(os.path.join(root, "data", "crecimiento.json"), encoding="utf-8") as f:
        d = json.load(f)
    ks = list(d["meses"])
    print(f"OK crecimiento: {len(ks)} meses ({ks[0] if ks else '—'} a {ks[-1] if ks else '—'}), {len(d['dist'])} distribuidores con nombre")
    return 0


if __name__ == "__main__":
    sys.exit(main())
