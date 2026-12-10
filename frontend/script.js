/* ========= helpers ========= */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const delay = ms => new Promise(r => setTimeout(r, ms));
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { } }
};
const SUBJECTS = ['Mathematics', 'Science', 'Language', 'Social Studies', 'Health', 'Art'];
const STATUS = { review: 'Under review', verified: 'Verified correct', correction: 'Needs correction' };
const TITLES = { dashboard: 'Dashboard', planner: 'Lesson Planner', quiz: 'Quiz Generator', multi: 'Multigrade Assistant', studio: 'Visual & Audio Studio', library: 'Offline Library', verify: 'Verification', progress: 'Progress Dashboard', account: 'Account', lesson: 'Lesson' };

let lib = store.get('tb_lib', []);
let user = store.get('tb_session', null);
let records = [];
const saveRecords = () => { store.set('tb_records_' + user.id, records); refreshNotifications(); };
let verFilter = 'all';
const last = {};

/* =====================================================
   API CLIENT (Stage 2B.1)
   =====================================================
   Security tradeoffs of browser token storage (documented
   as required):

   * Tokens live in localStorage (key: 'tb_tokens'), the
     only persistent option for a no-backend-frontend
     vanilla app. Any XSS could read them, so the app
     never logs token values, uses esc() on all rendered
     content, and the access-token lifetime is short
     (8h server-side).
   * Passwords are NEVER stored. The legacy plaintext
     'tb_users' store is deleted on load.
   * Token storage is isolated from tb_lib (offline
     library), tb_theme, and tb_read_notifs_* — clearing
     auth state never touches those keys.
   * The refresh token is single-purpose; on any
     unrecoverable 401 both tokens are cleared.
   ===================================================== */
const API_BASE = (window.TB_API_BASE || 'http://127.0.0.1:8000').replace(/\/+$/, '');
if (API_BASE.includes('YOUR_USERNAME')) {
  // Deployment misconfiguration: frontend/config.js still has the placeholder.
  console.error('[TeachBridge] Replace YOUR_USERNAME in frontend/config.js with your PythonAnywhere username before deploying.');
}
const tokens = {
  get() { return store.get('tb_tokens', null); },
  set(v) { store.set('tb_tokens', v); },
  clear() { store.set('tb_tokens', null); }
};
let refreshInFlight = null;

function apiErrorMessage(data, fallback) {
  if (!data) return fallback;
  if (typeof data.detail === 'string') return data.detail;
  if (typeof data.error === 'string') return data.error;
  // DRF field errors: {username: ["A user with ..."], ...}
  const first = Object.values(data)[0];
  if (Array.isArray(first) && typeof first[0] === 'string') return first[0];
  if (typeof first === 'string') return first;
  return fallback;
}

async function tryRefresh() {
  if (refreshInFlight) return refreshInFlight;   // one refresh at a time — no loops
  refreshInFlight = (async () => {
    const t = tokens.get();
    if (!t || !t.refresh) return false;
    try {
      const res = await fetch(API_BASE + '/api/auth/token/refresh/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh: t.refresh })
      });
      if (!res.ok) return false;
      const data = await res.json();
      tokens.set({ refresh: t.refresh, access: data.access });
      return true;
    } catch (e) { return false; }
  })();
  try { return await refreshInFlight; } finally { refreshInFlight = null; }
}

/**
 * Central request wrapper.
 * - JSON in/out, Bearer access token attached when present.
 * - Network failure → {network:true} error with a friendly message.
 * - 401 → attempt one refresh, retry the request ONCE; if that fails,
 *   auth state is cleared and a 401 error is thrown. No loops.
 */
async function api(path, { method = 'GET', body, auth = true, _retried = false } = {}) {
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const t = tokens.get();
  if (auth && t && t.access) headers['Authorization'] = 'Bearer ' + t.access;

  let res;
  try {
    res = await fetch(API_BASE + path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body)
    });
  } catch (e) {
    const err = new Error('Cannot reach the server. You can still use saved materials offline.');
    err.network = true;
    throw err;
  }

  if (res.status === 401 && auth && !_retried) {
    const refreshed = await tryRefresh();
    if (refreshed) return api(path, { method, body, auth, _retried: true });
    tokens.clear();
    const err = new Error('Your session has expired. Please sign in again.');
    err.status = 401;
    throw err;
  }

  if (res.status === 403) {
    const data = await res.json().catch(() => null);
    const err = new Error(apiErrorMessage(data, 'You do not have permission to do this.'));
    err.status = 403;
    err.data = data;
    throw err;
  }

  if (!res.ok) {
    const data = await res.json().catch(() => null);
    const err = new Error(apiErrorMessage(data, 'Request failed (' + res.status + ').'));
    err.status = res.status;
    err.data = data;
    throw err;
  }

  if (res.status === 204) return null;
  return res.json();
}

/* ---- Auth API helpers ---- */
async function apiLogin(username, password) {
  const data = await api('/api/auth/token/', { method: 'POST', auth: false, body: { username, password } });
  tokens.set({ access: data.access, refresh: data.refresh });
  return api('/api/me/');
}

async function apiRegister({ username, email, full_name, password }) {
  await api('/api/auth/register/', {
    method: 'POST', auth: false,
    body: { username, email: email || '', full_name: full_name || '', password }
  });
  // Backend returns tokens too, but log in through the standard flow
  // so the session always starts from a verified /api/me/ call.
  return apiLogin(username, password);
}

/* Remove the legacy plaintext-password user store (one-time cleanup) */
try { localStorage.removeItem('tb_users'); } catch (e) { }

function toast(msg, type = 'ok') {
  const t = document.createElement('div');
  t.className = 'toast ' + type; t.textContent = msg;
  $('#toasts').appendChild(t);
  setTimeout(() => t.remove(), 3200);
}

/* ========= setup selects & chips ========= */
/* Subjects stay local (the backend accepts any subject string).
   Countries, languages and grades come from GET /api/meta/ (Stage 2B.2). */
$$('select[data-subjects]').forEach(s => s.innerHTML = SUBJECTS.map(g => `<option>${g}</option>`).join(''));

/* =====================================================
   COURSE METADATA (Stage 2B.2) — GET /api/meta/
   countries: [{name, grades[], languages[]}], languages: []
   ===================================================== */
const META = { countries: [], byName: new Map(), languages: [], loaded: false, failed: false };
let currentCountry = store.get('tb_country', null);

function fillSelect(sel, values, opts = {}) {
  if (!sel) return;
  const prev = opts.keep !== false ? sel.value : '';
  const html = values.map(v => `<option value="${esc(v)}">${esc(v)}</option>`).join('');
  if (opts.placeholder) {
    sel.innerHTML = `<option value="" disabled ${prev && values.includes(prev) ? '' : 'selected'}>${esc(opts.placeholder)}</option>` + html;
  } else {
    sel.innerHTML = html;
  }
  if (prev && values.includes(prev)) sel.value = prev;
  sel.disabled = opts.disabled || false;
}

const countryData = name => META.byName.get(name) || null;
const gradesFor = name => (countryData(name) || {}).grades || [];
const languagesFor = name => (countryData(name) || {}).languages || [];

/** Rebuild the multigrade chips from the current country's grades,
    preserving still-valid selections. */
function renderMultiChips(grades) {
  const box = $('#multi-grades');
  if (!box) return;
  if (!grades.length) {
    box.innerHTML = '<span class="hint" id="multi-grades-note">No grades available.</span>';
    return;
  }
  const selected = $$('.chip.on', box).map(c => c.textContent).filter(g => grades.includes(g));
  const keep = selected.length ? selected : grades.slice(0, 2);
  box.innerHTML = grades.map(g => `<button type="button" class="chip ${keep.includes(g) ? 'on' : ''}">${esc(g)}</button>`).join('');
}

/** Apply a country everywhere: selects, languages, multigrade chips.
    Grades are always Grade 1–12 (fixed list from the API), so they are
    never changed when the country changes. */
function applyCountry(name) {
  if (!META.byName.has(name)) return;
  currentCountry = name;
  store.set('tb_country', name);
  const langs = languagesFor(name);
  $$('select[data-country]').forEach(s => { s.value = name; });
  $$('select[data-language]').forEach(s => fillSelect(s, langs));
  // Grades stay Grade 1–12 — only refresh if they are still showing the
  // placeholder (first load).
  $$('select[data-grades]').forEach(s => {
    if (!s.value || s.options[0]?.disabled) fillSelect(s, META.grades || []);
  });
  renderMultiChips(META.grades || []);
}

function setMetaState(message, { disabled } = {}) {
  const ph = `<option value="" selected disabled>${esc(message)}</option>`;
  $$('select[data-country]').forEach(s => { s.innerHTML = ph; s.disabled = true; });
  $$('select[data-language]').forEach(s => { s.innerHTML = ph; s.disabled = true; });
  $$('select[data-grades]').forEach(s => { s.innerHTML = ph; s.disabled = true; });
  const box = $('#multi-grades');
  if (box) { box.innerHTML = `<span class="hint" id="multi-grades-note">${esc(message)}</span>`; }
}

function loadMetaFromData(data) {
  const list = (data && Array.isArray(data.countries)) ? data.countries.filter(c => c && c.name && Array.isArray(c.grades)) : [];
  if (!list.length) return false;
  META.countries = list.map(c => c.name);
  META.byName = new Map(list.map(c => [c.name, c]));
  META.languages = Array.isArray(data.languages) ? data.languages : [];
  // All countries return the same Grade 1–12 list — take it from the first entry.
  META.grades = list[0].grades;
  META.loaded = true;
  META.failed = false;
  $$('select[data-country]').forEach(s => fillSelect(s, META.countries, { keep: false }));
  // Populate grades once for every grade select
  $$('select[data-grades]').forEach(s => fillSelect(s, META.grades));
  renderMultiChips(META.grades);
  const start = currentCountry && META.byName.has(currentCountry) ? currentCountry : META.countries[0];
  applyCountry(start);
  return true;
}

let metaLoading = false;
async function initMeta() {
  if (metaLoading || META.loaded) return;
  metaLoading = true;
  setMetaState('Loading course data…');
  try {
    // /api/meta/ is public — skip auth so a token expiry never blocks it.
    const data = await api('/api/meta/', { auth: false });
    if (!loadMetaFromDataWithDropdowns(data)) throw new Error('Metadata response contained no countries.');
    store.set('tb_meta_cache', { countries: data.countries, languages: META.languages });
  } catch (err) {
    const cache = store.get('tb_meta_cache', null);
    if (cache && loadMetaFromDataWithDropdowns(cache)) {
      toast('Using saved course data (offline).', 'warn');
      return;
    }
    META.loaded = false;
    META.failed = true;
    setMetaState('Metadata unavailable');
    toast('Could not load course metadata. Lesson tools need a connection once.', 'err');
  } finally {
    metaLoading = false;
  }
}

/* Country selects drive grades/languages everywhere */
$$('select[data-country]').forEach(s => s.addEventListener('change', () => applyCountry(s.value)));

/* =====================================================
   SEARCHABLE COUNTRY DROPDOWN (Stage custom)
   Replaces every <select data-country> with a custom
   keyboard-accessible searchable widget.
   ===================================================== */
/* =====================================================
   SEARCHABLE COUNTRY DROPDOWN
   One document-level listener handles all instances.
   ===================================================== */
let _openCsearch = null; // currently open dropdown instance

