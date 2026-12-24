/* Phase 4.4 — interactive development journal dial.
   Rendering concepts come from the approved portfolio-record prototype, but the
   data is the sanitized 23-record public source in data/journal-records.json.
   Compatibility adaptation: uses the site's existing Three.js r187 ES module
   (js/vendor/three.module.js) instead of loading a second global r128 build.
   r187 enables ColorManagement by default; disabling it and setting linear
   output reproduces the prototype's direct-sRGB two-pass shader without a
   double colour-space conversion, so WebGL and 2D fallback colours match. */
let THREE;
let rendererPromise;

const $ = (id) => document.getElementById(id);
const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];
const COLORS = {
  'git-confirmed': '#c7f36b',
  'verified': '#a5dba6',
  'documented': '#c6b4f8',
  'reported': '#ba9b87'
};
const LABELS = {
  'git-confirmed': 'Git-confirmed',
  'verified': 'Verified',
  'documented': 'Documented',
  'reported': 'Reported'
};
const ABBREV = {
  'Café Common Ground': 'CCG',
  'SEREIN Office': 'OFFICE',
  'PC Tracker': 'PC',
  'Portfolio': 'PORTFOLIO',
  'LIGHTS ON': 'LIGHTS',
  'AMBIENT': 'AMBIENT',
  'Browser Tracker': 'BROWSER',
  'SEREIN': 'SEREIN',
  'Live Voice to Text': 'VOICE',
  'Interactive Experiments': 'EXPERIMENTS',
  'Beyond the Portfolio': 'BEYOND',
  'TradingView Journal Analysis': 'TRADINGVIEW',
  'Trading Journal Web 2.0': 'JOURNAL 2.0',
  'Grade 12 Homeroom System': 'SCHOOL',
  'GitHub profile history': 'GITHUB'
};
const STEP = Math.PI / 60;
const KEY_ANGLE = -0.105;
const RADII = [5.6, 7.3, 9, 10.7, 12.4, 14.1];
const BG = '#090b0e';
const clamp = (n, a, b) => Math.min(b, Math.max(a, n));
const abbrev = (p) => ABBREV[p] || p.slice(0, 12).toUpperCase();
const dateText = (e) => new Date(e.date + 'T00:00:00Z').toLocaleDateString('en-US', {
  month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'
});
const shortDate = (e) => MONTHS[e.m] + ' ' + String(e.day).padStart(2, '0');
const weekStart = (iso) => {
  const d = new Date(iso + 'T00:00:00Z');
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
  return d.toISOString().slice(0, 10);
};

const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const stage = $('dial');
const chart = $('chart');
const pauseBtn = $('pause');
const controls = document.querySelector('.journal-controls');
const timelineView = $('timeline-view');
const listView = $('list-view');
const emptyView = $('journal-empty');
const yearSelect = $('jt-year');
const projectSelect = $('jt-project');
const dateSelect = $('jt-date');
const resultCount = $('jt-count');
const viewButtons = [...document.querySelectorAll('.jt-view')];
const staticEntries = [...document.querySelectorAll('.journal-entry')];

let allRecords = [];
let events = [];
let active = 0;
let target = 0;
let position = 0;
let playing = false;
let lastAdvance = 0;
let lastFrame = 0;
let raf = 0;
let needsRender = true;
let mode = 'pending';
let view = 'timeline';
let windowAnchor = -999;
let inViewport = false;
let hashTouched = false;
let renderer, scene, camera, dial, glow, targetTexture, blurTexture, postScene, postCamera, postMat, dialData;
let flatCanvas, flatCtx, sizeObserver;
let renderCount = 0;
const filters = { year: '', project: '', date: '' };

function pickTier() {
  const coarse = matchMedia('(pointer: coarse)').matches;
  const cores = navigator.hardwareConcurrency || 8;
  const memory = navigator.deviceMemory || 8;
  const saveData = navigator.connection?.saveData === true;
  if (coarse || innerWidth <= 720 || saveData || (cores <= 2 && memory <= 4)) {
    return { tier: 'flat', webgl: false, dpr: 1.25 };
  }
  if (cores <= 4 || memory <= 4 || (devicePixelRatio || 1) > 2) {
    return { tier: 'balanced', webgl: true, dpr: 1.25 };
  }
  return { tier: 'high', webgl: true, dpr: 1.5 };
}
let quality = pickTier();
window.__journalTimelineStats = {
  get mode() { return mode; },
  get tier() { return quality.tier; },
  get renderCount() { return renderCount; },
  get inViewport() { return inViewport; },
  get playing() { return playing; },
  get renderWidth() { return mode === 'three' ? renderer?.domElement.width || 0 : flatCanvas?.width || 0; }
};

function shouldAnimate() {
  return !document.hidden && inViewport && view === 'timeline';
}

function stop() {
  if (raf) cancelAnimationFrame(raf);
  raf = 0;
  lastFrame = 0;
}

function schedule() {
  if (mode !== 'pending' && !raf && shouldAnimate()) raf = requestAnimationFrame(tick);
}

