// Scenarios for the batch engine script of the generated scada-fuxa project,
// run against FUXA's script runtime (fuxa_stub.mjs) and a simulator of the
// brewhouse PLC, the cellar, and the panel (brewhouse_sim.mjs), under a clock the
// scenario moves. tests/test_batch_engine.py runs each one:
//
//   node batch_scenarios.mjs --project project.json --list
//   node batch_scenarios.mjs --project project.json <scenario>
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { Clock, Fuxa, ServerDevice, compileScript } from './fuxa_stub.mjs';
import { Plant } from './brewhouse_sim.mjs';

const IDLE = 0, RUNNING = 1, HELD = 2, COMPLETE = 3, ABORTED = 4;
const OPERATOR = { start: 1, hold: 2, restart: 3, abort: 4, reset: 5 };
const WHOLE_BREW = [1, 2, 3, 4, 4, 5, 6, 7, 8, 9, 10];     // MASH_STEP runs once per mash step
const HOUR = 3600;
const STORE_S = 8;               // BatchTiming.store_s: a Start waits this long

/** FUXA, the plant, and the engine on a fake clock. */
class Rig {
  constructor(project, options = {}) {
    this.options = options;
    this.clock = new Clock(Date.UTC(2026, 6, 15, 10, 30, 0));
    this.clock.install();
    this.fuxa = new Fuxa();
    this.plant = new Plant(options);
    const devices = Object.values(project.devices);
    const byName = (name) => devices.find((d) => d.name === name);
    // A PLC is the device that holds one of its tags: its name has the site's
    // prefix in a site's project (fc-plc-brewhouse).
    const byTag = (tag) => devices.find((d) => Object.values(d.tags).some((t) => t.name === tag));
    const plcDev = byTag('BH.BATCH.XS01.STATE');
    const cellarDev = byTag('CEL.FV101.DT01.PV');
    const tagMap = (dev) => new Map(Object.entries(dev.tags).map(([id, t]) => [id, {
      name: t.name, scale: t.scale, format: t.format,
    }]));
    const plcTags = tagMap(plcDev);
    const cellarTags = tagMap(cellarDev);
    this.names = {
      plc: [...plcTags.values()].map((t) => t.name),
      cellar: [...cellarTags.values()].map((t) => t.name),
    };
    this.server = new ServerDevice(Object.values(byName('FUXA Server').tags).map((t) => ({
      id: t.id, name: t.name, type: t.type, init: t.init, restored: t.daq.restored,
    })));
    this.fuxa.add(this.server);
    this.fuxa.add(this.plant.plcDevice(plcTags, plcDev.name));
    this.fuxa.add(this.plant.cellarDevice(cellarTags, cellarDev.name));
    const powerDev = byTag('PWR.DMD.XS08.SERVICE');
    // A site with no power PLC has none of its tags.
    if (powerDev) { this.fuxa.add(this.plant.powerDevice(tagMap(powerDev), powerDev.name)); }
    this.fuxa.install();
    this.script = project.scripts.find((s) => s.name === 'cmBatchEngine');
    this.engine = compileScript(this.script);
    this.up = true;                     // FUXA (the engine's host) is running
    this.restoreAt = null;
    this.logs = [];
    this.realLog = console.log;
    console.log = (...args) => { this.logs.push(args.join(' ')); };
    this.t = 0;
    this.results = [];
  }

  close() {
    console.log = this.realLog;
    this.fuxa.uninstall();
    this.clock.uninstall();
  }

  /** The value of a FUXA Server tag, by name. */
  tag(name) {
    for (const [id, t] of this.server.tags) {
      if (t.name === name) { return this.server.values.get(id); }
    }
    throw new Error(`no tag ${name}`);
  }

  setTag(name, value) {
    for (const [id, t] of this.server.tags) {
      if (t.name === name) { this.server.write(id, value); return; }
    }
    throw new Error(`no tag ${name}`);
  }

  /** The operator presses a button of the Batch view. */
  press(button) { this.setTag('BATCH.CMD', OPERATOR[button]); }

  get status() { return this.tag('BATCH.STATUS'); }

  get state() { return this.tag('BATCH.STATE'); }

  get plc() { return this.plant.plc; }

  alarms() {
    return Object.fromEntries(['TIMEOUT', 'PLC', 'REFUSED', 'NOFV', 'ENGINE']
      .map((k) => [k, this.tag(`BATCH.ALM_${k}`)]));
  }

  /** One second: the plant runs, FUXA polls, the engine runs, the clock moves. */
  async tick() {
    this.plant.step(1);
    this.plant.poll(this.names);
    if (this.up) {
      if (this.restoreAt !== null && this.t >= this.restoreAt) {
        this.server.restore();
        this.restoreAt = null;
      }
      this.results.push(await this.engine());
    }
    this.clock.advance(1);
    this.t += 1;
  }

  async run(seconds) {
    for (let i = 0; i < seconds; i += 1) { await this.tick(); }
  }

  async until(predicate, maxSeconds, what) {
    for (let i = 0; i < maxSeconds; i += 1) {
      if (predicate()) { return i; }
      await this.tick();
    }
    if (predicate()) { return maxSeconds; }
    throw new Error(`timed out after ${maxSeconds} s waiting for ${what}; status: ${this.status}; `
      + `state ${this.state}, PLC ${this.plc.reg.state}, phase ${this.plc.active}`);
  }

  /** FUXA stops (the engine stops running) and starts again `after` seconds later. */
  async restartFuxa({ restore = true, down = 0, restoreAfter = 2 } = {}) {
    this.up = false;
    this.server.stop();
    await this.run(down);
    delete global.__cmBatch;
    this.server.boot();
    this.plant.polls = [];
    this.plant.shownPlc = new Map();
    this.plant.shownCellar.clear();
    this.engine = compileScript(this.script);
    this.restoreAt = restore ? this.t + restoreAfter : null;
    this.up = true;
  }

  phases() { return this.plc.starts.map((s) => s.n); }

  /** Run to `offset` s after the second in which the engine sends the Start of phase `n`
   *  (before it, if negative). */
  async untilStart(n, offset) {
    const sent = STORE_S + offset;       // the engine waits for FUXA's disk first
    await this.until(() => this.tag('BATCH.STEP') === 2 && this.plc.reg.phase === n
      && this.clock.seconds - this.tag('BATCH.T_STEP') >= Math.min(sent, STORE_S), 8 * HOUR, `the Start of phase ${n}`);
    await this.run(Math.max(offset, 0));
  }
}

/** Run a scenario with a rig and close it. */
async function using(project, options, body) {
  const r = new Rig(project, options);
  try {
    await body(r);
  } finally {
    r.close();
  }
}

