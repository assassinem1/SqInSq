const test = require('node:test');
const assert = require('node:assert/strict');
const geom = require('../../viewer/geometry.js');
const m = require('../../viewer/model.js');

const LONG = '0.12345678901234567890123456789012345678901234567890';
const near = (a, b, t = 1e-12) => assert.ok(Math.abs(a - b) < t, `${a} vs ${b}`);

test('fmt rejects non-finite', () => {
  assert.throws(() => m.fmt(NaN), /non-finite value/);
  assert.throws(() => m.fmt(Infinity), /non-finite value/);
  assert.throws(() => m.fmt(-Infinity), /non-finite value/);
  assert.equal(m.fmt(1e-7), '1e-7');
});

test('verbatim strings survive untouched squares', () => {
  const rows = [[LONG, '1.5', '0'], ['2.5', LONG, '0.7853981633974483']];
  assert.deepEqual(m.toRows(m.fromRows(rows)), rows);
});

test('move nulls only x,y', () => {
  const sqs = m.moveSel(m.fromRows([['0.5', '0.5', '0.3'], ['1.5', '0.5', '0']]), [0], 1, 2);
  assert.equal(sqs[0].xs, null);
  assert.equal(sqs[0].ys, null);
  assert.equal(sqs[0].as, '0.3');
  assert.equal(sqs[1].xs, '1.5');
  near(sqs[0].x, 1.5); near(sqs[0].y, 2.5);
});

test('rotate group about centroid', () => {
  const sqs = m.fromRows([['0', '0', '0'], ['2', '0', '0']]);
  const c = m.centroid(sqs, [0, 1]);
  const r = m.rotateSel(sqs, [0, 1], Math.PI / 2, c.x, c.y);
  near(r[0].x, 1); near(r[0].y, -1);
  near(r[1].x, 1); near(r[1].y, 1);
  near(r[0].a, Math.PI / 2); near(r[1].a, Math.PI / 2);
  assert.equal(sqs[0].x, 0); // input not mutated
});

test('snap', () => {
  near(m.snapAngle(0.80, 15), 45 * Math.PI / 180);
  near(m.snapValue(1.337, 0.05), 1.35);
});

test('displayDeg in [0, 90)', () => {
  for (const a of [-0.1, 0, Math.PI / 2, -1e-20, 5, -7]) {
    const d = m.displayDeg(a);
    assert.ok(d >= 0 && d < 90, `${a} -> ${d}`);
  }
});

test('setField, deleteSel', () => {
  const sqs = m.fromRows([['0.5', '0.5', '0'], ['1.5', '0.5', '0']]);
  const s2 = m.setField(sqs, [1], 'deg', 90);
  near(s2[1].a, Math.PI / 2);
  assert.equal(s2[1].as, null);
  assert.equal(s2[1].xs, '1.5');
  assert.deepEqual(m.deleteSel(sqs, [0]).map((q) => q.xs), ['1.5']);
});

test('newGrid matches python grid_squares', () => {
  const g = m.newGrid(5);
  assert.deepEqual(m.toRows(g).slice(0, 4), [['0.5', '0.5', '0'], ['1.5', '0.5', '0'], ['2.5', '0.5', '0'], ['0.5', '1.5', '0']]);
  assert.equal(m.toRows(m.newGrid(9))[8][0], '2.5'); // k = 3 exactly
  assert.equal(m.toRows(m.newGrid(10))[9][1], '2.5'); // k = 4
});

test('history', () => {
  const h = new m.History();
  const A = m.fromRows([['0.5', '0.5', '0']]);
  const B = m.fromRows([['1.5', '0.5', '0']]);
  const C = m.fromRows([['2.5', '0.5', '0']]);
  h.push(A);
  assert.equal(h.undo(), null);
  h.push(B);
  assert.deepEqual(h.undo(), A);
  assert.deepEqual(h.redo(), B);
  assert.equal(h.redo(), null);
  h.undo();
  h.push(C);
  assert.equal(h.redo(), null);
  assert.deepEqual(h.undo(), A);
});

test('addSquare places without overlap', () => {
  assert.deepEqual(m.toRows(m.addSquare([])), [['0.5', '0.5', '0']]);
  const sqs = m.fromRows([['0.5', '0.5', '0.3'], ['1.5', '0.5', '0.7'], ['0.5', '1.5', '0']]);
  const out = m.addSquare(sqs);
  assert.equal(out.length, 4);
  const rep = geom.classify(out);
  const hit = rep.overlapping.concat(rep.undecided).filter((p) => p.includes(3));
  assert.deepEqual(hit, []);
});

test('toCsv', () => {
  const csv = m.toCsv(m.fromRows([['0.5', '0.5', '0'], [LONG, '1.5', '0']]));
  assert.equal(csv, `id,n,square_id,x,y,angle\n0,2,0,0.5,0.5,0\n1,2,1,${LONG},1.5,0\n`);
});

test('wrapAngle reduces into (-pi, pi]', () => {
  assert.equal(m.wrapAngle(Math.PI), Math.PI);
  assert.equal(m.wrapAngle(-Math.PI), Math.PI);
  assert.equal(m.wrapAngle(0), 0);
  near(m.wrapAngle(3 * Math.PI / 2), -Math.PI / 2);
  near(m.wrapAngle(-7), -7 + 2 * Math.PI);
});

test('edited angles stay bounded; unedited squares keep their strings', () => {
  let sqs = m.fromRows([['0.5', '0.5', '0.3'], ['5', '5', '7.5']]);
  for (let i = 0; i < 2000; i++) sqs = m.rotateSel(sqs, [0], 1, 0.5, 0.5);
  assert.ok(sqs[0].a > -Math.PI && sqs[0].a <= Math.PI, String(sqs[0].a));
  near(Math.cos(sqs[0].a), Math.cos(0.3 + 2000), 1e-9);
  near(Math.sin(sqs[0].a), Math.sin(0.3 + 2000), 1e-9);
  assert.deepEqual(m.toRows(sqs)[1], ['5', '5', '7.5']);   // |7.5| > pi but never edited
  const typed = m.setField(sqs, [0], 'deg', 1e6);          // 1e6 deg = 17453 rad > metric's 100
  assert.ok(Math.abs(typed[0].a) <= Math.PI);
  near(Math.sin(typed[0].a), Math.sin(1e6 * Math.PI / 180), 1e-9);
  assert.ok(Math.abs(Number(m.toRows(typed)[0][2])) <= Math.PI);
});
