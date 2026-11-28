'use strict';
/* Kairos panel (light). No build step: data from /api/*, every action goes through the bot's command queue. */

// ------------------------------------------------------------------ basics
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const isNum = (v) => typeof v === 'number' && Number.isFinite(v);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const TZ = 'Asia/Baku';
const num = (v, d = 2) => (isNum(v) ? v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : '–');
const money = (v, sign = false) => (isNum(v) ? (sign && v > 0 ? '+' : '') + (v < 0 ? '−' : '') + '$' + num(Math.abs(v), 2) : '–');
const R = (v, d = 2) => (isNum(v) ? (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(d) + 'R' : '–');
const pct = (v, d = 0) => (isNum(v) ? (v * 100).toFixed(d) + '%' : '–');
const cls = (v) => (isNum(v) ? (v > 0 ? 'up' : v < 0 ? 'down' : '') : 'muted');
const when = (v) => { const d = new Date(v); return isNaN(d) ? null : d; };
const hm = (v) => { const d = when(v); return d ? d.toLocaleTimeString('az', { hour: '2-digit', minute: '2-digit', timeZone: TZ, hour12: false }) : '–'; };
const dayHm = (v) => { const d = when(v); return d ? d.toLocaleString('az', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: TZ, hour12: false }) : '–'; };
const ago = (v) => { const d = when(v); if (!d) return '–'; const s = (Date.now() - d) / 1000; return s < 60 ? Math.round(s) + ' san əvvəl' : s < 3600 ? Math.round(s / 60) + ' dəq əvvəl' : s < 86400 ? Math.round(s / 3600) + ' saat əvvəl' : Math.round(s / 86400) + ' gün əvvəl'; };
const secs = (s) => (!isNum(s) ? '–' : s < 90 ? Math.round(s) + ' san' : s < 5400 ? Math.round(s / 60) + ' dəq' : s < 172800 ? Math.round(s / 3600) + ' saat' : Math.round(s / 86400) + ' gün');
const side = (d) => (d === 'buy' ? '<span class="tag buy">ALIŞ</span>' : '<span class="tag sell">SATIŞ</span>');
const quant = (arr, q) => { if (!arr.length) return null; const s = [...arr].sort((a, b) => a - b); const i = (s.length - 1) * q; const lo = Math.floor(i); return s[lo] + (s[Math.min(lo + 1, s.length - 1)] - s[lo]) * (i - lo); };
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);

const ICONS = {
  office: 'M4 21V7l8-4 8 4v14M9 21v-4h6v4M8 10h.01M12 10h.01M16 10h.01M8 14h.01M12 14h.01M16 14h.01',
  home: 'M3 11l9-8 9 8M5 10v10h14V10', flow: 'M3 6h6c4 0 4 12 8 12h4M3 18h6c2 0 3-3 4-6M17 6h4', clock: 'M12 7v5l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z',
  pos: 'M4 19V9M10 19V5M16 19v-7M22 19H2', opp: 'M12 3l2.6 5.6L20 9.4l-4 4.1 1 5.7-5-2.7-5 2.7 1-5.7-4-4.1 5.4-.8z', book: 'M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19V5',
  strat: 'M4 6h16M4 12h10M4 18h6', cog: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0-1.2-2.9H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 2.9-1.2V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0 1.2 2.9h.1a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  more: 'M5 12h.01M12 12h.01M19 12h.01', pulse: 'M3 12h4l2-6 4 12 2-6h6', pause: 'M8 5v14M16 5v14', play: 'M7 4l13 8-13 8z', x: 'M6 6l12 12M18 6L6 18', power: 'M12 3v9M6.4 6.4a8 8 0 1 0 11.2 0', refresh: 'M20 12a8 8 0 1 1-2.3-5.7L20 8M20 3v5h-5', shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z', out: 'M15 4h4v16h-4M10 16l4-4-4-4M14 12H3',
};
const icon = (n, s = 18, w = 2) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICONS[n] || ''}"/></svg>`;
const LOGO = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#1C2A00" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3v18M6 12l9-9M10 9l9 12"/></svg>';

const PAGES = [
  { key: 'icmal', name: 'İcmal', icon: 'home', every: 5000, fn: pageOverview, tab: true },
  { key: 'canli', name: 'Canlı', icon: 'pulse', every: 10000, fn: pageLive, tab: true },
  { key: 'axin', name: 'Axın', icon: 'flow', every: 15000, fn: pageFlow, tab: true },
  { key: 'ofis', name: 'Ofis', icon: 'office', every: 5000, fn: pageOffice },
  { key: 'zaman', name: 'Zaman maşını', short: 'Zaman', icon: 'clock', every: 30000, fn: pageTime },
  { key: 'hakim', name: 'Hakim', icon: 'shield', every: 20000, fn: pageHakim },
  { key: 'movqeler', name: 'Mövqelər', icon: 'pos', every: 4000, fn: pagePositions, tab: true },
  { key: 'firsatlar', name: 'Fürsətlər', icon: 'opp', every: 10000, fn: pageOpps },
  { key: 'jurnal', name: 'Jurnal', icon: 'book', every: 60000, fn: pageJournal },
  { key: 'strategiyalar', name: 'Strategiyalar', icon: 'strat', every: 60000, fn: pageStrategies },
  { key: 'ayarlar', name: 'Ayarlar', icon: 'cog', every: 20000, fn: pageSettings },
];
const STAGE_SHORT = ['Bazar', 'Filtr', 'Strategiya', 'Yoxlama', 'Zaman maşını', 'Risk', 'Əmr', 'İdarə'];

const state = {
  page: 'icmal', timer: null, sig: '', strip: null, period: '1A', flowMin: 120, tmDays: 7, tmSym: null, tmSide: 'buy', plans: {},
  jDays: 30, jMore: 40, setTab: null, draft: {}, opp: { symbol: null, side: 'buy', scale: 'Normal', risk: 1, managed: true, sl: '', tp: '', signal: null, sim: null, check: null, busy: false },
  moreOpen: false, officeSel: 'muhafizeci',
};

// ------------------------------------------------------------------ api, toast, modal, commands
async function api(path, opts = {}) {
  const init = { credentials: 'same-origin', headers: {} };
  if (opts.body !== undefined) { init.method = 'POST'; init.headers = { 'Content-Type': 'application/json', 'X-Panel': '1' }; init.body = JSON.stringify(opts.body); }
  const res = await fetch(path, init);
  if (res.status === 401 && !path.startsWith('/api/login')) { renderLogin(); throw new Error('login'); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || data.error || 'Xəta ' + res.status);
  return data;
}
const tryApi = (p, o) => api(p, o).catch((e) => { if (e.message === 'login') throw e; return null; });
function toast(text, bad = false) {
  const el = document.createElement('div'); el.textContent = text; if (bad) el.className = 'bad';
  $('#toast').appendChild(el); setTimeout(() => el.remove(), 4800);
}
function ask(title, html, ok = 'Bəli', danger = false) {
  return new Promise((resolve) => {
    const m = $('#modal');
    m.innerHTML = `<div class="box" role="dialog" aria-modal="true" aria-labelledby="mt"><h2 id="mt">${esc(title)}</h2><div class="muted" style="line-height:1.55">${html}</div>
      <div class="row" style="justify-content:flex-end"><button class="btn" data-a="0">Ləğv et</button><button class="btn ${danger ? 'danger' : 'dark'}" data-a="1">${esc(ok)}</button></div></div>`;
    m.hidden = false; $('[data-a="1"]', m).focus();
    const done = (v) => { m.hidden = true; m.innerHTML = ''; document.removeEventListener('keydown', key); resolve(v); };
    const key = (e) => { if (e.key === 'Escape') done(false); };
    document.addEventListener('keydown', key);
    m.onclick = (e) => { const a = e.target.closest('[data-a]'); if (a) done(a.dataset.a === '1'); else if (e.target === m) done(false); };
  });
}
async function command(cmd, doneText) {
  try {
    const { id } = await api('/api/command', { body: { command: cmd } });
    toast('Əmr bota göndərildi…');
    for (let i = 0; i < 40; i++) {
      await new Promise((r) => setTimeout(r, 1500));
      const c = await api('/api/command/' + id);
      if (c.status === 'done') { toast(doneText || 'Hazırdır'); refresh(true); return true; }
      if (c.status === 'failed' || c.status === 'expired') { toast('Alınmadı: ' + (c.message || c.status), true); return false; }
    }
    toast('Bot hələ cavab vermədi; bir az sonra yoxlayın.', true);
  } catch (e) { if (e.message !== 'login') toast(e.message, true); }
  return false;
}

// ------------------------------------------------------------------ charts
function extruded(values, w, h, opts = {}) {
  /* area chart with a stacked "extrusion" under it: reads as a solid 3D ribbon */
  if (!values || values.length < 2) return `<div class="empty" style="height:${h}px;display:grid;place-items:center">Məlumat azdır</div>`;
  const pad = opts.pad ?? 8, depth = opts.depth ?? 8;
  let lo = Math.min(...values), hi = Math.max(...values); if (hi === lo) { hi += 1; lo -= 1; }
  const x = (i) => pad + (i / (values.length - 1)) * (w - pad * 2 - depth);
  const y = (v) => pad + (1 - (v - lo) / (hi - lo)) * (h - pad * 2 - depth - 14);
  const line = values.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
  const area = `${line}L${x(values.length - 1).toFixed(1)},${h - depth}L${x(0).toFixed(1)},${h - depth}Z`;
  const up = values[values.length - 1] >= values[0];
  const id = 'g' + Math.random().toString(36).slice(2, 8);
  const front = up ? ['#C6F432', '#4D7300'] : ['#F26A43', '#C23E19'];
  let layers = '';
  for (let k = depth; k >= 1; k -= 1) layers += `<path d="${area}" transform="translate(${k} ${k})" fill="${up ? '#B9CC8A' : '#E9B6A4'}" opacity="${(0.25 + 0.6 * (1 - k / depth)).toFixed(2)}"/>`;
  const grid = [0.25, 0.5, 0.75].map((f) => `<line x1="${pad}" x2="${w - pad - depth}" y1="${(pad + f * (h - pad * 2 - depth - 14)).toFixed(1)}" y2="${(pad + f * (h - pad * 2 - depth - 14)).toFixed(1)}" stroke="rgba(19,25,21,.07)"/>`).join('');
  const last = values.length - 1;
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" role="img" aria-label="${esc(opts.label || 'qrafik')}">
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${front[0]}" stop-opacity=".95"/><stop offset="1" stop-color="${front[0]}" stop-opacity=".18"/></linearGradient></defs>
    ${grid}${layers}<path d="${area}" fill="url(#${id})"/>
    <path d="${line}" fill="none" stroke="${front[1]}" stroke-width="2.2" stroke-linejoin="round" pathLength="1" class="draw" vector-effect="non-scaling-stroke"/>
    <circle cx="${x(last).toFixed(1)}" cy="${y(values[last]).toFixed(1)}" r="4.5" fill="${front[1]}" stroke="#fff" stroke-width="2"><animate attributeName="r" values="4;6;4" dur="1.8s" repeatCount="indefinite"/></circle></svg>`;
}
function isoBox(hpx, color, opts = {}) {
  const c = { lime: ['linear-gradient(180deg,#D3FA55,#A9D41A)', '#E8FF9A', '#8DB30E'], coral: ['linear-gradient(180deg,#FF916F,#E4562F)', '#FFC1AD', '#B63F1D'],
    ink: ['linear-gradient(180deg,#3A4640,#1D2520)', '#5A6860', '#0D110F'], grey: ['linear-gradient(180deg,#E7EBE1,#D2D8CA)', '#F4F6F0', '#BCC4B3'],
    warn: ['linear-gradient(180deg,#FFD27A,#E9A21B)', '#FFE7B5', '#B07A0E'], sky: ['linear-gradient(180deg,#8EB3FF,#3E7BFA)', '#C5D7FF', '#2A5BC8'] }[color] || [color, color, color];
  const d = opts.d ?? 12;
  return `<div class="iso" style="--d:${d}px;height:${Math.max(2, hpx)}px;width:${opts.w || '100%'};background:${c[0]};${opts.style || ''}"><i class="t" style="background:${c[1]}"></i><i class="s" style="background:${c[2]}"></i>${opts.inner || ''}</div>`;
}
function candleSvg(bars, w, h, levels = [], opts = {}) {
  const pts = bars.filter((b) => isNum(b.c));
  if (pts.length < 2) return `<div class="empty" style="height:${h}px;display:grid;place-items:center">Şam məlumatı yoxdur</div>`;
  const vals = pts.flatMap((b) => [b.h ?? b.c, b.l ?? b.c]).concat(levels.filter((l) => isNum(l.v)).map((l) => l.v));
  let lo = Math.min(...vals), hi = Math.max(...vals); const span = hi - lo || 1; lo -= span * 0.06; hi += span * 0.06;
  const padR = 64, step = (w - padR - 6) / pts.length;
  const y = (v) => 6 + (1 - (v - lo) / (hi - lo)) * (h - 12);
  const hasOhlc = pts.every((b) => isNum(b.o) && isNum(b.h) && isNum(b.l));
  let body = '';
  if (hasOhlc) {
    pts.forEach((b, i) => {
      const x = 6 + i * step + step / 2, upb = b.c >= b.o, col = upb ? '#4D7300' : '#C23E19', fill = upb ? '#C6F432' : '#F26A43';
      const top = y(Math.max(b.o, b.c)), bot = y(Math.min(b.o, b.c)), bw = Math.max(2, step * 0.62);
      body += `<line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${y(b.h).toFixed(1)}" y2="${y(b.l).toFixed(1)}" stroke="${col}" stroke-width="1"/>`;
      body += `<rect x="${(x - bw / 2 + 1.5).toFixed(1)}" y="${(top + 1.5).toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1.5, bot - top).toFixed(1)}" fill="rgba(19,25,21,.12)" rx="1"/>`;
      body += `<rect x="${(x - bw / 2).toFixed(1)}" y="${top.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1.5, bot - top).toFixed(1)}" fill="${fill}" stroke="${col}" stroke-width=".8" rx="1"/>`;
    });
  } else {
    const d = pts.map((b, i) => `${i ? 'L' : 'M'}${(6 + i * step + step / 2).toFixed(1)},${y(b.c).toFixed(1)}`).join('');
    body = `<path d="${d}" fill="none" stroke="rgba(19,25,21,.12)" stroke-width="4" transform="translate(2 3)"/><path d="${d}" fill="none" stroke="#131915" stroke-width="1.8" pathLength="1" class="draw"/>`;
  }
  const lv = levels.filter((l) => isNum(l.v)).map((l) => `<line x1="6" x2="${w - padR}" y1="${y(l.v).toFixed(1)}" y2="${y(l.v).toFixed(1)}" stroke="${l.c}" stroke-width="1.3" stroke-dasharray="${l.dash || '5 4'}"/>
    <rect x="${w - padR + 4}" y="${(y(l.v) - 9).toFixed(1)}" width="${padR - 6}" height="18" rx="5" fill="${l.c}"/><text x="${w - padR + 8}" y="${(y(l.v) + 4).toFixed(1)}" font-size="10" font-family="JetBrains Mono, ui-monospace, monospace" fill="#fff">${esc(l.t)}</text>`).join('');
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" role="img" aria-label="${esc(opts.label || 'şam qrafiki')}">${lv}${body}</svg>`;
}
function bindTilt(root) {
  $$('[data-tilt]', root).forEach((el) => {
    const max = Number(el.dataset.tilt || 5);
    el.classList.add('tiltable');
    el.onmousemove = (e) => { const r = el.getBoundingClientRect(); const mx = (e.clientX - r.left) / r.width - 0.5, my = (e.clientY - r.top) / r.height - 0.5; el.style.transform = `rotateX(${(-my * max).toFixed(2)}deg) rotateY(${(mx * max * 1.2).toFixed(2)}deg)`; };
    el.onmouseleave = () => { el.style.transform = ''; };
  });
}

