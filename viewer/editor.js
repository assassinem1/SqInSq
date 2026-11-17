// Builder editing. Pure helpers (SQ.edit, unit-tested in node) + the page controller
// (SQ.Editor: mouse, keyboard, Square tab, builder buttons, Check exactly, Save as record).
(function (root) {
  var HANDLE_OFFSET = 0.4;   // rotate handle: world units outside the selection AABB's top-right corner
  var HANDLE_PX = 7;         // handle radius on screen
  var DRAG_PX = 3;           // mouse travel before a press becomes a drag
  var BEST_EPS = 1e-12;      // a record must beat the baseline by more than this (spec 6.3)

  // ---------- pure helpers ----------

  // Topmost (last drawn) square containing world point (wx, wy), tested in square-local
  // coordinates |u|, |v| <= 0.5; -1 if none.
  function hitTest(sqs, wx, wy) {
    for (var i = sqs.length - 1; i >= 0; i--) {
      var q = sqs[i], dx = wx - q.x, dy = wy - q.y;
      if (dx * dx + dy * dy > 0.5 + 1e-9) continue;   // outside the circumcircle (radius sqrt(1/2))
      var c = Math.cos(q.a), s = Math.sin(q.a);
      var u = c * dx + s * dy, v = -s * dx + c * dy;
      if (Math.abs(u) <= 0.5 && Math.abs(v) <= 0.5) return i;
    }
    return -1;
  }

  // Indices of squares whose centers lie in the box with corners (x0, y0), (x1, y1).
  function inBox(sqs, x0, y0, x1, y1) {
    var lx = Math.min(x0, x1), hx = Math.max(x0, x1), ly = Math.min(y0, y1), hy = Math.max(y0, y1);
    var out = [];
    sqs.forEach(function (q, i) { if (q.x >= lx && q.x <= hx && q.y >= ly && q.y <= hy) out.push(i); });
    return out;
  }

  // Move delta for a drag: the grabbed square's center snaps to multiples of `grid`
  // (null = no snap); the same delta is applied to the whole selection.
  function moveDelta(grabbed, rawDx, rawDy, grid) {
    if (!grid) return { dx: rawDx, dy: rawDy };
    var m = root.SQ.model;
    return { dx: m.snapValue(grabbed.x + rawDx, grid) - grabbed.x,
             dy: m.snapValue(grabbed.y + rawDy, grid) - grabbed.y };
  }

  // Rotation delta for a handle drag: the primary square's absolute angle a0 + dA snaps to
  // multiples of stepDeg (null = no snap).
  function rotateDelta(a0, rawDA, stepDeg) {
    if (!stepDeg) return rawDA;
    return root.SQ.model.snapAngle(a0 + rawDA, stepDeg) - a0;
  }

  // World position of the rotate handle for selection ids, or null for an empty selection.
  function handlePos(sqs, ids) {
    var mx = -Infinity, my = -Infinity;
    ids.forEach(function (i) {
      var q = sqs[i];
      if (!q) return;
      var h = 0.5 * (Math.abs(Math.cos(q.a)) + Math.abs(Math.sin(q.a)));
      mx = Math.max(mx, q.x + h); my = Math.max(my, q.y + h);
    });
    return mx === -Infinity ? null : [mx + HANDLE_OFFSET, my + HANDLE_OFFSET];
  }

  // Finite number typed by the user, or null (empty / non-numeric / infinite).
  function parseNum(str) {
    var s = String(str).trim();
    if (s === '') return null;
    var v = Number(s);
    return Number.isFinite(v) ? v : null;
  }

  // L a new record must beat: the team best for n, else the grid value ceil(sqrt(n)).
  function saveBaseline(n, bestL) {
    if (bestL !== null && bestL !== undefined) return bestL;
    var k = Math.floor(Math.sqrt(n));
    while (k * k > n) k--;
    while (k * k < n) k++;
    return k;
  }

  // Save as record is enabled for >= 1 square, no float-stage overlap, L < baseline - 1e-12.
  function canSave(an, n, bestL) {
    return !!an && n >= 1 && an.rep.overlapping.length === 0 && an.L < saveBaseline(n, bestL) - BEST_EPS;
  }

  // "source" label sent with Save as record: where the builder layout was copied from
  // (origin = the page source at the first edit; null for a fresh grid).
  function sourceLabel(origin) {
    if (!origin) return 'builder';
    if (origin.indexOf('file:') === 0) return 'builder (from results/' + origin.slice(5) + ')';
    if (origin.indexOf('local:') === 0) return 'builder (from local file ' + origin.slice(6) + ')';
    if (origin === 'best') return 'builder (from team best)';
    if (origin.indexOf('best:') === 0) return 'builder (from record of ' + origin.slice(5) + ')';
    return 'builder';
  }

  var api = { hitTest: hitTest, inBox: inBox, moveDelta: moveDelta, rotateDelta: rotateDelta,
              handlePos: handlePos, parseNum: parseNum, saveBaseline: saveBaseline, canSave: canSave,
              sourceLabel: sourceLabel, HANDLE_PX: HANDLE_PX };
  root.SQ = root.SQ || {};
  root.SQ.edit = api;
  if (typeof module !== 'undefined') { module.exports = api; return; }

  // ---------- page controller (browser only) ----------
  var $ = function (id) { return document.getElementById(id); };
  var sorted = function (set) { return Array.from(set).sort(function (a, b) { return a - b; }); };

  // app must provide: state, view, recordsData, loadToken, loadedMtime, render(),
  // syncSelects(), post(path, body), refreshRecords().
  function Editor(app) {
    this.app = app;
    this.sqs = null;                         // builder working layout, kept while other sources are shown
    this.dirty = false;                      // builder edited since its last load / save
    this.origin = null;                      // source the builder layout was copied from (null: grid)
    this.saving = false;                     // Save as record request in flight
    this.history = new root.SQ.model.History();   // holds post-edit states; top = current builder layout
    this.primary = -1;                       // last clicked square: reference for angle snapping
    this.drag = null;
    this.raf = 0;
    this.space = false;
    this.editSeq = 0;                        // bumped on every layout change; stale server replies are dropped
    this.message = null;                     // {text, cls} shown at the end of the status line
    this.tabKey = null;                      // Square tab: selection the inputs currently describe
    this.bind();
  }

  // ---- builder layout ----

  // Layout for app.load('builder', n): keep the working layout when n matches, else a fresh grid.
  Editor.prototype.builderLayout = function (n) {
    if (this.sqs === null || (n !== null && n !== this.sqs.length)) {
      this.sqs = root.SQ.model.newGrid(n);
      this.history.push(this.sqs);
      this.dirty = false;
      this.origin = null;
    }
    return this.sqs;
  };

  // Before any edit: a non-builder source is copied (strings kept) into the builder.
  // Model functions never mutate, so sharing the square objects is safe.
  Editor.prototype.ensureBuilder = function () {
    var app = this.app, s = app.state;
    if (s.source === 'builder') return;
    this.origin = s.source;
    this.sqs = s.sqs;
    this.history.push(this.sqs);
    this.dirty = false;
    s.source = 'builder'; s.n = s.sqs.length; s.issue = null; s.dirty = false;
    app.loadToken++;                         // drop any pending load of the old source
    app.loadedMtime = null;
    $('banner').hidden = true;
    app.syncSelects();
  };

  // Install a new builder layout (source must be builder). push=false for drag frames.
  Editor.prototype.setSqs = function (sqs, push) {
    var app = this.app, s = app.state, nChanged = s.n !== sqs.length;
    this.sqs = s.sqs = sqs; s.n = sqs.length;
    if (push) this.history.push(sqs);
    this.dirty = s.dirty = true;
    this.touch();
    if (nChanged) app.syncSelects();
    app.render();
  };

  Editor.prototype.touch = function () { this.editSeq++; this.message = null; };

  Editor.prototype.say = function (text, cls) {
    this.message = { text: text, cls: cls || '' };
    this.app.render();
  };

  Editor.prototype.select = function (set) { this.app.state.selection = set; this.app.render(); };

  Editor.prototype.gridStep = function () {
    if (!$('snap-grid-on').checked) return null;
    var v = parseNum($('snap-grid').value);
    return v > 0 ? v : null;
  };
  Editor.prototype.angleStep = function () {
    if (!$('snap-angle-on').checked) return null;
    var v = parseNum($('snap-angle').value);
    return v > 0 ? v : null;
  };

  // ---- discrete edits (each pushes one history state) ----

  Editor.prototype.newGrid = function () {
    var s = this.app.state, str = prompt('New grid: number of squares n (1–1000)', String(s.n || 5));
    if (str === null) return;
    var n = parseNum(str);
    if (n === null || n !== Math.floor(n) || n < 1 || n > 1000) { this.say('New grid: n must be an integer 1..1000', 'bad'); return; }
    this.ensureBuilder();
    this.origin = null;
    s.selection = new Set();
    this.setSqs(root.SQ.model.newGrid(n), true);
    this.app.view.fit();
  };

  Editor.prototype.add = function () {
    this.ensureBuilder();
    var out = root.SQ.model.addSquare(this.app.state.sqs);
    this.app.state.selection = new Set([out.length - 1]);
    this.primary = out.length - 1;
    this.setSqs(out, true);
    this.app.view.fit();
  };

  // remove / nudge are ignored during a drag: the drag's frames rebuild from the pre-drag
  // layout and would resurrect deleted squares or orphan the history state.
  Editor.prototype.remove = function () {
    var s = this.app.state, ids = sorted(s.selection);
    if (!ids.length || this.drag) return;
    this.ensureBuilder();
    s.selection = new Set();
    this.setSqs(root.SQ.model.deleteSel(s.sqs, ids), true);
  };

  Editor.prototype.nudge = function (ux, uy, big) {
    var s = this.app.state, ids = sorted(s.selection);
    if (!ids.length || this.drag) return;
    var step = (this.gridStep() || 0.01) * (big ? 10 : 1);
    this.ensureBuilder();
    this.setSqs(root.SQ.model.moveSel(s.sqs, ids, ux * step, uy * step), true);
  };

  Editor.prototype.undoRedo = function (redo) {
    var s = this.app.state;
    if (s.source !== 'builder' || this.drag) return;
    var r = redo ? this.history.redo() : this.history.undo();
    if (!r) return;
    s.selection = new Set(sorted(s.selection).filter(function (i) { return i < r.length; }));
    this.setSqs(r, false);
  };

  // Square tab field: one square -> absolute value; a group -> centroid move / relative rotation.
  Editor.prototype.applyField = function (field, input) {
    var v = parseNum(input.value), s = this.app.state, ids = sorted(s.selection), M = root.SQ.model;
    if (v === null) { input.classList.add('invalid'); return; }
    input.classList.remove('invalid');
    if (!ids.length) return;
    this.ensureBuilder();
    var out;
    if (ids.length === 1) out = M.setField(s.sqs, ids, field, v);
    else {
      var c = M.centroid(s.sqs, ids);
      if (field === 'x') out = M.moveSel(s.sqs, ids, v - c.x, 0);
      else if (field === 'y') out = M.moveSel(s.sqs, ids, 0, v - c.y);
      else out = M.rotateSel(s.sqs, ids, v * Math.PI / 180, c.x, c.y);
    }
    this.setSqs(out, true);
    this.updateSquareTab(true);
  };

  // ---- server actions ----

  Editor.prototype.rowsOrSay = function () {
    var s = this.app.state;
    if (!s.sqs.length) { this.say('nothing to check: the layout is empty', 'bad'); return null; }
    try { return root.SQ.model.toRows(s.sqs); } catch (e) { this.say(e.message, 'bad'); return null; }
  };

  Editor.prototype.checkExact = function () {
    var self = this, rows = this.rowsOrSay(), seq;
    if (!rows) return;
    this.say('exact check…'); seq = this.editSeq;
    this.app.post('/api/check', { n: rows.length, squares: rows }).then(function (v) {
      if (seq !== self.editSeq) return;          // layout changed meanwhile: result is stale
      if (v.ok) self.say('exact: feasible · L = ' + v.L.toFixed(10) + (v.certified ? ' · certified' : ''), 'good');
      else self.say('exact: ' + v.reason, 'bad');
    }).catch(function (e) { if (seq === self.editSeq) self.say('check failed: ' + e.message, 'bad'); });
  };

  Editor.prototype.saveRecord = function () {
    var self = this, app = this.app, rows, seq;
    if (this.saving) return;
    rows = this.rowsOrSay();
    if (!rows) return;
    this.saving = true;                      // disables the button (update) until the reply
    this.say('saving…'); seq = this.editSeq;
    app.post('/api/record', { n: rows.length, squares: rows, source: sourceLabel(this.origin) }).then(function (r) {
      self.saving = false;
      if (r.saved) {
        if (seq === self.editSeq) {             // no edits since the request: the shown layout is saved
          app.state.dirty = false;
          if (app.state.source === 'builder') self.dirty = false;
        }
        self.say('Saved as record (L=' + r.verdict.L.toFixed(10) + ')', 'good');
        app.refreshRecords();
      } else self.say('Not saved: ' + r.reason, 'bad');
    }).catch(function (e) { self.saving = false; self.say('save failed: ' + e.message, 'bad'); });
  };

  // ---- per-render UI (Square tab, Save button); cheap, no table rebuilds ----

  Editor.prototype.bestL = function (n) {
    var d = this.app.recordsData;
    var rec = d && d.records.filter(function (r) { return r.n === n; })[0];
    return rec && rec.best ? rec.best.L : null;
  };

  Editor.prototype.update = function (an) {
    var s = this.app.state;
    $('save-record').disabled = this.saving || !canSave(an, s.sqs.length, this.bestL(s.sqs.length));
    this.updateSquareTab(false);
  };

  // force: also overwrite the focused input (after applying it).
  Editor.prototype.updateSquareTab = function (force) {
    var s = this.app.state, ids = sorted(s.selection), M = root.SQ.model;
    var key = ids.length > 1 ? 'g' + ids.join(',') : ids.length ? 's' + ids[0] : '';
    var fresh = key !== this.tabKey;
    this.tabKey = key;
    $('sq-fields').hidden = !ids.length;
    if (!ids.length) { $('sq-info').textContent = 'No selection. Click a square; shift-click toggles; drag on empty space to box-select.'; return; }
    var vals;
    if (ids.length === 1) {
      var q = s.sqs[ids[0]];
      $('sq-info').textContent = 'square ' + ids[0];
      $('sq-deg-label').textContent = 'θ°';
      vals = { x: q.xs !== null ? q.xs : String(q.x), y: q.ys !== null ? q.ys : String(q.y),
               deg: M.displayDeg(q.a).toFixed(6) };
    } else {
      var c = M.centroid(s.sqs, ids);
      $('sq-info').textContent = ids.length + ' squares · centroid';
      $('sq-deg-label').textContent = 'rotate by θ°';
      vals = { x: String(c.x), y: String(c.y), deg: '0' };
    }
    [['x', 'sq-x'], ['y', 'sq-y'], ['deg', 'sq-deg']].forEach(function (f) {
      var inp = $(f[1]);
      if (fresh) inp.classList.remove('invalid');
      else if (!force && (inp === document.activeElement || inp.classList.contains('invalid'))) return;
      inp.value = vals[f[0]];
    });
  };

  // ---- mouse ----

  Editor.prototype.pos = function (e) {
    var r = this.app.view.canvas.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  };

  Editor.prototype.onHandle = function (p) {
    var s = this.app.state, h = handlePos(s.sqs, sorted(s.selection));
    if (!h) return false;
    var hp = this.app.view.worldToScreen(h[0], h[1]);
    return Math.hypot(p[0] - hp[0], p[1] - hp[1]) <= HANDLE_PX + 3;
  };

  Editor.prototype.onDown = function (e) {
    var app = this.app, s = app.state, view = app.view, p = this.pos(e);
    if (this.drag) return;
    if (e.button === 1 || (e.button === 0 && this.space)) {
      e.preventDefault();
      this.drag = { kind: 'pan', last: p };
      return;
    }
    if (e.button !== 0) return;
    e.preventDefault();
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();  // commits a typed field
    var w = view.screenToWorld(p[0], p[1]), ids = sorted(s.selection);
    if (this.onHandle(p)) {
      var c = root.SQ.model.centroid(s.sqs, ids);
      this.drag = { kind: 'rotate', start: p, moved: false, c: c,
                    primary: s.selection.has(this.primary) ? this.primary : ids[0],
                    ang0: Math.atan2(w[1] - c.y, w[0] - c.x) };
      return;
    }
    var i = hitTest(s.sqs, w[0], w[1]);
    if (i >= 0) {
      if (e.shiftKey) {
        var sel = new Set(s.selection);
        if (sel.has(i)) sel.delete(i); else { sel.add(i); this.primary = i; }
        this.select(sel);
        return;
      }
      var wasSelected = s.selection.has(i);
      this.primary = i;
      this.drag = { kind: 'move', start: p, w0: w, moved: false, grabbed: i, wasSelected: wasSelected };
      if (!wasSelected) this.select(new Set([i]));
      return;
    }
    this.drag = { kind: 'box', start: p, moved: false, add: e.shiftKey };
  };

  Editor.prototype.onMove = function (e) {
    var d = this.drag, p = this.pos(e), self = this;
    if (!d) { this.hover(p); return; }
    if (d.kind === 'pan') { this.app.view.panBy(p[0] - d.last[0], p[1] - d.last[1]); d.last = p; return; }
    if (!d.moved) {
      if (Math.hypot(p[0] - d.start[0], p[1] - d.start[1]) < DRAG_PX) return;
      d.moved = true;
      if (d.kind !== 'box') {
        this.ensureBuilder();
        d.sqs0 = this.app.state.sqs;           // pre-drag layout = current history top
        d.ids = sorted(this.app.state.selection);
      }
    }
    d.pending = p;
    if (!this.raf) this.raf = requestAnimationFrame(function () { self.raf = 0; self.frame(); });
  };

  // One drag frame (coalesced to animation frames): recompute from the pre-drag layout.
  Editor.prototype.frame = function () {
    var d = this.drag, app = this.app, view = app.view, M = root.SQ.model;
    if (!d || !d.pending) return;
    var p = d.pending, w = view.screenToWorld(p[0], p[1]);
    d.pending = null;
    if (d.kind === 'box') {
      view.box = [d.start[0], d.start[1], p[0], p[1]];
      view.draw();
      return;
    }
    var out;
    if (d.kind === 'move') {
      var m = moveDelta(d.sqs0[d.grabbed], w[0] - d.w0[0], w[1] - d.w0[1], this.gridStep());
      d.changed = m.dx !== 0 || m.dy !== 0;
      out = d.changed ? M.moveSel(d.sqs0, d.ids, m.dx, m.dy) : d.sqs0;
    } else {
      var raw = Math.atan2(w[1] - d.c.y, w[0] - d.c.x) - d.ang0;
      raw = Math.atan2(Math.sin(raw), Math.cos(raw));      // keep in (-pi, pi]
      var dA = rotateDelta(d.sqs0[d.primary].a, raw, this.angleStep());
      d.changed = dA !== 0;
      out = d.changed ? M.rotateSel(d.sqs0, d.ids, dA, d.c.x, d.c.y) : d.sqs0;
    }
    if (out !== app.state.sqs) this.setSqs(out, false);
  };

  Editor.prototype.onUp = function (e) {
    var d = this.drag, app = this.app, s = app.state, view = app.view;
    if (!d) return;
    if (d.kind !== 'pan' && e.button !== 0) return;
    if (d.kind === 'pan' && e.button !== 1 && e.button !== 0) return;
    if (this.raf) { cancelAnimationFrame(this.raf); this.raf = 0; }
    if (d.moved) this.frame();
    this.drag = null;
    if (d.kind === 'move' || d.kind === 'rotate') {
      if (!d.moved) {
        if (d.kind === 'move' && d.wasSelected && s.selection.size > 1) this.select(new Set([d.grabbed]));
      } else if (d.changed) this.history.push(s.sqs);   // one history state per drag
      else if (s.sqs !== d.sqs0) this.setSqs(d.sqs0, false);
    } else if (d.kind === 'box') {
      view.box = null;
      if (!d.moved) { if (!d.add) this.select(new Set()); else view.draw(); return; }
      var a = view.screenToWorld(d.start[0], d.start[1]), p = this.pos(e), b = view.screenToWorld(p[0], p[1]);
      var sel = d.add ? new Set(s.selection) : new Set();
      inBox(s.sqs, a[0], a[1], b[0], b[1]).forEach(function (i) { sel.add(i); });
      this.select(sel);
    }
  };

  Editor.prototype.hover = function (p) {
    var app = this.app, cv = app.view.canvas, w;
    if (this.space) { cv.style.cursor = 'grab'; return; }
    if (this.onHandle(p)) { cv.style.cursor = 'alias'; return; }
    w = app.view.screenToWorld(p[0], p[1]);
    cv.style.cursor = hitTest(app.state.sqs, w[0], w[1]) >= 0 ? 'move' : 'default';
  };

  // ---- keyboard ----

  function typing(t) {
    var tag = t && t.tagName;
    return tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA' || (t && t.isContentEditable);
  }

  Editor.prototype.onKey = function (e) {
    if (typing(e.target)) return;            // Enter in a field applies it via its change event
    var k = e.key, ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && (k === 'z' || k === 'Z')) { e.preventDefault(); this.undoRedo(e.shiftKey); return; }
    if (ctrl && (k === 'y' || k === 'Y')) { e.preventDefault(); this.undoRedo(true); return; }
    if (ctrl || e.altKey) return;
    var arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
    if (k === ' ') { e.preventDefault(); this.space = true; this.app.view.canvas.style.cursor = 'grab'; }
    else if (k === 'Delete' || k === 'Backspace') { e.preventDefault(); this.remove(); }
    else if (arrows[k]) { e.preventDefault(); this.nudge(arrows[k][0], arrows[k][1], e.shiftKey); }
    else if (k === 'Escape' && !this.drag) this.select(new Set());
  };

  // ---- wiring ----

  Editor.prototype.bind = function () {
    var self = this, cv = this.app.view.canvas;
    cv.addEventListener('mousedown', function (e) { self.onDown(e); });
    window.addEventListener('mousemove', function (e) { self.onMove(e); });
    window.addEventListener('mouseup', function (e) { self.onUp(e); });
    document.addEventListener('keydown', function (e) { self.onKey(e); });
    document.addEventListener('keyup', function (e) {
      if (e.key !== ' ') return;
      self.space = false;
      if (!typing(e.target)) e.preventDefault();   // keep a focused button from being clicked
    });
    window.addEventListener('blur', function () { self.space = false; });
    var click = function (id, fn) { $(id).addEventListener('click', function () { fn.call(self); }); };
    click('new-grid', this.newGrid); click('add-sq', this.add); click('del-sq', this.remove);
    click('undo', function () { this.undoRedo(false); }); click('redo', function () { this.undoRedo(true); });
    click('fit', function () { this.app.view.fit(); });
    click('check-exact', this.checkExact); click('save-record', this.saveRecord);
    ['snap-grid', 'snap-angle'].forEach(function (id) {
      $(id).addEventListener('input', function () {
        $(id).classList.toggle('invalid', !(parseNum($(id).value) > 0));
      });
    });
    [['x', 'sq-x'], ['y', 'sq-y'], ['deg', 'sq-deg']].forEach(function (f) {
      $(f[1]).addEventListener('change', function () { self.applyField(f[0], $(f[1])); });
    });
  };

  root.SQ.Editor = Editor;
})(typeof window !== 'undefined' ? window : globalThis);
