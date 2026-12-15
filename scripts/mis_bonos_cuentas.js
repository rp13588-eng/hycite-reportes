// Cuentas del reporte privado de bonos y fondo NL (lo incrusta scripts/mis_bonos.py en Mis_Bonos_NL_<fecha>.html).
// Solo en pantalla y sin internet: Alejandro escoge un rango de meses y ve la suma contra el mismo rango del año anterior.
// No guarda nada (la app abre el HTML aislado, sin almacenamiento) ni pide nada a internet.
(function (raiz) {
  'use strict';
  const MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

  function mesesEntre(desde, hasta) {
    if (desde > hasta) [desde, hasta] = [hasta, desde];
    const out = [];
    let y = Math.floor(desde / 100), m = desde % 100;
    while (y * 100 + m <= hasta) {
      out.push(y * 100 + m);
      if (++m > 12) { m = 1; y++; }
    }
    return out;
  }

  // Suma de `campo` en el rango y en el mismo rango del año anterior (solo si el año anterior tiene todos sus meses).
  function sumar(filas, desde, hasta, campo) {
    const por = new Map(filas.map(f => [f.periodo, f]));
    const meses = mesesEntre(desde, hasta);
    const val = p => Number(por.get(p)[campo]) || 0;
    const suma = meses.filter(p => por.has(p)).reduce((s, p) => s + val(p), 0);
    const ant = meses.map(p => p - 100);
    const sumaAnt = ant.every(p => por.has(p)) ? ant.reduce((s, p) => s + val(p), 0) : null;
    return {
      meses: meses.length, completos: meses.every(p => por.has(p)), suma, sumaAnt,
      dif: sumaAnt === null ? null : suma - sumaAnt,
      pct: sumaAnt ? (suma / sumaAnt - 1) * 100 : null,
    };
  }

  // Rangos listos: año en curso a la fecha, últimos 12 meses y cada año completo que traen los datos.
  // enCurso: mes que va a medias (corte semanal); su año no cuenta como año completo.
  function atajos(filas, enCurso) {
    if (!filas.length) return [];
    const ps = filas.map(f => f.periodo).sort((a, b) => a - b);
    const u = ps[ps.length - 1], y = Math.floor(u / 100);
    const desde12 = u % 100 === 12 ? y * 100 + 1 : (y - 1) * 100 + u % 100 + 1;   // el mes siguiente, un año antes
    const out = [{ nombre: `Año ${y} a la fecha`, desde: y * 100 + 1, hasta: u },
                 { nombre: 'Últimos 12 meses', desde: desde12, hasta: u }];
    const tiene = new Set(ps);
    const anios = [...new Set(ps.map(p => Math.floor(p / 100)))].sort((a, b) => b - a);
    for (const a of anios) {
      const doce = mesesEntre(a * 100 + 1, a * 100 + 12);
      if (doce.every(p => tiene.has(p)) && !doce.includes(enCurso)) out.push({ nombre: `Año ${a}`, desde: a * 100 + 1, hasta: a * 100 + 12 });
    }
    return out;
  }

  const nombreMes = p => `${MES[p % 100 - 1]} ${Math.floor(p / 100)}`;

  function iniciar(doc) {
    const caja = doc.getElementById('cuentas'), fuente = doc.getElementById('datos-cuentas');
    if (!caja || !fuente) return;
    const D = JSON.parse(fuente.textContent);
    const mx = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' });
    const $ = v => (v === null || v === undefined ? '—' : mx.format(v));
    const pc = v => (v === null ? '' : `<span class="vc ${v >= 0 ? 'up' : 'down'}">${v > 0 ? '+' : ''}${v.toFixed(1)}%</span>`);
    const st = { tipo: 'bonos' };
    const el = id => doc.getElementById(id);

    function opciones() {
      const ps = D[st.tipo].map(f => f.periodo).sort((a, b) => b - a);
      const html = ps.map(p => `<option value="${p}">${nombreMes(p)}</option>`).join('');
      el('c-desde').innerHTML = html; el('c-hasta').innerHTML = html;
      el('c-atajos').innerHTML = atajos(D[st.tipo], D.en_curso).map((a, i) =>
        `<button type="button" data-i="${i}">${a.nombre}</button>`).join('');
      const a0 = atajos(D[st.tipo], D.en_curso)[0];
      if (a0) { el('c-desde').value = a0.desde; el('c-hasta').value = a0.hasta; }
    }

    function caja3(et, r) {
      const sub = r.sumaAnt === null ? '<small>sin el mismo periodo completo del año anterior</small>'
        : `<small>${$(r.sumaAnt)} el año anterior · ${r.dif >= 0 ? '+' : ''}${$(r.dif)} ${pc(r.pct)}</small>`;
      return `<div><span>${et}</span><b>${$(r.suma)}</b>${sub}</div>`;
    }

    function nota(completos, meses) {
      const t = [];
      if (!completos) t.push('Ojo: al rango le faltan meses que el portal no trae.');
      if (D.en_curso && meses.includes(D.en_curso)) t.push(`Ojo: ${nombreMes(D.en_curso)} va a medias (al corte); el año anterior es el mes completo.`);
      return t.join(' ');
    }

    function pintar() {
      let d = Number(el('c-desde').value), h = Number(el('c-hasta').value);
      if (d > h) [d, h] = [h, d];
      const filas = D[st.tipo], por = new Map(filas.map(f => [f.periodo, f]));
      const meses = mesesEntre(d, h);
      let big = '', cab = '', cuerpo = '', tot = '';
      if (st.tipo === 'bonos') {
        const r = sumar(filas, d, h, 'total');
        big = caja3(`Bonos · ${nombreMes(d)} a ${nombreMes(h)} (${r.meses} meses)`, r) +
              `<div><span>Promedio por mes</span><b>${$(r.suma / r.meses)}</b></div>`;
        cab = '<th>Mes</th><th class="n">Total pagado</th><th class="n">Año anterior</th><th class="n">Diferencia</th>';
        cuerpo = meses.map(p => {
          const a = por.get(p), b = por.get(p - 100);
          const va = a ? a.total : null, vb = b ? b.total : null;
          return `<tr><td>${nombreMes(p)}</td><td class="n key">${$(va)}</td><td class="n">${$(vb)}</td>` +
                 `<td class="n">${va !== null && vb !== null ? $(va - vb) + ' ' + pc(vb ? (va / vb - 1) * 100 : null) : '—'}</td></tr>`;
        }).join('');
        tot = `<tr class="tot"><td>Total</td><td class="n">${$(r.suma)}</td><td class="n">${$(r.sumaAnt)}</td><td class="n">${r.dif === null ? '—' : $(r.dif)}</td></tr>`;
        el('c-nota').textContent = nota(r.completos, meses);
      } else {
        const e = sumar(filas, d, h, 'cargos'), s = sumar(filas, d, h, 'pagos');
        const fin = por.get(h);
        big = caja3(`Entradas · ${nombreMes(d)} a ${nombreMes(h)}`, e) + caja3('Salidas', s) +
              `<div><span>Saldo al cierre de ${nombreMes(h)}</span><b>${$(fin ? fin.saldo : null)}</b></div>`;
        cab = '<th>Mes</th><th class="n">Entradas</th><th class="n">Salidas</th><th class="n">Saldo</th>';
        cuerpo = meses.map(p => {
          const a = por.get(p);
          return `<tr><td>${nombreMes(p)}</td><td class="n">${$(a ? a.cargos : null)}</td><td class="n">${$(a ? a.pagos : null)}</td><td class="n key">${$(a ? a.saldo : null)}</td></tr>`;
        }).join('');
        tot = `<tr class="tot"><td>Total</td><td class="n">${$(e.suma)}</td><td class="n">${$(s.suma)}</td><td class="n"></td></tr>`;
        el('c-nota').textContent = nota(e.completos, meses);
      }
      el('c-big').innerHTML = big;
      el('c-tabla').innerHTML = `<thead><tr>${cab}</tr></thead><tbody>${cuerpo}${tot}</tbody>`;
      for (const b of caja.querySelectorAll('[data-t]')) b.classList.toggle('on', b.dataset.t === st.tipo);
    }

    caja.addEventListener('click', ev => {
      const b = ev.target.closest('button');
      if (!b) return;
      if (b.dataset.t) { st.tipo = b.dataset.t; opciones(); }
      else if (b.dataset.i) { const a = atajos(D[st.tipo], D.en_curso)[Number(b.dataset.i)]; el('c-desde').value = a.desde; el('c-hasta').value = a.hasta; }
      pintar();
    });
    el('c-desde').addEventListener('change', pintar);
    el('c-hasta').addEventListener('change', pintar);
    opciones(); pintar();
  }

  const api = { mesesEntre, sumar, atajos, nombreMes, iniciar };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else { raiz.Cuentas = api; if (raiz.document) iniciar(raiz.document); }
})(typeof window !== 'undefined' ? window : this);
