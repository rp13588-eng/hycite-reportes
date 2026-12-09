#!/usr/bin/env python3
"""PDF para WhatsApp del corte Hycite (CHASEP Global, territorio 13588) + resumen en texto.

Lee data/latest.json (lo genera build_data.py) y escribe:
  out/Reporte_Hycite_CHASEP_<fecha>.pdf   (carta, 2 páginas)
  out/resumen.txt                          (texto para WhatsApp / notificación)
Imprime un JSON con las rutas.

Uso: python3 -I scripts/pdf_reporte.py
El PDF NO se sube al repo (bonos y fondo son privados): out/ está en .gitignore.
"""
import html, json, os, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DASH = "https://rp13588-eng.github.io/hycite-reportes/"
# Redes: CHASEP Global = todo el territorio 13588 (CHASEP + MEJAB) · CHASEP = todo menos MEJAB · MEJAB = MEJAB, Cyclico
# y Jonphilip. Este PDF trae el total de todo, así que se llama CHASEP Global.
RED = "CHASEP Global"
ENCABEZADO = f"{RED} · territorio 13588 · Alejandro Sepúlveda"
# Semáforo: los mismos umbrales que SEMAFORO_BASE de assets/core.js (lo vigila tests/test_pdf_reporte.py).
SEMAFORO = {"azul": 0, "rojo": -10}


def usd(v):
    return ("-$" if v < 0 else "$") + f"{abs(v):,.0f}"


def mxn(v):
    return ("-$" if v < 0 else "$") + f"{abs(v):,.2f}"


def pct(a, b):
    return None if not b else (a / b - 1) * 100


def fp(p):
    return "nuevo" if p is None else f"{p:+.1f}%"


def luz(p):
    """Estado del semáforo de una variación en %: azul / plata / rojo, o sinbase si no hay año pasado."""
    if p is None:
        return "sinbase"
    return "azul" if p >= SEMAFORO["azul"] else "rojo" if p < SEMAFORO["rojo"] else "plata"


REDES = ("CHASEP Global", "CHASEP", "MEJAB")
RAIZ_CHASEP, RAIZ_MEJAB = "13588", "29365"


def red_de(i, dist):
    """La red de un distribuidor, igual que el dashboard: la de la hoja (pr) y, si falta, subiendo por sus
    patrocinadores (p) hasta 29365 (MEJAB) o 13588 (CHASEP). None si la cadena no llega a ninguna."""
    pr = (dist.get(i) or {}).get("pr")
    if pr in ("CHASEP", "MEJAB"):
        return pr
    vistos, cur = set(), i
    while cur and cur not in vistos:
        if cur == RAIZ_MEJAB:
            return "MEJAB"
        if cur == RAIZ_CHASEP:
            return "CHASEP"
        vistos.add(cur)
        cur = (dist.get(cur) or {}).get("p") or ""
    return None


def _pct_linea(a, b):
    if not b:
        return "—"
    r = round((a / b - 1) * 100, 1)
    return ("+" if r > 0 else "-" if r < 0 else "") + f"{abs(r):.1f}%"


def etiqueta_periodo(d, per="YTD"):
    """El periodo que va junto a lo grande de la línea. Año a la fecha: "al 7 dic" (corte semanal) o "ene-nov"
    (cierre de mes). Mes: "nov" (cierre) o "dic al día 7" (semanal, va parcial)."""
    y, m = periodo_label(d)
    cierre = d.get("tipo_corte") == "cierre"
    dia, mes_corte = int(d["fecha_corte"][8:]), MES[int(d["fecha_corte"][5:7]) - 1][:3]
    if per == "MTD":
        return MES[m - 1][:3] if cierre else f"{mes_corte} al día {dia}"
    if cierre:
        return "ene" if m == 1 else f"ene-{MES[m - 1][:3]}"
    return f"al {dia} {mes_corte}"


