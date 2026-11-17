// Page controller: sources, status line, Records tab, polling. Builder editing lives in editor.js
// (app.editor), which works on app.state and calls back app.render / syncSelects / post.
(function () {
  var POLL_MS = 2000, BUILDER_MAX_N = 1000;

  // All mutable page state lives here; app.editor (editor.js) edits app.state.
  var app = window.app = {
    state: { source: null, n: null, sqs: [], selection: new Set(), dirty: false, issue: null },
    server: { counter: -1, author: '', authorSlug: null, mpmath: false, files: [], noAuthorPending: 0 },
    recordsData: null,          // last /api/records response
    local: {},                  // local CSV: n -> [[x, y, angle], ...] (strings)
    localName: null,
    seenMtime: {},              // file name -> mtime the user last looked at
    loadedMtime: null,          // mtime of the file currently shown
    expanded: new Set(),        // n's whose per-author rows are open in Records
    loadToken: 0,
    view: null,
    editor: null
  };
  // app.dirty: true after any builder edit since the last load or save (alias of state.dirty).
  Object.defineProperty(app, 'dirty', { get: function () { return app.state.dirty; },
                                        set: function (v) { app.state.dirty = !!v; } });

  var $ = function (id) { return document.getElementById(id); };

  function el(tag, props, children) {
    var e = document.createElement(tag);
    Object.keys(props || {}).forEach(function (k) {
      if (k === 'text') e.textContent = props[k];
      else if (k === 'class') e.className = props[k];
      else if (k.indexOf('on') === 0) e.addEventListener(k.slice(2), props[k]);
      else e.setAttribute(k, props[k]);
    });
    (children || []).forEach(function (c) { e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }

  function api(path, opts) {
    return fetch(path, opts).then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
        return j;
      });
    });
  }

  function post(path, body) {
    return api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                       body: JSON.stringify(body) });
  }
  app.post = post;

  // ---------- sources ----------
  function fileByName(name) {
    return app.server.files.filter(function (f) { return f.name === name; })[0] || null;
  }

  function recordNs() {
    return app.recordsData ? app.recordsData.records.map(function (r) { return r.n; }) : [];
  }

  function nsForSource(src) {
    if (src.indexOf('file:') === 0) { var f = fileByName(src.slice(5)); return f ? f.ns.slice() : []; }
    if (src === 'best' || src.indexOf('best:') === 0) return recordNs();
    if (src === 'builder') { var a = []; for (var i = 1; i <= BUILDER_MAX_N; i++) a.push(i); return a; }
    if (src.indexOf('local:') === 0) return Object.keys(app.local).map(Number).sort(function (a, b) { return a - b; });
    return [];
  }

  function isNew(f) {
    return app.seenMtime[f.name] === undefined || f.mtime > app.seenMtime[f.name];
  }

  function ingestTitle(f) {
    var lines = [];
    Object.keys(f.ingest || {}).forEach(function (n) { lines.push('n=' + n + ': ' + f.ingest[n]); });
    Object.keys(f.issues || {}).forEach(function (n) { lines.push('n=' + n + ': ' + f.issues[n]); });
    if (f.file_error) lines.push(f.file_error);
    return lines.join('\n');
  }

  function renderSourceSelect() {
    var sel = $('source'), cur = app.state.source, opts = [];
    var files = app.server.files.slice().sort(function (a, b) { return b.mtime - a.mtime; });
    files.forEach(function (f) {
      opts.push({ value: 'file:' + f.name, label: f.name + (isNew(f) ? ' ● new' : ''), title: ingestTitle(f) });
    });
    opts.push({ value: 'best', label: 'best (team)' });
    opts.push({ value: 'builder', label: 'builder' });
    if (cur && cur.indexOf('best:') === 0) opts.push({ value: cur, label: cur });
    if (cur && cur.indexOf('local:') === 0) opts.push({ value: cur, label: cur });
    var key = JSON.stringify(opts);
    if (key !== sel._key) {   // rebuilding closes an open dropdown, so only do it on change
      sel._key = key;
      sel.textContent = '';
      opts.forEach(function (o) {
        sel.appendChild(el('option', { value: o.value, text: o.label, title: o.title || '' }));
      });
    }
    if (cur && sel.value !== cur) sel.value = cur;
  }

  function renderNSelect() {
    var sel = $('n'), ns = nsForSource(app.state.source || 'best');
    var key = ns.join(',');
    if (key !== sel._key) {
      sel._key = key;
      sel.textContent = '';
      ns.forEach(function (n) { sel.appendChild(el('option', { value: String(n), text: String(n) })); });
    }
    if (app.state.n !== null && sel.value !== String(app.state.n)) sel.value = String(app.state.n);
  }

  // ---------- loading ----------
  function setLayout(sqs, issue, dirty) {
    var s = app.state;
    s.sqs = sqs; s.issue = issue || null; s.selection = new Set(); s.dirty = !!dirty;
    app.editor.touch();
    app.render();
    app.view.fit();
  }

  // Load (source, n) into app.state; n null = keep current if listed, else first listed.
  app.load = function (source, n) {
    var s = app.state, ns = nsForSource(source);
    // builder with no n asked for: keep its working layout (n = its square count)
    if (source === 'builder' && (n === null || n === undefined) && app.editor.sqs) n = app.editor.sqs.length;
    if (n === null || n === undefined) n = ns.indexOf(s.n) >= 0 ? s.n : (ns.length ? ns[0] : null);
    s.source = source; s.n = n;
    var token = ++app.loadToken;
    $('banner').hidden = true;
    renderSourceSelect(); renderNSelect();
    var done = function (sqs, issue) { if (token === app.loadToken) setLayout(sqs, issue); };
    var fail = function (e) { if (token === app.loadToken) setLayout([], 'load failed: ' + e.message); };
    app.loadedMtime = null;
    if (n === null) return done([], 'no puzzles in this source');
    if (source.indexOf('file:') === 0) {
      var name = source.slice(5), f = fileByName(name);
      if (f) { app.seenMtime[name] = f.mtime; app.loadedMtime = f.mtime; renderSourceSelect(); }
      api('/api/file?name=' + encodeURIComponent(name) + '&n=' + n).then(function (r) {
        done(r.squares ? SQ.model.fromRows(r.squares) : [], r.issue);
      }).catch(fail);
    } else if (source === 'best' || source.indexOf('best:') === 0) {
      var slug = source.indexOf('best:') === 0 ? source.slice(5) : null;
      api('/api/record?n=' + n + (slug ? '&author=' + encodeURIComponent(slug) : '')).then(function (r) {
        done(SQ.model.fromRows(r.squares), null);
      }).catch(fail);
    } else if (source === 'builder') {
      var bsqs = app.editor.builderLayout(n);
      setLayout(bsqs, null, app.editor.dirty);
    } else if (source.indexOf('local:') === 0) {
      done(SQ.model.fromRows(app.local[n] || []), null);
    }
  };

  // ---------- client CSV (read-only local source) ----------
  function parseCsv(text) {
    var lines = text.replace(/^﻿/, '').split(/\r?\n/).filter(function (l) { return l.trim() !== ''; });
    if (!lines.length) throw new Error('empty file');
    var head = lines[0].split(',').map(function (h) { return h.trim(); });
    var col = {};
    ['n', 'square_id', 'x', 'y', 'angle'].forEach(function (k) {
      col[k] = head.indexOf(k);
      if (col[k] < 0) throw new Error('missing column ' + k);
    });
    var by = {};
    lines.slice(1).forEach(function (l) {
      var c = l.split(',').map(function (v) { return v.trim(); }), n = parseInt(c[col.n], 10);
      if (!(n >= 1)) return;
      (by[n] = by[n] || []).push([Number(c[col.square_id]), c[col.x], c[col.y], c[col.angle]]);
    });
    var out = {};
    Object.keys(by).forEach(function (n) {
      out[n] = by[n].sort(function (a, b) { return a[0] - b[0]; }).map(function (r) { return r.slice(1); });
    });
    return out;
  }

  // ---------- status line ----------
  function pairText(p) { return '(' + p[0] + ',' + p[1] + ')'; }

  app.analyze = function () {
    var sqs = app.state.sqs;
    if (!sqs.length) return null;
    var rep = SQ.geom.classify(sqs), L = SQ.geom.sideLength(sqs);
    return { rep: rep, L: L, score: Math.max(0, L / Math.sqrt(sqs.length) - 1) };
  };

  function renderStatus(an) {
    var box = $('status'), s = app.state;
    box.textContent = '';
    var add = function (text, cls) { box.appendChild(el('span', { text: text, 'class': cls || '' })); };
    var sep = function () { add(' · '); };
    if (!an) add('L = —');
    else {
      add('L = ' + an.L.toFixed(5)); sep();
      add('score ' + an.score.toFixed(5)); sep();
      var ov = an.rep.overlapping;
      if (!ov.length) add('✓ no overlap', 'good');
      else {
        var shown = ov.slice(0, 10).map(pairText).join(' ');
        add('✗ ' + ov.length + ' overlapping ' + shown + (ov.length > 10 ? ' and ' + (ov.length - 10) + ' more' : ''), 'bad');
      }
      if (an.rep.undecided.length) { sep(); add('⚠ ' + an.rep.undecided.length + ' near-contact', 'warn'); }
    }
    if (s.issue) { sep(); add(s.issue, 'bad'); }
    var rec = app.recordsData && app.recordsData.records.filter(function (r) { return r.n === s.n; })[0];
    if (rec && rec.best) {
      var b = rec.best;
      sep(); add('best for n=' + s.n + ': ' + b.L.toFixed(5) + ' (' + b.author + ', ' + b.saved_at.slice(0, 10) + ', ' + b.source + ')');
    }
    sep(); add('exact check: ' + (app.server.mpmath ? 'on' : 'off'));
    var msg = app.editor && app.editor.message;
    if (msg) { sep(); add(msg.text, msg.cls); }
    if (!app.server.authorSlug) {
      sep();
      var pending = app.server.noAuthorPending;   // results improvements held back (no author)
      if (pending) add(pending + ' improvement' + (pending === 1 ? '' : 's') + ' not saved — ', 'warn');
      box.appendChild(el('a', { 'class': 'set-author', text: 'Set author name', onclick: setAuthor }));
    }
  }

  function setAuthor() {
    var name = prompt('Author name (used for your record files):', app.server.author || '');
    if (name === null) return;
    post('/api/author', { name: name }).then(poll).catch(function (e) { alert(e.message); });
  }

  // ---------- records tab ----------
  function fmtDate(s) { return s ? s.slice(0, 10) : ''; }

  function renderRecords() {
    var box = $('tab-records'), data = app.recordsData;
    box.textContent = '';
    if (!data) { box.appendChild(el('div', { 'class': 'hint', text: 'Loading…' })); return; }
    if (!data.records.length) box.appendChild(el('div', { 'class': 'hint', text: 'No records yet.' }));
    var heads = [['', ''], ['n', ''], ['best L', ''], ['score', ''], ['holder', 'l'], ['date', 'l'], ['source', 'l'], ['your L', '']];
    var thead = el('tr', {}, heads.map(function (h) { return el('th', { text: h[0], 'class': h[1] }); }));
    var tbody = el('tbody');
    data.records.forEach(function (r) {
      var open = app.expanded.has(r.n), b = r.best;
      var mine = r.authors.filter(function (a) { return a.slug === data.author_slug; })[0];
      var toggle = el('td', { 'class': 'toggle', text: open ? '▾' : '▸', onclick: function (ev) {
        ev.stopPropagation();
        if (app.expanded.has(r.n)) app.expanded.delete(r.n); else app.expanded.add(r.n);
        renderRecords();
      } });
      var tr = el('tr', { 'class': 'rec', onclick: function () { app.load('best', r.n); } }, [
        toggle, el('td', { text: String(r.n) }),
        el('td', { text: b ? b.L.toFixed(6) : '—' }), el('td', { text: b ? b.score.toFixed(5) : '—' }),
        el('td', { 'class': 'l', text: b ? b.author : '' }), el('td', { 'class': 'l', text: b ? fmtDate(b.saved_at) : '' }),
        el('td', { 'class': 'l', text: b ? b.source : '' }),
        el('td', { text: mine ? (mine.valid ? mine.L.toFixed(6) : '⚠') : '', title: mine && !mine.valid ? mine.reason : '' })
      ]);
      tbody.appendChild(tr);
      if (open) r.authors.forEach(function (a) {
        tbody.appendChild(el('tr', { 'class': 'sub' }, [
          el('td'), el('td'),
          el('td', { text: a.valid ? a.L.toFixed(6) : '⚠', title: a.valid ? '' : a.reason }),
          el('td', { text: a.valid ? a.score.toFixed(5) : '' }),
          el('td', { 'class': 'l author', text: a.author, onclick: function () { app.load('best:' + a.slug, r.n); } }),
          el('td', { 'class': 'l', text: fmtDate(a.saved_at) }), el('td', { 'class': 'l', text: a.source }), el('td')
        ]));
      });
    });
    tbody.appendChild(el('tr', { 'class': 'total' }, [
      el('td'), el('td', { text: 'Σ' }), el('td'), el('td', { text: data.total_score.toFixed(5) }),
      el('td'), el('td'), el('td'), el('td')
    ]));
    box.appendChild(el('table', {}, [el('thead', {}, [thead]), tbody]));
  }

  // ---------- render ----------
  app.render = function () {
    var an = app.analyze();
    app.view.setLayout(app.state.sqs, an && an.rep, app.state.selection);
    renderStatus(an);
    app.editor.update(an);
  };
  app.syncSelects = function () { renderSourceSelect(); renderNSelect(); };

  // ---------- polling ----------
  function refreshRecords() {
    return api('/api/records').then(function (d) { app.recordsData = d; renderRecords(); renderNSelect(); app.render(); });
  }
  app.refreshRecords = refreshRecords;

  function poll() {
    return api('/api/state').then(function (st) {
      var first = app.server.counter < 0, changed = st.counter !== app.server.counter;
      var prevSlug = app.server.authorSlug, prevPending = app.server.noAuthorPending;
      app.server = { counter: st.counter, author: st.author, authorSlug: st.author_slug,
                     mpmath: st.mpmath, files: st.files, noAuthorPending: st.no_author_pending || 0 };
      if (first) st.files.forEach(function (f) { app.seenMtime[f.name] = f.mtime; });
      var s = app.state, f = s.source && s.source.indexOf('file:') === 0 ? fileByName(s.source.slice(5)) : null;
      renderSourceSelect();
      var work = [];
      if (changed) work.push(refreshRecords());
      if (first) {
        var newest = st.files.slice().sort(function (a, b) { return b.mtime - a.mtime; })[0];
        Promise.all(work).then(function () { app.load(newest ? 'file:' + newest.name : 'best', null); })
          .catch(function (e) { $('status').textContent = 'Load failed: ' + e.message; });
        return;
      }
      if (s.source && s.source.indexOf('file:') === 0 && !f) { app.load('best', null); return; }
      if (f && app.loadedMtime !== null && f.mtime !== app.loadedMtime) {
        if (s.dirty) $('banner').hidden = false; else app.load(s.source, s.n);
      }
      if (changed || prevSlug !== st.author_slug || prevPending !== app.server.noAuthorPending) app.render();
      if (changed) {
        renderNSelect();
        // records changed: a best / best:<slug> view must follow them (n null picks the first listed n)
        var isBest = s.source === 'best' || (s.source && s.source.indexOf('best:') === 0);
        if (isBest && !s.dirty) {
          Promise.all(work).then(function () { app.load(s.source, s.n); })
            .catch(function (e) { $('status').textContent = 'Load failed: ' + e.message; });
        }
      }
    }).catch(function (e) {
      var box = $('status');
      if (box) box.textContent = 'Server unreachable: ' + (e && e.message);
    });
  }

  // Timer entry: skip a tick while the previous poll is still in flight (busy server).
  var polling = false;
  function pollTick() {
    if (polling) return;
    polling = true;
    var done = function () { polling = false; };
    poll().then(done, done);
  }

  // ---------- toolbar ----------
  function exportCsv() {
    var s = app.state;
    if (!s.sqs.length) return;
    var blob = new Blob([SQ.model.toCsv(s.sqs)], { type: 'text/csv' });
    var a = el('a', { href: URL.createObjectURL(blob), download: 'packing_n' + s.n + '.csv' });
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }

  function buildSubmission() {
    post('/api/submission', {}).then(function (r) {
      alert('Wrote ' + r.path + ' · total score ' + r.total_score.toFixed(2) + ' · records used ' +
            r.used_records + ' · grid fallback ' + Object.keys(r.fallback).length);
    }).catch(function (e) { alert('Build failed: ' + e.message); });
  }

  function showTab(name) {
    ['square', 'records'].forEach(function (t) { $('tab-' + t).hidden = t !== name; });
    Array.prototype.forEach.call(document.querySelectorAll('#tabs button'), function (b) {
      b.classList.toggle('active', b.getAttribute('data-tab') === name);
    });
  }

  function init() {
    app.view = new SQ.CanvasView($('canvas'));
    app.editor = new SQ.Editor(app);
    $('source').addEventListener('change', function () { app.load($('source').value, null); });
    $('n').addEventListener('change', function () { app.load(app.state.source, parseInt($('n').value, 10)); });
    $('export-csv').addEventListener('click', exportCsv);
    $('build-sub').addEventListener('click', buildSubmission);
    $('banner-reload').addEventListener('click', function (ev) { ev.preventDefault(); app.load(app.state.source, app.state.n); });
    $('open-csv').addEventListener('click', function () { $('csv-file').click(); });
    $('csv-file').addEventListener('change', function () {
      var file = $('csv-file').files[0];
      if (!file) return;
      file.text().then(function (text) {
        app.local = parseCsv(text); app.localName = file.name;
        app.load('local:' + file.name, null);
      }).catch(function (e) { alert('Cannot read CSV: ' + e.message); });
      $('csv-file').value = '';
    });
    Array.prototype.forEach.call(document.querySelectorAll('#tabs button'), function (b) {
      b.addEventListener('click', function () { showTab(b.getAttribute('data-tab')); });
    });
    showTab('records');
    window.addEventListener('resize', function () { app.view.resize(); });
    pollTick();
    setInterval(pollTick, POLL_MS);
  }

  if (location.search.indexOf('selftest') < 0) init();   // selftest page replaces the body; do not run the app
})();
