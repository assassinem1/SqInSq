// Layout-editing model: verbatim strings are kept until a coordinate is edited (then null).
(function (root) {
  function fmt(v) {
    if (!Number.isFinite(v)) throw new Error('non-finite value');
    return String(v);
  }

  function fromRows(rows) {
    return rows.map(function (r) {
      return { x: Number(r[0]), y: Number(r[1]), a: Number(r[2]), xs: r[0], ys: r[1], as: r[2] };
    });
  }

  function toRows(sqs) {
    return sqs.map(function (q) {
      return [q.xs === null ? fmt(q.x) : q.xs, q.ys === null ? fmt(q.y) : q.ys,
              q.as === null ? fmt(q.a) : q.as];
    });
  }

  function snapAngle(a, stepDeg) {
    return Math.round(a * 180 / Math.PI / stepDeg) * stepDeg * Math.PI / 180;
  }

  function snapValue(v, step) { return Math.round(v / step) * step; }

  // Angle reduced into (-pi, pi]. Applied to edited angles only, so repeated rotations or a
  // large typed theta never exceed the metric's |angle| <= 100 (same square geometrically).
  function wrapAngle(a) {
    var r = a - 2 * Math.PI * Math.round(a / (2 * Math.PI));
    return r <= -Math.PI ? r + 2 * Math.PI : r;
  }

  // Angle in degrees reduced to [0, 90) (squares have 90-degree symmetry).
  function displayDeg(a) {
    var d = ((a * 180 / Math.PI) % 90 + 90) % 90;
    return d >= 90 ? 0 : d;
  }

  // Same placement as Python grid_squares; k = ceil(sqrt(n)) computed exactly in integers.
  function newGrid(n) {
    var k = Math.floor(Math.sqrt(n));
    while (k * k > n) k--;
    while (k * k < n) k++;
    var out = [];
    for (var i = 0; i < n; i++) {
      var x = (i % k) + 0.5, y = Math.floor(i / k) + 0.5;
      out.push({ x: x, y: y, a: 0, xs: String(x), ys: String(y), as: '0' });
    }
    return out;
  }

  function centroid(sqs, ids) {
    var sx = 0, sy = 0;
    ids.forEach(function (i) { sx += sqs[i].x; sy += sqs[i].y; });
    return { x: sx / ids.length, y: sy / ids.length };
  }

  function copy(q) { return { x: q.x, y: q.y, a: q.a, xs: q.xs, ys: q.ys, as: q.as }; }

  function editSel(sqs, ids, fn) {
    var sel = new Set(ids);
    return sqs.map(function (q, i) { var c = copy(q); if (sel.has(i)) fn(c); return c; });
  }

  function moveSel(sqs, ids, dx, dy) {
    return editSel(sqs, ids, function (q) { q.x += dx; q.y += dy; q.xs = null; q.ys = null; });
  }

  function rotateSel(sqs, ids, dA, cx, cy) {
    var c = Math.cos(dA), s = Math.sin(dA);
    return editSel(sqs, ids, function (q) {
      var rx = q.x - cx, ry = q.y - cy;
      q.x = cx + c * rx - s * ry;
      q.y = cy + s * rx + c * ry;
      q.a = wrapAngle(q.a + dA);
      q.xs = null; q.ys = null; q.as = null;
    });
  }

  function setField(sqs, ids, field, value) {
    return editSel(sqs, ids, function (q) {
      if (field === 'x') { q.x = value; q.xs = null; }
      else if (field === 'y') { q.y = value; q.ys = null; }
      else if (field === 'deg') { q.a = wrapAngle(value * Math.PI / 180); q.as = null; }
      else throw new Error('unknown field: ' + field);
    });
  }

  // New unit square right of the layout's true extent, level with its bottom edge.
  // Uses rotated half-extents (not just centers) so the new square cannot overlap.
  function addSquare(sqs) {
    var x = 0.5, y = 0.5;
    if (sqs.length > 0) {
      var maxX = -Infinity, minY = Infinity;
      sqs.forEach(function (q) {
        var h = 0.5 * (Math.abs(Math.cos(q.a)) + Math.abs(Math.sin(q.a)));
        maxX = Math.max(maxX, q.x + h);
        minY = Math.min(minY, q.y - h);
      });
      x = maxX + 1.0; y = minY + 0.5;
    }
    return sqs.map(copy).concat([{ x: x, y: y, a: 0, xs: fmt(x), ys: fmt(y), as: '0' }]);
  }

  function deleteSel(sqs, ids) {
    var sel = new Set(ids);
    return sqs.filter(function (_, i) { return !sel.has(i); }).map(copy);
  }

  function deepCopy(sqs) { return sqs.map(copy); }

  function History() { this.stack = []; this.idx = -1; }
  History.prototype.push = function (sqs) {
    this.stack = this.stack.slice(0, this.idx + 1);
    this.stack.push(deepCopy(sqs));
    this.idx = this.stack.length - 1;
  };
  History.prototype.undo = function () {
    if (this.idx <= 0) return null;
    this.idx--;
    return deepCopy(this.stack[this.idx]);
  };
  History.prototype.redo = function () {
    if (this.idx >= this.stack.length - 1) return null;
    this.idx++;
    return deepCopy(this.stack[this.idx]);
  };

  function toCsv(sqs) {
    var rows = toRows(sqs), n = sqs.length, out = ['id,n,square_id,x,y,angle'];
    rows.forEach(function (r, i) { out.push([i, n, i, r[0], r[1], r[2]].join(',')); });
    return out.join('\n') + '\n';
  }

  var api = { fmt: fmt, fromRows: fromRows, toRows: toRows, snapAngle: snapAngle,
              snapValue: snapValue, wrapAngle: wrapAngle, displayDeg: displayDeg, newGrid: newGrid, centroid: centroid,
              moveSel: moveSel, rotateSel: rotateSel, setField: setField, addSquare: addSquare,
              deleteSel: deleteSel, History: History, toCsv: toCsv };
  root.SQ = root.SQ || {};
  root.SQ.model = api;
  if (typeof module !== 'undefined') module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