function tick(t) {
  raf = 0;
  if (!shouldAnimate()) { lastFrame = 0; return; }
  const dt = Math.min(50, t - (lastFrame || t));
  lastFrame = t;
  if (playing && t - lastAdvance > 1800) {
    lastAdvance = t;
    if (active < events.length - 1) select(active + 1);
    else setPlaying(false);
  }
  const delta = target - position;
  if (Math.abs(delta) > .001) {
    position += delta * (1 - Math.exp(-Math.max(dt, 8) / 135));
    needsRender = true;
  } else if (position !== target) {
    position = target;
    needsRender = true;
  }
  if (needsRender) {
    if (mode === 'three') render();
    else drawFlat();
  }
  if (playing || Math.abs(target - position) > .001) schedule();
}

function decorate(record, i) {
  const d = new Date(record.date + 'T00:00:00Z');
  return {
    ...record, i,
    m: d.getUTCMonth(),
    day: d.getUTCDate(),
    year: d.getUTCFullYear(),
    weekday: d.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' }).toUpperCase(),
    week: weekStart(record.date)
  };
}

function buildFilters() {
  for (const [select, key] of [[yearSelect, 'year'], [projectSelect, 'project'], [dateSelect, 'date']]) {
    const values = [...new Set(allRecords.map((r) => key === 'year' ? r.date.slice(0, 4) : r[key]))].sort();
    select.replaceChildren(new Option(key === 'year' ? 'All years' : key === 'project' ? 'All projects' : 'All dates', ''));
    for (const v of values) select.append(new Option(key === 'date' ? dateText({ date: v }) : v, v));
    select.value = filters[key];
  }
}

function buildEvents(preferredId) {
  const old = preferredId || events[active]?.id;
  const matched = allRecords.filter((r) =>
    (!filters.year || r.date.startsWith(filters.year)) &&
    (!filters.project || r.project === filters.project) &&
    (!filters.date || r.date === filters.date)
  );
  events = matched.map(decorate);
  if (!events.length) {
    active = target = position = 0;
    windowAnchor = -999;
    resultCount.textContent = `0 of ${allRecords.length} dated records`;
    timelineView.hidden = true;
    listView.hidden = true;
    emptyView.hidden = false;
    chart.replaceChildren();
    syncStaticList();
    setPlaying(false);
    stop();
    return;
  }
  emptyView.hidden = true;
  timelineView.hidden = view !== 'timeline';
  listView.hidden = view !== 'list';
  const found = events.findIndex((e) => e.id === old);
  active = found >= 0 ? found : Math.max(0, events.findIndex((e) => e.id === 'evt-371d746e2447fd'));
  if (active < 0) active = events.length - 1;
  target = position = active;
  windowAnchor = -999;
  resultCount.textContent = `${events.length} of ${allRecords.length} dated records`;
  buildChart();
  syncStaticList();
  updateCard(active);
  if (mode === 'three') rebuildDial();
  else if (mode === 'flat') needsRender = true;
  schedule();
}

function buildChart() {
  chart.replaceChildren();
  const weeks = [];
  for (const e of events) {
    let bucket = weeks.find((w) => w.week === e.week);
    if (!bucket) { bucket = { week: e.week, rows: [] }; weeks.push(bucket); }
    bucket.rows.push(e);
  }
  const cells = [];
  let prev = null;
  for (const w of weeks) {
    if (prev && (new Date(w.week + 'T00:00:00Z') - new Date(prev + 'T00:00:00Z')) / 86400000 > 7) {
      const gap = document.createElement('span');
      gap.className = 'gap';
      gap.textContent = '⋯';
      gap.title = 'Undated week gap — no dated records shown';
      cells.push(gap);
    }
    const last = w.rows[w.rows.length - 1];
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `week ${last.evidence}`;
    btn.dataset.week = w.week;
    btn.title = `Week of ${w.week}: ${w.rows.length} recorded milestone${w.rows.length === 1 ? '' : 's'}`;
    btn.setAttribute('aria-label', btn.title);
    for (let j = 0; j < w.rows.length; j++) {
      const block = document.createElement('span');
      block.className = 'block';
      btn.append(block);
    }
    btn.addEventListener('click', () => choose(w.rows[0].i, true));
    cells.push(btn);
    prev = w.week;
  }
  chart.style.gridTemplateColumns = `repeat(${cells.length}, minmax(0, 1fr))`;
  chart.append(...cells);
  $('range-first').textContent = shortDate(events[0]) + ' ' + events[0].year;
  $('range-last').textContent = shortDate(events[events.length - 1]) + ' ' + events[events.length - 1].year;
  updateChartSelection();
}

function updateChartSelection() {
  const current = events[active];
  chart.querySelectorAll('.week').forEach((el) => {
    const selected = el.dataset.week === current.week;
    el.classList.toggle('selected', selected);
    el.setAttribute('aria-pressed', String(selected));
  });
}

function sourceNodes(source) {
  const fragment = document.createDocumentFragment();
  source.forEach((s, i) => {
    if (i) fragment.append(' · ');
    if (s.startsWith('https://')) {
      const a = document.createElement('a');
      a.href = s;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = s.replace('https://github.com/', 'github.com/');
      fragment.append(a);
    } else {
      fragment.append(s);
    }
  });
  return fragment;
}

