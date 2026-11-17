// Float-stage geometry mirroring sqviz/geometry.py (Kaggle squares-in-squares metric).
(function (root) {
  var FLOAT_TOL = 1e-8; // SAT per-axis tolerance
  var AABB_PAD = 1e-7;  // padding of AABBs
  var CELL = 1.5;       // uniform-grid cell size for the broad phase

  function corners(x, y, a) {
    var h = 0.5, c = Math.cos(a), s = Math.sin(a);
    var dx1 = h * c - h * s, dy1 = h * s + h * c;
    var dx2 = -h * c - h * s, dy2 = -h * s + h * c;
    return [[x + dx1, y + dy1], [x + dx2, y + dy2], [x - dx1, y - dy1], [x - dx2, y - dy2]];
  }

  function halfExtent(a) {
    return 0.5 * (Math.abs(Math.cos(a)) + Math.abs(Math.sin(a)));
  }

  // L = max(x-extent, y-extent), coordinates relative to square 0's center (as Python).
  function sideLength(sqs) {
    var x0 = sqs[0].x, y0 = sqs[0].y;
    var xmin = Infinity, ymin = Infinity, xmax = -Infinity, ymax = -Infinity;
    for (var k = 0; k < sqs.length; k++) {
      var q = sqs[k], h = halfExtent(q.a), dx = q.x - x0, dy = q.y - y0;
      xmin = Math.min(xmin, dx - h); xmax = Math.max(xmax, dx + h);
      ymin = Math.min(ymin, dy - h); ymax = Math.max(ymax, dy + h);
    }
    return Math.max(xmax - xmin, ymax - ymin);
  }

  function project(cs, ax, ay) {
    var lo = Infinity, hi = -Infinity;
    for (var k = 0; k < cs.length; k++) {
      var v = ax * cs[k][0] + ay * cs[k][1];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    return [lo, hi];
  }

  function satFloat(p, q) {
    var cp = corners(p.x, p.y, p.a), cq = corners(q.x, q.y, q.a);
    var axes = [], angs = [p.a, q.a];
    for (var k = 0; k < 2; k++) {
      var c = Math.cos(angs[k]), s = Math.sin(angs[k]);
      axes.push([c, s], [-s, c]);
    }
    var minO = Infinity;
    for (var m = 0; m < axes.length; m++) {
      var pp = project(cp, axes[m][0], axes[m][1]);
      var qq = project(cq, axes[m][0], axes[m][1]);
      var o = Math.min(pp[1], qq[1]) - Math.max(pp[0], qq[0]);
      if (o < -FLOAT_TOL) return 'separated';
      minO = Math.min(minO, o);
    }
    return minO > FLOAT_TOL ? 'overlapping' : 'undecided';
  }

  function classify(sqs) {
    var n = sqs.length, grid = new Map(), box = [], i, j;
    for (i = 0; i < n; i++) {
      var h = halfExtent(sqs[i].a) + AABB_PAD;
      box.push([sqs[i].x - h, sqs[i].x + h, sqs[i].y - h, sqs[i].y + h]);
      var key = Math.floor(sqs[i].x / CELL) + ',' + Math.floor(sqs[i].y / CELL);
      if (!grid.has(key)) grid.set(key, []);
      grid.get(key).push(i);
    }
    var pairs = [];
    for (i = 0; i < n; i++) {
      var cx = Math.floor(sqs[i].x / CELL), cy = Math.floor(sqs[i].y / CELL);
      for (var gx = cx - 1; gx <= cx + 1; gx++) {
        for (var gy = cy - 1; gy <= cy + 1; gy++) {
          var cell = grid.get(gx + ',' + gy);
          if (!cell) continue;
          for (var t = 0; t < cell.length; t++) {
            j = cell[t];
            if (j <= i) continue;
            var a = box[i], b = box[j];
            if (b[0] <= a[1] && a[0] <= b[1] && b[2] <= a[3] && a[2] <= b[3]) pairs.push([i, j]);
          }
        }
      }
    }
    pairs.sort(function (u, v) { return u[0] - v[0] || u[1] - v[1]; });
    var rep = { overlapping: [], undecided: [] };
    for (var k = 0; k < pairs.length; k++) {
      var verdict = satFloat(sqs[pairs[k][0]], sqs[pairs[k][1]]);
      if (verdict === 'overlapping') rep.overlapping.push(pairs[k]);
      else if (verdict === 'undecided') rep.undecided.push(pairs[k]);
    }
    return rep;
  }

  var api = { corners: corners, sideLength: sideLength, satFloat: satFloat, classify: classify,
              FLOAT_TOL: FLOAT_TOL, AABB_PAD: AABB_PAD };
  root.SQ = root.SQ || {};
  root.SQ.geom = api;
  if (typeof module !== 'undefined') module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
