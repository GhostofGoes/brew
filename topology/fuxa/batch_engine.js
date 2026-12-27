// cmBatchEngine: the ISA-88 batch engine of scada-fuxa (DESIGN.md 12.2).
//
// fuxa/build_project.py puts this file into the scada-fuxa project as one
// server script, with the placeholder on the CFG line below replaced by the
// recipe, the phase list, the timings, and the tag names. FUXA wraps the body in
//   async function cmBatchEngine() { try { <this file> } catch (fuxaError) {...} }
// (server/runtime/scripts/msm.js) and runs it every second from its scheduler
// (scripts/index.js), without waiting for the run before to end. An error is
// caught by that wrapper and only logged, so this body catches its own and
// raises the BATCH.ALM_ENGINE alarm. Nothing in a function survives a run: the
// whole batch state is in FUXA's own tags (device "FUXA Server"), which FUXA
// restores after a restart; `global` holds only what may be lost (tag ids, a
// run-in-progress flag, the time of the last command).
//
// What it does, one tick at a time, from what the PLC reports (level-triggered,
// so a restart or a lost write repeats nothing and misses nothing):
//   queue    brews from the Batch view (Start) and from the brewhouse panel, less those
//            withdrawn at the panel before they started
//   start    refused unless the brewhouse PLC is Idle, no vessel is in entry, and
//            plc-cellar has a fermenter ready for wort: empty, cleaned, nobody in it,
//            and the CIP line off it (a brewer does not mash in with nowhere to send
//            the wort)
//   per phase  PREP (setpoints, phase parameter, phase number) -> START (command
//            1) -> RUN (wait for Complete, with a timeout) -> RESET (command 5);
//            both commands wait until FUXA has stored the step (timing.store_s)
//   KNOCKOUT first reserves a fermenter that plc-cellar reports ready, selects its
//            knockout inlet there, and waits until that is open, with an alarm if it
//            takes long; the selection stands through the phase and is cleared after
//   Hold / Restart / Abort from the Batch view, a timeout held with an alarm;
//            Abort ends only when the PLC is Idle, and also stops a phase that
//            was started at the PLC by hand
//
// FUXA API used (server/runtime/scripts/index.js, devices/index.js): $getTagId
// (tag name -> id), $getTag (id -> value, null when the device is down),
// $setTag (id, value -> true when written). The OPC UA driver reads and writes
// what a tag's linear scale makes of the register (build_project.py linear_scale),
// so the PLC's setpoints are degF here, and whole degrees: the driver turns a
// value into an integer before it scales it (devices/opcua/index.js setValue).
// The other PLC tags it uses (phase, command, state, parameter, counters) are
// unscaled registers.

const CFG = __CFG__;
const T = CFG.timing;
const SEQ = CFG.sequence;
const NAMES = CFG.names;

// Batch states, steps, hold reasons (BATCH.STATE, BATCH.STEP, BATCH.WHY).
const IDLE = 0, RUNNING = 1, HELD_ST = 2, COMPLETE = 3, ABORTED = 4;
const PREP = 1, START = 2, RUN = 3, RESET = 4, FVWAIT = 5, HOLDING = 6, HELD = 7,
  RESTARTING = 8, ABORTING = 9, ABORT_RESET = 10;
const W_OPERATOR = 1, W_TIMEOUT = 2, W_HANDSHAKE = 3, W_PLC_HELD = 4, W_PLC_ABORT = 5,
  W_PLC_LOST = 6, W_LINK = 7, W_POWER = 8, W_NOFV = 10, W_NOT_IDLE = 11, W_LOCKOUT = 12,
  W_NEEDS_RESET = 13, W_NO_LINK = 14, W_ABORTED = 15, W_ENTRY_HOLD = 16, W_START_NOFV = 17,
  W_INLET = 18;
// The PLC's phase states and commands (plc-brewhouse.st).
const P_IDLE = 0, P_RUNNING = 1, P_HOLDING = 2, P_HELD = 3, P_RESTARTING = 4,
  P_COMPLETE = 5, P_ABORTED = 6;
const C_START = 1, C_HOLD = 2, C_RESTART = 3, C_ABORT = 4, C_RESET = 5;

