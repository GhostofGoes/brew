// Browser smoke test for cm-viz (run by test_browser.py):
//   node browser_smoke.cjs <base URL> <URL of a stale frame> <URL without a frame>
//     <URL of a frame without values> <URL of a site without a power system of its own>
//
// Loads each 3D scene and the SVG fallback in headless Chromium and checks that
// WebGL came up, frames render, and the data binding works (the HUD shows the
// frame's simulated time, the side panel has rows, labels follow the scene).
// Prints one JSON line per page; exits non-zero on the first failure. Then
// CM_BROWSER_RESULTS (a directory) gets a picture of every page that was open, what
// each of them wrote to its console, and the error.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');
const { chromium } = require('playwright');

const base = process.argv[2];
const staleBase = process.argv[3];
const waitingBase = process.argv[4];
const blankBase = process.argv[5];
const noPowerBase = process.argv[6];

// For one wait of any kind. Every wait ends as soon as its condition is true.
const TIMEOUT = 60000;
// For all of it. page.evaluate waits for ever on a page that hangs, and test_browser.py
// can only kill this script, which leaves no picture. So it has to end by itself first.
const DEADLINE = Number(process.env.CM_BROWSER_DEADLINE_MS || 540000);
// Without a GPU the browser draws WebGL on the CPU. At the full size and rate that takes
// more than four CPUs, and a click then waits behind the drawing. The page's own options
// make it a tenth of that; the panels and the texts are the same.
const LIGHT = 'dpr=0.5&fps=5';
const consoles = new Map(); // page -> what it wrote

async function openPage(browser) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  page.setDefaultTimeout(TIMEOUT);
  const lines = [];
  consoles.set(page, lines);
  page.on('console', (m) => lines.push(`${m.type()}: ${m.text()}`));
  page.on('pageerror', (e) => lines.push(`page error: ${e.stack || e}`));
  return page;
}

async function keepEvidence(browser, error) {
  const out = process.env.CM_BROWSER_RESULTS;
  if (!out) return;
  fs.mkdirSync(out, { recursive: true });
  const report = [String(error.stack || error)];
  const pages = browser.contexts().flatMap((context) => context.pages());
  for (const [n, page] of pages.entries()) {
    report.push('', `page-${n + 1}.png: ${page.url()}`, ...(consoles.get(page) || []));
    await page.screenshot({ path: path.join(out, `page-${n + 1}.png`) })
      .catch((e) => report.push(`no picture: ${e.message.split('\n')[0]}`));
  }
  fs.writeFileSync(path.join(out, 'failure.txt'), `${report.join('\n')}\n`);
}

// A stale feed greys the page out and shows the NO DATA banner, and the
// layout stays as it was (body.stale must not pick up the banner's styles).
async function checkStale(browser, path) {
  const page = await openPage(browser);
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.goto(`${staleBase}/${path}?scene=cellar&${LIGHT}`);
  await page.waitForFunction(
    () => window.__viz && window.__viz.last && window.__viz.stale === true
      && document.body.classList.contains('stale'),
  );
  const banner = page.locator('#stale');
  assert.ok(await banner.isVisible(), 'the NO DATA banner shows');
  assert.match(await banner.textContent(), /NO DATA: the simulation snapshot has stopped advancing/);
  const bb = await banner.boundingBox();
  assert.ok(bb.width > 200 && bb.width < 900, `banner width ${bb.width}`);
  const body = await page.evaluate(() => {
    const r = document.body.getBoundingClientRect();
    return { w: r.width, pos: getComputedStyle(document.body).position };
  });
  assert.equal(body.w, 1280, 'the body keeps the viewport width');
  assert.notEqual(body.pos, 'fixed');
  if (path === 'svg.html') {
    const w = (await page.locator('#drawing').boundingBox()).width;
    assert.ok(w > 1000, `the 2.5D drawing keeps its width (${w})`);
  } else {
    const c = await page.locator('#scene').boundingBox();
    assert.equal(c.width, 1280, 'the canvas fills the viewport');
    const side = await page.locator('.side').boundingBox();
    assert.ok(side.x > 800, `the side panel stays on the right (${side.x})`);
  }
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ path, stale_layout: 'ok' }));
  await page.close();
}