// ------------------------------------------------------------------ shell, router, refresh loop
function shell() {
  const nav = PAGES.map((p) => `<a href="#/${p.key}" data-nav="${p.key}">${esc(p.name)}</a>`).join('');
  const tabs = PAGES.filter((p) => p.tab).map((p) => `<a href="#/${p.key}" data-nav="${p.key}">${icon(p.icon, 20)}<span>${esc(p.short || p.name)}</span></a>`).join('');
  $('#app').innerHTML = `<header class="top"><div class="in">
      <a class="logo" href="#/icmal" aria-label="Kairos — İcmal"><span class="cube">${LOGO}</span><b>Kairos</b></a>
      <nav class="nav" aria-label="Bölmələr">${nav}</nav>
      <span class="livepill" id="live"><span class="dot live"></span><span class="lbl">Canlı</span></span>
    </div></header>
    <div class="strip" id="strip" aria-live="polite"></div>
    <main id="main" tabindex="-1"><div class="skeleton"></div></main>
    <nav class="tabbar" aria-label="Bölmələr">${tabs}<button type="button" data-more aria-expanded="false">${icon('more', 20, 3)}<span>Daha</span></button></nav>
    <div class="sheet" id="sheet" hidden>${PAGES.filter((p) => !p.tab).map((p) => `<a href="#/${p.key}" data-nav="${p.key}">${esc(p.name)}</a>`).join('')}</div>`;
  $('[data-more]').onclick = () => { const s = $('#sheet'); s.hidden = !s.hidden; $('[data-more]').setAttribute('aria-expanded', String(!s.hidden)); };
}
function route() {
  const key = (location.hash.match(/#\/([\w-]+)/) || [])[1] || new URLSearchParams(location.search).get('page') || 'icmal';
  const page = PAGES.find((p) => p.key === key) || PAGES[0];
  if (!$('#main')) shell();
  state.page = page.key; state.sig = '';
  $$('[data-nav]').forEach((a) => (a.dataset.nav === page.key ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
  const sh = $('#sheet'); if (sh) sh.hidden = true;
  const more = $('[data-more]'); if (more) { if (page.tab) more.removeAttribute('aria-current'); else more.setAttribute('aria-current', 'page'); }
  document.title = page.name + ' · Kairos';
  $('#main').innerHTML = '<div class="skeleton"></div>';
  window.scrollTo(0, 0);
  refresh(true);
}
async function refresh(now = false) {
  clearTimeout(state.timer);
  const page = PAGES.find((p) => p.key === state.page) || PAGES[0];
  const at = state.page;
  try { await page.fn(); } catch (e) { if (e.message === 'login') return; console.error(e); if (!state.sig) $('#main').innerHTML = `<div class="card"><div class="empty">Yüklənmədi: ${esc(e.message)}</div></div>`; }
  if (at !== state.page) return;
  if (!document.hidden) loadStrip();
  state.timer = setTimeout(() => refresh(), page.every);
}
function paint(html, signature) {
  /* re-render only when the data changed: animations keep running and the scroll stays put */
  if (signature !== undefined && signature === state.sig) return false;
  state.sig = signature ?? Math.random().toString();
  const main = $('#main'); const y = window.scrollY;
  main.innerHTML = html; bindTilt(main);
  window.scrollTo(0, y);
  return true;
}
async function loadStrip() {
  if (Date.now() - (state.stripAt || 0) < 8000) return;
  state.stripAt = Date.now();
  const s = await tryApi('/api/status'); if (!s) return;
  state.strip = s; const st = s.status || {};
  const alive = !st.stale && st.status === 'running';
  const chips = [
    alive ? `<span class="chip ok"><span class="dot live"></span><b>Bot işləyir</b> · ${secs(st.heartbeat_seconds)} əvvəl</span>` : `<span class="chip bad"><span class="dot bad"></span><b>Bot ${st.heartbeat_seconds != null ? Math.round(st.heartbeat_seconds / 60) + ' dəqiqədir' : ''} cavab vermir</b></span>`,
    `<span class="chip ${st.mt5_connected ? '' : 'bad'}">MT5 ${st.mt5_connected ? 'bağlıdır' : 'bağlı deyil'}</span>`,
    `<span class="chip">${esc(st.account_type || 'DEMO')}</span>`,
    st.entries_paused ? '<span class="chip warn"><b>Yeni girişlər saxlanıb</b></span>' : '',
    s.time_machine_full ? '<span class="chip ok">Zaman maşını: <b>tam səlahiyyət</b></span>' : '<span class="chip">Zaman maşını: məsləhət</span>',
    s.restarts_24h ? `<span class="chip ${s.restarts_24h > 4 ? 'warn' : ''}">24 saatda ${s.restarts_24h} yenidən başlama</span>` : '',
    st.last_error ? `<span class="chip warn" title="${esc(st.last_error)}">Son xəta: ${esc(String(st.last_error).slice(0, 60))}</span>` : '',
  ];
  $('#strip').innerHTML = chips.join('') + (st.entries_paused ? `<div class="pausebar" role="alert"><span class="dot bad"></span><div><b>Yeni girişlər dayandırılıb${s.pause?.automatic ? ' — bot özü dayandırdı' : ''}</b>
      <div class="note">${s.pause ? esc(dayHm(s.pause.time)) + ' · ' + esc(s.pause.reason) : 'Bot yeni əmr açmır; açıq mövqeləri idarə etməyə davam edir.'}</div></div><button class="btn primary sm" data-cmd="resume">${icon('play', 14)}Girişləri bərpa et</button></div>` : '');
  $('#live').innerHTML = `<span class="dot ${alive ? 'live' : 'bad'}"></span><span class="lbl">${alive ? 'Canlı' : 'Əlaqə yoxdur'} · ${esc(st.account_type || 'DEMO')}</span>`;
}

// ------------------------------------------------------------------ İcmal
async function pageOverview() {
  const [o, pipe, tm] = await Promise.all([api('/api/overview?period=' + encodeURIComponent(state.period)), tryApi('/api/pipeline?minutes=60'), tryApi('/api/time_machine?days=7')]);
  const sig = JSON.stringify([o.balance, o.equity, o.curve.length, o.curve.at(-1), o.positions.map((p) => [p.ticket, p.profit, p.current]), o.events[0], o.status.entries_paused, o.status.stale, pipe?.stages?.map((s) => s.hour), tm?.summary, state.period]);
  const st = o.status; const curve = o.curve.map((c) => c.v);
  const change = curve.length > 1 ? curve.at(-1) - curve[0] : null;
  const pchip = (l, p) => `<div class="pchip"><div class="l">${l}</div><div class="v ${cls(p.pnl)}">${money(p.pnl, true)}</div><div class="note">${p.trades} ticarət · ${pct(p.win_rate)} uduş</div></div>`;
  const stages = pipe?.stages || [];
  const maxH = Math.max(1, ...stages.map((s) => s.hour || 0));
  const towers = stages.map((s, i) => {
    const h = s.hour ? 14 + Math.log10(1 + s.hour) / Math.log10(1 + maxH) * 120 : 4;
    const color = i === 7 ? 'ink' : i >= 4 ? 'lime' : 'grey';
    return `<a class="tower" href="#/axin" title="${esc(s.text)}"><span class="cnt">${s.hour ?? 0}</span>${isoBox(h, color, { d: 10, style: 'max-width:52px' })}<span class="lbl">${esc(STAGE_SHORT[i] || s.name)}</span></a>`;
  }).join('');
  const pos = o.positions.length ? o.positions.map(positionRail).join('') : '<div class="empty">Açıq mövqe yoxdur</div>';
  const lim = o.limits; const lm = (l, used, cap) => {
    const f = cap ? clamp(used / cap, 0, 1) : 0;
    return `<div class="stack" style="gap:6px"><div class="row between"><span>${l}</span><span class="mono">${num(used, 1)}% / ${num(cap, 0)}%</span></div><div class="meter ${f > 0.8 ? 'bad' : f > 0.5 ? 'warn' : ''}"><i style="width:${Math.max(2, f * 100)}%"></i></div></div>`;
  };
  const sum = tm?.summary || {};
  const tmBars = [['Proqnoz', sum.predicted_mean, 'lime'], ['Real', sum.actual_mean, isNum(sum.actual_mean) && sum.actual_mean < 0 ? 'coral' : 'lime']];
  const tmMax = Math.max(0.05, ...tmBars.map((b) => Math.abs(b[1] || 0)));
  const ev = (o.events || []).slice(0, 8).map((e) => `<div class="ev"><span class="mono faint">${hm(e.time)}</span><span class="dot ${e.level === 'ERROR' ? 'bad' : e.level === 'WARNING' ? 'warn' : ''}"></span><span>${esc(e.text)}</span></div>`).join('') || '<div class="empty">Hadisə yoxdur</div>';
  const tick = (o.ticker || []).map((t) => `<span><b>${esc(t.symbol)}</b> <span class="mono">${num(t.price, t.price > 1000 ? 1 : 3)}</span> <span class="mono ${cls(t.change_pct)}">${t.change_pct > 0 ? '+' : ''}${num(t.change_pct, 2)}%</span></span>`).join('');
  paint(`
    <div class="pagehead"><div><span class="eyebrow">İcmal</span><h1>${greeting()}</h1><p>Hesab, botun indi nə etdiyi və açıq mövqelər bir baxışda.</p></div>
      ${tick ? `<div class="card flat" style="padding:10px 14px;max-width:560px;flex:1"><div class="ticker"><div class="in2">${tick}${tick}</div></div></div>` : ''}</div>
    <div class="grid hero-grid stage3d">
      <section class="card hero" data-tilt="4">
        <div class="row between"><span class="eyebrow">Kapital · ${o.demo ? 'DEMO' : 'REAL'}</span>
          <div class="seg" role="group" aria-label="Dövr">${['1G', '1H', '1A', 'Hamısı'].map((p) => `<button data-period="${p}" aria-pressed="${state.period === p}">${p}</button>`).join('')}</div></div>
        <div class="row" style="align-items:flex-end;gap:16px;margin-top:10px"><span class="big mono">${money(o.equity)}</span>
          <span class="mono ${cls(change)}" style="font-size:15px;margin-bottom:6px">${change != null ? money(change, true) + ' bu dövrdə' : ''}</span></div>
        <div class="note">Balans ${money(o.balance)} · açıq nəticə <span class="${cls(o.equity - o.balance)}">${money(o.equity - o.balance, true)}</span></div>
        <div class="chart">${extruded(curve, 900, 230, { label: 'Kapital əyrisi', depth: 9 })}</div>
        <div class="chips3">${pchip('Bu gün', o.today)}${pchip('Bu həftə', o.week)}${pchip('30 gün', o.month)}</div>
      </section>
      <div class="stack" style="gap:20px">
        <section class="card slab">
          <div class="head"><div><h2>Bot indi</h2><p>${st.stale ? 'Cavab gəlmir — keşikçi yenidən başladacaq' : 'Hər dövrədə bazarı oxuyur, siqnalları zaman maşınından keçirir'}</p></div><span class="dot ${st.stale ? 'bad' : 'live'}"></span></div>
          <div class="grid g2k" style="gap:12px">
            <div class="kpi"><span class="l">Ürək döyüntüsü</span><span class="v mono" style="font-size:19px">${secs(st.heartbeat_seconds)}</span></div>
            <div class="kpi"><span class="l">Risk / ticarət</span><span class="v mono" style="font-size:19px">${num(o.risk_pct, 2)}%</span></div>
            <a class="kpi" href="#/firsatlar"><span class="l">Saxlanan fürsət (15 dəq)</span><span class="v mono" style="font-size:19px">${o.opportunities}</span></a>
            <a class="kpi" href="#/movqeler"><span class="l">Açıq mövqe</span><span class="v mono" style="font-size:19px">${o.positions.length}</span></a>
          </div>
          <hr class="sep"><div class="row">
            <button class="btn ${st.entries_paused ? 'primary' : ''}" data-cmd="${st.entries_paused ? 'resume' : 'pause'}">${icon(st.entries_paused ? 'play' : 'pause', 15)}${st.entries_paused ? 'Girişləri bərpa et' : 'Yeni girişləri saxla'}</button>
            <a class="btn ghost" href="#/axin">Axına bax →</a></div>
        </section>
        <section class="card">
          <div class="head"><div><h2>Risk kanalları</h2><p>Limit dolanda bot yeni əmr açmır</p></div></div>
          <div class="stack" style="gap:14px">${lm('Gündəlik zərər', lim.daily_used_pct || 0, lim.daily_pct)}${lm('Həftəlik zərər', lim.weekly_used_pct || 0, lim.weekly_pct)}</div>
        </section>
      </div>
    </div>
    <div class="grid g3" style="margin-top:20px">
      <section class="card span2">
        <div class="head"><div><h2>Proses qüllələri · son 60 dəq</h2><p>Hər mərhələyə neçə namizəd çatdı. Hündürlük loqarifmikdir; toxunun → Axın.</p></div><span class="tag">${pipe?.cycles ?? 0} dövrə</span></div>
        <div class="towers">${towers || '<div class="empty" style="flex:1">Məlumat yoxdur</div>'}</div>
      </section>
      <section class="card">
        <div class="head"><div><h2>Zaman maşını · 7 gün</h2><p>Buraxdığı əmrlərin proqnozu və real nəticəsi (orta R)</p></div><a class="btn sm" href="#/zaman">Aç</a></div>
        <div class="bars3d" style="height:150px">${tmBars.map(([l, v, c]) => `<div class="b"><span class="mono ${cls(v)}" style="font-size:12px;font-weight:600">${R(v)}</span>${isoBox(isNum(v) ? 6 + Math.abs(v) / tmMax * 90 : 3, isNum(v) ? c : 'grey', { d: 10, style: 'max-width:56px' })}<small>${l}</small></div>`).join('')}</div>
        <div class="row" style="margin-top:12px;gap:6px"><span class="tag">${sum.decisions || 0} qərar</span><span class="tag ok">${sum.opened || 0} buraxdı</span><span class="tag bad">${sum.skipped || 0} saxladı</span>${isNum(sum.wins) ? `<span class="tag">${sum.wins}/${sum.closed} udub</span>` : ''}</div>
      </section>
    </div>
    <div class="grid g2" style="margin-top:20px">
      <section class="card"><div class="head"><div><h2>Açıq mövqelər</h2><p>Kürə stopla hədəf arasında qiymətin yeridir</p></div><a class="btn sm" href="#/movqeler">Hamısı</a></div>${pos}</section>
      <section class="card"><div class="head"><div><h2>Son hadisələr</h2></div></div><div class="feed">${ev}</div></section>
    </div>`, sig);
}
function greeting() { const h = Number(new Date().toLocaleString('en-US', { hour: 'numeric', hour12: false, timeZone: TZ })); return h < 6 ? 'Gecəniz xeyir' : h < 12 ? 'Sabahınız xeyir' : h < 18 ? 'Günortanız xeyir' : 'Axşamınız xeyir'; }
function positionRail(p) {
  const lo = Math.min(p.sl ?? p.open_price, p.tp ?? p.open_price), hi = Math.max(p.sl ?? p.open_price, p.tp ?? p.open_price);
  const at = (v) => (hi > lo && isNum(v) ? clamp((v - lo) / (hi - lo), 0, 1) * 100 : 50);
  const buy = p.direction === 'buy';
  const marks = [[p.sl, 'stop'], [p.open_price, 'giriş'], [p.tp, 'hədəf']].filter(([v]) => isNum(v));
  return `<div class="posrow"><div class="row" style="gap:8px"><b>${esc(p.symbol)}</b>${side(p.direction)}<span class="note">${esc(p.strategy)}${p.plan ? ' · ' + esc(p.plan) : ''}</span></div>
    <span class="mono ${cls(p.profit)}" style="font-weight:600">${money(p.profit, true)}</span>
    <div class="rail" aria-label="Qiymət stopla hədəf arasında"><div class="bar" style="${buy ? '' : 'transform:rotateX(40deg) scaleX(-1)'}"></div>
      ${marks.map(([v, t]) => `<span class="mark" style="left:${at(v)}%"></span><small style="left:${at(v)}%">${t}</small>`).join('')}
      <span class="ball ${p.profit >= 0 ? 'up' : 'down'}" style="left:${at(p.current)}%"></span></div></div>`;
}

// ------------------------------------------------------------------ Axın
async function pageFlow() {
  const [f, pipe] = await Promise.all([api('/api/flow?minutes=' + state.flowMin), tryApi('/api/pipeline?minutes=60')]);
  const sig = JSON.stringify([f.updated_at, f.summary, pipe?.last_cycle, state.flowMin]);
  const stages = pipe?.stages || [];
  const maxH = Math.max(1, ...stages.map((s) => s.hour || 0));
  const ribbon = stages.map((s, i) => `<div class="st" title="${esc(s.text)}"><div class="nm">${i + 1}. ${esc(STAGE_SHORT[i] || s.name)}</div><div class="n">${s.hour ?? 0}</div>
      <div class="stop">${s.stopped_here ? s.stopped_here + ' dayandı' : s.last != null ? 'son dövrə ' + s.last : ''}</div><i class="fill" style="width:${((s.hour || 0) / maxH) * 100}%;background:${i >= 4 ? 'var(--lime)' : 'var(--line2)'}"></i></div>`).join('');
  const C = f.candidates.filter((c) => c.path.length > 1);
  const sm = f.summary;
  const opened = C.filter((c) => c.taken), held = C.filter((c) => !c.taken);
  // destinations: opened + each stopping stage
  const groups = [{ key: 'open', name: 'Açıldı', items: opened, open: true }];
  for (const [stage, name] of [[4, 'Zaman maşını saxladı'], [5, 'Risk saxladı'], [3, 'Yoxlama saxladı'], [6, 'Broker qəbul etmədi']]) {
    const items = held.filter((c) => c.stage === stage); if (items.length) groups.push({ key: 's' + stage, name, items, stage });
  }
  const dest = groups.map((g) => {
    const m = mean(g.items.map((c) => c.now_r));
    const verdict = g.open ? (m == null ? '' : m > 0 ? '<span class="tag ok">qazandırır</span>' : '<span class="tag bad">itirir</span>') : m == null ? '' : m <= 0 ? '<span class="tag ok">düz saxladı</span>' : '<span class="tag warn">qaçırılan hərəkət</span>';
    const top = [...g.items].sort((a, b) => (g.open ? b.age_minutes - a.age_minutes : b.now_r - a.now_r)).slice(0, g.open ? 3 : 1);
    return `<div class="dcard ${g.open ? 'open' : ''}" data-dest="${g.key}" data-n="${g.items.length}"><span class="t">${esc(g.name)} · ${g.items.length}</span>${verdict}
      <span class="s">sonra orta <b class="mono ${cls(m)}">${R(m)}</b>${g.open ? '' : ' (açılsaydı)'}</span>
      ${top.map((c) => `<span class="s" style="display:flex;gap:6px;align-items:center"><b>${esc(c.symbol)}</b>${side(c.direction)}<span>${esc(c.strategy)}</span><span class="mono ${cls(c.now_r)}" style="margin-left:auto">${R(c.now_r)}</span></span>`).join('')}</div>`;
  }).join('') || '<div class="empty">Bu müddətdə namizəd yoxdur</div>';
  // the result column: every candidate's R now, sorted
  const sorted = [...C].sort((a, b) => b.now_r - a.now_r);
  const maxAbs = Math.max(0.5, ...sorted.map((c) => Math.abs(c.now_r)));
  const column = sorted.slice(0, 90).map((c) => `<div class="cb ${c.now_r > 0 ? 'up' : 'down'} ${c.taken ? 'open' : ''}" style="width:${Math.max(2, (Math.abs(c.now_r) / maxAbs) * 50)}%" title="${esc(c.symbol)} ${esc(c.strategy)} ${R(c.now_r)}"></div>`).join('');
  const rows = [...f.candidates].reverse().slice(0, 25).map((c) => `<tr><td class="mono">${hm(c.time)}</td><td><b>${esc(c.symbol)}</b></td><td>${side(c.direction)}</td><td>${esc(c.strategy)}</td>
      <td>${c.taken ? '<span class="tag ok">açıldı</span>' : `<span class="tag ${c.stage === 4 ? 'warn' : ''}">${esc(STAGE_SHORT[c.stage])}</span>`}</td><td class="wrap">${esc(c.reason || '—')}</td>
      <td class="r mono ${cls(c.now_r)}">${R(c.now_r)}</td><td class="r mono up">${R(c.best_r)}</td><td class="r mono down">${R(c.worst_r)}</td></tr>`).join('');
  const drew = paint(`
    <div class="pagehead"><div><span class="eyebrow">Axın · real vaxt</span><h1>Siqnaldan əmrə qədər</h1>
      <p>Hər xətt bir namizəddir: siqnal anından sonra qiymətin getdiyi yol, R ilə (1R = onun stop məsafəsi). Ortada hamısının indiki nəticəsi, sağda kimin buraxıldığı və saxlananların sonra nə etdiyi.</p></div>
      <div class="seg" role="group" aria-label="Müddət">${[60, 120, 240].map((m) => `<button data-flowmin="${m}" aria-pressed="${state.flowMin === m}">${m / 60} saat</button>`).join('')}</div></div>
    <div class="ribbon">${ribbon}</div>
    ${f.extended_from ? `<div class="chip warn" style="margin:-8px 0 14px">Seçilən müddətdə namizəd az idi — son 7 günün namizədləri göstərilir (${dayHm(f.extended_from)}-dən)</div>` : ''}
    <div class="flowgrid" id="flowgrid">
      <section class="card field" style="overflow:hidden">
        <div class="head"><div><h2>Yollar sahəsi</h2><p>${sm.candidates} namizəd · ${sm.with_path} yolu görünür · qiymət <span data-since="${esc(f.updated_at || '')}">${ago(f.updated_at)}</span></p></div>
          <div class="legend"><span><i style="background:var(--lime-d)"></i>açılan</span><span><i style="background:var(--coral)"></i>zaman maşını saxladı</span><span><i style="background:#B8BFB6"></i>digər saxlanan</span><span><i style="background:rgba(77,115,0,.25);height:8px"></i>25–75%</span></div></div>
        <div style="position:relative">${flowField(C)}<div class="scan"></div></div>
      </section>
      <section class="card column" aria-label="Nəticə sütunu">
        <div class="pills"><span style="background:var(--lime-soft);color:var(--lime-deep)">▲ ${sm.up}</span><span style="background:var(--coral-soft);color:var(--coral-d)">▼ ${sm.down}</span></div>
        <div class="eyebrow" style="text-align:center;margin:10px 0 2px">Nəticə sütunu</div>
        <div class="cyl" id="cyl"><span class="axis"></span>${column || '<div class="empty">—</div>'}<span class="sheen"></span></div>
        <div class="row between note mono"><span>−${num(maxAbs, 1)}R</span><span>0</span><span>+${num(maxAbs, 1)}R</span></div>
      </section>
      <section class="card"><div class="head"><div><h2>Kim keçdi, kim qaldı</h2><p>Saxlananlar üçün: açılsaydı indi nə olardı</p></div></div><div class="dest" id="dest">${dest}</div></section>
      <svg class="links" id="links" aria-hidden="true"></svg>
    </div>
    <section class="card" style="margin-top:20px"><div class="head"><div><h2>Son namizədlər</h2><p>Hansı mərhələdə dayandı və niyə</p></div></div>
      <div class="tablebox"><table><thead><tr><th>Vaxt</th><th>Alət</th><th>Tərəf</th><th>Strategiya</th><th>Mərhələ</th><th>Səbəb</th><th class="r">İndi</th><th class="r">Ən yaxşı</th><th class="r">Ən pis</th></tr></thead><tbody>${rows || '<tr><td colspan="9"><div class="empty">Namizəd yoxdur</div></td></tr>'}</tbody></table></div></section>`, sig);
  if (drew) requestAnimationFrame(drawLinks);
}
function flowField(C) {
  const W = 780, H = 430, L = 44, T = 14, B = 30, Rr = 10;
  if (!C.length) return `<div class="empty" style="height:${H - 40}px;display:grid;place-items:center">Bu müddətdə yolu görünən namizəd yoxdur. Bazar bağlıdırsa və ya bot dayanıbsa, bura boş qalır.</div>`;
  const len = Math.min(120, Math.max(...C.map((c) => c.path.length)));
  const all = C.flatMap((c) => c.path);
  const top = Math.max(1.5, quant(all, 0.98)), bot = Math.min(-1.5, quant(all, 0.02));
  const x = (i) => L + (i / Math.max(1, len - 1)) * (W - L - Rr);
  const y = (v) => T + (1 - (clamp(v, bot, top) - bot) / (top - bot)) * (H - T - B);
  const bands = { p10: [], p25: [], p50: [], p75: [], p90: [] };
  for (let i = 0; i < len; i++) {
    const col = C.map((c) => c.path[i]).filter(isNum); if (col.length < Math.max(6, C.length * 0.3)) break;
    bands.p10.push(quant(col, 0.1)); bands.p25.push(quant(col, 0.25)); bands.p50.push(quant(col, 0.5)); bands.p75.push(quant(col, 0.75)); bands.p90.push(quant(col, 0.9));
  }
  const poly = (a, b) => a.length > 1 ? a.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('') + b.slice().reverse().map((v, i) => `L${x(b.length - 1 - i).toFixed(1)},${y(v).toFixed(1)}`).join('') + 'Z' : '';
  const line = (a) => a.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
  const grid = [];
  for (let r = Math.ceil(bot); r <= Math.floor(top); r++) grid.push(`<line x1="${L}" x2="${W - Rr}" y1="${y(r).toFixed(1)}" y2="${y(r).toFixed(1)}" stroke="${r === 0 ? 'rgba(19,25,21,.35)' : 'rgba(19,25,21,.07)'}" ${r === 1 ? 'stroke-dasharray="4 4" stroke="#4D7300"' : r === -1 ? 'stroke-dasharray="4 4" stroke="#C23E19"' : ''}/><text x="${L - 8}" y="${(y(r) + 4).toFixed(1)}" text-anchor="end" font-size="10" font-family="JetBrains Mono, ui-monospace, monospace" fill="#626C65">${r > 0 ? '+' : ''}${r}R</text>`);
  for (let m = 0; m <= len; m += 15) grid.push(`<line x1="${x(m).toFixed(1)}" x2="${x(m).toFixed(1)}" y1="${T}" y2="${H - B}" stroke="rgba(19,25,21,.05)"/><text x="${x(m).toFixed(1)}" y="${H - 10}" text-anchor="middle" font-size="10" font-family="JetBrains Mono, ui-monospace, monospace" fill="#98A099">${m}d</text>`);
  const order = [...C].sort((a, b) => (a.taken - b.taken) || ((a.stage === 4) - (b.stage === 4)));
  const paths = order.map((c) => {
    const d = c.path.slice(0, len).map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
    const st = c.taken ? 'stroke="#4D7300" stroke-width="2" opacity=".95"' : c.stage === 4 ? 'stroke="#F26A43" stroke-width="1.1" opacity=".45"' : 'stroke="#9AA29C" stroke-width="1" opacity=".3"';
    return `<path d="${d}" fill="none" ${st} pathLength="1" class="draw"/>`;
  }).join('');
  const dots = C.filter((c) => c.taken).slice(-6).map((c, k) => {
    const d = c.path.slice(0, len).map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
    return `<circle r="4" fill="#C6F432" stroke="#355000" stroke-width="1.5"><animateMotion dur="${5 + k}s" repeatCount="indefinite" path="${d}"/></circle>`;
  }).join('');
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Namizədlərin siqnaldan sonrakı yolları">
    <defs><filter id="sh" x="-5%" y="-5%" width="110%" height="120%"><feDropShadow dx="2" dy="4" stdDeviation="2" flood-color="#355000" flood-opacity=".25"/></filter></defs>
    ${grid.join('')}<path d="${poly(bands.p90, bands.p10)}" fill="rgba(198,244,50,.16)"/><path d="${poly(bands.p75, bands.p25)}" fill="rgba(77,115,0,.16)"/>
    ${paths}<path d="${line(bands.p50)}" fill="none" stroke="#131915" stroke-width="2.4" stroke-dasharray="6 4" filter="url(#sh)"/>${dots}
    <text x="${W - Rr}" y="${(y(1) - 6).toFixed(1)}" text-anchor="end" font-size="10" fill="#4D7300" font-weight="600">+1R</text></svg>`;
}
function drawLinks() {
  const g = $('#flowgrid'), svg = $('#links'), cyl = $('#cyl'); if (!g || !svg || !cyl || getComputedStyle(svg).display === 'none') return;
  const gr = g.getBoundingClientRect(), cr = cyl.getBoundingClientRect();
  const cards = $$('[data-dest]', g); const total = cards.reduce((a, c) => a + Number(c.dataset.n), 0) || 1;
  let yy = cr.top - gr.top + 10; const span = cr.height - 20;
  svg.setAttribute('viewBox', `0 0 ${gr.width} ${gr.height}`);
  svg.innerHTML = cards.map((c) => {
    const r = c.getBoundingClientRect(); const n = Number(c.dataset.n); const w = Math.max(2, Math.min(16, (n / total) * 40));
    const x1 = cr.right - gr.left, y1 = yy + (n / total) * span / 2; yy += (n / total) * span;
    const x2 = r.left - gr.left, y2 = r.top - gr.top + Math.min(24, r.height / 2);
    const open = c.dataset.dest === 'open'; const mx = (x1 + x2) / 2;
    return `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${open ? '#C6F432' : '#F26A43'}" stroke-opacity="${open ? .7 : .28}" stroke-width="${w.toFixed(1)}" stroke-linecap="butt"/>
      <path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${open ? '#4D7300' : '#C23E19'}" stroke-width="1.2" stroke-dasharray="3 9"><animate attributeName="stroke-dashoffset" values="24;0" dur="1.2s" repeatCount="indefinite"/></path>`;
  }).join('');
}
window.addEventListener('resize', () => { if (state.page === 'axin') drawLinks(); });
setInterval(() => { $$('[data-since]').forEach((el) => { if (el.dataset.since) el.textContent = ago(el.dataset.since); }); }, 1000);

// ------------------------------------------------------------------ Canlı (7/24)
const STAGE_COL = { 1: '#B8BFB6', 2: '#B8BFB6', 3: '#F0AE2E', 4: '#F26A43', 5: '#C23E19', 6: '#C23E19', 7: '#4D7300' };
async function pageLive() {
  const d = await api('/api/live');
  const L = d.live || {}; const threads = L.threads || []; const cyc = L.cycles || []; const syms = L.symbols || [];
  const sig = JSON.stringify([L.last_cycle, threads.length, L.market_updated_at, syms.map((x) => x.price), (d.candidates || []).length]);
  const reached = STAGES_ALL.map((_, i) => threads.filter((t) => t[1] >= i).length);
  const stopped = STAGES_ALL.map((_, i) => threads.filter((t) => t[1] === i).length);
  const open = Object.keys(L.groups_open || {}).length > 0 || syms.some((x) => x.open);
  const age = L.last_cycle_age; const dead = !isNum(age) || age > 300;
  const status = dead ? ['bad', 'Bot dövrə etmir', 'keşikçi yoxlayır'] : open ? ['ok', 'Bazar açıqdır — bot axtarır', Object.entries(L.groups_open || {}).map(([g, n]) => `${esc(g)} ${n}`).join(', ')] : ['warn', 'Bazar bağlıdır — bot gözləyir', 'dövrələr davam edir'];
  // ribbon with a per-cycle bar for every stage
  const nC = Math.max(1, cyc.slice(-60).length); const buckets = 20;
  const per = STAGES_ALL.map((_, i) => { const b = Array(buckets).fill(0); threads.forEach(([c, st]) => { if (st >= i) b[Math.min(buckets - 1, Math.floor(c / nC * buckets))]++; }); return b; });
  const mx = Math.max(1, reached[0]);
  const ribbon = STAGES_ALL.map((n, i) => { const sm = Math.max(1, ...per[i]);
    return `<div class="st"><div class="nm">${i + 1}. ${esc(n)}</div><div class="n">${reached[i]}</div><div class="stop" style="${stopped[i] && i < 7 ? '' : 'color:var(--lime-d)'}">${i === 7 ? 'mövqe' : stopped[i] ? stopped[i] + ' dayandı' : 'hamısı keçdi'}</div>
      <div style="display:flex;gap:2px;align-items:flex-end;height:18px;margin-top:6px">${per[i].map((v) => `<i style="flex:1;height:${3 + (v / sm) * 14}px;background:${i >= 4 ? 'var(--lime)' : '#D3D9CB'};border-radius:2px"></i>`).join('')}</div>
      <i class="fill" style="width:${(reached[i] / mx) * 100}%;background:${i >= 4 ? 'var(--lime)' : 'var(--line2)'}"></i></div>`; }).join('');
  // column
  const lmx = Math.log10(reached[0] + 1) || 1;
  const column = STAGES_ALL.map((n, i) => `<div class="stgslab" data-slab="${i}"><div style="width:${18 + (Math.log10(reached[i] + 1) / lmx) * 82}%" class="${i >= 4 ? 'lime' : ''}">${reached[i]}</div><span>${esc(n.toUpperCase())}</span></div>`).join('');
  // destination cards
  const cand = (d.candidates || []).filter((c) => { const t = when(c.time); return t && Date.now() - t < 3600e3; });
  const after = (fn) => mean(cand.filter(fn).map((c) => c.now_r).filter(isNum));
  const reasonsOf = (fn) => { const m = {}; cyc.forEach((c) => c.reasons.forEach((r) => { if (fn(r.reason)) m[r.reason] = (m[r.reason] || 0) + r.count; })); return Object.entries(m).sort((a, b) => b[1] - a[1]); };
  const stratReasons = (L.strategies || []).flatMap((x) => x.reasons.map((r) => r.reason));
  const filterReasons = reasonsOf((r) => !stratReasons.includes(r)).slice(0, 2).map((r) => r[0]);
  const tmReason = cand.find((c) => c.stage === 4)?.reason; const chReason = cand.find((c) => c.stage === 3)?.reason;
  const lastOpen = cand.filter((c) => c.taken).slice(-1)[0];
  const groups = [
    [7, 'Açıldı', lastOpen ? `${lastOpen.symbol} ${lastOpen.direction === 'buy' ? 'alış' : 'satış'} · ${lastOpen.strategy}` : 'bu saat əmr açılmayıb', after((c) => c.taken), true],
    [4, 'Zaman maşını saxladı', tmReason || 'gözlənti kifayət deyil', after((c) => c.stage === 4), false],
    [3, 'Yoxlama saxladı', chReason || 'taymfreym, keşikçi, korrelyasiya', after((c) => c.stage === 3), false],
    [2, 'Strategiya gözləyir', [...new Set(stratReasons)].slice(0, 2).join(' · ') || 'şərt yaranmayıb', null, false],
    [1, 'Filtrdə qaldı', filterReasons.join(' · ') || (open ? 'spred, sessiya, hərəkət' : 'qiymət gəlmir — bazar bağlı'), null, false]];
  const dest = groups.map(([st, name, why, m, isOpen]) => {
    const sp = Array(12).fill(0); threads.forEach(([c, s2]) => { if (s2 === st) sp[Math.min(11, Math.floor(c / nC * 12))]++; }); const sm = Math.max(1, ...sp);
    const verdict = m == null ? `<span style="display:flex;gap:2px;align-items:flex-end;height:20px">${sp.map((v) => `<i style="width:5px;height:${3 + (v / sm) * 16}px;border-radius:2px;background:${isOpen ? 'var(--lime-d)' : '#C9D0BF'}"></i>`).join('')}</span>`
      : isOpen ? (m > 0 ? '<span class="tag ok">qazandırır</span>' : '<span class="tag bad">itirir</span>') : m <= 0 ? '<span class="tag ok">düz qərar</span>' : '<span class="tag warn">qaçırılan hərəkət</span>';
    return `<div class="dcard ${isOpen ? 'open' : ''}" data-dest="${st}" data-n="${stopped[st]}"><span class="t">${esc(name)} · ${stopped[st]}</span>${verdict}<span class="s">${esc(why)}</span>
      ${m != null ? `<span class="s">sonra: <b class="mono ${cls(m)}">${isOpen ? R(m) + ' indi' : 'açılsaydı ' + R(m)}</b></span>` : ''}</div>`;
  }).join('');
  const lanes = syms.map(laneHtml).join('') || '<div class="empty">Bazar faylı hələ yazılmayıb</div>';
  const strat = (L.strategies || []).map((x) => `<div class="sline"><b>${esc(x.name)}</b><span>${x.reasons.map((r) => `<span class="tag">${esc(r.reason)} ×${r.count}</span>`).join(' ') || '<span class="tag ok">siqnal var</span>'}</span></div>`).join('')
    || `<div class="empty">${open ? 'Son dövrədə məlumat yoxdur' : 'Bazar bağlı olduğu üçün strategiyalar işləmir; açılan kimi burada görünəcək.'}</div>`;
  const lastReasons = cyc.length ? cyc[cyc.length - 1].reasons : [];
  const drew = paint(`
    <div class="pagehead"><div><span class="eyebrow">Canlı · 7/24</span><h1>Bot indi nə edir</h1><p style="max-width:560px">Hər skan dövrəsində hər alət bir sap kimi soldan axır. Harada dayandısa, ayrılıb düşür; sona çatan yaşıl sap mövqedir. Ticarət olmasa da, bazar bağlı olsa da bot dövrə edir.</p></div>
      <div class="row" style="gap:12px"><div class="card" style="padding:12px 16px;display:flex;gap:12px;align-items:center"><span class="beacon ${status[0]}"><i></i></span><div><b>${status[1]}</b>
        <div class="note">${L.cycle_number ? 'dövrə #' + Number(L.cycle_number).toLocaleString('az') + ' · ' : ''}son dövrə <b data-since="${esc(L.last_cycle || '')}">${ago(L.last_cycle)}</b>${L.interval_seconds ? ' · hər ~' + secs(L.interval_seconds) : ''}${status[2] ? ' · ' + status[2] : ''}</div></div></div>
        <div class="card" style="padding:12px 18px;text-align:right"><div class="mono" style="font-size:24px;font-weight:600" data-clock>${clock()}</div><div class="note">Bakı vaxtı</div></div></div></div>
    <div class="ribbon">${ribbon}</div>
    <div class="flowgrid live" id="livegrid">
      <section class="card field" style="overflow:hidden"><div class="head"><div><h2>Dövrə axını · son 60 dəqiqə</h2><p>${threads.length} sap = ${nC} dövrə × alətlər · son dövrələr parlaq</p></div>
        <div class="legend"><span><i style="background:var(--lime-d)"></i>mövqeyə çatdı</span><span><i style="background:var(--coral)"></i>zaman maşını</span><span><i style="background:var(--warn)"></i>yoxlama</span><span><i style="background:#B8BFB6"></i>filtr / strategiya</span></div></div>
        <div style="position:relative">${funnelField(threads, reached, nC)}<div class="scan"></div></div></section>
      <section class="card column slabs" aria-label="Mərhələ sütunu"><div class="eyebrow" style="text-align:center;margin-bottom:6px">Mərhələ sütunu</div><div class="slabwrap">${column}<span class="sheen"></span></div></section>
      <div class="linkcol"><svg id="livelinks" aria-hidden="true"></svg></div>
      <section class="card"><div class="head"><div><h2>Hara getdilər</h2><p>Son 60 dəqiqə · saxlananlar üçün: açılsaydı nə olardı</p></div></div><div class="dest">${dest}</div></section>
    </div>
    <section class="card" style="margin-top:20px"><div class="head"><div><h2>Nəbz axını</h2><p>Hər dövrədə neçə alət yoxlandı, filtrdən keçdi və siqnal verdi</p>${lastReasons.length ? `<div class="row" style="gap:5px;margin-top:8px"><span class="note">Son dövrəni dayandıran:</span>${lastReasons.map((r) => `<span class="tag warn">${esc(r.reason)} ×${r.count}</span>`).join('')}</div>` : ''}</div>
      <div class="legend"><span><i style="background:#D7DCCF;height:8px"></i>yoxlanan</span><span><i style="background:var(--lime);height:8px"></i>filtrdən keçən</span><span><i style="background:var(--lime-d);height:8px"></i>siqnal</span><span><i style="background:var(--ink);height:8px;width:8px;border-radius:50%"></i>əmr</span></div></div>${pulseStream(cyc)}</section>
    <div class="grid" style="grid-template-columns:minmax(0,2.2fr) minmax(0,1fr);margin-top:20px" id="livebottom">
      <div class="stack" style="gap:14px"><div class="row between"><h2>Alətlər indi</h2><span class="note">qiymət <span data-since="${esc(L.market_updated_at || '')}">${ago(L.market_updated_at)}</span></span></div><div class="lanes">${lanes}</div></div>
      <section class="card"><div class="head"><div><h2>Strategiyalar nə gözləyir</h2><p>Son dövrə</p></div></div>${strat}</section>
    </div>`, sig);
  if (drew) requestAnimationFrame(drawLiveLinks);
}
const STAGES_ALL = ['Bazar', 'Filtr', 'Strategiya', 'Yoxlama', 'Zaman maşını', 'Risk', 'Əmr', 'İdarə'];
const clock = () => new Date().toLocaleTimeString('az', { hour: '2-digit', minute: '2-digit', second: '2-digit', timeZone: TZ, hour12: false });
function funnelField(threads, reached, nC) {
  const W = 780, H = 560, L = 16, T = 70, B = 46, Rr = 30;
  if (!threads.length) return `<div class="empty" style="height:${H - 60}px;display:grid;place-items:center">Son bir saatda dövrə yazılmayıb — bot işləmir və ya yenicə başlayıb</div>`;
  const lane = (i) => L + 40 + i * (W - L - Rr - 40) / 7;
  const mid = (T + H - B) / 2, half = (H - B - T) / 2 - 18;
  const hw = reached.map((r) => half * Math.max(0.07, Math.pow(r / Math.max(1, reached[0]), 0.6)));
  const hash = (a, b) => { let h = (a * 73856093) ^ (b * 19349663); h = (h ^ (h >>> 13)) * 1274126177; return ((h ^ (h >>> 16)) >>> 0) / 4294967295; };
  const order = threads.map((t, k) => [hash(t[0] + 1, k + 7), k]).sort((a, b) => a[0] - b[0]);
  const rank = new Array(threads.length); order.forEach(([, k], j) => { rank[k] = threads.length > 1 ? (j / (threads.length - 1)) * 2 - 1 : 0; });
  const out = [];
  out.push(`<rect x="${lane(1) - 10}" y="${T - 24}" width="${lane(7) - lane(1) + 30}" height="22" rx="8" fill="rgba(242,106,67,.07)"/><rect x="${lane(1) - 10}" y="${H - B + 2}" width="${lane(7) - lane(1) + 30}" height="22" rx="8" fill="rgba(242,106,67,.07)"/>
    <text x="${lane(1)}" y="${T - 8}" font-size="10" fill="#C23E19" font-weight="600" font-family="Inter, sans-serif">↑ saxlananlar düşür</text><text x="${lane(1)}" y="${H - B + 17}" font-size="10" fill="#C23E19" font-weight="600" font-family="Inter, sans-serif">↓ saxlananlar düşür</text>`);
  STAGES_ALL.forEach((n, i) => { const x = lane(i); out.push(`<line x1="${x}" x2="${x}" y1="${T}" y2="${H - B}" stroke="rgba(19,25,21,.07)" stroke-dasharray="3 5"/><text x="${x}" y="${T - 44}" text-anchor="middle" font-size="9.5" font-weight="600" fill="#626C65" font-family="Inter, sans-serif" letter-spacing=".04em">${esc(n.toUpperCase())}</text><text x="${x}" y="${T - 30}" text-anchor="middle" font-size="12" font-weight="600" fill="#131915" font-family="JetBrains Mono, monospace">${reached[i]}</text>`); });
  const items = threads.map(([c, st], k) => {
    const r = rank[k]; const pts = [[L, mid + r * half]];
    for (let i = 0; i <= Math.min(st, 7); i++) pts.push([lane(i), mid + r * hw[i]]);
    let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
    for (let j = 1; j < pts.length; j++) { const [x0, y0] = pts[j - 1], [x1, y1] = pts[j], mx = (x0 + x1) / 2; d += ` C${mx.toFixed(1)},${y0.toFixed(1)} ${mx.toFixed(1)},${y1.toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)}`; }
    if (st >= 7) d += ` C${(lane(7) + 30).toFixed(1)},${pts.at(-1)[1].toFixed(1)} ${W - Rr - 20},${(mid + r * 4).toFixed(1)} ${W - Rr},${(mid + r * 4).toFixed(1)}`;
    else { const [x0, y0] = pts.at(-1); const up = r < 0; const yz = up ? T + 6 : H - B - 6; d += ` C${(x0 + 28).toFixed(1)},${y0.toFixed(1)} ${(x0 + 34).toFixed(1)},${(yz + (up ? 12 : -12)).toFixed(1)} ${(x0 + 44).toFixed(1)},${yz}`; }
    return { c, st, d };
  }).sort((a, b) => (a.st === 7) - (b.st === 7) || a.st - b.st);
  const recentFrom = nC - 4; let dots = 0;
  items.forEach(({ c, st, d }) => {
    const recent = c >= recentFrom; let op = st === 7 ? 0.9 : st >= 3 ? 0.5 : 0.2; if (recent) op = Math.min(1, op + 0.35);
    out.push(`<path d="${d}" fill="none" stroke="${STAGE_COL[Math.min(7, st)] || '#B8BFB6'}" stroke-opacity="${op}" stroke-width="${st === 7 ? 2 : st >= 3 ? 1 : 0.8}" pathLength="1" class="thread" style="animation-delay:${((c % 20) * 0.4).toFixed(1)}s"/>`);
    if ((recent || st === 7) && dots < 40) { dots++; out.push(`<circle r="${st === 7 ? 3.6 : 2.4}" fill="${st === 7 ? '#C6F432' : STAGE_COL[st]}" stroke="${st === 7 ? '#131915' : 'none'}" stroke-width="1.2"><animateMotion dur="${(5 + (c % 4) * 0.5).toFixed(1)}s" begin="${((c % 6) * 0.8).toFixed(1)}s" repeatCount="indefinite" path="${d}"/></circle>`); }
  });
  STAGES_ALL.forEach((_, i) => { const x = lane(i), h = hw[i] * 2 + 10;
    out.push(`<rect x="${x - 6}" y="${(mid - h / 2 + 3).toFixed(1)}" width="12" height="${h.toFixed(1)}" rx="6" fill="rgba(19,25,21,.12)" transform="translate(2 2)"/><rect x="${x - 6}" y="${(mid - h / 2).toFixed(1)}" width="12" height="${h.toFixed(1)}" rx="6" fill="url(#${i >= 4 ? 'gl' : 'gg'})" stroke="rgba(19,25,21,.25)"/><rect x="${x - 3}" y="${(mid - h / 2 + 4).toFixed(1)}" width="3" height="${Math.max(2, h - 8).toFixed(1)}" rx="1.5" fill="#fff" opacity=".75"/>`); });
  out.push(`<rect x="${W - Rr - 2}" y="${mid - 26}" width="8" height="52" rx="4" fill="#4D7300"/><text x="${W - Rr + 2}" y="${mid - 34}" font-size="11" font-weight="700" fill="#4D7300" font-family="Inter, sans-serif" text-anchor="middle">mövqe</text>`);
  return `<svg viewBox="0 0 ${W} ${H}" style="display:block;width:100%;height:auto" role="img" aria-label="Son bir saatın dövrə axını"><defs><linearGradient id="gl" x1="0" x2="1"><stop offset="0" stop-color="#E4FF8A"/><stop offset=".6" stop-color="#C6F432"/><stop offset="1" stop-color="#8DB30E"/></linearGradient><linearGradient id="gg" x1="0" x2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".6" stop-color="#EEF1E8"/><stop offset="1" stop-color="#C9D0BF"/></linearGradient></defs>${out.join('')}</svg>`;
}
function pulseStream(cyc) {
  const W = 1300, H = 230, Lp = 10, base = H - 30;
  if (cyc.length < 2) return '<div class="empty">Son bir saatda dövrə yoxdur</div>';
  const n = cyc.length, mxv = Math.max(1, ...cyc.map((c) => c.scanned)), sc = (base - 30) / mxv;
  const x = (i) => Lp + (i / (n - 1)) * (W - Lp - 70);
  const line = (vals) => vals.map((v, i) => [x(i), base - v * sc]).reduce((d, [px, py], i, a) => (i ? d + ` C${((a[i - 1][0] + px) / 2).toFixed(1)},${a[i - 1][1].toFixed(1)} ${((a[i - 1][0] + px) / 2).toFixed(1)},${py.toFixed(1)} ${px.toFixed(1)},${py.toFixed(1)}` : `M${px.toFixed(1)},${py.toFixed(1)}`), '');
  const out = [];
  [[cyc.map((c) => c.scanned), '#EEF1E8', '#DCE1D4'], [cyc.map((c) => c.filtered), '#C6F432', '#93BA14'], [cyc.map((c) => Math.min(c.signals, Math.max(c.filtered, c.signals))), '#4D7300', '#2C4000']].forEach(([vals, fill, side]) => {
    const d = line(vals); const area = `${d} L${x(n - 1).toFixed(1)},${base} L${x(0).toFixed(1)},${base} Z`;
    for (let k = 6; k >= 1; k--) out.push(`<path d="${area}" transform="translate(${k} ${(k * 0.6).toFixed(1)})" fill="${side}" opacity="${(0.12 + (0.1 * (6 - k)) / 6).toFixed(2)}"/>`);
    out.push(`<path d="${area}" fill="${fill}" opacity=".95"/><path d="${d}" fill="none" stroke="rgba(19,25,21,.35)" stroke-width="1"/>`);
  });
  cyc.forEach((c, i) => { if (c.orders) out.push(`<circle cx="${x(i).toFixed(1)}" cy="${(base - c.signals * sc - 12).toFixed(1)}" r="5" fill="#131915"/><text x="${x(i).toFixed(1)}" y="${(base - c.signals * sc - 20).toFixed(1)}" text-anchor="middle" font-size="10" font-weight="600" fill="#131915" font-family="Inter, sans-serif">əmr</text>`); });
  const t0 = when(cyc[0].time), t1 = when(cyc[n - 1].time);
  [0, 0.25, 0.5, 0.75, 1].forEach((f) => { const t = new Date(t0.getTime() + (t1 - t0) * f); out.push(`<text x="${(Lp + f * (W - Lp - 70)).toFixed(1)}" y="${H - 8}" text-anchor="${f === 0 ? 'start' : f === 1 ? 'end' : 'middle'}" font-size="10" fill="#98A099" font-family="JetBrains Mono, monospace">${f === 1 ? 'indi' : hm(t)}</text>`); });
  const nx = x(n - 1);
  out.push(`<line x1="${nx}" x2="${nx}" y1="10" y2="${base}" stroke="#131915" stroke-dasharray="2 3"/><circle cx="${nx}" cy="${(base - cyc[n - 1].filtered * sc).toFixed(1)}" r="6" fill="#C6F432" stroke="#131915" stroke-width="1.5"><animate attributeName="r" values="5;8;5" dur="1.2s" repeatCount="indefinite"/></circle>
    <rect x="${nx - 108}" y="14" width="96" height="22" rx="6" fill="#131915"/><text x="${nx - 60}" y="29" text-anchor="middle" font-size="11" fill="#fff" font-family="JetBrains Mono, monospace" data-since="${esc(cyc[n - 1].time)}">${ago(cyc[n - 1].time)}</text>`);
  return `<svg viewBox="0 0 ${W} ${H}" style="display:block;width:100%;height:auto" role="img" aria-label="Son bir saatın nəbzi">${out.join('')}</svg>`;
}
function laneHtml(x) {
  const c = x.closes || []; let spark = '';
  if (c.length > 1) {
    const lo = Math.min(...c), hi = Math.max(...c); const w = 240, h = 54; const sp = hi - lo || 1;
    const d = c.map((v, i) => `${i ? 'L' : 'M'}${((i / (c.length - 1)) * w).toFixed(1)},${(4 + (1 - (v - lo) / sp) * (h - 8)).toFixed(1)}`).join('');
    const col = !x.open ? '#9AA29C' : (x.change_pct ?? 0) >= 0 ? '#4D7300' : '#C23E19';
    spark = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" aria-hidden="true"><path d="${d}L${w},${h}L0,${h}Z" fill="${col}" opacity=".08"/><path d="${d}" fill="none" stroke="rgba(19,25,21,.12)" stroke-width="3" transform="translate(1.5 2.5)"/><path d="${d}" fill="none" stroke="${col}" stroke-width="1.8"/></svg>`;
  }
  const tm = x.time_machine || {};
  const chip = (sd, l) => { const v = tm[sd] ? tm[sd].plan_r ?? tm[sd].expectancy_r : null; return tm[sd] ? `<span class="tag ${tm[sd].opens ? 'ok' : isNum(v) && v < 0 ? 'bad' : ''}" title="${esc(tm[sd].choice || '')}">${l} ${R(v)}</span>` : ''; };
  return `<div class="lane ${x.open ? 'open' : 'closed'}"><div class="row between" style="flex-wrap:nowrap"><div class="row" style="gap:7px"><span class="dot ${x.open ? 'live' : 'warn'}"></span><b>${esc(x.symbol)}</b></div><span class="mono" style="font-weight:600">${num(x.price, x.digits)}</span></div>
    <div class="row between note"><span>${x.open ? 'açıq' : `bağlı · son şam ${secs((x.bar_age_minutes || 0) * 60)} əvvəl`}${isNum(x.spread) ? ` · spred ${num(x.spread, x.digits)}` : ''}</span><span class="mono ${cls(x.change_pct)}">${isNum(x.change_pct) ? (x.change_pct > 0 ? '+' : '') + num(x.change_pct, 2) + '% · 2 saatda' : ''}</span></div>
    ${spark}<div class="row" style="gap:5px">${chip('buy', 'Alış')}${chip('sell', 'Satış')}${x.signals ? `<span class="tag sky">${x.signals} siqnal</span>` : ''}</div></div>`;
}
function drawLiveLinks() {
  const g = $('#livegrid'), svg = $('#livelinks'); if (!g || !svg || getComputedStyle(svg.parentElement).display === 'none') return;
  const box = svg.parentElement.getBoundingClientRect(); svg.setAttribute('viewBox', `0 0 ${box.width} ${box.height}`);
  const cards = $$('[data-dest]', g); const tot = cards.reduce((a, c) => a + Number(c.dataset.n), 0) || 1;
  svg.innerHTML = cards.map((c) => {
    const st = Number(c.dataset.dest); const slab = $(`[data-slab="${st}"] > div`, g); if (!slab) return '';
    const a = slab.getBoundingClientRect(), r = c.getBoundingClientRect();
    const y1 = a.top + a.height / 2 - box.top, y2 = r.top + Math.min(26, r.height / 2) - box.top, w = Math.max(2.5, Math.min(12, (Number(c.dataset.n) / tot) * 36));
    const [col, op, dc] = st === 7 ? ['#C6F432', 0.8, '#4D7300'] : st === 4 ? ['#F26A43', 0.35, '#C23E19'] : st === 3 ? ['#F0AE2E', 0.35, '#8F5D00'] : ['#B8BFB6', 0.5, '#626C65'];
    const d = `M0,${y1.toFixed(1)} C${box.width / 2},${y1.toFixed(1)} ${box.width / 2},${y2.toFixed(1)} ${box.width},${y2.toFixed(1)}`;
    return `<path d="${d}" fill="none" stroke="${col}" stroke-opacity="${op}" stroke-width="${w.toFixed(1)}"/><path d="${d}" fill="none" stroke="${dc}" stroke-width="1.1" stroke-dasharray="3 9"><animate attributeName="stroke-dashoffset" values="24;0" dur="1.2s" repeatCount="indefinite"/></path>`;
  }).join('');
}
window.addEventListener('resize', () => { if (state.page === 'canli') drawLiveLinks(); });
setInterval(() => { $$('[data-clock]').forEach((el) => { el.textContent = clock(); }); }, 1000);

// ------------------------------------------------------------------ Hakim (shadow decision layer)
const WITNESS = [
  ['Zaman maşını', '#3E7BFA', 'oxşar anların orta R-i'], ['Xərc', '#626C65', 'spred + sürüşmə / stop'], ['Xəbərlər', '#C23E19', 'növbəti və son xəbər'],
  ['Qrafik', '#E9A21B', 'indiki M15 qurğuları'], ['Canlı nəticə', '#4D7300', 'bu strategiya, bu alət']];
async function pageHakim() {
  const d = await api('/api/hakim?hours=' + (state.hakimHours || 24));
  const items = d.items || []; const last = items.at(-1);
  const sig = JSON.stringify([items.length, last?.time, state.hakimHours]);
  const sm = d.summary || {}; const oc = d.outcomes || {};
  const wval = (row, name) => { const w = (row?.witnesses || []).find((x) => x.name === name); return w ? w.r : null; };
  const series = (name) => items.slice(-60).map((r) => { const v = wval(r, name); if (name === 'Xərc') return (r.hakim?.dropped?.cost || 0) / 80; return isNum(v) ? v : 0; });
  const cards = WITNESS.map(([name, col, sub], i) => ({ name, col, sub, i, vals: series(name), now: name === 'Xərc' ? (last?.hakim?.dropped?.cost ?? null) : wval(last, name), say: (last?.witnesses || []).find((x) => x.name === name)?.say || '—' }));
  const cell = last?.hakim?.cell || {};
  const feats = [
    ['Orta gözlənti', last?.tm?.expectancy_r, (v) => R(v, 3), [0]], ['Ehtiyatlı hesab', cell.cautious_r, (v) => R(v, 3), [0]],
    ['Xərc payı', cell.cost_ratio, (v) => pct(v), [1]], ['Qalan variant', last?.hakim?.dropped ? 80 - Object.values(last.hakim.dropped).reduce((a, b) => a + b, 0) : null, (v) => v + '/80', [0, 1, 2]],
    ['Xəbərə qalan', null, () => ((last?.witnesses || []).find((x) => x.name === 'Xəbərlər')?.say || '').match(/(\d+) dəq sonra/)?.[1] + ' dəq', [2]],
    ['Qurğular', wval(last, 'Qrafik'), (v) => R(v, 3), [3]], ['Canlı R', wval(last, 'Canlı nəticə'), (v) => R(v, 3), [4]],
    ['Stop', cell.stop_name, (v) => v, [0, 2]], ['Hədəf', cell.ratio, (v) => v + '×', [0]], ['Vaxt', cell.minutes, (v) => v + ' dəq', [0, 2]],
    ['Yekun', last?.hakim?.edge_r, (v) => R(v, 3), [0, 1, 2, 3, 4]]];
  const W = 1300, H = 560, cardW = 230, cardH = 64, gap = (H - 40 - cardH * 5) / 4;
  const spineX = 560, cx = 1000, cy = 290, rad = 230;
  const cy0 = (i) => 20 + i * (cardH + gap) + cardH / 2;
  const fy = (j) => 40 + j * ((H - 80) / (feats.length - 1));
  let svg = '';
  cards.forEach((c) => {
    const y = cy0(c.i) - cardH / 2; const v = c.vals; const lo = Math.min(0, ...v), hi = Math.max(0.0001, ...v);
    const sp = v.length > 1 ? v.map((x, k) => `${k ? 'L' : 'M'}${(14 + (k / (v.length - 1)) * (cardW - 28)).toFixed(1)},${(y + cardH - 8 - ((x - lo) / (hi - lo || 1)) * 24).toFixed(1)}`).join('') : '';
    svg += `<g><rect x="4" y="${y}" width="${cardW}" height="${cardH}" rx="10" fill="#fff" stroke="rgba(19,25,21,.14)"/><rect x="4" y="${y}" width="4" height="${cardH}" rx="2" fill="${c.col}"/>
      <text x="16" y="${y + 18}" font-size="11" font-weight="700" fill="${c.col}" font-family="Inter, sans-serif" letter-spacing=".04em">${esc(c.name.toUpperCase())}</text>
      <text x="16" y="${y + 31}" font-size="9.5" fill="#98A099" font-family="Inter, sans-serif">${esc(c.sub)}</text>
      <text x="${cardW - 6}" y="${y + 20}" text-anchor="end" font-size="15" font-weight="700" fill="#131915" font-family="JetBrains Mono, monospace">${c.name === 'Xərc' ? (isNum(c.now) ? c.now : '–') : isNum(c.now) ? (c.now > 0 ? '+' : '') + c.now.toFixed(2) : '–'}</text>
      ${sp ? `<path d="${sp} L${cardW - 14},${y + cardH - 8} L14,${y + cardH - 8} Z" fill="${c.col}" opacity=".1"/><path d="${sp}" fill="none" stroke="${c.col}" stroke-width="1.6"/>` : ''}<title>${esc(c.say)}</title></g>`;
  });
  feats.forEach(([name, , , src], j) => src.forEach((ci) => {
    const x1 = cardW + 4, y1 = cy0(ci), x2 = spineX, y2 = fy(j), mx = (x1 + x2) / 2, col = cards[ci].col;
    const path = `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`;
    svg += `<path d="${path}" fill="none" stroke="${col}" stroke-opacity=".35" stroke-width="1.2"/><circle r="3" fill="${col}"><animateMotion dur="${(3 + ((j + ci) % 4) * 0.7).toFixed(1)}s" begin="${((j * 0.37 + ci * 0.21) % 3).toFixed(2)}s" repeatCount="indefinite" path="${path}"/></circle>`;
  }));
  for (let k = 0; k < 44; k++) svg += `<circle cx="${spineX}" cy="${(30 + k * ((H - 60) / 43)).toFixed(1)}" r="2.6" fill="#3E7BFA" opacity=".55"/>`;
  feats.forEach(([name, v, f], j) => {
    const y = fy(j); const val = name === 'Xəbərə qalan' ? (f() && !String(f()).startsWith('undefined') ? f() : '–') : v == null ? '–' : f(v);
    for (let q = 0; q < 4; q++) {
      const ang = Math.PI * (0.62 + ((j * 4 + q) / (feats.length * 4)) * 0.76); const ex = cx + Math.cos(ang) * rad * (0.86 + (q % 2) * 0.12), ey = cy - Math.sin(ang - Math.PI / 2) * 0 + (y - cy) * 0.55 + Math.sin((j + q) * 1.3) * 30;
      const path = `M${spineX},${y} C${spineX + 150},${y} ${ex - 150},${ey.toFixed(1)} ${ex.toFixed(1)},${ey.toFixed(1)}`;
      svg += `<path d="${path}" fill="none" stroke="#E07A2F" stroke-opacity=".22" stroke-width="1"/>${q === 0 ? `<circle r="2.6" fill="#E07A2F"><animateMotion dur="${(4 + (j % 3)).toFixed(1)}s" begin="${(j * 0.3).toFixed(1)}s" repeatCount="indefinite" path="${path}"/></circle>` : ''}`;
    }
    const key = name === 'Yekun';
    svg += `<circle cx="${spineX}" cy="${y}" r="${key ? 7 : 5.5}" fill="${key ? '#C6F432' : '#E07A2F'}" stroke="#131915" stroke-width="${key ? 1.6 : 0}"/>
      <rect x="${spineX + 10}" y="${y - 11}" width="${Math.max(80, (name.length + String(val).length) * 6.4 + 18)}" height="22" rx="6" fill="rgba(255,255,255,.9)"/>
      <text x="${spineX + 16}" y="${y + 4}" font-size="10" font-weight="600" fill="#626C65" font-family="Inter, sans-serif">${esc(name.toUpperCase())} <tspan font-family="JetBrains Mono, monospace" fill="#131915" font-weight="700">${esc(String(val))}</tspan></text>`;
  });
  const edge = last?.hakim?.edge_r; const minE = d.min_edge_r ?? 0.02; const open = last?.hakim?.action === 'open';
  const charge = isNum(edge) ? clamp((edge + 0.1) / 0.25, 0.03, 1) : 0.1;
  // lanes: last hours per symbol, Hakim diamond, time machine tick
  const t1 = Date.now(), t0 = t1 - (state.hakimHours || 24) * 3600e3;
  const syms = sm.symbols || [];
  const lanes = syms.map((s) => {
    const rows = items.filter((r) => r.symbol === s);
    const marks = rows.map((r) => { const t = when(r.time)?.getTime(); if (!t) return ''; const x = ((t - t0) / (t1 - t0)) * 100;
      const h = r.hakim?.action === 'open', tm = (r.tm?.action === 'open' || r.tm?.action === 'levels');
      return `<i class="tick ${tm ? 'tmopen' : ''}" style="left:${x.toFixed(2)}%" title="${esc(hm(r.time))} zaman maşını: ${tm ? 'açdı' : 'saxladı'}"></i>${h ? `<i class="dia" style="left:${x.toFixed(2)}%" title="${esc(hm(r.time) + ' Hakim: aç · ' + (r.hakim?.reason || ''))}"></i>` : ''}`; }).join('');
    return `<div class="lanerow"><span>${esc(s)}</span><div class="track ${rows.some((r) => r.hakim?.action === 'open') ? 'lime' : ''}">${marks}</div><b class="mono">${rows.length}</b></div>`;
  }).join('') || '<div class="empty">Hələ qərar yoxdur. Hakim yalnız zaman maşınına çatan namizədlərdə danışır.</div>';
  const rows = items.slice(-20).reverse().map((r) => `<tr><td class="mono">${dayHm(r.time)}</td><td><b>${esc(r.symbol)}</b></td><td>${side(r.direction)}</td><td>${esc(r.strategy_label || r.strategy)}</td>
      <td>${(r.tm?.action === 'open' || r.tm?.action === 'levels') ? '<span class="tag ok">açdı</span>' : '<span class="tag">saxladı</span>'}</td>
      <td>${r.hakim?.action === 'open' ? '<span class="tag ink">açardı</span>' : '<span class="tag bad">saxlayardı</span>'}${r.agree ? '' : ' <span class="tag warn">fərqli</span>'}</td>
      <td class="r mono ${cls(r.hakim?.edge_r)}">${R(r.hakim?.edge_r, 3)}</td><td class="r mono ${cls(r.outcome?.hakim)}">${R(r.outcome?.hakim)}</td><td class="r mono ${cls(r.outcome?.tm)}">${R(r.outcome?.tm)}</td><td class="wrap">${esc(r.hakim?.reason || '')}</td></tr>`).join('');
  const drew = paint(`
    <div class="pagehead"><div><span class="eyebrow">Hakim · ${d.shadow ? 'kölgə rejimi' : 'qərar verir'}</span><h1>Şahidlər danışır, Hakim qərar verir</h1>
      <p style="max-width:640px">Hər namizəddə zaman maşını, xərc, xəbərlər, qrafik qurğuları və canlı nəticə öz fikrini R ilə deyir. Hakim zaman maşınının 80 variantını ehtiyatlı hesabla qiymətləndirir, xərci böyük və xəbərə toqquşan variantları atır, qalanını şahidlərlə birləşdirir. ${d.shadow ? 'İndi yalnız yazır — qərarı hələ zaman maşını verir.' : ''}</p></div>
      <div class="seg">${[6, 24, 72].map((h) => `<button data-hakimh="${h}" aria-pressed="${(state.hakimHours || 24) === h}">${h} saat</button>`).join('')}</div></div>
    <section class="card hakimscene">
      <div class="charge"><div class="eyebrow">Qərar gücü</div><div class="meter ${open ? '' : 'bad'}" style="height:10px;margin:8px 0"><i style="width:${(charge * 100).toFixed(0)}%"></i></div>
        <div class="row between"><span class="note">${last ? esc(last.symbol + ' ' + (last.direction === 'buy' ? 'alış' : 'satış')) + ' · ' + hm(last.time) : '—'}</span><b class="mono ${open ? 'up' : 'down'}" style="font-size:22px">${R(edge, 3)}</b></div>
        <div class="note">${last ? (open ? 'açardı' : 'saxlayardı') + ` · hədd ${R(minE, 2)}` : 'hələ qərar yoxdur'}</div></div>
      <div class="scenewrap"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" class="scene" role="img" aria-label="Şahidlərdən Hakimə axın">${svg}</svg>
        <canvas id="core" aria-hidden="true"></canvas></div>
      <div class="lanes2"><div class="row between note" style="margin-bottom:6px"><b style="color:var(--ink)">ALƏTLƏR · son ${state.hakimHours || 24} saat</b><span>│ zaman maşınının qərarı · ◆ Hakim açardı · ${sm.decisions || 0} qərar · razılaşma ${sm.decisions ? Math.round((sm.agree / sm.decisions) * 100) : 0}%</span></div>${lanes}
        <div class="note" style="margin-top:8px;letter-spacing:.04em">ŞAHİDLƏR SOLDAN GİRİR · XÜSUSİYYƏTLƏR ORTADA YIĞILIR · NÜVƏ QƏRAR VERİR</div></div>
    </section>
    <div class="grid g4" style="margin-top:20px">${[['Qərar', sm.decisions || 0], ['Hakim açardı', sm.hakim_open || 0], ['Zaman maşını açdı', sm.tm_open || 0], ['Razılaşma', sm.decisions ? Math.round((sm.agree / sm.decisions) * 100) + '%' : '–']].map(([l, v]) => `<div class="card flat kpi" style="padding:14px 16px"><span class="l">${l}</span><span class="v mono" style="font-size:22px">${v}</span></div>`).join('')}</div>
    <div class="grid g2" style="margin-top:14px">${[['Hakimin seçdikləri, real qiymətdə', oc.hakim_r, oc.hakim_n], ['Zaman maşınının açdıqları, real qiymətdə', oc.tm_r, oc.tm_n]].map(([l, v, n]) => `<div class="card kpi slabk" style="padding:16px 18px"><span class="l">${l}</span><span class="v mono ${cls(v)}" style="font-size:26px">${n ? R(v, 2) : '–'}</span><span class="note">${n || 0} ticarət · orta ${n ? R(v / n, 3) : '–'} · stop, hədəf və vaxt sonrakı M1 şamları ilə yoxlanıb, spred çıxılıb</span></div>`).join('')}</div>
    <section class="card" style="margin-top:20px"><div class="head"><div><h2>Son qərarlar</h2><p>Siçanı şahid kartının üstünə gətirin — son qərarda nə dediyi görünür</p></div></div>
      <div class="tablebox"><table><thead><tr><th>Vaxt</th><th>Alət</th><th>Tərəf</th><th>Strategiya</th><th>Zaman maşını</th><th>Hakim</th><th class="r">Yekun</th><th class="r">Hakim nəticə</th><th class="r">ZM nəticə</th><th>Niyə</th></tr></thead><tbody>${rows || '<tr><td colspan="10"><div class="empty">Hələ qərar yoxdur</div></td></tr>'}</tbody></table></div></section>`, sig);
  if (drew) startCore(charge, open);
}
function startCore(charge, open) {
  const cv = $('#core'); if (!cv) return;
  const N = 760, pts = [];
  for (let i = 0; i < N; i++) { const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963; const shell = i % 5 > 1; const k = shell ? 1 : 0.25 + Math.random() * 0.45; pts.push([Math.cos(th) * r * k, y * k, Math.sin(th) * r * k, shell]); }
  let a = 0; const dpr = window.devicePixelRatio || 1;
  const frame = () => {
    if (!cv.isConnected) return;
    const w = cv.clientWidth, h = cv.clientHeight; if (cv.width !== w * dpr) { cv.width = w * dpr; cv.height = h * dpr; }
    const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    const R0 = Math.min(w, h) * 0.42, cx = w / 2, cy = h / 2; a += 0.0035;
    const ca = Math.cos(a), sa = Math.sin(a), ct = Math.cos(0.35), st = Math.sin(0.35);
    const proj = pts.map(([x, y, z, shell]) => { const x1 = x * ca + z * sa, z1 = -x * sa + z * ca; const y1 = y * ct - z1 * st, z2 = y * st + z1 * ct; return [cx + x1 * R0, cy + y1 * R0, z2, shell]; });
    g.lineWidth = 0.5; g.strokeStyle = 'rgba(62,123,250,.10)';
    for (let i = 0; i < proj.length; i += 7) { const p = proj[i], q = proj[(i * 13) % proj.length]; g.beginPath(); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); g.stroke(); }
    const pulse = 0.5 + 0.5 * Math.sin(performance.now() / 600);
    proj.sort((p, q) => p[2] - q[2]).forEach(([x, y, z, shell]) => {
      const depth = (z + 1) / 2; const core = !shell;
      const lit = core && Math.random() < charge * 0.85 + 0.15;
      g.globalAlpha = 0.25 + depth * 0.7;
      g.fillStyle = core ? (lit ? (open ? '#E07A2F' : '#F26A43') : 'rgba(224,122,47,.35)') : depth > 0.8 && Math.random() < 0.02 ? '#131915' : '#3E7BFA';
      const r = (core ? 3 + (lit ? 2 * pulse : 0) : 1.7) * (0.6 + depth * 0.7);
      g.beginPath(); g.arc(x, y, r, 0, 6.283); g.fill();
    });
    g.globalAlpha = 1; requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

// ------------------------------------------------------------------ Zaman maşını
async function pageTime() {
  const [j, live] = await Promise.all([api('/api/time_machine?days=' + state.tmDays), tryApi('/api/simulations/live')]);
  const syms = (live?.symbols || []).filter((s) => s.sides && Object.keys(s.sides).length);
  if (!state.tmSym || !syms.some((s) => s.symbol === state.tmSym)) state.tmSym = syms[0]?.symbol || null;
  const cur = syms.find((s) => s.symbol === state.tmSym);
  const sd = cur?.sides?.[state.tmSide];
  const key = state.tmSym + ':' + state.tmSide;
  let plan = state.plans[key];
  if (state.tmSym && (!plan || Date.now() - plan.at > 60000)) {
    const res = await api('/api/plan', { body: { symbol: state.tmSym, direction: state.tmSide } }).catch((e) => ({ error: e.message }));
    plan = state.plans[key] = { at: Date.now(), data: res };
  }
  const P = plan?.data;
  const sig = JSON.stringify([j.summary, j.decisions[0], live?.updated_at, key, P?.best, state.tmDays]);
  const cfg = j.config || {}; const sum = j.summary || {};
  const kpi = (l, v, c = '') => `<div class="card flat kpi" style="padding:14px 16px"><span class="l">${l}</span><span class="v mono ${c}" style="font-size:22px">${v}</span></div>`;
  const symSel = syms.map((s) => `<button data-tmsym="${esc(s.symbol)}" aria-pressed="${s.symbol === state.tmSym}">${esc(s.symbol)}</button>`).join('');
  // fan
  const fan = sd?.fan || [];
  const fanSvg = fanChart(sd, 620, 300);
  const ch = sd?.chosen || {};
  const rate = (l, v, c) => `<div class="hb"><span>${l}</span><div class="meter ${c}"><i style="width:${(v || 0) * 100}%"></i></div><span class="mono r">${pct(v)}</span></div>`;
  const pl = sd?.plan;
  // cube
  const cube = P && P.cells?.length ? cubeHtml(P) : `<div class="empty">${esc(P?.error || (P && !P.enough ? `Oxşar an azdır (${P.analogs ?? 0})` : 'Məlumat yoxdur'))}</div>`;
  const byMin = P?.cells?.length ? P.minutes.map((m) => { const cs = P.cells.filter((c) => c.minutes === m); const b = cs.reduce((a, c) => (c.expectancy_r > a.expectancy_r ? c : a), cs[0]); return { m, b }; }) : [];
  const bm = Math.max(0.05, ...byMin.map((x) => Math.abs(x.b.expectancy_r)));
  const blocks = byMin.map(({ m, b }) => `<div class="b"><span class="mono ${cls(b.expectancy_r)}" style="font-size:12px;font-weight:600">${R(b.expectancy_r)}</span>${isoBox(6 + (Math.abs(b.expectancy_r) / bm) * 100, b.expectancy_r > 0 ? 'lime' : 'coral', { d: 10, style: 'max-width:50px' })}<small>${m} dəq</small><small class="faint">${esc(b.stop_name)} · ${b.ratio}×</small></div>`).join('');
  // predicted vs real
  const done = j.trades.filter((t) => isNum(t.actual_r));
  const pm = Math.max(0.5, ...done.map((t) => Math.abs(t.actual_r)), ...done.map((t) => Math.abs(t.predicted_r || 0)));
  const split = done.slice(0, 40).reverse().map((t) => {
    const a = t.actual_r, p = t.predicted_r || 0; const hgt = (v) => (Math.abs(v) / pm) * 50;
    return `<div class="pb" title="${esc(t.symbol)} ${dayHm(t.open_time)}: proqnoz ${R(p)}, real ${R(a)}">
      <i style="background:${a >= 0 ? 'var(--lime)' : 'var(--coral)'};${a >= 0 ? `bottom:50%;height:${hgt(a)}%` : `top:50%;height:${hgt(a)}%`};box-shadow:2px 2px 0 ${a >= 0 ? '#8DB30E' : '#B63F1D'}"></i>
      <i style="left:30%;right:30%;background:var(--ink);${p >= 0 ? `bottom:50%;height:${Math.max(1, hgt(p))}%` : `top:50%;height:${Math.max(1, hgt(p))}%`}"></i></div>`;
  }).join('');
  const trows = j.trades.slice(0, 30).map((t) => `<tr><td class="mono">${dayHm(t.open_time)}</td><td><b>${esc(t.symbol)}</b></td><td>${side(t.direction)}</td><td>${esc(t.choice || '—')}${t.full ? ' <span class="tag ok">tam</span>' : ''}</td>
      <td class="r mono">${R(t.predicted_r, 3)}</td><td class="r mono ${cls(t.actual_r)}">${R(t.actual_r)}</td><td>${esc(t.close_reason || '')}</td></tr>`).join('');
  const drows = j.decisions.slice(0, 40).map((d) => `<tr><td class="mono">${dayHm(d.time)}</td><td><b>${esc(d.symbol)}</b></td><td>${side(d.direction)}</td><td>${d.skipped ? '<span class="tag bad">saxladı</span>' : '<span class="tag ok">buraxdı</span>'}</td>
      <td class="r mono ${cls(d.expectancy_r)}">${R(d.expectancy_r, 3)}</td><td>${d.best ? esc(`${d.best.stop} · ${d.best.ratio}×${d.best.minutes ? ' · ' + d.best.minutes + ' dəq' : ''}`) : '—'}</td><td class="wrap">${esc(d.reason || '')}</td></tr>`).join('');
  paint(`
    <div class="pagehead"><div><span class="eyebrow">Zaman maşını</span><h1>Keçmişdə oxşar anlar nə etdi?</h1>
      <p>Hər siqnaldan əvvəl bot keçmişdəki oxşar anları (eyni saat, trend, volatillik) götürür, 5 stop × 4 hədəf × 4 vaxt = 80 ayarı xərclərlə sınayır və ən yaxşısı ${R(cfg.min_edge_r)}-dən yuxarı deyilsə əmri açmır.</p></div>
      <div class="row"><span class="tag ${cfg.full_authority ? 'ok' : ''}">${cfg.full_authority ? 'Tam səlahiyyət' : 'Məsləhət rejimi'}${cfg.demo_only ? ' · yalnız DEMO' : ''}</span>
        <div class="seg">${[1, 7, 30].map((d) => `<button data-tmdays="${d}" aria-pressed="${state.tmDays === d}">${d} gün</button>`).join('')}</div></div></div>
    <div class="grid g4" style="margin-bottom:20px">${kpi('Qərar', sum.decisions || 0)}${kpi('Buraxdı / saxladı', `${sum.opened || 0} / ${sum.skipped || 0}`)}${kpi('Proqnoz (orta)', R(sum.predicted_mean, 3), cls(sum.predicted_mean))}${kpi('Real (orta)', R(sum.actual_mean), cls(sum.actual_mean))}</div>
    <div class="grid g2 stage3d">
      <section class="card" data-tilt="3">
        <div class="head"><div><h2>İndiki qərar</h2><p>${sd ? `${sd.analogs} oxşar an · ${esc(sd.match || '')}${sd.years ? ' · ' + sd.years.join('–') : ''}` : 'Canlı lövhə hələ yazılmayıb'}</p></div>
          <div class="row"><div class="seg">${symSel}</div><div class="seg">${['buy', 'sell'].map((s) => `<button data-tmside="${s}" aria-pressed="${state.tmSide === s}">${s === 'buy' ? 'Alış' : 'Satış'}</button>`).join('')}</div></div></div>
        ${fanSvg}
        <div class="grid g2" style="margin-top:12px;gap:16px">
          <div>${rate('Hədəf', ch.target, '')}${rate('Stop', ch.stop, 'bad')}${rate('Vaxt bitdi', ch.time, 'warn')}<div class="note">Botun indiki stop/hədəfi ilə: <b class="${cls(ch.expectancy_r)}">${R(ch.expectancy_r, 3)}</b></div></div>
          <div class="card flat" style="padding:14px">${pl ? `<span class="eyebrow">Bot seçərdi</span><div style="font-family:var(--display);font-size:18px;font-weight:600;margin:4px 0">${esc(pl.stop)} stop · ${pl.ratio}× · ${pl.minutes} dəq</div>
            <div class="row"><span class="mono ${cls(pl.expectancy_r)}" style="font-weight:600">${R(pl.expectancy_r, 3)}</span>${pl.opens ? '<span class="tag ok">açardı</span>' : '<span class="tag bad">açmazdı</span>'}</div><div class="note" style="margin-top:6px">hədəf ${pct(pl.target)} · stop ${pct(pl.stop_rate)}</div>`
              : `<span class="eyebrow">Ən yaxşı (köhnə şəbəkə)</span><div style="margin-top:6px">${sd?.best ? `${esc(sd.best.stop)} · ${sd.best.ratio}× → <b class="${cls(sd.best.expectancy_r)}">${R(sd.best.expectancy_r, 3)}</b>` : '—'}</div>`}</div></div>
      </section>
      <section class="card">
        <div class="head"><div><h2>80 ayar kubu</h2><p>Mərtəbələr vaxt limitidir (aşağı 30 dəq → yuxarı 240 dəq), sətirlər stop, sütunlar hədəf. Parlayan — botun seçimi.</p></div>${P?.best ? `<span class="tag ink">${esc(P.best.stop_name)} · ${P.best.ratio}× · ${P.best.minutes}d · ${R(P.best.expectancy_r, 3)}</span>` : ''}</div>
        <div class="cube-wrap" id="cubewrap">${cube}</div>
        <div class="row between note"><span><span class="tag bad">−</span> zərər gözlənir</span><span>rəng gücü = gözlənti</span><span><span class="tag ok">+</span> qazanc gözlənir</span></div>
      </section>
    </div>
    <div class="grid g2" style="margin-top:20px">
      <section class="card"><div class="head"><div><h2>Vaxt blokunun dəyəri</h2><p>Hər vaxt limitində ən yaxşı ayarın gözləntisi — uzun saxlamaq nə qədər verir</p></div></div><div class="bars3d">${blocks || '<div class="empty" style="flex:1">—</div>'}</div></section>
      <section class="card"><div class="head"><div><h2>Proqnoz və real</h2><p>Buraxdığı bağlanmış əmrlər: rəngli sütun real R, qara xətt proqnoz</p></div><span class="tag">${done.length} bağlanıb</span></div>
        ${split ? `<div class="split"><span class="zero"></span>${split}</div>` : '<div class="empty">Hələ bağlanmış əmr yoxdur</div>'}</section>
    </div>
    <section class="card" style="margin-top:20px"><div class="head"><div><h2>Buraxdığı əmrlər</h2></div></div><div class="tablebox"><table><thead><tr><th>Açılış</th><th>Alət</th><th>Tərəf</th><th>Seçim</th><th class="r">Proqnoz</th><th class="r">Real</th><th>Bağlanma</th></tr></thead><tbody>${trows || '<tr><td colspan="7"><div class="empty">Yoxdur</div></td></tr>'}</tbody></table></div></section>
    <section class="card" style="margin-top:20px"><div class="head"><div><h2>Qərarlar jurnalı</h2></div></div><div class="tablebox" style="max-height:520px"><table><thead><tr><th>Vaxt</th><th>Alət</th><th>Tərəf</th><th>Qərar</th><th class="r">Gözlənti</th><th>Ən yaxşı</th><th>Səbəb</th></tr></thead><tbody>${drows || '<tr><td colspan="7"><div class="empty">Qərar yoxdur</div></td></tr>'}</tbody></table></div></section>`, sig);
  bindCube();
}
function fanChart(sd, w, h) {
  const fan = sd?.fan || [];
  if (!fan.length) return `<div class="empty" style="height:${h}px;display:grid;place-items:center">Simulyasiya yolları yoxdur</div>`;
  const all = fan.flatMap((f) => f.p).concat([sd.entry, sd.stop, sd.target].filter(isNum));
  let lo = Math.min(...all), hi = Math.max(...all); const sp = hi - lo || 1; lo -= sp * 0.05; hi += sp * 0.05;
  const n = Math.max(...fan.map((f) => f.p.length)); const L = 6, Rr = 70;
  const x = (i) => L + (i / (n - 1)) * (w - L - Rr), y = (v) => 8 + (1 - (v - lo) / (hi - lo)) * (h - 26);
  const lines = fan.map((f, k) => { const d = f.p.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(''); const end = f.p.at(-1); const good = state.tmSide === 'buy' ? end > sd.entry : end < sd.entry;
    return `<path d="${d}" fill="none" stroke="${good ? '#4D7300' : '#C23E19'}" stroke-opacity=".32" stroke-width="1.2" pathLength="1" class="draw" style="animation-delay:${(k * 0.02).toFixed(2)}s"/>`; }).join('');
  const lv = [[sd.target, '#4D7300', 'hədəf'], [sd.entry, '#131915', 'giriş'], [sd.stop, '#C23E19', 'stop']].filter(([v]) => isNum(v)).map(([v, c, t]) => `<line x1="${L}" x2="${w - Rr}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="${c}" stroke-dasharray="5 4"/><rect x="${w - Rr + 4}" y="${(y(v) - 9).toFixed(1)}" width="${Rr - 6}" height="18" rx="5" fill="${c}"/><text x="${w - Rr + 9}" y="${(y(v) + 4).toFixed(1)}" font-size="10" fill="#fff" font-family="JetBrains Mono, ui-monospace, monospace">${t}</text>`).join('');
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" role="img" aria-label="Oxşar anlardan sonra qiymət yolları">${lv}${lines}
    <text x="${L}" y="${h - 4}" font-size="10" fill="#98A099">indi</text><text x="${w - Rr}" y="${h - 4}" font-size="10" fill="#98A099" text-anchor="end">+${sd.minutes || n - 1} dəq</text></svg>`;
}
function cellColor(v, m) {
  const f = clamp(Math.abs(v) / m, 0, 1);
  return v >= 0 ? `rgba(${Math.round(198 - 120 * f)},${Math.round(244 - 129 * f)},${Math.round(50 - 50 * f)},${(0.35 + 0.65 * f).toFixed(2)})` : `rgba(${Math.round(242 - 48 * f)},${Math.round(106 - 44 * f)},${Math.round(67 - 42 * f)},${(0.25 + 0.6 * f).toFixed(2)})`;
}
function cubeHtml(P) {
  const m = Math.max(0.03, ...P.cells.map((c) => Math.abs(c.expectancy_r || 0)));
  const b = P.best || {};
  return `<div class="tmcube" id="cube">${P.minutes.map((min, li) => `<div class="layer" style="transform:translateZ(${li * 66}px)"><span class="lname">${min} dəq</span>${P.stops.map((s) => P.ratios.map((r) => {
    const c = P.cells.find((x) => x.minutes === min && x.stop_name === s && x.ratio === r) || {};
    const best = b.minutes === min && b.stop_name === s && b.ratio === r;
    return `<div class="cell ${best ? 'best' : ''}" style="background:${cellColor(c.expectancy_r || 0, m)}" data-tip="${esc(`${min} dəq · ${s} stop · ${r}× hədəf|${R(c.expectancy_r, 3)} · hədəf ${pct(c.target)} · stop ${pct(c.stop)} · uduş ${pct(c.win)}`)}"></div>`;
  }).join('')).join('')}</div>`).join('')}</div>`;
}
function bindCube() {
  const wrap = $('#cubewrap'), cube = $('#cube'); if (!wrap || !cube) return;
  let tip = $('.tip'); if (!tip) { tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; document.body.appendChild(tip); }
  wrap.onmousemove = (e) => {
    const r = wrap.getBoundingClientRect(); const mx = (e.clientX - r.left) / r.width - 0.5, my = (e.clientY - r.top) / r.height - 0.5;
    cube.style.transform = `rotateX(${(58 - my * 16).toFixed(1)}deg) rotateZ(${(-38 + mx * 30).toFixed(1)}deg)${innerWidth < 900 ? ' scale(.82)' : ''}`;
    const cell = e.target.closest('[data-tip]');
    if (cell) { const [a, b] = cell.dataset.tip.split('|'); tip.innerHTML = `<b>${esc(a)}</b><br>${esc(b)}`; tip.hidden = false; tip.style.left = e.clientX + 14 + 'px'; tip.style.top = e.clientY + 14 + 'px'; } else tip.hidden = true;
  };
  wrap.onmouseleave = () => { cube.style.transform = ''; tip.hidden = true; };
}

// ------------------------------------------------------------------ Mövqelər
async function pagePositions() {
  const d = await api('/api/positions');
  const sig = JSON.stringify(d.positions.map((p) => [p.ticket, p.profit, p.current, p.sl, p.tp, p.outlook?.hold_r, p.bars.length && p.bars.at(-1).c]));
  if (!d.positions.length) { paint(`<div class="pagehead"><div><span class="eyebrow">Mövqelər</span><h1>Açıq mövqe yoxdur</h1><p>Bot əmr açanda burada canlı şamlar, stop/hədəf və zaman maşınının "saxla, yoxsa bağla" hesabı görünəcək.</p></div></div><div class="card"><div class="empty">Hazırda açıq mövqe yoxdur</div></div>`, sig); return; }
  const total = d.positions.reduce((a, p) => a + (p.profit || 0), 0);
  const cards = d.positions.map((p) => {
    const opened = when(p.open_time); const el = opened ? (Date.now() - opened) / 60000 : 0; const max = p.max_hold_minutes || 0;
    const f = max ? clamp(el / max, 0, 1) : 0; const o = p.outlook;
    const bars = p.bars?.length ? p.bars : (p.closes || []).map((c) => ({ c }));
    const lv = [{ v: p.tp, c: '#4D7300', t: 'hədəf' }, { v: p.open_price, c: '#131915', t: 'giriş', dash: '2 3' }, { v: p.sl, c: '#C23E19', t: 'stop' }, { v: p.current, c: '#3E7BFA', t: 'indi', dash: '1 3' }];
    const hm2 = Math.max(0.5, Math.abs(o?.now_r || 0), Math.abs(o?.hold_r || 0));
    const hb = (l, v) => `<div class="hb"><span>${l}</span><div class="meter ${v < 0 ? 'bad' : ''}"><i style="width:${(Math.abs(v || 0) / hm2) * 100}%"></i></div><span class="mono r ${cls(v)}">${R(v)}</span></div>`;
    return `<section class="card pcard stage3d"><div>
        <div class="row between"><div class="row"><h2>${esc(p.symbol)}</h2>${side(p.direction)}<span class="tag">${num(p.volume, 2)} lot</span>${p.manual ? '<span class="tag sky">əl ilə</span>' : ''}${p.plan ? `<span class="tag ink">${esc(p.plan)}</span>` : ''}</div>
          <span class="mono ${cls(p.profit)}" style="font-size:24px;font-weight:600">${money(p.profit, true)}</span></div>
        <div class="note" style="margin:4px 0 10px">${esc(p.strategy)} · açılıb ${hm(p.open_time)} · giriş <span class="mono">${num(p.open_price, 2)}</span> · indi <span class="mono">${num(p.current, 2)}</span></div>
        <div data-tilt="3" style="border-radius:14px;background:linear-gradient(180deg,#FBFCF8,#F2F5EC);border:1px solid var(--line);padding:8px;box-shadow:0 8px 0 -3px #DCE1D4">${candleSvg(bars, 700, 260, lv, { label: p.symbol + ' şamları' })}</div>
        ${p.analysis?.plan ? `<div class="note" style="margin-top:10px">${esc(p.analysis.plan)}</div>` : ''}</div>
      <div class="stack" style="gap:14px">
        <div class="row" style="gap:18px;align-items:center"><div class="ring" style="background:conic-gradient(${f > 0.85 ? 'var(--coral)' : 'var(--lime-d)'} ${f * 360}deg, #E4E8DD 0)"><div><div class="mono" style="font-size:20px;font-weight:600">${max ? Math.max(0, Math.round(max - el)) : '∞'}</div><div class="note">dəq qalıb</div></div></div>
          <div class="stack" style="gap:4px"><span class="eyebrow">Vaxt limiti</span><span class="mono">${Math.round(el)} / ${max || '—'} dəq</span><span class="note">${p.managed ? 'Bot idarə edir' : 'Bot toxunmur (əl ilə)'}</span></div></div>
        <div class="card flat" style="padding:14px"><span class="eyebrow">Zaman maşını: saxla, yoxsa bağla?</span>
          ${o && o.used ? `${hb('İndi bağla', o.now_r)}${hb('Saxla', o.hold_r)}<div class="note">${esc(o.reason || '')} · ${o.analogs} oxşar an</div>` : '<div class="note" style="margin-top:6px">Bu mövqe üçün hesab yoxdur</div>'}</div>
        <div class="row"><button class="btn danger" data-close="${p.ticket}" data-sym="${esc(p.symbol)}">${icon('x', 15)}Bağla</button><button class="btn" data-be="${p.ticket}" data-sym="${esc(p.symbol)}">${icon('shield', 15)}Stopu girişə çək</button></div>
      </div></section>`;
  }).join('');
  paint(`<div class="pagehead"><div><span class="eyebrow">Mövqelər</span><h1>${d.positions.length} açıq mövqe</h1><p>Hər 4 saniyədə yenilənir.</p></div><div class="card flat kpi" style="padding:12px 18px"><span class="l">Cəmi açıq nəticə</span><span class="v mono ${cls(total)}">${money(total, true)}</span></div></div>
    <div class="stack" style="gap:20px">${cards}</div>`, sig);
}

// ------------------------------------------------------------------ Fürsətlər + order ticket
async function pageOpps() {
  const [m, sims] = await Promise.all([api('/api/market'), tryApi('/api/simulations')]);
  const O = state.opp; const syms = m.symbols || [];
  if (!O.symbol || !syms.some((s) => s.symbol === O.symbol)) O.symbol = syms[0]?.symbol || null;
  const sym = syms.find((s) => s.symbol === O.symbol);
  const opps = m.opportunities || [];
  if (O.signal && !opps.some((o) => o.id === O.signal)) O.signal = null;
  const sig = JSON.stringify([opps.map((o) => o.id), sym && [sym.bid, sym.candles?.M5?.at(-1)?.c], O, m.entries_paused, (sims?.items || []).length]);
  const oc = opps.map((o) => {
    const t = o.history;
    return `<div class="ocard ${O.signal === o.id ? 'sel' : ''}"><div class="row between"><div class="row"><b>${esc(o.symbol)}</b>${side(o.direction)}</div><span class="note">${o.age_minutes != null ? Math.round(o.age_minutes) + ' dəq əvvəl' : ''}</span></div>
      <div class="note">${esc(o.strategy_label)} · ${esc(o.timeframe || '')} · qazanc/risk <b class="mono">${num(o.reward_risk, 2)}</b></div>
      <div style="font-size:13px"><span class="faint">Saxlanma səbəbi:</span> ${esc(o.reason)}</div>
      ${t ? `<div class="note">Uzun test (${esc(t.symbol)}): <b class="${cls(t.expectancy_r)}">${R(t.expectancy_r, 3)}</b> · ${t.trades} tic. ${t.passed ? '<span class="tag ok">keçdi</span>' : '<span class="tag bad">keçmədi</span>'}</div>` : ''}
      <div class="row"><button class="btn sm" data-pick="${o.id}" data-psym="${esc(o.symbol)}" data-pside="${o.direction}">${O.signal === o.id ? 'Seçilib' : 'Biletə köçür'}</button></div></div>`;
  }).join('') || '<div class="empty">Son 15 dəqiqədə saxlanan siqnal yoxdur</div>';
  const pickedSig = opps.find((o) => o.id === O.signal);
  const auto = sym?.auto?.[O.side];
  const lv = pickedSig ? [{ v: pickedSig.tp, c: '#4D7300', t: 'hədəf' }, { v: pickedSig.entry, c: '#131915', t: 'giriş', dash: '2 3' }, { v: pickedSig.sl, c: '#C23E19', t: 'stop' }]
    : [{ v: Number(O.tp) || auto?.tp, c: '#4D7300', t: 'hədəf' }, { v: auto?.entry, c: '#131915', t: 'giriş', dash: '2 3' }, { v: Number(O.sl) || auto?.sl, c: '#C23E19', t: 'stop' }];
  const S = O.sim, K = O.check;
  const simHtml = S ? (S.error ? `<div class="note down">${esc(S.error)}</div>` : S.enough ? `<div class="stack" style="gap:4px;font-size:13px"><div class="row between"><span>${S.analogs} oxşar an · ${esc(S.reliability || '')}</span><b class="mono ${cls(S.chosen?.expectancy_r)}">${R(S.chosen?.expectancy_r, 3)}</b></div>
      <div class="row" style="gap:6px"><span class="tag ok">hədəf ${pct(S.chosen?.target)}</span><span class="tag bad">stop ${pct(S.chosen?.stop)}</span><span class="tag warn">vaxt ${pct(S.chosen?.time)}</span></div>
      ${S.best ? `<div class="note">Ən yaxşı: ${esc(S.best.stop)} stop · ${S.best.ratio}× → <b class="${cls(S.best.expectancy_r)}">${R(S.best.expectancy_r, 3)}</b></div>` : ''}</div>` : `<div class="note">Oxşar an azdır (${S.analogs ?? 0})</div>`) : '';
  const chkHtml = K ? (K.error ? `<div class="note down">${esc(K.error)}</div>` : `<div class="checks">${K.checks.map((c) => `<div class="c"><span class="dot ${c.state === 'fail' ? 'bad' : c.state === 'warn' ? 'warn' : ''}"></span><b>${esc(c.name)}</b><span class="muted">${esc(c.text)}</span></div>`).join('')}</div>`) : '';
  const recent = (sims?.items || []).slice(0, 8).map((s) => `<tr><td class="mono">${hm(s.time)}</td><td><b>${esc(s.symbol)}</b></td><td>${side(s.direction)}</td><td class="r mono ${cls(s.expectancy_r)}">${R(s.expectancy_r, 3)}</td><td>${s.best ? esc(s.best.stop + ' · ' + s.best.ratio + '×') : '—'}</td><td>${esc(s.real || '')}</td></tr>`).join('');
  paint(`
    <div class="pagehead"><div><span class="eyebrow">Fürsətlər</span><h1>Saxlanan siqnallar və əl ilə əmr</h1><p>Bot bu siqnalları açmadı. İstəsəniz biletə köçürün, zaman maşınında yoxlayın və özünüz açın — riskin bütün yoxlamaları yenə işləyir.</p></div>
      ${m.demo ? '<span class="tag ok">DEMO hesab</span>' : '<span class="tag warn">REAL hesab</span>'}</div>
    <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,440px);align-items:start" id="oppgrid">
      <div class="stack" style="gap:14px">${opps.length ? `<div class="grid g2" style="gap:14px">${oc}</div>` : oc}
        <section class="card"><div class="head"><div><h2>Son simulyasiyalar</h2></div></div><div class="tablebox"><table><thead><tr><th>Vaxt</th><th>Alət</th><th>Tərəf</th><th class="r">Gözlənti</th><th>Ən yaxşı</th><th>Real</th></tr></thead><tbody>${recent || '<tr><td colspan="6"><div class="empty">Yoxdur</div></td></tr>'}</tbody></table></div></section></div>
      <div class="ticket stage3d"><div class="paper" data-tilt="5">
        <div class="row between"><span class="eyebrow">Əmr bileti</span>${pickedSig ? `<button class="btn sm ghost" data-unpick>Siqnalı burax ✕</button>` : ''}</div>
        <div class="row" style="margin:8px 0 26px">${pickedSig ? `<h2>${esc(pickedSig.symbol)} · siqnal #${pickedSig.id}</h2>` : `<select class="input" data-osym aria-label="Alət">${syms.map((s) => `<option ${s.symbol === O.symbol ? 'selected' : ''}>${esc(s.symbol)}</option>`).join('')}</select>
          <span class="mono note">${sym ? `${num(sym.bid, sym.digits)} / ${num(sym.ask, sym.digits)} · spred ${num(sym.spread, sym.digits)}` : ''}</span>`}</div>
        ${pickedSig ? '' : `<div class="side2" role="group" aria-label="Tərəf"><button class="buy" data-oside="buy" aria-pressed="${O.side === 'buy'}"><b>Alış</b><span class="mono note">${num(sym?.ask, sym?.digits)}</span></button><button class="sell" data-oside="sell" aria-pressed="${O.side === 'sell'}"><b>Satış</b><span class="mono note">${num(sym?.bid, sym?.digits)}</span></button></div>`}
        <div style="margin:14px 0;border-radius:12px;overflow:hidden;border:1px solid var(--line);background:#FBFCF8">${candleSvg((sym?.candles?.M5 || []).slice(-60), 420, 170, lv, { label: 'M5 şamları' })}</div>
        ${pickedSig ? `<div class="note">Giriş <b class="mono">${num(pickedSig.entry, 2)}</b> · stop <b class="mono">${num(pickedSig.sl, 2)}</b> · hədəf <b class="mono">${num(pickedSig.tp, 2)}</b></div>` : `
        <div class="row" style="margin-bottom:10px"><span class="note">Stop ölçüsü</span><div class="seg">${['Qısa', 'Normal', 'Geniş'].map((s) => `<button data-oscale="${s}" aria-pressed="${O.scale === s && !O.sl}">${s}</button>`).join('')}</div></div>
        <div class="grid g2" style="gap:10px"><label class="field">Öz stopunuz (qiymət)<input class="input mono" data-osl inputmode="decimal" value="${esc(O.sl)}" placeholder="${auto ? num(auto.sl, sym.digits) : ''}"></label><label class="field">Öz hədəfiniz<input class="input mono" data-otp inputmode="decimal" value="${esc(O.tp)}" placeholder="${auto ? num(auto.tp, sym.digits) : ''}"></label></div>`}
        <div class="grid g2" style="gap:10px;margin-top:10px"><label class="field">Risk, % kapital<input class="input mono" data-orisk type="number" min="0.05" max="5" step="0.05" value="${O.risk}"></label>
          <div class="field">Çıxışları bot idarə etsin<div class="row" style="margin-top:4px"><button class="switch" role="switch" aria-checked="${O.managed}" data-omanaged aria-label="Bot idarə etsin"><span></span></button><span class="note">${O.managed ? 'bəli' : 'yox, yalnız stop/hədəf'}</span></div></div></div>
        <hr class="sep">
        <div class="row">${pickedSig ? '' : '<button class="btn" data-osim>Simulyasiya</button>'}<button class="btn" data-ocheck>Yoxla</button><button class="btn primary" data-oopen ${m.entries_paused === undefined ? '' : ''}>Əmri aç</button></div>
        ${O.busy ? '<div class="note" style="margin-top:10px">Hesablanır…</div>' : ''}
        ${simHtml ? `<div style="margin-top:14px">${simHtml}</div>` : ''}${chkHtml ? `<div style="margin-top:14px">${chkHtml}</div>` : ''}
      </div></div>
    </div>`, sig);
}
async function oppAction(kind) {
  const O = state.opp; const body = { symbol: O.symbol, direction: O.side, scale: O.scale, risk: Number(O.risk) || 0, minutes: 30, sl: Number(O.sl) || 0, tp: Number(O.tp) || 0 };
  O.busy = true; state.sig = ''; refresh();
  try {
    if (kind === 'sim') O.sim = await api('/api/simulate', { body }).catch((e) => ({ error: e.message }));
    if (kind === 'check' || kind === 'open') {
      if (O.signal) { const m = await api('/api/market'); const o = (m.opportunities || []).find((x) => x.id === O.signal); if (o) { body.symbol = o.symbol; body.direction = o.direction; body.sl = o.sl; body.tp = o.tp; } }
      O.check = await api('/api/order_check', { body }).catch((e) => ({ error: e.message }));
    }
  } finally { O.busy = false; state.sig = ''; }
  if (kind === 'open' && O.check && !O.check.error) {
    if (!O.check.can_open) { toast('Yoxlamalardan biri keçmədi — əmr açılmır', true); refresh(); return; }
    const K = O.check; const m = await api('/api/market'); const sym = (m.symbols || []).find((s) => s.symbol === body.symbol || s.broker === body.symbol);
    const sgn = body.direction === 'buy' ? 1 : -1; const dg = sym?.digits ?? 2;
    const sl = (K.entry - sgn * K.stop_distance).toFixed(dg), tp = (K.entry + sgn * K.target_distance).toFixed(dg);
    const ok = await ask('Əmr açılsın?', `<b>${esc(body.symbol)}</b> ${body.direction === 'buy' ? 'alış' : 'satış'} · ${K.volume ?? '—'} lot · risk ${body.risk}%<br>stop <b class="mono">${sl}</b> · hədəf <b class="mono">${tp}</b><br>${m.demo ? 'DEMO hesab.' : '<b class="down">REAL hesab — real pul.</b>'}`, 'Aç');
    if (!ok) { refresh(); return; }
    const cmd = O.signal ? `open_signal:${O.signal}:${body.risk}:${O.managed ? 1 : 0}` : `open_market:${sym?.broker || body.symbol}:${body.direction}:${body.risk}:${O.managed ? 1 : 0}:${sl}:${tp}`;
    await command(cmd, 'Mövqe açıldı');
  }
  refresh();
}

// ------------------------------------------------------------------ Jurnal
async function pageJournal() {
  const d = await api('/api/journal?days=' + state.jDays);
  const sig = JSON.stringify([d.summary, d.trades[0]?.ticket, state.jDays, state.jMore]);
  const s = d.summary;
  const closed = [...d.trades].filter((t) => t.close_time).sort((a, b) => String(a.close_time).localeCompare(String(b.close_time)));
  let acc = 0; const cum = [0, ...closed.map((t) => (acc += t.net || 0))];
  const kpi = (l, v, c = '') => `<div class="card flat kpi" style="padding:14px 16px"><span class="l">${l}</span><span class="v mono ${c}" style="font-size:22px">${v}</span></div>`;
  const hours = d.by_hour || []; const hm3 = Math.max(1, ...hours.map((h) => Math.abs(h.total || 0)));
  const hist = Array.from({ length: 24 }, (_, i) => hours.find((h) => h.hour === i) || { hour: i, trades: 0, total: 0 }).map((h) => `<div class="b" title="${h.hour}:00 · ${h.trades} tic. · ${money(h.total, true)}">${isoBox(h.trades ? 3 + (Math.abs(h.total) / hm3) * 110 : 2, h.trades ? (h.total >= 0 ? 'lime' : 'coral') : 'grey', { d: 6 })}<small>${h.hour}</small></div>`).join('');
  const days = d.daily || []; const dm = Math.max(1, ...days.map((x) => Math.abs(x.pnl)));
  const daily = days.slice(-30).map((x) => `<div class="pb" title="${x.date}: ${money(x.pnl, true)}"><i style="background:${x.pnl >= 0 ? 'var(--lime)' : 'var(--coral)'};${x.pnl >= 0 ? 'bottom:50%' : 'top:50%'};height:${(Math.abs(x.pnl) / dm) * 50}%;box-shadow:2px 2px 0 ${x.pnl >= 0 ? '#8DB30E' : '#B63F1D'}"></i></div>`).join('');
  const groupTable = (rows, label) => {
    const mx = Math.max(1, ...rows.map((r) => Math.abs(r.total)));
    return `<div class="tablebox"><table><thead><tr><th>${label}</th><th class="r">Tic.</th><th class="r">Uduş</th><th>Nəticə</th><th class="r">PF</th></tr></thead><tbody>${rows.map((r) => `<tr><td><b>${esc(r.label || r.name)}</b></td><td class="r mono">${r.trades}</td><td class="r mono">${pct(r.win_rate)}</td>
      <td style="min-width:160px"><div class="row" style="flex-wrap:nowrap;gap:8px"><div class="meter ${r.total < 0 ? 'bad' : ''}" style="flex:1;height:9px"><i style="width:${(Math.abs(r.total) / mx) * 100}%"></i></div><span class="mono ${cls(r.total)}" style="min-width:76px;text-align:right">${money(r.total, true)}</span></div></td><td class="r mono">${num(r.profit_factor, 2)}</td></tr>`).join('') || '<tr><td colspan="5"><div class="empty">Yoxdur</div></td></tr>'}</tbody></table></div>`;
  };
  const trows = d.trades.slice(0, state.jMore).map((t) => `<tr><td class="mono">${dayHm(t.open_time)}</td><td><b>${esc(t.symbol)}</b></td><td>${side(t.direction)}</td><td>${esc(t.strategy_label)}</td><td class="r mono">${num(t.volume, 2)}</td>
      <td>${esc(t.close_reason_label || '')}</td><td class="r mono ${cls(t.net)}">${money(t.net, true)}</td></tr>`).join('');
  paint(`
    <div class="pagehead"><div><span class="eyebrow">Jurnal</span><h1>Bağlanmış ticarətlər</h1><p>Nəticə komissiya və svop daxil, Bakı vaxtı ilə.</p></div>
      <div class="seg">${[7, 30, 90, 365].map((x) => `<button data-jdays="${x}" aria-pressed="${state.jDays === x}">${x} gün</button>`).join('')}</div></div>
    <div class="grid g4" style="margin-bottom:20px">${kpi('Ticarət', s.trades)}${kpi('Uduş', pct(s.win_rate))}${kpi('Cəmi', money(s.total, true), cls(s.total))}${kpi('Profit faktor', num(s.profit_factor, 2), s.profit_factor >= 1 ? 'up' : 'down')}</div>
    <div class="grid hero-grid stage3d">
      <section class="card" data-tilt="3"><div class="head"><div><h2>Yığılmış nəticə</h2><p>Orta uduş ${money(s.average_win)} · orta itki ${money(s.average_loss)} · orta müddət ${num(s.average_minutes, 0)} dəq</p></div></div>${extruded(cum, 900, 260, { label: 'Yığılmış nəticə', depth: 9 })}</section>
      <section class="card"><div class="head"><div><h2>Günlər</h2><p>Son 30 gün</p></div></div>${daily ? `<div class="split" style="height:220px"><span class="zero"></span>${daily}</div>` : '<div class="empty">Yoxdur</div>'}
        <div class="row" style="margin-top:12px;gap:6px"><span class="tag ok">ən yaxşı ${money(s.best, true)}</span><span class="tag bad">ən pis ${money(s.worst, true)}</span></div></section>
    </div>
    <section class="card" style="margin-top:20px"><div class="head"><div><h2>Saatlar üzrə</h2><p>Bakı vaxtı; hündürlük nəticənin ölçüsüdür</p></div></div><div class="bars3d" style="gap:6px;height:170px">${hist}</div></section>
    <div class="grid g2" style="margin-top:20px"><section class="card"><div class="head"><h2>Strategiyalar</h2></div>${groupTable(d.by_strategy, 'Strategiya')}</section><section class="card"><div class="head"><h2>Alətlər</h2></div>${groupTable(d.by_symbol, 'Alət')}</section></div>
    <section class="card" style="margin-top:20px"><div class="head"><div><h2>Ticarətlər</h2><p>${d.trades.length} ticarət</p></div></div>
      <div class="tablebox"><table><thead><tr><th>Açılış</th><th>Alət</th><th>Tərəf</th><th>Strategiya</th><th class="r">Lot</th><th>Bağlanma</th><th class="r">Nəticə</th></tr></thead><tbody>${trows || '<tr><td colspan="7"><div class="empty">Bu müddətdə ticarət yoxdur</div></td></tr>'}</tbody></table></div>
      ${d.trades.length > state.jMore ? '<div class="row" style="justify-content:center;margin-top:12px"><button class="btn" data-jmore>Daha çox göstər</button></div>' : ''}</section>`, sig);
}

// ------------------------------------------------------------------ Strategiyalar
async function pageStrategies() {
  const d = await api('/api/strategies');
  const sig = JSON.stringify(d);
  const cards = d.strategies.map((s) => {
    const t = s.test; const e = t?.expectancy_r; const pos = isNum(e) ? clamp((e + 0.3) / 0.6, 0, 1) * 100 : null;
    const guard = (s.guard || []).map((g) => `<div class="row between" style="font-size:12px;border-top:1px solid var(--line);padding-top:8px;flex-wrap:nowrap"><span><b>${esc(g.symbol)}</b> · ${g.state === 'paused' ? '<span class="down">dayandırılıb</span>' : 'aktiv'} · pay ×${num(g.weight, 2)} · ${g.trades ?? 0} tic. ${isNum(g.live_r) ? R(g.live_r) : ''}</span>
      ${g.state === 'paused' ? `<button class="btn sm" data-reset="${esc(s.name)}:${esc(g.symbol)}">Yenidən başlat</button>` : ''}</div>`).join('');
    return `<section class="card scard ${s.enabled ? 'on' : 'off'}"><div class="row between" style="flex-wrap:nowrap"><div><h2>${esc(s.label)}</h2><span class="note mono">${esc(s.name)}</span></div>
        <button class="switch" role="switch" aria-checked="${s.enabled}" aria-label="${esc(s.label)}" data-strat="${esc(s.name)}"><span></span></button></div>
      <div class="row" style="margin-top:10px;gap:6px">${s.symbols?.length ? `<span class="tag ink">yalnız ${s.symbols.map(esc).join(', ')}</span>` : (s.groups || []).map((g) => `<span class="tag">${esc(g)}</span>`).join('')}${!t ? '<span class="tag">test yoxdur</span>' : t.passed ? '<span class="tag ok">testdən keçdi</span>' : '<span class="tag bad">testdən keçmədi</span>'}</div>
      ${t ? `<div class="grid g3" style="gap:8px;margin-top:12px"><div class="kpi"><span class="l">Gözlənti</span><span class="v mono ${cls(e)}" style="font-size:18px">${R(e, 3)}</span></div><div class="kpi"><span class="l">Ticarət</span><span class="v mono" style="font-size:18px">${t.trades}</span></div><div class="kpi"><span class="l">PF</span><span class="v mono" style="font-size:18px">${num(t.profit_factor, 2)}</span></div></div>
        <div class="ci" title="−0.3R ... +0.3R"><span class="axis"></span><span class="zero" style="left:50%"></span><span class="pt" style="left:${pos}%;background:${e >= 0 ? 'radial-gradient(circle at 35% 30%,#F4FFC9,#C6F432 50%,#6E9600)' : 'radial-gradient(circle at 35% 30%,#FFE1D6,#F26A43 50%,#A9361A)'}"></span></div>
        <div class="note">Ən yaxşı alət: ${esc(t.symbol)}${t.passed_where?.length ? ' · keçən: ' + t.passed_where.map(esc).join('; ') : ''}</div>` : ''}
      ${guard}</section>`;
  }).join('');
  const filters = d.filters.length ? `<div class="tablebox"><table><thead><tr><th>Strategiya</th><th>Alət</th><th>Şərt</th><th>Vəziyyət</th><th>Sübut</th><th></th></tr></thead><tbody>${d.filters.map((f) => `<tr><td>${esc(f.strategy)}</td><td>${esc(f.symbol)}</td><td>${esc(f.label)}</td>
      <td>${f.status === 'active' ? '<span class="tag ok">tətbiq olunur</span>' : '<span class="tag">təklif</span>'}</td><td class="wrap">${esc(f.evidence || '')}</td><td><button class="btn sm" data-unfilter="${f.id}">Sil</button></td></tr>`).join('')}</tbody></table></div>` : '<div class="empty">Uduzma yarılması hələ təkrarlanan zəif yer tapmayıb</div>';
  paint(`<div class="pagehead"><div><span class="eyebrow">Strategiyalar</span><h1>Açıq olanlar qalxır, sönənlər batır</h1>
      <p>Açar strategiyanı tam söndürür (bot yenidən başlayır). Nöqtə uzun tarix testindəki gözləntidir: sağda müsbət, solda mənfi. ${d.tested_at ? 'Test: ' + dayHm(d.tested_at) + (d.test_period ? ', imtahan ' + esc(d.test_period) + '-dən' : '') : ''}</p></div></div>
    <div class="grid g3">${cards}</div>
    <section class="card" style="margin-top:20px"><div class="head"><div><h2>Öyrənilmiş filtrlər</h2><p>Uduzma yarılmasının tapdığı təkrarlanan zəif yerlər</p></div></div>${filters}</section>`, sig);
}

// ------------------------------------------------------------------ Ayarlar + Sağlamlıq
async function pageSettings() {
  const [d, h] = await Promise.all([api('/api/settings'), tryApi('/api/health')]);
  const tabs = ['Sağlamlıq', ...d.sections, 'Hesab'];
  if (!state.setTab || !tabs.includes(state.setTab)) state.setTab = 'Sağlamlıq';
  const draft = state.draft; const dirty = Object.keys(draft).length;
  const sig = JSON.stringify([d.fields.map((f) => f.value), draft, state.setTab, h?.status, h?.restarts_24h, h?.commands?.[0]]);
  const tab = state.setTab;
  let body = '';
  if (tab === 'Sağlamlıq') body = healthHtml(h);
  else if (tab === 'Hesab') body = `<section class="card"><div class="head"><div><h2>Panel girişi</h2><p>Parol ən azı 8 simvol</p></div></div>
      <form class="row" data-pw><input class="input" type="password" name="old" placeholder="Köhnə parol" autocomplete="current-password" required><input class="input" type="password" name="new" placeholder="Yeni parol" autocomplete="new-password" minlength="8" required><button class="btn dark">Dəyiş</button></form>
      <hr class="sep"><button class="btn" data-logout>${icon('out', 15)}Çıxış</button></section>`;
  else {
    const fields = d.fields.filter((f) => f.section === tab);
    body = `<section class="card">${fields.map((f) => fieldHtml(f, d.symbols)).join('') || '<div class="empty">Bu bölmədə ayar yoxdur</div>'}</section>`;
  }
  paint(`<div class="pagehead"><div><span class="eyebrow">Ayarlar</span><h1>İdarə və sağlamlıq</h1><p>Dəyişiklik yoxlanır, köhnə ayarın ehtiyat nüsxəsi saxlanır və bot yenidən başlayır. ${d.backups?.length ? 'Son ehtiyat: ' + esc(d.backups[0]) : ''}</p></div></div>
    <div class="tabs" role="tablist">${tabs.map((t) => `<button role="tab" data-settab="${esc(t)}" aria-selected="${t === tab}">${esc(t)}</button>`).join('')}</div>
    ${body}
    ${dirty ? `<div class="savebar"><span>${dirty} yadda saxlanmamış dəyişiklik</span><div class="row"><button class="btn ghost" style="color:#fff;border-color:rgba(255,255,255,.3)" data-discard>Ləğv et</button><button class="btn primary" data-save>Yadda saxla</button></div></div>` : ''}`, sig);
}
function fieldValue(f) { return Object.prototype.hasOwnProperty.call(state.draft, f.path) ? state.draft[f.path] : f.value; }
function fieldHtml(f, symbols) {
  const v = fieldValue(f); const p = esc(f.path); let ctl = '';
  if (f.kind === 'bool') ctl = `<button class="switch" role="switch" aria-checked="${!!v}" data-fbool="${p}" aria-label="${esc(f.label)}"><span></span></button>`;
  else if (f.kind === 'choice') ctl = `<select class="input" data-fval="${p}" data-kind="choice">${f.choices.map((c) => `<option value="${esc(c)}" ${String(c) === String(v) ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>`;
  else if (f.kind === 'time') ctl = `<input class="input mono" type="time" data-fval="${p}" data-kind="time" value="${esc(v ?? '')}">`;
  else if (f.kind === 'symbols') { const set = new Set(v || []); ctl = `<div class="symbox">${[...new Set([...(symbols || []), ...(v || [])])].map((s) => `<button data-fsym="${p}" data-s="${esc(s)}" aria-pressed="${set.has(s)}">${esc(s)}</button>`).join('')}</div>`; }
  else {
    const has = isNum(f.min) && isNum(f.max);
    ctl = `${has ? `<input type="range" min="${f.min}" max="${f.max}" step="${f.step || 1}" value="${isNum(v) ? v : f.min}" data-fval="${p}" data-kind="${f.kind}" aria-label="${esc(f.label)}">` : ''}<input class="input mono" style="width:96px" type="number" ${has ? `min="${f.min}" max="${f.max}"` : ''} step="${f.step || (f.kind === 'int' ? 1 : 0.01)}" value="${v ?? ''}" placeholder="${v == null ? 'standart' : ''}" data-fval="${p}" data-kind="${f.kind}">`;
  }
  const changed = Object.prototype.hasOwnProperty.call(state.draft, f.path);
  return `<div class="set"><div><b>${esc(f.label)}${changed ? ' <span class="tag warn">dəyişib</span>' : ''}</b><small>${esc(f.help || '')}</small></div><div class="ctl">${ctl}</div></div>`;
}
function healthHtml(h) {
  if (!h) return '<div class="card"><div class="empty">Sağlamlıq məlumatı alınmadı</div></div>';
  const s = h.status || {}; const w = h.watchdog || {};
  const svc = (ic, name, ok, text, meter) => `<div class="svc"><span class="ic" style="background:${ok ? 'var(--lime-soft)' : 'var(--coral-soft)'};color:${ok ? 'var(--lime-deep)' : 'var(--coral-d)'}">${icon(ic, 18)}</span>
    <div><b>${esc(name)}</b><div class="note">${esc(text)}</div>${meter != null ? `<div class="meter ${meter > 0.8 ? 'bad' : meter > 0.5 ? 'warn' : ''}" style="height:7px;margin-top:6px"><i style="width:${clamp(meter, 0.02, 1) * 100}%"></i></div>` : ''}</div><span class="tag ${ok ? 'ok' : 'bad'}">${ok ? 'qaydasında' : 'diqqət'}</span></div>`;
  const fd = w.open_files ?? w.fds ?? null; const fdMax = w.open_files_limit ?? w.fd_limit ?? null;
  const cmds = (h.commands || []).map((c) => `<tr><td class="mono">${esc(c.command)}</td><td>${c.status === 'done' ? '<span class="tag ok">done</span>' : c.status === 'failed' ? '<span class="tag bad">failed</span>' : `<span class="tag">${esc(c.status)}</span>`}</td><td class="wrap">${esc(c.message || '')}</td><td class="mono">${dayHm(c.created_at)}</td></tr>`).join('');
  const ev = (h.events || []).slice(0, 14).map((e) => `<div class="ev"><span class="mono faint">${hm(e.time)}</span><span class="dot ${e.level === 'ERROR' ? 'bad' : e.level === 'WARNING' ? 'warn' : ''}"></span><span>${esc(e.text)}</span></div>`).join('');
  return `<div class="grid g2">
    <section class="card slab"><div class="head"><div><h2>Xidmətlər</h2><p>Bot, MT5 və keşikçi</p></div></div>
      ${svc('refresh', 'Ürək döyüntüsü', !s.stale, s.heartbeat_seconds != null ? secs(s.heartbeat_seconds) + ' əvvəl' : 'məlumat yoxdur', s.heartbeat_seconds != null ? clamp(s.heartbeat_seconds / 180, 0, 1) : null)}
      ${svc('power', 'MT5 bağlantısı', s.mt5_connected, s.mt5_connected ? 'bağlıdır' : 'bağlı deyil')}
      ${svc('play', 'Avtomatik ticarət icazəsi', s.trade_allowed, s.trade_allowed ? 'MT5-də açıqdır' : 'MT5-də bağlıdır')}
      ${svc('shield', 'İlişmə keşikçisi', !w.last_error, w.checked_at ? `son yoxlama ${ago(w.checked_at)}${w.last_restart ? ', son yenidən başlatma ' + ago(w.last_restart) : ''}` : 'hələ yazmayıb')}
      ${svc('refresh', '24 saatda yenidən başlama', (h.restarts_24h || 0) < 5, (h.restarts_24h || 0) + ' dəfə', clamp((h.restarts_24h || 0) / 10, 0, 1))}
      ${fd != null ? svc('book', 'Açıq fayllar', !fdMax || fd / fdMax < 0.8, `${fd}${fdMax ? ' / ' + fdMax : ''}`, fdMax ? fd / fdMax : null) : ''}
      ${s.last_error ? `<div class="note" style="margin-top:10px">Son xəta: ${esc(s.last_error)}</div>` : ''}</section>
    <section class="card"><div class="head"><div><h2>İdarə</h2><p>Əmrlər bota növbə ilə gedir</p></div></div>
      <div class="stack">
        <button class="btn ${s.entries_paused ? 'primary' : ''}" data-cmd="${s.entries_paused ? 'resume' : 'pause'}">${icon(s.entries_paused ? 'play' : 'pause', 15)}${s.entries_paused ? 'Yeni girişləri bərpa et' : 'Yeni girişləri saxla'}</button>
        <button class="btn" data-restart>${icon('refresh', 15)}Botu yenidən başlat</button>
        <button class="btn danger" data-closeall>${icon('x', 15)}Bütün mövqeləri bağla</button></div>
      <hr class="sep"><h3 style="margin-bottom:8px">Qoruma fasilələri</h3>${(h.gates || []).length ? h.gates.map((g) => `<div class="set"><div><b>${esc(g.scope)} · ${esc(g.name)}</b><small>${esc(g.reason || '')} · ${dayHm(g.disabled_until)}-a qədər</small></div></div>`).join('') : '<div class="note">Fasilə yoxdur</div>'}</section>
  </div>
  <section class="card" style="margin-top:20px"><div class="head"><h2>Son əmrlər</h2></div><div class="tablebox"><table><thead><tr><th>Əmr</th><th>Vəziyyət</th><th>Cavab</th><th>Vaxt</th></tr></thead><tbody>${cmds || '<tr><td colspan="4"><div class="empty">Yoxdur</div></td></tr>'}</tbody></table></div></section>
  <section class="card" style="margin-top:20px"><div class="head"><h2>Son hadisələr</h2></div><div class="feed">${ev || '<div class="empty">Yoxdur</div>'}</div></section>`;
}
function setDraft(path, value) {
  const f = state.fields?.find((x) => x.path === path);
  if (f && JSON.stringify(f.value) === JSON.stringify(value)) delete state.draft[path]; else state.draft[path] = value;
  state.sig = ''; refresh();
}

// ------------------------------------------------------------------ events
document.addEventListener('click', async (e) => {
  const t = e.target.closest('button, a'); if (!t) return;
  const d = t.dataset; const O = state.opp;
  if (d.nav && $('#sheet')) $('#sheet').hidden = true;
  if (d.period) { state.period = d.period; state.sig = ''; refresh(); return; }
  if (d.flowmin) { state.flowMin = Number(d.flowmin); state.sig = ''; refresh(); return; }
  if (d.agent) { state.officeSel = d.agent; state.sig = ''; refresh(); return; }
  if (d.ofact) { const on = t.getAttribute('aria-checked') !== 'true'; if (await ask(on ? 'Müdaxilə açılsın?' : 'Müdaxilə bağlansın?', on ? 'Agent özü hərəkət edəcək (yalnız DEMO, sabit limitlər daxilində). Hər müdaxilə Telegram-a gəlir.' : 'Agent yalnız məsləhət verəcək, mövqelərə toxunmayacaq.', on ? 'Aç' : 'Bağla', !on)) { try { await api('/api/office/act', { body: { agent: d.ofact, on } }); toast(on ? 'Müdaxilə açıldı' : 'Müdaxilə bağlandı'); state.sig = ''; refresh(); } catch (err) { toast(err.message, true); } } return; }
  if (d.hakimh) { state.hakimHours = Number(d.hakimh); state.sig = ''; refresh(); return; }
  if (d.tmdays) { state.tmDays = Number(d.tmdays); state.sig = ''; refresh(); return; }
  if (d.tmsym) { state.tmSym = d.tmsym; state.sig = ''; refresh(); return; }
  if (d.tmside) { state.tmSide = d.tmside; state.sig = ''; refresh(); return; }
  if (d.jdays) { state.jDays = Number(d.jdays); state.jMore = 40; state.sig = ''; refresh(); return; }
  if (d.jmore !== undefined) { state.jMore += 120; state.sig = ''; refresh(); return; }
  if (d.cmd) { await command(d.cmd, d.cmd === 'pause' ? 'Yeni girişlər saxlandı' : 'Girişlər bərpa olundu'); return; }
  if (d.restart !== undefined) { if (await ask('Bot yenidən başlasın?', 'Bot dövrəsini tamamlayıb yenidən başlayacaq (təxminən 1 dəqiqə). Açıq mövqelər qalır.', 'Başlat')) command('restart', 'Bot yenidən başladı'); return; }
  if (d.closeall !== undefined) { if (await ask('Hamısı bağlansın?', 'Botun bütün açıq mövqeləri cari qiymətlə bağlanacaq.', 'Bağla', true)) command('close_all', 'Mövqelər bağlandı'); return; }
  if (d.close) { if (await ask(`${d.sym} bağlansın?`, 'Mövqe cari qiymətlə bağlanacaq.', 'Bağla', true)) command('close_position:' + d.close, 'Mövqe bağlandı'); return; }
  if (d.be) { if (await ask(`${d.sym}: stop girişə?`, 'Stop giriş qiymətinə çəkiləcək — bundan sonra bu mövqe zərərlə bağlanmır (spred və sürüşmə istisna).', 'Çək')) command('breakeven:' + d.be, 'Stop girişə çəkildi'); return; }
  if (d.strat) { const on = t.getAttribute('aria-checked') !== 'true'; if (await ask(on ? 'Strategiya açılsın?' : 'Strategiya sönsün?', 'Ayar yadda saxlanacaq və bot yenidən başlayacaq.', on ? 'Aç' : 'Söndür', !on)) { try { await api('/api/strategies/toggle', { body: { name: d.strat, enabled: on } }); toast('Yadda saxlandı, bot yenidən başlayır'); state.sig = ''; refresh(); } catch (err) { toast(err.message, true); } } return; }
  if (d.reset) { command('guard_reset:' + d.reset, 'Cüt yenidən açıldı'); return; }
  if (d.unfilter) { if (await ask('Filtr silinsin?', 'Bot bu şərtdə yenidən girə biləcək və bu filtri bir daha təklif etməyəcək.', 'Sil', true)) command('filter_remove:' + d.unfilter, 'Filtr silindi'); return; }
  if (d.pick) { O.signal = Number(d.pick); O.symbol = d.psym; O.side = d.pside; O.sim = null; O.check = null; state.sig = ''; refresh(); window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
  if (d.unpick !== undefined) { O.signal = null; O.check = null; state.sig = ''; refresh(); return; }
  if (d.oside) { O.side = d.oside; O.sim = O.check = null; O.sl = O.tp = ''; state.sig = ''; refresh(); return; }
  if (d.oscale) { O.scale = d.oscale; O.sl = O.tp = ''; O.sim = O.check = null; state.sig = ''; refresh(); return; }
  if (d.omanaged !== undefined) { O.managed = !O.managed; state.sig = ''; refresh(); return; }
  if (d.osim !== undefined) { oppAction('sim'); return; }
  if (d.ocheck !== undefined) { oppAction('check'); return; }
  if (d.oopen !== undefined) { oppAction('open'); return; }
  if (d.settab) { state.setTab = d.settab; state.sig = ''; refresh(); return; }
  if (d.fbool) { const f = state.fields.find((x) => x.path === d.fbool); setDraft(d.fbool, !fieldValue(f)); return; }
  if (d.fsym) { const f = state.fields.find((x) => x.path === d.fsym); const set = new Set(fieldValue(f) || []); set.has(d.s) ? set.delete(d.s) : set.add(d.s); setDraft(d.fsym, [...set]); return; }
  if (d.discard !== undefined) { state.draft = {}; state.sig = ''; refresh(); return; }
  if (d.save !== undefined) {
    const n = Object.keys(state.draft).length;
    if (!(await ask('Ayarlar yadda saxlansın?', `${n} dəyişiklik yoxlanıb yazılacaq, köhnə ayarın nüsxəsi saxlanacaq və bot yenidən başlayacaq.`, 'Yadda saxla'))) return;
    try { const r = await api('/api/settings', { body: { changes: state.draft } }); state.draft = {}; toast((r.changes || []).length ? 'Saxlandı: ' + r.changes.join('; ') : 'Saxlandı, bot yenidən başlayır'); state.sig = ''; refresh(); } catch (err) { toast(err.message, true); }
    return;
  }
  if (d.logout !== undefined) { await api('/api/logout', { body: {} }).catch(() => {}); renderLogin(); return; }
});
document.addEventListener('change', (e) => {
  const t = e.target; const O = state.opp;
  if (t.matches('[data-osym]')) { O.symbol = t.value; O.sl = O.tp = ''; O.sim = O.check = null; state.sig = ''; refresh(); return; }
  if (t.matches('[data-osl]')) { O.sl = t.value.trim(); O.sim = O.check = null; state.sig = ''; refresh(); return; }
  if (t.matches('[data-otp]')) { O.tp = t.value.trim(); O.sim = O.check = null; state.sig = ''; refresh(); return; }
  if (t.matches('[data-orisk]')) { O.risk = clamp(Number(t.value) || 1, 0.05, 5); O.check = null; state.sig = ''; refresh(); return; }
  if (t.matches('[data-fval]')) {
    const kind = t.dataset.kind; let v = t.value;
    if (kind === 'int') v = v === '' ? null : parseInt(v, 10); else if (kind === 'float') v = v === '' ? null : parseFloat(v);
    else if (kind === 'choice') { const f = state.fields.find((x) => x.path === t.dataset.fval); const c = f?.choices.find((x) => String(x) === v); v = c ?? v; }
    setDraft(t.dataset.fval, v);
  }
});
document.addEventListener('submit', async (e) => {
  const f = e.target;
  if (f.matches('[data-pw]')) { e.preventDefault(); const fd = new FormData(f); try { await api('/api/password', { body: { old: fd.get('old'), new: fd.get('new') } }); toast('Parol dəyişdi'); f.reset(); } catch (err) { toast(err.message, true); } }
});
document.addEventListener('visibilitychange', () => { if (!document.hidden && $('#main')) refresh(); });
window.addEventListener('hashchange', route);

// keep the settings field list for the change handlers

// ------------------------------------------------------------------ Ofis: the office of agents (src/office)
const OFFICE = [ // id, place in the room, shirt colour
  ['direktor', 1015, 52, '#131915'], ['analitik', 110, 250, '#7FA61A'], ['xeber', 320, 250, '#F0AE2E'], ['tarixci', 110, 470, '#8A6FD1'],
  ['treyder', 610, 410, '#3E7BFA'], ['hakim', 850, 410, '#2A332D'], ['muhafizeci', 1080, 250, '#2F6BE8'], ['risk', 1160, 590, '#C23E19'],
  ['texnik', 230, 650, '#626C65'], ['muhasib', 470, 650, '#4D7300'], ['tedqiqatci', 710, 650, '#98A099'],
];
const OFFICE_NAMES = { direktor: 'Direktor', analitik: 'Bazar analitiki', xeber: 'Xəbər müxbiri', tarixci: 'Tarixçi', treyder: 'Treyder', hakim: 'Hakim',
  muhafizeci: 'Mühafizəçi', risk: 'Risk meneceri', texnik: 'Texnik', muhasib: 'Mühasib', tedqiqatci: 'Tədqiqatçı' };
const OFFICE_SKIN = ['#F1D3B5', '#E3B895', '#C99A74', '#F5DCC4'];
const OF_LAMP = { working: '#4D7300', act: '#3E7BFA', alert: '#F0AE2E', idle: '#98A099', error: '#C23E19', off: '#C9CEC3' };
const OF_WORD = { working: 'işləyir', act: 'müdaxilə edir', alert: 'diqqət', idle: 'gözləyir', error: 'xəta', off: 'işə düşməyib' };
const OF_VERDICT = { right: ['düz', 'up'], wrong: ['səhv', 'down'], mistake: ['səhv', 'down'], neutral: ['fərqsiz', 'muted'], unknown: ['bilinmir', 'muted'], noted: ['qeyd', 'muted'] };
async function pageOffice() {
  const d = await api('/api/office?decisions=200');
  const agents = Object.fromEntries((d.agents || []).map((a) => [a.name, a]));
  const now = Date.now();
  const fresh = (a) => a && (now - (when(a.updated_at) || 0)) < 10 * 60 * 1000;
  const lastAct = {};
  (d.decisions || []).forEach((x) => { if (x.acted && ['muhafizeci', 'texnik'].includes(x.agent) && !lastAct[x.agent]) lastAct[x.agent] = x; });
  const status = (id) => {
    const a = agents[id];
    if (!a || !fresh(a)) return 'off';
    if (lastAct[id] && now - (when(lastAct[id].time) || 0) < 10 * 60 * 1000) return 'act';
    return OF_LAMP[a.status] ? a.status : 'working';
  };
  const sel = state.officeSel; const selA = agents[sel] || {}; const st = (d.stats || {})[sel] || {};
  const room = OFFICE.map(([id, x, y, shirt], i) => {
    const s = status(id), a = agents[id] || {};
    const scr = s === 'act' ? '#7FB0FF' : s === 'alert' ? '#F0AE2E' : s === 'error' ? '#F26A43' : s === 'off' || s === 'idle' ? '#626C65' : '#C6F432';
    const say = a.say || (s === 'off' ? 'Bot yenidən başladılanda işə düşəcəm' : '…');
    return `<button type="button" class="ofagent ${s === 'act' ? 'act' : ''} ${s === 'off' || s === 'idle' ? 'idle' : ''} ${id === sel ? 'sel' : ''}" data-agent="${id}" style="left:${x}px;top:${y}px" aria-label="${esc(OFFICE_NAMES[id])}: ${esc(OF_WORD[s])}">
      <span class="bub" style="animation-delay:${(i * 0.37).toFixed(2)}s">${esc(say)}</span>
      <span class="head" style="background:${OFFICE_SKIN[i % 4]}"></span><span class="body" style="background:${shirt}"></span>
      <span class="mon" style="--scr:${scr}"><i></i><i></i><i></i></span><span class="desk"></span>
      <span class="tag"><i style="background:${OF_LAMP[s]}"></i>${esc(OFFICE_NAMES[id])}</span></button>`;
  }).join('');
  const live = (d.agents || []).some(fresh);
  const feed = (d.decisions || []).slice(0, 4).map((x) => `<div class="row"><b>${esc(OFFICE_NAMES[x.agent] || x.agent)}</b> · ${esc(x.subject)}: ${esc(x.reason)}</div>`).join('')
    || '<div class="row" style="color:#98A099">Hələ qeyd yoxdur</div>';
  const papers = live ? [['ofp1', 3.6, 0], ['ofp6', 4.4, 1.2], ['ofp2', 2.8, .8], ['ofp3', 3.2, 1.6], ['ofp4', 3, 2.2], ['ofp5', 5.2, .4]]
    .map(([k, t, dl]) => `<i class="ofpaper" style="animation:${k} ${t}s linear ${dl}s infinite"></i>`).join('') : '';
  const texnik = agents.texnik;
  const mine = (d.decisions || []).filter((x) => x.agent === sel).slice(0, 8);
  const learn = (d.param_history || []).filter((h) => h.agent === sel).slice(0, 6);
  const params = (d.params || []).filter((p) => p.agent === sel);
  const canSwitch = sel in (d.act || {}); const on = !!(d.act || {})[sel];
  const k = d.kpi || {}; const today = d.today || {};
  const html = `<div class="pagehead"><div><div class="eyebrow">Canlı ofis</div><h1>Kim indi nə edir</h1></div>
    <div style="display:flex;gap:8px;flex-wrap:wrap"><span class="chip">Açıq mövqe <b class="mono">${isNum(k.open) ? k.open : '–'}</b></span>
      <span class="chip">Bu gün <b class="mono ${cls(k.today_pnl)}">${money(k.today_pnl, true)}</b></span>
      <span class="chip" style="background:#E3ECFF;color:#1F4FC0"><b>${today.acted || 0} müdaxilə · ${today.mistakes || 0} səhv</b></span>
      ${d.enabled === false ? '<span class="chip warn"><b>Ofis söndürülüb (config: office.enabled)</b></span>' : ''}</div></div>
    ${live ? '' : '<div class="card flat" style="margin-bottom:14px"><b>Agentlər hələ işə düşməyib.</b> <span class="muted">Ayarlar → Sağlamlıq → “Botu yenidən başlat”. Agentlər botun içində işləyir və bot yeni kodu yalnız yenidən başlayanda yükləyir.</span></div>'}
    <div class="ofwrap"><section class="ofroom" aria-label="Ofis otağı"><div class="wall"></div><div class="floor"></div><div class="window"></div>
      <div class="board"><div class="h"><span>Ortaq lövhə</span><span class="mono" style="color:#98A099">${esc(hm(new Date()))}</span></div>${feed}</div>
      <div class="cabin"></div><div class="door"><span style="left:0;right:0;top:-24px;text-align:center">Çıxış · bazar</span></div>
      <div class="rack ${texnik && texnik.status === 'alert' ? 'down' : ''}" title="MT5"><i style="top:14px"></i><i style="top:34px;animation-delay:.4s"></i><i style="top:54px;animation-delay:.8s"></i></div>
      ${papers}${room}</section></div>
    <div class="oflegend" style="margin:10px 4px 16px">${['working', 'act', 'alert', 'idle', 'off'].map((s) => `<span><i style="background:${OF_LAMP[s]}"></i>${OF_WORD[s]}</span>`).join('')}<span class="muted">· ağ kağızlar masalar arası ötürülən məlumatdır</span></div>
    <div class="grid" style="display:flex;gap:16px;flex-wrap:wrap;align-items:stretch">
      <div class="card" style="flex:1 1 440px;display:flex;flex-direction:column;gap:12px">
        <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap"><span style="width:44px;height:44px;border-radius:50%;background:${(OFFICE.find((o) => o[0] === sel) || [])[3] || '#ccc'}"></span>
          <div style="flex:1;min-width:180px"><h2>${esc(OFFICE_NAMES[sel])}</h2><div class="muted" style="font-size:12.5px">${esc(selA.role || '')}</div></div>
          <span class="chip">${st.n || 0} qərar</span><span class="chip ok">${st.rights || 0} düz</span><span class="chip ${st.mistakes ? 'bad' : ''}">${st.mistakes || 0} səhv</span></div>
        <div style="font-size:13px;padding:10px 12px;border-radius:12px;background:var(--card2)">${esc(selA.say || 'Hələ danışmayıb')}</div>
        <div class="eyebrow">Son qərarlar</div>
        ${mine.length ? mine.map((x) => { const v = OF_VERDICT[x.verdict] || (x.acted && ['muhafizeci', 'texnik'].includes(x.agent) ? ['icra', 'up'] : ['gözləyir', 'muted']);
          return `<div style="display:flex;gap:10px;padding:7px 0;border-top:1px solid var(--line);font-size:12.5px"><span class="mono faint">${esc(dayHm(x.time))}</span><span style="flex:1">${esc(x.subject)} · ${esc(x.reason)}${x.mistake ? `<div class="down" style="font-size:11.5px">${esc(x.mistake)}</div>` : ''}</span><b class="${v[1]}" style="font-size:11px">${v[0]}</b></div>`; }).join('')
          : '<div class="empty">Hələ qərar yoxdur</div>'}
      </div>
      <div class="card" style="flex:1 1 300px;display:flex;flex-direction:column;gap:10px">
        <div class="eyebrow">Öyrəndiyi ayarlar</div>
        ${params.length ? params.map((p) => `<div style="display:flex;justify-content:space-between;gap:8px;font-size:12.5px"><span>${esc(p.key)}</span><span class="mono">${num(p.value, 2)} <span class="faint">(${num(p.low, 2)}–${num(p.high, 2)})</span></span></div>`).join('') : '<div class="muted" style="font-size:12.5px">Öyrənilən ayarı yoxdur</div>'}
        <div class="eyebrow" style="margin-top:6px">Ağıllanma tarixçəsi</div>
        ${learn.length ? learn.map((h) => `<div style="padding:8px 10px;border-radius:10px;background:var(--lime-soft);font-size:12.5px"><div style="display:flex;justify-content:space-between"><span>${esc(h.key)}</span><span class="mono">${h.old == null ? '–' : num(h.old, 2)} → ${num(h.new, 2)}</span></div><div class="muted" style="font-size:11.5px">${esc(dayHm(h.time))} · ${esc(h.reason || '')}</div></div>`).join('') : '<div class="muted" style="font-size:12.5px">Hələ dəyişiklik yoxdur</div>'}
        <div style="margin-top:auto;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;border-radius:12px;border:1px solid var(--line2);font-size:13px">
          <span>Müdaxilə edə bilər${canSwitch ? '' : '<div class="muted" style="font-size:11.5px">Bu agent yalnız məsləhət verir</div>'}</span>
          <button type="button" class="ofswitch" role="switch" aria-checked="${on}" aria-label="${esc(OFFICE_NAMES[sel])}: müdaxilə" data-ofact="${sel}" ${canSwitch ? '' : 'disabled'}></button></div>
        <div class="muted" style="font-size:11.5px">Qırmızı xətt: risk 1%, gündəlik və həftəlik limitlər, REAL hesab heç bir agentin əlində deyil.</div>
      </div></div>`;
  const changed = paint(html, JSON.stringify([d.agents, (d.decisions || []).slice(0, 8).map((x) => [x.id, x.verdict]), d.param_history, d.act, d.kpi, d.today, sel]));
  if (changed) fitOffice();
}
function fitOffice() {
  /* the room is drawn at 1376×810 and zoomed to the screen width (clicks stay exact with CSS zoom) */
  const wrap = $('.ofwrap'), room = $('.ofroom'); if (!wrap || !room) return;
  room.style.zoom = String(Math.min(1, wrap.clientWidth / 1376));
}
window.addEventListener('resize', () => { if (state.page === 'ofis') fitOffice(); });
const _pageSettings = pageSettings;
pageSettings = async function () { const d = await tryApi('/api/settings'); if (d) state.fields = d.fields; return _pageSettings(); };
PAGES.find((p) => p.key === 'ayarlar').fn = () => pageSettings();

// ------------------------------------------------------------------ login + start
async function renderLogin() {
  clearTimeout(state.timer);
  const s = await fetch('/api/session', { credentials: 'same-origin' }).then((r) => r.json()).catch(() => ({}));
  const setup = !s.has_user && s.can_setup;
  $('#app').innerHTML = `<div class="login"><div class="card slab" data-tilt="6" style="padding:30px;width:min(440px,100%)">
    <div class="logo" style="margin-bottom:18px"><span class="cube">${LOGO}</span><b>Kairos</b></div>
    <h1 style="font-size:28px">${setup ? 'İlk girişi yaradın' : 'Daxil olun'}</h1>
    <p class="muted" style="margin:6px 0 18px">${setup ? 'Bu yalnız serverin özündən (SSH tuneli ilə) mümkündür.' : !s.has_user ? 'Giriş hələ yaradılmayıb. Serverdən SSH tuneli ilə açın.' : 'Ticarət botunun idarə paneli.'}</p>
    ${s.has_user || setup ? `<form id="lf"><label class="field">İstifadəçi adı<input class="input" name="username" autocomplete="username" required></label>
      <label class="field">Parol<input class="input" name="password" type="password" autocomplete="${setup ? 'new-password' : 'current-password'}" minlength="${setup ? 8 : 1}" required></label>
      <button class="btn primary" style="padding:12px">${setup ? 'Yarat və daxil ol' : 'Daxil ol'}</button><div class="note down" id="lerr"></div></form>` : ''}</div></div>`;
  bindTilt($('#app'));
  const form = $('#lf');
  if (form) form.onsubmit = async (e) => {
    e.preventDefault(); const fd = new FormData(form);
    try { await api(setup ? '/api/setup' : '/api/login', { body: { username: fd.get('username'), password: fd.get('password') } }); shell(); route(); }
    catch (err) { $('#lerr').textContent = err.message; }
  };
}
(async function start() {
  const s = await fetch('/api/session', { credentials: 'same-origin' }).then((r) => r.json()).catch(() => ({}));
  if (!s.authenticated) { renderLogin(); return; }
  shell(); route();
})();
