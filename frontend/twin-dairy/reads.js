/* The new 3D dairy: the one door to the records. Classic script, sets window.DAIRY.reads.

     DAIRY.reads.get('dairy', { as_of: '2026-11-01T12:00' })  ->  a promise of the answer's "data"

   It asks GET /api/<name>?as_of=...&run=... (or db=...) and nothing else: this file never writes.
   Defaults for run, db and as_of come from the page's own address (?run=demo-A&as_of=2026-11-03T15:00);
   what the caller passes wins. A value of null or '' leaves a parameter out. The server answers with an
   envelope { as_of, cursor, data, run }; get() gives its data, envelope() the whole answer.
   Every request is counted (reads.count, reads.log) so that a page can show it reads once per step and
   never per frame. A refusal (for example a time past the run's cursor) is thrown as an Error whose text
   says which read, the status and the server's own words. */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {});
  var q = new URLSearchParams(window.location.search);
  var defaults = {};
  ['run', 'db', 'as_of'].forEach(function (k) { var v = q.get(k); if (v) defaults[k] = v; });

  var reads = { base: '/api/', defaults: defaults, count: 0, log: [] };

  function address(name, params) {
    if (!/^[a-z][a-z0-9-]*$/.test(String(name))) throw new Error('reads: not a read name: ' + name);
    var all = Object.assign({}, reads.defaults, params || {}), parts = [];
    Object.keys(all).sort().forEach(function (k) { var v = all[k]; if (v != null && v !== '') parts.push(encodeURIComponent(k) + '=' + encodeURIComponent(v).replace(/%3A/g, ':')); });
    return reads.base + name + (parts.length ? '?' + parts.join('&') : '');
  }

  function envelope(name, params) {
    var url;
    try { url = address(name, params); } catch (e) { return Promise.reject(e); }
    reads.count += 1; reads.log.push(url);
    return fetch(url, { method: 'GET', headers: { Accept: 'application/json' } }).then(function (res) {
      return res.text().then(function (text) {
        var body = null;
        try { body = JSON.parse(text); } catch (e) { /* not JSON: reported below */ }
        if (!res.ok) throw new Error('Read "' + name + '" was refused (' + res.status + '): ' + ((body && body.error) || text.slice(0, 200) || res.statusText) + ' [' + url + ']');
        if (!body || typeof body !== 'object' || !('data' in body)) throw new Error('Read "' + name + '" gave no data [' + url + ']');
        return body;
      });
    }, function (e) { throw new Error('Read "' + name + '" could not reach the server: ' + (e && e.message || e) + ' [' + url + ']'); });
  }

  reads.address = address;
  reads.envelope = envelope;
  reads.get = function (name, params) { return envelope(name, params).then(function (b) { return b.data; }); };
  D.reads = reads;
})();
