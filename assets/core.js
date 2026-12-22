/* Lógica del dashboard de Compras CHASEP (sin DOM): redes, filtros combinables, sumas y grupos.
   La usa index.html (window.ComprasCore) y la prueban tools/compras/tests/ con `node --test`.
   Regla: aquí solo se filtra y se suma lo que trae la fuente oficial; ningún monto se ajusta. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.ComprasCore = api;
})(typeof self !== 'undefined' ? self : this, function () {
  const SIN_SUC = 'SIN SUCURSAL';
  const SIN_NIV = 'SIN NIVEL';
  // Redes (Alejandro, 7-dic-2026): CHASEP Global = todo; CHASEP = todo menos la red MEJAB (incluye Healthy,
  // HLC, Avantra, Impact, Venture); MEJAB = MEJAB + Cyclico + Jonphilip. Es el campo `pr` (premier) del corte.
  const REDES = [['', 'CHASEP Global'], ['CHASEP', 'CHASEP'], ['MEJAB', 'MEJAB']];
  const RANGO = ['PNL', 'ROYAL', 'BLUE', 'N1', 'N2', 'N3', 'N4', 'DJ'];
  // Dimensiones de selección múltiple: valor de la fila para cada una
  const DIMS = {
    subs: d => d.st,
    cias: d => d.co,
    ids: d => d.id,
    sucs: d => d.suc || SIN_SUC,
    nivs: d => d.niv || SIN_NIV,
  };
  // Si hay 2 o más elegidos en varias dimensiones, el grupo es el de la más específica
  const ORDEN_GRUPO = ['ids', 'cias', 'subs', 'sucs', 'nivs'];

  const conMov = d => Math.abs(d.a) >= 0.005;   // tuvo movimiento (incluye notas de crédito negativas)
  const esNuevo = d => !!d.nv && !d.bj;         // una baja nunca es "nuevo"
  const compro = d => d.a > 0.005;              // actividad: compra o venta positiva en el periodo

  // Agrega sucursal, nivel y sponsor a cada fila del corte: primero la hoja oficial (data/compras/estructura.json),
  // luego la estructura del portal (bajas que ya no están en la hoja). No toca montos ni `nv` (nuevo).
  function enriquecer(dist, hoja, portal) {
    const H = (hoja && hoja.distribuidores) || {};
    const P = (portal && portal.distribuidores) || {};
    return dist.map(d => {
      const x = H[d.id] || P[d.id] || {};
      return { ...d, suc: x.suc || '', niv: x.nv || '', sp: x.sp || x.p || '' };
    });
  }

  function pasaEstado(d, estado) {
    if (estado === 'baja') return !!d.bj;
    if (estado === 'vigentes') return !d.bj;
    if (estado === 'con_actividad') return conMov(d);
    if (estado === 'sin_actividad') return !conMov(d) && !d.bj;
    if (estado === 'nuevo') return esNuevo(d);
    return true;
  }

  // ---- Semáforo de variación contra la base (año anterior o periodo anterior). Umbrales en %, configurables:
  // azul si la variación es >= cfg.azul; rojo si es < cfg.rojo; plateado en medio; "sinbase" si la base es 0
  // (sin base no existe porcentaje: nunca se pinta azul ni rojo).
  const SEMAFORO_BASE = Object.freeze({ azul: 0, rojo: -10 });
  const COLORES_SEM = ['azul', 'plata', 'rojo', 'sinbase'];
  // Hay base solo si es positiva: contra un año pasado en cero o en negativo (más devoluciones que compras)
  // no existe porcentaje.
  const TIENE_BASE = b => b > 0.005;
  function normalizarSemaforo(cfg) {
    const num = (v, base) => (v === '' || v === null || v === undefined || !Number.isFinite(Number(v)) ? base : Number(v));
    const azul = num(cfg && cfg.azul, SEMAFORO_BASE.azul);
    const rojo = num(cfg && cfg.rojo, SEMAFORO_BASE.rojo);
    return { azul, rojo: Math.min(rojo, azul) };
  }
  // Color de un porcentaje ya calculado (null = sin base).
  function semaforoPct(pct, cfg) {
    if (pct === null || pct === undefined || !Number.isFinite(pct)) return 'sinbase';
    const c = normalizarSemaforo(cfg);
    return pct >= c.azul ? 'azul' : pct < c.rojo ? 'rojo' : 'plata';
  }
  function semaforo(a, b, cfg) {
    return TIENE_BASE(b) ? semaforoPct((a - b) / b * 100, cfg) : 'sinbase';
  }
  function conteoSemaforo(items, cfg) {
    const c = normalizarSemaforo(cfg);
    const out = { azul: 0, plata: 0, rojo: 0, sinbase: 0 };
    for (const x of items) out[semaforo(x.a, x.b, c)]++;
    return out;
  }

  // f = { red, subs[], cias[], ids[], sucs[], nivs[], estado, buscar, sem[], semCfg }. Lista vacía = todos.
  function filtrar(filas, f) {
    f = f || {};
    const buscar = (f.buscar || '').trim().toLowerCase();
    const sets = Object.keys(DIMS)
      .filter(k => f[k] && f[k].length)
      .map(k => [DIMS[k], new Set(f[k])]);
    const sem = f.sem && f.sem.length ? new Set(f.sem) : null;
    const semCfg = sem && normalizarSemaforo(f.semCfg);
    return filas.filter(d => {
      if (f.red && d.pr !== f.red) return false;
      for (const [valor, set] of sets) if (!set.has(valor(d))) return false;
      if (sem && !sem.has(semaforo(d.a, d.b, semCfg))) return false;
      if (buscar && !(String(d.nm).toLowerCase().includes(buscar) || String(d.id).includes(buscar))) return false;
      return pasaEstado(d, f.estado);
    });
  }

  function totales(filas) {
    let a = 0, b = 0, mov = 0, bajas = 0;
    for (const d of filas) { a += d.a; b += d.b; if (conMov(d)) mov++; if (d.bj) bajas++; }
    return { a, b, n: filas.length, conMov: mov, bajas, varPct: TIENE_BASE(b) ? (a - b) / b * 100 : null };
  }

  const alFinal = v => (v === SIN_SUC || v === SIN_NIV || v === 'SIN CLASIFICAR' ? 1 : 0);
  function ordenar(dim, x, y) {
    if (alFinal(x.v) !== alFinal(y.v)) return alFinal(x.v) - alFinal(y.v);
    if (dim === 'nivs') {
      const i = RANGO.indexOf(x.v), j = RANGO.indexOf(y.v);
      if (i !== j) return (i < 0 ? 99 : i) - (j < 0 ? 99 : j);
    }
    return String(x.t).localeCompare(String(y.t), 'es');
  }

  // Orden de dependencia de los filtros: cada uno ofrece lo que existe con los de arriba ya puestos
  // (la red acota todo; estado y buscar no achican las listas).
  const CASCADA = ['subs', 'cias', 'sucs', 'nivs', 'ids'];
  function arribaDe(f, dim) {
    const g = { red: f && f.red };
    for (const k of CASCADA) { if (k === dim) break; g[k] = (f && f[k]) || []; }
    return g;
  }

  // Valores disponibles de una dimensión: [{ v: valor, t: texto, n: distribuidores, a: compras actuales }]
  function opciones(filas, f, dim) {
    const valor = DIMS[dim];
    const m = new Map();
    for (const d of filtrar(filas, arribaDe(f, dim))) {
      const v = valor(d);
      const o = m.get(v) || { v, t: dim === 'ids' ? d.nm : v, n: 0, a: 0 };
      o.n++; o.a += d.a;
      m.set(v, o);
    }
    return [...m.values()].sort((x, y) => ordenar(dim, x, y));
  }

  // Quita de cada selección lo que ya no existe con los filtros de arriba (ej. cambiar de red)
  function podar(filas, f) {
    const g = { ...f };
    for (const dim of CASCADA) {
      const hay = new Set(opciones(filas, g, dim).map(o => o.v));
      g[dim] = (g[dim] || []).filter(v => hay.has(v));
    }
    return g;
  }

  const valorDe = dim => (dim === 'red' ? d => d.pr : DIMS[dim]);

  function agrupar(filas, dim) {
    const valor = valorDe(dim);
    const m = new Map();
    for (const d of filas) {
      const k = valor(d);
      const g = m.get(k) || { k, a: 0, b: 0, n: 0, vig: 0, act: 0 };
      g.a += d.a; g.b += d.b; g.n++;
      if (!d.bj) { g.vig++; if (compro(d)) g.act++; }
      m.set(k, g);
    }
    return [...m.values()].sort((x, y) => y.a - x.a);
  }

  // Activos = vigentes (no bajas) con compra o venta positiva en el periodo. Una nota de crédito sola no es
  // actividad. El promedio es el total del grupo entre sus activos (así lo enseña CHASEP interno).
  function actividad(filas) {
    let vigentes = 0, activos = 0, a = 0;
    for (const d of filas) { a += d.a; if (!d.bj) { vigentes++; if (compro(d)) activos++; } }
    return { vigentes, activos, promedio: activos ? a / activos : 0 };
  }

  // Concepto de compras: 'MP' (mercancía + premiums, como viene), 'M' (solo mercancía: a = am, b = bm) o 'T'
  // (total con misceláneos, como el portal: a = at, b = bt). Las filas que no lo traen aparte (ventas, cortes viejos)
  // quedan igual. No toca las originales.
  function conConcepto(filas, concepto) {
    const [ka, kb] = concepto === 'M' ? ['am', 'bm'] : concepto === 'T' ? ['at', 'bt'] : [null, null];
    if (!ka) return filas;
    return filas.map(d => (d[ka] !== undefined && d[kb] !== undefined ? { ...d, a: d[ka], b: d[kb] } : d));
  }

  // ---- Formato de números, igual en todos los dashboards
  const numero = v => (Number.isFinite(Number(v)) ? Number(v) : 0);
  function usd(v, dec) {
    const n = numero(v), d = dec || 0;
    const t = Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
    return (n < 0 && Number(t.replace(/,/g, '')) !== 0 ? '-' : '') + '$' + t;
  }
  function usdCorto(v) {
    const n = numero(v), a = Math.abs(n), s = n < 0 ? '-' : '';
    return s + '$' + (a >= 1e6 ? (a / 1e6).toFixed(2) + 'M' : a >= 1e3 ? (a / 1e3).toFixed(0) + 'k' : String(Math.round(a)));
  }
  const variacion = (a, b) => (TIENE_BASE(b) ? (a - b) / b * 100 : null);
  const pctTexto = (p, sinBase) => (p === null || p === undefined || !Number.isFinite(p)
    ? (sinBase === undefined ? '—' : sinBase) : (p > 0 ? '+' : '') + p.toFixed(1) + '%');

  // ---- Rankings. Elementos comparables de un nivel: [{ k: clave, t: texto, a, b, n }] de mayor a menor compra.
  // nivel = 'ids' (distribuidor) | 'cias' | 'subs' | 'sucs' | 'nivs' | 'red'
  function elementos(filas, nivel) {
    if (nivel === 'ids') {
      return filas.map(d => ({ k: d.id, t: d.nm, a: d.a, b: d.b, n: 1 })).sort((x, y) => y.a - x.a);
    }
    return agrupar(filas, nivel).map(g => ({ k: g.k, t: g.k, a: g.a, b: g.b, n: g.n }));
  }

  // op = { tipo: 'top' | 'bottom' | 'subieron' | 'bajaron', n, por: 'usd' | 'pct' }
  //   top       los N con más compras
  //   bottom    los N con menos compras entre los que sí compraron (a > 0)
  //   subieron  los N que más subieron contra la base; bajaron, los N que más bajaron.
  //             por 'usd' ordena por diferencia en dólares; por 'pct', por porcentaje (solo quienes tienen base).
  // Cada elemento sale con dif (a − b) y pct (null si no hay base). No altera la lista original.
  function ranking(items, op) {
    op = op || {};
    const n = Math.max(1, Math.floor(Number(op.n) || 10));
    const pct = op.por === 'pct';
    let r = items.map(x => ({ ...x, dif: x.a - x.b, pct: TIENE_BASE(x.b) ? (x.a - x.b) / x.b * 100 : null }));
    if (op.tipo === 'bottom') {
      r = r.filter(x => x.a > 0.005).sort((x, y) => x.a - y.a);
    } else if (op.tipo === 'subieron' || op.tipo === 'bajaron') {
      const sube = op.tipo === 'subieron';
      r = r.filter(x => (sube ? x.dif > 0.005 : x.dif < -0.005) && (!pct || x.pct !== null));
      const clave = pct ? 'pct' : 'dif';
      r.sort((x, y) => (sube ? y[clave] - x[clave] : x[clave] - y[clave]));
    } else {
      r.sort((x, y) => y.a - x.a);
    }
    return r.slice(0, n);
  }

  function etiquetaGrupo(nombres) {
    if (nombres.length <= 3) return nombres.join(' + ');
    return nombres.slice(0, 3).join(' + ') + ' + ' + (nombres.length - 3) + ' más';
  }

  function grupoActivo(f) {
    for (const dim of ORDEN_GRUPO) if (f && f[dim] && f[dim].length >= 2) return { dim, valores: f[dim] };
    return null;
  }

  // La selección (2 o más de una dimensión) como una sola barra, junto a los demás de esa dimensión
  // que pasan el resto de los filtros.
  function agruparConGrupo(filas, f, dim) {
    const sel = (f && f[dim]) || [];
    if (!DIMS[dim] || sel.length < 2) return agrupar(filtrar(filas, f), dim);
    const universo = filtrar(filas, { ...f, [dim]: [] });
    const set = new Set(sel);
    const valor = DIMS[dim];
    const dentro = universo.filter(d => set.has(valor(d)));
    const nombres = dim === 'ids'
      ? sel.map(id => (universo.find(d => d.id === id) || {}).nm || id)
      : sel;
    const g = dentro.reduce((x, d) => { x.a += d.a; x.b += d.b; x.n++; return x; },
      { k: etiquetaGrupo(nombres), a: 0, b: 0, n: 0, grupo: true });
    const resto = agrupar(universo.filter(d => !set.has(valor(d))), dim);
    if (dim === 'ids') resto.forEach(x => { x.k = (universo.find(d => d.id === x.k) || {}).nm || x.k; });
    return [g, ...resto].sort((x, y) => y.a - x.a);
  }

  // ================================================================== periodos desde el corte del portal
  // Fuente: hycite-reportes/data/latest.json y data/historial/<fecha>.json ("CHASEP interno").
  // Cada fila del portal es [id, M, P, X, pM, pP, pX]: mercancía, premiums y misceláneos del periodo, y lo mismo
  // del año anterior. Igual que el corte oficial (tools/compras/build.py): a = M + P, am = M; X no se suma en a.
  // at = M + P + X (el "Total" del portal, 21-dic-2026) va aparte, para la opción Total de conConcepto.
  const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
  const RAIZ_CHASEP = '13588', RAIZ_MEJAB = '29365';
  const SIN_CLAS = 'SIN CLASIFICAR';
  const r2 = x => Number(x.toFixed(2));
  const esAAAAMM = v => /^\d{6}$/.test(v || '');
  const partes = f => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(f || ''); return m ? { y: +m[1], m: +m[2], d: +m[3] } : null; };
  const diaMes = f => { const p = partes(f); return p ? p.d + ' ' + MESES[p.m - 1] : String(f || ''); };
  const fechaCorta = f => { const p = partes(f); return p ? diaMes(f) + ' ' + p.y : String(f || ''); };

  // Filas de HyCite ("Mexico Purchase Growth by Territory Director"): CHASEP es la 13588 y MEJAB la 29365.
  // Antes de 2026 HyCite reportaba una sola fila, la 13588, con MEJAB dentro: esa fila es CHASEP Global.
  const HYCITE = Object.freeze({ CHASEP: RAIZ_CHASEP, MEJAB: RAIZ_MEJAB });
  const nombreRed = red => (REDES.find(r => r[0] === red) || [])[1] || red;
  const filasHycite = red => (red === 'CHASEP' ? [RAIZ_CHASEP] : red === 'MEJAB' ? [RAIZ_MEJAB] : [RAIZ_CHASEP, RAIZ_MEJAB]);
  // Qué red es una selección de filas de HyCite en un año dado (idsDelAnio = filas que trae ese año), o null.
  function redHycite(ids, idsDelAnio) {
    const sel = new Set((ids || []).map(String));
    const hayMejab = (idsDelAnio || []).map(String).includes(RAIZ_MEJAB);
    if (!sel.size || [...sel].some(i => i !== RAIZ_CHASEP && i !== RAIZ_MEJAB)) return null;
    const red = r => ({ red: r, nombre: nombreRed(r), nota: '' });
    if (!hayMejab) {
      return sel.has(RAIZ_CHASEP)
        ? { red: '', nombre: nombreRed(''), nota: 'Ese año HyCite reportaba una sola fila, la 13588, con MEJAB dentro.' }
        : null;
    }
    return sel.has(RAIZ_CHASEP) && sel.has(RAIZ_MEJAB) ? red('') : sel.has(RAIZ_CHASEP) ? red('CHASEP') : red('MEJAB');
  }

  function premierPorCadena(id, D, campo) {
    const vistos = new Set();
    let cur = id;
    while (cur && !vistos.has(cur)) {
      if (cur === RAIZ_MEJAB) return 'MEJAB';
      if (cur === RAIZ_CHASEP) return 'CHASEP';
      vistos.add(cur);
      cur = (D[cur] || {})[campo] || '';
    }
    return null;
  }

  // Subterritorio, compañía, red, líder y baja de un distribuidor: primero la hoja oficial
  // (data/compras/estructura.json), luego la estructura del corte del portal (bajas que ya no están en la hoja).
  function clasificar(id, hoja, portal) {
    const H = (hoja && hoja.distribuidores) || {};
    const P = (portal && portal.distribuidores) || {};
    const h = H[id], p = P[id];
    const nm = String((p && (p.pn || p.n)) || (h && h.n) || id).trim().toUpperCase();
    const cadena = () => premierPorCadena(id, P, 'p') || premierPorCadena(id, H, 'sp');
    const x = h && h.s ? h : (p && p.s ? p : null);
    if (!x) {
      const est = (h || p || {}).est || '';
      return { nm, st: SIN_CLAS, co: SIN_CLAS, pr: (h || p ? cadena() : null) || SIN_CLAS, bj: est === 'baja', ld: false, est };
    }
    const c = x.c || id;
    const est = x.est || 'activo';
    const fuentes = x === h ? [hoja, portal] : [portal, hoja];
    let co = '';
    for (const f of fuentes) {
      if (co || !f) continue;
      co = ((f.companias || {})[c] || {}).nombre || ((f.distribuidores || {})[c] || {}).n || '';
    }
    return { nm, st: x.s, co: String(co || c).trim().toUpperCase(), pr: x.pr || cadena() || SIN_CLAS,
             bj: est === 'baja', ld: c === id && est === 'activo', est };
  }

  // Para el histórico: quien no tiene subterritorio (ya no está en la hoja ni en el corte) hereda subterritorio,
  // compañía y red del primer patrocinador que sí lo tiene, como dice docs/PROCESO.md; si no estaba, queda como baja.
  function clasificarHistorico(id, hoja, portal) {
    const c = clasificar(id, hoja, portal);
    if (c.st !== SIN_CLAS) return c;
    const P = (portal && portal.distribuidores) || {};
    const vistos = new Set([id]);
    let cur = (P[id] || {}).p || '';
    while (cur && !vistos.has(cur)) {
      const a = clasificar(cur, hoja, portal);
      if (a.st !== SIN_CLAS) return { ...c, st: a.st, co: a.co, pr: a.pr !== SIN_CLAS ? a.pr : c.pr, bj: c.bj || !c.est, ld: false };
      vistos.add(cur);
      cur = (P[cur] || {}).p || '';
    }
    return c;
  }

  // Meses que trae un corte: los cerrados (compras.meses) y el mes del corte (compras.MTD), que va parcial
  // salvo en el corte de cierre.
  function mesesDisponibles(portal, reporte) {
    const C = (portal && portal[reporte === 'ventas' ? 'ventas' : 'compras']) || {};
    const lista = Object.keys(C.meses || {}).filter(esAAAAMM).map(k => ({ k, anio: +k.slice(0, 4), mes: +k.slice(4), parcial: false }));
    const M = C.MTD;
    if (M && M.filas) {
      const cerrado = esAAAAMM(M.periodo);
      const k = cerrado ? M.periodo : String(portal.fecha_corte || '').slice(0, 7).replace('-', '');
      if (esAAAAMM(k) && !lista.some(x => x.k === k)) {
        lista.push({ k, anio: +k.slice(0, 4), mes: +k.slice(4), parcial: !cerrado, mtd: true, al: portal.fecha_corte });
      }
    }
    return lista.sort((x, y) => x.k.localeCompare(y.k));
  }

  function rangoMeses(lista, desde, hasta) {
    const [a, b] = desde <= hasta ? [desde, hasta] : [hasta, desde];
    return lista.map(x => x.k).filter(k => k >= a && k <= b);
  }

  // "nov 2026", "ene-mar 2026", "ene + mar 2026"; con el mes en curso agrega "(al 7 dic)". delta = -1: año anterior.
  function etiquetaMeses(lista, claves, delta) {
    const sel = lista.filter(x => claves.includes(x.k));
    if (!sel.length) return '';
    const d = delta || 0;
    const parcial = sel.find(x => x.parcial);
    const cola = parcial ? ' (al ' + diaMes(parcial.al) + ')' : '';
    const unAnio = sel.every(x => x.anio === sel[0].anio);
    if (!unAnio) return sel.map(x => MESES[x.mes - 1] + ' ' + (x.anio + d)).join(' + ') + cola;
    const seguido = sel.every((x, i) => i === 0 || x.mes === sel[i - 1].mes + 1);
    const txt = sel.length === 1 ? MESES[sel[0].mes - 1]
      : seguido ? MESES[sel[0].mes - 1] + '-' + MESES[sel[sel.length - 1].mes - 1]
      : sel.map(x => MESES[x.mes - 1]).join(' + ');
    return txt + ' ' + (sel[0].anio + d) + cola;
  }

  // Ventas: cada fila es [id, V, pV] (volumen del periodo y del año anterior); va en am/bm y no hay premiums.
  function acumular(listas, signo, mapa, ventas) {
    const m = mapa || new Map();
    const s = signo || 1;
    for (const filas of listas) {
      for (const r of filas || []) {
        const id = String(r[0]);
        const x = m.get(id) || { am: 0, ap: 0, ax: 0, bm: 0, bp: 0, bx: 0 };
        if (ventas) { x.am += s * (r[1] || 0); x.bm += s * (r[2] || 0); }
        else {
          x.am += s * (r[1] || 0); x.ap += s * (r[2] || 0); x.ax += s * (r[3] || 0);
          x.bm += s * (r[4] || 0); x.bp += s * (r[5] || 0); x.bx += s * (r[6] || 0);
        }
        m.set(id, x);
      }
    }
    return m;
  }

  // Año al que corresponde el acumulado (YTD) de un corte: el del periodo si es cierre, si no el de la fecha.
  function anioYTD(portal, rep) {
    const per = ((portal[rep || 'compras'] || {}).YTD || {}).periodo;
    if (esAAAAMM(per)) return { y: +per.slice(0, 4), m: +per.slice(4), cerrado: true };
    const p = partes(portal.fecha_corte);
    return p ? { y: p.y, m: p.m, cerrado: false } : null;
  }

  // Filas con el formato del corte: una por distribuidor con compras en el periodo, más los vigentes en cero.
  // Una baja sin compras en ningún año del periodo no aparece. "Nuevo" se decide con el año a la fecha.
  function armarFilas(mapa, portal, hoja, ventas) {
    const baseAnual = new Map((portal[ventas ? 'ventas' : 'compras'].YTD.filas || [])
      .map(r => [String(r[0]), ventas ? (r[2] || 0) : (r[4] || 0) + (r[5] || 0)]));
    const ids = new Set(mapa.keys());
    for (const src of [hoja, portal]) for (const id of Object.keys((src && src.distribuidores) || {})) ids.add(id);
    const dist = [];
    for (const id of ids) {
      const c = clasificar(id, hoja, portal);
      const x = mapa.get(id);
      if (!x && (c.bj || c.st === SIN_CLAS)) continue;
      const m = x || { am: 0, ap: 0, ax: 0, bm: 0, bp: 0, bx: 0 };
      const a = r2(m.am + m.ap), b = r2(m.bm + m.bp);
      if (a === 0 && b === 0 && c.bj) continue;
      const fila = { id, nm: c.nm, st: c.st, co: c.co, pr: c.pr, ld: c.ld, bj: c.bj, a, b };
      if (!ventas) { fila.am = r2(m.am); fila.bm = r2(m.bm); fila.at = r2(m.am + m.ap + (m.ax || 0)); fila.bt = r2(m.bm + m.bp + (m.bx || 0)); }
      fila.nv = c.est === 'nuevo' || ((baseAnual.get(id) || 0) === 0 && !c.bj);
      dist.push(fila);
    }
    return dist.sort((x, y) => y.a - x.a);
  }

  // sel = { tipo: 'ytd' } | { tipo: 'meses', meses: ['AAAAMM', …] } | { tipo: 'semana' } (necesita el corte anterior).
  // Devuelve un corte con el mismo formato que data/compras/<id>.json, o { error } si no se puede armar.
  // op = { reporte: 'compras' (por omisión) | 'ventas' }.
  function periodoPortal(portal, sel, hoja, anterior, op) {
    const rep = op && op.reporte === 'ventas' ? 'ventas' : 'compras';
    const ventas = rep === 'ventas';
    const C = portal && portal[rep];
    if (!C || !C.YTD || !C.YTD.filas || !portal.distribuidores) return { error: 'El corte del portal no trae ' + rep + '.' };
    const corte = 'portal Hycite · corte del ' + fechaCorta(portal.fecha_corte) + (portal.tipo_corte === 'cierre' ? ' (cierre de mes)' : '');
    let mapa, periodo, comparativo, fuente = corte;
    if (sel.tipo === 'ytd') {
      const y = anioYTD(portal, rep);
      if (!y) return { error: 'El corte del portal no trae fecha.' };
      const tramo = (y.m === 1 ? MESES[0] : MESES[0] + '-' + MESES[y.m - 1]);
      const cola = y.cerrado ? '' : ' (al ' + diaMes(portal.fecha_corte) + ')';
      mapa = acumular([C.YTD.filas], 1, null, ventas);
      periodo = tramo + ' ' + y.y + cola;
      comparativo = tramo + ' ' + (y.y - 1) + cola;
    } else if (sel.tipo === 'meses') {
      const lista = mesesDisponibles(portal, rep);
      const claves = (sel.meses || []).filter(k => lista.some(x => x.k === k));
      if (!claves.length) return { error: 'Elige al menos un mes.' };
      mapa = acumular(claves.map(k => (lista.find(x => x.k === k).mtd ? C.MTD.filas : C.meses[k])), 1, null, ventas);
      periodo = etiquetaMeses(lista, claves);
      comparativo = etiquetaMeses(lista, claves, -1);
    } else if (sel.tipo === 'semana') {
      const yA = anioYTD(portal, rep);
      const yB = anterior && anterior[rep] && anterior[rep].YTD && anioYTD(anterior, rep);
      if (!yA || !yB) return { error: 'Falta el corte anterior para calcular la semana.' };
      if (yA.y === yB.y) {
        mapa = acumular([anterior[rep].YTD.filas], -1, acumular([C.YTD.filas], 1, null, ventas), ventas);
      } else if (yA.y === yB.y + 1 && yB.cerrado && yB.m === 12) {
        mapa = acumular([C.YTD.filas], 1, null, ventas);   // el corte anterior cerró el año: lo acumulado del año nuevo es la semana
      } else {
        return { error: 'El corte anterior (' + fechaCorta(anterior.fecha_corte) + ') es de otro año: la semana no se puede calcular.' };
      }
      const pa = partes(anterior.fecha_corte), pb = partes(portal.fecha_corte);
      periodo = (pa.y === pb.y ? diaMes(anterior.fecha_corte) : fechaCorta(anterior.fecha_corte)) + ' → ' + fechaCorta(portal.fecha_corte);
      comparativo = 'mismas fechas de ' + (pb.y - 1);
      fuente = 'portal Hycite · corte del ' + fechaCorta(portal.fecha_corte) + ' menos corte del ' + fechaCorta(anterior.fecha_corte);
    } else {
      return { error: 'Periodo no reconocido.' };
    }
    return { periodo, periodo_comparativo: comparativo, generado: portal.fecha_corte, fuente,
             conceptos: ventas ? { V: 'Ventas' } : { MP: 'Mercancía + premiums', M: 'Solo mercancía' },
             dist: armarFilas(mapa, portal, hoja, ventas) };
  }

  // Pares de cortes consecutivos del historial del portal: [{ actual, anterior, dias, etq }], el más reciente primero.
  function semanas(indice) {
    const fechas = [...new Set((indice || []).map(x => x && x.fecha).filter(f => partes(f)))].sort().reverse();
    const out = [];
    for (let i = 0; i + 1 < fechas.length; i++) {
      const actual = fechas[i], anterior = fechas[i + 1];
      const dias = Math.round((Date.parse(actual) - Date.parse(anterior)) / 864e5);
      const mismo = partes(actual).y === partes(anterior).y;
      out.push({ actual, anterior, dias,
                 etq: (mismo ? diaMes(anterior) : fechaCorta(anterior)) + ' → ' + fechaCorta(actual) + ' (' + dias + (dias === 1 ? ' día)' : ' días)') });
    }
    return out;
  }

  // La semana de UN corte (CHASEP interno): ese corte menos el corte anterior del historial. A diferencia de
  // semanas(), dice cuándo esa resta no es una semana porque falta un corte de en medio; ahí no se calcula nada.
  // indice = [{ fecha, tipo: 'semanal' | 'cierre' }]. Devuelve { actual, anterior, dias, etq, falta, motivo }:
  //   falta ''             se puede armar
  //   falta 'no_esta'      el corte no está en el historial
  //   falta 'sin_anterior' no hay un corte más atrás
  //   falta 'hueco'        entre los dos hay una semana (de lunes a domingo) sin corte y pasaron más de 10 días.
  //                        Domingo → lunes de la semana siguiente (8 días) son cortes seguidos: no falta ninguno.
  //   falta 'cierre'       los dos cortes son de meses distintos y el anterior no es el cierre de su mes
  const MAX_DIAS_SEMANA = 10;
  function semanaDelCorte(indice, fecha) {
    const por = new Map();
    for (const x of indice || []) if (x && partes(x.fecha) && !por.has(x.fecha)) por.set(x.fecha, x);
    const fechas = [...por.keys()].sort();
    const i = fechas.indexOf(fecha);
    const sin = (falta, motivo, extra) => ({ actual: fecha, anterior: '', dias: 0, etq: '', ...extra, falta, motivo });
    if (i < 0) return sin('no_esta', 'El corte del ' + fechaCorta(fecha) + ' no está en el historial.');
    if (i === 0) return sin('sin_anterior', 'No hay un corte anterior al del ' + fechaCorta(fecha) + ' en el historial.');
    const anterior = fechas[i - 1];
    const dia = f => Math.round(Date.parse(f) / 864e5);
    const semana = f => Math.floor((dia(f) + 3) / 7);   // semanas de lunes a domingo (el 1-ene-1970 fue jueves)
    // Mes al que llegan los datos del corte: el cierre se saca el día 1 y trae el mes que acaba de cerrar
    const mesDatos = f => { const p = partes(f), n = p.y * 12 + p.m - 1 - (por.get(f).tipo === 'cierre' ? 1 : 0); return { y: Math.floor(n / 12), m: n % 12 + 1, n }; };
    const dias = dia(fecha) - dia(anterior);
    const mismo = partes(fecha).y === partes(anterior).y;
    const base = { anterior, dias,
                   etq: (mismo ? diaMes(anterior) : fechaCorta(anterior)) + ' → ' + fechaCorta(fecha) + ' (' + dias + (dias === 1 ? ' día)' : ' días)') };
    if (semana(fecha) - semana(anterior) > 1 && dias > MAX_DIAS_SEMANA) {
      return sin('hueco', 'El corte anterior que hay en el historial es el del ' + fechaCorta(anterior) + ', ' + dias + ' días antes del '
        + fechaCorta(fecha) + ': falta al menos un corte semanal de en medio.', base);
    }
    const ma = mesDatos(anterior);
    if (ma.n !== mesDatos(fecha).n && por.get(anterior).tipo !== 'cierre') {
      return sin('cierre', 'Entre el corte del ' + fechaCorta(anterior) + ' y el del ' + fechaCorta(fecha) + ' falta el cierre de '
        + MESES[ma.m - 1] + ' ' + ma.y + '.', base);
    }
    return { actual: fecha, ...base, falta: '', motivo: '' };
  }

  // ---- Comparar contra el periodo anterior (en vez del año pasado)
  // Meses del tramo inmediatamente anterior, del mismo largo: de nov → [oct]; de oct-nov → [ago, sep].
  // null si los meses elegidos no van seguidos, si incluyen el mes en curso (parcial) o si el corte no trae
  // completos los meses anteriores.
  function periodoPrevio(lista, claves) {
    const sel = [...new Set(claves || [])].sort();
    if (!sel.length) return null;
    const por = new Map((lista || []).map(x => [x.k, x]));
    const num = k => Number(k.slice(0, 4)) * 12 + Number(k.slice(4)) - 1;
    const clave = n => String(Math.floor(n / 12)) + String(n % 12 + 1).padStart(2, '0');
    for (let i = 0; i < sel.length; i++) {
      const x = por.get(sel[i]);
      if (!x || x.parcial) return null;
      if (i && num(sel[i]) !== num(sel[i - 1]) + 1) return null;
    }
    const ini = num(sel[0]) - sel.length;
    const prev = sel.map((_, i) => clave(ini + i));
    return prev.every(k => por.has(k) && !por.get(k).parcial) ? prev : null;
  }

  // Mismo periodo actual, pero con la base (b, bm) tomada de las compras del periodo anterior, distribuidor por
  // distribuidor. Quien compró antes y ahora no, entra con actual 0. No toca los objetos originales.
  function contraAnterior(actual, previo) {
    const P = new Map(((previo && previo.dist) || []).map(d => [d.id, d]));
    const conM = (actual.dist || []).some(d => d.am !== undefined);
    const dist = (actual.dist || []).map(d => {
      const p = P.get(d.id);
      P.delete(d.id);
      const x = { ...d, b: p ? p.a : 0 };
      if (d.bm !== undefined || conM) x.bm = p && p.am !== undefined ? p.am : 0;
      if (d.bt !== undefined) x.bt = p && p.at !== undefined ? p.at : 0;
      return x;
    });
    for (const p of P.values()) {
      if (!conMov(p)) continue;
      const x = { ...p, a: 0, b: p.a, nv: false };
      if (conM) { x.am = 0; x.bm = p.am !== undefined ? p.am : 0; }
      if (p.at !== undefined) { x.at = 0; x.bt = p.at; }
      dist.push(x);
    }
    dist.sort((x, y) => y.a - x.a);
    return { ...actual, periodo_comparativo: previo.periodo, contra: 'anterior', dist };
  }

  // Avisos si las filas del portal no cuadran con sus propios totales (±1 USD) o si los meses cerrados más el
  // mes en curso no dan el año a la fecha (±5 USD). Lista vacía = todo cuadra. No corrige nada.
  function validarPortal(portal) {
    const C = (portal && portal.compras) || {};
    const usd = n => '$' + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const sumar = filas => (filas || []).reduce((s, r) => { s.a += (r[1] || 0) + (r[2] || 0); s.b += (r[4] || 0) + (r[5] || 0); return s; }, { a: 0, b: 0 });
    const avisos = [];
    for (const [k, nombre] of [['YTD', 'Año a la fecha'], ['MTD', 'Mes del corte']]) {
      const x = C[k];
      if (!x || !x.filas || !x.totales) continue;
      const s = sumar(x.filas), t = x.totales;
      const ta = (t.M || 0) + (t.P || 0), tb = (t.pM || 0) + (t.pP || 0);
      if (Math.abs(s.a - ta) > 1) avisos.push(nombre + ': la suma de distribuidores (' + usd(s.a) + ') no cuadra con el total del portal (' + usd(ta) + ').');
      if (Math.abs(s.b - tb) > 1) avisos.push(nombre + ', año anterior: la suma de distribuidores (' + usd(s.b) + ') no cuadra con el total del portal (' + usd(tb) + ').');
    }
    const meses = Object.values(C.meses || {});
    if (meses.length && C.MTD && C.MTD.filas && C.YTD && C.YTD.filas) {
      const y = sumar(C.YTD.filas);
      const m = meses.concat([C.MTD.filas]).map(sumar).reduce((s, x) => ({ a: s.a + x.a, b: s.b + x.b }), { a: 0, b: 0 });
      if (Math.abs(m.a - y.a) > 5) avisos.push('Meses cerrados + mes del corte (' + usd(m.a) + ') no dan el año a la fecha (' + usd(y.a) + ').');
    }
    return avisos;
  }

  // ------------------------------------------------------------------ la vista en el link (etapa 4)
  // Periodo + filtros + rankings viajan como texto después del # del link: "red=CHASEP&subs=HLC,HEALTHY".
  // Solo viaja lo que cambió; cada valor va codificado, así que una coma o un & dentro de un nombre no parten nada.
  // Al leer, lo que no tiene la forma esperada se descarta (el periodo solo puede ser un corte publicado o uno del portal).
  const VISTA_BASE = Object.freeze({
    per: '', sem: '', mes: '', meses: Object.freeze([]), desde: '', hasta: '', contra: 'anio',
    red: '', subs: Object.freeze([]), cias: Object.freeze([]), sucs: Object.freeze([]), nivs: Object.freeze([]), ids: Object.freeze([]),
    estado: '', buscar: '', color: Object.freeze([]),
    concepto: 'MP', ver: 'subs', grupo: false, nivel: 'ids', n: 5, por: 'usd', orden: 'a', dir: 'desc',
    azul: SEMAFORO_BASE.azul, rojo: SEMAFORO_BASE.rojo,
  });
  const MAX_LISTA = 500, MAX_TEXTO = 120, MAX_BUSCAR = 80;
  const RE_PERIODO = /^(data\/compras\/[A-Za-z0-9_-]+\.json|portal:(semana|mes|meses|rango|ytd))$/;
  const RE_SEMANA = /^\d{4}-\d{2}-\d{2}\|\d{4}-\d{2}-\d{2}$/;
  const de = (...ops) => v => (ops.includes(v) ? v : null);
  const lista = filtro => vs => {
    const out = [];
    for (const v of vs) {
      const t = String(v).trim().slice(0, MAX_TEXTO);
      if (t && (!filtro || filtro(t)) && !out.includes(t)) out.push(t);
      if (out.length >= MAX_LISTA) break;
    }
    return out;
  };
  const uno = f => vs => (vs.length ? f(vs[0]) : null);
  // clave → cómo se lee (recibe la lista de valores ya decodificados; null = se queda el de fábrica)
  const LEER_VISTA = {
    per: uno(v => (RE_PERIODO.test(v) ? v : null)),
    sem: uno(v => (RE_SEMANA.test(v) ? v : null)),
    mes: uno(v => (esAAAAMM(v) ? v : null)),
    meses: lista(esAAAAMM),
    desde: uno(v => (esAAAAMM(v) ? v : null)),
    hasta: uno(v => (esAAAAMM(v) ? v : null)),
    contra: uno(de('anio', 'anterior')),
    red: uno(de('CHASEP', 'MEJAB')),
    subs: lista(), cias: lista(), sucs: lista(), nivs: lista(), ids: lista(),
    estado: uno(de('vigentes', 'con_actividad', 'sin_actividad', 'nuevo', 'baja')),
    buscar: uno(v => String(v).trim().slice(0, MAX_BUSCAR)),
    color: lista(v => COLORES_SEM.includes(v)),
    concepto: uno(de('MP', 'M', 'T')),
    ver: uno(de('subs', 'cias', 'sucs', 'nivs', 'red')),
    grupo: uno(v => v === '1'),
    nivel: uno(de('ids', 'cias', 'subs', 'sucs', 'nivs')),
    n: uno(v => (['5', '10', '20'].includes(v) ? Number(v) : null)),
    por: uno(de('usd', 'pct')),
    orden: uno(de('id', 'nm', 'st', 'co', 'suc', 'niv', 'a', 'b', 'var_pct')),
    dir: uno(de('asc', 'desc')),
    azul: uno(v => v), rojo: uno(v => v),   // se normalizan juntos al final
  };
  // Piezas para describir cómo se lee cada clave de una vista (las usa también la vista de cada dashboard).
  const LEER = Object.freeze({ de, lista, uno });
  const MAX_LARGO_VISTA = 4000;

  // Una vista = un objeto plano de claves conocidas. Cada dashboard describe la suya: `base` (valores de fábrica),
  // `leer` (clave → cómo se lee su lista de valores; null = se queda el de fábrica) y, si hace falta, `despues`
  // (ajuste de la vista ya leída). Devuelve cómo pasarla a texto del link y de regreso.
  function esquemaVista({ base, leer, despues }) {
    const BASE = Object.freeze(Object.fromEntries(Object.keys(base).map(k => [k, Array.isArray(base[k]) ? Object.freeze([...base[k]]) : base[k]])));
    const copia = v => Object.fromEntries(Object.keys(BASE).map(k => [k, Array.isArray(BASE[k]) ? [...(v[k] || [])] : v[k]]));
    function deTexto(texto) {
      const v = copia(BASE);
      if (typeof texto !== 'string') return despues ? despues(v) : v;
      for (const par of texto.replace(/^[#?]/, '').split('&')) {
        const i = par.indexOf('=');
        const k = i < 0 ? '' : par.slice(0, i);
        if (!Object.prototype.hasOwnProperty.call(leer, k) || !Object.prototype.hasOwnProperty.call(BASE, k)) continue;
        let valores;
        try { valores = par.slice(i + 1).split(',').map(decodeURIComponent); } catch (e) { continue; }
        const leido = leer[k](valores);
        if (leido !== null && leido !== undefined) v[k] = leido;
      }
      return despues ? despues(v) : v;
    }
    // base2 = valores que no hace falta escribir (de fábrica; la página le pasa además, p. ej., su corte inicial)
    function aTexto(vista, base2) {
      const b = { ...BASE, ...(base2 || {}) };
      const v = { ...BASE, ...(vista || {}) };
      const igual = (x, y) => (Array.isArray(x) ? x.length === (y || []).length && x.every((e, i) => e === y[i]) : x === y);
      const partes = [];
      for (const k of Object.keys(BASE)) {
        if (igual(v[k], b[k])) continue;
        const valores = Array.isArray(v[k]) ? v[k] : [v[k] === true ? '1' : v[k]];
        partes.push(k + '=' + valores.map(x => encodeURIComponent(String(x))).join(','));
      }
      return partes.join('&');
    }
    const limpiar = t => aTexto(deTexto(String(t).slice(0, MAX_LARGO_VISTA)));
    return { base: BASE, deTexto, aTexto, limpiar };
  }

  const ESQUEMA_COMPRAS = esquemaVista({ base: VISTA_BASE, leer: LEER_VISTA, despues: v => ({ ...v, ...normalizarSemaforo(v) }) });
  const textoAVista = ESQUEMA_COMPRAS.deTexto;
  const vistaATexto = ESQUEMA_COMPRAS.aTexto;

  // ------------------------------------------------------------------ vistas guardadas (etapa 5)
  // Una vista guardada = un nombre + el mismo texto que viaja en el link. La clave es el nombre sin mayúsculas ni
  // acentos, así "Región Norte" guardada en el iPhone y en la Mac es la misma vista. Borrar deja una marca con
  // fecha: sin ella, la vista reviviría al sincronizar con el equipo que todavía la tiene.
  const MAX_VISTAS = 60, MAX_MARCAS = 200, MAX_NOMBRE = 40;
  const nombreVista = n => (typeof n === 'string' ? n.trim().replace(/\s+/g, ' ').slice(0, MAX_NOMBRE).trim() : '');
  const claveVista = n => nombreVista(n).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  // Código de sincronización: 20 caracteres al azar (≈ 99 bits) sin 0, 1, I, L ni O, para dictarlo sin confusiones.
  // Quien tiene el código ve y cambia las vistas: no hay otra llave. Los bytes al azar los pone la página (crypto).
  const ALFABETO_CODIGO = '23456789ABCDEFGHJKMNPQRSTUVWXYZ';
  const LARGO_CODIGO = 20;
  const enGrupos = c => c.match(/.{5}/g).join('-');
  function nuevoCodigo(bytes) {
    let c = '';
    const tope = 256 - (256 % ALFABETO_CODIGO.length);   // los bytes de arriba se descartan: todas las letras salen igual de seguido
    for (const b of bytes || []) {
      if (b < tope) c += ALFABETO_CODIGO[b % ALFABETO_CODIGO.length];
      if (c.length === LARGO_CODIGO) return enGrupos(c);
    }
    return '';
  }
  function normalizarCodigo(texto) {
    const c = String(texto == null ? '' : texto).toUpperCase().replace(/[\s-]/g, '');
    return c.length === LARGO_CODIGO && [...c].every(x => ALFABETO_CODIGO.includes(x)) ? enGrupos(c) : '';
  }

  // De dos versiones de la misma vista gana la más reciente; el empate se resuelve igual en todos los equipos
  const gana = (a, b) => {
    if (a.mod !== b.mod) return a.mod > b.mod ? a : b;
    if (a.borrada !== b.borrada) return a.borrada ? a : b;
    return JSON.stringify([a.texto, a.nombre]) >= JSON.stringify([b.texto, b.nombre]) ? a : b;
  };

  // textoLimpio = cómo se limpia el texto de una vista (el `limpiar` del esquema de esa página)
  function fabricaVistas(textoLimpio) {
  function normalizarVistas(x) {
    const entrada = Array.isArray(x) ? x : (x && Array.isArray(x.vistas) ? x.vistas : []);
    const porClave = new Map();
    for (const e of entrada) {
      if (!e || typeof e !== 'object' || typeof e.texto !== 'string' || !Number.isFinite(e.mod) || e.mod <= 0) continue;
      const nombre = nombreVista(e.nombre), k = claveVista(e.nombre);
      if (!k) continue;
      const borrada = e.borrada === true;
      const v = { k, nombre, texto: borrada ? '' : textoLimpio(e.texto), mod: e.mod, borrada };
      porClave.set(k, porClave.has(k) ? gana(porClave.get(k), v) : v);
    }
    return [...porClave.values()];
  }

  const vistasVisibles = lista => normalizarVistas(lista).filter(v => !v.borrada)
    .sort((a, b) => a.nombre.localeCompare(b.nombre, 'es', { sensitivity: 'base' }) || (a.k < b.k ? -1 : 1));

  // El cambio hecho aquí siempre queda más nuevo que lo que había (aunque el reloj de este equipo vaya atrasado)
  const despuesDe = (ahora, previa) => (previa ? Math.max(ahora, previa.mod + 1) : ahora);
  const poner = (l, v) => (l.some(x => x.k === v.k) ? l.map(x => (x.k === v.k ? v : x)) : l.concat([v]));

  function guardarVista(lista, nombre, texto, ahora) {
    const l = normalizarVistas(lista);
    const n = nombreVista(nombre), k = claveVista(nombre);
    if (!k) return { ok: false, error: 'nombre', vistas: l };
    const previa = l.find(v => v.k === k);
    const nueva = !previa || previa.borrada;
    if (nueva && l.filter(v => !v.borrada).length >= MAX_VISTAS) return { ok: false, error: 'llena', vistas: l };
    const v = { k, nombre: n, texto: textoLimpio(texto), mod: despuesDe(ahora, previa), borrada: false };
    return { ok: true, vistas: poner(l, v), clave: k, nueva };
  }

  function borrarVista(lista, clave, ahora) {
    const l = normalizarVistas(lista);
    const previa = l.find(v => v.k === clave && !v.borrada);
    if (!previa) return l;
    return poner(l, { k: previa.k, nombre: previa.nombre, texto: '', mod: despuesDe(ahora, previa), borrada: true });
  }

  function renombrarVista(lista, clave, nombre, ahora) {
    const l = normalizarVistas(lista);
    const n = nombreVista(nombre), k = claveVista(nombre);
    if (!k) return { ok: false, error: 'nombre', vistas: l };
    const previa = l.find(v => v.k === clave && !v.borrada);
    if (!previa) return { ok: false, error: 'no_esta', vistas: l };
    if (k === clave) return { ok: true, vistas: poner(l, { ...previa, nombre: n, mod: despuesDe(ahora, previa) }), clave: k };
    const destino = l.find(v => v.k === k);
    if (destino && !destino.borrada) return { ok: false, error: 'existe', vistas: l };
    const sinVieja = borrarVista(l, clave, ahora);
    return { ok: true, vistas: poner(sinVieja, { k, nombre: n, texto: previa.texto, mod: despuesDe(ahora, destino), borrada: false }), clave: k };
  }

  // Junta las listas de dos equipos. Sale ordenada por clave: dos equipos con lo mismo escriben exactamente lo mismo.
  function fusionarVistas(a, b) {
    const porClave = new Map();
    for (const v of normalizarVistas(a).concat(normalizarVistas(b))) porClave.set(v.k, porClave.has(v.k) ? gana(porClave.get(v.k), v) : v);
    const todas = [...porClave.values()];
    const marcas = todas.filter(v => v.borrada).sort((x, y) => y.mod - x.mod).slice(0, MAX_MARCAS);
    return todas.filter(v => !v.borrada).concat(marcas).sort((x, y) => (x.k < y.k ? -1 : x.k > y.k ? 1 : 0));
  }

  // Lee lo que hay en el servidor para ese código, lo junta con lo de este equipo y sube el resultado solo si hace
  // falta. Nunca pierde lo de este equipo: si algo falla devuelve la lista que ya tenía (o la ya fusionada).
  // pedir = fetch. El código va en el encabezado Authorization, no en la dirección (las direcciones quedan en registros).
  // debeExistir = true al escribir el código de otro equipo: si el servidor no lo conoce, avisa en vez de estrenarlo.
  async function sincronizarVistas({ url, codigo, vistas, pedir, debeExistir }) {
    const locales = normalizarVistas(vistas);
    const falla = (error, lista) => ({ ok: false, error, vistas: lista || locales, subio: false, cambio: false });
    if (!url) return falla('apagada');
    const c = normalizarCodigo(codigo);
    if (!c) return falla('codigo');
    const cabeceras = { Authorization: 'Bearer ' + c };
    const estado = r => (r.status === 401 || r.status === 403 ? 'codigo' : 'servidor');
    const igual = (x, y) => JSON.stringify(fusionarVistas(x, [])) === JSON.stringify(fusionarVistas(y, []));

    let r;
    try { r = await pedir(url, { method: 'GET', headers: cabeceras, cache: 'no-store' }); } catch (e) { return falla('red'); }
    let remotas = null;   // null = el servidor todavía no tiene nada con ese código
    if (r.status === 404) {
      if (debeExistir) return falla('no_existe');
    } else if (!r.ok) {
      return falla(estado(r));
    } else {
      try { remotas = normalizarVistas(await r.json()); } catch (e) { return falla('servidor'); }
    }

    const juntas = fusionarVistas(locales, remotas || []);
    const cambio = !igual(juntas, locales);
    if (remotas !== null && igual(juntas, remotas)) return { ok: true, vistas: juntas, subio: false, cambio };
    const sinSubir = error => ({ ok: false, error, vistas: juntas, subio: false, cambio });
    try {
      r = await pedir(url, { method: 'PUT', headers: { ...cabeceras, 'Content-Type': 'application/json' }, body: JSON.stringify({ vistas: juntas }) });
    } catch (e) { return sinSubir('red'); }
    if (!r.ok) return sinSubir(estado(r));
    return { ok: true, vistas: juntas, subio: true, cambio };
  }
  return { normalizar: normalizarVistas, visibles: vistasVisibles, guardar: guardarVista, borrar: borrarVista,
           renombrar: renombrarVista, fusionar: fusionarVistas, sincronizar: sincronizarVistas };
  }
  const vistasPara = esquema => fabricaVistas(esquema.limpiar);
  const { normalizar: normalizarVistas, visibles: vistasVisibles, guardar: guardarVista, borrar: borrarVista,
          renombrar: renombrarVista, fusionar: fusionarVistas, sincronizar: sincronizarVistas } = vistasPara(ESQUEMA_COMPRAS);

  // ---- Selección múltiple: el botón "Quitar todos" que va dentro de cada filtro, igual en todos los dashboards.
  // La página lo pinta con botonQuitarTodos, lo apaga cuando no hay nada elegido y al tocarlo aplica quitarTodos.
  const QUITAR_TODOS = 'Quitar todos';
  const escHtml = t => String(t == null ? '' : t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  // nombreFiltro = cómo se llama el filtro en pantalla ("Subterritorio"); elegidos = cuántas opciones tiene marcadas
  const botonQuitarTodos = (nombreFiltro, elegidos) =>
    `<button type="button" class="ms-quitar" data-act="none" aria-label="${QUITAR_TODOS}: ${escHtml(nombreFiltro)}"${elegidos ? '' : ' disabled'}>${QUITAR_TODOS}</button>`;
  // Copia de los filtros con ese filtro vacío (lista vacía = todos). No toca los demás.
  const quitarTodos = (f, dim) => ({ ...f, [dim]: [] });
  const hayElegidos = (f, dim) => { const v = (f || {})[dim]; return !!v && (v.size != null ? v.size : v.length) > 0; };

  // ---- Crecimiento de distribuidores: cuántos somos por mes y por año (aprobado por Alejandro el 10-dic-2026).
  // Cifra principal = activos (con compra en los últimos `ventana` meses, 3 por omisión); al lado, los que
  // compraron en el mes. meses = { 'AAAAMM': [[id, mercancía, premiums, otros], …] } tal cual del portal.
  // clasif(id) = { pr: red, st: subterritorio }. Un mes que falta no se rellena: la cifra que lo necesita sale null.
  // cual = 'anterior' lee las columnas de año anterior del portal (mismo tramo del año pasado).
  const conCompra = (filas, cual) => { const j = cual === 'anterior' ? 4 : 1; return new Set((filas || [])
    .filter(r => (Number(r[j]) || 0) + (Number(r[j + 1]) || 0) + (Number(r[j + 2]) || 0) > 0.005).map(r => String(r[0]))); };
  function mesMenos(k, n) {
    const t = +k.slice(0, 4) * 12 + (+k.slice(4, 6) - 1) - n;
    return `${Math.floor(t / 12)}${String(t % 12 + 1).padStart(2, '0')}`;
  }
  // global = todos; CHASEP + MEJAB + sin (sin clasificar) = global. subs = subterritorios elegidos ([] = todos).
  function conteoRedes(ids, clasif, subs) {
    const out = { global: 0, CHASEP: 0, MEJAB: 0, sin: 0 };
    const solo = subs && subs.length ? new Set(subs) : null;
    for (const id of ids) {
      const c = clasif(id) || {};
      if (solo && !solo.has(c.st)) continue;
      out.global++;
      if (c.pr === 'CHASEP' || c.pr === 'MEJAB') out[c.pr]++; else out.sin++;
    }
    return out;
  }
  // Activos de un mes: los que compraron en él o en los ventana-1 anteriores. null si falta alguno de esos meses.
  function activosEn(meses, k, ventana, sets) {
    const claves = Array.from({ length: ventana || 3 }, (_, i) => mesMenos(k, i));
    if (!claves.every(c => meses && meses[c])) return null;
    const u = new Set();
    for (const c of claves) for (const id of (sets && sets[c]) || conCompra(meses[c])) u.add(id);
    return u;
  }
  // { subterritorio: n } (campo 'st') o { red: n } (campo 'pr') de un grupo de distribuidores
  function conteoPorGrupo(ids, clasif, campo) {
    const out = {};
    for (const id of ids) { const v = (clasif(id) || {})[campo || 'st'] || SIN_CLAS; out[v] = (out[v] || 0) + 1; }
    return out;
  }
  function serieDistribuidores(meses, clasif, op) {
    const ventana = (op && op.ventana) || 3, subs = (op && op.subs) || [];
    const sets = {};
    for (const k of Object.keys(meses || {})) sets[k] = conCompra(meses[k]);
    return Object.keys(sets).sort().map(k => {
      const u = activosEn(meses, k, ventana, sets);
      return { k, mes: conteoRedes(sets[k], clasif, subs), activos: u ? conteoRedes(u, clasif, subs) : null };
    });
  }
  const cambioConteo = (a, b) => (a == null || b == null
    ? { a: a == null ? null : a, b: b == null ? null : b, dif: null, pct: null }
    : { a, b, dif: a - b, pct: variacion(a, b) });
  // Contra el mes anterior y contra el mismo mes del año pasado. cual = 'mes' | 'activos'; red = 'global' | 'CHASEP' | 'MEJAB'.
  function comparativosMes(serie, k, cual, red) {
    const por = new Map(serie.map(x => [x.k, x]));
    const v = kk => { const x = por.get(kk); return x && x[cual] ? x[cual][red] : null; };
    return { anterior: cambioConteo(v(k), v(mesMenos(k, 1))), anio: cambioConteo(v(k), v(mesMenos(k, 12))) };
  }
  // Por año: distribuidores distintos con compra en el año (total) y en el mismo tramo ene–último mes del año
  // más reciente (tramo), para comparar parejo. meses = cuántos meses del año hay; completo = los 12.
  function distribuidoresPorAnio(meses, clasif, op) {
    const subs = (op && op.subs) || [];
    const ks = Object.keys(meses || {}).sort();
    if (!ks.length) return [];
    const hasta = +ks[ks.length - 1].slice(4, 6);
    const anios = [...new Set(ks.map(k => +k.slice(0, 4)))];
    return anios.map(anio => {
      const del = ks.filter(k => +k.slice(0, 4) === anio);
      const t = new Set(), tr = new Set();
      for (const k of del) for (const id of conCompra(meses[k])) { t.add(id); if (+k.slice(4, 6) <= hasta) tr.add(id); }
      const enTramo = del.filter(k => +k.slice(4, 6) <= hasta).length;
      return { anio, meses: del.length, completo: del.length === 12, hasta: +del[del.length - 1].slice(4, 6),
               tramoCompleto: enTramo === hasta, total: conteoRedes(t, clasif, subs), tramo: conteoRedes(tr, clasif, subs) };
    });
  }

  return { SIN_SUC, SIN_NIV, REDES, RANGO, DIMS, MESES, conMov, esNuevo, enriquecer, filtrar, totales, opciones, podar,
           VISTA_BASE, textoAVista, vistaATexto, LEER, esquemaVista, ESQUEMA_COMPRAS, vistasPara,
           normalizarVistas, vistasVisibles, guardarVista, borrarVista, renombrarVista, fusionarVistas,
           nuevoCodigo, normalizarCodigo, sincronizarVistas,
           agrupar, agruparConGrupo, etiquetaGrupo, grupoActivo,
           clasificar, clasificarHistorico, mesesDisponibles, rangoMeses, etiquetaMeses, periodoPortal, semanas, validarPortal, fechaCorta, diaMes,
           SEMAFORO_BASE, COLORES_SEM, normalizarSemaforo, semaforo, conteoSemaforo, elementos, ranking,
           periodoPrevio, contraAnterior, semanaDelCorte,
           actividad, conConcepto, usd, usdCorto, pctTexto, variacion, semaforoPct, HYCITE, filasHycite, redHycite,
           QUITAR_TODOS, botonQuitarTodos, quitarTodos, hayElegidos,
           conCompra, mesMenos, conteoRedes, activosEn, conteoPorGrupo, serieDistribuidores, cambioConteo, comparativosMes, distribuidoresPorAnio };
});
