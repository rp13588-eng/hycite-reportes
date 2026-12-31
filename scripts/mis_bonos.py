#!/usr/bin/env python3
"""Mis bonos y fondo NL: el reporte privado de Alejandro, aparte del reporte de los equipos.

Pedido de Alejandro (14-dic-2026): sus bonos y su fondo NL van en un archivo y un HTML aparte, privados; nunca se
comparten con los equipos en ningún reporte. Por eso este reporte:
  - lee out/privado.json (lo deja build_data.py) y, si está, out/bonos_detalle.json (lo deja parse_bonos.py);
  - escribe solo en out/ (está en .gitignore: nunca se sube ni lo publica GitHub Pages):
      out/Mis_Bonos_NL_<fecha>.html   autocontenido, abre sin internet
      out/Mis_Bonos_NL_<fecha>.pdf    carta
  - imprime un JSON con las rutas, la línea para el kpi de la tarjeta y el texto del pie.

Uso:
  python3 -I scripts/mis_bonos.py            HTML y PDF (el PDF necesita Playwright)
  python3 -I scripts/mis_bonos.py --sin-pdf  solo el HTML
  python3 -I scripts/mis_bonos.py --kpi      solo imprime la línea del kpi (no escribe nada)
Montos en MXN, tal cual del portal.
"""
import html as H
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdf_reporte as R  # noqa: E402  (mismo estilo, logo y formato de cifras que el PDF del equipo)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MES = R.MES
CONCEPTOS = {"Purchase Discount": "Purchase Discount", "Elite Bonus": "Elite Bonus", "Leadership Bonus": "Leadership Bonus",
             "Finance Charge Rebate": "Finance Charge Rebate", "Price Level Rebate": "Price Level Rebate",
             "Territory Director Premium Rebate": "TD Premium Rebate", "Recruiter Bonus": "Recruiter Bonus"}
ENCABEZADO = "Territorio 13588 · Alejandro Sepúlveda"
FILAS = 13            # meses en las tablas: el último año completo y el mismo mes del año anterior
SCREEN = """
@media screen{body{background:var(--bg)}.pg{width:auto;max-width:8.5in;height:auto;min-height:0;margin:0 auto 16px;overflow:visible}
footer{position:static;margin-top:14px}}
@media screen and (max-width:700px){.pg{padding:16px 12px}.money{grid-template-columns:1fr}.big{flex-wrap:wrap}
.big div{min-width:45%}.dos{grid-template-columns:1fr}header{flex-wrap:wrap}.cut{text-align:left}table{font-size:11px}th,td{padding:4px 5px}}
.dos{display:grid;grid-template-columns:3fr 2fr;gap:12px;margin-top:12px}.dos>:only-child{grid-column:1/-1}
.tabla{overflow-x:auto;-webkit-overflow-scrolling:touch}
.priv{display:inline-block;font:700 10px var(--font);letter-spacing:.06em;color:var(--band);background:var(--goodbg);border-radius:999px;padding:2px 9px;margin-left:6px;vertical-align:3px}
"""


def mes_anio(p):
    return f"{MES[p % 100 - 1]} {p // 100}"


def titulo_corte(d):
    y, m = R.periodo_label(d)
    f = d["fecha_corte"]
    if d.get("tipo_corte") == "cierre":
        return f"Cierre de {MES[m - 1]} {y}"
    return f"Corte al {int(f[8:])} de {MES[int(f[5:7]) - 1]} {f[:4]}"


