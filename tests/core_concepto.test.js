// Total / Merch / Merch + Prem en Compras (21-dic-2026): conConcepto con el corte real de data/latest.json.
// Total = mercancía + premiums + misceláneos, como el portal; Merch + Prem es la de siempre.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const Core = require('../assets/core.js');

const D = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'latest.json'), 'utf8'));
const suma = (xs, k) => Math.round(xs.reduce((s, d) => s + (d[k] || 0), 0) * 100) / 100;
const cerca = (a, b) => assert.ok(Math.abs(a - b) < 1, `${a} ≠ ${b}`);

for (const per of ['MTD', 'YTD']) {
  test(`${per}: las tres sumas salen de las columnas del portal`, () => {
    const r = Core.periodoPortal(D, per === 'YTD' ? { tipo: 'ytd' } : { tipo: 'meses', meses: [(Core.mesesDisponibles(D, 'compras').find((x) => x.mtd) || {}).k] }, null, null, { reporte: 'compras' });
    assert.ok(!r.error, r.error);
    const filas = D.compras[per].filas;
    const col = (i) => filas.reduce((s, f) => s + (f[i] || 0), 0);
    if (per === 'MTD') {
      cerca(suma(Core.conConcepto(r.dist, 'M'), 'a'), col(1));
      cerca(suma(Core.conConcepto(r.dist, 'MP'), 'a'), col(1) + col(2));
      cerca(suma(Core.conConcepto(r.dist, 'T'), 'a'), col(1) + col(2) + col(3));
      cerca(suma(Core.conConcepto(r.dist, 'T'), 'b'), col(4) + col(5) + col(6));
    }
    assert.ok(suma(Core.conConcepto(r.dist, 'T'), 'a') >= suma(Core.conConcepto(r.dist, 'MP'), 'a') - 1);
  });
}

test('sin las columnas aparte (ventas), conConcepto no cambia nada', () => {
  const filas = [{ id: '1', a: 5, b: 3 }];
  assert.deepStrictEqual(Core.conConcepto(filas, 'T'), filas);
  assert.deepStrictEqual(Core.conConcepto([{ id: '1', a: 5, b: 3, at: 7, bt: 4 }], 'T')[0], { id: '1', a: 7, b: 4, at: 7, bt: 4 });
});
