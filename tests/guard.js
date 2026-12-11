/* In-image guard for the hide declarations.
 *
 * Runs IN THE PAGE THAT IS MEASURED, in the same pass as the measurement, so a
 * declaration that does not match the real DOM fails in the pixels being read
 * rather than in a separate report nobody consults.
 *
 * On any mismatch it paints a full-width saturated magenta bar across the top of
 * the viewport and sets the title. Magenta is a colour this page never otherwise
 * produces, so its ABSENCE is conclusive: sweep.py refuses to measure when it is
 * present, and its absence means every declaration matched.
 *
 * A page with no declarations at all is itself a failure - silence must not be the
 * passing state.
 */
(function () {
  var MAGENTA = '#ff00ff';
  var BAR_ID = 'guard-marker';

  function declarations() {
    var el = document.getElementById('guard-decls');
    if (!el) return null;
    try { return JSON.parse(el.textContent); } catch (e) { return null; }
  }

  function paint(msg) {
    var old = document.getElementById(BAR_ID);
    if (old) old.remove();
    var bar = document.createElement('div');
    bar.id = BAR_ID;
    bar.style.cssText = 'position:fixed;left:0;top:0;right:0;height:64px;' +
      'background:' + MAGENTA + ';color:#000;font:700 13px/64px monospace;' +
      'z-index:2147483647;text-align:center;pointer-events:none;white-space:nowrap;' +
      'overflow:hidden';
    bar.textContent = 'GUARD FAIL ' + msg;
    (document.body || document.documentElement).appendChild(bar);
    document.title = 'GUARD-FAIL ' + msg;
  }

  function run() {
    var d = declarations();
    if (!d) { paint('no-declarations'); return; }
    var bad = [];
    for (var i = 0; i < d.length; i++) {
      var x = d[i];
      var n = document.querySelectorAll(x.hide).length;
      if (n !== x.expect) bad.push(x.label + ' ' + x.hide + ' got ' + n + ' want ' + x.expect);
    }
    if (bad.length) paint(bad.join(' | '));
  }

  function ready() {
    run();
    setTimeout(run, 1200);
    setTimeout(run, 2400);
  }
  if (document.readyState === 'complete') ready(); else addEventListener('load', ready);
})();