// No text of the 2.5D drawing covers another or leaves the drawing, and in the one-line
// diagram no conductor crosses a text.
async function checkLayout(browser, url) {
  const page = await openPage(browser);
  for (const scene of ['cellar', 'fermenters', 'power']) {
    await page.goto(`${url}/svg.html?scene=${scene}`);
    await page.waitForFunction(() => window.__viz && window.__viz.last);
    const bad = await page.evaluate((lines) => {
      const svg = document.querySelector('#drawing svg');
      const inner = (el, grow) => { // a text's box without its empty rim, a line's with its stroke
        const b = el.getBBox();
        return { name: el.textContent || 'line', x0: b.x - grow, x1: b.x + b.width + grow, y0: b.y - grow, y1: b.y + b.height + grow };
      };
      const texts = [...svg.querySelectorAll('text')].map((t) => inner(t, -1));
      const others = lines ? [...svg.querySelectorAll('line')].map((l) => inner(l, 2)) : [];
      const { width, height } = svg.viewBox.baseVal;
      const hit = (a, b) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
      return texts.flatMap((a, i) => [
        ...[...texts.slice(i + 1), ...others].filter((b) => hit(a, b)).map((b) => `${a.name} x ${b.name}`),
        ...(a.x0 < 0 || a.x1 > width || a.y0 < 0 || a.y1 > height ? [`${a.name} leaves the drawing`] : []),
      ]);
    }, scene === 'power');
    assert.deepEqual(bad, [], `2.5D ${scene}`);
    const panel = await page.locator('.findings-panel').evaluate((e) => [e.scrollHeight, e.clientHeight]);
    assert.ok(panel[0] <= panel[1], `the findings are in sight (${panel})`);
    if (url === staleBase && scene === 'power') { // every bus is dead there, and only the genset runs
      assert.equal(await page.locator('#drawing line.live').count(), 1);
    }
  }
  await page.close();
}

// Before the first frame the page says why it has nothing to show.
async function checkWaiting(browser, path) {
  const page = await openPage(browser);
  await page.goto(`${waitingBase}/${path}?${LIGHT}`);
  await page.waitForFunction(() => !document.getElementById('stale').hidden);
  assert.equal(await page.locator('#stale').textContent(), 'NO DATA: sim-ctl snapshot unreachable: refused');
  assert.equal(await page.locator('#age').textContent(), 'no frame');
  assert.equal(await page.evaluate(() => window.__viz.last), null);
  await page.close();
}

// A value that the snapshot does not have is unknown: it is neither a fault nor healthy.
async function checkUnknown(browser, path, shown) {
  const page = await openPage(browser);
  for (const scene of ['power', 'cellar']) {
    await page.goto(`${blankBase}/${path}?scene=${scene}&${LIGHT}`);
    await page.waitForFunction(() => window.__viz && window.__viz.last);
    const text = await page.locator(shown).textContent();
    assert.match(text, /–/);
    assert.doesNotMatch(text, /LOST|OPEN|DEAD|stopped|closed|normal|peak ?\$|healthy|silent/i, `${path} ${scene}`);
    const colored = await page.locator('#drawing text[style]').allTextContents(); // red or green
    assert.deepEqual(colored, [], `${path} ${scene}`);
  }
  await page.close();
}