function buildSearchableCountryDropdown(nativeSelect) {
  if (nativeSelect._tbSearchable) return;
  nativeSelect._tbSearchable = true;
  nativeSelect.classList.add('hide');

  const wrap = document.createElement('div');
  wrap.className = 'csearch-wrap';
  nativeSelect.insertAdjacentElement('afterend', wrap);

  const display = document.createElement('button');
  display.type = 'button';
  display.className = 'csearch-display';
  display.setAttribute('aria-haspopup', 'listbox');
  display.setAttribute('aria-expanded', 'false');
  wrap.appendChild(display);

  const panel = document.createElement('div');
  panel.className = 'csearch-panel hide';
  panel.setAttribute('role', 'listbox');
  wrap.appendChild(panel);

  const searchWrap = document.createElement('div');
  searchWrap.className = 'csearch-search-wrap';
  searchWrap.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>';
  const searchInput = document.createElement('input');
  searchInput.type = 'search';
  searchInput.className = 'csearch-input';
  searchInput.placeholder = 'Search country…';
  searchInput.setAttribute('aria-label', 'Search country');
  searchWrap.appendChild(searchInput);
  panel.appendChild(searchWrap);

  const list = document.createElement('div');
  list.className = 'csearch-list';
  panel.appendChild(list);

  function renderList(filter) {
    const q = (filter || '').toLowerCase();
    const opts = [...nativeSelect.options].filter(o => o.value && (!q || o.text.toLowerCase().includes(q)));
    list.innerHTML = '';
    if (!opts.length) { list.innerHTML = '<div class="csearch-empty">No countries found</div>'; return; }
    opts.forEach(o => {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'csearch-item' + (o.value === nativeSelect.value ? ' selected' : '');
      item.setAttribute('role', 'option');
      item.setAttribute('aria-selected', String(o.value === nativeSelect.value));
      item.dataset.value = o.value;
      item.textContent = o.text;
      list.appendChild(item);
    });
  }

  function updateDisplay() {
    const sel = nativeSelect.options[nativeSelect.selectedIndex];
    display.textContent = (sel && sel.value) ? sel.text : 'Select country…';
  }

  function openPanel() {
    // Close any other open dropdown first
    if (_openCsearch && _openCsearch !== inst) _openCsearch.closePanel();
    _openCsearch = inst;
    panel.classList.remove('hide');
    display.setAttribute('aria-expanded', 'true');
    searchInput.value = '';
    renderList('');
    requestAnimationFrame(() => searchInput.focus());
  }

  function closePanel() {
    panel.classList.add('hide');
    display.setAttribute('aria-expanded', 'false');
    if (_openCsearch === inst) _openCsearch = null;
  }

  // Store instance reference for cross-instance coordination
  const inst = { closePanel, wrap };

  // Toggle on display button click — stop propagation so the document
  // listener does NOT immediately close the panel we just opened.
  display.addEventListener('click', e => {
    e.stopPropagation();
    panel.classList.contains('hide') ? openPanel() : closePanel();
  });

  // Keep panel open when interacting inside it
  panel.addEventListener('click', e => {
    e.stopPropagation();
    const item = e.target.closest('.csearch-item');
    if (!item) return;
    nativeSelect.value = item.dataset.value;
    nativeSelect.dispatchEvent(new Event('change', { bubbles: true }));
    updateDisplay();
    closePanel();
  });

  // Filter while typing — panel must stay open
  searchInput.addEventListener('input', e => { e.stopPropagation(); renderList(searchInput.value); });
  searchInput.addEventListener('keydown', e => { e.stopPropagation(); if (e.key === 'Escape') closePanel(); });

  // Rebuild when native options are replaced (fillSelect)
  const obs = new MutationObserver(() => { updateDisplay(); if (!panel.classList.contains('hide')) renderList(searchInput.value); });
  obs.observe(nativeSelect, { childList: true });

  nativeSelect._tbUpdateDisplay = updateDisplay;
  updateDisplay();
}

// Single document listener closes any open dropdown when clicking outside
document.addEventListener('click', () => { if (_openCsearch) _openCsearch.closePanel(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && _openCsearch) _openCsearch.closePanel(); });

function initSearchableDropdowns() {
  $$('select[data-country]').forEach(buildSearchableCountryDropdown);
}

// Hook into meta load: rebuild searchable dropdowns after data arrives
const _origLoadMetaFn = loadMetaFromData;
function loadMetaFromDataWithDropdowns(data) {
  const result = _origLoadMetaFn(data);
  if (result) setTimeout(initSearchableDropdowns, 0);
  return result;
}

/* ========= navigation ========= */
function go(view) {
  // Verification is restricted to server-verified inspector accounts.
  if (view === 'verify' && (!user || user.role !== 'inspector')) {
    if (user) toast('Verification is available to inspector accounts only.', 'warn');
    view = 'dashboard';
  }
  $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + view));
  $$('.nav-btn[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === view));
  document.body.classList.toggle('on-dashboard', view === 'dashboard');
  $('#view-title').textContent = TITLES[view] || view;
  closeMenu();
  if (typeof closeNotifPanel === 'function') closeNotifPanel();
  // Persist across page refresh (session-scoped, cleared when tab closes)
  try { sessionStorage.setItem('tb_last_view', view); } catch (_) {}
  if (view === 'dashboard') renderDashboard();
  if (view === 'library') renderLib();
  if (view === 'verify') renderVer();
  if (view === 'progress') renderProg();
}
$$('.nav-btn[data-view]').forEach(b => b.onclick = () => go(b.dataset.view));
const openMenu = () => { $('#sidebar').classList.add('open'); $('#overlay').classList.add('show'); };
const closeMenu = () => { $('#sidebar').classList.remove('open'); $('#overlay').classList.remove('show'); };
$('#menu').onclick = openMenu; $('#overlay').onclick = closeMenu;

/* ========= online / offline ========= */
function net() {
  const on = navigator.onLine;
  $('#net-pill').classList.toggle('off', !on);
  $('#net-text').textContent = on ? 'Online' : 'Offline mode';
}
addEventListener('online', () => { net(); toast('Back online', 'ok'); });
addEventListener('offline', () => { net(); toast('You are offline. Saved materials still work.', 'warn'); });
net();

/* ========= UI builders ========= */
const acc = (title, body, open = false) => `<div class="acc ${open ? 'open' : ''}"><button type="button" class="acc-h">${title}</button><div class="acc-b">${body}</div></div>`;
const ul = a => '<ul>' + a.map(x => `<li>${x}</li>`).join('') + '</ul>';
const card = item => `<article class="card"><div class="card-top"><h3>${esc(item.title)}</h3><span class="tag">${item.type}</span></div>${item.html}
  <div class="actions"><button class="btn ghost" data-print>Print</button><button class="btn" data-save>Save to library</button></div></article>`;

/* =====================================================
   BACKEND BRIDGE
   The Lesson Planner is backed by the real API (Stage 2B.3,
   POST /api/generate/). lessonFromApi() adapts the backend
   lesson contract to the structured shape used by the local
   renderer and the offline library, so saved lessons keep
   working offline with the existing library code.
   Quiz / Multigrade / Studio keep their local builders below.
   ===================================================== */
function lessonStatus(raw) {
  const t = String(raw || '').toLowerCase();
  if (t.includes('verif')) return 'verified';
  if (t.includes('correct')) return 'correction';
  return 'review';
}

function lessonFromApi(res) {
  const dur = Number(res.duration);
  const l = {
    subject: res.subject || '',
    grade: res.grade || '',
    grades: Array.isArray(res.grades) && res.grades.length ? res.grades : [res.grade || ''],
    topic: res.topic || '',
    duration: res.duration != null && res.duration !== '' && Number.isFinite(dur) && dur > 0 ? dur : 45,
    status: lessonStatus(res.status),
    objectives: Array.isArray(res.objectives) ? res.objectives : [],
    methodologies: Array.isArray(res.methodologies) ? res.methodologies : [],
    activities: (Array.isArray(res.activities) ? res.activities : []).map(a => ({
      name: a && a.name != null ? a.name : '',
      minutes: a && a.minutes != null ? a.minutes : 0,
      desc: a && a.description != null ? a.description : ''
    })),
    assessment: Array.isArray(res.assessment) ? res.assessment : [],
    explanation: res.simple_explanation || '',
    lessonPlan: res.lesson_plan || '',
    exercises: (Array.isArray(res.exercises) ? res.exercises : []).map(e => ({
      question: e && e.question != null ? e.question : '',
      answer: e && e.answer != null ? e.answer : ''
    })),
    language: res.language || '',
    level: res.level || '',
    questionTypes: Array.isArray(res.question_types) ? res.question_types : [],
    backendId: res.id
  };
  return {
    type: 'Lesson plan',
    title: res.title || `${l.subject}: ${l.topic} (${l.grade})`,
    structured: l,
    html: buildLessonBody(l),
    backendId: res.id,
    api: true
  };
}

async function buildQuiz(d, form) {
  const t = esc(d.topic), n = +d.count;
  const types = $$('input[name=types]:checked', form).map(c => c.value);
  const hint = { support: 'Hint: think of what you see around you.', standard: '', advanced: 'Explain your reasoning.' }[d.level];
  const h = hint ? `<div class="hint">${hint}</div>` : '';
  let html = '', k = 1;
  if (types.includes('mcq')) {
    html += '<h3>Multiple choice</h3>';
    for (let i = 0; i < n; i++) {
      const good = `A clear example of ${t} from daily life`;
      const base = [good, `${t} only exists in books`, `${t} cannot be learned`, `${t} has nothing to do with ${esc(d.subject)}`];
      const opts = base.map((_, j) => base[(j + i) % 4]);
      html += `<div class="q"><strong>${k++}. Which statement about ${t} is correct?</strong>${h}<div class="opts">${opts.map(o => `<button class="opt" data-ok="${o === good ? 1 : 0}">${o}</button>`).join('')}</div></div>`;
    }
  }
  if (types.includes('tf')) {
    html += '<h3 style="margin-top:14px">True / False</h3>';
    for (let i = 0; i < n; i++) {
      const truth = i % 2 === 0;
      html += `<div class="q"><strong>${k++}. ${truth ? `We can find examples of ${t} around us.` : `${t} can never be used in real life.`}</strong>${h}<div class="opts row"><button class="opt" data-ok="${truth ? 1 : 0}">True</button><button class="opt" data-ok="${truth ? 0 : 1}">False</button></div></div>`;
    }
  }
  if (types.includes('short')) {
    html += '<h3 style="margin-top:14px">Short answer</h3>';
    for (let i = 0; i < n; i++) {
      html += `<div class="q"><strong>${k++}. ${['Define', 'Describe', 'Give an example of'][i % 3]} ${t} in your own words.</strong>${h}<div><button class="btn ghost sm" data-reveal style="margin-top:8px">Show model answer</button></div><div class="ans">Model answer: a correct answer mentions the key idea of ${t} and one clear example.</div></div>`;
    }
  }
  if (!html) html = '<p class="empty">Select at least one question type.</p>';
  return { type: 'Quiz', title: `${esc(d.subject)} quiz: ${t} (${esc(d.grade)})`, html };
}

async function buildMulti(d) {
  const t = esc(d.topic);
  const grades = $$('#multi-grades .chip.on').map(c => c.textContent);
  if (!grades.length) throw new Error('Select at least one grade');
  const tasks = ['Observe and name the basic parts or ideas of', 'Explain with examples and solve short problems about', 'Analyse, compare and create your own problem about', 'Research, justify and teach a classmate about'];
  const cards = grades.map((g, i) => `<div class="gcard"><h4>${g}</h4>
    <p><strong>Task:</strong> ${tasks[Math.min(i, 3)]} ${t}.</p>
    <p><strong>Materials:</strong> board, notebook, local objects.</p>
    <p><strong>Check:</strong> ${i === 0 ? 'oral questions' : 'short written answers'}.</p></div>`).join('');
  const rot = grades.map((g, i) => `<div class="step"><b>${i * 10}-${i * 10 + 10} min</b><div>Teacher works with <strong>${g}</strong>; the other grades continue their tasks.</div></div>`).join('');
  return { type: 'Multigrade', title: `${esc(d.subject)}: ${t} for ${grades.length} grades`, html: `<div class="grid">${cards}</div><h3 style="margin-top:16px">Teacher rotation</h3>${rot}` };
}