def linea_redes(d, per="YTD"):
    """Las tres redes del corte: compras con premiums contra el año anterior. per="YTD" es el año a la fecha;
    per="MTD" es el mes del corte (en un cierre, el mes cerrado contra el mismo mes del año anterior).
    -> (redes {nombre: [año, año anterior]}, línea para el indicador y el pie de la tarjeta, aviso).
    Si las redes no suman CHASEP Global, no hay línea y el aviso dice cuánto falta."""
    dist = d.get("distribuidores") or {}
    t = {n: [0.0, 0.0] for n in REDES}
    for r in d["compras"][per]["filas"]:
        for n in ("CHASEP Global", red_de(str(r[0]), dist)):
            if n in t:
                t[n][0] += r[1] + r[2]
                t[n][1] += r[4] + r[5]
    falta = [t["CHASEP Global"][k] - t["CHASEP"][k] - t["MEJAB"][k] for k in (0, 1)]
    if max(abs(x) for x in falta) > 1:
        cual = "del mes" if per == "MTD" else "del año"
        return t, None, (f"Las redes no suman CHASEP Global en las compras {cual}: hay ${falta[0]:,.0f} de este año y "
                         f"${falta[1]:,.0f} del año anterior sin red (ni CHASEP ni MEJAB).")
    nombre = lambda n: f"{n} {etiqueta_periodo(d, per)}" if n == REDES[0] else n
    return t, " · ".join(f"{nombre(n)}: ${round(t[n][0]):,} ({_pct_linea(*t[n])})" for n in REDES), None


def periodo_label(d):
    per = d["compras"]["MTD"].get("periodo")
    if per and per != "CURRENT":
        y, m = int(per[:4]), int(per[4:])
    else:
        y, m = int(d["fecha_corte"][:4]), int(d["fecha_corte"][5:7])
    return y, m


def calcular(d):
    y, m = periodo_label(d)
    cierre = d.get("tipo_corte") == "cierre"
    titulo = f"Cierre de {MES[m-1]} {y}" if cierre else f"Corte al {int(d['fecha_corte'][8:])} de {MES[int(d['fecha_corte'][5:7])-1]} {d['fecha_corte'][:4]}"
    mes_txt = f"{MES[m-1]} {y}" if cierre else f"{MES[m-1]} (al día {int(d['fecha_corte'][8:])})"
    C, V, dist = d["compras"], d["ventas"], d["distribuidores"]

    k = {}
    for per in ("MTD", "YTD"):
        t = C[per]["totales"]
        k[per] = dict(mp=t["M"] + t["P"], pmp=t["pM"] + t["pP"], m=t["M"], pm=t["pM"],
                      v=V[per]["totales"]["V"], pv=V[per]["totales"]["pV"])

    # Subterritorios: compras mercancía + premiums
    subs = {}
    for per in ("MTD", "YTD"):
        acc = defaultdict(lambda: [0.0, 0.0, set(), set()])
        for r in C[per]["filas"]:
            info = dist.get(r[0]) or {}
            s = info.get("s") or "SIN SUBTERRITORIO"
            a = acc[s]
            a[0] += r[1] + r[2]
            a[1] += r[4] + r[5]
            if info.get("est") != "baja":  # activos/total = solo vigentes (igual que el dashboard)
                a[3].add(r[0])
                if r[1] + r[2] > 0:
                    a[2].add(r[0])
        for i, info in dist.items():  # vigentes sin movimiento también cuentan en el total
            if info.get("est") != "baja":
                acc[info.get("s") or "SIN SUBTERRITORIO"][3].add(i)
        subs[per] = acc
    filas_sub = []
    for s, a in subs["MTD"].items():
        y_ = subs["YTD"].get(s, [0, 0, set(), set()])
        nv = (d.get("subterritorios", {}).get(s) or {}).get("nivel", "")
        filas_sub.append(dict(k=s, nv=nv, act=a[0], ant=a[1], p=pct(a[0], a[1]), dv=a[0] - a[1], a=len(a[2]), n=len(a[3]),
                              yact=y_[0], yant=y_[1], yp=pct(y_[0], y_[1])))
    for s, a in subs["YTD"].items():
        if s not in subs["MTD"]:
            nv = (d.get("subterritorios", {}).get(s) or {}).get("nivel", "")
            filas_sub.append(dict(k=s, nv=nv, act=0, ant=0, p=None, dv=0, a=0, n=0, yact=a[0], yant=a[1], yp=pct(a[0], a[1])))
    filas_sub.sort(key=lambda x: -x["act"])
    con_base = [x for x in filas_sub if x["ant"] > 0 or x["act"] > 0]
    suben = sorted([x for x in con_base if x["dv"] > 0], key=lambda x: -x["dv"])[:5]
    bajan = sorted([x for x in con_base if x["dv"] < 0], key=lambda x: x["dv"])[:5]

    bonos = sorted(d.get("bonos", []), key=lambda x: -x["periodo"])
    est = (d.get("bono_estimado") or [{}])[0]
    fondo = sorted(d.get("fondo", []), key=lambda x: -x["periodo"])
    f0 = fondo[0] if fondo else None
    avisos = list(d.get("errores", []))
    redes, linea, aviso_redes = linea_redes(d)
    _, linea_mes, aviso_mes = linea_redes(d, "MTD")
    avisos += [x for x in (aviso_redes, aviso_mes) if x]
    return dict(redes=redes, linea_redes=linea, linea_mes=linea_mes, y=y, m=m, cierre=cierre, titulo=titulo, mes_txt=mes_txt, k=k, filas_sub=filas_sub, suben=suben, bajan=bajan,
                bonos=bonos[:6], est=est, fondo=fondo[:6], avisos=avisos, fecha_corte=d["fecha_corte"], generado=d.get("generado", ""))


