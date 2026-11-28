// Observatoriya: canvas drawings (3D / "4D") for the panel. Every function takes a canvas element (or id) and a height in CSS px.
function cv3(id, h) {
  const c = typeof id === 'string' ? document.getElementById(id) : id; const w = Math.max(10, c.parentElement.clientWidth); const r = Math.min(2, window.devicePixelRatio || 1) || 1;
  c.width = w * r; c.height = h * r; c.style.height = h + 'px'; const x = c.getContext('2d'); x.setTransform(r, 0, 0, r, 0, 0); x.clearRect(0, 0, w, h); return [x, w, h];
}
function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
const C = { ink: '#0B1220', muted: '#5D6B80', faint: '#97A2B2', line: '#E3E8EF', cobalt: '#2B5BFF', teal: '#0C9A6A', red: '#D9443A', amber: '#D68F00', violet: '#6E56F0' };
function torus(id, h, opts = {}) {
  const [x, w] = cv3(id, h); const r = rng(opts.seed || 5); const cx = w / 2, cy = h / 2 + 4, R = Math.min(w * .5, h) * (opts.k || .36), rr = R * .3; const t = opts.t || 0.7;
  const rotX = 1.12, rotZ = .15 + t * .1; const pts = [];
  for (let i = 0; i < (opts.n || 2600); i++) { const u = r() * Math.PI * 2, v = r() * Math.PI * 2; const breath = 1 + .07 * Math.sin(3 * u + t * 4);
    let px = (R + rr * breath * Math.cos(v)) * Math.cos(u), py = (R + rr * breath * Math.cos(v)) * Math.sin(u), pz = rr * breath * Math.sin(v) + 10 * Math.sin(2 * u + t);
    let y1 = py * Math.cos(rotX) - pz * Math.sin(rotX), z1 = py * Math.sin(rotX) + pz * Math.cos(rotX);
    let x2 = px * Math.cos(rotZ) - y1 * Math.sin(rotZ), y2 = px * Math.sin(rotZ) + y1 * Math.cos(rotZ); pts.push([x2, y2, z1, u]); }
  pts.sort((a, b) => a[2] - b[2]);
  const gl = x.createRadialGradient(cx, cy, 10, cx, cy, R * 1.6); gl.addColorStop(0, 'rgba(43,91,255,.10)'); gl.addColorStop(1, 'rgba(43,91,255,0)'); x.fillStyle = gl; x.fillRect(0, 0, w, h);
  for (const [px, py, pz, u] of pts) { const d = (pz + R) / (2 * R); x.fillStyle = `rgba(${Math.round(43 + 70 * d)},${Math.round(91 - 40 * d)},255,${.08 + d * .5})`; x.fillRect(cx + px, cy + py, 1.2 + d * 1.2, 1.2 + d * 1.2); }
  // flow lines through the core
  x.lineWidth = .6;
  for (let k = 0; k < 70; k++) { const a = r() * Math.PI * 2, b = a + Math.PI + (r() - .5) * 1.2; x.strokeStyle = `rgba(110,86,240,${.06 + r() * .16})`;
    x.beginPath(); x.moveTo(cx + Math.cos(a) * R, cy + Math.sin(a) * R * .44); x.quadraticCurveTo(cx + (r() - .5) * 24, cy + (r() - .5) * 12, cx + Math.cos(b) * R, cy + Math.sin(b) * R * .44); x.stroke(); }
  // rays out
  for (let k = 0; k < 90; k++) { const a = r() * Math.PI * 2; const l0 = R * 1.34, l1 = l0 + 10 + r() * R * .45; x.strokeStyle = `rgba(11,18,32,${.04 + r() * .1})`; x.beginPath(); x.moveTo(cx + Math.cos(a) * l0, cy + Math.sin(a) * l0 * .5); x.lineTo(cx + Math.cos(a) * l1, cy + Math.sin(a) * l1 * .5); x.stroke(); }
  (opts.nodes || []).forEach(([name, ang, col, hot]) => { const nx = cx + Math.cos(ang) * R * 1.5, ny = cy + Math.sin(ang) * R * .82;
    x.strokeStyle = col + '88'; x.lineWidth = hot ? 1.6 : .8; x.beginPath(); x.moveTo(nx, ny); x.quadraticCurveTo(cx + Math.cos(ang) * R * .5, cy + Math.sin(ang) * R * .3, cx, cy); x.stroke();
    x.beginPath(); x.arc(nx, ny, hot ? 6 : 4.5, 0, 7); x.fillStyle = col; x.fill(); if (hot) { x.beginPath(); x.arc(nx, ny, 11, 0, 7); x.strokeStyle = col + '55'; x.lineWidth = 3; x.stroke(); }
    x.font = '500 10.5px PlexMono'; x.fillStyle = C.ink2 || '#27344A'; const tw = x.measureText(name).width; x.fillText(name, nx + (Math.cos(ang) >= 0 ? 10 : -tw - 10), ny + 4); });
  if (opts.core) { x.beginPath(); x.ellipse(cx, cy, 40, 24, 0, 0, 7); x.fillStyle = 'rgba(255,255,255,.92)'; x.fill(); x.strokeStyle = C.cobalt; x.lineWidth = 1.6; x.stroke();
    x.fillStyle = C.ink; x.font = '500 15px PlexMono'; x.textAlign = 'center'; x.fillText(opts.core[0], cx, cy + 1); x.font = '9px PlexMono'; x.fillStyle = C.faint; x.fillText(opts.core[1], cx, cy + 13); x.textAlign = 'left'; }
}
function isoRoom(id, h, agents, opts = {}) {
  const hits = [];
  const [x, w] = cv3(id, h); const S = opts.scale || 34; const ox = w / 2, oy = 90;
  const iso = (a, b, z = 0) => [ox + (a - b) * S * .866, oy + (a + b) * S * .5 - z * S];
  const poly = (pts, fill, stroke) => { x.beginPath(); pts.forEach(([a, b, z], i) => { const [px, py] = iso(a, b, z); i ? x.lineTo(px, py) : x.moveTo(px, py); }); x.closePath(); if (fill) { x.fillStyle = fill; x.fill(); } if (stroke) { x.strokeStyle = stroke; x.lineWidth = 1; x.stroke(); } };
  const N = 14, M = 12;
  // floor and walls
  poly([[0, 0], [N, 0], [N, M], [0, M]], '#F7F9FC', '#D8DFE9');
  x.strokeStyle = 'rgba(43,91,255,.08)'; for (let i = 1; i < N; i++) { const [a1, b1] = iso(i, 0), [a2, b2] = iso(i, M); x.beginPath(); x.moveTo(a1, b1); x.lineTo(a2, b2); x.stroke(); }
  for (let j = 1; j < M; j++) { const [a1, b1] = iso(0, j), [a2, b2] = iso(N, j); x.beginPath(); x.moveTo(a1, b1); x.lineTo(a2, b2); x.stroke(); }
  poly([[0, 0, 0], [N, 0, 0], [N, 0, 3.2], [0, 0, 3.2]], '#E9EDF4', '#D8DFE9'); poly([[0, 0, 0], [0, M, 0], [0, M, 3.2], [0, 0, 3.2]], '#E2E7EF', '#D8DFE9');
  // wall board (shared board) on back wall
  poly([[4, 0, 1.2], [10, 0, 1.2], [10, 0, 2.9], [4, 0, 2.9]], '#0B1220');
  const pr = x.getTransform().a; x.save(); const [bx, by] = iso(4.25, 0, 2.7); x.fillStyle = '#7FA0FF'; x.font = '500 10px PlexMono'; x.setTransform(pr * .866, pr * .5, 0, pr, bx * pr, by * pr);
  (opts.board || []).forEach((t, i) => { x.fillStyle = i ? '#C9D3E6' : '#7FA0FF'; x.fillText(t, 0, 4 + i * 13); }); x.restore();
  // window on left wall
  poly([[0, 2, 1.1], [0, 5, 1.1], [0, 5, 2.8], [0, 2, 2.8]], '#DCEBFA', '#FFFFFF');
  // server rack (Texnik) in the corner
  const box = (a, b, wa, wb, hz, top, left, right) => { poly([[a, b, hz], [a + wa, b, hz], [a + wa, b + wb, hz], [a, b + wb, hz]], top); poly([[a, b + wb, 0], [a + wa, b + wb, 0], [a + wa, b + wb, hz], [a, b + wb, hz]], left); poly([[a + wa, b, 0], [a + wa, b + wb, 0], [a + wa, b + wb, hz], [a + wa, b, hz]], right); };
  box(.4, 9.6, 1, 1.4, 2.6, '#27344A', '#1A2436', '#0B1220');
  for (let k = 0; k < 5; k++) { const [px, py] = iso(1.4, 10.1, .5 + k * .42); x.fillStyle = k === 3 ? '#2B5BFF' : '#35E0A1'; x.fillRect(px - 2, py - 2, 4, 4); }
  // paper arcs between desks
  const byId = Object.fromEntries(agents.map((a) => [a.id, a]));
  (opts.flows || []).forEach(([fa, fb, col, hot]) => { const A = byId[fa], B = byId[fb]; if (!A || !B) return; const [x1, y1] = iso(A.a + .5, A.b + .5, 1.7), [x2, y2] = iso(B.a + .5, B.b + .5, 1.7);
    const mx = (x1 + x2) / 2, my = Math.min(y1, y2) - 46; x.strokeStyle = col; x.globalAlpha = hot ? .9 : .45; x.lineWidth = hot ? 1.8 : 1.1; x.setLineDash(hot ? [] : [4, 4]);
    x.beginPath(); x.moveTo(x1, y1); x.quadraticCurveTo(mx, my, x2, y2); x.stroke(); x.setLineDash([]); x.globalAlpha = 1;
    const t = .55, qx = (1 - t) ** 2 * x1 + 2 * (1 - t) * t * mx + t * t * x2, qy = (1 - t) ** 2 * y1 + 2 * (1 - t) * t * my + t * t * y2; x.fillStyle = '#fff'; x.strokeStyle = col; x.lineWidth = 1; x.fillRect(qx - 7, qy - 5, 14, 10); x.strokeRect(qx - 7, qy - 5, 14, 10); });
  // desks back to front
  [...agents].sort((p, q) => (p.a + p.b) - (q.a + q.b)).forEach((ag) => {
    const { a, b, col, st } = ag; const glow = st === 'act' ? '#2B5BFF' : st === 'alert' ? '#D68F00' : st === 'idle' ? '#97A2B2' : '#0C9A6A';
    // shadow
    poly([[a - .1, b - .1, 0], [a + 1.9, b - .1, 0], [a + 1.9, b + 1.3, 0], [a - .1, b + 1.3, 0]], 'rgba(11,18,32,.06)');
    box(a, b, 1.8, 1.1, .75, '#FFFFFF', '#E3E8EF', '#CFD7E3');
    // monitor
    poly([[a + .35, b + .15, .8], [a + 1.45, b + .15, .8], [a + 1.45, b + .15, 1.55], [a + .35, b + .15, 1.55]], '#0B1220');
    poly([[a + .42, b + .14, .87], [a + 1.38, b + .14, .87], [a + 1.38, b + .14, 1.48], [a + .42, b + .14, 1.48]], glow + (st === 'idle' ? '55' : 'CC'));
    if (st === 'act') { const [gx, gy] = iso(a + .9, b + .14, 1.2); const gr = x.createRadialGradient(gx, gy, 2, gx, gy, 46); gr.addColorStop(0, 'rgba(43,91,255,.35)'); gr.addColorStop(1, 'rgba(43,91,255,0)'); x.fillStyle = gr; x.fillRect(gx - 50, gy - 50, 100, 100); }
    // agent: capsule body + head
    const [px, py] = iso(a + .9, b + 1.55, 0); x.fillStyle = 'rgba(11,18,32,.12)'; x.beginPath(); x.ellipse(px, py, 12, 6, 0, 0, 7); x.fill();
    const [bx2, by2] = iso(a + .9, b + 1.55, .95); x.fillStyle = col; x.beginPath(); x.roundRect(bx2 - 10, by2, 20, py - by2 - 2, 9); x.fill();
    x.fillStyle = '#F1D8C2'; x.beginPath(); x.arc(bx2, by2 - 6, 8.5, 0, 7); x.fill(); x.strokeStyle = 'rgba(0,0,0,.08)'; x.stroke();
    // floating label
    const [lx, ly] = iso(a + .9, b + 1.55, 1.95); x.font = '500 11px Plex'; const tw = x.measureText(ag.name).width;
    x.fillStyle = '#fff'; x.strokeStyle = '#D8DFE9'; x.beginPath(); x.roundRect(lx - tw / 2 - 16, ly - 11, tw + 26, 20, 3); x.fill(); x.stroke();
    hits.push([ag.id, lx - tw / 2 - 20, ly - 70, tw + 40, 120]); if (ag.sel) { x.strokeStyle = '#2B5BFF'; x.lineWidth = 2; x.beginPath(); x.roundRect(lx - tw / 2 - 17, ly - 12, tw + 28, 22, 4); x.stroke(); x.lineWidth = 1; }
    x.fillStyle = glow; x.beginPath(); x.arc(lx - tw / 2 - 7, ly - 1, 3.4, 0, 7); x.fill(); x.fillStyle = '#0B1220'; x.fillText(ag.name, lx - tw / 2 + 1, ly + 3);
    if (ag.say) { x.font = '10.5px Plex'; const sw = Math.min(190, x.measureText(ag.say).width); x.fillStyle = 'rgba(11,18,32,.86)'; x.beginPath(); x.roundRect(lx - sw / 2 - 8, ly - 36, sw + 16, 19, 3); x.fill();
      x.fillStyle = '#fff'; x.save(); x.beginPath(); x.rect(lx - sw / 2 - 4, ly - 36, sw + 8, 19); x.clip(); x.fillText(ag.say, lx - sw / 2, ly - 23); x.restore(); }
  });
  return hits;
}
function funnel(id, h, stages) {
  const [x, w] = cv3(id, h); const r = rng(17); const cx = w * .42, top = 40, gap = (h - 80) / (stages.length - 1); const maxN = stages[0][1];
  const ring = (i) => { const k = Math.sqrt(stages[i][1] / maxN); return [cx, top + i * gap, 40 + k * (w * .32), 10 + k * 22]; };
  for (let i = stages.length - 1; i >= 0; i--) { const [ex, ey, rx, ry] = ring(i);
    if (i < stages.length - 1) { const [, ey2, rx2, ry2] = ring(i + 1); const g = x.createLinearGradient(0, ey, 0, ey2); g.addColorStop(0, 'rgba(43,91,255,.10)'); g.addColorStop(1, 'rgba(43,91,255,.03)');
      x.beginPath(); x.moveTo(ex - rx, ey); x.lineTo(ex - rx2, ey2); x.ellipse(ex, ey2, rx2, ry2, 0, Math.PI, 0, true); x.lineTo(ex + rx, ey); x.ellipse(ex, ey, rx, ry, 0, 0, Math.PI, false); x.fillStyle = g; x.fill(); } }
  stages.forEach(([name, n, why], i) => { const [ex, ey, rx, ry] = ring(i);
    x.beginPath(); x.ellipse(ex, ey, rx, ry, 0, 0, 7); x.strokeStyle = i === stages.length - 1 ? C.teal : C.cobalt; x.lineWidth = i === stages.length - 1 ? 2.4 : 1.3; x.stroke();
    x.fillStyle = 'rgba(255,255,255,.6)'; x.fill();
    for (let k = 0; k < Math.min(160, 6 + n / maxN * 160); k++) { const a = r() * Math.PI * 2, d = Math.sqrt(r()); x.fillStyle = `rgba(43,91,255,${.25 + r() * .5})`; x.fillRect(ex + Math.cos(a) * rx * d, ey + Math.sin(a) * ry * d, 2, 2); }
    x.font = '500 11px PlexMono'; x.fillStyle = C.ink; x.fillText(name, ex + rx + 18, ey - 3); x.font = '500 15px PlexMono'; x.fillText(Math.round(n).toLocaleString('az'), ex + rx + 18, ey + 14);
    if (why) { x.font = '10.5px Plex'; x.fillStyle = C.red; x.fillText('↘ ' + why, ex + rx + 18, ey + 30); }
    if (i) for (let k = 0; k < 7; k++) { const a = Math.PI * (.1 + r() * .8); const sx = ex + Math.cos(a) * rx, sy = ey + Math.sin(a) * ry; x.fillStyle = 'rgba(217,68,58,.55)'; x.fillRect(sx + (r() - .2) * 40, sy + r() * 22, 2.4, 2.4); } });
}
function sphere4d(id, h, opts = {}) {
  const [x, w] = cv3(id, h); const r = rng(opts.seed || 2); const cx = w * (opts.cx || .5), cy = h * (opts.cy || .5), R = Math.min(w, h) * (opts.k || .4); const n = opts.n || 900; const pts = [];
  const g = x.createRadialGradient(cx - R * .3, cy - R * .3, R * .1, cx, cy, R * 1.25); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(.7, 'rgba(225,232,250,.55)'); g.addColorStop(1, 'rgba(225,232,250,0)');
  x.fillStyle = g; x.beginPath(); x.arc(cx, cy, R * 1.25, 0, 7); x.fill();
  const rot = (px, py, pz, a, b) => { const x1 = px * Math.cos(a) + pz * Math.sin(a), z1 = -px * Math.sin(a) + pz * Math.cos(a); const y2 = py * Math.cos(b) - z1 * Math.sin(b), z2 = py * Math.sin(b) + z1 * Math.cos(b); return [x1, y2, z2]; };
  for (let i = 0; i < n; i++) { const yy = 1 - 2 * (i + .5) / n, rad = Math.sqrt(1 - yy * yy), th = i * 2.39996; const neg = r() < (opts.neg || .4); pts.push([Math.cos(th) * rad, yy, Math.sin(th) * rad, neg, r()]); }
  // links between near points (a web)
  x.lineWidth = .5;
  for (let i = 0; i < 260; i++) { const a = pts[(i * 7) % n], b = pts[(i * 7 + 13) % n]; const A = rot(a[0], a[1], a[2], .6, .35), B = rot(b[0], b[1], b[2], .6, .35); if (A[2] < 0 || B[2] < 0) continue;
    x.strokeStyle = 'rgba(43,91,255,.10)'; x.beginPath(); x.moveTo(cx + A[0] * R, cy + A[1] * R); x.lineTo(cx + B[0] * R, cy + B[1] * R); x.stroke(); }
  pts.map((p) => [...rot(p[0], p[1], p[2], .6, .35), p[3], p[4]]).sort((a, b) => a[2] - b[2]).forEach(([px, py, pz, neg, q]) => {
    const d = (pz + 1) / 2; const col = neg ? [214, 98, 64] : [43, 91, 255]; const sz = .8 + d * 2.2 + (q > .93 ? 2.5 : 0);
    // trail: where the point was a moment ago (time = 4th axis)
    const [tx, ty] = rot(...[px, py, pz], -.06, 0); x.strokeStyle = `rgba(${col},${.08 + d * .18})`; x.lineWidth = sz * .6; x.beginPath(); x.moveTo(cx + tx * R, cy + ty * R); x.lineTo(cx + px * R, cy + py * R); x.stroke();
    x.fillStyle = `rgba(${col},${.15 + d * .7})`; x.beginPath(); x.arc(cx + px * R, cy + py * R, sz, 0, 7); x.fill(); });
  (opts.hot || []).forEach(([ax, ay, col]) => { const px = cx + ax * R, py = cy + ay * R; x.beginPath(); x.arc(px, py, 7, 0, 7); x.fillStyle = col; x.fill(); x.beginPath(); x.arc(px, py, 14, 0, 7); x.strokeStyle = col + '55'; x.lineWidth = 4; x.stroke(); });
  return { cx, cy, R };
}
function isoCv(x, bx, by, hw, hz, top, left, right) {
  const dx = hw * .866, dy = hw * .5;
  x.fillStyle = left; x.beginPath(); x.moveTo(bx - dx, by - dy); x.lineTo(bx, by); x.lineTo(bx, by - hz); x.lineTo(bx - dx, by - dy - hz); x.closePath(); x.fill();
  x.fillStyle = right; x.beginPath(); x.moveTo(bx + dx, by - dy); x.lineTo(bx, by); x.lineTo(bx, by - hz); x.lineTo(bx + dx, by - dy - hz); x.closePath(); x.fill();
  x.fillStyle = top; x.beginPath(); x.moveTo(bx, by - hz); x.lineTo(bx + dx, by - dy - hz); x.lineTo(bx, by - 2 * dy - hz); x.lineTo(bx - dx, by - dy - hz); x.closePath(); x.fill();
}
const TONE = { cobalt: ['#5B82FF', '#2B5BFF', '#1C3FC2'], teal: ['#3FC296', '#0C9A6A', '#087A54'], red: ['#F08A80', '#D9443A', '#B8372F'], grey: ['#EEF1F6', '#D8DFE9', '#C4CDDA'], amber: ['#F5C35A', '#D68F00', '#A86F00'], ink: ['#3A475E', '#1A2436', '#0B1220'] };
function bars3d(id, h, items, unit = 'R') {
  const [x, w] = cv3(id, h); const step = (w - 20) / items.length; const base = h - 40; const mx = Math.max(1e-9, ...items.map((i) => Math.abs(i[1]))); const mid = items.some((i) => i[1] < 0) && items.some((i) => i[1] > 0);
  items.forEach(([label, v, tone, sub], i) => { const bx = 10 + step * i + step / 2; const hz = 6 + Math.abs(v) / mx * (base - 60); const [t, l, rr] = TONE[tone || (v >= 0 ? 'teal' : 'red')];
    x.fillStyle = 'rgba(11,18,32,.05)'; x.beginPath(); x.ellipse(bx + 5, base + 2, step * .28, 6, 0, 0, 7); x.fill(); isoCv(x, bx, base, Math.min(30, step * .3), hz, t, l, rr);
    x.textAlign = 'center'; x.font = '500 12px PlexMono'; x.fillStyle = v >= 0 ? C.teal : C.red; x.fillText((v >= 0 ? '+' : '') + v.toFixed(unit === 'R' ? 2 : Math.abs(v) >= 100 ? 0 : 1) + unit, bx, base - hz - Math.min(30, step * .3) - 6);
    x.font = '10.5px Plex'; x.fillStyle = C.ink; x.fillText(label, bx, base + 18); if (sub) { x.font = '9.5px PlexMono'; x.fillStyle = C.faint; x.fillText(sub, bx, base + 31); } x.textAlign = 'left'; });
}
function dayCity(id, h, days, weeks = []) {
  const NW = Math.max(1, weeks.length);
  const [x, w] = cv3(id, h); const S = Math.min(46, (w - 40) / (7 + NW) / .9), ox = w / 2 + (NW - 7) * S * .45, oy = 70; const iso = (a, b) => [ox + (a - b) * S * .9, oy + (a + b) * S * .52];
  const names = ['B.e.', 'Ç.a.', 'Ç.', 'C.a.', 'C.', 'Ş.', 'B.']; const mx = Math.max(...days.map((d) => Math.abs(d[2] || 0)), 1);
  for (let a = 0; a <= 7; a++) { const [x1, y1] = iso(a, 0), [x2, y2] = iso(a, NW); x.strokeStyle = '#E3E8EF'; x.beginPath(); x.moveTo(x1, y1); x.lineTo(x2, y2); x.stroke(); }
  for (let b = 0; b <= NW; b++) { const [x1, y1] = iso(0, b), [x2, y2] = iso(7, b); x.beginPath(); x.moveTo(x1, y1); x.lineTo(x2, y2); x.stroke(); }
  [...days].sort((p, q) => (p[0] + p[1]) - (q[0] + q[1])).forEach(([a, b, v, label]) => { const [bx, by] = iso(a + .5, b + .5); const by2 = by + S * .52 * .5;
    if (v == null) { x.fillStyle = '#F1F4F8'; x.beginPath(); const [p1x, p1y] = iso(a + .1, b + .1), [p2x, p2y] = iso(a + .9, b + .1), [p3x, p3y] = iso(a + .9, b + .9), [p4x, p4y] = iso(a + .1, b + .9); x.moveTo(p1x, p1y); x.lineTo(p2x, p2y); x.lineTo(p3x, p3y); x.lineTo(p4x, p4y); x.closePath(); x.fill(); return; }
    const hz = 4 + Math.abs(v) / mx * Math.min(110, S * 1.7); const [t, l, rr] = v >= 0 ? TONE.teal : TONE.red; isoCv(x, bx, by2, S * .4, hz, t, l, rr);
    x.textAlign = 'center'; x.font = '500 10.5px PlexMono'; x.fillStyle = v >= 0 ? C.teal : C.red; if (days.length <= 14 || Math.abs(v) >= mx * .3) x.fillText((v >= 0 ? '+' : '') + v.toFixed(Math.abs(v) >= 100 ? 0 : 1), bx, by2 - hz - S * .45);
    if (label) { x.font = '9.5px PlexMono'; x.fillStyle = C.faint; x.fillText(label, bx, by2 + 14); } x.textAlign = 'left'; });
  x.font = '10px PlexMono'; x.fillStyle = C.muted; names.forEach((n, a) => { const [px, py] = iso(a + .5, NW + .4); x.fillText(n, px - 8, py + 10); });
  weeks.forEach((n, b) => { const [px, py] = iso(7.3, b + .6); x.fillText(n, px + 4, py); });
}
function skyline(id, h, items) {
  const [x, w] = cv3(id, h); const n = items.length; const step = (w - 60) / n; const base = h - 70; const mx = Math.max(1, ...items.map((i) => i[1]));
  const g = x.createLinearGradient(0, 0, 0, base); g.addColorStop(0, 'rgba(43,91,255,.06)'); g.addColorStop(1, 'rgba(43,91,255,0)'); x.fillStyle = g; x.fillRect(0, 0, w, base);
  x.fillStyle = '#E9EDF4'; x.beginPath(); x.moveTo(10, base + 4); x.lineTo(w - 10, base + 4); x.lineTo(w - 40, base + 30); x.lineTo(40, base + 30); x.closePath(); x.fill();
  items.forEach(([name, trades, r, live, weight], i) => { const bx = 40 + step * i + step / 2; const hz = 20 + trades / mx * (base - 90); const hw = Math.min(34, step * .34);
    const pos = r >= 0; let [t, l, rr] = pos ? TONE.teal : TONE.red; if (!live) { x.globalAlpha = .38; [t, l, rr] = TONE.grey; }
    isoCv(x, bx, base, hw, hz, t, l, rr);
    // windows = trades
    x.fillStyle = 'rgba(255,255,255,.5)'; for (let k = 0; k < Math.min(trades, 24); k++) { const wy = base - 10 - k * (hz - 16) / 24; x.fillRect(bx + 4 + (k % 2) * 8, wy - 2 - (k % 2) * 4, 4, 3); }
    x.globalAlpha = 1;
    // beacon = live R
    x.textAlign = 'center'; x.font = '500 12px PlexMono'; x.fillStyle = live ? (pos ? C.teal : C.red) : C.faint; x.fillText((pos ? '+' : '') + r.toFixed(2) + 'R', bx, base - hz - hw - 8);
    x.font = '500 10.5px Plex'; x.fillStyle = live ? C.ink : C.faint; x.fillText(name.replace(/_/g, ' '), bx, base + 46); x.font = '9.5px PlexMono'; x.fillStyle = C.faint; x.fillText(`${trades} əm · çəki ${weight.toFixed(2)}`, bx, base + 59); x.textAlign = 'left'; });
}