async function buildStudio(d) {
  const t = esc(d.topic);
  const speech = `Let us learn about ${d.topic}. First, look for it in the world around you. Second, give it a simple name. Third, try it with objects you can touch. Finally, share what you learned with a friend.`;
  const steps = ['Observe', 'Name it', 'Try it', 'Share'];
  const colors = ['#3aa9e6', '#14b8a6', '#19376d', '#0b2447'];
  const svg = `<svg class="diagram" viewBox="0 0 640 120" role="img" aria-label="Learning steps for ${t}">` +
    steps.map((s, i) => `<g><rect x="${10 + i * 160}" y="20" width="130" height="70" rx="14" fill="${colors[i]}"/><text x="${75 + i * 160}" y="62" fill="#fff" font-size="16" font-weight="600" text-anchor="middle">${s}</text>${i < 3 ? `<path d="M${142 + i * 160} 55 h16" stroke="#64748b" stroke-width="3" marker-end="url(#a)"/>` : ''}</g>`).join('') +
    `<defs><marker id="a" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0 0L8 4L0 8z" fill="#64748b"/></marker></defs></svg>`;
  return {
    type: 'Studio', title: `Simple explanation: ${t} (${esc(d.grade)})`,
    html: `<p><strong>In simple words:</strong> ${t} is something we can see, name and try in our daily life. Start with what you already know, then build step by step.</p>
      ${ul([`Look around: where do you see ${t}?`, 'Say it in one short sentence.', 'Try it with stones, sticks or seeds.'])}
      ${svg}
      <div class="audio"><button class="btn sm" data-say="${esc(speech)}" data-lang="${d.lang}">Play audio</button><button class="btn ghost sm" data-stop>Stop</button></div>`
  };
}

/* ========= inline form validation (replaces native browser popup) ========= */
function clearFieldError(el) {
  if (!el) return;
  el.classList.remove('is-invalid');
  el.removeAttribute('aria-invalid');
  const next = el.nextElementSibling;
  if (next && next.classList.contains('field-err')) next.remove();
}
function clearFormErrors(form) {
  if (!form) return;
  $$('.is-invalid', form).forEach(el => clearFieldError(el));
  $$('.field-err', form).forEach(err => err.remove());
}
function getFieldErrorMessage(el) {
  const val = (el.value || '').trim();
  const v = el.validity;
  if (el.hasAttribute('required') && !val) return 'Please fill out this field.';
  if (v) {
    if (v.valueMissing) return 'Please fill out this field.';
    if (v.typeMismatch && el.type === 'email') return 'Please enter a valid email address.';
    if (v.tooShort) return `Please enter at least ${el.getAttribute('minlength')} characters.`;
    if (v.rangeUnderflow) return `Must be at least ${el.getAttribute('min')}.`;
    if (v.rangeOverflow) return `Must be at most ${el.getAttribute('max')}.`;
    if (v.badInput) return 'Please enter a valid value.';
  }
  return el.validationMessage || 'Please check this field.';
}
function validateForm(form) {
  if (!form) return true;
  clearFormErrors(form);
  let firstBad = null;
  $$('input, select, textarea', form).forEach(el => {
    if (el.disabled || el.type === 'hidden' || el.type === 'checkbox' || el.type === 'radio') return;
    if (el.closest('.hide')) return;
    const blankRequired = el.hasAttribute('required') && !(el.value || '').trim();
    const invalidNative = el.checkValidity ? !el.checkValidity() : false;
    if (!blankRequired && !invalidNative) return;
    el.classList.add('is-invalid');
    el.setAttribute('aria-invalid', 'true');
    const msg = document.createElement('span');
    msg.className = 'field-err';
    msg.setAttribute('role', 'alert');
    msg.textContent = getFieldErrorMessage(el);
    el.insertAdjacentElement('afterend', msg);
    if (!firstBad) firstBad = el;
  });
  if (firstBad && firstBad.focus) firstBad.focus();
  return !firstBad;
}
$$('form').forEach(f => { f.noValidate = true; });
document.addEventListener('input', e => {
  if (e.target && e.target.matches('input, textarea')) clearFieldError(e.target);
});
document.addEventListener('change', e => {
  if (e.target && e.target.matches('select, input, textarea')) clearFieldError(e.target);
});

/* ========= generic form runner ========= */
async function run(formId, outId, builder) {
  const form = $('#' + formId);
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (!validateForm(form)) return;
    const out = $('#' + outId), btn = $('button[type=submit]', form);
    // Metadata-gated forms: never generate with invented country/grade data.
    if (form.dataset.needsMeta === '1' && !META.loaded) {
      out.innerHTML = '';
      return toast(META.failed
        ? 'Course metadata is unavailable. Reconnect once, then try again.'
        : 'Course metadata is still loading — try again in a moment.', 'err');
    }
    const d = Object.fromEntries(new FormData(form));
    out.innerHTML = '<div class="loader"><span></span><span></span><span></span></div>';
    btn.disabled = true;
    try {
      const [item] = await Promise.all([builder(d, form), delay(900)]);
      last[outId] = item;
      out.innerHTML = item.structured ? renderLessonResult(item, { inline: true }) : card(item);
      toast('Generated successfully', 'ok');
    } catch (err) { out.innerHTML = ''; toast(err.message || 'Something went wrong', 'err'); }
    btn.disabled = false;
  });
}
/* =====================================================
   PLANNER → POST /api/generate/ (Stage 2B.3)
   Only the planner talks to the backend; Quiz/Multigrade/
   Studio keep their offline builders via run() above.
   ===================================================== */
function plannerErrorHtml(err) {
  const msg = esc(err && err.message ? err.message : 'Something went wrong.');
  let hint = '';
  if (err && err.network) hint = 'Check your connection. Saved materials still work offline.';
  else if (err && err.status === 400) hint = 'Check the details above and try again.';
  else if (err && err.status === 429) hint = 'You have generated many lessons recently. Please wait a while and try again.';
  return `<div class="card empty"><strong>Could not generate the lesson plan.</strong><p>${msg}</p>${hint ? `<p class="hint">${hint}</p>` : ''}</div>`;
}

function runPlanner() {
  const form = $('#f-planner');
  if (!form) return;
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (form.dataset.busy === '1') return;      // prevent duplicate submits
    if (!validateForm(form)) return;
    const out = $('#out-planner'), btn = $('button[type=submit]', form);

    // Metadata-gated: never generate with invented country/grade data.
    if (form.dataset.needsMeta === '1' && !META.loaded) {
      out.innerHTML = '';
      return toast(META.failed
        ? 'Course metadata is unavailable. Reconnect once, then try again.'
        : 'Course metadata is still loading — try again in a moment.', 'err');
    }

    const d = Object.fromEntries(new FormData(form));
    const payload = {
      country: d.country,
      subject: d.subject,
      grade: d.grade,
      topic: (d.topic || '').trim(),
      language: d.language,
      duration: Number(d.duration)
    };

    form.dataset.busy = '1';
    btn.disabled = true;
    out.innerHTML = '<div class="loader"><span></span><span></span><span></span></div>';
    try {
      const res = await api('/api/generate/', { method: 'POST', body: payload });
      const item = lessonFromApi(res);
      last['out-planner'] = item;
      out.innerHTML = renderLessonResult(item, { inline: true });
      toast('Lesson plan generated', 'ok');
      // Invalidate dashboard cache so new lesson appears in counts + table
      dashCache.lessons = null; dashCache.records = null;
    } catch (err) {
      out.innerHTML = plannerErrorHtml(err);
      toast(err && err.message ? err.message : 'Could not generate the lesson plan', 'err');
      if (err && err.status === 401) {
        clearAuthState();
        showAuthScreen('login');
      }
    } finally {
      form.dataset.busy = '';
      btn.disabled = false;
    }
  });
}
runPlanner();
run('f-quiz', 'out-quiz', buildQuiz);
run('f-multi', 'out-multi', buildMulti);
run('f-studio', 'out-studio', buildStudio);

/* ========= library ========= */
function saveLib() { store.set('tb_lib', lib); updateBadge(); }
function updateBadge() {
  const pending = lib.filter(i => i.status === 'review').length;
  $('#badge-ver').textContent = pending;
  refreshNotifications();
}
/* ========= TRUST CHECKER ========= */
const SECTIONS = {
  'Lesson plan': ['Learning objectives', 'Teaching methodologies', 'Classroom activities', 'Assessment questions'],
  'Quiz': ['Questions', 'Answers'],
  'Multigrade': ['Grade tasks', 'Teacher rotation'],
  'Studio': ['Simple explanation', 'Diagram']
};
const secList = i => SECTIONS[i.type] || ['Content'];

function trustOf(i) {
  const n = secList(i).length, c = Object.values(i.checks || {});
  const ok = Math.round(c.filter(v => v === 'ok').length / n * 100);
  const bad = Math.round(c.filter(v => v === 'bad').length / n * 100);
  return { ok, bad, todo: Math.max(0, 100 - ok - bad) };
}

function trustBar(i) {
  const t = trustOf(i);
  const msg = t.todo === 100 ? 'Not reviewed yet' : t.bad > 0 ? 'Some parts need correction' : t.todo > 0 ? 'Partly reviewed' : 'Fully verified';
  /* BACKEND: if the checker compares against curriculum files, return
     autoCheck: {supported: 70, notFound: 20, contradicted: 10} on the material */
  const auto = i.autoCheck ? `<div class="hint">Curriculum files check: ${i.autoCheck.supported}% supported · ${i.autoCheck.notFound}% not found · ${i.autoCheck.contradicted}% contradicted</div>` : '';
  return `<div class="trust"><div class="trust-top"><b>${msg}</b><span>${t.ok}% correct · ${t.bad}% wrong · ${t.todo}% unchecked</span></div>
    <div class="trust-bar"><i class="t-ok" style="width:${t.ok}%"></i><i class="t-bad" style="width:${t.bad}%"></i></div>${auto}</div>`;
}

document.addEventListener('click', e => {
  const b = e.target.closest('[data-rate]'); if (!b) return;
  const item = lib.find(x => x.id == b.dataset.id); if (!item) return;
  const ta = $('#note-' + item.id); if (ta) item.note = ta.value;
  item.checks = item.checks || {};
  const k = b.dataset.sec;
  item.checks[k] = item.checks[k] === b.dataset.val ? null : b.dataset.val; // tap again to undo
  const vals = secList(item).map((_, j) => item.checks[j]);
  if (vals.every(v => v === 'ok')) item.status = 'verified';
  else if (vals.some(v => v === 'bad')) item.status = 'correction';
  else item.status = 'review';
  saveLib(); renderVer();
  if (b.dataset.val === 'bad') {
    const t2 = $('#note-' + item.id);
    if (t2 && !t2.value.trim()) { t2.focus(); toast('Add a note explaining what is wrong', 'warn'); }
  }
});
function renderLib() {
  const q = $('#lib-search').value.toLowerCase();
  const list = lib.filter(i => i.owner === user.id && i.title.toLowerCase().includes(q));
  $('#lib-list').innerHTML = list.length ? list.map(i => `<div class="card"><div class="card-top"><h3>${esc(i.title)}</h3><span class="status st-${i.status}">${STATUS[i.status]}</span></div>
    <div class="hint">${i.type} · saved ${i.date} · available offline</div>
    ${trustBar(i)}
    ${acc('Open material', i.html)}${i.note ? `<div class="note"><strong>Reviewer note:</strong> ${esc(i.note)}</div>` : ''}
    <div class="actions"><button class="btn ghost sm" data-del-lib="${i.id}">Delete</button></div></div>`).join('') : '<div class="card empty">No saved materials yet. Generate something and tap “Save to library”.</div>';
}
$('#lib-search').oninput = renderLib;

