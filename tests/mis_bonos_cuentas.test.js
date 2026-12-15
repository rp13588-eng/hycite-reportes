// Cuentas del reporte privado de bonos (scripts/mis_bonos_cuentas.js): suma de un rango de meses que Alejandro escoge
// y el mismo rango del año anterior. Datos de prueba.
const test = require('node:test');
const assert = require('node:assert');
const C = require('../scripts/mis_bonos_cuentas.js');

const filas = [];
for (const y of [2025, 2026]) for (let m = 1; m <= 12; m++) {
  if (y === 2026 && m > 11) break;
  filas.push({ periodo: y * 100 + m, total: (y - 2024) * 100 + m, cargos: 10, pagos: -1, saldo: y * 10 + m });
}

test('cuenta los meses de un rango aunque cruce de año', () => {
  assert.deepStrictEqual(C.mesesEntre(202511, 202602), [202511, 202512, 202601, 202602]);
  assert.deepStrictEqual(C.mesesEntre(202603, 202603), [202603]);
});

test('suma el rango y lo compara con el mismo rango del año anterior', () => {
  const r = C.sumar(filas, 202601, 202603, 'total');
  assert.strictEqual(r.meses, 3);
  assert.strictEqual(r.suma, 201 + 202 + 203);
  assert.strictEqual(r.sumaAnt, 101 + 102 + 103);
  assert.strictEqual(r.dif, 300);
  assert.ok(Math.abs(r.pct - (606 / 306 - 1) * 100) < 1e-9);
});

test('si al año anterior le faltan meses no compara', () => {
  const r = C.sumar(filas, 202501, 202503, 'total');
  assert.strictEqual(r.sumaAnt, null);
  assert.strictEqual(r.pct, null);
  assert.strictEqual(r.completos, true);
});

test('avisa si al rango le faltan meses', () => {
  const r = C.sumar(filas, 202610, 202612, 'total');
  assert.strictEqual(r.completos, false);
  assert.strictEqual(r.suma, 210 + 211);
});

test('acepta el rango al revés', () => {
  assert.deepStrictEqual(C.sumar(filas, 202603, 202601, 'total'), C.sumar(filas, 202601, 202603, 'total'));
});

test('atajos: año a la fecha, últimos 12 meses y años completos', () => {
  const a = C.atajos(filas);
  const por = Object.fromEntries(a.map(x => [x.nombre, [x.desde, x.hasta]]));
  assert.deepStrictEqual(por['Año 2026 a la fecha'], [202601, 202611]);
  assert.deepStrictEqual(por['Últimos 12 meses'], [202512, 202611]);
  assert.deepStrictEqual(por['Año 2025'], [202501, 202512]);
  assert.ok(!('Año 2026' in por));
});

test('el año del mes que va a medias no sale como año completo', () => {
  const f = filas.concat([{ periodo: 202612, total: 1 }]);
  assert.ok(C.atajos(f).some(x => x.nombre === 'Año 2026'));
  assert.ok(!C.atajos(f, 202612).some(x => x.nombre === 'Año 2026'));
});