// ======================================================================= scenarios
export const scenarios = {
  // The unattended path: a request at the panel, ten phases, no one at the screen.
  async full_unattended_sequence(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      // The view names a phase and its start together: the start was the last phase's until
      // the setpoints of the next one had been read back.
      const first = {};
      await r.until(() => {
        const name = r.tag('BATCH.PHASE_NAME');
        if (name && !(name in first)) { first[name] = Date.parse(r.tag('BATCH.PHASE_STARTED')); }
        return r.state === COMPLETE;
      }, 8 * HOUR, 'the batch to complete');
      const starts = Object.values(first);
      assert.ok(starts.length > 8 && starts.every((t, i) => i === 0 || t > starts[i - 1]), JSON.stringify(first));
      assert.deepEqual(r.phases(), WHOLE_BREW);
      const s = r.plc.starts;
      // the recipe's parameters reach the PLC: grain kg, strike liters, mash minutes, boil, whirlpool
      assert.deepEqual(s.map((x) => x.param), [503, 0, 1310, 60, 10, 0, 0, 60, 20, 0, 0]);
      // strike water (167.4 degF by Palmer, set as 167) until the mash is in, then the
      // sparge temperature; the mash steps
      assert.deepEqual(s.map((x) => x.hlt), [1670, 1670, 1670, 1680, 1680, 1680, 1680, 1680, 1680, 1680, 1680]);
      assert.deepEqual(s.map((x) => x.mlt), [1520, 1520, 1520, 1520, 1680, 1680, 1680, 1680, 1680, 1680, 1680]);
      assert.ok(s.every((x) => x.ko === 640 && x.batch === 1));
      // every Start was followed by a Reset, in order, and nothing else was sent
      assert.deepEqual(r.plc.commands, WHOLE_BREW.flatMap(() => [1, 5]));
      assert.equal(r.tag('BATCH.COMPLETED'), 1);
      assert.equal(r.tag('BATCH.QUEUE'), 0);
      assert.equal(r.tag('BATCH.ID'), 'FOP-0001');
      assert.equal(r.plc.reg.state, 0);
      assert.deepEqual(r.alarms(), { TIMEOUT: 0, PLC: 0, REFUSED: 0, NOFV: 0, ENGINE: 0 });
      // the request was accepted and the plant knows: counter, echo, nothing pending
      assert.equal(r.tag('BATCH.REQUESTS_HANDLED'), 1);
      assert.equal(r.plc.reg.accepted, 1);
      assert.equal(r.plant.pending, 0);
      // the fermenter the engine reserved is the one the wort went to
      assert.equal(r.tag('BATCH.FV'), 1);
      assert.equal(r.plc.knockoutFv, 1);
      assert.equal(r.plant.cellar.fv[0].extract, 16.1);
      // its inlet was selected once, and the selection cleared once
      assert.deepEqual(r.plant.cellar.selections, [1, 0]);
      assert.match(r.status, /complete/i);
    });
  },

  // A double-brew day: two brews, one fermenter, then the next brew picks another.
  async double_brew_fills_one_fermenter(project) {
    await using(project, {}, async (r) => {
      r.plant.cellar.fv[1].extract = 0.0;              // FV-102 is empty too
      r.plant.request(2);
      await r.until(() => r.tag('BATCH.COMPLETED') === 2, 16 * HOUR, 'two brews');
      assert.deepEqual(r.phases(), [...WHOLE_BREW, ...WHOLE_BREW]);
      assert.equal(r.tag('BATCH.FV'), 1);
      assert.equal(r.tag('BATCH.FV_BREWS'), 2);
      assert.equal(r.plant.cellar.fv[1].extract, 0.0);
      r.plant.request(1);                              // FV-101 holds two brews now
      await r.until(() => r.tag('BATCH.COMPLETED') === 3, 10 * HOUR, 'a third brew');
      assert.equal(r.tag('BATCH.FV'), 2);
      assert.equal(r.tag('BATCH.FV_BREWS'), 1);
      assert.equal(r.plant.cellar.fv[1].extract, 16.1);
      assert.equal(r.tag('BATCH.NUMBER'), 3);
    });
  },

  // The operator's Start on the Batch view runs a brew with no panel request.
  async operator_start_runs_a_brew(project) {
    await using(project, {}, async (r) => {
      await r.run(20);                                 // FUXA's restore window passes
      assert.equal(r.state, IDLE);
      r.press('start');
      await r.until(() => r.state === RUNNING, 60, 'the batch to start');
      assert.equal(r.tag('BATCH.CMD'), 0, 'the command is consumed');
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      assert.deepEqual(r.phases(), WHOLE_BREW);
      assert.equal(r.tag('BATCH.REQUESTS_HANDLED'), 0);
    });
  },

  // Hold stops the phase (every output off), Restart runs it again, and the time
  // in between is not counted against the phase.
  async hold_and_restart(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 4 && r.plc.reg.state === 1, 4 * HOUR, 'the first mash step');
      await r.run(120);
      r.press('hold');
      await r.until(() => r.tag('BATCH.STATE_TEXT') === 'Held' && r.plc.reg.state === 3, 60, 'the phase to be held');
      assert.equal(r.tag('BATCH.REASON'), 1);
      assert.match(r.status, /held/i);
      const before = r.plc.starts.length;
      await r.run(3 * HOUR);                           // far past the phase's own timeout
      assert.equal(r.state, HELD, 'a held batch waits for the operator');
      assert.equal(r.alarms().TIMEOUT, 0);
      assert.equal(r.plc.reg.state, 3);
      assert.equal(r.plc.starts.length, before);
      r.press('restart');
      await r.until(() => r.plc.reg.state === 1 && r.state === RUNNING, 60, 'the phase to run again');
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      assert.deepEqual(r.phases(), WHOLE_BREW);        // the held phase was not started a second time
      assert.deepEqual(r.plc.commands.filter((c) => c === 2 || c === 3), [2, 3]);
    });
  },

  // A hold requested between phases is taken there, and Restart carries on.
  async hold_between_phases(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 1, 600, 'milling');
      r.press('hold');
      await r.until(() => r.tag('BATCH.STATE_TEXT') === 'Held' && r.plc.reg.state === 3, 120, 'the PLC phase to be held');
      r.press('restart');
      await r.until(() => r.state === RUNNING, 60, 'the restart');
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      assert.deepEqual(r.phases(), WHOLE_BREW);
    });
  },

  // A Hold pressed while a phase is about to start is taken before the Start is sent.
  async hold_before_the_start_command(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.tag('BATCH.STEP') === 2, 60, 'the START step');
      r.press('hold');
      await r.run(30);
      assert.equal(r.state, HELD);
      assert.deepEqual(r.plc.commands, [], 'no Start reached the PLC');
      r.press('restart');
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      assert.deepEqual(r.phases(), WHOLE_BREW);
    });
  },

  // A Hold pressed while the batch restarts is taken as soon as the phase runs.
  async hold_while_restarting(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.state === RUNNING && r.plc.reg.state === 1, 600, 'milling');
      await r.run(20);
      r.press('hold');
      await r.until(() => r.tag('BATCH.STATE_TEXT') === 'Held', 60, 'the hold');
      r.press('restart');
      await r.run(1);
      assert.equal(r.tag('BATCH.STATE_TEXT'), 'Restarting');
      r.press('hold');
      await r.run(30);
      assert.equal(r.tag('BATCH.STATE_TEXT'), 'Held');
      assert.equal(r.tag('BATCH.REASON'), 1);
      assert.equal(r.plc.reg.state, 3, 'the PLC phase is held again');
      r.press('restart');
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      assert.deepEqual(r.phases(), WHOLE_BREW);
    });
  },

  // Abort: the PLC phase is aborted and reset, the queue is dropped, and the engine
  // refuses another batch until the operator resets.
  async abort_then_reset(project) {
    await using(project, {}, async (r) => {
      r.plant.request(2);
      await r.until(() => r.plc.active === 5 && r.plc.reg.state === 1, 6 * HOUR, 'the vorlauf');
      assert.equal(r.tag('BATCH.QUEUE'), 1);
      r.press('abort');
      await r.until(() => r.state === ABORTED, 120, 'the abort');
      assert.equal(r.plc.reg.state, 0, 'the PLC phase is reset after the abort');
      assert.deepEqual(r.plc.commands.slice(-2), [4, 5]);
      assert.equal(r.tag('BATCH.QUEUE'), 0);
      assert.match(r.status, /aborted/i);
      const phases = r.phases().length;
      r.plant.request(1);
      await r.run(120);
      assert.equal(r.state, ABORTED);
      assert.equal(r.phases().length, phases, 'no start while the abort is not reset');
      assert.equal(r.tag('BATCH.REASON'), 13);
      r.press('reset');
      await r.run(3);
      assert.equal(r.tag('BATCH.QUEUE'), 0, 'a reset drops the queue');
      r.press('start');
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'a new batch to complete');
      assert.equal(r.tag('BATCH.NUMBER'), 2);
    });
  },

  // Abort in the seconds around a Start: FUXA still shows the PLC as Idle although it
  // runs the phase. Aborted must mean that the PLC is Idle.
  async abort_right_after_a_start(project) {
    for (const readLag of [1, 2, 4]) {
      for (let wait = 0; wait <= readLag + 2; wait += 1) {
        await using(project, { readLag }, async (r) => {
          const at = `Abort ${wait} s after the Start, read lag ${readLag} s`;
          r.plant.request(1);
          await r.until(() => r.plant.log.some(([tag]) => tag === 'BH.BATCH.XC01.CMD'), 120, 'the Start');
          await r.run(wait);
          r.press('abort');
          await r.until(() => r.state === ABORTED, 60, `the abort (${at})`);
          assert.equal(r.plc.reg.state, 0, at);
          await r.run(120);
          assert.equal(r.plc.reg.state, 0, `${at}: nothing runs afterwards`);
          assert.deepEqual(r.plc.commands, [1, 4, 5], at);
          assert.equal(r.alarms().PLC, 0, at);
        });
      }
    }
  },

  // The operator holds or aborts a phase that has just started, and FUXA stops before it
  // has that on its disk: it comes back to the step that sends the Start, beside a PLC
  // that is Held or Aborted. One Restart carries on, and an abort ends Aborted.
  async fuxa_stop_after_a_hold_or_abort_at_a_start(project) {
    for (const button of ['hold', 'abort']) {
      await using(project, {}, async (r) => {
        r.plant.request(1);
        await r.until(() => r.tag('BATCH.STEP') === 3, 600, 'the RUN step');
        r.press(button);
        await r.run(3);
        await r.restartFuxa({ restore: true, down: 20 });
        await r.run(60);
        if (button === 'abort') {
          assert.equal(r.state, ABORTED);
          assert.equal(r.plc.reg.state, 0);
          return;
        }
        assert.equal(r.state, HELD);
        assert.equal(r.tag('BATCH.REASON'), 4);
        r.press('restart');
        await r.until(() => r.state === RUNNING && r.plc.reg.state === 1, 60, 'the first Restart to carry on');
        await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
        assert.deepEqual(r.phases(), WHOLE_BREW, 'the held phase was not started a second time');
      });
    }
  },

  // Another client holds, or aborts, the phase before FUXA has seen it run. The hold ends
  // with one Restart, and the abort leaves no batch and no phase behind.
  async another_client_stops_a_phase_at_its_start(project) {
    for (const code of [2, 4]) {
      await using(project, {}, async (r) => {
        r.plant.otherClient = (plc) => { if (plc.reg.state === 1) { plc.reg.cmd = code; } };
        r.plant.request(1);
        await r.run(80);
        r.plant.otherClient = null;
        if (code === 4) {
          assert.equal(r.state, ABORTED);
          assert.equal(r.tag('BATCH.REASON'), 5);
          assert.equal(r.plc.reg.state, 0);
          return;
        }
        assert.equal(r.state, HELD);
        assert.equal(r.tag('BATCH.REASON'), 4, 'the status names the hold at the PLC');
        r.press('restart');
        await r.until(() => r.state === RUNNING && r.plc.reg.state === 1, 60, 'the first Restart to carry on');
        await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
        assert.deepEqual(r.phases(), WHOLE_BREW);
      });
    }
  },

  // The PLC does not take the Abort for a while (the writes are refused): the batch
  // stays Aborting with the alarm, and ends Aborted only when the PLC is Idle.
  async abort_waits_until_the_plc_takes_it(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 7 && r.plc.reg.state === 1, 8 * HOUR, 'the boil');
      r.plant.plcWritable.delete('BH.BATCH.XC01.CMD');
      r.press('abort');
      await r.run(45);
      assert.equal(r.plc.reg.state, 1);
      assert.equal(r.tag('BATCH.STATE_TEXT'), 'Aborting');
      assert.equal(r.alarms().PLC, 1);
      r.plant.plcWritable.add('BH.BATCH.XC01.CMD');
      await r.until(() => r.state === ABORTED, 60, 'the abort');
      assert.equal(r.plc.reg.state, 0);
      assert.deepEqual(r.plc.commands.slice(-2), [4, 5]);
      r.press('reset');
      await r.run(3);
      assert.equal(r.state, IDLE);
      assert.equal(r.alarms().PLC, 0);
    });
  },

  // An Abort pressed while the PLC link is down is not lost, and does not turn into a
  // hold that a Restart would carry on from: it is done when the link is back.
  async abort_during_a_link_outage(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 7 && r.plc.reg.state === 1, 8 * HOUR, 'the boil');
      r.plant.plcLinkUp = false;
      await r.run(5);
      r.press('abort');
      await r.run(120);
      assert.equal(r.tag('BATCH.STATE_TEXT'), 'Aborting');
      assert.equal(r.alarms().PLC, 1);
      assert.match(r.status, /no PLC link/);
      r.plant.plcLinkUp = true;
      await r.until(() => r.state === ABORTED, 60, 'the abort');
      assert.equal(r.plc.reg.state, 0);
      // the same for a batch the outage has already held
      r.press('reset');
      await r.run(5);
      r.press('start');
      await r.until(() => r.plc.active === 2 && r.plc.reg.state === 1, HOUR, 'the HLT heating');
      r.plant.plcLinkUp = false;
      await r.run(90);
      assert.equal(r.state, HELD);
      r.press('abort');
      await r.run(30);
      assert.equal(r.tag('BATCH.STATE_TEXT'), 'Aborting');
      r.plant.plcLinkUp = true;
      await r.until(() => r.state === ABORTED, 60, 'the second abort');
      assert.equal(r.plc.reg.state, 0);
    });
  },

  // A phase started at the PLC by hand, with no batch: the status says so, and Abort
  // stops it without calling the last batch aborted.
  async abort_stops_a_phase_outside_a_batch(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      await r.run(10);
      r.plc.reg.phase = 2;
      r.plc.reg.cmd = 1;                               // someone starts HLT_HEAT on Brewhouse points
      await r.run(10);
      assert.equal(r.plc.reg.state, 1);
      assert.match(r.status, /outside a batch/);
      r.press('reset');
      await r.run(10);
      assert.match(r.status, /^Idle.*outside a batch/, 'a Reset does not hide it');
      r.press('start');
      await r.run(10);
      assert.equal(r.tag('BATCH.REASON'), 11, 'a start is refused while it runs');
      r.press('reset');
      await r.run(10);
      assert.equal(r.plc.reg.state, 1, 'and a Reset does not stop it');
      r.press('abort');
      await r.until(() => r.plc.reg.state === 0, 60, 'the abort');
      await r.run(10);
      assert.equal(r.state, IDLE);
      assert.equal(r.status, 'Idle');
      assert.equal(r.tag('BATCH.COMPLETED'), 1);
      r.press('start');
      await r.until(() => r.state === RUNNING && r.plc.active === 1, 60, 'the next brew');
    });
  },

  // A phase that never completes: an alarm and a held batch, not a silent stall.
  async phase_timeout_raises_the_alarm(project) {
    await using(project, {}, async (r) => {
      r.plc.hang.add(4);
      r.plant.request(1);
      await r.until(() => r.tag('BATCH.STATE_TEXT') === 'Held' && r.plc.reg.state === 3, 6 * HOUR, 'the timeout');
      assert.equal(r.plc.active, 4);
      assert.equal(r.alarms().TIMEOUT, 1);
      assert.equal(r.tag('BATCH.REASON'), 2);
      assert.equal(r.tag('BATCH.STATE_TEXT'), 'Held', 'the PLC phase is held (outputs off)');
      assert.match(r.status, /timed out/i);
      const started = r.tag('BATCH.T_BATCH');
      assert.ok(r.clock.seconds - started > 3600 + 60 * 60, 'only after the phase timeout');
      await r.run(HOUR);
      assert.equal(r.state, HELD, 'it stays held');
      // the operator fixes the cause and restarts: the alarm clears and the batch finishes
      r.plc.hang.delete(4);
      r.press('restart');
      await r.until(() => r.state === RUNNING, 60, 'the restart');
      assert.equal(r.alarms().TIMEOUT, 0);
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
    });
  },

  // A project that is POSTed into a running FUXA keeps the Node process, and with it the
  // state object of the engine before it. That one may lack a member of this engine: every
  // tick of a running phase then failed, and the phase had no time limit.
  async a_newer_engine_does_not_use_the_old_ones_state(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.tag('BATCH.PHASE_NAME') === 'BOIL', 8 * HOUR, 'the boil');
      await r.run(60);
      delete global.__cmBatch.v;
      delete global.__cmBatch.logged;
      delete global.__cmBatch.ids.service;
      await r.run(600);
      assert.equal(r.tag('BATCH.ALM_ENGINE'), 0);
      assert.equal(global.__cmBatch.errors, 0);
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      assert.equal(r.tag('BATCH.ALM_ENGINE'), 0);
      assert.deepEqual(r.phases(), WHOLE_BREW);
    });
  },

  // An outage in the boil: neither it nor the load shed after it counts against the phase,
  // but a phase that hangs with the power on still times out.
  async an_outage_does_not_count_against_the_phase(project) {
    await using(project, {}, async (r) => {
      const { power } = r.plant;
      r.plc.hang.add(7);
      r.plant.request(1);
      await r.untilStart(7, 240);                      // 4 minutes into the boil
      power['PWR.DMD.XS08.SERVICE'] = false;
      await r.run(1.5 * HOUR);
      power['PWR.DMD.XS08.SERVICE'] = true;
      power['PWR.DMD.XS02.SHED'] = true;               // plc-power holds the boiler's feeder open
      await r.run(3 * 60);
      power['PWR.DMD.XS02.SHED'] = false;
      await r.run(6900);
      assert.equal(r.state, RUNNING);
      assert.equal(r.alarms().TIMEOUT, 0);
      await r.until(() => r.tag('BATCH.STATE_TEXT') === 'Held', 120, 'the timeout of the boil, 2 h with the power on');
      assert.equal(r.tag('BATCH.REASON'), 2);
      assert.equal(r.alarms().TIMEOUT, 1);
    });
  },

  // The limit of a phase moves by the length of the outage: 5 minutes without power give the
  // phase 5 minutes more, and not its limit once more.
  async an_outage_moves_the_limit_by_its_length(project) {
    const limits = [];
    for (const outage of [0, 5 * 60, 20 * 60]) {
      await using(project, {}, async (r) => {
        r.plc.hang.add(7);
        r.plant.request(1);
        await r.untilStart(7, 600);
        const start = r.tag('BATCH.T_PHASE');
        r.plant.power['PWR.DMD.XS08.SERVICE'] = false;
        await r.run(outage);
        r.plant.power['PWR.DMD.XS08.SERVICE'] = true;
        await r.until(() => r.state === HELD, 4 * HOUR, 'the timeout');
        assert.equal(r.tag('BATCH.REASON'), 2);
        limits.push(r.clock.seconds - start);
        assert.ok(Math.abs(r.tag('BATCH.DARK_S') - outage) <= 1);
      });
    }
    const [plain, ...others] = limits;
    assert.ok(Math.abs(others[0] - plain - 5 * 60) <= 2, `5 min: ${others[0] - plain} s more`);
    assert.ok(Math.abs(others[1] - plain - 20 * 60) <= 2, `20 min: ${others[1] - plain} s more`);
  },

  // Many short outages in one phase, or a long one: the time without power is added up over
  // the phase, and at 2 h (dark_max_s) it holds the batch with an alarm that says why. That
  // is also the end of a signal that somebody holds at "no power".
  async a_phase_without_power_for_hours_is_held(project) {
    await using(project, {}, async (r) => {
      const { power } = r.plant;
      r.plc.hang.add(7);
      r.plant.request(1);
      await r.untilStart(7, 60);
      let t = 0;
      for (; r.state === RUNNING && t < 4 * HOUR; t += 1) {
        power['PWR.DMD.XS08.SERVICE'] = t % 660 >= 600;   // 10 minutes without in every 11
        await r.run(1);
      }
      assert.ok(Math.abs(t - (2 * HOUR + 12 * 60)) <= 15, `held after ${t} s`);
      await r.run(10);
      assert.equal(r.tag('BATCH.REASON'), 8);
      assert.equal(r.alarms().TIMEOUT, 1);
      assert.match(r.status, /without power for too long/);
      assert.equal(r.plc.reg.state, 3, 'the PLC phase is held (outputs off)');
      // the operator restarts it in an outage: a new clock, and the same limit
      power['PWR.DMD.XS08.SERVICE'] = false;
      r.press('restart');
      await r.until(() => r.state === RUNNING, 60, 'the restart');
      assert.equal(r.alarms().TIMEOUT, 0);
      await r.run(2 * HOUR - 60);
      assert.equal(r.state, RUNNING);
      await r.until(() => r.state === HELD, 120, 'the limit of the time without power');
      assert.equal(r.tag('BATCH.REASON'), 8);
    });
  },

  // A short phase used to be held as "timed out" in an outage of 40 minutes, because the
  // time without power counted only up to the phase's own limit.
  async a_short_phase_waits_for_the_power(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.untilStart(8, 300);                      // the whirlpool: 20 of its 35 minutes' limit
      r.plc.hang.add(8);                               // nothing turns without power
      r.plant.power['PWR.DMD.XS08.SERVICE'] = false;
      await r.run(1.5 * HOUR);
      assert.equal(r.state, RUNNING);
      assert.match(r.status, /90 of them without power/);
      r.plant.power['PWR.DMD.XS08.SERVICE'] = true;
      r.plc.hang.delete(8);
      await r.until(() => r.state === COMPLETE, 3 * HOUR, 'the batch to complete');
      assert.equal(r.tag('BATCH.ALM_TIMEOUT'), 0);
      assert.equal(r.tag('BATCH.DARK_S'), 0, 'the next phase starts with no time on its account');
    });
  },

  // FUXA stops and starts in the outage, and once more after it: the time without power is
  // in tags, with the time FUXA was away. `global` had it, so the phase timed out early.
  async a_fuxa_restart_keeps_the_time_without_power(project) {
    await using(project, {}, async (r) => {
      const { power } = r.plant;
      r.plc.hang.add(7);
      r.plant.request(1);
      await r.untilStart(7, 600);
      const start = r.tag('BATCH.T_PHASE');
      power['PWR.DMD.XS08.SERVICE'] = false;
      await r.run(900);
      await r.restartFuxa({ down: 240 });
      await r.run(660);                                // 30 min without power
      assert.ok(Math.abs(r.tag('BATCH.DARK_S') - 1800) <= 6, `${r.tag('BATCH.DARK_S')} s`);
      power['PWR.DMD.XS08.SERVICE'] = true;
      await r.run(300);
      await r.restartFuxa({ down: 60 });
      await r.run(60);
      assert.ok(Math.abs(r.tag('BATCH.DARK_S') - 1800) <= 6, `${r.tag('BATCH.DARK_S')} s`);
      await r.until(() => r.state === HELD, 4 * HOUR, 'the timeout');
      assert.equal(r.tag('BATCH.REASON'), 2);
      const boil = 2 * HOUR;                           // PhaseSpec: 60 min and the 60 of the boil
      assert.ok(Math.abs(r.clock.seconds - start - boil - 1800) <= 10, `${r.clock.seconds - start} s`);
    });
  },

  // The brewhouse PLC's link is down for longer than the outage, and the operator restarts the
  // batch when it is back. The PLC's phase has run on, so its clock has too: only the outage
  // counts, also when it began and ended while nobody could see the PLC.
  async the_time_without_power_counts_without_the_plc_link(project) {
    const limits = [];
    for (const [before, dark] of [[10, 90], [-10, 1800]]) {       // the outage, s before the link is lost
      await using(project, {}, async (r) => {
        const { power } = r.plant;
        r.plc.hang.add(7);
        r.plant.request(1);
        await r.untilStart(7, 600);
        const start = r.tag('BATCH.T_PHASE');
        const outage = () => { power['PWR.DMD.XS08.SERVICE'] = false; };
        const cut = () => { r.plant.plcLinkUp = false; };
        (before > 0 ? outage : cut)();
        await r.run(Math.abs(before));
        (before > 0 ? cut : outage)();
        await r.run(before > 0 ? dark - before : dark);
        power['PWR.DMD.XS08.SERVICE'] = true;
        await r.run(2400);
        assert.equal(r.state, HELD);
        assert.equal(r.tag('BATCH.REASON'), 7);
        r.plant.plcLinkUp = true;
        await r.run(10);
        r.press('restart');
        await r.until(() => r.state === RUNNING, 60, 'the restart');
        assert.ok(Math.abs(r.tag('BATCH.DARK_S') - dark) <= 2, `${r.tag('BATCH.DARK_S')} s without power`);
        await r.until(() => r.state === HELD, 4 * HOUR, 'the timeout');
        assert.equal(r.tag('BATCH.REASON'), 2);
        limits.push(r.clock.seconds - start - dark);
      });
    }
    const boil = 2 * HOUR;                             // PhaseSpec: 60 min and the 60 of the boil
    assert.ok(limits.every((s) => Math.abs(s - boil) <= 10), `${limits} s`);
  },

  // plc-power does not answer: the power is what it last said, in an outage and out of one.
  async no_reading_of_the_power_changes_nothing(project) {
    await using(project, {}, async (r) => {
      const { power } = r.plant;
      const readings = Object.keys(power);
      r.plc.hang.add(7);
      r.plant.request(1);
      await r.untilStart(7, 600);
      const lost = () => { for (const name of readings) { power[name] = null; } };
      lost();
      await r.run(600);
      assert.equal(r.tag('BATCH.DARK_S'), 0);
      power['PWR.DMD.XS08.SERVICE'] = false;
      power['PWR.DMD.XS02.SHED'] = true;
      await r.run(300);
      lost();
      await r.run(600);
      assert.ok(Math.abs(r.tag('BATCH.DARK_S') - 900) <= 1);
      power['PWR.DMD.XS08.SERVICE'] = true;
      power['PWR.DMD.XS02.SHED'] = false;
      await r.run(600);
      assert.ok(Math.abs(r.tag('BATCH.DARK_S') - 900) <= 1);
    });
  },

  // A timeout the operator answers with Abort.
  async phase_timeout_then_abort(project) {
    await using(project, {}, async (r) => {
      r.plc.hang.add(2);
      r.plant.request(1);
      await r.until(() => r.state === HELD, 4 * HOUR, 'the timeout');
      assert.equal(r.alarms().TIMEOUT, 1);
      r.press('abort');
      await r.until(() => r.state === ABORTED, 120, 'the abort');
      assert.equal(r.alarms().TIMEOUT, 0, 'the abort answers the alarm');
      assert.equal(r.plc.reg.state, 0);
    });
  },

  // No fermenter that is ready for wort: it waits in the kettle, then goes.
  async no_fermenter_waits_then_proceeds(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.state === RUNNING, 60, 'the start');
      r.plant.cellar.fv[0].extract = 5.0;              // FV-101 is lost after the start: all hold beer
      await r.until(() => r.tag('BATCH.WAITING') === 1, 6 * HOUR, 'the wait for a fermenter');
      assert.deepEqual(r.phases(), WHOLE_BREW.slice(0, 9));   // up to WHIRLPOOL
      assert.equal(r.tag('BATCH.REASON'), 10);
      assert.match(r.status, /fermenter/i);
      assert.equal(r.alarms().NOFV, 0, 'not yet');
      await r.run(11 * 60);
      assert.equal(r.alarms().NOFV, 1, 'the alarm after ten minutes');
      assert.equal(r.state, RUNNING);
      assert.equal(r.plc.starts.filter((x) => x.n === 9).length, 0, 'no knockout without a fermenter');
      // FV-101 is emptied and somebody goes in: an empty fermenter, and not a free one
      r.plant.cellar.fv[0].extract = 0.0;
      r.plant.cellar.entry(1, true);
      await r.run(60);
      assert.equal(r.tag('BATCH.WAITING'), 1, 'a fermenter in entry is not reserved');
      r.plant.cellar.entry(1, false);
      r.plant.cellar.fv[0].clean = false;
      await r.run(60);
      assert.equal(r.tag('BATCH.WAITING'), 1, 'nor one that was not cleaned');
      r.plant.cellar.fv[0].clean = true;
      r.plant.cellar.fv[0].washing = true;
      await r.run(60);
      assert.equal(r.tag('BATCH.WAITING'), 1, 'nor one with the CIP line on it');
      assert.deepEqual(r.plant.cellar.selections, [], 'and no inlet is selected');
      // FV-103 is emptied: the knockout goes there
      r.plant.cellar.fv[2].extract = 0.0;
      await r.until(() => r.tag('BATCH.WAITING') === 0 && r.plc.active === 9, 120, 'the knockout');
      assert.equal(r.tag('BATCH.FV'), 3);
      assert.equal(r.alarms().NOFV, 0);
      await r.until(() => r.state === COMPLETE, 2 * HOUR, 'the batch to complete');
      assert.equal(r.plant.cellar.fv[2].extract, 16.1);
    });
  },

  // The fermenter that has the first brew of the day is the one for the second, but the
  // engine does not reserve it with a person in it.
  async the_fermenter_of_the_day_in_entry_takes_no_second_brew(project) {
    await using(project, {}, async (r) => {
      r.plant.request(2);
      await r.until(() => r.tag('BATCH.COMPLETED') === 1, 9 * HOUR, 'the first brew');
      assert.equal(r.tag('BATCH.FV'), 1);
      r.plant.cellar.entry(1, true);
      r.plant.cellar.fv[2].extract = 0.0;
      await r.until(() => r.tag('BATCH.COMPLETED') === 2, 9 * HOUR, 'the second brew');
      assert.equal(r.tag('BATCH.FV'), 3);
    });
  },

  // The knockout starts only once the inlet is open: a valve that does not open, or that
  // plc-cellar holds shut, keeps the wort in the kettle, and the operator is told.
  async an_inlet_that_stays_shut_holds_the_knockout(project) {
    await using(project, {}, async (r) => {
      r.plant.cellar.stuck = true;
      r.plant.request(1);
      await r.until(() => r.tag('BATCH.REASON') === 18, 9 * HOUR, 'the wait for the inlet');
      assert.equal(r.plant.cellar.sel, 1);
      assert.equal(r.tag('BATCH.FV_NAME'), 'FV-101, inlet shut');
      assert.match(r.status, /inlet .* not open/);
      assert.equal(r.alarms().NOFV, 0, 'not yet');
      await r.run(11 * 60);
      assert.equal(r.alarms().NOFV, 1);
      assert.equal(r.plc.starts.filter((x) => x.n === 9).length, 0, 'no pump against a closed line');
      r.plant.cellar.stuck = false;
      await r.until(() => r.plc.active === 9, 60, 'the knockout');
      assert.equal(r.alarms().NOFV, 0);
      await r.until(() => r.state === COMPLETE, 2 * HOUR, 'the batch to complete');
      assert.equal(r.plant.cellar.sel, 0);
    });
  },

  // plc-cellar restarts in the middle of a knockout, with FUXA up and just after a restart
  // of FUXA: it has no selection then, and its inlets are shut until the engine writes one.
  async a_cellar_plc_that_restarts_gets_its_selection_again(project) {
    for (const fuxaToo of [false, true]) {
      await using(project, {}, async (r) => {
        r.plant.request(1);
        await r.until(() => r.plc.active === 9 && r.plc.elapsed > 300000, 9 * HOUR, 'a knockout');
        if (fuxaToo) { await r.restartFuxa({ down: 5 }); }
        r.plant.cellar.linkUp = false;
        r.plant.cellar.sel = 0;
        await r.run(60);
        assert.equal(r.plant.cellar.open, 0);
        assert.equal(r.tag('BATCH.REASON'), 18, 'the view says that the wort waits');
        const stood = r.plc.elapsed;
        r.plant.cellar.linkUp = true;
        await r.run(5);
        assert.equal(r.plant.cellar.open, 1);
        assert.equal(r.tag('BATCH.REASON'), 0);
        assert.ok(r.plc.elapsed - stood < 6000, 'the brew went on from where it stood');
        await r.until(() => r.state === COMPLETE, 2 * HOUR, 'the batch to complete');
        assert.equal(r.tag('BATCH.FV'), 1);
        assert.equal(r.plant.cellar.sel, 0);
        assert.deepEqual(r.phases(), WHOLE_BREW);
      });
    }
  },

  // The selection is the engine's while it knocks out. Somebody else's lasts a second,
  // unless the engine's fermenter was lost: then the operator sends the rest elsewhere.
  async the_operator_moves_a_knockout_only_when_its_fermenter_is_lost(project) {
    await using(project, {}, async (r) => {
      r.plant.cellar.empty(3);
      r.plant.request(1);
      await r.until(() => r.plc.active === 9 && r.plc.elapsed > 300000, 9 * HOUR, 'a knockout');
      r.plant.cellar.sel = 2;                          // FV-102 ferments: it may take wort too
      await r.run(3);
      assert.equal(r.plant.cellar.sel, 1);
      r.plant.cellar.entry(1, true);                   // somebody is in FV-101
      await r.run(60);
      assert.equal(r.tag('BATCH.REASON'), 18);
      assert.equal(r.tag('BATCH.FV'), 1);
      r.plant.cellar.sel = 4;                          // resting beer: it may not take wort
      await r.run(3);
      assert.equal(r.plant.cellar.sel, 1);
      r.plant.cellar.sel = 2;                          // still ready, but full: no room for it
      await r.run(3);
      assert.equal(r.plant.cellar.sel, 1);
      assert.equal(r.tag('BATCH.FV'), 1);
      r.plant.cellar.sel = 3;
      await r.run(3);
      assert.equal(r.tag('BATCH.FV'), 3);
      assert.equal(r.plant.cellar.open, 3);
      await r.until(() => r.state === COMPLETE, 2 * HOUR, 'the batch to complete');
      assert.equal(r.tag('BATCH.FV'), 3);
      assert.equal(r.tag('BATCH.FV_BREWS'), 1);
      assert.equal(r.plant.cellar.sel, 0);
    });
  },

  // The pump runs on for a second after its phase is complete. With its inlet shut by
  // then, the wort in the line went to the drain at the end of every brew.
  async the_inlet_shuts_only_when_the_knockout_pump_has_stopped(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 9 && r.plc.reg.state === 5, 9 * HOUR, 'the end of a knockout');
      assert.equal(r.plant.cellar.sel, 1);
      await r.run(3);
      assert.equal(r.plc.reg.state, 5, 'the engine has not reset the phase yet');
      assert.equal(r.plant.cellar.sel, 1);
      await r.until(() => r.plc.reg.state === 0, 60, 'the reset');
      await r.run(5);
      assert.equal(r.plant.cellar.sel, 0);
      assert.equal(r.plant.cellar.open, 0);
    });
  },

  // plc-brewhouse restarts in the middle of a knockout and loses the phase. The operator's
  // Restart runs it again, into the vessel that has the first part of this brew: it is not
  // empty any more, and with every other one full the rest waited in the kettle for good.
  async a_knockout_that_starts_over_goes_on_in_its_fermenter(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 9 && r.plc.elapsed > 300000, 9 * HOUR, 'a knockout');
      assert.equal(r.plant.cellar.fv[0].extract, 16.1);
      r.plc.power();
      await r.until(() => r.state === HELD, 60, 'the lost phase');
      assert.equal(r.tag('BATCH.REASON'), 6);
      r.press('restart');
      await r.until(() => r.plc.active === 9, 120, 'the knockout again');
      assert.equal(r.plant.cellar.open, 1);
      await r.until(() => r.state === COMPLETE, 2 * HOUR, 'the batch to complete');
      assert.equal(r.tag('BATCH.FV'), 1);
      assert.equal(r.tag('BATCH.FV_BREWS'), 1);
      assert.deepEqual(r.alarms(), { TIMEOUT: 0, PLC: 0, REFUSED: 0, NOFV: 0, ENGINE: 0 });
      assert.equal(r.plant.cellar.sel, 0);
    });
  },

  // An aborted knockout shuts the inlet. A selection that the operator makes outside a
  // batch, for a phase run by hand at the PLC, stays.
  async the_inlet_shuts_after_an_abort_and_a_hand_selection_stays(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 9 && r.plc.elapsed > 300000, 9 * HOUR, 'a knockout');
      r.press('abort');
      await r.until(() => r.state === ABORTED, 60, 'the abort');
      await r.run(3);
      assert.equal(r.plant.cellar.sel, 0);
      r.plant.cellar.sel = 1;
      await r.run(120);
      assert.equal(r.plant.cellar.sel, 1);
      r.press('reset');
      await r.run(120);
      assert.equal(r.plant.cellar.sel, 1);
    });
  },

  // A start is refused while no fermenter is empty and ready for wort: the brewhouse is
  // not touched, the request stays queued, and the brew starts when one is free.
  async start_refused_without_a_fermenter(project) {
    await using(project, {}, async (r) => {
      r.plant.cellar.fv[0].extract = 5.0;              // every fermenter holds beer
      r.plant.request(1);
      await r.run(60);
      assert.equal(r.state, IDLE);
      assert.equal(r.plc.starts.length, 0, 'nothing is milled with nowhere to send the wort');
      assert.deepEqual(r.plc.commands, []);
      assert.equal(r.tag('BATCH.QUEUE'), 1, 'the request stays queued');
      assert.equal(r.tag('BATCH.REASON'), 17);
      assert.equal(r.alarms().REFUSED, 1);
      assert.match(r.status, /refused.*fermenter/i);
      r.plant.cellar.empty(4);
      r.plant.cellar.fv[3].clean = false;              // FV-104 is emptied, and not cleaned yet
      await r.run(60);
      assert.equal(r.state, IDLE);
      r.plant.cellar.fv[3].clean = true;
      await r.until(() => r.state === RUNNING, 60, 'the start');
      assert.equal(r.alarms().REFUSED, 0);
      await r.until(() => r.state === COMPLETE, 10 * HOUR, 'the batch to complete');
      assert.equal(r.tag('BATCH.FV'), 4);
      assert.equal(r.plant.cellar.fv[3].extract, 16.1);
    });
  },

  // A fermenter that has taken its two brews is shown as full, and a third brew
  // the same day is not started into nowhere.
  async a_full_fermenter_is_not_offered_again(project) {
    await using(project, {}, async (r) => {
      r.plant.request(3);
      await r.until(() => r.tag('BATCH.COMPLETED') === 2, 16 * HOUR, 'two brews');
      await r.run(60);
      assert.equal(r.tag('BATCH.FV_NAME'), 'FV-101 (full)');
      assert.equal(r.state, COMPLETE);
      assert.equal(r.tag('BATCH.QUEUE'), 1);
      assert.equal(r.tag('BATCH.REASON'), 17);
      assert.deepEqual(r.phases(), [...WHOLE_BREW, ...WHOLE_BREW]);
    });
  },

  // The fermenter with the first brew of the day stays the one for the second, also after
  // a Reset between the brews, and after an Abort in a phase that puts no wort into it. An
  // Abort of a knockout gives it up: nobody knows what is in it.
  async a_reset_or_an_abort_keeps_the_fermenter_of_the_day(project) {
    const abortDuring = async (r, phase) => {
      await r.until(() => r.tag('BATCH.PHASE') === phase, 9 * HOUR, `phase ${phase}`);
      await r.run(phase === 9 ? 120 : 2);
      r.press('abort');
      await r.until(() => r.state === ABORTED, 60, 'the abort');
    };
    const between = {
      reset: async (r) => { await r.until(() => r.state === COMPLETE, 9 * HOUR, 'the first brew'); },
      'second brew aborted in MILL': async (r) => {
        await r.until(() => r.state === COMPLETE, 9 * HOUR, 'the first brew');
        r.press('start');
        await r.run(5);
        await abortDuring(r, 1);
      },
      'first brew aborted in CIP_READY': async (r) => { await abortDuring(r, 10); },
      'first brew aborted in KNOCKOUT': async (r) => { await abortDuring(r, 9); },
    };
    for (const [what, play] of Object.entries(between)) {
      await using(project, {}, async (r) => {
        r.press('start');
        await play(r);
        r.plant.cellar.fv[2].extract = 0.0;            // FV-103 is emptied; the others hold beer
        r.press('reset');
        await r.run(5);
        assert.equal(r.state, IDLE, what);
        r.press('start');
        const given_up = what.includes('KNOCKOUT');
        await r.until(() => r.state === COMPLETE, 9 * HOUR, `the next brew (${what})`);
        assert.equal(r.tag('BATCH.FV'), given_up ? 3 : 1, what);
        assert.equal(r.tag('BATCH.FV_BREWS'), given_up ? 1 : 2, what);
      });
    }
  },

  // A fermenter that was emptied (and is the first choice again) starts a new count: the
  // next brew day fills it with two brews, not with one.
  async an_emptied_fermenter_takes_two_brews_again(project) {
    await using(project, {}, async (r) => {
      r.plant.request(2);
      await r.until(() => r.tag('BATCH.COMPLETED') === 2, 16 * HOUR, 'the first brew day');
      assert.equal(r.tag('BATCH.FV_NAME'), 'FV-101 (full)');
      r.plant.cellar.fv[0].extract = 0.0;              // racked and cleaned; the others hold beer
      r.plant.request(2);
      await r.until(() => r.tag('BATCH.COMPLETED') === 3, 9 * HOUR, 'the third brew');
      assert.equal(r.tag('BATCH.FV_BREWS'), 1);
      assert.equal(r.tag('BATCH.FV_NAME'), 'FV-101');
      // an extract the cellar does not report is not an empty fermenter
      await r.until(() => r.tag('BATCH.WAITING') === 0 && r.plc.active === 8, 9 * HOUR, 'the whirlpool');
      r.plant.cellar.fv[0].extract = null;
      await r.until(() => r.tag('BATCH.COMPLETED') === 4, 9 * HOUR, 'the fourth brew');
      assert.equal(r.tag('BATCH.FV'), 1);
      assert.equal(r.tag('BATCH.FV_BREWS'), 2);
      assert.equal(r.tag('BATCH.FV_NAME'), 'FV-101 (full)');
    });
  },

  // A start is refused while the brewhouse is not Idle: nothing is sent, an alarm
  // follows, and the brew starts once the PLC is idle.
  async start_refused_when_not_idle(project) {
    await using(project, {}, async (r) => {
      r.plc.reg.state = 6;                             // left Aborted by someone
      r.plant.request(1);
      await r.run(60);
      assert.equal(r.state, IDLE);
      assert.equal(r.plc.starts.length, 0);
      assert.deepEqual(r.plc.commands, []);
      assert.equal(r.tag('BATCH.QUEUE'), 1, 'the request stays queued');
      assert.equal(r.tag('BATCH.REASON'), 11);
      assert.equal(r.alarms().REFUSED, 1);
      assert.match(r.status, /refused/i);
      r.plc.reg.state = 0;                             // the PLC is reset
      await r.until(() => r.state === RUNNING, 60, 'the start');
      assert.equal(r.alarms().REFUSED, 0);
      assert.equal(r.tag('BATCH.QUEUE'), 0);
    });
  },

  // Operator Reset sends the Reset to a PLC left Complete or Aborted, and clears the queue.
  async reset_clears_a_stale_plc_state(project) {
    await using(project, {}, async (r) => {
      r.plc.reg.state = 5;
      r.press('start');
      await r.run(30);
      assert.equal(r.tag('BATCH.REASON'), 11);
      r.press('reset');
      await r.run(10);
      assert.equal(r.plc.reg.state, 0);
      assert.equal(r.tag('BATCH.QUEUE'), 0);
      assert.equal(r.alarms().REFUSED, 0);
      assert.equal(r.plc.starts.length, 0);
    });
  },

  // A vessel in entry refuses the start and holds a running batch.
  async entry_lockout_refuses_and_holds(project) {
    await using(project, {}, async (r) => {
      r.plc.lockK = true;                              // the kettle is in entry
      r.plant.request(1);
      await r.run(60);
      assert.equal(r.plc.starts.length, 0);
      assert.equal(r.tag('BATCH.REASON'), 12);
      assert.equal(r.alarms().REFUSED, 1);
      assert.deepEqual(r.plc.refused, [], 'the PLC was never asked, so no violation alarm');
      assert.equal(r.plc.violation.ktl, false);
      r.plc.lockK = false;
      await r.until(() => r.plc.active === 4 && r.plc.reg.state === 1, 4 * HOUR, 'a mash step');
      // the mash/lauter tun goes into entry mid-phase: the PLC holds the phase
      r.plc.lockM = true;
      await r.until(() => r.state === HELD, 60, 'the engine to hold');
      assert.equal(r.tag('BATCH.REASON'), 16);
      assert.equal(r.alarms().TIMEOUT, 0);
      // Restart is refused while the vessel is in entry; no command reaches the PLC
      const sent = r.plc.commands.length;
      r.press('restart');
      await r.run(30);
      assert.equal(r.state, HELD);
      assert.equal(r.plc.commands.length, sent);
      assert.equal(r.plc.violation.mlt, false, 'no PLC violation alarm');
      r.plc.lockM = false;
      await r.run(5);                                  // until FUXA shows it
      r.press('restart');
      await r.until(() => r.state === RUNNING, 60, 'the restart');
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
    });
  },

  // An entry permit in the seconds around a Start. The PLC takes the Start of a phase that
  // does not use the vessel, and FUXA may show the permit before it shows the phase: the
  // batch is never Held while the PLC runs, and one Restart carries on from any hold.
  async entry_permit_around_a_start(project) {
    const cases = [
      [1, 'lockM', false], [1, 'lockK', false],         // MILL uses neither vessel
      [3, 'lockK', false], [3, 'lockM', true],          // MASH_IN uses the mash/lauter tun
    ];
    for (const [phase, lock, used] of cases) {
      for (let offset = -4; offset <= 4; offset += 1) {
        await using(project, {}, async (r) => {
          const at = `${lock} set ${offset} s after the Start of phase ${phase}`;
          r.plant.request(1);
          await r.untilStart(phase, offset);
          r.plc[lock] = true;
          await r.run(30);
          const started = r.plc.active === phase;
          assert.equal(r.state === RUNNING, r.plc.reg.state === 1, `${at}: ${r.status}, PLC ${r.plc.reg.state}`);
          assert.equal(r.state, started && !used ? RUNNING : HELD, at);
          assert.equal(r.alarms().PLC, 0, at);
          if (r.state === HELD) {
            assert.equal(r.tag('BATCH.REASON'), 16, at);
            r.plc[lock] = false;
            await r.run(5);                            // until FUXA shows it
            r.press('restart');
            await r.run(30);
          }
          assert.equal(r.state, RUNNING, `${at}: ${r.status}`);
          assert.equal(r.plc.reg.state, 1, at);
          assert.equal(r.phases().filter((n) => n === phase).length, 1, `${at}: one Start`);
        });
      }
    }
  },

  // After a FUXA restart the entry permits can arrive one poll after the PLC's state and
  // command (FUXA subscribes to the tags one by one). No value is not a permit.
  async entry_permits_that_arrive_late_hold_nothing(project) {
    for (const step of [1, 2]) {                       // PREP and START
      await using(project, {}, async (r) => {
        r.plant.request(1);
        if (step === 1) { r.plant.plcWritable.delete('BH.BATCH.XC03.PARAM'); }
        await r.until(() => r.tag('BATCH.STEP') === step, 60, `step ${step}`);
        await r.run(7);                                // the step is on FUXA's disk
        assert.equal(r.tag('BATCH.STEP'), step);
        r.plant.plcWritable.add('BH.BATCH.XC03.PARAM');
        await r.restartFuxa({ restore: true, down: 20 });
        r.plant.unread = new Set(['BH.ENTRY.XS01.LOCKED', 'BH.ENTRY.XS02.LOCKED']);
        await r.run(5);                                // the state is restored after 2 s
        assert.notEqual(r.state, null);
        r.plant.unread.clear();
        await r.until(() => r.state === RUNNING && r.plc.reg.state === 1, 60, `the phase to run (step ${step})`);
        assert.deepEqual(r.alarms(), { TIMEOUT: 0, PLC: 0, REFUSED: 0, NOFV: 0, ENGINE: 0 });
      });
    }
  },

  // The PLC link goes down: the batch is held with an alarm; on return the operator
  // restarts and the engine picks the phase up from what the PLC reports.
  async plc_link_loss_holds_the_batch(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 6 && r.plc.reg.state === 1, 6 * HOUR, 'the lauter');
      r.plant.plcLinkUp = false;
      await r.run(30);
      assert.equal(r.state, RUNNING, 'a short outage is ridden through');
      await r.run(60);
      assert.equal(r.state, HELD);
      assert.equal(r.tag('BATCH.REASON'), 7);
      assert.equal(r.alarms().PLC, 1);
      r.plant.plcLinkUp = true;
      await r.run(10);
      assert.equal(r.state, HELD, 'it does not resume by itself');
      r.press('restart');
      await r.until(() => r.state === RUNNING && r.plc.reg.state === 1, 120, 'the phase to run');
      assert.equal(r.alarms().PLC, 0);
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      assert.equal(r.phases().filter((n) => n === 6).length, 1, 'the lauter was held and restarted, not started twice');
    });
  },

  // A Hold pressed during an outage is answered by the hold of the outage: one Restart
  // carries on, the batch is not held a second time.
  async hold_during_a_link_outage(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 6 && r.plc.reg.state === 1, 6 * HOUR, 'the lauter');
      r.plant.plcLinkUp = false;
      await r.run(5);
      r.press('hold');
      await r.run(90);
      assert.equal(r.state, HELD);
      assert.equal(r.tag('BATCH.REASON'), 7);
      r.plant.plcLinkUp = true;
      await r.run(10);
      r.press('restart');
      await r.run(30);
      assert.equal(r.state, RUNNING);
      assert.equal(r.plc.reg.state, 1);
      assert.ok(!r.plc.commands.includes(2), 'no Hold reached the PLC');
    });
  },

  // The PLC restarts and loses its phase: the engine holds with an alarm, and Restart
  // runs the phase again from its start.
  async plc_restart_loses_the_phase(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 5 && r.plc.reg.state === 1, 6 * HOUR, 'the vorlauf');
      r.plc.power();
      await r.until(() => r.state === HELD, 120, 'the engine to notice');
      assert.equal(r.alarms().PLC, 1);
      assert.equal(r.tag('BATCH.REASON'), 6);
      r.press('restart');
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
      assert.equal(r.phases().filter((n) => n === 5).length, 2, 'the lost phase ran again');
      assert.equal(r.plc.reg.accepted, 1, 'the engine wrote its accepted count back to the restarted PLC');
    });
  },

  // The PLC aborts the phase itself (another writer): the batch is aborted with an alarm.
  async plc_aborts_the_phase(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.plc.active === 3 && r.plc.reg.state === 1, 4 * HOUR, 'the mash in');
      r.plc.reg.cmd = 4;                               // someone else aborts
      await r.until(() => r.state === ABORTED, 120, 'the engine to follow');
      assert.equal(r.alarms().PLC, 1);
      assert.equal(r.tag('BATCH.REASON'), 5);
      assert.equal(r.plc.reg.state, 0);
    });
  },

  // FUXA restarts in the middle of a batch: the restored state carries on, no phase
  // is started twice, and no request is taken twice.
  async fuxa_restart_resumes_the_batch(project) {
    await using(project, {}, async (r) => {
      r.plant.request(2);
      await r.until(() => r.plc.active === 7 && r.plc.reg.state === 1, 8 * HOUR, 'the boil');
      const starts = r.plc.starts.length;
      await r.restartFuxa({ restore: true, down: 90 });
      await r.run(30);
      assert.equal(r.state, RUNNING);
      assert.equal(r.tag('BATCH.QUEUE'), 1);
      assert.equal(r.plc.starts.length, starts, 'the boil was not started again');
      await r.until(() => r.tag('BATCH.COMPLETED') === 2, 16 * HOUR, 'both brews');
      assert.deepEqual(r.phases(), [...WHOLE_BREW, ...WHOLE_BREW]);
      assert.equal(r.tag('BATCH.REQUESTS_HANDLED'), 2);
    });
  },

  // FUXA stops at any second around the end of a phase. What it has on its disk is up to
  // 6 s old, and still the batch goes on by itself and runs every phase once.
  async fuxa_stop_at_the_end_of_a_phase(project) {
    for (let after = 0; after <= 24; after += 3) {
      await using(project, {}, async (r) => {
        r.plant.request(1);
        await r.until(() => r.plc.active === 2 && r.plc.reg.state === 5, 4 * HOUR, 'HLT_HEAT to complete');
        await r.run(after);
        await r.restartFuxa({ restore: true, down: 20 });
        await r.until(() => r.state === COMPLETE, 9 * HOUR, `the batch to complete (stopped ${after} s after the phase)`);
        assert.deepEqual(r.phases(), WHOLE_BREW, `stopped ${after} s after the phase`);
        assert.equal(r.alarms().PLC, 0);
      });
    }
  },

  // FUXA stops at any second after an Abort at the end of a phase. What it has on its disk
  // may be older than the Abort, but once the PLC is Idle the batch does not go on.
  async fuxa_stop_after_an_abort(project) {
    let idle = 0;
    for (let after = 2; after <= 24; after += 2) {
      await using(project, {}, async (r) => {
        r.plant.request(1);
        await r.until(() => r.plc.active === 2 && r.plc.reg.state === 5, 4 * HOUR, 'HLT_HEAT to complete');
        await r.until(() => r.tag('BATCH.STEP') === 4, 60, 'the RESET step');
        await r.run(4);
        r.press('abort');
        await r.run(after);
        if (r.plc.reg.state !== 0) { return; }
        idle += 1;
        await r.restartFuxa({ restore: true, down: 5 });
        await r.run(120);
        assert.equal(r.state, ABORTED, `stopped ${after} s after the Abort`);
        assert.deepEqual(r.phases(), [1, 2], `stopped ${after} s after the Abort`);
      });
    }
    assert.ok(idle > 0, 'some stops came after the abort was done');
  },

  // A first boot: nothing was stored, the tags stay null, and the engine starts them at 0.
  async first_boot_initialises_the_state(project) {
    await using(project, {}, async (r) => {
      await r.restartFuxa({ restore: false, down: 0 });
      await r.run(5);
      assert.equal(r.tag('BATCH.STATE'), null, 'it waits for the restore');
      assert.equal(r.plc.starts.length, 0);
      await r.run(20);
      assert.equal(r.tag('BATCH.STATE'), IDLE);
      r.plant.request(1);
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the batch to complete');
    });
  },

  // A new FUXA (redeployed, or its database is lost) beside a PLC that has served three
  // requests: what was accepted before is not brewed again, a request made since is.
  async a_new_fuxa_takes_over_the_accepted_count(project) {
    for (const waiting of [0, 1]) {
      await using(project, {}, async (r) => {
        r.plant.requests = 3;
        r.plc.reg.accepted = 3;
        await r.restartFuxa({ restore: false, down: 5 });
        r.plant.request(waiting);
        await r.run(60);
        assert.equal(r.tag('BATCH.NUMBER'), waiting, `${waiting} request(s) outstanding`);
        assert.equal(r.tag('BATCH.QUEUE'), 0);
        assert.equal(r.tag('BATCH.REQUESTS_HANDLED'), 3 + waiting);
        assert.equal(r.plant.pending, 0);
      });
    }
  },

  // The brew-day request arrives while FUXA is down: it stays counted at the panel, the
  // plant sees it unaccepted, and the engine takes it (once) when FUXA is back.
  async request_while_fuxa_is_down_is_not_lost(project) {
    await using(project, {}, async (r) => {
      await r.run(30);
      r.up = false;
      r.plant.request(2);
      await r.run(10 * 60);
      assert.equal(r.plant.pending, 2, 'nobody accepted it');
      assert.equal(r.plc.starts.length, 0);
      await r.restartFuxa({ restore: true, down: 0 });
      await r.until(() => r.plc.starts.length > 0, 120, 'the batch to start');
      assert.equal(r.plant.pending, 0);
      assert.equal(r.tag('BATCH.REQUESTS_HANDLED'), 2);
      await r.until(() => r.tag('BATCH.COMPLETED') === 2, 16 * HOUR, 'both brews');
      assert.equal(r.tag('BATCH.NUMBER'), 2);
    });
  },

  // The panel's counter restarts (the sim restarted): the engine re-synchronises and
  // does not brew sixty thousand batches.
  async panel_counter_restart_is_resynchronised(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the first batch');
      r.plant.requests = 40000;                        // a counter that ran far ahead, then
      await r.run(30);
      assert.equal(r.tag('BATCH.QUEUE'), 0);
      assert.equal(r.tag('BATCH.REQUESTS_HANDLED'), 40000);
      r.plant.request(1);                              // and the next request is taken
      await r.until(() => r.state === COMPLETE && r.tag('BATCH.COMPLETED') === 2, 8 * HOUR, 'the next batch');
    });
  },

  // A PLC or a RIO that has just started shows the counter as 0 until its first good read:
  // what was requested before is not brewed again.
  async a_counter_that_shows_0_for_a_moment_brews_nothing(project) {
    for (const [zero, plcRestarts] of [[2, true], [30, true], [30, false]]) {
      await using(project, {}, async (r) => {
        r.plant.requests = 5;
        r.plc.reg.accepted = 5;
        await r.restartFuxa({ restore: false, down: 0 });
        await r.run(30);
        assert.equal(r.tag('BATCH.REQUESTS_HANDLED'), 5);
        if (plcRestarts) { r.plc.power(); }
        r.plant.rioUp = false;
        await r.run(zero);
        r.plant.rioUp = true;
        await r.run(120);
        assert.equal(r.tag('BATCH.NUMBER'), 0, `0 for ${zero} s`);
        assert.equal(r.tag('BATCH.QUEUE'), 0);
        assert.equal(r.plc.reg.accepted, 5);
        r.plant.request(1);                            // and a new request is one brew
        await r.run(60);
        assert.equal(r.tag('BATCH.NUMBER'), 1);
        assert.equal(r.tag('BATCH.QUEUE'), 0);
      });
    }
  },

  // The federation restarts, so the panel really counts from 0 again (DESIGN.md 15.9): the
  // next brew day is brewed whole, also when it asks for as many brews as were handled.
  async a_counter_that_restarts_at_0_loses_no_request(project) {
    for (const [before, zero, brews] of [[2, 90, 2], [2, 600, 2], [1, 90, 2], [5, 0, 2]]) {
      await using(project, {}, async (r) => {
        r.plant.requests = before;
        r.plc.reg.accepted = before;
        await r.restartFuxa({ restore: false, down: 0 });
        await r.run(30);
        r.plant.requests = 0;
        await r.run(zero);
        r.plant.request(brews);
        await r.run(60);
        const what = `${before} handled, 0 for ${zero} s, then ${brews} requested`;
        assert.equal(r.tag('BATCH.NUMBER') + r.tag('BATCH.QUEUE'), brews, what);
        assert.equal(r.tag('BATCH.REQUESTS_HANDLED'), brews, what);
        assert.equal(r.plant.pending, 0, what);
      });
    }
  },

  // A brew day is taken back while its first brew runs: that brew is finished and not
  // aborted, the second one does not start, and the next brew day is brewed whole.
  async withdrawn_requests_leave_the_queue(project) {
    await using(project, {}, async (r) => {
      r.plant.request(2);
      await r.until(() => r.plc.active === 3, 4 * HOUR, 'the first brew to mash in');
      assert.equal(r.tag('BATCH.QUEUE'), 1);
      r.plant.withdraw(1);
      await r.run(15);
      assert.equal(r.tag('BATCH.QUEUE'), 0);
      assert.equal(r.state, RUNNING);
      await r.until(() => r.state === COMPLETE, 8 * HOUR, 'the first brew to complete');
      await r.run(HOUR);
      assert.deepEqual(r.phases(), WHOLE_BREW);
      assert.deepEqual(r.plc.commands, WHOLE_BREW.flatMap(() => [1, 5]));
      assert.equal(r.tag('BATCH.NUMBER'), 1);
      r.plant.request(2);
      await r.run(30);
      assert.equal(r.tag('BATCH.NUMBER') + r.tag('BATCH.QUEUE'), 3);
    });
  },

  // The request and its withdrawal reach the engine together (FUXA was down, or the run was
  // canceled at once): no brew starts. A withdrawal of a brew that has just started finds
  // nothing in the queue, and takes nothing of the next request.
  async a_withdrawal_that_arrives_with_its_request_brews_nothing(project) {
    for (const down of [0, 600]) {
      await using(project, {}, async (r) => {
        await r.run(30);
        r.up = down === 0;
        r.plant.request(2);
        r.plant.withdraw(2);
        await r.run(down);
        if (down) { await r.restartFuxa({ restore: true, down: 0 }); }
        await r.run(300);
        assert.equal(r.tag('BATCH.NUMBER') + r.tag('BATCH.QUEUE'), 0, `FUXA down for ${down} s`);
        assert.equal(r.plant.pending, 0);
        r.plant.request(1);
        await r.run(60);
        assert.equal(r.tag('BATCH.NUMBER'), 1);
        r.plant.withdraw(1);
        await r.run(60);
        assert.equal(r.state, RUNNING);
        r.plant.request(2);
        await r.run(60);
        assert.equal(r.tag('BATCH.QUEUE'), 2);
      });
    }
  },

  // The range starts, and three brews are requested and two of them taken back before FUXA
  // runs for the first time. The PLC has accepted nothing, so all the panel's counts are new.
  async a_withdrawal_before_the_first_fuxa_counts(project) {
    await using(project, {}, async (r) => {
      r.up = false;
      r.plant.request(3);
      await r.run(30);
      r.plant.withdraw(2);
      await r.run(30);
      await r.restartFuxa({ restore: false });
      await r.run(120);
      assert.equal(r.tag('BATCH.NUMBER') + r.tag('BATCH.QUEUE'), 1);
      assert.equal(r.plant.pending, 0);
    });
  },

  // The second brew waits for a fermenter when it is taken back: the finished batch does not
  // go on saying that a start is refused.
  async a_withdrawn_brew_leaves_no_refusal(project) {
    await using(project, {}, async (r) => {
      r.plant.request(2);
      await r.until(() => r.plc.starts.length === WHOLE_BREW.length, 9 * HOUR, 'the last phase');
      for (let n = 1; n <= 4; n += 1) { r.plant.cellar.entry(n, true); }
      await r.until(() => r.state === COMPLETE && r.alarms().REFUSED === 1, HOUR, 'the refused start');
      assert.match(r.status, /start refused/);
      r.plant.withdraw(1);
      await r.run(15);
      assert.equal(r.tag('BATCH.QUEUE'), 0);
      assert.equal(r.alarms().REFUSED, 0);
      assert.equal(r.tag('BATCH.REASON'), 0);
      assert.equal(r.status, 'Batch FOP-0001 complete');
    });
  },

  // The counter of the withdrawn requests is read like that of the requests: a 0 for a moment,
  // a new FUXA, and a panel that counts from 0 again take nothing that is still wanted.
  async an_old_withdrawal_takes_no_new_request(project) {
    for (const [event, settle] of [['zero', 30], ['new FUXA', 0], ['restart', 90]]) {
      await using(project, {}, async (r) => {
        r.plant.requests = 5;
        r.plc.reg.accepted = 5;
        r.plant.withdrawn = 3;
        if (event === 'new FUXA') { r.plant.request(2); }
        await r.restartFuxa({ restore: false, down: 5 });
        await r.run(30);
        if (event === 'restart') { r.plant.requests = 0; r.plant.withdrawn = 0; }
        r.plant.rioUp = event !== 'zero';
        await r.run(settle);
        r.plant.rioUp = true;
        if (event !== 'new FUXA') { r.plant.request(2); }
        await r.run(60);
        assert.equal(r.tag('BATCH.NUMBER') + r.tag('BATCH.QUEUE'), 2, event);
        r.plant.withdraw(1);
        await r.run(60);
        assert.equal(r.tag('BATCH.QUEUE'), 0, event);
      });
    }
  },

  // FUXA runs interval scripts without waiting for the run before: a second run
  // while one is going does nothing.
  async overlapping_runs_are_skipped(project) {
    await using(project, {}, async (r) => {
      r.plant.request(1);
      await r.run(5);
      const first = r.engine();
      const second = r.engine();
      assert.equal(await second, 'busy');
      assert.equal(await first, 'ok');
    });
  },

  // An error inside a run is contained: the script returns, logs, and raises its alarm
  // after three in a row; it recovers on its own.
  async script_errors_are_contained(project) {
    await using(project, {}, async (r) => {
      await r.run(30);
      r.fuxa.failRead = 'device exploded';
      for (let i = 0; i < 4; i += 1) { await r.tick(); }
      assert.equal(r.tag('BATCH.ALM_ENGINE'), 1);
      assert.ok(r.logs.some((l) => l.includes('device exploded')));
      r.fuxa.failRead = null;
      await r.run(3);
      assert.equal(r.tag('BATCH.ALM_ENGINE'), 0);
      assert.equal(r.state, IDLE);
    });
  },

  // A tag the engine needs is missing from the project: it does nothing and says so once.
  async missing_tag_stops_the_engine(project) {
    await using(project, {}, async (r) => {
      const real = global.$getTagId;
      global.$getTagId = (name, dev) => (name === 'BH.BATCH.XC03.PARAM' ? null : real(name, dev));
      r.plant.request(1);
      await r.run(60);
      assert.equal(r.plc.starts.length, 0);
      assert.equal(r.logs.filter((l) => l.includes('tags missing')).length, 1);
    });
  },

  // The PLC does not answer the Start: a handshake alarm and a held batch, no endless retries.
  async unanswered_start_is_a_fault(project) {
    await using(project, {}, async (r) => {
      r.plant.plcWritable.delete('BH.BATCH.XC01.CMD');  // the OPC UA write is refused
      r.plant.request(1);
      await r.until(() => r.state === HELD, 600, 'the handshake fault');
      assert.equal(r.alarms().PLC, 1);
      assert.equal(r.tag('BATCH.REASON'), 3);
      assert.equal(r.plc.starts.length, 0);
    });
  },
};

// ======================================================================= runner
async function main(argv) {
  const at = argv.indexOf('--project');
  if (at < 0 || !argv[at + 1]) {
    console.error('usage: batch_scenarios.mjs --project project.json (--list | scenario)');
    return 2;
  }
  const project = JSON.parse(fs.readFileSync(argv[at + 1], 'utf8'));
  if (argv.includes('--list')) {
    console.log(Object.keys(scenarios).join('\n'));
    return 0;
  }
  const name = argv.find((a, i) => i > at + 1 && !a.startsWith('--'));
  if (!scenarios[name]) {
    console.error(`no scenario ${name}`);
    return 2;
  }
  try {
    await scenarios[name](project);
  } catch (err) {
    console.error(`FAIL ${name}: ${err && err.stack ? err.stack : err}`);
    return 1;
  }
  console.log(`PASS ${name}`);
  return 0;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  process.exitCode = await main(process.argv.slice(2));
}