def html_reporte(A):
    """El HTML de las dos páginas (sin Playwright): lo que render() convierte a PDF."""
    y, m, titulo, mes_txt, k = A["y"], A["m"], A["titulo"], A["mes_txt"], A["k"]
    filas_sub, suben, bajan, bonos, est, fondo, avisos = A["filas_sub"], A["suben"], A["bajan"], A["bonos"], A["est"], A["fondo"], A["avisos"]
    f0 = fondo[0] if fondo else None
    d = {"generado": A["generado"], "fecha_corte": A["fecha_corte"]}
    E = html.escape

    def kpi(lbl, a, b, sub="", hero=False):
        p = pct(a, b)
        l = luz(p)
        return (f'<div class="kpi {l}{" hero" if hero else ""}"><div class="kl">{E(lbl)}</div><div class="kv">{usd(a)}</div>'
                f'<div class="kd"><span class="chip">{"▲" if l == "azul" else "▼" if l in ("plata", "rojo") else "●"} {fp(p)}</span> '
                f'<span>vs {usd(b)} año pasado</span></div>{f"<div class=ks>{E(sub)}</div>" if sub else ""}</div>')

    def lista(xs, up):
        if not xs:
            return '<li class="vac">Ninguno</li>'
        return "".join(f'<li><b>{E(x["k"])}</b><span class="{"up" if up else "down"}">{usd(x["dv"])} · {fp(x["p"])}</span></li>' for x in xs)

    def vchip(p):
        return f'<span class="vc {luz(p)}">{fp(p)}</span>'

    trs = "".join(
        f'<tr><td><span class="dot {luz(x["p"])}"></span><b>{E(x["k"])}</b> <span class="tag">{E(x["nv"])}</span></td>'
        f'<td class="n key">{usd(x["act"])}</td><td class="n mut">{usd(x["ant"])}</td><td class="n">{vchip(x["p"])}</td>'
        f'<td class="n">{x["a"]}/{x["n"]}</td><td class="n key">{usd(x["yact"])}</td><td class="n">{vchip(x["yp"])}</td></tr>'
        for x in filas_sub)
    tot_tr = (f'<tr class="tot"><td>Total {RED}</td><td class="n key">{usd(k["MTD"]["mp"])}</td><td class="n">{usd(k["MTD"]["pmp"])}</td>'
              f'<td class="n">{vchip(pct(k["MTD"]["mp"], k["MTD"]["pmp"]))}</td><td></td><td class="n key">{usd(k["YTD"]["mp"])}</td>'
              f'<td class="n">{vchip(pct(k["YTD"]["mp"], k["YTD"]["pmp"]))}</td></tr>')

    bon_tr = "".join(f'<tr><td>{MES[b["periodo"] % 100 - 1].capitalize()} {b["periodo"] // 100}</td><td class="n key">{mxn(b["total"])}</td>'
                     f'<td class="n mut">{usd(b["total_usd"])} USD</td></tr>' for b in bonos[:6])
    fon_tr = "".join(f'<tr><td>{MES[f["periodo"] % 100 - 1].capitalize()} {f["periodo"] // 100}</td><td class="n">{mxn(f["cargos"])}</td>'
                     f'<td class="n{" down" if f["pagos"] < 0 else ""}">{mxn(f["pagos"])}</td><td class="n key"><b>{mxn(f["saldo"])}</b></td></tr>' for f in fondo[:6])
    av = "".join(f"<li>{E(a)}</li>" for a in avisos)
    lp = os.path.join(ROOT, "scripts", "logo_chasep.b64")  # logo CHASEP (PNG en base64)
    logo = ""
    if os.path.exists(lp):
        with open(lp) as f:
            logo = f'<img src="data:image/png;base64,{f.read().strip()}" alt="CHASEP">'

    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
