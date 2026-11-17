const test = require('node:test');
const assert = require('node:assert/strict');
require('../../viewer/geometry.js');
const m = require('../../viewer/model.js');
const ed = require('../../viewer/editor.js');

const near = (a, b, t = 1e-12) => assert.ok(Math.abs(a - b) < t, `${a} vs ${b}`);
const sq = (x, y, deg) => ({ x, y, a: deg * Math.PI / 180, xs: null, ys: null, as: null });

test('hitTest uses square-local coordinates', () => {
  const s = [sq(0, 0, 45)];
  // (0.6, 0) is inside the 45-degree diamond (half-diagonal 0.707)
  assert.equal(ed.hitTest(s, 0.6, 0), 0);
  // (0.45, 0.45) is inside the axis-aligned box but outside the rotated square
  assert.equal(ed.hitTest(s, 0.45, 0.45), -1);
  assert.equal(ed.hitTest([sq(0, 0, 0)], 0.5, -0.5), 0);   // boundary counts (|u|,|v| <= 0.5)
  assert.equal(ed.hitTest([sq(0, 0, 0)], 0.51, 0), -1);
});

test('hitTest returns the topmost (last drawn) square', () => {
  const s = [sq(0, 0, 0), sq(0.3, 0, 0), sq(5, 5, 0)];
  assert.equal(ed.hitTest(s, 0.1, 0), 1);
  assert.equal(ed.hitTest(s, -0.4, 0), 0);
  assert.equal(ed.hitTest(s, 3, 3), -1);
});

test('inBox selects squares whose centers fall inside, corner order irrelevant', () => {
  const s = [sq(0, 0, 0), sq(1, 1, 0), sq(2, 2, 0)];
  assert.deepEqual(ed.inBox(s, 1.5, 1.5, -0.1, -0.1), [0, 1]);
  assert.deepEqual(ed.inBox(s, 3, 3, 2.5, 2.5), []);
});

test('moveDelta snaps the grabbed center to the grid', () => {
  const g = sq(0.5, 0.5, 0);
  const d = ed.moveDelta(g, 0.23, -0.12, 0.05);
  near(g.x + d.dx, 0.75); near(g.y + d.dy, 0.4);
  const raw = ed.moveDelta(g, 0.23, -0.12, null);
  assert.deepEqual(raw, { dx: 0.23, dy: -0.12 });
});

test('moveDelta snaps an off-grid grabbed square onto the grid (others keep offsets)', () => {
  const s = [sq(0.512, 0.5, 0), sq(1.7, 0.3, 0)];
  const d = ed.moveDelta(s[0], 0.001, 0, 0.05);
  const out = m.moveSel(s, [0, 1], d.dx, d.dy);
  near(out[0].x, 0.5); near(out[1].x - out[0].x, 1.7 - 0.512);
});

test('rotateDelta snaps the primary square absolute angle', () => {
  const a0 = 10 * Math.PI / 180;
  const dA = ed.rotateDelta(a0, 12 * Math.PI / 180, 15);   // 22 deg -> 15 deg
  near((a0 + dA) * 180 / Math.PI, 15, 1e-9);
  near(ed.rotateDelta(a0, 0.3, null), 0.3);
});

test('handlePos sits 0.4 outside the selection AABB top-right corner', () => {
  const s = [sq(0.5, 0.5, 0), sq(2.5, 1.5, 0), sq(10, 10, 0)];
  const h = ed.handlePos(s, [0, 1]);
  near(h[0], 3.4); near(h[1], 2.4);
  const r = ed.handlePos([sq(0, 0, 45)], [0]);
  near(r[0], Math.SQRT1_2 + 0.4); near(r[1], Math.SQRT1_2 + 0.4);
  assert.equal(ed.handlePos(s, []), null);
});

test('parseNum accepts finite numbers only', () => {
  assert.equal(ed.parseNum(' 2.5 '), 2.5);
  assert.equal(ed.parseNum('-1e-3'), -0.001);
  assert.equal(ed.parseNum(''), null);
  assert.equal(ed.parseNum('abc'), null);
  assert.equal(ed.parseNum('1/2'), null);
  assert.equal(ed.parseNum('Infinity'), null);
  assert.equal(ed.parseNum('NaN'), null);
});

test('saveBaseline is the team best L, else the grid value', () => {
  assert.equal(ed.saveBaseline(5, 2.70711), 2.70711);
  assert.equal(ed.saveBaseline(5, null), 3);
  assert.equal(ed.saveBaseline(4, null), 2);
  assert.equal(ed.saveBaseline(1000, null), 32);
});

test('canSave needs squares, no overlap and L below the baseline by 1e-12', () => {
  const an = (L, over) => ({ L, rep: { overlapping: over || [], undecided: [] } });
  assert.equal(ed.canSave(an(2.7), 5, null), true);
  assert.equal(ed.canSave(an(3), 5, null), false);
  assert.equal(ed.canSave(an(3 - 5e-13), 5, null), false);
  assert.equal(ed.canSave(an(2.7, [[0, 1]]), 5, null), false);
  assert.equal(ed.canSave(an(2.70711), 5, 2.70711), false);
  assert.equal(ed.canSave(an(2.70710), 5, 2.70711), true);
  assert.equal(ed.canSave(null, 0, null), false);
});

test('sourceLabel names where the builder layout was copied from', () => {
  assert.equal(ed.sourceLabel(null), 'builder');
  assert.equal(ed.sourceLabel('file:run 7.csv'), 'builder (from results/run 7.csv)');
  assert.equal(ed.sourceLabel('local:mine.csv'), 'builder (from local file mine.csv)');
  assert.equal(ed.sourceLabel('best'), 'builder (from team best)');
  assert.equal(ed.sourceLabel('best:zhang'), 'builder (from record of zhang)');
  assert.equal(ed.sourceLabel('builder'), 'builder');
});
