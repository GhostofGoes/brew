// What app.js (index.html) and svg.js (svg.html) share: number formats, the scene in
// the URL, and the feed from the server with its data age. Nothing here imports
// three.js: svg.html does not load it.
export const SCENES = ['cellar', 'fermenters', 'power'];
export const $ = (id) => document.getElementById(id);
export const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

export const fmt = (x, d = 0) => {
  if (x === null || x === undefined || Number.isNaN(Number(x))) return '–';
  const r = Number(Number(x).toFixed(d));
  return (r === 0 ? 0 : r).toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d });
};

// The text for a flag. One that is missing from the snapshot is unknown, not false.
export const flag = (x, yes, no, unknown = '–') => (x === null || x === undefined ? unknown : x ? yes : no);

// The scene that ?scene= names, else the cellar.
export function sceneFromUrl() {
  const s = new URLSearchParams(location.search).get('scene');
  return SCENES.includes(s) ? s : 'cellar';
}

// The scene to show with a frame (null before the first): a site without a power system
// of its own has no power scene, so there the page shows the cellar.
export const sceneFor = (s, f) => (s === 'power' && f?.power.present === false ? 'cellar' : s);

// Mark the scene's button, and carry the scene in the URL and in the link to the
// other page, so a reload and a change of page both keep it.
export function showScene(s) {
  document.querySelectorAll('[data-scene]').forEach((b) => {
    b.classList.toggle('on', b.dataset.scene === s);
    b.setAttribute('aria-current', String(b.dataset.scene === s));
  });
  const url = new URL(location.href);
  url.searchParams.set('scene', s);
  history.replaceState(null, '', url);
  document.querySelector('.fallback').search = `?scene=${s}`;
}

// A site's name goes after the page's own title and heading, as on its FUXA and Grafana
// screens: the white cell has the pages of all sites open next to each other.
let titles = null; // the title and the heading, each with the text that the page came with

function nameSite(name) {
  titles ??= ['title', 'h1'].map((tag) => [document.querySelector(tag), document.querySelector(tag).textContent]);
  for (const [el, text] of titles) {
    const title = name ? `${text} - ${name}` : text;
    if (el.textContent !== title) el.textContent = title;
  }
}

// What the frame says of the plant as a whole: the simulated time, the cellar's own
// faster clock, and the source in the clock panel, and the scenes that the plant has.
export function showClock(f) {
  nameSite(f.site_name);
  document.querySelector('[data-scene="power"]').hidden = f.power.present === false;
  $('simtime').textContent = f.sim_time ? f.sim_time.replace('T', ' ').slice(0, 19) : '–';
  $('kinetic').textContent = f.cellar.kinetic_hours === null ? '–' : `${fmt(f.cellar.kinetic_hours, 1)} h (48× compressed)`;
  $('source').textContent = `${f.source}${f.variant ? ` · ${f.variant}` : ''}${f.speed !== 1 ? ` · ×${f.speed}` : ''}`;
}

// Grey out after this long without a message, or when the state is older than this;
// the same 5 s after which the server marks a snapshot stale. The server sends at
// least one message a second.
const STALE_MS = 5000;
const RETRY_MS = 1000;
// A link that died without closing the socket (a tunnel whose far end went away) never
// tells the browser. After this long without a message, open a new socket.
const DEAD_MS = 10000;

// The server's WebSocket. Read only: nothing is ever sent.
export class Feed {
  constructor(onFrame) {
    this.onFrame = onFrame;
    this.msgs = 0;
    this.frame = null;
    this.waiting = null; // why the server has no frame (its status message)
    this.ageAtSend = 0;
    this.frameAt = 0;
    this.lastMsgAt = performance.now(); // or when the page opened
    this.open();
    setInterval(() => this.watch(), RETRY_MS);
  }

  open() {
    clearTimeout(this.retry);
    this.openedAt = performance.now();
    const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
    ws.onmessage = (ev) => this.receive(JSON.parse(ev.data));
    ws.onclose = () => { this.retry = setTimeout(() => this.open(), RETRY_MS); };
    this.ws = ws;
  }

  receive(msg) {
    this.lastMsgAt = performance.now();
    this.msgs += 1;
    if (msg.status) {
      this.waiting = msg.problem;
      return;
    }
    this.waiting = null;
    this.frame = msg;
    this.frameAt = this.lastMsgAt;
    this.ageAtSend = Math.max(msg.sent_wall_ms - msg.sampled_wall_ms, 0);
    this.onFrame(msg);
  }

  watch() {
    // Each new socket gets the full time, so a slow handshake is not cut off again and again.
    if (performance.now() - Math.max(this.lastMsgAt, this.openedAt) < DEAD_MS) return;
    // close() on a dead link fires onclose late or never, so do not wait for it.
    this.ws.onmessage = null;
    this.ws.onclose = null;
    this.ws.close();
    this.open();
  }

  // How old the data is and why it cannot be trusted now (null: it can). The age uses no
  // browser wall clock: the frame's age when the server sent it (both stamps come from
  // the server host's clock) plus the time since it arrived here, on this browser's
  // monotonic clock. Clock skew between the white cell's machine and sim-ctl does not
  // matter.
  state() {
    const now = performance.now();
    const f = this.frame;
    const quiet = now - this.lastMsgAt;
    const ageMs = f ? this.ageAtSend + (now - this.frameAt) : null;
    let why = null;
    if (quiet > STALE_MS) why = `no message from cm-viz for ${fmt(quiet / 1000)} s`;
    else if (this.waiting) why = this.waiting;
    else if (f && f.stale) why = f.problem || 'the simulation snapshot has stopped advancing';
    else if (f && ageMs > STALE_MS) why = `the state is ${fmt(ageMs / 1000)} s old`;
    return { ageMs, why, stale: !f || why !== null };
  }

  // Show state() on the page: the greyed page, the age pill, and the NO DATA banner.
  show() {
    const { ageMs, why, stale } = this.state();
    document.body.classList.toggle('stale', stale);
    const pill = $('age');
    pill.textContent = ageMs === null ? 'no frame' : `${fmt(ageMs / 1000, 1)} s old`;
    pill.className = `pill ${stale ? 'dead' : ageMs > 2500 ? 'late' : 'fresh'}`;
    const banner = $('stale');
    banner.hidden = why === null;
    if (why !== null) banner.textContent = `NO DATA: ${why}`;
    return stale;
  }
}