// A site without a power system of its own has no power scene: no button, no key, and
// a link to that scene shows the cellar.
async function checkNoPower(browser, path, shown) {
  const page = await openPage(browser);
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.goto(`${noPowerBase}/${path}?scene=power&${LIGHT}`);
  await page.waitForFunction(() => window.__viz && window.__viz.last);
  const at = () => page.evaluate(() => [window.__viz.scene, new URL(location.href).searchParams.get('scene')]);
  assert.deepEqual(await at(), ['cellar', 'cellar'], path);
  // The pages of all sites are open next to each other, so each names its own.
  assert.match(await page.title(), /^CherryMountain Brewery (3D|2\.5D) view - Colorado Springs$/);
  assert.match(await page.locator('h1').textContent(), / - Colorado Springs$/);
  assert.deepEqual(await page.locator('[data-scene]:visible').allTextContents(), ['Cellar CO₂', 'Fermenters']);
  assert.match(await page.locator(shown).textContent(), /\d ppm|, avg ppm\d/i);
  await page.click('[data-scene="fermenters"]');
  await page.keyboard.press('3');
  assert.deepEqual(await at(), ['fermenters', 'fermenters'], path);
  assert.deepEqual(errors, []);
  await page.close();
}

// Every load after the first takes the files from the browser's own copy (the server
// answers 304), and the 3D page still runs.
async function checkReload(browser) {
  const page = await openPage(browser);
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Network.enable');
  let bytes = 0;
  cdp.on('Network.loadingFinished', (e) => { bytes += e.encodedDataLength; });
  const load = async () => {
    bytes = 0;
    await page.goto(`${base}/index.html?${LIGHT}`);
    await page.waitForFunction(() => window.__viz && window.__viz.last && window.__viz.frames > 3);
    return bytes;
  };
  const [first, second, third] = [await load(), await load(), await load()];
  assert.ok(first > 2e6, `the first load brings three.js (${first} bytes)`);
  assert.ok(second < 2e4 && third < 2e4, `the next ones do not (${second} and ${third} bytes)`);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ first, second, third }));
  await page.close();
}

// A TCP proxy to the server whose open connections can be silenced (nothing passes and
// nothing closes) while new ones work: a tunnel whose far end went away and came back.
async function proxy(target) {
  const links = [];
  const server = net.createServer((near) => {
    const far = net.connect(Number(target.port), target.hostname);
    const link = { silent: false };
    links.push(link);
    for (const [a, b] of [[near, far], [far, near]]) {
      a.on('data', (d) => { if (!link.silent) b.write(d); });
      a.on('close', () => { if (!link.silent) b.destroy(); });
      a.on('error', () => {});
    }
  });
  await new Promise((done) => { server.listen(0, '127.0.0.1', done); });
  return {
    url: `http://127.0.0.1:${server.address().port}`,
    silence: () => links.forEach((l) => { l.silent = true; }),
    close: () => server.close(),
  };
}

async function checkReconnect(browser, path) {
  const link = await proxy(new URL(base));
  const page = await openPage(browser);
  await page.goto(`${link.url}/${path}?${LIGHT}`);
  await page.waitForFunction(() => window.__viz && window.__viz.stale === false);
  link.silence();
  await page.waitForFunction(
    () => window.__viz.stale && /no message from cm-viz for \d+ s/.test(document.getElementById('stale').textContent),
  );
  await page.waitForFunction(() => window.__viz.stale === false);
  await page.close();
  link.close();
}

