// Natural Earth 1:50m (world-atlas) → šalių kontūrai Mercator projekcijoje, apkirpti kadru
const topo = require('world-atlas/countries-50m.json');
const { feature } = require('topojson-client');
const fs = require('fs');
const [LON0, LON1, LAT0, LAT1, W] = [1.9, 29.9, 51.7, 66.3, 1000];
const my = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) * 180 / Math.PI;
const k = W / (LON1 - LON0);
const H = Math.round(k * (my(LAT1) - my(LAT0)));
const px = ([lon, lat]) => [((lon < -30 ? lon + 360 : lon) - LON0) * k, (my(LAT1) - my(Math.max(-80, Math.min(84, lat)))) * k];
const M = 12; // paraštė už kadro
function clipRing(pts, x0, y0, x1, y1) {
  const edges = [
    [p => p[0] >= x0, (a, b) => [x0, a[1] + ((x0 - a[0]) / (b[0] - a[0])) * (b[1] - a[1])]],
    [p => p[0] <= x1, (a, b) => [x1, a[1] + ((x1 - a[0]) / (b[0] - a[0])) * (b[1] - a[1])]],
    [p => p[1] >= y0, (a, b) => [a[0] + ((y0 - a[1]) / (b[1] - a[1])) * (b[0] - a[0]), y0]],
    [p => p[1] <= y1, (a, b) => [a[0] + ((y1 - a[1]) / (b[1] - a[1])) * (b[0] - a[0]), y1]],
  ];
  let out = pts;
  for (const [inside, inter] of edges) {
    const inp = out; out = [];
    for (let i = 0; i < inp.length; i++) {
      const a = inp[i], b = inp[(i + 1) % inp.length];
      const ia = inside(a), ib = inside(b);
      if (ia && ib) out.push(b);
      else if (ia && !ib) out.push(inter(a, b));
      else if (!ia && ib) { out.push(inter(a, b)); out.push(b); }
    }
    if (!out.length) break;
  }
  return out;
}
const fc = feature(topo, topo.objects.countries);
const out = { W, H, k, LON0, LON1, LAT0, LAT1, countries: {} };
for (const f of fc.features) {
  const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
  let d = '', n = 0;
  for (const poly of polys) {
    for (const ring of poly) {
      let pts = ring.map(px);
      if (pts.length > 1 && pts[0][0] === pts[pts.length - 1][0] && pts[0][1] === pts[pts.length - 1][1]) pts = pts.slice(0, -1);
      pts = clipRing(pts, -M, -M, W + M, H + M);
      if (pts.length < 3) continue;
      const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
      if (Math.max(...xs) - Math.min(...xs) < 2.0 && Math.max(...ys) - Math.min(...ys) < 2.0) continue;   // labai mažos salos
      const keep = [pts[0]];
      for (const p of pts.slice(1)) {
        const q = keep[keep.length - 1];
        if (Math.hypot(p[0] - q[0], p[1] - q[1]) >= 0.6) keep.push(p);
      }
      if (keep.length < 3) continue;
      d += 'M' + keep.map(p => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L') + 'Z';
      n += keep.length;
    }
  }
  if (d) out.countries[f.properties.name] = { d, n };
}
fs.writeFileSync('kontūrai.json', JSON.stringify(out));
console.log('kadras', W, 'x', H, 'k', k.toFixed(3));
let tot = 0;
for (const [name, c] of Object.entries(out.countries)) { tot += c.d.length; console.log(name.padEnd(22), c.n, 'tšk.', (c.d.length / 1024).toFixed(1), 'kB'); }
console.log('iš viso', (tot / 1024).toFixed(0), 'kB');
