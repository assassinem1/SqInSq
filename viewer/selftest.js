// index.html?selftest — run SQ.geom against the shared fixtures and show PASS/FAIL.
(function () {
  function toSqs(rows) { return SQ.model.fromRows(rows); }
  fetch('fixtures/geometry_cases.json').then(function (r) { return r.json(); }).then(function (fx) {
    var results = [];
    fx.pairs.forEach(function (c) {
      var got = SQ.geom.satFloat(toSqs([c.a])[0], toSqs([c.b])[0]);
      results.push([c.name, got === c.expect, 'expected ' + c.expect + ', got ' + got]);
    });
    fx.layouts.forEach(function (c) {
      var sqs = toSqs(c.squares), rep = SQ.geom.classify(sqs), L = SQ.geom.sideLength(sqs);
      var okL = Math.abs(L - c.L) < 1e-9;
      var okO = JSON.stringify(rep.overlapping) === JSON.stringify(c.overlapping);
      var okU = rep.undecided.length === c.undecided_count;
      results.push([c.name, okL && okO && okU,
        'L ' + L + ' vs ' + c.L + '; overlapping ' + JSON.stringify(rep.overlapping) +
        ' vs ' + JSON.stringify(c.overlapping) + '; undecided ' + rep.undecided.length +
        ' vs ' + c.undecided_count]);
    });
    show(results);
  }).catch(function (e) { show([['load fixtures', false, String(e)]]); });

  function show(results) {
    var pass = results.filter(function (r) { return r[1]; }).length;
    var html = '<h1>Selftest: ' + pass + '/' + results.length +
      (pass === results.length ? ' PASS' : ' FAIL') + '</h1><ul>';
    results.forEach(function (r) {
      html += '<li style="color:' + (r[1] ? '#1e8449' : '#c0392b') + '">' + (r[1] ? 'PASS' : 'FAIL') +
        ' ' + r[0] + (r[1] ? '' : ' — ' + r[2]) + '</li>';
    });
    document.body.innerHTML = html + '</ul>';
    document.title = pass === results.length ? 'selftest PASS' : 'selftest FAIL';
  }
})();