def por_anio(bonos, m):
    """Bonos por año, del más nuevo al más viejo: el tramo ene–<m> (m = mes del último bono pagado) y el año completo.
    Solo se compara contra el año anterior cuando los dos tienen todos sus meses; el año en curso no tiene año completo."""
    por = {}
    for x in bonos:
        por.setdefault(x["periodo"] // 100, {})[x["periodo"] % 100] = x["total"]
    filas = []
    for y in sorted(por, reverse=True):
        meses = por[y]
        filas.append(dict(anio=y, desde=min(meses) if min(meses) > 1 else None,
                          tramo=sum(v for k, v in meses.items() if k <= m),
                          tramo_lleno=all(k in meses for k in range(1, m + 1)),
                          total=sum(meses.values()) if len(meses) == 12 else None))
    for i, a in enumerate(filas):
        b = filas[i + 1] if i + 1 < len(filas) and filas[i + 1]["anio"] == a["anio"] - 1 else None
        a["vs_tramo"] = R.pct(a["tramo"], b["tramo"]) if b and a["tramo_lleno"] and b["tramo_lleno"] else None
        a["vs_total"] = R.pct(a["total"], b["total"]) if b and a["total"] is not None and b["total"] is not None else None
    return filas


def calcular(d, priv, detalle=None):
    """Lo que enseña el reporte privado. d = corte público (data/latest.json); priv = out/privado.json."""
    bonos = sorted(priv.get("bonos") or [], key=lambda x: -x["periodo"])
    fondo = sorted(priv.get("fondo") or [], key=lambda x: -x["periodo"])
    est = (priv.get("bono_estimado") or [None])[0]
    u = bonos[0] if bonos else None
    por_periodo = {x["periodo"]: x for x in bonos}
    previo = por_periodo.get(u["periodo"] - 100) if u else None          # mismo mes del año pasado (como el dashboard)
    y, m = (u["periodo"] // 100, u["periodo"] % 100) if u else (None, None)
    acum = lambda yy: sum(x["total"] for x in bonos if x["periodo"] // 100 == yy and x["periodo"] % 100 <= m)
    f0 = fondo[0] if fondo else None
    fy = f0["periodo"] // 100 if f0 else None
    reemb = [x for x in (priv.get("fondo_reembolsos") or []) if fy and str(x.get("fecha", "")).startswith(str(fy))]
    conceptos, mes_conceptos = None, None
    if detalle:
        clave = str(u["periodo"]) if u and str(u["periodo"]) in detalle else max(detalle)
        conceptos, mes_conceptos = detalle[clave], int(clave)
    return dict(titulo=titulo_corte(d), fecha_corte=d["fecha_corte"], cierre=d.get("tipo_corte") == "cierre",
                generado=d.get("generado", ""), bonos=bonos, fondo=fondo, ultimo=u, previo=previo, estimado=est,
                anio=y, mes_ultimo=m, acumulado=acum(y) if u else 0.0, acumulado_ant=acum(y - 1) if u else 0.0,
                fondo0=f0, aportado=sum(x["cargos"] for x in fondo if f0 and x["periodo"] // 100 == fy),
                reembolsos=reemb, todos_reembolsos=list(priv.get("fondo_reembolsos") or []),
                cancelaciones=dict(priv.get("fondo_cancelaciones") or {}), conceptos=conceptos, mes_conceptos=mes_conceptos, por_anio=por_anio(bonos, m) if u else [],
                avisos=list(d.get("errores") or []) + list(priv.get("avisos") or []))


def linea_kpi(M):
    u, f0 = M["ultimo"], M["fondo0"]
    partes = []
    if u:
        partes.append(f"Bono {MES[u['periodo'] % 100 - 1]}: {R.mxn(u['total'])} MXN")
    if f0:
        partes.append(f"Fondo NL: {R.mxn(f0['saldo'])} MXN")
    return " · ".join(partes) or "Sin bonos ni fondo NL en este corte"


def texto_pie(M):
    u, p, e, f0 = M["ultimo"], M["previo"], M["estimado"], M["fondo0"]
    t = [f"💰 Mis bonos y fondo NL · {M['titulo']}"]
    if u:
        t.append(f"Bono {mes_anio(u['periodo'])}: {R.mxn(u['total'])} MXN"
                 + (f" (vs {R.mxn(p['total'])} de {mes_anio(p['periodo'])})" if p else ""))
    if e:
        t.append(f"Estimado {MES[e['periodo'] % 100 - 1]}: {R.mxn(e['total'])} MXN")
    if u:
        t.append(f"Año {M['anio']}: {R.mxn(M['acumulado'])} MXN ({R.fp(R.pct(M['acumulado'], M['acumulado_ant']))} vs "
                 f"ene–{MES[M['mes_ultimo'] - 1][:3]} {M['anio'] - 1})")
    if f0:
        t.append(f"Fondo NL al cierre de {mes_anio(f0['periodo'])}: {R.mxn(f0['saldo'])} MXN · entró {R.mxn(f0['cargos'])} este mes")
    if not (u or f0):
        t.append("Sin bonos ni fondo NL en este corte")
    return "\n".join(t)


def _vs(a, b):
    p = R.pct(a, b)
    return f'<span class="vc {R.luz(p)}">{R.fp(p)}</span>' if b else '<span class="mut">—</span>'


CUENTAS_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mis_bonos_cuentas.js")
CUENTAS_CSS = """
@media print{.solo-pantalla{display:none!important}}
.ir{display:inline-block;margin:0 0 10px;font:600 12px var(--font);color:var(--brand);text-decoration:none}
#cuentas .ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:4px 0 10px}
#cuentas button,#cuentas select{font:600 12px var(--font);border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:999px;padding:5px 12px;cursor:pointer}
#cuentas button.on{background:var(--band);color:#fff;border-color:var(--band)}
#cuentas .big small{display:block;font:500 11px var(--font);color:var(--ink2);margin-top:4px}
#cuentas .big div:first-child small{color:#C9D5EE}
#cuentas .nota{color:var(--bad);font-size:11.5px;min-height:1em}
"""


def _js_cuentas():
    with open(CUENTAS_JS, encoding="utf-8") as f:
        return f.read().replace("</script", "<\\/script")


def _datos_cuentas(M):
    d = {"bonos": [{"periodo": x["periodo"], "total": x["total"]} for x in M["bonos"]],
         "fondo": [{"periodo": x["periodo"], "cargos": x["cargos"], "pagos": x["pagos"], "saldo": x["saldo"]} for x in M["fondo"]],
         # mes que va a medias en un corte semanal (el fondo trae el mes del corte); en un cierre todos están completos
         "en_curso": None if M["cierre"] else int(M["fecha_corte"][:7].replace("-", "")),
         # historia para la siguiente corrida desde el correo de Muse (muse_correo.historia_previa; 31-dic-2026)
         "reembolsos": M.get("todos_reembolsos", []), "cancelaciones": M.get("cancelaciones", {})}
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def html(M, fuentes=False):
    """El reporte privado en HTML autocontenido (sin internet). fuentes=True solo para convertirlo a PDF."""
    E = H.escape
    u, p, e, f0 = M["ultimo"], M["previo"], M["estimado"], M["fondo0"]
    por = {x["periodo"]: x for x in M["bonos"]}
    bon_tr = "".join(
        f'<tr><td>{mes_anio(x["periodo"]).capitalize()}</td><td class="n key"><b>{R.mxn(x["total"])}</b></td>'
        f'<td class="n">{_vs(x["total"], (por.get(x["periodo"] - 100) or {}).get("total"))}</td>'
        f'<td class="n">{R.mxn(x.get("overrides", 0))}</td>'
        f'<td class="n{" down" if x.get("ajuste", 0) < 0 else " mut"}">{R.mxn(x["ajuste"]) if x.get("ajuste") else "—"}</td>'
        f'<td class="n mut">{R.usd(x.get("total_usd", 0))} USD</td></tr>' for x in M["bonos"][:FILAS])
    fon_tr = "".join(
        f'<tr><td>{mes_anio(x["periodo"]).capitalize()}</td><td class="n">{R.mxn(x["cargos"])}</td>'
        f'<td class="n{" down" if x["pagos"] < 0 else ""}">{R.mxn(x["pagos"])}</td><td class="n key"><b>{R.mxn(x["saldo"])}</b></td></tr>'
        for x in M["fondo"][:FILAS])
    re_tr = "".join(
        f'<tr><td>{E(x.get("fecha", ""))}</td><td class="n">{R.mxn(x["monto"])}</td><td>{E(x.get("desc", ""))}</td></tr>'
        for x in M["reembolsos"][:15])
    conc = ""
    if M["conceptos"]:
        c = M["conceptos"]
        filas = "".join(f'<tr><td>{E(CONCEPTOS.get(k, k))}</td><td class="n key">{R.mxn(v)}</td></tr>'
                        for k, v in sorted((c.get("conceptos") or {}).items(), key=lambda kv: -kv[1]))
        tot = (f'<tr class="tot"><td>Total factura</td><td class="n">{R.mxn(c["total_factura"])}</td></tr>'
               if c.get("total_factura") is not None else "")
        conc = (f'<div class="panel"><h2>Bonos por concepto<small>{E(mes_anio(M["mes_conceptos"]))} · '
                f'MXN con IVA, de tu estado de cuenta de bonos</small></h2><div class="tabla"><table><thead><tr><th>Concepto</th><th class="n">MXN</th>'
                f'</tr></thead><tbody>{filas}{tot}</tbody></table></div></div>')
    anios = ""
    if M["por_anio"]:
        def _p(v):
            return f'<span class="vc {R.luz(v)}">{R.fp(v)}</span>' if v is not None else '<span class="mut">—</span>'
        tr = "".join(
            f'<tr><td>{a["anio"]}{" (desde " + MES[a["desde"] - 1][:3] + ")" if a["desde"] else ""}</td>'
            f'<td class="n key"><b>{R.mxn(a["tramo"])}</b></td><td class="n">{_p(a["vs_tramo"])}</td>'
            f'<td class="n">{R.mxn(a["total"]) if a["total"] is not None else ("<span class=mut>en curso</span>" if a["anio"] == M["anio"] else "<span class=mut>—</span>")}</td>'
            f'<td class="n">{_p(a["vs_total"])}</td></tr>' for a in M["por_anio"])
        mm = MES[M["mes_ultimo"] - 1][:3]
        anios = (f'<div class="panel"><h2>Comparativo por año<small>se compara solo contra años con todos sus meses</small></h2><div class="tabla"><table><thead><tr><th>Año</th>'
                 f'<th class="n">Ene–{mm}</th><th class="n">vs año ant.</th><th class="n">Año completo</th>'
                 f'<th class="n">vs año ant.</th></tr></thead><tbody>{tr}</tbody></table></div></div>')
    big_b = (f'<div><span>Último pagado · {E(mes_anio(u["periodo"]))}</span><b>{R.mxn(u["total"])}</b></div>' if u else
             '<div><span>Último pagado</span><b>—</b></div>')
    big_b += (f'<div><span>Estimado · {E(MES[e["periodo"] % 100 - 1])}</span><b>{R.mxn(e["total"])}</b></div>' if e else "")
    big_b += (f'<div><span>Año {M["anio"]} · ene–{MES[M["mes_ultimo"] - 1][:3]}</span><b>{R.mxn(M["acumulado"])}</b></div>' if u else "")
    ctx_b = ""
    if u:
        ctx_b = (f'<p class="ley">{"Contra " + R.mxn(p["total"]) + " de " + E(mes_anio(p["periodo"])) + " (" + R.fp(R.pct(u["total"], p["total"])) + "). " if p else ""}'
                 f'En el año llevas {R.mxn(M["acumulado"])}: {R.fp(R.pct(M["acumulado"], M["acumulado_ant"]))} contra el mismo tramo de {M["anio"] - 1}.'
                 f' El estimado se ajusta hasta que Hycite procesa el bono (alrededor del día 14).</p>')
    big_f = (f'<div><span>Saldo · {E(mes_anio(f0["periodo"]))}</span><b>{R.mxn(f0["saldo"])}</b></div>'
             f'<div><span>Entró este mes</span><b>{R.mxn(f0["cargos"])}</b></div>'
             f'<div><span>Aportado en {f0["periodo"] // 100}</span><b>{R.mxn(M["aportado"])}</b></div>') if f0 else '<div><span>Saldo</span><b>—</b></div>'
    av = "".join(f"<li>{E(a)}</li>" for a in M["avisos"])
    logo = R.logo_img()
    fuente = ('<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600&family=Plus+Jakarta+Sans:'
              'wght@400;500;600;700;800&display=swap" rel="stylesheet">') if fuentes else ""
    cab = (f'<header><div class="brand">{logo}<div class="mark">MIS BONOS Y FONDO NL<span class="priv">PRIVADO</span>'
           f'<small>{ENCABEZADO}</small></div></div><div class="cut"><b>{E(M["titulo"])}</b>Montos en MXN</div></header>')
    pie = (f'<footer><span>Privado · solo para Alejandro Sepúlveda · no se reenvía a los equipos</span>'
           f'<span>Fuente: distributors.hycite.com · extraído {E(M["generado"])}</span></footer>')
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mis bonos y fondo NL · {E(M["titulo"])}</title>{fuente}
<style>
{R.CSS}{SCREEN}{CUENTAS_CSS}</style></head><body>
<section class="pg">
{cab}
<a class="ir solo-pantalla" href="#cuentas">Haz tus cuentas: escoge meses, suma y compara →</a>
<div class="panel"><h2>Bonos mensuales</h2>
<div class="big">{big_b}</div>{ctx_b}
<div class="tabla"><table><thead><tr><th>Mes</th><th class="n">Total pagado</th><th class="n">vs año pasado</th><th class="n">Bonos</th><th class="n">Ajuste reserva</th><th class="n">USD</th></tr></thead><tbody>{bon_tr}</tbody></table></div>
</div>{f'<div class="dos">{anios}{conc}</div>' if anios or conc else ''}
{pie}
</section>
<section class="pg">
{cab}
<div class="panel"><h2>Fondo Network Leader</h2>
<div class="big">{big_f}</div>
<div class="tabla"><table><thead><tr><th>Mes</th><th class="n">Entradas</th><th class="n">Salidas</th><th class="n">Saldo</th></tr></thead><tbody>{fon_tr}</tbody></table></div>
<div class="ley">Entra 1.75% de cada orden del territorio; salen reembolsos y cancelaciones.</div></div>
{f'<div class="panel" style="margin-top:12px"><h2>Reembolsos de {f0["periodo"] // 100}</h2><div class="tabla"><table><thead><tr><th>Fecha</th><th class="n">Monto</th><th>Concepto</th></tr></thead><tbody>{re_tr}</tbody></table></div></div>' if re_tr else ''}
{f'<div class="aviso"><b>Avisos de validación del corte</b> (revisar antes de reenviar el reporte del equipo)<ul>{av}</ul></div>' if av else ''}
{pie}
</section>
<section class="pg solo-pantalla" id="cuentas">
{cab}
<div class="panel"><h2>Haz tus cuentas<small>escoge los meses: suma y comparación contra el mismo periodo del año anterior</small></h2>
<div class="ctl"><button type="button" data-t="bonos">Bonos</button><button type="button" data-t="fondo">Fondo NL</button>
<span>De</span><select id="c-desde" aria-label="Desde"></select><span>a</span><select id="c-hasta" aria-label="Hasta"></select></div>
<div class="ctl" id="c-atajos"></div>
<div class="big" id="c-big"></div><p class="nota" id="c-nota"></p>
<div class="tabla"><table id="c-tabla"></table></div></div>
</section>
<script type="application/json" id="datos-cuentas">{_datos_cuentas(M)}</script>
<script>{_js_cuentas()}</script></body></html>"""


def _leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def pdf_de(doc, destino):
    """Convierte el HTML a PDF carta con Playwright (como pdf_reporte.py)."""
    from playwright.sync_api import sync_playwright
    tmp = destino[:-4] + ".tmp.html"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(doc)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto("file://" + tmp)
            pg.wait_for_timeout(1500)
            try:
                pg.evaluate("document.fonts.ready.then(()=>true)")
            except Exception:
                pass
            pg.emulate_media(media="print")
            pg.pdf(path=destino, format="Letter", print_background=True, prefer_css_page_size=True)
            b.close()
    finally:
        os.remove(tmp)


def main():
    a = sys.argv[1:]
    out = os.path.join(ROOT, "out")
    pv = os.path.join(out, "privado.json")
    if not os.path.exists(pv):
        return "ERROR: falta out/privado.json (lo deja build_data.py al armar el corte). No escribí nada."
    d = _leer(os.path.join(ROOT, "data", "latest.json"))
    det_p = os.path.join(out, "bonos_detalle.json")
    M = calcular(d, _leer(pv), _leer(det_p) if os.path.exists(det_p) else None)
    if "--kpi" in a:
        print(linea_kpi(M))
        return None
    base = os.path.join(out, f"Mis_Bonos_NL_{M['fecha_corte']}")
    with open(base + ".html", "w", encoding="utf-8") as f:
        f.write(html(M))
    pdf = None
    if "--sin-pdf" not in a:
        pdf = base + ".pdf"
        pdf_de(html(M, fuentes=True), pdf)
    print(json.dumps({"html": base + ".html", "pdf": pdf, "kpi": linea_kpi(M), "pie": texto_pie(M)}, ensure_ascii=False))
    return None


if __name__ == "__main__":
    sys.exit(main())
