// Layout canvas: y axis points up, so world->screen flips y. setLayout redraws without
// changing the view transform; only fit() (and resize) refits.
(function (root) {
  var COLORS = { neutralFill: 'rgba(120,150,200,0.35)', neutralLine: '#445566',
                 overlapFill: 'rgba(220,50,50,0.55)', overlapLine: '#aa0000',
                 undecidedLine: '#e69500', select: '#1a5fb4', bound: '#22aa22' };

  function CanvasView(canvasEl) {
    this.canvas = canvasEl;
    this.ctx = canvasEl.getContext('2d');
    this.sqs = []; this.report = null; this.selection = new Set();
    this.scale = 50; this.ox = 20; this.oy = 20;   // screen = (ox + x*scale, oy - y*scale)
    this.dpr = 1;
    var self = this;
    if (typeof ResizeObserver !== 'undefined') {
      new ResizeObserver(function () { self.resize(); }).observe(canvasEl);
    }
    this.box = null;     // screen-space selection box [x0, y0, x1, y1] while box-selecting
    this.resize();
    // Wheel zooms around the cursor; select/move/rotate/pan handlers live in editor.js.
    canvasEl.addEventListener('wheel', function (e) {
      e.preventDefault();
      var r = canvasEl.getBoundingClientRect();
      var dy = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1);   // lines/pages -> px
      self.zoomAt(e.clientX - r.left, e.clientY - r.top, Math.exp(-dy * 0.0015));
    }, { passive: false });
  }

  // Zoom by factor f keeping the world point under screen point (px, py) fixed.
  CanvasView.prototype.zoomAt = function (px, py, f) {
    var w = this.screenToWorld(px, py);
    this.scale = Math.min(1e5, Math.max(0.5, this.scale * f));
    this.ox = px - w[0] * this.scale;
    this.oy = py + w[1] * this.scale;
    this.draw();
  };

  CanvasView.prototype.panBy = function (dx, dy) { this.ox += dx; this.oy += dy; this.draw(); };

  CanvasView.prototype.resize = function () {
    var c = this.canvas, r = c.getBoundingClientRect();
    this.dpr = window.devicePixelRatio || 1;
    c.width = Math.max(1, Math.round(r.width * this.dpr));
    c.height = Math.max(1, Math.round(r.height * this.dpr));
    this.fit();
  };

  CanvasView.prototype.setLayout = function (sqs, report, selection) {
    this.sqs = sqs || []; this.report = report || null; this.selection = selection || new Set();
    this.draw();
  };

  CanvasView.prototype.worldToScreen = function (x, y) {
    return [this.ox + x * this.scale, this.oy - y * this.scale];
  };
  CanvasView.prototype.screenToWorld = function (px, py) {
    return [(px - this.ox) / this.scale, (this.oy - py) / this.scale];
  };

  // Axis-aligned bounds of all square corners, or null for an empty layout.
  CanvasView.prototype.bounds = function () {
    if (!this.sqs.length) return null;
    var b = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
    this.sqs.forEach(function (q) {
      SQ.geom.corners(q.x, q.y, q.a).forEach(function (c) {
        b.minX = Math.min(b.minX, c[0]); b.maxX = Math.max(b.maxX, c[0]);
        b.minY = Math.min(b.minY, c[1]); b.maxY = Math.max(b.maxY, c[1]);
      });
    });
    return b;
  };

  CanvasView.prototype.fit = function () {
    var w = this.canvas.width / this.dpr, h = this.canvas.height / this.dpr, b = this.bounds();
    if (b) {
      var m = 0.6;   // world margin so the rotate handle (0.4 outside a selection) stays on screen
      b = { minX: b.minX - m, minY: b.minY - m, maxX: b.maxX + m, maxY: b.maxY + m };
      var side = Math.max(b.maxX - b.minX, b.maxY - b.minY, 1e-9), pad = 24;
      this.scale = Math.max(1, Math.min((w - 2 * pad) / side, (h - 2 * pad) / side));
      this.ox = (w - (b.maxX - b.minX) * this.scale) / 2 - b.minX * this.scale;
      this.oy = (h + (b.maxY - b.minY) * this.scale) / 2 + b.minY * this.scale;
    }
    this.draw();
  };

  CanvasView.prototype.poly = function (cs) {
    var ctx = this.ctx, p = this.worldToScreen(cs[0][0], cs[0][1]);
    ctx.beginPath(); ctx.moveTo(p[0], p[1]);
    for (var k = 1; k < 4; k++) { p = this.worldToScreen(cs[k][0], cs[k][1]); ctx.lineTo(p[0], p[1]); }
    ctx.closePath();
  };

  CanvasView.prototype.draw = function () {
    var ctx = this.ctx, w = this.canvas.width / this.dpr, h = this.canvas.height / this.dpr;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    var b = this.bounds();
    if (!b) return;
    var rep = this.report || { overlapping: [], undecided: [] }, self = this;
    var over = new Set(), und = new Set();
    rep.overlapping.forEach(function (p) { over.add(p[0]); over.add(p[1]); });
    rep.undecided.forEach(function (p) { und.add(p[0]); und.add(p[1]); });

    // Tight bounding square: side L anchored at the AABB's lower-left corner (y up).
    var L = SQ.geom.sideLength(this.sqs), p0 = this.worldToScreen(b.minX, b.minY);
    ctx.save(); ctx.setLineDash([6, 4]); ctx.strokeStyle = COLORS.bound; ctx.lineWidth = 1.5;
    ctx.strokeRect(p0[0], p0[1] - L * this.scale, L * this.scale, L * this.scale);
    ctx.restore();

    this.sqs.forEach(function (q, i) {
      self.poly(SQ.geom.corners(q.x, q.y, q.a));
      ctx.fillStyle = over.has(i) ? COLORS.overlapFill : COLORS.neutralFill; ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = over.has(i) ? COLORS.overlapLine : und.has(i) ? COLORS.undecidedLine : COLORS.neutralLine;
      if (und.has(i) && !over.has(i)) ctx.lineWidth = 2.5;
      ctx.stroke();
      if (self.selection.has(i)) { ctx.lineWidth = 3; ctx.strokeStyle = COLORS.select; ctx.stroke(); }
      if (self.scale > 28) {
        var c = self.worldToScreen(q.x, q.y);
        ctx.fillStyle = '#333'; ctx.font = '11px sans-serif'; ctx.textAlign = 'center';
        ctx.textBaseline = 'middle'; ctx.fillText(String(i), c[0], c[1]);
      }
    });

    // Rotate handle beside the selection (position from SQ.edit, loaded after this file).
    var h = this.selection.size && SQ.edit ? SQ.edit.handlePos(this.sqs, Array.from(this.selection)) : null;
    if (h) {
      var hp = this.worldToScreen(h[0], h[1]), r = SQ.edit.HANDLE_PX;
      ctx.beginPath(); ctx.arc(hp[0], hp[1], r, 0, 2 * Math.PI);
      ctx.fillStyle = '#fff'; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = COLORS.select; ctx.stroke();
      ctx.beginPath(); ctx.arc(hp[0], hp[1], r / 2, -Math.PI / 2, Math.PI); ctx.lineWidth = 1.5; ctx.stroke();
    }
    if (this.box) {
      var bx = this.box;
      ctx.save(); ctx.setLineDash([4, 3]); ctx.strokeStyle = COLORS.select; ctx.lineWidth = 1;
      ctx.fillStyle = 'rgba(26,95,180,0.08)';
      ctx.fillRect(bx[0], bx[1], bx[2] - bx[0], bx[3] - bx[1]);
      ctx.strokeRect(bx[0], bx[1], bx[2] - bx[0], bx[3] - bx[1]);
      ctx.restore();
    }
  };

  root.SQ = root.SQ || {};
  root.SQ.CanvasView = CanvasView;
})(window);