const STATE_TEXT = ['Idle', 'Running', 'Held', 'Complete', 'Aborted'];
const WHY_TEXT = {
  1: 'held by the operator',
  2: 'phase timed out',
  3: 'the brewhouse PLC did not answer a command',
  4: 'the brewhouse PLC held the phase',
  5: 'the brewhouse PLC aborted the phase',
  6: 'the brewhouse PLC lost the phase (restarted?)',
  7: 'the brewhouse PLC link is down',
  8: 'the phase stood without power for too long',
  10: 'waiting for a fermenter that is ready for wort',
  11: 'start refused: the brewhouse is not Idle',
  12: 'start refused: a brewhouse vessel is in entry',
  13: 'start refused: the last batch needs a Reset',
  14: 'start refused: no link to the brewhouse PLC',
  16: 'held: a brewhouse vessel is in entry',
  17: 'start refused: no fermenter is empty and ready for wort',
  18: 'the knockout inlet of the fermenter is not open (the Cellar view says why)',
};

// The state that persists (restored by FUXA), as logical name -> tag.
const PERSIST = ['st', 'step', 'seq_ix', 'resume', 'why', 'number', 'completed', 'queue',
  'handled', 'fv', 'fv_brews', 'hold_req', 't_batch', 't_phase', 't_step', 't_fv',
  'dark_s', 't_dark', 'withdrawn_handled',
  'alm_timeout', 'alm_plc', 'alm_refused', 'alm_nofv', 'alm_engine'];

// A project POST replaces this script and keeps the Node process, and so `global`: raise
// VERSION when a member below or a name in CFG.names changes, or the new engine works
// with the old one's object.
const VERSION = 3;
const G = global.__cmBatch && global.__cmBatch.v === VERSION ? global.__cmBatch : (global.__cmBatch = {
  v: VERSION, t0: Date.now(), ids: null, busy: 0, lastOk: Date.now(), cmdT: 0, cmdCode: 0,
  refuseT: 0, zeroT: 0, seen: false, errors: 0, logged: {},
  backZeroT: 0, back: { count: 0, at: 0 },
  sel: 0, empty: {},
});
// The panel counters the engine has handled: null until it knows what was handled before it.
const HANDLED = ['handled', 'withdrawn_handled'];
const log = (msg) => console.log('[cmBatchEngine] ' + msg);
const num = (v) => (typeof v === 'number' && isFinite(v) ? v : null);
const flag = (v) => (v === true || v === 1 || v === '1' ? true : (v === false || v === 0 || v === '0' ? false : null));
const get = (key) => $getTag(G.ids[key]);
const put = async (key, value) => (await $setTag(G.ids[key], value)) === true;

// FUXA does not serialise interval runs; a run that is still going blocks the next.
const started = Date.now();
if (G.busy && started - G.busy < T.busy_s * 1000) {
  return 'busy';
}
G.busy = started;
try {
  await tick(Math.floor(started / 1000));
  G.errors = 0;
} catch (err) {
  G.errors += 1;
  log('error: ' + (err && err.stack ? err.stack : err));
  if (G.ids && G.errors >= T.error_alarm) {
    try { await put('alm_engine', 1); } catch (e2) { /* nothing more to do */ }
  }
} finally {
  G.busy = 0;
}
return 'ok';