function updateCard(i) {
  active = clamp(i, 0, events.length - 1);
  const e = events[active];
  const color = COLORS[e.evidence];
  $('avatar').textContent = abbrev(e.project).slice(0, 3);
  $('project-name').textContent = e.project;
  $('record-date').textContent = `${dateText(e)} · ${e.weekday}`;
  const ev = $('record-evidence');
  ev.textContent = LABELS[e.evidence];
  ev.className = 'status ' + e.evidence;
  const status = $('record-status');
  status.textContent = e.status.toUpperCase();
  status.style.color = color;
  $('record-title').textContent = e.title;
  const role = $('record-role');
  if (e.role && e.roleEvidence) {
    role.textContent = `Role: ${e.role} · Role evidence: ${e.roleEvidence}`;
    role.hidden = false;
  } else {
    role.textContent = '';
    role.hidden = true;
  }
  $('record-work').textContent = e.work;
  $('record-outcome').textContent = e.outcome;
  $('record-source').replaceChildren('Sources: ', sourceNodes(e.source));
  $('record-basis').textContent = 'Date basis: ' + e.dateBasis;
  $('record-scope').textContent = 'Evidence scope: ' + e.evidenceScope;
  const same = events.filter((r) => r.date === e.date && r.i !== e.i);
  const sameEl = $('same-day');
  sameEl.replaceChildren();
  if (same.length) {
    sameEl.append('Other milestones on this day: ');
    same.forEach((r, idx) => {
      if (idx) sameEl.append(' · ');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = r.project + ' — ' + r.title;
      btn.style.cssText = 'display:inline;border:0;background:none;padding:0;color:#d9f7a2;text-decoration:underline;font:inherit;text-align:left';
      btn.addEventListener('click', () => choose(r.i, true));
      sameEl.append(btn);
    });
  } else {
    sameEl.textContent = 'No other dated milestone on this day.';
  }
  $('chart-date').textContent = shortDate(e) + ' ' + e.year;
  $('dial-month').textContent = MONTHS[e.m] + ' ' + e.year;
  $('dial-status').textContent = LABELS[e.evidence].toUpperCase() + ' ACTIVITY';
  $('card-index').textContent = `${active + 1} / ${events.length}`;
  updateChartSelection();
  $('prev').disabled = active === 0;
  $('next').disabled = active === events.length - 1;
  syncStaticList();
  if (glow) glow.material.uniforms.uColor.value.set(color);
  needsRender = true;
}

function syncStaticList() {
  const matching = new Set(events.map((e) => e.id));
  staticEntries.forEach((el) => {
    el.hidden = !matching.has(el.id);
    el.setAttribute('aria-current', String(el.id === events[active]?.id));
  });
}

function setPlaying(on) {
  if (!events.length) on = false;
  playing = !!on && !reduced.matches && shouldAnimate();
  pauseBtn.disabled = reduced.matches;
  pauseBtn.textContent = playing ? 'Ⅱ' : '▶';
  pauseBtn.dataset.playing = String(playing);
  pauseBtn.setAttribute('aria-label', playing ? 'Pause timeline' : 'Play timeline');
  pauseBtn.title = reduced.matches ? 'Playback disabled by reduced motion' : playing ? 'Pause timeline' : 'Play timeline';
  if (playing) {
    if (active === events.length - 1) select(0, true);
    lastAdvance = performance.now();
    schedule();
  }
}

function select(i, immediate = false) {
  if (!events.length) return;
  i = clamp(Math.round(i), 0, events.length - 1);
  if (i === active && !immediate) return;
  const snap = immediate || reduced.matches || Math.abs(position - i) > 18;
  target = i;
  updateCard(i);
  if (snap) position = i;
  if (mode === 'three' && (Math.abs(i - windowAnchor) > 21 || windowAnchor === -999)) rebuildDial();
  if (hashTouched) history.replaceState(null, '', '#' + events[i].id);
  needsRender = true;
  schedule();
}

function choose(i, immediate = false) {
  setPlaying(false);
  select(i, immediate);
}

function visibleEvents() {
  return events.slice(Math.max(0, windowAnchor - 35), Math.min(events.length, windowAnchor + 36));
}

/* ---------- Three.js r187 dial + two-pass depth-of-focus shader ---------- */