/* ========= verification (inspectors) ========= */
function renderVer() {
  const f = [['all', 'All'], ['review', 'Under review'], ['verified', 'Verified correct'], ['correction', 'Needs correction']];
  $('#ver-filters').innerHTML = f.map(([k, l]) => `<button class="chip ${verFilter === k ? 'on' : ''}" data-filter="${k}">${l}</button>`).join('');
  const list = lib.filter(i => verFilter === 'all' || i.status === verFilter);
  $('#ver-list').innerHTML = list.length ? list.map(i => {
    const ch = i.checks || {};
    const rows = secList(i).map((s, k) => `<div class="rate-row"><span>${s}</span><div>
      <button type="button" class="rate r-ok ${ch[k] === 'ok' ? 'on' : ''}" data-rate data-id="${i.id}" data-sec="${k}" data-val="ok">Correct</button>
      <button type="button" class="rate r-bad ${ch[k] === 'bad' ? 'on' : ''}" data-rate data-id="${i.id}" data-sec="${k}" data-val="bad">Wrong</button></div></div>`).join('');
    return `<div class="card"><div class="card-top"><h3>${esc(i.title)}</h3><span class="status st-${i.status}">${STATUS[i.status]}</span></div>
      <div class="hint">By ${esc(i.ownerName || 'Unknown')} · ${i.type} · ${i.date}</div>
      ${trustBar(i)}
      ${acc('Preview material', i.html)}
      <h3 style="margin-top:12px">Check each section</h3>${rows}
      <label style="margin-top:10px">Correction or explanation<textarea rows="2" id="note-${i.id}" placeholder="Explain what is wrong and how to fix it...">${esc(i.note || '')}</textarea></label>
      <div class="actions">
        <button class="btn ok sm" data-status="verified" data-id="${i.id}">Verified correct</button>
        <button class="btn bad sm" data-status="correction" data-id="${i.id}">Needs correction</button>
        <button class="btn warn sm" data-status="review" data-id="${i.id}">Under review</button>
      </div></div>`;
  }).join('') : '<div class="card empty">Nothing here yet. Teachers must save materials first.</div>';
}

/* ========= progress ========= */
function renderProg() {
  const avg = a => a.length ? Math.round(a.reduce((s, x) => s + x, 0) / a.length) : 0;
  const scores = records.map(r => r.score);
  const need = records.filter(r => r.score < 50).length;
  $('#p-stats').innerHTML = `<div class="stat"><b>${records.length}</b><span>Records</span></div><div class="stat"><b>${avg(scores)}%</b><span>Class average</span></div><div class="stat"><b>${need}</b><span>Need support (&lt;50%)</span></div>`;
  const subs = [...new Set(records.map(r => r.subject))];
  $('#p-chart').innerHTML = subs.length ? subs.map(s => { const a = avg(records.filter(r => r.subject === s).map(r => r.score)); return `<div class="bar ${a < 60 ? 'low' : ''}"><span>${a}%</span><div style="height:${a}%"></div><small>${esc(s)}</small></div>`; }).join('') : '<p class="empty" style="width:100%">Add records to see the chart.</p>';
  $('#p-table').innerHTML = records.length ? '<tr><th>Student</th><th>Grade</th><th>Subject</th><th>Score</th><th>Status</th><th></th></tr>' +
    records.map(r => `<tr><td>${esc(r.student)}</td><td>${esc(r.grade)}</td><td>${esc(r.subject)}</td><td>${r.score}%</td><td>${r.score < 50 ? '<span class="status st-correction">Needs support</span>' : r.score < 70 ? '<span class="status st-review">Progressing</span>' : '<span class="status st-verified">On track</span>'}</td><td><button class="btn ghost sm" data-del-rec="${r.id}">Delete</button></td></tr>`).join('') : '<tr><td class="empty">No records yet.</td></tr>';
}
$('#f-prog').addEventListener('submit', e => {
  e.preventDefault();
  if (!validateForm(e.target)) return;
  const d = Object.fromEntries(new FormData(e.target));
  records.unshift({ id: Date.now(), student: d.student, grade: d.grade, subject: d.subject, score: Math.max(0, Math.min(100, +d.score)) });
  saveRecords(); e.target.reset(); renderProg(); toast('Record added', 'ok');
});

/* ========= speech ========= */
function say(text, lang) {
  if (!('speechSynthesis' in window)) return toast('Audio is not supported on this device', 'warn');
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text); u.lang = lang; u.rate = .9; speechSynthesis.speak(u);
}

/* ========= global click handler ========= */
document.addEventListener('click', e => {
  const t = e.target;
  const h = t.closest('.acc-h'); if (h) return h.parentElement.classList.toggle('open');
  const chip = t.closest('#multi-grades .chip'); if (chip) return chip.classList.toggle('on');
  const flt = t.closest('[data-filter]'); if (flt) { verFilter = flt.dataset.filter; return renderVer(); }
  const opt = t.closest('.opt');
  if (opt && !opt.parentElement.dataset.done) {
    const box = opt.parentElement; box.dataset.done = 1;
    $$('.opt', box).forEach(o => { if (o.dataset.ok === '1') o.classList.add('good'); });
    if (opt.dataset.ok !== '1') opt.classList.add('wrong');
    return;
  }
  const rev = t.closest('[data-reveal]'); if (rev) return rev.parentElement.nextElementSibling.classList.toggle('show');
  const sv = t.closest('[data-save]');
  if (sv) {
    const item = last[sv.closest('[id^=out-]')?.id] || currentItem; if (!item) return;
    // API lessons keep their server id so the same plan is not saved twice.
    if (item.backendId != null && lib.some(i => i.owner === user.id && i.backendId === item.backendId)) {
      return toast('This lesson is already in your library', 'warn');
    }
    lib.unshift({ id: Date.now(), backendId: item.backendId != null ? item.backendId : null, owner: user.id, ownerName: user.name, type: item.type, title: item.title, html: item.html, structured: item.structured || null, status: 'review', note: '', date: new Date().toLocaleDateString() });
    saveLib(); return toast('Saved to offline library', 'ok');
  }
  if (t.closest('[data-print]')) return window.print();
  const sy = t.closest('[data-say]'); if (sy) return say(sy.dataset.say, sy.dataset.lang);
  if (t.closest('[data-stop]')) return speechSynthesis.cancel();
  const dl = t.closest('[data-del-lib]');
  if (dl) { lib = lib.filter(i => i.id != dl.dataset.delLib); saveLib(); renderLib(); return toast('Deleted', 'warn'); }
  const dr = t.closest('[data-del-rec]');
  if (dr) { records = records.filter(r => r.id != dr.dataset.delRec); saveRecords(); return renderProg(); }
  const st = t.closest('[data-status]');
  if (st) {
    const item = lib.find(i => i.id == st.dataset.id), note = $('#note-' + item.id).value.trim();
    if (st.dataset.status === 'correction' && !note) { $('#note-' + item.id).focus(); return toast('Please explain what needs correcting', 'warn'); }
    item.status = st.dataset.status; item.note = note;
    saveLib(); renderVer(); toast('Marked: ' + STATUS[item.status], 'ok');
  }
});