async function tick(now) {
  if (!G.ids && !resolveIds()) {
    return;
  }
  // ---- the persisted state; a restored tag reads null until FUXA has restored it
  const S = {};
  let missing = false;
  for (const k of PERSIST) {
    S[k] = num(get(k));
    if (S[k] === null && !HANDLED.includes(k)) { missing = true; }
  }
  const S0 = Object.assign({}, S);     // as read: what changed is written back
  if (missing) {
    if (Date.now() - G.t0 < T.init_grace_s * 1000) {
      return;
    }
    for (const k of PERSIST) {
      // The first boot: nothing was stored. `handled` stays unknown until the PLC says
      // what was accepted (below): its request counter may be far past 0.
      if (S[k] === null && !HANDLED.includes(k)) { S[k] = 0; }
    }
  }
  if (!G.seen) {
    G.seen = true;
    S.t_step = now;                    // the time FUXA was down does not count against the step
  }
  if (G.errors === 0 && S.alm_engine) { S.alm_engine = 0; }

  // ---- the brewhouse PLC and the cellar, as read now
  const P = readPlc();
  if (P.ok) { G.lastOk = Date.now(); }
  const lockM = P.lockM === true, lockK = P.lockK === true;
  const anyLock = () => lockM || lockK;

  // ---- helpers that change S (the state is written back at the end)
  const to = (st, step, why) => {
    S.st = st; S.step = step; S.t_step = now;
    if (why !== undefined) { S.why = why; }
  };
  // The clock of a phase starts over, with no time without power on its account.
  const startClock = () => { S.t_phase = now; S.dark_s = 0; S.t_dark = 0; };
  // Any hold also answers a Hold that is still waiting to be taken.
  const hold = (why, resumeStep) => { S.hold_req = 0; S.resume = resumeStep; to(HELD_ST, HELD, why); };
  const fault = (why, alarm, resumeStep) => {
    log('fault ' + why + ' in ' + (SEQ[S.seq_ix] ? SEQ[S.seq_ix].label : '-'));
    if (alarm) { S[alarm] = 1; }
    hold(why, resumeStep);
  };
  const plcCmd = async (code) => {
    // The program applies a command in its next scan and clears the register, so
    // a command is written only while the register reads 0 and is repeated only
    // after retry_s without effect.
    if (P.cmd !== 0) { return false; }
    if (G.cmdCode === code && Date.now() - G.cmdT < T.retry_s * 1000) { return false; }
    const ok = await put('plc_cmd', code);
    if (ok) { G.cmdT = Date.now(); G.cmdCode = code; }
    return ok;
  };
  const clearAlarms = () => {
    S.alm_timeout = 0; S.alm_plc = 0; S.alm_refused = 0; S.alm_nofv = 0;
  };
  // The PLC runs or holds a phase: in the steps of a batch, or started there by hand.
  const plcActive = () => P.state >= P_RUNNING && P.state <= P_RESTARTING;
  const finishAbort = () => {
    if (SEQ[S.seq_ix]) {
      // A knockout cut short leaves an unknown amount in the fermenter. An abort in any other
      // phase does not change what it holds: the day's second brew can still go in.
      if (SEQ[S.seq_ix].n === 9) { S.fv = 0; S.fv_brews = 0; }
      to(ABORTED, 0, S.why === W_PLC_ABORT ? W_PLC_ABORT : W_ABORTED);
      log('batch ' + S.number + ' aborted');
    } else {                                            // a phase that belonged to no batch
      to(IDLE, 0, 0);
      log('a phase outside a batch aborted');
    }
    S.queue = 0; S.hold_req = 0; S.seq_ix = 0; S.resume = 0;
    S.alm_timeout = 0; S.alm_nofv = 0; S.alm_refused = 0;
  };
  const advance = () => {
    if (SEQ[S.seq_ix] && SEQ[S.seq_ix].n === 9) { S.fv_brews += 1; }
    S.seq_ix += 1;
    if (S.seq_ix >= SEQ.length) {
      S.completed += 1; S.seq_ix = 0; S.hold_req = 0; S.resume = 0;
      to(COMPLETE, 0, 0);
      log('batch ' + S.number + ' complete');
    } else {
      startClock();                                     // the view names the next phase from here on
      to(RUNNING, PREP);
    }
  };

  // ---- the operator's command from the Batch view
  const op = num(get('cmd'));
  if (op) {
    await put('cmd', 0);
    await operator(op);
  }

  // ---- brews requested at the brewhouse panel
  if (S.handled === null && P.requests !== null) {
    // Nothing stored (a new FUXA): what the engine before this one accepted is in the
    // PLC. (If the PLC is new as well it says 0, and old requests count as new ones,
    // less the ones withdrawn since.)
    S.handled = P.accepted;
    if (P.accepted === 0 && S.withdrawn_handled === null) { S.withdrawn_handled = 0; }
  }
  if (P.requests !== 0) { G.zeroT = 0; } else if (!G.zeroT) { G.zeroT = Date.now(); }
  if (P.requests !== null && S.handled !== null) {
    let pending = (P.requests - S.handled + 65536) % 65536;
    // The counter also reads 0 until a RIO or a PLC that has just started has its first
    // value, and is then back at the old count: a 0 is a new count only once it lasts.
    const settling = pending > T.max_pending && P.requests === 0
      && Date.now() - G.zeroT < T.counter_zero_s * 1000;
    if (pending > T.max_pending && !settling) {
      // The panel's counter restarted (or ran far ahead); do not brew 64k batches.
      // What a restarted counter has counted since 0 is new.
      S.handled = P.requests > T.max_pending ? P.requests : 0;
      pending = P.requests - S.handled;
      log('panel counter ' + P.requests + ' is far from the count handled before; re-synchronised to ' + S.handled);
    }
    if (pending > 0 && !settling) {
      S.queue = Math.min(S.queue + pending, T.max_queue);
      S.handled = P.requests;
      log(pending + ' brew(s) accepted from the panel, queue ' + S.queue);
    }
    const accepted = settling ? P.requests : S.handled;
    if (P.accepted !== null && P.accepted !== accepted) {
      await put('plc_accepted', accepted);
    }
  }

  // ---- requests withdrawn at the panel: their brews leave the queue, if they have not started
  let withdrawing = false;               // the next brew waits until the queue is right
  if (P.withdrawn !== 0) { G.backZeroT = 0; } else if (!G.backZeroT) { G.backZeroT = Date.now(); }
  if (S.withdrawn_handled === null) {
    S.withdrawn_handled = P.withdrawn;   // a new FUXA: those of before are not in its queue
  } else if (P.withdrawn !== null && P.requests !== null) {
    const back = (P.withdrawn - S.withdrawn_handled + 65536) % 65536;
    if (back > T.max_pending) {
      // The counter restarted, or shows 0 for a moment: as for the requests above.
      if (P.withdrawn !== 0 || Date.now() - G.backZeroT >= T.counter_zero_s * 1000) {
        S.withdrawn_handled = P.withdrawn > T.max_pending ? P.withdrawn : 0;
      }
    } else if (back > 0) {
      if (G.back.count !== P.withdrawn) { G.back = { count: P.withdrawn, at: Date.now() }; }
      withdrawing = Date.now() - G.back.at < T.retry_s * 1000;
      if (!withdrawing) {
        // Fewer are queued when a brew has started or an Abort has emptied the queue.
        S.queue -= Math.min(back, S.queue);
        S.withdrawn_handled = P.withdrawn;
        log(back + ' brew(s) withdrawn at the panel, queue ' + S.queue);
      }
    }
  }

  // ---- the batch: start the next brew, or take the next step of the one running
  if (S.st === RUNNING || S.st === HELD_ST) {
    countDark();
    if (P.ok) {
      await runStep();
    } else if (S.step !== HELD && Date.now() - G.lastOk > T.comms_s * 1000) {
      if (S.step === ABORTING || S.step === ABORT_RESET) {
        S.alm_plc = 1;                                  // an abort waits for the link
      } else {
        fault(W_LINK, 'alm_plc', S.step);               // no link for comms_s: hold the batch
      }
    }
  } else if (!withdrawing) {
    await startIfQueued();
  }
  await inletSelection();
  await publish();

  // ================================================================ operator
  async function operator(code) {
    const busyBatch = S.st === RUNNING || S.st === HELD_ST;
    if (code === 1) {                                   // Start: one more brew in the queue
      S.queue = Math.min(S.queue + 1, T.max_queue);
    } else if (code === 2 && (S.st === RUNNING || S.step === RESTARTING)
        && S.step !== ABORTING && S.step !== ABORT_RESET) {
      S.hold_req = 1;                                   // taken at the next safe point
    } else if (code === 3 && S.st === HELD_ST && S.step === HELD) {
      restart();
    } else if (code === 4 && (busyBatch || plcActive()) && S.step !== ABORTING && S.step !== ABORT_RESET) {
      // With no batch running, Abort stops a phase that was started at the PLC by hand.
      if (!busyBatch) { S.st = RUNNING; S.seq_ix = SEQ.length; }
      S.hold_req = 0;
      S.resume = 0;
      S.why = W_ABORTED;
      S.step = ABORTING; S.t_step = now;
    } else if (code === 5 && !busyBatch) {              // Reset: acknowledge and clear the queue
      // The reservation stays: the fermenter of this brew day still takes its second brew.
      S.queue = 0; S.why = 0; S.resume = 0;
      clearAlarms();
      if (S.st !== IDLE) { to(IDLE, 0, 0); }
      if (P.state === P_COMPLETE || P.state === P_ABORTED) { await plcCmd(C_RESET); }
    }
  }

  function restart() {
    if (!P.ok) { S.why = W_LINK; return; }              // nothing to restart without the PLC
    if (anyLock()) { S.why = W_ENTRY_HOLD; return; }    // not into an occupied vessel
    S.alm_timeout = 0; S.alm_plc = 0; S.why = 0;
    const r = S.resume;
    if (r === PREP || r === FVWAIT || r === RESET) {
      to(RUNNING, r);
      return;
    }
    switch (P.state) {
      case P_HOLDING: case P_HELD: case P_RESTARTING: S.step = RESTARTING; S.t_step = now; break;
      case P_RUNNING: to(RUNNING, RUN); break;
      case P_COMPLETE: to(RUNNING, RESET); break;
      case P_ABORTED: to(HELD_ST, ABORT_RESET); S.why = W_PLC_ABORT; break;
      default: to(RUNNING, PREP); break;                // Idle: the phase starts over
    }
  }

  // ================================================================ start
  function startRefusal() {
    if (S.st === ABORTED) { return W_NEEDS_RESET; }
    if (!P.ok) { return W_NO_LINK; }
    if (P.state !== P_IDLE) { return W_NOT_IDLE; }
    if (anyLock()) { return W_LOCKOUT; }
    if (!chooseFv()) { return W_START_NOFV; }
    return 0;
  }

  async function startIfQueued() {
    if (S.queue <= 0) {
      G.refuseT = 0; S.alm_refused = 0;
      if (S.why >= W_NOT_IDLE) { S.why = 0; }            // the brew it refused was withdrawn
      return;
    }
    const why = startRefusal();
    if (why) {
      S.why = why;
      if (!G.refuseT) { G.refuseT = now; }
      if (now - G.refuseT >= T.refuse_grace_s) { S.alm_refused = 1; }
      return;
    }
    G.refuseT = 0; S.alm_refused = 0;
    S.queue -= 1;
    S.number += 1;
    S.seq_ix = 0; S.hold_req = 0; S.resume = 0;
    S.t_batch = now; startClock();
    to(RUNNING, PREP, 0);
    log('batch ' + S.number + ' starts, queue ' + S.queue);
  }

  // ================================================================ sequence
  async function runStep() {
    const ph = SEQ[S.seq_ix];
    if (!ph && S.step !== ABORTING && S.step !== ABORT_RESET) {
      fault(W_HANDSHAKE, 'alm_engine', PREP);
      return;
    }
    // A Hold request is taken where nothing is running, or by holding the PLC phase.
    if (S.hold_req && S.st === RUNNING) {
      if (S.step === PREP || S.step === FVWAIT || S.step === RESET || (S.step === START && !stored())) {
        hold(W_OPERATOR, S.step);
        return;
      }
      if (S.step === RUN && P.state === P_RUNNING) {
        S.hold_req = 0; S.resume = RUN;
        await plcCmd(C_HOLD);
        to(HELD_ST, HOLDING, W_OPERATOR);
        return;
      }
    }
    switch (S.step) {
      case PREP: await prep(ph); break;
      case FVWAIT: await fvWait(); break;
      case START: await startPhase(ph); break;
      case RUN: await runPhase(ph); break;
      case RESET: await resetPhase(); break;
      case HOLDING: await holding(); break;
      case RESTARTING: await restarting(); break;
      case ABORTING: await aborting(); break;
      case ABORT_RESET: await abortReset(); break;
      default: break;                                   // HELD: wait for the operator
    }
  }

  async function prep(ph) {
    if (anyLock()) { hold(W_ENTRY_HOLD, PREP); return; }
    // [tag, value, how far a read-back may be off: the setpoints are scaled floats]
    const want = [
      ['plc_param', ph.param, 0], ['plc_phase', ph.n, 0], ['sp_hlt', ph.hlt, 0.15],
      ['sp_mlt', ph.mlt, 0.15], ['sp_ko', ph.ko, 0.15], ['plc_batch', S.number % 65536, 0],
    ];
    let ready = true;
    for (const [key, value, tolerance] of want) {
      const have = num(get(key));
      if (have === null || Math.abs(have - value) > tolerance) {
        ready = false;
        await put(key, value);
      }
    }
    if (ready) {
      startClock();
      if (ph.n === 9) {
        to(RUNNING, FVWAIT);
        await fvWait();                                 // so the wait and its reason show at once
      } else {
        to(RUNNING, START);
      }
    } else if (now - S.t_step > T.prep_s) {
      fault(W_HANDSHAKE, 'alm_plc', PREP);
    }
  }

  async function fvWait() {
    if (anyLock()) { hold(W_ENTRY_HOLD, FVWAIT); return; }
    const n = chooseFv();
    if (n) {
      if (n !== S.fv) { log('fermenter FV-10' + n + ' reserved for batch ' + S.number); }
      // An empty fermenter has no brew yet, also when it is the one of the last brew day.
      if (n !== S.fv || fvEmpty(n)) { S.fv = n; S.fv_brews = 0; S.t_fv = now; }
      await selectInlet(n);
      if (fvOpen(n)) {
        S.alm_nofv = 0; S.why = 0;
        startClock();
        to(RUNNING, START);
        return;
      }
    }
    S.why = n ? W_INLET : W_NOFV;
    if (now - S.t_step >= T.nofv_alarm_s) { S.alm_nofv = 1; }
  }

  function fvEmpty(n) {
    const extract = num(get('fv' + n + '_extract'));
    return extract !== null && extract < T.empty_plato;
  }
  // plc-cellar's word that the vessel may take wort: cleaned, the CIP line off it, nobody
  // in it, and empty or still fermenting.
  function fvReady(n) { return flag(get('fv' + n + '_ready')) === true; }
  function fvOpen(n) { return flag(get('fv' + n + '_open')) === true; }

  // An empty fermenter that plc-cellar reports ready, or the one this brew day already
  // fills: the day's second brew goes in on top, and so does the rest of this brew when its
  // knockout has to start over (plc-brewhouse restarted in it).
  function chooseFv() {
    if (S.fv > 0 && fvReady(S.fv)) {
      const ours = S.fv_brews > 0 || S.t_fv >= S.t_batch;
      const filling = ours && S.fv_brews < T.brews_per_fv && S.t_fv > 0
        && now - S.t_fv < T.fv_reserve_s;
      if (fvEmpty(S.fv) || filling) { return S.fv; }
    }
    for (let n = 1; n <= CFG.fermenters; n += 1) {
      if (fvEmpty(n) && fvReady(n)) { return n; }
    }
    return 0;
  }

  async function selectInlet(n) {
    G.sel = n;
    if (num(get('ko_sel')) !== n) { await put('ko_sel', n); }
  }

  // The selection at plc-cellar while the knockout runs, and its end. A plc-cellar that
  // restarted has none, so it is written again. When the reserved fermenter may not take
  // wort any more, the operator may send the rest of the brew to another that may, and that
  // was empty: a full one that still ferments is ready for wort too, and has no room for it.
  // Outside a knockout the selection is the operator's: only our own is cleared.
  async function inletSelection() {
    const ph = SEQ[S.seq_ix];
    const sel = num(get('ko_sel'));
    const knockout = (S.st === RUNNING || S.st === HELD_ST) && ph && ph.n === 9 && S.fv > 0;
    // What was empty before its inlet could open: wort is in it a second later.
    for (let n = 1; n <= CFG.fermenters; n += 1) {
      const known = sel !== null && num(get('fv' + n + '_extract')) !== null;
      if (known && (sel !== n || !(n in G.empty))) { G.empty[n] = fvEmpty(n); }
    }
    if (knockout && sel === S.fv) { G.sel = sel; }      // ours, also after a restart of FUXA
    // The inlet stays open until the finished phase is reset: the pump stops first.
    if (knockout) {
      if (S.step === START || S.step === RUN || S.step === HOLDING || S.step === RESTARTING) {
        if (sel > 0 && sel !== S.fv && !fvReady(S.fv) && fvReady(sel) && G.empty[sel]) {
          log('batch ' + S.number + ' goes on into FV-10' + sel + ', which the operator selected');
          S.fv = sel; S.fv_brews = 0; S.t_fv = now;
        }
        await selectInlet(S.fv);
      }
      return;
    }
    if (G.sel && sel !== null) {
      if (sel === G.sel) { await put('ko_sel', 0); } else { G.sel = 0; }
    }
  }

  // FUXA writes restored tags to its disk about every 5 s, and not when it stops. A Start
  // or a Reset goes to the PLC only when the step that sends it is on the disk: a FUXA
  // stopped just after it comes back to a step that fits what the PLC did, and does not
  // run a finished phase again or go on with an aborted batch.
  function stored() { return now - S.t_step >= T.store_s; }

  // A Start shows here only 2 to 4 s after it was written (the driver's sampling,
  // publishing, and polling), so an Idle PLC may already run the phase.
  function startUnderWay() {
    return G.cmdCode === C_START && Date.now() - G.cmdT < 2 * T.retry_s * 1000;
  }

  async function startPhase(ph) {
    // Any state but Idle: the PLC took a Start. runPhase() goes on from there, also when
    // the phase was held or aborted before it was seen to run.
    if (P.state !== P_IDLE) { to(RUNNING, RUN); return; }
    if (anyLock()) {
      if (startUnderWay()) { return; }                  // the PLC may run this phase
      hold(W_ENTRY_HOLD, PREP);
      return;
    }
    if (!stored()) { return; }
    await plcCmd(C_START);
    if (now - S.t_step > T.handshake_s) { fault(W_HANDSHAKE, 'alm_plc', PREP); }
  }

  /** Add up how long this phase has stood without power, s. In an outage nothing mills,
   *  pumps, or heats, and in the load shed after it the boiler has no feeder: the phase's
   *  clock stands for as long, and not longer. The account is in tags: `t_dark` is the last
   *  tick without power, so that an engine that starts again in the outage counts the time
   *  it was away too. While plc-power does not answer, the power is what it was. Every tick
   *  of a batch counts, also one without the brewhouse PLC or in a hold: the PLC's phase may
   *  run on, and its clock with it. A plant with no power PLC has no signal of an outage. */
  function countDark() {
    if (!NAMES.service) { return; }
    const service = flag(get('service')), shed = flag(get('shed'));
    const unread = service === null || shed === null;
    if (S.t_dark > 0) { S.dark_s += Math.max(now - S.t_dark, 0); }
    S.t_dark = service === false || shed === true || (unread && S.t_dark > 0) ? now : 0;
  }

  async function runPhase(ph) {
    switch (P.state) {
      case P_COMPLETE:
        to(RUNNING, RESET);
        break;
      case P_RUNNING:
        {
          const dark = S.dark_s;
          // The time without power has a limit of its own: mash or wort that stood for
          // hours is for the brewer to judge, and a power signal that somebody holds at
          // "no power" must not turn the time limit off.
          const why = dark > T.dark_max_s ? W_POWER
            : (now - S.t_phase - dark > ph.timeout_s ? W_TIMEOUT : 0);
          if (why) {
            // An alarm and a held batch: the PLC phase goes to Held (every phase
            // output off) and the operator decides.
            log(ph.label + (why === W_POWER ? ' stood without power for ' + dark + ' s'
              : ' did not complete in ' + ph.timeout_s + ' s and ' + dark + ' s without power'));
            S.alm_timeout = 1; S.resume = RUN;
            await plcCmd(C_HOLD);
            to(HELD_ST, HOLDING, why);
          } else if (ph.n === 9) {
            S.why = fvOpen(S.fv) ? 0 : W_INLET;           // the wort waits in the kettle
          }
        }
        break;
      case P_HOLDING: case P_HELD:
        // The program held it itself (an entry lockout) or someone else did.
        hold(lockM || lockK ? W_ENTRY_HOLD : W_PLC_HELD, RUN);
        break;
      case P_ABORTED:
        S.alm_plc = 1; to(RUNNING, ABORT_RESET, W_PLC_ABORT);
        break;
      case P_IDLE:
        fault(W_PLC_LOST, 'alm_plc', PREP);
        break;
      default:
        break;                                          // Restarting
    }
  }

  async function resetPhase() {
    switch (P.state) {
      case P_IDLE:
        advance();
        break;
      case P_COMPLETE: case P_ABORTED:
        if (stored()) { await plcCmd(C_RESET); }
        if (now - S.t_step > T.handshake_s) { fault(W_HANDSHAKE, 'alm_plc', RESET); }
        break;
      default:
        fault(W_HANDSHAKE, 'alm_plc', RESET);
        break;
    }
  }

  async function holding() {
    switch (P.state) {
      case P_HELD: S.step = HELD; S.t_step = now; break;
      case P_COMPLETE: S.resume = RESET; S.step = HELD; S.t_step = now; break;
      case P_RUNNING: await plcCmd(C_HOLD); break;
      case P_ABORTED: S.resume = RUN; S.step = HELD; S.t_step = now; break;
      case P_IDLE: S.resume = PREP; S.step = HELD; S.t_step = now; break;
      default: break;
    }
    if (S.step === HOLDING && now - S.t_step > T.handshake_s) {
      S.alm_plc = 1; S.resume = RUN; S.step = HELD; S.t_step = now;
    }
  }

  async function restarting() {
    switch (P.state) {
      case P_RUNNING:
        startClock(); to(RUNNING, RUN, 0);
        break;
      case P_COMPLETE:
        to(RUNNING, RESET, 0);
        break;
      case P_HOLDING: case P_HELD:
        if (anyLock()) { hold(W_ENTRY_HOLD, RUN); return; }
        await plcCmd(C_RESTART);
        break;
      case P_ABORTED:
        S.alm_plc = 1; to(RUNNING, ABORT_RESET, W_PLC_ABORT);
        return;
      case P_IDLE:
        to(RUNNING, PREP, 0);
        return;
      default:
        break;
    }
    if (S.step === RESTARTING && now - S.t_step > T.handshake_s) {
      fault(W_HANDSHAKE, 'alm_plc', RUN);
    }
  }

  async function aborting() {
    switch (P.state) {
      case P_RUNNING: case P_HOLDING: case P_HELD: case P_RESTARTING:
        await plcCmd(C_ABORT);
        break;
      case P_COMPLETE: case P_ABORTED:
        S.step = ABORT_RESET; S.t_step = now;
        return;
      default:                                          // Idle: nothing to abort
        // but wait for the phase that a Start may have begun
        if (startUnderWay()) { return; }
        finishAbort();
        return;
    }
    // Aborted means that the PLC is Idle, so an abort it does not take stays Aborting,
    // with the alarm, and is commanded again.
    if (now - S.t_step > T.handshake_s) { S.alm_plc = 1; }
  }

  async function abortReset() {
    if (P.state === P_IDLE) { finishAbort(); return; }
    if (plcActive()) { S.step = ABORTING; S.t_step = now; return; }
    if (stored()) { await plcCmd(C_RESET); }
    if (now - S.t_step > T.handshake_s) { S.alm_plc = 1; }
  }

  // ================================================================ output
  async function publish() {
    const ph = (S.st === RUNNING || S.st === HELD_ST) ? SEQ[S.seq_ix] : null;
    const waiting = S.st === RUNNING && S.step === FVWAIT ? 1 : 0;
    const id = S.number > 0 ? CFG.recipe.code + '-' + String(S.number).padStart(4, '0') : '';
    // The state as the operator should read it: a hold or an abort is under way
    // until the PLC has confirmed it.
    let stateText = STATE_TEXT[S.st] || '?';
    if (S.step === HOLDING) { stateText = 'Holding'; }
    if (S.step === RESTARTING) { stateText = 'Restarting'; }
    if (S.step === ABORTING || S.step === ABORT_RESET) { stateText = 'Aborting'; }
    let status = stateText;
    if (ph) {
      status = 'Batch ' + id + ' ' + stateText.toLowerCase() + ': ' + ph.label
        + ' (' + (S.seq_ix + 1) + ' of ' + SEQ.length + ')';
      if (S.step === RUN && S.t_phase) {
        status += ', ' + Math.max(0, Math.round((now - S.t_phase) / 60)) + ' min in the phase';
        if (S.dark_s >= 60) { status += ', ' + Math.round(S.dark_s / 60) + ' of them without power'; }
      }
    } else if (S.st === COMPLETE) {
      status = 'Batch ' + id + ' complete';
    } else if (S.st === ABORTED) {
      status = 'Batch ' + id + ' aborted';
    }
    // The state already says the operator's Abort; any other reason is worth showing.
    if (S.why && WHY_TEXT[S.why] && S.why !== W_ABORTED) {
      status += ' - ' + WHY_TEXT[S.why];
    } else if (S.step === 0 && plcActive()) {
      status += ' - the brewhouse PLC runs a phase outside a batch';
    }
    if (S.queue > 0) { status += ' [' + S.queue + ' queued]'; }
    if (!P.ok && P.stateRaw === null) { status += ' [no PLC link]'; }
    const iso = (s) => (s > 0 ? new Date(s * 1000).toISOString() : '');
    // The fermenter of this brew day; one that has taken its brews is shown as full
    // until the next knockout reserves another.
    let fvName = 'none';
    if (S.fv > 0) { fvName = 'FV-10' + S.fv + (S.fv_brews >= T.brews_per_fv ? ' (full)' : ''); }
    if (S.fv > 0 && ph && ph.n === 9) { fvName += fvOpen(S.fv) ? ', inlet open' : ', inlet shut'; }
    const out = {
      state_text: stateText, status, id, recipe: CFG.recipe.name,
      phase: ph ? ph.n : 0, phase_name: ph ? ph.label : '',
      plc_mirror: P.state === null ? -1 : P.state,
      wait: waiting, fv_name: fvName,
      start: iso(S.t_batch), phase_start: S.t_phase && ph ? iso(S.t_phase) : '',
      beat: now,
    };
    for (const k of PERSIST) {
      if (S[k] !== S0[k]) { await put(k, S[k]); }
    }
    for (const k of Object.keys(out)) {
      if (get(k) !== out[k]) { await put(k, out[k]); }
    }
  }
}

// ==================================================================== inputs
function resolveIds() {
  const ids = {};
  const lost = [];
  for (const key of Object.keys(NAMES)) {
    const id = $getTagId(NAMES[key]);
    if (id === null || id === undefined) { lost.push(NAMES[key]); } else { ids[key] = id; }
  }
  if (lost.length) {
    if (!G.logged.lost) {
      G.logged.lost = true;
      log('tags missing from the project, the engine does nothing: ' + lost.join(', '));
    }
    return false;
  }
  G.ids = ids;
  return true;
}

function readPlc() {
  const P = {
    stateRaw: num(get('plc_state')), cmd: num(get('plc_cmd')), requests: num(get('requests')),
    accepted: num(get('plc_accepted')), withdrawn: num(get('withdrawn')),
    lockM: flag(get('lock_mlt')), lockK: flag(get('lock_ktl')),
  };
  P.state = P.stateRaw;
  // The link is up while the brewhouse PLC answers with its state, its command, and the
  // entry permits. After a FUXA restart they need not arrive together, and a permit
  // without a value is neither a lockout nor the all-clear.
  P.ok = P.stateRaw !== null && P.cmd !== null && P.lockM !== null && P.lockK !== null;
  return P;
}