@page{{size:letter;margin:0}}
:root{{--bg:#E9EDF3;--panel:#fff;--band:#0E2350;--brand:#1E5EFF;--bad:#E2552F;--badbg:#FDEBE5;--goodbg:#E6EDFF;
--ink:#0F1B33;--ink2:#3E4A62;--line:#D9DFE8;--chip:#E9EDF3;--plata:#C3CBD8;--platabg:#EEF1F5;--platabd:#7C889C;
--num:'Outfit',system-ui,sans-serif;--font:'Plus Jakarta Sans','Segoe UI',system-ui,sans-serif}}
*{{box-sizing:border-box}}
body{{margin:0;font:12.5px/1.4 var(--font);color:var(--ink);font-variant-numeric:tabular-nums;-webkit-print-color-adjust:exact;print-color-adjust:exact;-webkit-font-smoothing:antialiased}}
.pg{{width:8.5in;height:11in;padding:.38in .42in .5in;position:relative;page-break-after:always;overflow:hidden;background:var(--bg)}}
.pg:last-child{{page-break-after:auto}}
header{{display:flex;justify-content:space-between;align-items:center;gap:14px;margin-bottom:12px}}
.brand{{display:flex;gap:12px;align-items:center}} .brand img{{width:40px;height:auto}}
.mark{{font:600 24px/1.05 var(--num);color:var(--ink);letter-spacing:-.01em}}
.mark small{{display:block;font:500 11.5px var(--font);color:var(--ink2);margin-top:4px}}
.cut{{text-align:right;font-size:11px;color:var(--ink2);background:var(--panel);border-radius:16px;padding:8px 14px}} .cut b{{display:block;font:600 15px var(--num);color:var(--ink)}}
.panel{{background:var(--panel);border-radius:22px;padding:14px 16px}}
h2{{font-size:14.5px;font-weight:700;margin:12px 0 8px;color:var(--ink);letter-spacing:-.01em}}
h2 small{{color:var(--ink2);font-weight:500;font-size:11.5px;margin-left:6px}}
.panel h2{{margin-top:0}}
.grid{{display:grid;grid-template-columns:1.45fr 1fr 1fr;gap:10px}}
.kpi{{background:var(--panel);border-radius:22px;padding:14px 16px;display:flex;flex-direction:column;gap:3px}}
.kl{{font-size:11.5px;color:var(--ink2);font-weight:600}} .kv{{font:500 27px/1.1 var(--num);color:var(--brand);white-space:nowrap;margin:2px 0}}
.kd{{font-size:11px;color:var(--ink2);display:flex;align-items:center;gap:6px;flex-wrap:wrap}}
.chip{{font:600 11.5px var(--num);padding:2px 8px;border-radius:999px;white-space:nowrap}}
.kpi.azul .chip{{color:var(--brand);background:var(--goodbg)}} .kpi.plata .chip{{color:var(--ink2);background:var(--platabg)}} .kpi.rojo .chip{{color:var(--bad);background:var(--badbg)}} .kpi.sinbase .chip{{color:var(--ink2);background:var(--chip)}}
.ks{{font-size:11px;color:var(--ink2);margin-top:2px}}
.kpi.hero{{background:var(--band);color:#F2F5FB;padding:16px 20px}}
.kpi.hero .kl{{color:#A9BCE6}} .kpi.hero .kv{{font-weight:300;font-size:44px;color:#8FB2FF}}
.kpi.hero .kd,.kpi.hero .ks{{color:#C8D4EE}} .kpi.hero .chip{{background:rgba(255,255,255,.12)!important}}
.kpi.hero.azul .chip{{color:#8FB2FF}} .kpi.hero.plata .chip{{color:#C8D4EE}} .kpi.hero.rojo .chip{{color:#FFB39C}} .kpi.hero.sinbase .chip{{color:#A9BCE6}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
.box h3{{margin:0 0 6px;font-size:12.5px;font-weight:700}} .box.up h3{{color:var(--brand)}} .box.dn h3{{color:var(--bad)}}
ul.rk{{list-style:none;margin:0;padding:0}} ul.rk li{{display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid var(--line)}}
ul.rk li span{{font:500 12px var(--num);white-space:nowrap}}
ul.rk li:last-child{{border-bottom:0}} .vac{{color:var(--ink2)}}
.up{{color:var(--brand)}} .down{{color:var(--bad)}} .mut{{color:var(--ink2)}} .panel.box{{color:var(--ink)}}
table{{width:100%;border-collapse:collapse;font-size:12px}}
th{{text-align:left;font-weight:700;color:var(--ink2);border-bottom:2px solid var(--ink);padding:6px 6px;font-size:9.5px;letter-spacing:.05em;text-transform:uppercase}}
td{{padding:5px 6px;border-bottom:1px solid var(--line)}} .n{{text-align:right;white-space:nowrap;font-family:var(--num)}} th.n{{text-align:right;font-family:var(--font)}}
td.key{{color:var(--brand);font-weight:500}}
td:first-child{{white-space:nowrap}}
.vc{{display:inline-block;font:600 11px var(--num);padding:1px 7px;border-radius:999px}}
.vc.azul{{color:var(--brand);background:var(--goodbg)}} .vc.plata{{color:var(--ink2);background:var(--platabg)}} .vc.rojo{{color:var(--bad);background:var(--badbg)}} .vc.sinbase{{color:var(--ink2);background:var(--chip)}}
tr.tot td{{font-weight:700;border-top:2px solid var(--line);border-bottom:0}}
.dot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;vertical-align:1px}}
.dot.azul{{background:var(--brand)}} .dot.plata{{background:var(--plata);border:1.5px solid var(--platabd)}} .dot.rojo{{background:var(--bad)}} .dot.sinbase{{background:#fff;border:1.5px solid var(--ink2)}}
.tag{{font-size:9px;color:var(--ink2);font-weight:700;background:var(--chip);border-radius:999px;padding:1px 6px;letter-spacing:.03em}}
.money{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
.big{{display:flex;gap:8px;margin-bottom:10px}} .big div{{flex:1;background:var(--chip);border-radius:16px;padding:10px 12px}}
.big div:first-child{{background:var(--band)}} .big div:first-child span{{color:#A9BCE6}} .big div:first-child b{{color:#8FB2FF;font-weight:300}}
.big span{{display:block;font-size:11px;color:var(--ink2);font-weight:600}} .big b{{font:500 20px/1.2 var(--num);color:var(--brand);white-space:nowrap}}
.aviso{{background:var(--badbg);border-radius:18px;padding:11px 16px;margin-top:12px;font-size:11.5px}} .aviso b{{color:var(--bad)}}
.aviso ul{{margin:4px 0 0;padding-left:16px}}
footer{{position:absolute;left:.42in;right:.42in;bottom:.25in;display:flex;justify-content:space-between;font-size:9.5px;color:var(--ink2);border-top:1px solid var(--line);padding-top:6px}}
.ley{{font-size:10px;color:var(--ink2);margin-top:8px}} .ley+.ley{{margin-top:3px}}
.sem{{display:flex;flex-wrap:wrap;gap:2px 14px}} .sem span{{white-space:nowrap}} .sem .dot{{margin-right:5px}}
</style></head><body>
<section class="pg">
<header><div class="brand">{logo}<div class="mark">REPORTE HYCITE · CHASEP<small>{ENCABEZADO}</small></div></div>
<div class="cut"><b>{E(titulo)}</b>Compras y ventas en USD · bonos y fondo en MXN</div></header>
<h2>Compras<small>mercancía + premiums, propias de cada distribuidor</small></h2>
<div class="grid">{kpi("Mes · " + mes_txt, k["MTD"]["mp"], k["MTD"]["pmp"], f"Solo mercancía: {usd(k['MTD']['m'])} ({fp(pct(k['MTD']['m'], k['MTD']['pm']))})", hero=True)}
{kpi(f"Año · ene–{MES[m-1][:3]} {y}", k["YTD"]["mp"], k["YTD"]["pmp"], f"Solo mercancía: {usd(k['YTD']['m'])} ({fp(pct(k['YTD']['m'], k['YTD']['pm']))})")}
{kpi("Ventas del mes", k["MTD"]["v"], k["MTD"]["pv"], f"Año: {usd(k['YTD']['v'])} ({fp(pct(k['YTD']['v'], k['YTD']['pv']))})")}</div>
<h2>Subterritorios<small>compras del mes vs mismo mes del año pasado</small></h2>
<div class="two"><div class="panel box up"><h3>▲ Top 5 que crecen</h3><ul class="rk">{lista(suben, True)}</ul></div>
<div class="panel box dn"><h3>▼ Top 5 que caen</h3><ul class="rk">{lista(bajan, False)}</ul></div></div>
<div class="panel" style="margin-top:10px"><table><thead><tr><th>Subterritorio</th><th class="n">Mes</th><th class="n">Año pasado</th><th class="n">Var.</th><th class="n">Activos</th><th class="n">Año a la fecha</th><th class="n">Var. año</th></tr></thead>
<tbody>{trs}{tot_tr}</tbody></table>
<div class="ley sem"><span><span class="dot azul"></span>azul: arriba del año pasado</span><span><span class="dot plata"></span>plata: hasta {-SEMAFORO["rojo"]:g}% abajo</span><span><span class="dot rojo"></span>rojo: más de {-SEMAFORO["rojo"]:g}% abajo</span><span><span class="dot sinbase"></span>sin base: sin año pasado (nuevo)</span></div>
<div class="ley">Activos: distribuidores con compra en el mes / con registro.</div></div>
<footer><span>Fuente: distributors.hycite.com · extraído {E(d.get('generado', ''))}</span><span>{DASH}</span></footer>
</section>
<section class="pg">
<header><div class="brand">{logo}<div class="mark">BONOS Y FONDO NL<small>{ENCABEZADO}</small></div></div><div class="cut"><b>{E(titulo)}</b>Montos en MXN</div></header>
<div class="money"><div class="panel">
<h2>Bonos mensuales</h2>
<div class="big"><div><span>Último pagado · {MES[bonos[0]['periodo'] % 100 - 1] if bonos else ''}</span><b>{mxn(bonos[0]['total']) if bonos else '—'}</b></div>
<div><span>Estimado · {MES[est.get('periodo', 0) % 100 - 1] if est else ''}</span><b>{mxn(est.get('total', 0))}</b></div></div>
<table><thead><tr><th>Mes</th><th class="n">Total MXN</th><th class="n">USD</th></tr></thead><tbody>{bon_tr}</tbody></table>
<div class="ley">El estimado del mes se ajusta hasta que Hycite procesa el bono (alrededor del día 14).</div>
</div><div class="panel">
<h2>Fondo Network Leader</h2>
<div class="big"><div><span>Saldo · {MES[f0['periodo'] % 100 - 1] if f0 else ''}</span><b>{mxn(f0['saldo']) if f0 else '—'}</b></div>
<div><span>Entró este mes</span><b>{mxn(f0['cargos']) if f0 else '—'}</b></div></div>
<table><thead><tr><th>Mes</th><th class="n">Entradas</th><th class="n">Salidas</th><th class="n">Saldo</th></tr></thead><tbody>{fon_tr}</tbody></table>
<div class="ley">Entra 1.75% de cada orden del territorio; salen reembolsos y cancelaciones.</div>
</div></div>
{f'<div class="aviso"><b>Avisos de validación</b><ul>{av}</ul></div>' if av else ''}
<footer><span>Documento privado · no reenviar fuera del equipo directivo</span><span>{DASH}</span></footer>
</section></body></html>"""


def texto_resumen(A):
    """El texto de out/resumen.txt (mensaje de WhatsApp / notificación)."""
    titulo, mes_txt, k, suben, bajan, bonos, est, avisos = A["titulo"], A["mes_txt"], A["k"], A["suben"], A["bajan"], A["bonos"], A["est"], A["avisos"]
    f0 = A["fondo"][0] if A["fondo"] else None

    def linea(x):
        return f"{x['k']} {usd(x['dv'])} ({fp(x['p'])})"
    t = [f"📊 *Reporte Hycite CHASEP · {titulo}*",
         f"Compras {mes_txt}: {usd(k['MTD']['mp'])} USD ({fp(pct(k['MTD']['mp'], k['MTD']['pmp']))}) · solo mercancía {usd(k['MTD']['m'])} ({fp(pct(k['MTD']['m'], k['MTD']['pm']))})",
         f"Compras año: {usd(k['YTD']['mp'])} ({fp(pct(k['YTD']['mp'], k['YTD']['pmp']))}) · solo mercancía {usd(k['YTD']['m'])} ({fp(pct(k['YTD']['m'], k['YTD']['pm']))})",
         A.get("linea_mes") or "",
         A.get("linea_redes") or "",
         f"Ventas mes: {usd(k['MTD']['v'])} ({fp(pct(k['MTD']['v'], k['MTD']['pv']))}) · año {usd(k['YTD']['v'])} ({fp(pct(k['YTD']['v'], k['YTD']['pv']))})",
         "▲ Crecen: " + ("; ".join(linea(x) for x in suben) or "ninguno"),
         "▼ Caen: " + ("; ".join(linea(x) for x in bajan) or "ninguno"),
         (f"Bono {MES[bonos[0]['periodo'] % 100 - 1]}: {mxn(bonos[0]['total'])} MXN · estimado {MES[est.get('periodo', 0) % 100 - 1]}: {mxn(est.get('total', 0))}" if bonos else ""),
         (f"Fondo NL: {mxn(f0['saldo'])} MXN" if f0 else ""),
         (f"⚠️ Avisos: {len(avisos)} (ver PDF)" if avisos else "Sin avisos de validación"),
         DASH]
    return "\n".join(x for x in t if x)


def render(A):
    doc = html_reporte(A)
    out_dir = os.path.join(ROOT, "out")
    os.makedirs(out_dir, exist_ok=True)
    nombre = f"Reporte_Hycite_CHASEP_{A['fecha_corte']}{'_cierre' if A['cierre'] else ''}.pdf"
    pdf = os.path.join(out_dir, nombre)
    hp = os.path.join(out_dir, "reporte.html")
    open(hp, "w").write(doc)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto("file://" + hp)
        pg.wait_for_timeout(1500)
        try:  # espera las fuentes Outfit / Plus Jakarta Sans (si no hay red, usa la sans del sistema)
            pg.evaluate("document.fonts.ready.then(()=>true)")
        except Exception:
            pass
        pg.pdf(path=pdf, format="Letter", print_background=True, prefer_css_page_size=True)
        b.close()

    txt = texto_resumen(A)
    open(os.path.join(out_dir, "resumen.txt"), "w").write(txt)
    print(json.dumps({"pdf": pdf, "file": nombre, "resumen": os.path.join(out_dir, "resumen.txt")}, ensure_ascii=False))


def main():
    a = sys.argv[1:]
    if "--agg-in" in a:
        with open(a[a.index("--agg-in") + 1]) as f:
            A = json.load(f)
    else:
        with open(os.path.join(ROOT, "data", "latest.json")) as f:
            d = json.load(f)
        pv = os.path.join(ROOT, "out", "privado.json")  # bonos y fondo en claro (solo local)
        if os.path.exists(pv):
            d.update(json.load(open(pv)))
        A = calcular(d)
    for opcion, llave in (("--linea", "linea_redes"), ("--linea-mes", "linea_mes")):
        if opcion in a:  # solo la línea de las tres redes (año a la fecha, o el mes del corte), sin Playwright
            if not A.get(llave):
                return "ERROR: no hay línea de redes: " + "; ".join(x for x in A.get("avisos", []) if "CHASEP Global" in x)
            print(A[llave])
            return
    if "--agg-out" in a:  # solo calcula (sin Playwright), p. ej. en la Mac
        with open(a[a.index("--agg-out") + 1], "w") as f:
            json.dump(A, f, ensure_ascii=False, separators=(",", ":"))
        return
    render(A)


if __name__ == "__main__":
    sys.exit(main())