/* ========= dark mode ========= */
const THEME_ICONS = {
  sun: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>',
  moon: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>'
};
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  $$('.theme-btn .ti').forEach(s => { s.innerHTML = t === 'dark' ? THEME_ICONS.sun : THEME_ICONS.moon; });
  $$('.theme-btn').forEach(b => b.setAttribute('aria-label', t === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'));
  store.set('tb_theme', t);
}
applyTheme(store.get('tb_theme', 'dark'));
$$('.theme-btn').forEach(b => b.onclick = () => applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'));

/* =====================================================
   AUTHENTICATION (backend JWT — Stage 2B.1)
   Login: POST /api/auth/token/ (username + password)
   Register: POST /api/auth/register/ (teachers only),
   then auto-login. Role is derived EXCLUSIVELY from
   GET /api/me/ — never from client input or stored data.
   ===================================================== */
let authMode = 'login';
function setMode(m) {
  authMode = m;
  $$('[data-auth]').forEach(c => c.classList.toggle('on', c.dataset.auth === m));
  const reg = m === 'register';
  $('#l-name').classList.toggle('hide', !reg);
  $('#l-email').classList.toggle('hide', !reg);
  $('#auth-note').classList.toggle('hide', !reg);
  $('#auth-btn').textContent = reg ? 'Create account' : 'Login';
  $('#auth-btn').disabled = false;
  clearFormErrors($('#f-auth'));
}
$$('[data-auth]').forEach(c => c.onclick = () => setMode(c.dataset.auth));

$('#f-auth').addEventListener('submit', async e => {
  e.preventDefault();
  if (!validateForm(e.target)) return;
  const d = Object.fromEntries(new FormData(e.target));
  const btn = $('#auth-btn');
  btn.disabled = true;
  btn.textContent = authMode === 'register' ? 'Creating account…' : 'Signing in…';
  try {
    let me;
    if (authMode === 'register') {
      me = await apiRegister({
        username: (d.username || '').trim(),
        email: (d.email || '').trim(),
        full_name: (d.name || '').trim(),
        password: d.password
      });
    } else {
      me = await apiLogin((d.username || '').trim(), d.password);
    }
    enterApp(me);
    toast('Welcome' + (me.full_name ? ', ' + me.full_name.split(' ')[0] : '') + '!', 'ok');
  } catch (err) {
    toast(err.message || 'Authentication failed', 'err');
  } finally {
    btn.disabled = false;
    setMode(authMode);
  }
});

/** Build the session user from a verified /api/me/ response. */
function sessionFromMe(me) {
  return {
    id: me.id,
    username: me.username,
    email: me.email || '',
    name: (me.full_name && me.full_name.trim()) || me.username,
    full_name: me.full_name || '',
    role: me.role                       // 'teacher' | 'inspector' — server-verified only
  };
}

function enterApp(me) {
  user = sessionFromMe(me);
  store.set('tb_session', user);        // offline cache ONLY — role is re-verified on every boot
  $('#f-auth').reset();
  setMode('login');
  startAppUI();
}

function clearAuthState() {
  tokens.clear();
  user = null;
  store.set('tb_session', null);
}

function showAuthScreen(mode) {
  user = null;
  document.body.classList.add('logged-out');
  document.body.classList.remove('show-landing');
  $('#auth').classList.remove('hide');
  if (mode === 'login' || mode === 'register') setMode(mode);
}

/** Show the public landing page (default for unauthenticated visitors). */
function showLanding() {
  user = null;
  document.body.classList.add('logged-out');
  document.body.classList.add('show-landing');
  $('#auth').classList.add('hide');
  closeLpMenu();
}

/** Everything that happens once user is resolved (login or boot verification). */
function startAppUI() {
  document.body.classList.remove('logged-out');
  document.body.classList.remove('show-landing');
  $('#auth').classList.add('hide');
  records = store.get('tb_records_' + user.id, []);
  applyProfileUI();
  // Role-gated navigation. role is null while offline (fail-closed: inspector
  // features hidden until the server re-verified the role).
  $$('[data-role]').forEach(b => b.classList.toggle('hide', b.dataset.role !== user.role));
  updateBadge();
  // Restore the last active view on refresh; default to dashboard on first login.
  const lastView = sessionStorage.getItem('tb_last_view') || 'dashboard';
  go(lastView);
  // Course metadata powers the authenticated lesson tools; load it only once
  // a verified session exists (never on the public landing page).
  initMeta();
}

/* Boot-time session verification:
   tokens exist → GET /api/me/ → enter. 401/403 → clear + login screen.
   Network failure → offline fallback with cached identity, role withheld
   (fail-closed: inspector navigation and verification stay hidden). */
async function boot() {
  const t = tokens.get();
  if (!t || !t.refresh) { showLanding(); return; }
  try {
    const me = await api('/api/me/');
    user = sessionFromMe(me);
    startAppUI();
  } catch (err) {
    if (err.network) {
      const cached = store.get('tb_session', null);
      if (cached) {
        user = { ...cached, role: null };
        startAppUI();
        toast('Offline — sign in again to use online features.', 'warn');
      } else {
        showAuthScreen();
        toast('Cannot reach the server. Check your connection.', 'warn');
      }
    } else if (err.status === 401 || err.status === 403) {
      clearAuthState();
      showAuthScreen();
      toast('Please sign in again.', 'warn');
    } else {
      showAuthScreen();
      toast(err.message || 'Could not restore your session.', 'err');
    }
  }
}

/* ========= public landing page ========= */
function closeLpMenu() {
  const links = $('#lpNavLinks');
  const btn = $('#lpMenuBtn');
  if (links) links.classList.remove('open');
  if (btn) btn.setAttribute('aria-expanded', 'false');
}
function initLanding() {
  const openLogin = () => showAuthScreen('login');
  const openRegister = () => showAuthScreen('register');
  if ($('#lpLoginBtn')) $('#lpLoginBtn').onclick = openLogin;
  if ($('#lpCtaLogin')) $('#lpCtaLogin').onclick = openLogin;
  if ($('#lpGetStartedBtn')) $('#lpGetStartedBtn').onclick = openRegister;
  if ($('#lpHeroGetStarted')) $('#lpHeroGetStarted').onclick = openRegister;
  if ($('#lpCtaGetStarted')) $('#lpCtaGetStarted').onclick = openRegister;

  const menuBtn = $('#lpMenuBtn');
  const links = $('#lpNavLinks');
  if (menuBtn && links) {
    menuBtn.onclick = () => {
      const willOpen = !links.classList.contains('open');
      links.classList.toggle('open', willOpen);
      menuBtn.setAttribute('aria-expanded', String(willOpen));
    };
    links.querySelectorAll('a').forEach(a => a.addEventListener('click', closeLpMenu));
  }
}
initLanding();

$('.avatar').onclick = () => go('account');
if ($('#profile-pill')) {
  $('#profile-pill').onclick = e => {
    e.stopPropagation();
    const dd = $('#prof-dropdown');
    if (!dd) return go('account');
    const willOpen = dd.classList.contains('hide');
    dd.classList.toggle('hide', !willOpen);
    $('#profile-pill').setAttribute('aria-expanded', String(willOpen));
  };
}
document.addEventListener('click', e => {
  if (!e.target.closest('#profile-pill') && !e.target.closest('#prof-dropdown')) {
    if ($('#prof-dropdown')) $('#prof-dropdown').classList.add('hide');
    if ($('#profile-pill')) $('#profile-pill').setAttribute('aria-expanded', 'false');
  }
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && $('#prof-dropdown') && !$('#prof-dropdown').classList.contains('hide')) {
    $('#prof-dropdown').classList.add('hide');
    $('#profile-pill').setAttribute('aria-expanded', 'false');
  }
});
if ($('#dropdown-logout')) $('#dropdown-logout').onclick = () => { clearAuthState(); location.reload(); };
/* ========= notifications (real user data only) ========= */
function getReadNotifIds() {
  return user ? store.get('tb_read_notifs_' + user.id, []) : [];
}
function saveReadNotifIds(ids) {
  if (user) store.set('tb_read_notifs_' + user.id, ids);
}
function getRealNotifications() {
  if (!user) return [];
  const items = [];
  const relevantLib = user.role === 'inspector' ? lib : lib.filter(i => i.owner === user.id);

  relevantLib.forEach(i => {
    if (i.status === 'correction') {
      items.push({
        id: 'cor-' + i.id + '-' + (i.note || '').length,
        kind: 'bad',
        title: (user.role === 'inspector' ? 'Needs correction: ' : 'Correction requested: ') + i.title,
        meta: i.note || (i.type + ' · ' + i.date),
        lessonId: user.role === 'inspector' ? null : i.id,
        view: user.role === 'inspector' ? 'verify' : null
      });
    } else if (i.status === 'review') {
      items.push({
        id: 'rev-' + i.id,
        kind: 'warn',
        title: (user.role === 'inspector' ? 'Awaiting verification: ' : 'Under review: ') + i.title,
        meta: (user.role === 'inspector' ? (i.ownerName || 'Teacher') + ' · ' : '') + i.date,
        lessonId: user.role === 'inspector' ? null : i.id,
        view: user.role === 'inspector' ? 'verify' : null
      });
    } else if (i.status === 'verified' && user.role !== 'inspector') {
      items.push({
        id: 'ver-' + i.id,
        kind: 'ok',
        title: 'Verified: ' + i.title,
        meta: i.type + ' · ' + i.date,
        lessonId: i.id,
        view: null
      });
    }
  });

  records.filter(r => r.score < 50).forEach(r => {
    items.push({
      id: 'rec-' + r.id,
      kind: 'bad',
      title: 'Support needed: ' + r.student,
      meta: `${r.subject} · ${r.grade} · ${r.score}%`,
      lessonId: null,
      view: 'progress'
    });
  });

  return items;
}

function renderNotifPanel() {
  const listEl = $('#notif-list');
  if (!listEl) return;
  const items = getRealNotifications();
  const readSet = new Set(getReadNotifIds());
  if (!items.length) {
    listEl.innerHTML = '<div class="notif-empty">No notifications yet. Saved lessons and student alerts will appear here.</div>';
    return;
  }
  listEl.innerHTML = items.map(n => `
    <button type="button" class="notif-item ${n.kind} ${readSet.has(n.id) ? '' : 'unread'}" data-notif-id="${esc(n.id)}"${n.lessonId ? ` data-notif-lesson="${n.lessonId}"` : ''}${n.view ? ` data-notif-view="${n.view}"` : ''}>
      <span class="notif-dot" aria-hidden="true"></span>
      <span class="notif-body">
        <div class="notif-title">${esc(n.title)}</div>
        <div class="notif-meta">${esc(n.meta)}</div>
      </span>
    </button>`).join('');
}

function refreshNotifications() {
  const badge = $('#notif-count');
  if (!badge) return;
  const items = getRealNotifications();
  const readSet = new Set(getReadNotifIds());
  const unread = items.filter(n => !readSet.has(n.id)).length;
  badge.textContent = unread;
  badge.classList.toggle('zero', unread === 0);
  if ($('#notif-panel') && !$('#notif-panel').classList.contains('hide')) {
    renderNotifPanel();
  }
}

function closeNotifPanel() {
  if ($('#notif-panel')) $('#notif-panel').classList.add('hide');
  if ($('#notif-btn')) $('#notif-btn').setAttribute('aria-expanded', 'false');
}

if ($('#notif-btn')) {
  $('#notif-btn').onclick = e => {
    e.stopPropagation();
    const panel = $('#notif-panel');
    if (!panel) return;
    const willOpen = panel.classList.contains('hide');
    if (willOpen) renderNotifPanel();
    panel.classList.toggle('hide', !willOpen);
    $('#notif-btn').setAttribute('aria-expanded', String(willOpen));
  };
}
if ($('#notif-clear')) {
  $('#notif-clear').onclick = e => {
    e.stopPropagation();
    const ids = getRealNotifications().map(n => n.id);
    saveReadNotifIds(ids);
    refreshNotifications();
    renderNotifPanel();
  };
}
document.addEventListener('click', e => {
  const itemBtn = e.target.closest('.notif-item');
  if (itemBtn) {
    const id = itemBtn.dataset.notifId;
    const read = getReadNotifIds();
    if (!read.includes(id)) {
      read.push(id);
      saveReadNotifIds(read);
    }
    refreshNotifications();
    closeNotifPanel();
    if (itemBtn.dataset.notifLesson) return viewLessonFromLib(itemBtn.dataset.notifLesson);
    if (itemBtn.dataset.notifView) return go(itemBtn.dataset.notifView);
    return;
  }
  if (!e.target.closest('#notif-wrap')) closeNotifPanel();
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeNotifPanel();
});
if ($('#dash-search')) {
  $('#dash-search').addEventListener('input', () => {
    if ($('#view-dashboard').classList.contains('active')) renderDashboard();
  });
  $('#dash-search').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !$('#view-dashboard').classList.contains('active')) {
      $('#lib-search').value = e.target.value;
      go('library');
    }
  });
}
if ($('#dash-period')) {
  $('#dash-period').addEventListener('change', () => {
    dashCache.lessons = null; dashCache.records = null;
    renderDashboard();
  });
}
$('#logout').onclick = () => { clearAuthState(); location.reload(); };

/* =====================================================
   DASHBOARD
   ===================================================== */
const DASH_ICONS = {
  info: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/></svg>',
  bolt: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
  trophy: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#fbbf24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/></svg>',
  book: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>',
  shield: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>',
  clock: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
  users: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
  plus: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
  quiz: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2"/><path d="m9 12 2 2 4-4"/></svg>',
  media: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="20" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/></svg>',
  doc: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>',
  eye: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>',
  cal: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>'
};

const DEMO_LESSONS = [
  { id: 1, title: 'Fractions and Parts of a Whole', subject: 'Mathematics', grade: 'Grade 4', date: '2026-12-05', status: 'verified' },
  { id: 2, title: 'The Water Cycle', subject: 'Science', grade: 'Grade 6', date: '2026-12-06', status: 'review' },
  { id: 3, title: 'Sentence Structure', subject: 'Language', grade: 'Grade 3', date: '2026-12-07', status: 'correction' },
  { id: 4, title: 'Local Community Helpers', subject: 'Social Studies', grade: 'Grade 2', date: '2026-12-08', status: 'review' },
  { id: 5, title: 'Healthy Eating Habits', subject: 'Health', grade: 'Grade 5', date: '2026-12-09', status: 'verified' },
];

const SHORT_SUBJ = { Mathematics: 'Math', Science: 'Sci', Language: 'Lang', 'Social Studies': 'Social', Health: 'Health', Art: 'Art' };

function buildTrendChartSvg(labels, values) {
  const w = 340, h = 165, padL = 32, padR = 14, padT = 18, padB = 24;
  const cw = w - padL - padR, ch = h - padT - padB;
  const pts = values.map((v, i) => {
    const x = padL + (values.length > 1 ? (i / (values.length - 1)) * cw : cw / 2);
    const y = padT + ch - (Math.max(0, Math.min(100, v)) / 100) * ch;
    return { x, y, v };
  });
  const lineD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  const areaD = `${lineD} L${pts[pts.length - 1].x.toFixed(1)},${(padT + ch).toFixed(1)} L${pts[0].x.toFixed(1)},${(padT + ch).toFixed(1)} Z`;
  const grid = [0, 50, 100].map(pct => {
    const y = padT + ch - (pct / 100) * ch;
    return `<line class="chart-grid" x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}"/>
      <text class="chart-axis" x="${padL - 5}" y="${y + 3}" text-anchor="end">${pct}%</text>`;
  }).join('');
  const dots = pts.map((p, i) => `
    <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4" fill="#0ea5e9" stroke="#fff" stroke-width="1.5"/>
    <text class="chart-val" x="${p.x.toFixed(1)}" y="${Math.max(10, p.y - 8).toFixed(1)}" text-anchor="middle">${p.v}%</text>
    <text class="chart-axis" x="${p.x.toFixed(1)}" y="${h - 6}" text-anchor="middle">${esc(labels[i])}</text>`).join('');
  return `<svg class="chart-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="Learning progress trend chart">
    <defs>
      <linearGradient id="tbAreaGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.38"/>
        <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.02"/>
      </linearGradient>
    </defs>
    ${grid}
    <path d="${areaD}" fill="url(#tbAreaGrad)"/>
    <path d="${lineD}" fill="none" stroke="#38bdf8" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
    ${dots}
  </svg>`;
}