function initPost() {
  targetTexture = new THREE.WebGLRenderTarget(1, 1, {
    minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: true
  });
  blurTexture = new THREE.WebGLRenderTarget(1, 1, {
    minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false
  });
  postScene = new THREE.Scene();
  postCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  postMat = new THREE.ShaderMaterial({
    uniforms: {
      tScene: { value: targetTexture.texture },
      uResolution: { value: new THREE.Vector2(1, 1) },
      uA: { value: new THREE.Vector2(.5, .5) },
      uB: { value: new THREE.Vector2(.8, .47) },
      uDirection: { value: new THREE.Vector2(1, 0) },
      uGrain: { value: 0 }
    },
    vertexShader: 'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader: `
      uniform sampler2D tScene;uniform vec2 uResolution,uA,uB,uDirection;uniform float uGrain;varying vec2 vUv;
      float noise(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
      void main(){vec2 a=uA*uResolution,b=uB*uResolution,p=vUv*uResolution;vec2 dir=normalize(b-a);float distanceToLine=abs((p.x-a.x)*dir.y-(p.y-a.y)*dir.x);float normalized=distanceToLine/uResolution.y;float radius=smoothstep(.012,.32,normalized)*6.0*min(1.,uResolution.y/700.);vec2 d=uDirection*radius/uResolution/5.;vec4 col=texture2D(tScene,vUv)*.202;col+=(texture2D(tScene,vUv+d)+texture2D(tScene,vUv-d))*.178;col+=(texture2D(tScene,vUv+d*2.)+texture2D(tScene,vUv-d*2.))*.122;col+=(texture2D(tScene,vUv+d*3.)+texture2D(tScene,vUv-d*3.))*.066;col+=(texture2D(tScene,vUv+d*4.)+texture2D(tScene,vUv-d*4.))*.026;col+=(texture2D(tScene,vUv+d*5.)+texture2D(tScene,vUv-d*5.))*.007;float grain=(noise(gl_FragCoord.xy)-.5)*.009*uGrain;gl_FragColor=vec4(max(vec3(0.),col.rgb+grain),1.);}`
  });
  postScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), postMat));
}

function buildThree() {
  scene = new THREE.Scene();
  scene.background = new THREE.Color(BG);
  camera = new THREE.PerspectiveCamera(42, 1, .1, 200);
  renderer = new THREE.WebGLRenderer({ antialias: false, alpha: false, powerPreference: quality.tier === 'high' ? 'high-performance' : 'low-power' });
  renderer.setPixelRatio(1);
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;
  stage.prepend(renderer.domElement);
  renderer.domElement.setAttribute('aria-hidden', 'true');
  dial = new THREE.Group();
  dial.position.set(-18.5, 0, 0);
  scene.add(dial);
  glow = new THREE.Mesh(new THREE.PlaneGeometry(32, 32), new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: { uColor: { value: new THREE.Color(COLORS[events[active].evidence]) } },
    vertexShader: 'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: 'varying vec2 vUv;uniform vec3 uColor;void main(){float r=length(vUv-.5)*2.;float a=pow(max(0.,1.-r),2.3)*.21;gl_FragColor=vec4(uColor,a);}'
  }));
  glow.position.z = -.025;
  dial.add(glow);
  initPost();
  mode = 'three';
  stage.dataset.mode = 'three';
  rebuildDial();
  sizeObserver?.disconnect();
  sizeObserver = new ResizeObserver(resize);
  sizeObserver.observe(stage);
  resize();
  schedule();
  renderer.domElement.addEventListener('webglcontextlost', (e) => { e.preventDefault(); initFlat(); });
}

function rebuildDial() {
  windowAnchor = active;
  if (dialData) {
    dial.remove(dialData);
    dialData.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      if (o.material) {
        if (o.material.map) o.material.map.dispose();
        o.material.dispose();
      }
    });
  }
  dialData = new THREE.Group();
  dial.add(dialData);
  const circles = [];
  for (const r of RADII) {
    const count = Math.round(2 * Math.PI * r / .24);
    for (let j = 0; j < count; j++) {
      const a = j / count * Math.PI * 2;
      circles.push([r * Math.cos(a), r * Math.sin(a), .033, '#9b8e94', .60]);
    }
  }
  const vis = visibleEvents();
  for (const e of vis) {
    const a = e.i * STEP;
    const ring = RADII[(e.i * 7 + e.m * 3) % RADII.length];
    const c = COLORS[e.evidence];
    circles.push([ring * Math.cos(a), ring * Math.sin(a), .085, c, 1]);
    for (let r = ring + .22; r < 16.35; r += .27) {
      circles.push([r * Math.cos(a), r * Math.sin(a), .026, c, .44]);
    }
  }
  const dots = new THREE.InstancedMesh(
    new THREE.CircleGeometry(1, 9),
    new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }),
    circles.length
  );
  const dummy = new THREE.Object3D();
  circles.forEach(([x, y, r, c, o], i) => {
    dummy.position.set(x, y, .005);
    dummy.scale.set(r, r, 1);
    dummy.updateMatrix();
    dots.setMatrixAt(i, dummy.matrix);
    dots.setColorAt(i, new THREE.Color(c).lerp(new THREE.Color(BG), 1 - o));
  });
  dots.instanceMatrix.needsUpdate = true;
  if (dots.instanceColor) dots.instanceColor.needsUpdate = true;
  dialData.add(dots);

  const atlas = document.createElement('canvas');
  atlas.width = 4096;
  atlas.height = 4096;
  const ctx = atlas.getContext('2d');
  ctx.textBaseline = 'middle';
  const pos = [], uv = [], indices = [], TILEW = 1320, TILEH = 94, SCALE = .0114;
  function quad(x, y, w, h, a, r) {
    const C = Math.cos(a), S = Math.sin(a);
    const corners = [[r, -h / 2], [r + w, -h / 2], [r + w, h / 2], [r, h / 2]];
    const base = pos.length / 3;
    for (const [u, v] of corners) pos.push(C * u - S * v, S * u + C * v, .015);
    const u0 = x / 4096, u1 = (x + w / SCALE) / 4096;
    const v0 = 1 - (y + h / SCALE) / 4096, v1 = 1 - y / 4096;
    uv.push(u0, v0, u1, v0, u1, v1, u0, v1);
    indices.push(base, base + 1, base + 2, base, base + 2, base + 3);
  }
  vis.forEach((e, j) => {
    const x = (j % 3) * TILEW, y = Math.floor(j / 3) * TILEH;
    ctx.font = '500 36px "IBM Plex Mono", monospace';
    ctx.fillStyle = COLORS[e.evidence];
    ctx.fillText(String(e.day).padStart(2, '0'), x + 2, y + TILEH / 2);
    ctx.font = '400 25px "IBM Plex Mono", monospace';
    ctx.fillStyle = '#aa9fa7';
    ctx.fillText(e.weekday, x + 65, y + TILEH / 2);
    ctx.font = '500 30px "IBM Plex Mono", monospace';
    ctx.fillStyle = COLORS[e.evidence];
    const tag = abbrev(e.project);
    ctx.fillText(tag, x + 190, y + TILEH / 2);
    ctx.font = '400 44px Manrope, sans-serif';
    ctx.fillStyle = '#f1e9e3';
    const prefixW = Math.min(tag.length * 19 + 214, 620);
    let title = e.title;
    while (title.length > 3 && ctx.measureText(title).width > 1310 - prefixW) title = title.slice(0, -2) + '…';
    ctx.fillText(title, x + prefixW, y + TILEH / 2);
    quad(x, y, TILEW * SCALE, TILEH * SCALE, e.i * STEP, 17.1);
  });
  const boundaries = [];
  for (let j = 0; j < vis.length; j++) {
    const e = vis[j], prev = vis[j - 1];
    if (!prev || e.m !== prev.m || e.year !== prev.year) boundaries.push(e);
  }
  boundaries.slice(0, 12).forEach((e, j) => {
    const x = j * 310, y = 3800;
    ctx.font = '700 73px Syne, sans-serif';
    ctx.fillStyle = '#a596a1';
    ctx.fillText(MONTHS[e.m], x + 5, y + 56);
    quad(x, y, 310 * SCALE, 112 * SCALE, (e.i + .45) * STEP, 14.55);
  });
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geometry.setIndex(indices);
  const texture = new THREE.CanvasTexture(atlas);
  texture.generateMipmaps = false;
  texture.minFilter = THREE.LinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  dialData.add(new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
    map: texture, transparent: true, depthWrite: false, side: THREE.DoubleSide
  })));
  needsRender = true;
}

function resize() {
  if (!initializedThree()) return;
  const w = Math.max(1, stage.clientWidth), h = Math.max(1, stage.clientHeight);
  const pixelRatio = Math.min(devicePixelRatio || 1, quality.dpr, 2250 / w);
  const rw = Math.max(1, Math.floor(w * pixelRatio)), rh = Math.max(1, Math.floor(h * pixelRatio));
  renderer.setSize(rw, rh, false);
  renderer.domElement.style.width = '100%';
  renderer.domElement.style.height = '100%';
  targetTexture.setSize(rw, rh);
  blurTexture.setSize(rw, rh);
  postMat.uniforms.uResolution.value.set(rw, rh);
  camera.aspect = w / h;
  const mobile = matchMedia('(max-width:720px)').matches;
  const tx = mobile ? 3.5 : 0;
  // At short desktop heights, project the active label above the detail card.
  // The farther-down camera target is limited to this compact viewport tier.
  const ty = mobile ? -2.5 : innerHeight <= 800 ? -6.5 : -4.65;
  const distance = mobile ? 15.5 : 17.6;
  camera.position.set(tx, ty - distance * .68, distance * .7332);
  camera.lookAt(tx, ty, 0);
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld();
  needsRender = true;
  schedule();
}

function initializedThree() { return mode === 'three' && !!renderer; }

function projectAt(r) {
  const v = new THREE.Vector3(dial.position.x + r * Math.cos(KEY_ANGLE), dial.position.y + r * Math.sin(KEY_ANGLE), .015);
  v.project(camera);
  return new THREE.Vector2(v.x * .5 + .5, v.y * .5 + .5);
}

function render() {
  dial.rotation.z = KEY_ANGLE - position * STEP;
  postMat.uniforms.uA.value.copy(projectAt(19.83));
  postMat.uniforms.uB.value.copy(projectAt(27));
  renderer.setRenderTarget(targetTexture);
  renderer.render(scene, camera);
  postMat.uniforms.tScene.value = targetTexture.texture;
  postMat.uniforms.uDirection.value.set(1, 0);
  postMat.uniforms.uGrain.value = 0;
  renderer.setRenderTarget(blurTexture);
  renderer.render(postScene, postCamera);
  postMat.uniforms.tScene.value = blurTexture.texture;
  postMat.uniforms.uDirection.value.set(0, 1);
  postMat.uniforms.uGrain.value = 1;
  renderer.setRenderTarget(null);
  renderer.render(postScene, postCamera);
  renderCount++;
  needsRender = false;
}

/* ---------- Perspective canvas fallback (mobile, low-power, no-WebGL) ---------- */

function initFlat() {
  if (mode === 'flat' && flatCanvas) return;
  sizeObserver?.disconnect();
  mode = 'flat';
  stage.dataset.mode = 'flat';
  if (renderer) { renderer.domElement.remove(); try { renderer.dispose(); } catch (_) {} renderer = null; }
  if (flatCanvas) flatCanvas.remove();
  flatCanvas = document.createElement('canvas');
  flatCanvas.setAttribute('aria-hidden', 'true');
  stage.prepend(flatCanvas);
  flatCtx = flatCanvas.getContext('2d');
  sizeObserver = new ResizeObserver(() => { needsRender = true; schedule(); });
  sizeObserver.observe(stage);
  needsRender = true;
  schedule();
}

function drawFlat() {
  const w = stage.clientWidth, h = stage.clientHeight;
  if (w < 1 || h < 1) return;
  const dpr = Math.min(devicePixelRatio || 1, quality.dpr, 2250 / w);
  const W = Math.floor(w * dpr), H = Math.floor(h * dpr);
  if (W < 1 || H < 1) return;
  if (flatCanvas.width !== W || flatCanvas.height !== H) { flatCanvas.width = W; flatCanvas.height = H; }
  const c = flatCtx;
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.fillStyle = BG;
  c.fillRect(0, 0, w, h);
  const mobile = w <= 720, tx = mobile ? 3.5 : 0;
  const softenLabels = mobile;
  const ty = mobile ? -2.5 : innerHeight <= 800 ? -6.5 : -4.65;
  const dist = mobile ? 15.5 : 17.6, f = h / 2 / Math.tan(42 * Math.PI / 360);
  const proj = (x, y) => {
    const z = dist + .68 * (y - ty);
    return z < .5 ? null : [w / 2 + (x - tx) * f / z, h / 2 - .7332 * (y - ty) * f / z];
  };
  const point = (r, a) => proj(-18.5 + r * Math.cos(a), r * Math.sin(a));
  const aa = KEY_ANGLE - position * STEP;
  const focus = point(20, KEY_ANGLE), end = point(27, KEY_ANGLE);
  if (!focus || !end) { needsRender = false; return; }
  const dx = end[0] - focus[0], dy = end[1] - focus[1], length = Math.hypot(dx, dy);
  const blurAt = (p) => Math.min(8, Math.max(0, Math.abs((p[0] - focus[0]) * dy - (p[1] - focus[1]) * dx) / length / h - .022) * 40);
  const center = proj(-18.5, 0);
  const gr = c.createRadialGradient(center[0], center[1], 1, center[0], center[1], Math.max(w, h) * .70);
  gr.addColorStop(0, COLORS[events[active].evidence] + '30');
  gr.addColorStop(1, BG + '00');
  c.fillStyle = gr;
  c.fillRect(0, 0, w, h);
  function dot(r, a, radius, color, opacity) {
    const p = point(r, a);
    if (!p || p[0] < -15 || p[0] > w + 15 || p[1] < -15 || p[1] > h + 15) return;
    const s = Math.max(.45, radius * f / (dist + .68 * (r * Math.sin(a) - ty)));
    c.globalAlpha = opacity;
    c.fillStyle = color;
    c.beginPath();
    c.ellipse(p[0], p[1], s, s * .72, 0, 0, Math.PI * 2);
    c.fill();
  }
  for (const r of RADII) {
    const n = Math.ceil(2 * Math.PI * r / .24);
    for (let i = 0; i < n; i++) dot(r, i / n * Math.PI * 2 + aa, .033, '#9b8e94', .48);
  }
  for (const e of events.slice(Math.max(0, Math.round(position) - 25), Math.round(position) + 26)) {
    const a = e.i * STEP + aa, ring = RADII[(e.i * 7 + e.m * 3) % RADII.length];
    const color = COLORS[e.evidence], p = point(17.1, a);
    if (!p) continue;
    for (let r = ring + .22; r < 16.35; r += .27) dot(r, a, .026, color, .4);
    dot(ring, a, .085, color, 1);
    const p2 = point(18.1, a);
    const up = proj(-18.5 + 17.1 * Math.cos(a) - Math.sin(a), 17.1 * Math.sin(a) + Math.cos(a));
    if (!p2 || !up) continue;
    c.save();
    c.globalAlpha = 1;
    c.filter = softenLabels ? `blur(${blurAt(p)}px)` : 'none';
    c.translate(p[0], p[1]);
    c.transform(p2[0] - p[0], p2[1] - p[1], p[0] - up[0], p[1] - up[1], 0, 0);
    c.scale(.0114, .0114);
    c.textBaseline = 'middle';
    c.font = '500 36px "IBM Plex Mono", monospace';
    c.fillStyle = color;
    c.fillText(String(e.day).padStart(2, '0'), 2, 0);
    c.font = '400 25px "IBM Plex Mono", monospace';
    c.fillStyle = '#aa9fa7';
    c.fillText(e.weekday, 65, 0);
    c.font = '500 30px "IBM Plex Mono", monospace';
    c.fillStyle = color;
    const tag = abbrev(e.project);
    c.fillText(tag, 190, 0);
    c.font = '400 44px Manrope, sans-serif';
    c.fillStyle = '#f1e9e3';
    c.fillText(e.title, Math.min(tag.length * 19 + 214, 620), 0);
    c.restore();
    if (e.i === 0 || events[e.i - 1].m !== e.m || events[e.i - 1].year !== e.year) {
      const m = point(14.55, a + .02);
      if (m) {
        c.save();
        c.globalAlpha = .65;
        c.filter = softenLabels ? `blur(${blurAt(m)}px)` : 'none';
        c.fillStyle = '#a596a1';
        c.font = `700 ${mobile ? 15 : 25}px Syne, sans-serif`;
        c.fillText(MONTHS[e.m], m[0], m[1]);
        c.restore();
      }
    }
  }
  c.globalAlpha = 1;
  c.filter = 'none';
  renderCount++;
  needsRender = false;
}

/* ---------- Input, filters, views and lifecycle ---------- */

function keyControls(e) {
  if (view !== 'timeline') return;
  if (e.target.matches('select, input, textarea') || e.target.closest('.journal-controls, .source-detail')) return;
  let i = active;
  if (e.key === 'ArrowRight' || e.key === 'ArrowDown') i++;
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') i--;
  else if (e.key === 'Home') i = 0;
  else if (e.key === 'End') i = events.length - 1;
  else return;
  e.preventDefault();
  choose(i);
}
stage.addEventListener('keydown', keyControls);
chart.addEventListener('keydown', keyControls);
document.addEventListener('keydown', keyControls);
$('prev').addEventListener('click', () => choose(active - 1));
$('next').addEventListener('click', () => choose(active + 1));
$('jt-latest').addEventListener('click', () => choose(events.length - 1, true));
pauseBtn.addEventListener('click', () => setPlaying(!playing));
reduced.addEventListener?.('change', () => { setPlaying(false); select(active, true); });

let chartDragging = false;
function chartAt(x) {
  const weeks = [...chart.querySelectorAll('.week')];
  let best = null, distance = Infinity;
  for (const el of weeks) {
    const r = el.getBoundingClientRect();
    if (x >= r.left && x <= r.right) { best = el; break; }
    const d = Math.min(Math.abs(x - r.left), Math.abs(x - r.right));
    if (d < distance) { distance = d; best = el; }
  }
  if (!best) return;
  const idx = events.findIndex((e) => e.week === best.dataset.week);
  if (idx >= 0) choose(idx, true);
}
chart.addEventListener('pointerdown', (e) => {
  chartDragging = true;
  chart.setPointerCapture(e.pointerId);
  chartAt(e.clientX);
});
chart.addEventListener('pointermove', (e) => { if (chartDragging) chartAt(e.clientX); });
['pointerup', 'pointercancel', 'lostpointercapture'].forEach((t) => chart.addEventListener(t, () => { chartDragging = false; }));

let dragging = false, sx = 0, dragFrom = 0;
stage.addEventListener('pointerdown', (e) => {
  dragging = true;
  sx = e.clientX;
  dragFrom = target;
  setPlaying(false);
  stage.setPointerCapture(e.pointerId);
});
stage.addEventListener('pointermove', (e) => {
  if (!dragging) return;
  stage.dataset.drag = 'true';
  choose(dragFrom + (sx - e.clientX) / 32);
});
['pointerup', 'pointercancel', 'lostpointercapture'].forEach((t) => stage.addEventListener(t, () => {
  dragging = false;
  delete stage.dataset.drag;
}));

for (const [select, key] of [[yearSelect, 'year'], [projectSelect, 'project'], [dateSelect, 'date']]) {
  select.addEventListener('change', () => {
    filters[key] = select.value;
    setPlaying(false);
    buildEvents();
  });
}
$('jt-reset').addEventListener('click', () => {
  resetFilters();
});

function resetFilters() {
  filters.year = filters.project = filters.date = '';
  yearSelect.value = projectSelect.value = dateSelect.value = '';
  setPlaying(false);
  buildEvents();
}
$('jt-empty-reset').addEventListener('click', resetFilters);

function setView(next, { updateUrl = true } = {}) {
  view = next === 'list' ? 'list' : 'timeline';
  timelineView.hidden = !events.length || view !== 'timeline';
  listView.hidden = !events.length || view !== 'list';
  emptyView.hidden = !!events.length;
  document.body.classList.toggle('jt-mode-timeline', view === 'timeline');
  document.body.classList.toggle('jt-mode-list', view === 'list');
  viewButtons.forEach((b) => {
    const on = b.dataset.view === view;
    b.classList.toggle('is-selected', on);
    b.setAttribute('aria-pressed', String(on));
  });
  if (view !== 'timeline') setPlaying(false);
  if (updateUrl) {
    const url = new URL(location.href);
    if (view === 'list') url.searchParams.set('view', 'list');
    else url.searchParams.delete('view');
    history.replaceState(null, '', url.pathname + url.search + url.hash);
  }
  inViewport = view === 'timeline' && timelineView.getBoundingClientRect().bottom > 0 && timelineView.getBoundingClientRect().top < innerHeight;
  if (view === 'timeline') {
    stage.dataset.view = 'timeline';
    if (mode === 'pending') void ensureRenderer();
    else {
      resize();
      needsRender = true;
      schedule();
      if (mode === 'flat') drawFlat();
    }
  } else stop();
}
viewButtons.forEach((b) => b.addEventListener('click', () => setView(b.dataset.view)));

for (const el of staticEntries) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'jt-open-dial';
  btn.textContent = 'Show on dial ↗';
  btn.addEventListener('click', () => {
    const idx = events.findIndex((e) => e.id === el.id);
    if (idx < 0) return;
    hashTouched = true;
    setView('timeline');
    choose(idx, true);
    controls.scrollIntoView({ behavior: reduced.matches ? 'auto' : 'smooth', block: 'start' });
  });
  const meta = document.createElement('p');
  meta.className = 'journal-meta';
  meta.append(btn);
  el.append(meta);
}

function applyHash() {
  const hash = location.hash.replace('#', '');
  if (!/^evt-[0-9a-f]{10,16}$/.test(hash)) return false;
  const idx = events.findIndex((e) => e.id === hash);
  if (idx < 0) return false;
  hashTouched = true;
  const wantList = new URL(location.href).searchParams.get('view') === 'list';
  setView(wantList ? 'list' : 'timeline', { updateUrl: false });
  choose(idx, true);
  if (wantList) {
    const entry = $(hash);
    entry?.scrollIntoView({ behavior: reduced.matches ? 'auto' : 'smooth', block: 'center' });
    entry?.querySelector('summary')?.focus({ preventScroll: true });
  } else {
    controls.scrollIntoView({ behavior: reduced.matches ? 'auto' : 'smooth', block: 'start' });
  }
  return true;
}
window.addEventListener('hashchange', applyHash);

document.addEventListener('visibilitychange', () => {
  if (document.hidden) { setPlaying(false); stop(); }
  else schedule();
});
if ('IntersectionObserver' in window) {
  new IntersectionObserver((entries) => {
    inViewport = entries[0].isIntersecting;
    if (!inViewport) { setPlaying(false); stop(); }
    else schedule();
  }, { threshold: 0 }).observe(timelineView);
} else {
  inViewport = true;
}

window.addEventListener('resize', () => {
  const nextQuality = pickTier();
  const wasWebgl = mode === 'three';
  quality = nextQuality;
  if (wasWebgl && !nextQuality.webgl) {
    initFlat();
  } else if (mode === 'flat') {
    needsRender = true;
    schedule();
  } else resize();
}, { passive: true });

async function ensureRenderer() {
  if (mode !== 'pending') return;
  if (rendererPromise) return rendererPromise;
  const attempt = (async () => {
    await Promise.allSettled([
      document.fonts.load('500 36px "IBM Plex Mono"'),
      document.fonts.load('400 25px "IBM Plex Mono"'),
      document.fonts.load('400 44px Manrope'),
      document.fonts.load('700 73px Syne'),
      document.fonts.ready
    ]);
    if (view !== 'timeline' || !events.length) return;
    quality = pickTier();
    if (!quality.webgl || !window.WebGLRenderingContext) {
      initFlat();
      return;
    }
    const probe = document.createElement('canvas');
    let webglAvailable = false;
    try {
      const context = probe.getContext('webgl2') || probe.getContext('webgl');
      webglAvailable = !!context;
      context?.getExtension('WEBGL_lose_context')?.loseContext();
    } catch (_) {}
    if (!webglAvailable) {
      initFlat();
      return;
    }
    try {
      THREE = await import('./journal-three.js');
      if (view !== 'timeline' || !events.length) return;
      THREE.ColorManagement.enabled = false;
      buildThree();
    } catch (err) {
      console.warn('Using perspective canvas fallback:', err);
      initFlat();
    }
    schedule();
  })();
  rendererPromise = attempt;
  try {
    await attempt;
  } finally {
    // If the user left while fonts or the renderer chunk was loading, a later
    // return to the timeline must be able to start initialization again.
    if (mode === 'pending' && rendererPromise === attempt) rendererPromise = null;
  }
}

async function start() {
  const response = await fetch('../data/journal-records.json');
  if (!response.ok) throw new Error('Journal data unavailable');
  const data = await response.json();
  allRecords = data.records.slice().sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
  buildFilters();
  controls.hidden = false;
  const params = new URL(location.href).searchParams;
  setView(params.get('view') === 'list' ? 'list' : 'timeline', { updateUrl: false });
  buildEvents();
  setPlaying(false);
  applyHash();
  if (view === 'timeline') await ensureRenderer();
}
start().catch((err) => console.error('Journal timeline failed to initialise:', err));