async function check(browser, path, scene, extra) {
  const page = await openPage(browser);
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto(`${base}/${path}?scene=${scene}&${LIGHT}`);
  // Live, not only loaded: a busy machine can be 5 s late with a message for a moment.
  await page.waitForFunction(() => window.__viz && window.__viz.last && window.__viz.frames > 3 && window.__viz.stale === false);
  const r = await page.evaluate(() => ({
    webgl: window.__viz.webgl, renderer: window.__viz.renderer, frames: window.__viz.frames,
    scene: window.__viz.scene, simTime: window.__viz.last.sim_time,
    shown: document.getElementById('simtime').textContent,
  }));
  assert.equal(r.scene, scene);
  assert.equal(r.shown, r.simTime.replace('T', ' ').slice(0, 19), 'the HUD shows the frame time');
  await extra(page, r);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ path, scene, ...r }));
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  const late = setTimeout(() => {
    const error = new Error(`not done after ${DEADLINE / 1000} s`);
    keepEvidence(browser, error).finally(() => { console.error(error); process.exit(1); });
  }, DEADLINE);
  try {
    for (const scene of ['cellar', 'fermenters', 'power']) {
      await check(browser, 'index.html', scene, async (page, r) => {
        assert.ok(r.webgl >= 1, 'a WebGL context');
        assert.ok(r.renderer.length > 0);
        const rows = await page.locator('#compare tr').count();
        assert.ok(rows >= (scene === 'fermenters' ? 6 : 8), `side panel rows for ${scene}: ${rows}`);
        const title = await page.locator('#side-title').textContent();
        assert.equal(title.startsWith('Plant power'), scene === 'power');
        // The drawing itself, without the panels over it. WebGL keeps a frame only until
        // it is shown, so this looks on every animation frame until it catches one.
        await page.waitForFunction(() => {
          const small = new OffscreenCanvas(128, 72).getContext('2d', { willReadFrequently: true });
          small.drawImage(document.getElementById('scene'), 0, 0, 128, 72);
          return new Set(new Uint32Array(small.getImageData(0, 0, 128, 72).data.buffer)).size > 100;
        });
      });
    }
    // The view toggle redraws from the operator's values.
    await check(browser, 'index.html', 'cellar', async (page) => {
      await page.click('[data-view="operator"]');
      await page.waitForFunction(() => window.__viz.view === 'operator');
      assert.match(await page.locator('#banner').textContent(), /OPERATOR VIEW/);
      const marked = (name) => page.locator(`[${name}="true"]`).textContent();
      assert.deepEqual([await marked('aria-current'), await marked('aria-pressed')], ['Cellar CO₂', 'Operator view']);
      await page.click('[data-scene="fermenters"]');
      assert.match(await page.locator('#compare').textContent(), /\d % \(LT01\)/);
    });
    await check(browser, 'svg.html', 'power', async (page) => {
      assert.ok(await page.locator('#drawing svg').count() === 1);
      assert.match(await page.locator('#drawing').textContent(), /MSB load/);
      assert.ok(await page.locator('[data-scene="power"]').isVisible());
    });
    await checkStale(browser, 'index.html');
    await checkStale(browser, 'svg.html');
    await checkLayout(browser, staleBase);
    await checkLayout(browser, base);
    await Promise.all(['index.html', 'svg.html'].map((path) => checkWaiting(browser, path)));
    await Promise.all([checkUnknown(browser, 'index.html', '#compare'), checkUnknown(browser, 'svg.html', '#drawing')]);
    await Promise.all([checkNoPower(browser, 'index.html', '#compare'), checkNoPower(browser, 'svg.html', '#drawing')]);
    await Promise.all(['index.html', 'svg.html'].map((path) => checkReconnect(browser, path)));
    await checkReload(browser);
    // The browser's own shortcuts leave the view alone, and the scene goes along to the
    // other page.
    await check(browser, 'index.html', 'fermenters', async (page) => {
      await page.keyboard.press('Control+o');
      await page.keyboard.press('Control+3');
      assert.deepEqual(await page.evaluate(() => [window.__viz.view, window.__viz.scene]), ['truth', 'fermenters']);
      await page.keyboard.press('3');
      assert.equal(await page.evaluate(() => window.__viz.scene), 'power');
      await page.click('.fallback');
      await page.waitForFunction(() => window.__viz && window.__viz.renderer === 'svg' && window.__viz.last);
      assert.equal(await page.evaluate(() => window.__viz.scene), 'power');
      await page.click('[data-scene="fermenters"]');
      assert.doesNotMatch(await page.locator('#drawing').textContent(), /-0\.0/);
      await page.click('.fallback');
      await page.waitForFunction(() => window.__viz && window.__viz.webgl && window.__viz.last);
      assert.equal(await page.evaluate(() => window.__viz.scene), 'fermenters');
    });
  } catch (e) {
    await keepEvidence(browser, e);
    throw e;
  } finally {
    clearTimeout(late);
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exit(1); });