function buildBarChartSvg(labels, values, colors) {
  const w = 340, h = 165, padL = 32, padR = 10, padT = 18, padB = 24;
  const cw = w - padL - padR, ch = h - padT - padB;
  const step = cw / labels.length;
  const barW = Math.min(26, step * 0.54);
  const grid = [0, 50, 100].map(pct => {
    const y = padT + ch - (pct / 100) * ch;
    return `<line class="chart-grid" x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}"/>
      <text class="chart-axis" x="${padL - 5}" y="${y + 3}" text-anchor="end">${pct}%</text>`;
  }).join('');
  const bars = values.map((v, i) => {
    const clamped = Math.max(0, Math.min(100, v));
    const bh = (clamped / 100) * ch;
    const x = padL + i * step + (step - barW) / 2;
    const y = padT + ch - bh;
    const cx = x + barW / 2;
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(2, bh).toFixed(1)}" rx="5" fill="${colors[i]}"/>
      <text class="chart-val" x="${cx.toFixed(1)}" y="${Math.max(10, y - 5).toFixed(1)}" text-anchor="middle">${clamped}%</text>
      <text class="chart-axis" x="${cx.toFixed(1)}" y="${h - 6}" text-anchor="middle">${esc(labels[i])}</text>`;
  }).join('');
  return `<svg class="chart-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="Subject performance bar chart">${grid}${bars}</svg>`;
}

function buildComboChartSvg(labels, counts, scores) {
  const w = 340, h = 165, padL = 26, padR = 30, padT = 18, padB = 24;
  const cw = w - padL - padR, ch = h - padT - padB;
  const maxCount = Math.max(4, ...counts);
  const step = cw / labels.length;
  const barW = Math.min(24, step * 0.5);
  const grid = [0, 50, 100].map(pct => {
    const y = padT + ch - (pct / 100) * ch;
    const leftVal = Math.round((pct / 100) * maxCount);
    return `<line class="chart-grid" x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}"/>
      <text class="chart-axis" x="${padL - 5}" y="${y + 3}" text-anchor="end">${leftVal}</text>
      <text class="chart-axis" x="${w - padR + 4}" y="${y + 3}" text-anchor="start">${pct}%</text>`;
  }).join('');
  const bars = counts.map((c, i) => {
    const bh = (c / maxCount) * ch;
    const x = padL + i * step + (step - barW) / 2;
    const y = padT + ch - bh;
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(2, bh).toFixed(1)}" rx="5" fill="#2563eb" fill-opacity="0.72"/>
      <text class="chart-axis" x="${(x + barW / 2).toFixed(1)}" y="${h - 6}" text-anchor="middle">${esc(labels[i])}</text>`;
  }).join('');
  const pts = scores.map((s, i) => ({
    x: padL + i * step + step / 2,
    y: padT + ch - (Math.max(0, Math.min(100, s)) / 100) * ch,
    s
  }));
  const lineD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  const dots = pts.map(p => `
    <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4" fill="#f59e0b" stroke="#fff" stroke-width="1.5"/>
    <text class="chart-val" x="${p.x.toFixed(1)}" y="${Math.max(10, p.y - 7).toFixed(1)}" text-anchor="middle">${p.s}%</text>`).join('');
  return `<svg class="chart-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="Lessons and average score combining chart">
    ${grid}${bars}
    <path d="${lineD}" fill="none" stroke="#f59e0b" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
    ${dots}
  </svg>`;
}

const SUBJECT_META = {
  Mathematics: { cls: 'ov-blue', bg: 'rgba(56,189,248,.16)', fg: '#38bdf8', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 7h8M8 12h2M14 12h2M8 16h2M14 16h2"/></svg>' },
  Science: { cls: 'ov-green', bg: 'rgba(74,222,128,.16)', fg: '#4ade80', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/></svg>' },
  Language: { cls: 'ov-purple', bg: 'rgba(167,139,250,.16)', fg: '#a78bfa', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>' },
  'Social Studies': { cls: 'ov-amber', bg: 'rgba(251,191,36,.16)', fg: '#fbbf24', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M3.6 9h16.8M3.6 15h16.8M12 3a14 14 0 0 0 0 18"/></svg>' },
  Health: { cls: 'ov-coral', bg: 'rgba(248,113,113,.16)', fg: '#f87171', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z"/></svg>' },
  Art: { cls: 'ov-teal', bg: 'rgba(45,212,191,.16)', fg: '#2dd4bf', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/><circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.9 0 1.6-.7 1.6-1.6 0-.4-.2-.8-.4-1.1-.3-.3-.4-.7-.4-1.1 0-.9.7-1.6 1.6-1.6H16c3.3 0 6-2.7 6-6 0-5.2-4.5-8.6-10-8.6z"/></svg>' }
};

function dashStat(value, label, icon, cls, target) {
  return `<button type="button" class="dstat ${cls}" data-go="${target}">
    <div class="dstat-icon">${icon}</div>
    <div class="dstat-body"><b class="dstat-val">${value}</b><span class="dstat-lbl">${label}</span></div>
    <span class="dstat-arrow" aria-hidden="true">→</span>
  </button>`;
}

/* =====================================================
   DASHBOARD LIVE DATA (fetched from backend)
   ===================================================== */
const dashCache = { lessons: null, records: null, loading: false };

async function loadDashboardData(force = false) {
  if (dashCache.loading) return;
  if (!force && dashCache.lessons !== null) return;
  dashCache.loading = true;
  try {
    const [lessonsRes, recordsRes] = await Promise.all([
      api('/api/lessons/?page_size=100'),
      api('/api/student-records/?page_size=100')
    ]);
    dashCache.lessons = lessonsRes.results || [];
    dashCache.records = recordsRes.results || [];
  } catch (e) {
    // Network failure — keep whatever was cached, charts show stale data
    if (dashCache.lessons === null) { dashCache.lessons = []; dashCache.records = []; }
  } finally {
    dashCache.loading = false;
  }
}

function renderDashboard() {
  if (!user) return;

  // Show skeleton while data loads, then re-render when ready
  if (dashCache.lessons === null) {
    loadDashboardData().then(() => renderDashboard());
    // Show welcome + skeleton placeholders immediately
    _renderDashboardWelcome();
    $$('#dash-stats,#dash-charts,#dash-recent,#dash-overview').forEach(el => {
      if (el) el.innerHTML = '<div class="loader" style="justify-content:flex-start;padding:20px 0"><span></span><span></span><span></span></div>';
    });
    return;
  }

  _renderDashboardWelcome();
  _renderDashboardBody();
}

function _renderDashboardWelcome() {
  const el = $('#dash-welcome');
  if (!el) return;
  el.innerHTML = `
    <div class="welcome-inner">
      <div class="welcome-left">
        <h2 class="welcome-name">Welcome back, ${esc(user.name)}!</h2>
        <p class="welcome-sub">Great to see you again. Keep inspiring the next generation.</p>
        <div class="welcome-date">${DASH_ICONS.cal}<span>${new Date().toLocaleDateString('en-GB', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}</span></div>
      </div>
      <div class="welcome-right" aria-hidden="true">
        <svg class="welcome-art" viewBox="0 0 140 100" fill="none">
          <rect x="26" y="64" width="84" height="16" rx="4" fill="#10b981"/>
          <rect x="30" y="67" width="76" height="10" rx="2" fill="#ecfdf5"/>
          <rect x="20" y="48" width="90" height="16" rx="4" fill="#0284c7"/>
          <rect x="24" y="51" width="82" height="10" rx="2" fill="#e0f2fe"/>
          <polygon points="70,12 114,28 70,44 26,28" fill="#1e293b" stroke="#93c5fd" stroke-width="1.5"/>
          <path d="M44 35v10c0 5 11.6 9 26 9s26-4 26-9V35" fill="#334155"/>
          <path d="M106 31v18" stroke="#fbbf24" stroke-width="2.5" stroke-linecap="round"/>
          <circle cx="106" cy="51" r="3.5" fill="#fbbf24"/>
        </svg>
        <div class="welcome-quote">Better Education<br>A Brighter Future</div>
      </div>
    </div>`;
}

function _renderDashboardBody() {
  const apiLessons = dashCache.lessons || [];
  const apiRecords = dashCache.records || [];

  const totalLessons = apiLessons.length;
  const verified = apiLessons.filter(l => l.status === 'Verified correct').length;
  const underReview = apiLessons.filter(l => l.status === 'Under review').length;
  const totalRecords = apiRecords.length;
  const hasData = totalLessons > 0;

  const S = { total: totalLessons, ver: verified, rev: underReview, rec: totalRecords };

  const isInspector = user.role === 'inspector';
  $('#dash-stats').innerHTML =
    dashStat(S.total, 'Total Lessons', DASH_ICONS.book, 'ds-blue', 'library') +
    dashStat(S.ver, 'Verified Lessons', DASH_ICONS.shield, 'ds-green', isInspector ? 'verify' : 'library') +
    dashStat(S.rev, 'Under Review', DASH_ICONS.clock, 'ds-amber', isInspector ? 'verify' : 'library') +
    dashStat(S.rec, 'Student Records', DASH_ICONS.users, 'ds-navy', 'progress');

  $('#dash-actions').innerHTML = `
    <div class="qa-head">
      <div class="qa-title"><span class="qa-bolt">${DASH_ICONS.bolt}</span> Quick Actions</div>
      <button type="button" class="dash-link-btn" data-go="planner">View All →</button>
    </div>
    <div class="qa-row">
      <button type="button" class="qa-btn qa-blue" data-go="planner">
        <span class="qa-icon">${DASH_ICONS.plus}</span>
        <span class="qa-text"><span class="qa-label">Create New Lesson</span><span class="qa-sub">Plan with AI</span></span>
        <span class="qa-arrow" aria-hidden="true">→</span>
      </button>
      <button type="button" class="qa-btn qa-green" data-go="quiz">
        <span class="qa-icon">${DASH_ICONS.quiz}</span>
        <span class="qa-text"><span class="qa-label">Open Quiz Generator</span><span class="qa-sub">Create Quizzes</span></span>
        <span class="qa-arrow" aria-hidden="true">→</span>
      </button>
      <button type="button" class="qa-btn qa-purple" data-go="multi">
        <span class="qa-icon">${DASH_ICONS.users}</span>
        <span class="qa-text"><span class="qa-label">Multigrade Assistant</span><span class="qa-sub">Teach Multiple Grades</span></span>
        <span class="qa-arrow" aria-hidden="true">→</span>
      </button>
      <button type="button" class="qa-btn qa-teal" data-go="studio">
        <span class="qa-icon">${DASH_ICONS.media}</span>
        <span class="qa-text"><span class="qa-label">Visual &amp; Audio Studio</span><span class="qa-sub">Create Media</span></span>
        <span class="qa-arrow" aria-hidden="true">→</span>
      </button>
    </div>`;

  // --- Recent lessons table (from API) ---
  const q = ($('#dash-search')?.value || '').trim().toLowerCase();
  const recentRaw = apiLessons.slice(0, 10);
  const recentFiltered = q
    ? recentRaw.filter(l => [l.topic, l.subject, l.grade].join(' ').toLowerCase().includes(q))
    : recentRaw;
  const rows = recentFiltered.length
    ? recentFiltered.map(l => {
        const statusKey = l.status === 'Verified correct' ? 'verified' : l.status === 'Needs correction' ? 'correction' : 'review';
        const dateStr = l.created_at ? new Date(l.created_at).toLocaleDateString('en-GB') : '—';
        return `<tr>
          <td><div class="lt-title-cell"><span class="lt-doc-icon" aria-hidden="true">${DASH_ICONS.doc}</span><span class="lt-title">${esc(l.topic)}</span></div></td>
          <td class="lt-sub">${esc(l.subject)}</td>
          <td>${esc(l.grade)}</td>
          <td>${esc(dateStr)}</td>
          <td><span class="status st-${statusKey}">${esc(l.status)}</span></td>
          <td><button type="button" class="lt-view-btn" data-view-api-lesson="${l.id}">${DASH_ICONS.eye} View</button></td>
        </tr>`;
      }).join('')
    : `<tr><td colspan="6" class="empty">${q ? `No lessons match "${esc(q)}".` : 'No lessons yet. Generate your first lesson!'}</td></tr>`;

  $('#dash-recent').innerHTML = `
    <div class="table-wrap">
      <table class="lt">
        <thead><tr><th>Topic</th><th>Subject</th><th>Grade</th><th>Date</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;

  // --- Subject overview bars (from real student records) ---
  const subjects = ['Mathematics', 'Science', 'Language', 'Social Studies', 'Health', 'Art'];
  const pctSource = Object.fromEntries(subjects.map(s => {
    const subRecs = apiRecords.filter(r => r.subject === s);
    if (!subRecs.length) return [s, 0];
    const avg = subRecs.reduce((a, r) => a + Number(r.score), 0) / subRecs.length;
    return [s, Math.round(avg)];
  }));
  const shortLabels = subjects.map(s => SHORT_SUBJ[s] || s);
  const subjScores = subjects.map(s => pctSource[s] || 0);
  const subjColors = subjects.map(s => (SUBJECT_META[s] && SUBJECT_META[s].fg) || '#38bdf8');
  const trendRecs = [...apiRecords].sort((a, b) => new Date(a.created_at) - new Date(b.created_at)).slice(-6);
  const trendLabels = trendRecs.length >= 2 ? trendRecs.map(r => (r.student || '').slice(0, 5) || '—') : subjects.map(s => SHORT_SUBJ[s] || s);
  const trendValues = trendRecs.length >= 2 ? trendRecs.map(r => Number(r.score)) : subjScores;
  const comboCounts = subjects.map(s => apiLessons.filter(l => l.subject === s).length);

  if ($('#dash-charts')) {
    $('#dash-charts').innerHTML = `
      <div class="card chart-card">
        <div class="dash-card-head">
          <h3><span class="dash-hicon dash-hicon-blue" aria-hidden="true">${DASH_ICONS.doc}</span> Score Trend</h3>
          <div class="chart-legend"><span class="cl-item"><i class="cl-dot" style="background:#38bdf8"></i>Student scores</span></div>
        </div>
        ${buildTrendChartSvg(trendLabels, trendValues)}
      </div>
      <div class="card chart-card">
        <div class="dash-card-head">
          <h3><span class="dash-hicon dash-hicon-teal" aria-hidden="true">${DASH_ICONS.book}</span> Subject Averages</h3>
          <div class="chart-legend"><span class="cl-item"><i class="cl-sq" style="background:#4ade80"></i>Avg score %</span></div>
        </div>
        ${buildBarChartSvg(shortLabels, subjScores, subjColors)}
      </div>
      <div class="card chart-card">
        <div class="dash-card-head">
          <h3><span class="dash-hicon dash-hicon-blue" aria-hidden="true">${DASH_ICONS.users}</span> Lessons per Subject</h3>
          <div class="chart-legend">
            <span class="cl-item"><i class="cl-sq" style="background:#2563eb"></i>Lessons</span>
            <span class="cl-item"><i class="cl-dot" style="background:#f59e0b"></i>Score %</span>
          </div>
        </div>
        ${buildComboChartSvg(shortLabels, comboCounts, subjScores)}
      </div>`;
  }

  $('#dash-overview').innerHTML = subjects.map(s => {
    const p = pctSource[s] || 0;
    const meta = SUBJECT_META[s] || { cls: 'ov-blue', bg: 'rgba(56,189,248,.16)', fg: '#38bdf8', icon: '' };
    return `<div class="ov-row">
      <span class="ov-icon" style="background:${meta.bg};color:${meta.fg}" aria-hidden="true">${meta.icon}</span>
      <span class="ov-label">${s}</span>
      <div class="ov-track"><div class="ov-bar ${meta.cls}" style="width:${p}%"></div></div>
      <span class="ov-pct">${p ? p + '%' : '—'}</span>
    </div>`;
  }).join('');

  if ($('#dash-promo')) {
    $('#dash-promo').innerHTML = `
      <div class="dash-promo-left">
        <div class="dash-promo-trophy" aria-hidden="true">${DASH_ICONS.trophy}</div>
        <div>
          <h4>Together for Quality Education!</h4>
          <p>TeachBridge — Building a smarter, brighter future for learners everywhere.</p>
        </div>
      </div>
      <button type="button" class="dash-promo-btn" data-go="planner">Learn More →</button>`;
  }
}

function viewLessonFromLib(id) {
  const item = lib.find(i => i.id == id);
  if (!item) { toast('Open from the Offline Library', 'warn'); return go('library'); }
  showLesson(item);
}

async function viewApiLesson(id) {
  try {
    const res = await api(`/api/lessons/${id}/`);
    showLesson(lessonFromApi(res));
  } catch (e) {
    toast('Could not load lesson.', 'err');
  }
}

/* Build a demo lesson (visual development only) from a dashboard demo row */
function viewDemoLesson(id) {
  const row = DEMO_LESSONS.find(l => l.id === id);
  if (!row) return;
  showLesson(demoLessonItem(row));
}

function demoLessonItem(row) {
  const l = {
    subject: row.subject, grade: row.grade, topic: row.title, duration: 45, status: row.status,
    objectives: [
      `Explain the main idea of ${row.title} in simple words.`,
      `Give two examples of ${row.title} from daily life.`,
      `Complete a short task about ${row.title} correctly.`
    ],
    methodologies: ['Direct instruction with the blackboard', 'Peer learning in mixed pairs', 'Question-and-answer discussion', 'Learning with local, low-cost materials'],
    activities: [
      { name: 'Hook', minutes: 5, desc: `Open with a real-life question or object linked to ${row.title}.` },
      { name: 'Direct teaching', minutes: 15, desc: `Explain ${row.title} step by step using the board and local examples.` },
      { name: 'Guided practice', minutes: 13, desc: 'Pupils work in pairs on short tasks while you circulate.' },
      { name: 'Independent task', minutes: 9, desc: `Each pupil completes an individual exercise on ${row.title}.` },
      { name: 'Review and exit ticket', minutes: 3, desc: 'Three pupils summarise; collect one-line answers as they leave.' }
    ],
    assessment: [`What is ${row.title}?`, `Give one example of ${row.title} you have seen.`, `Why is ${row.title} useful?`],
    explanation: `${row.title} is a topic we can see, name and try in our daily life. Start from what pupils already know, connect it to local examples, and build understanding step by step before asking pupils to work alone.`,
    exercises: {
      mcq: [
        { q: `Which statement about ${row.title} is correct?`, options: [`A clear example of ${row.title} from daily life`, `${row.title} only exists in books`, `${row.title} cannot be learned`, `${row.title} has nothing to do with ${row.subject}`] },
        { q: `Where are pupils most likely to notice ${row.title}?`, options: ['In the world around them', 'Only on television', 'Nowhere at all', 'Only in the teacher’s book'] }
      ],
      tf: [{ q: `We can find examples of ${row.title} around us.` }, { q: `Learning ${row.title} needs expensive materials.` }],
      short: [{ q: `Define ${row.title} in your own words.` }, { q: `Give one example of ${row.title} and explain why it is useful.` }]
    }
  };
  return { type: 'Lesson plan', title: `${row.subject}: ${row.title} (${row.grade})`, structured: l, html: buildLessonBody(l), demo: true };
}

/* =====================================================
   LESSON RESULT RENDERER
   ===================================================== */
let currentItem = null;

function buildLessonBody(l) {
  // Build the legacy .html from structured data (used for library save backward-compat)
  const m = l.duration;
  const flat = Array.isArray(l.exercises) ? l.exercises : null;
  const exercisesHtml = flat
    ? (flat.length ? '<ol>' + flat.map(q => `<li><strong>${esc(q.question || '')}</strong><br>${esc(q.answer || '')}</li>`).join('') + '</ol>' : '')
    : '';
  return acc('Learning objectives', ul(l.objectives.map(esc)), true) +
    acc('Teaching methodologies', ul(l.methodologies.map(esc))) +
    acc(`Classroom activities (${m} min)`, l.activities.map(a => `<div class="step"><b>${esc(a.minutes)} min</b><div><strong>${esc(a.name)}</strong><br>${esc(a.desc)}</div></div>`).join('')) +
    acc('Assessment questions', '<ol>' + l.assessment.map(q => `<li>${esc(q)}</li>`).join('') + '</ol>') +
    (l.explanation ? acc('Simple explanation', `<p>${esc(l.explanation)}</p>`) : '') +
    (l.lessonPlan ? acc('Full lesson plan', `<p>${esc(l.lessonPlan)}</p>`) : '') +
    (exercisesHtml ? acc('Exercises &amp; answers', exercisesHtml) : '');
}

function renderLessonResult(item, opts = {}) {
  const l = item.structured;
  if (!l) return card(item); // fallback to legacy card for non-plan items

  const statusHtml = `<span class="status st-${l.status}">${STATUS[l.status] || l.status}</span>`;
  const actRows = l.activities.map(a => `
    <div class="lr-activity">
      <div class="lr-act-time"><b>${a.minutes}</b><span>min</span></div>
      <div class="lr-act-body"><strong>${esc(a.name)}</strong><p>${esc(a.desc)}</p></div>
    </div>`).join('');

  const letters = ['A', 'B', 'C', 'D', 'E'];
  const ex = l.exercises || {};
  const mcqHtml = (ex.mcq || []).map((q, i) => `
    <div class="lq lq-mcq">
      <div class="lq-badge lq-badge--mcq">MCQ</div>
      <p class="lq-text"><strong>${i + 1}.</strong> ${esc(q.q)}</p>
      <div class="lopts">
        ${(q.options || []).map((o, j) => `<div class="lopt"><span class="lopt-key">${letters[j]}</span><span>${esc(o)}</span></div>`).join('')}
      </div>
    </div>`).join('');

  const tfHtml = (ex.tf || []).map((q, i) => `
    <div class="lq lq-tf">
      <div class="lq-badge lq-badge--tf">T/F</div>
      <p class="lq-text"><strong>${(ex.mcq || []).length + i + 1}.</strong> ${esc(q.q)}</p>
      <div class="lopts lopts-inline"><span class="lopt lopt-chip">True</span><span class="lopt lopt-chip">False</span></div>
    </div>`).join('');

  const shortHtml = (ex.short || []).map((q, i) => `
    <div class="lq lq-short">
      <div class="lq-badge lq-badge--short">Short</div>
      <p class="lq-text"><strong>${(ex.mcq || []).length + (ex.tf || []).length + i + 1}.</strong> ${esc(q.q)}</p>
      <div><button class="btn ghost sm" data-reveal style="margin-top:8px">Show model answer</button></div>
      <div class="ans">Model answer: a correct answer mentions the key idea of ${esc(l.topic)} and one clear example.</div>
    </div>`).join('');

  // Backend lessons return a flat list of {question, answer} pairs.
  const flatEx = Array.isArray(l.exercises) ? l.exercises : null;
  const flatHtml = flatEx ? flatEx.map((q, i) => `
    <div class="lq lq-short">
      <p class="lq-text"><strong>${i + 1}.</strong> ${esc(q.question || '')}</p>
      <div><button class="btn ghost sm" data-reveal style="margin-top:8px">Show answer</button></div>
      <div class="ans">Answer: ${esc(q.answer || '')}</div>
    </div>`).join('') : '';
  const hasExercises = flatEx
    ? flatEx.length > 0
    : !!((ex.mcq || []).length || (ex.tf || []).length || (ex.short || []).length);

  const speechText = `Lesson: ${l.topic}. Subject: ${l.subject}, ${l.grade}. Objectives: ${l.objectives.join('. ')}. ${l.explanation}`;

  const backBtn = opts.inline ? '' : `<button class="btn ghost" data-go="dashboard">← Back to Dashboard</button>`;
  const saveBtn = opts.inline ? `<button class="btn" data-save>Save to library</button>` : '';
  const demoBadge = item.demo ? '<div class="lr-demo-notice">Demo lesson — visual development only, not live data</div>' : '';

  return `
    <div class="lr-wrap">
      ${demoBadge}
      <div class="lr-header">
        <div class="lr-header-info">
          <div class="lr-meta">${esc(l.subject)} · ${esc(l.grade)} · ${l.duration} min</div>
          <h2 class="lr-title">${esc(l.topic)}</h2>
          <div class="lr-status">${statusHtml}</div>
        </div>
      </div>
      <div class="lr-actions">
        ${backBtn}
        <button class="btn ghost" data-print>Print</button>
        <button class="btn ghost" data-copy-lesson>Copy</button>
        <button class="btn ghost" data-say="${esc(speechText)}" data-lang="en-US">Read aloud</button>
        <button class="btn ghost sm" data-stop>Stop</button>
        ${saveBtn}
      </div>

      <div class="lr-body">
        <section class="lr-section">
          <h3 class="lr-sec-title">Learning objectives</h3>
          <ul class="lr-list">${l.objectives.map(o => `<li>${esc(o)}</li>`).join('')}</ul>
        </section>

        <section class="lr-section">
          <h3 class="lr-sec-title">Teaching methodologies</h3>
          <ul class="lr-list">${l.methodologies.map(m => `<li>${esc(m)}</li>`).join('')}</ul>
        </section>

        <section class="lr-section">
          <h3 class="lr-sec-title">Lesson activities</h3>
          <div class="lr-activities">${actRows}</div>
        </section>

        <section class="lr-section">
          <h3 class="lr-sec-title">Assessment questions</h3>
          <ol class="lr-list">${l.assessment.map(q => `<li>${esc(q)}</li>`).join('')}</ol>
        </section>

        ${l.explanation ? `<section class="lr-section lr-explain">
          <h3 class="lr-sec-title">Simple explanation</h3>
          <p class="lr-explain-text">${esc(l.explanation)}</p>
        </section>` : ''}

        ${l.lessonPlan ? `<section class="lr-section">
          <h3 class="lr-sec-title">Full lesson plan</h3>
          <p class="lr-explain-text">${esc(l.lessonPlan)}</p>
        </section>` : ''}

        <section class="lr-section">
          <h3 class="lr-sec-title">Exercises &amp; quiz</h3>
          ${!hasExercises ? '<p class="empty">No exercises were generated.</p>'
            : flatEx ? `<div class="lq-list">${flatHtml}</div>`
            : `<div class="lq-legend">
            <span class="lq-badge lq-badge--mcq">MCQ</span> Multiple choice &nbsp;
            <span class="lq-badge lq-badge--tf">T/F</span> True / False &nbsp;
            <span class="lq-badge lq-badge--short">Short</span> Short answer
          </div>
          <div class="lq-list">${mcqHtml}${tfHtml}${shortHtml}</div>`}
        </section>
      </div>
    </div>`;
}

function showLesson(item) {
  currentItem = item;
  const l = item.structured;
  if (!l) {
    // Legacy: show library HTML in a simple wrapper
    $('#lesson-container').innerHTML = `
      <div class="lr-wrap">
        <div class="lr-actions"><button class="btn ghost" data-go="dashboard">← Back to Dashboard</button><button class="btn ghost" data-print>Print</button></div>
        <div class="card">${item.html}</div>
      </div>`;
  } else {
    $('#lesson-container').innerHTML = renderLessonResult(item, { inline: false });
  }
  go('lesson');
}

// Copy lesson text
document.addEventListener('click', e => {
  const cp = e.target.closest('[data-copy-lesson]');
  if (!cp) return;
  const wrap = cp.closest('.lr-wrap');
  const text = wrap ? wrap.innerText : '';
  navigator.clipboard?.writeText(text).then(() => toast('Copied to clipboard', 'ok')).catch(() => toast('Copy not supported', 'warn'));
});

// Dashboard quick actions, "back to dashboard", lesson view, and API lesson view buttons
document.addEventListener('click', e => {
  const g = e.target.closest('[data-go]');
  if (g) return go(g.dataset.go);

  // Dashboard "View" button for backend lessons
  const va = e.target.closest('[data-view-api-lesson]');
  if (va) return viewApiLesson(+va.dataset.viewApiLesson);

  const v = e.target.closest('[data-view-lesson]');
  if (!v) return;
  const [kind, id] = v.dataset.viewLesson.split(':');
  if (kind === 'demo') return viewDemoLesson(+id);
  viewLessonFromLib(id);
});

/* Start the app (must run after all declarations above).
   Metadata is loaded later, only after a verified session is established. */
boot();

/* =====================================================
   PROFILE MODULE
   - Avatar stored locally (data-URL in tb_avatar_<id>)
   - Name / email edits update the local session cache
     (backend PATCH /api/users/me/ not yet implemented;
      changes reflect in the UI immediately and persist
      in localStorage only)
   - Password change is local-only stub until a backend
     change-password endpoint exists
   ===================================================== */

function getAvatarDataUrl() {
  return user ? store.get('tb_avatar_' + user.id, null) : null;
}
function saveAvatarDataUrl(url) {
  if (user) store.set('tb_avatar_' + user.id, url);
}

/** Push current user data to every profile UI element. */
function applyProfileUI() {
  if (!user) return;
  const initials = (user.name || 'T')[0].toUpperCase();
  const avatarUrl = getAvatarDataUrl();
  const roleName = user.role === 'inspector' ? 'Inspector' : 'Teacher';

  // Topbar pill
  const topInitials = $('#topbar-avatar');
  const topPhoto = $('#topbar-photo');
  const topName = $('#top-user-name');
  if (topInitials) topInitials.textContent = initials;
  if (topName) topName.textContent = user.name;
  if (topPhoto && avatarUrl) {
    topPhoto.src = avatarUrl; topPhoto.classList.remove('hide');
    if (topInitials) topInitials.classList.add('hide');
  } else if (topPhoto) {
    topPhoto.classList.add('hide');
    if (topInitials) topInitials.classList.remove('hide');
  }

  // Profile dropdown
  const ddInitials = $('#dropdown-initials');
  const ddPhoto = $('#dropdown-photo');
  if (ddInitials) ddInitials.textContent = initials;
  if ($('#dropdown-name')) $('#dropdown-name').textContent = user.name;
  if ($('#dropdown-email')) $('#dropdown-email').textContent = user.email || '—';
  if ($('#dropdown-role')) $('#dropdown-role').textContent = roleName;
  if (ddPhoto && avatarUrl) {
    ddPhoto.src = avatarUrl; ddPhoto.classList.remove('hide');
    if (ddInitials) ddInitials.classList.add('hide');
  } else if (ddPhoto) {
    ddPhoto.classList.add('hide');
    if (ddInitials) ddInitials.classList.remove('hide');
  }

  // Account view
  const profInitials = $('#prof-initials');
  const profImg = $('#prof-img');
  if (profInitials) profInitials.textContent = initials;
  if (profImg && avatarUrl) {
    profImg.src = avatarUrl; profImg.classList.remove('hide');
    if (profInitials) profInitials.style.display = 'none';
  } else if (profImg) {
    profImg.classList.add('hide');
    if (profInitials) profInitials.style.display = '';
  }
  if ($('#prof-display-name')) $('#prof-display-name').textContent = user.full_name || user.name;
  if ($('#prof-display-email')) $('#prof-display-email').textContent = user.email || '—';
  if ($('#prof-role-badge')) $('#prof-role-badge').textContent = roleName;

  // Pre-fill edit fields
  if ($('#prof-name-input')) $('#prof-name-input').value = user.full_name || '';
  if ($('#prof-email-input')) $('#prof-email-input').value = user.email || '';
}

// Photo upload
document.addEventListener('change', e => {
  const inp = e.target.closest('#prof-photo-input');
  if (!inp || !inp.files || !inp.files[0]) return;
  const file = inp.files[0];
  if (!file.type.startsWith('image/')) return toast('Please choose an image file.', 'err');
  if (file.size > 5 * 1024 * 1024) return toast('Photo must be under 5 MB.', 'err');
  const reader = new FileReader();
  reader.onload = ev => {
    saveAvatarDataUrl(ev.target.result);
    applyProfileUI();
    toast('Photo updated.', 'ok');
  };
  reader.readAsDataURL(file);
});

// Profile edit form — PATCH /api/me/ (persists to backend)
if ($('#f-profile')) {
  $('#f-profile').addEventListener('submit', async e => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target));
    const name = (d.full_name || '').trim();
    const email = (d.email || '').trim();
    if (!name) return toast('Name cannot be empty.', 'err');
    const btn = $('#prof-save-btn');
    btn.disabled = true;
    btn.textContent = 'Saving…';
    try {
      const updated = await api('/api/me/', { method: 'PATCH', body: { full_name: name, email } });
      // Update local session from server response (never trust client-supplied role)
      user.full_name = updated.full_name || name;
      user.name = user.full_name || updated.username;
      user.email = updated.email || email;
      store.set('tb_session', user);
      applyProfileUI();
      toast('Profile updated.', 'ok');
      // Stay on the Account view — do NOT navigate away
    } catch (err) {
      toast(err.message || 'Could not save profile.', 'err');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Save changes';
    }
  });
}

// Password change form — POST /api/auth/change-password/
if ($('#f-password')) {
  $('#f-password').addEventListener('submit', async e => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target));
    if (!d.current_password) return toast('Enter your current password.', 'err');
    if ((d.new_password || '').length < 8) return toast('New password must be at least 8 characters.', 'err');
    if (d.new_password !== d.confirm_password) return toast('Passwords do not match.', 'err');
    const btn = $('#pwd-save-btn');
    btn.disabled = true;
    btn.textContent = 'Saving…';
    try {
      await api('/api/auth/change-password/', {
        method: 'POST',
        body: { current_password: d.current_password, new_password: d.new_password }
      });
      e.target.reset();
      toast('Password changed. Please sign in again.', 'ok');
      // Password change invalidates the session — sign out cleanly
      setTimeout(() => { clearAuthState(); location.reload(); }, 2000);
    } catch (err) {
      const msg = (err.data && err.data.current_password)
        ? err.data.current_password[0]
        : (err.message || 'Could not change password.');
      toast(msg, 'err');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Change password';
    }
  });
}
