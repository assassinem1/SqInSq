const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const geom = require('../../viewer/geometry.js');

const fx = JSON.parse(fs.readFileSync(path.join(__dirname, '../../viewer/fixtures/geometry_cases.json'), 'utf8'));
const toSq = (r) => ({ x: Number(r[0]), y: Number(r[1]), a: Number(r[2]) });

test('fixture pairs', () => {
  for (const c of fx.pairs) {
    assert.equal(geom.satFloat(toSq(c.a), toSq(c.b)), c.expect, c.name);
    assert.equal(geom.satFloat(toSq(c.b), toSq(c.a)), c.expect, c.name + ' (swapped)');
  }
});

test('fixture layouts', () => {
  for (const lay of fx.layouts) {
    const sqs = lay.squares.map(toSq);
    assert.ok(Math.abs(geom.sideLength(sqs) - lay.L) < 1e-12, lay.name + ' L');
    const rep = geom.classify(sqs);
    assert.deepEqual(rep.overlapping, lay.overlapping, lay.name);
    assert.equal(rep.undecided.length, lay.undecided_count, lay.name);
  }
});

test('corners order', () => {
  const got = geom.corners(0.5, 0.5, 0).map((p) => p.map((v) => Math.round(v * 10) / 10));
  assert.deepEqual(got, [[1, 1], [0, 1], [0, 0], [1, 0]]);
});

test('classify equals brute force on 1000 random squares', () => {
  let state = 12345;
  const rnd = () => { state = (1664525 * state + 1013904223) >>> 0; return state / 2 ** 32; };
  const sqs = [];
  for (let i = 0; i < 1000; i++) sqs.push({ x: rnd() * 32, y: rnd() * 32, a: rnd() * Math.PI });
  const brute = { overlapping: [], undecided: [] };
  for (let i = 0; i < sqs.length; i++) {
    for (let j = i + 1; j < sqs.length; j++) {
      const v = geom.satFloat(sqs[i], sqs[j]);
      if (v === 'overlapping') brute.overlapping.push([i, j]);
      else if (v === 'undecided') brute.undecided.push([i, j]);
    }
  }
  const rep = geom.classify(sqs);
  assert.ok(brute.overlapping.length > 0);
  assert.deepEqual(rep.overlapping, brute.overlapping);
  assert.deepEqual(rep.undecided, brute.undecided);
});