// ---- data-driven charts
function equityCv(id, h, vals, marks = []) {
  const [x, w] = cv3(id, h); if (vals.length < 2) { x.font = '12px Plex'; x.fillStyle = C.faint; x.fillText('Məlumat yoxdur', 12, h / 2); return; }
  const lo0 = Math.min(...vals), hi0 = Math.max(...vals), pad = Math.max(1, (hi0 - lo0) * .08); const lo = lo0 - pad, hi = hi0 + pad;
  const X = (i) => 8 + i / (vals.length - 1) * (w - 58), Y = (p) => 10 + (1 - (p - lo) / (hi - lo)) * (h - 30);
  x.strokeStyle = C.line; x.lineWidth = 1; x.font = '10px PlexMono'; x.fillStyle = C.faint;
  for (let k = 0; k < 4; k++) { const yy = 10 + k * (h - 30) / 3; x.beginPath(); x.moveTo(8, yy); x.lineTo(w - 50, yy); x.stroke(); x.fillText((hi - k * (hi - lo) / 3).toFixed(hi - lo < 20 ? 1 : 0), w - 46, yy + 3); }
  const g = x.createLinearGradient(0, 0, 0, h); g.addColorStop(0, 'rgba(43,91,255,.22)'); g.addColorStop(1, 'rgba(43,91,255,0)');
  x.beginPath(); vals.forEach((p, i) => (i ? x.lineTo(X(i), Y(p)) : x.moveTo(X(i), Y(p)))); x.lineTo(X(vals.length - 1), h - 20); x.lineTo(X(0), h - 20); x.fillStyle = g; x.fill();
  // 3D: a second, offset ribbon behind the line gives depth
  x.beginPath(); vals.forEach((p, i) => (i ? x.lineTo(X(i) + 5, Y(p) - 5) : x.moveTo(X(i) + 5, Y(p) - 5))); x.strokeStyle = 'rgba(43,91,255,.25)'; x.lineWidth = 1; x.stroke();
  x.beginPath(); vals.forEach((p, i) => (i ? x.lineTo(X(i), Y(p)) : x.moveTo(X(i), Y(p)))); x.strokeStyle = C.cobalt; x.lineWidth = 1.7; x.stroke();
  marks.forEach(([f, s]) => { const i = Math.round(f * (vals.length - 1)); x.beginPath(); x.arc(X(i), Y(vals[i]), 3.2, 0, 7); x.fillStyle = s > 0 ? C.teal : C.red; x.fill(); });
  const last = vals[vals.length - 1]; x.beginPath(); x.arc(X(vals.length - 1), Y(last), 4.5, 0, 7); x.fillStyle = C.cobalt; x.fill(); x.beginPath(); x.arc(X(vals.length - 1), Y(last), 9, 0, 7); x.fillStyle = 'rgba(43,91,255,.18)'; x.fill();
}
// trade results as bars around zero with a smoothed line (amber) = how the edge is moving
function oscCv(id, h, vals) {
  const [x, w] = cv3(id, h); const n = Math.max(1, vals.length); const mid = h / 2; const bw = Math.min(14, (w - 16) / n); const mx = Math.max(1e-9, ...vals.map(Math.abs));
  x.strokeStyle = C.line; x.beginPath(); x.moveTo(8, mid); x.lineTo(w - 8, mid); x.stroke();
  if (!vals.length) { x.font = '12px Plex'; x.fillStyle = C.faint; x.fillText('Bağlanmış əməliyyat yoxdur', 12, mid - 8); return; }
  let s = 0; const line = [];
  vals.forEach((v, i) => { s = i ? s * .8 + v * .2 : v; line.push(s); const hh = Math.abs(v) / mx * (h * .44); x.fillStyle = v >= 0 ? 'rgba(12,154,106,.6)' : 'rgba(217,68,58,.6)'; x.fillRect(8 + i * bw, v >= 0 ? mid - hh : mid, Math.max(1, bw - 1.5), hh); });
  x.beginPath(); line.forEach((v, i) => { const yy = mid - v / mx * h * .44; i ? x.lineTo(8 + i * bw + bw / 2, yy) : x.moveTo(8 + bw / 2, yy); }); x.strokeStyle = C.amber; x.lineWidth = 1.7; x.stroke();
  x.fillStyle = C.faint; x.font = '10px PlexMono'; x.fillText('köhnə', 8, h - 3); x.fillText('son', w - 28, h - 3);
}
function heatCv(id, h, rows, cell) {
  const [x, w] = cv3(id, h); const cols = 24; const lw = 58; const cw = (w - lw - 4) / cols, ch = Math.min(26, (h - 18) / Math.max(1, rows.length));
  const mx = Math.max(1e-9, ...rows.flatMap((s) => Array.from({ length: 24 }, (_, i) => Math.abs((cell[s] || {})[i] || 0)))); x.font = '10px PlexMono';
  if (!rows.length) { x.font = '12px Plex'; x.fillStyle = C.faint; x.fillText('Məlumat yoxdur', 12, h / 2); return; }
  rows.forEach((s, j) => { x.fillStyle = C.muted; x.fillText(s.slice(0, 7), 0, 4 + j * ch + ch / 2 + 3);
    for (let i = 0; i < cols; i++) { const v = (cell[s] || {})[i]; if (v == null) { x.fillStyle = '#F1F4F8'; x.fillRect(lw + i * cw, 4 + j * ch, cw - 2, ch - 2); continue; }
      const a = Math.min(1, Math.abs(v) / mx); x.fillStyle = v >= 0 ? `rgba(12,154,106,${.15 + a * .75})` : `rgba(217,68,58,${.12 + a * .6})`; x.fillRect(lw + i * cw, 4 + j * ch, cw - 2, ch - 2); } });
  x.fillStyle = C.faint; for (let i = 0; i < cols; i += 3) x.fillText(String(i).padStart(2, '0'), lw + i * cw, 4 + rows.length * ch + 12);
}
function bowtieCv(id, h, vals) {
  const [x, w] = cv3(id, h); if (!vals.length) { x.font = '12px Plex'; x.fillStyle = C.faint; x.fillText('Məlumat yoxdur', 12, h / 2); return; }
  const mxv = Math.max(1e-9, ...vals.map(Math.abs)); const nb = 7; const step = mxv / nb; const neg = Array(nb).fill(0), pos = Array(nb).fill(0);
  vals.forEach((v) => { const k = Math.min(nb - 1, Math.floor(Math.abs(v) / step)); (v < 0 ? neg : pos)[k]++; });
  const mc = Math.max(1, ...neg, ...pos); const cx = w / 2, bh = (h - 22) / nb;
  for (let k = 0; k < nb; k++) { const y = 6 + (nb - 1 - k) * bh; const ln = neg[k] / mc * (w / 2 - 30), lp = pos[k] / mc * (w / 2 - 30);
    x.fillStyle = 'rgba(217,68,58,.72)'; x.fillRect(cx - ln, y, ln, bh - 2); x.fillStyle = 'rgba(184,55,47,.9)'; x.fillRect(cx - ln, y, 3, bh - 2);
    x.fillStyle = 'rgba(12,154,106,.72)'; x.fillRect(cx, y, lp, bh - 2); x.fillStyle = 'rgba(8,122,84,.9)'; x.fillRect(cx + lp - 3, y, 3, bh - 2); }
  x.strokeStyle = C.ink; x.beginPath(); x.moveTo(cx, 4); x.lineTo(cx, h - 16); x.stroke(); x.font = '10px PlexMono';
  x.fillStyle = C.red; x.fillText(`itki ${neg.reduce((a, b) => a + b, 0)}`, 4, h - 3); x.fillStyle = C.teal; const t = `qazanc ${pos.reduce((a, b) => a + b, 0)}`; x.fillText(t, w - x.measureText(t).width - 4, h - 3);
  x.fillStyle = C.faint; x.fillText('↑ böyük', cx + 4, 12);
}
function sparkCv(id, h, vals) {
  const [x, w] = cv3(id, h); if (vals.length < 2) { x.font = '11px Plex'; x.fillStyle = C.faint; x.fillText('hələ əməliyyat yoxdur', 0, h / 2); return; }
  const lo = Math.min(...vals, 0), hi = Math.max(...vals, 0); const Y = (q) => 4 + (1 - (q - lo) / (hi - lo || 1)) * (h - 8); const X = (i) => i / (vals.length - 1) * w; const end = vals[vals.length - 1];
  x.strokeStyle = C.line; x.beginPath(); x.moveTo(0, Y(0)); x.lineTo(w, Y(0)); x.stroke();
  const g = x.createLinearGradient(0, 0, 0, h); g.addColorStop(0, end >= 0 ? 'rgba(12,154,106,.25)' : 'rgba(217,68,58,.25)'); g.addColorStop(1, 'rgba(255,255,255,0)');
  x.beginPath(); vals.forEach((q, i) => (i ? x.lineTo(X(i), Y(q)) : x.moveTo(X(i), Y(q)))); x.lineTo(w, h); x.lineTo(0, h); x.fillStyle = g; x.fill();
  x.beginPath(); vals.forEach((q, i) => (i ? x.lineTo(X(i), Y(q)) : x.moveTo(X(i), Y(q)))); x.strokeStyle = end >= 0 ? C.teal : C.red; x.lineWidth = 1.6; x.stroke();
}
