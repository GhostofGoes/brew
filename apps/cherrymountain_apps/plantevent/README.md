# plantevent Component

SCORCH component that injects operational events into the CherryMountain
Brewery simulation through the sim-ctl event API
([DESIGN.md 9.5](../../../docs/DESIGN.md#95-scenario-events-and-ground-truth),
[15.6](../../../docs/DESIGN.md#156-scorch-pipelines)).

```
type:   plantevent
exe:    phenix-scorch-component-plantevent
stages: configure, start, stop, cleanup
```

Every stage it is listed in does the same thing: wait until the simulation
runs, then post each entry of `events`, in order. For events at different points of a
run, define one `plantevent` component per point (see the examples).

## What you get

In the component's run folder
(`<files>/scorch/run-<run index>/<component name>/loop-<loop>-count-<count>/`):

```
plantevent_<stage>.json     each event posted: time, request body, and the API's reply
                            (also when a later event failed the stage)
<stage>-<UTC time>.json     the SCORCH status file (logs, and the error on failure)
```

## Before you start

- sim-ctl runs the event API on port 8081 (`cherrymountain_sim`), and its
  topology node carries the autotunnel entry `"18080:8081"`
  (`phenix/startup-autotunnel`).
- **The host port is not 18080.** 18080 is the forward's source port: the
  port `phenix-tunneler` opens on the machine of a user who runs it
  (`phenix-tunneler serve http://<phenix host>:3000`), from where the traffic
  goes through `phenix ui` to the tunnel. On the phenix host itself, minimega
  listens on a random port in
  50000-64999 and picks a new one whenever the tunnel is re-created. The
  component runs on the phenix host, so it looks the port up at the start of every stage with
  `cc tunnel list sim-ctl` (the row with `dst 127.0.0.1` and `dst port 8081`)
  and connects to it on the minimega host that serves sim-ctl (127.0.0.1 on the
  headnode). It never assumes a fixed port.
- phenix's `GET /experiments/{exp}/vms/{vm}/forwards` cannot replace that
  lookup: its `srcPort` is the annotation label, and the host port is not in
  the reply.
- phenix opens the tunnel once, when `phenix ui` starts the experiment
  (`workflow apply` or the phenix page). There is none for an experiment that
  `phenix experiment start` started, or after sim-ctl restarted. With
  `create_tunnel: true` (the default) the
  component then opens one itself, the same way phenix does
  (`cc tunnel sim-ctl <random port> 127.0.0.1 8081`), and later stages reuse it.

## Metadata

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `sim_ctl.hostname` | hostname | no | `sim-ctl` | VM that runs the event API |
| `sim_ctl.port` | port | no | `8081` | The API's port inside the VM |
| `sim_ctl.url` | URL | no | | Send to this URL instead of looking up the tunnel (for example a host-side relay) |
| `sim_ctl.create_tunnel` | bool | no | `true` | Open a cc tunnel when none exists |
| `sim_ctl.timeout` | seconds | no | `10` | Time to wait for each request |
| `events` | list | yes | | Events to post, in order. At least one |
| `interval` | seconds | no | `0` | Pause between two events |
| `check_health` | bool | no | `true` | Before the first event, wait until `GET /api/v1/health` reports `status: ok`. The API also accepts events while the simulation has not started or has stopped, so without this check the stage passes and nothing happens in the plant |
| `health_timeout` | seconds | no | `60` | How long `check_health` waits. Then the stage fails with the last status and posts nothing |

Events (`event` selects the kind). A `duration` is in seconds, more than 0 and
at most 86400 (one day); only `weather-step` takes 0. These are the API's own
limits, so a value it would refuse fails before the first event goes out:

| `event` | Fields | Meaning |
|---|---|---|
| `start-batch` | `recipe` (default `fire-of-the-phenix`), `brews` (1-4, default 2: brews queued back to back), `batch_id` | Start a brew day. With no PLC writing, the brewhouse autopilot runs the brews; with plc-brewhouse in control the request is counted at the brewhouse panel and the FUXA batch engine on scada-fuxa starts them (a request made while FUXA is down waits at the panel until it is back) |
| `withdraw-batch` | `batch_id` (required) | Take back the brews of the `start-batch` with this `batch_id` that have not started. A brew that runs is finished: an abort would dump it. Post it in `stop` and in `cleanup`; the second one changes nothing |
| `utility-breaker` | `action`: `open` or `close` (required) | Utility outage and restoration |
| `genset-exercise` | `action`: `start` (default) or `stop`, `load_bank_kw` (0-100, default 0), `duration` under load (default 1800 s, the NFPA 110 monthly minimum) | Exercise the standby genset under load; the run goes into the genset test log and the 40 CFR 60.4211(f) test hours |
| `chiller-fault` | `compressor` (1 or 2, default 1), `action`: `fail` (default) or `clear` | Glycol chiller compressor fault |
| `co2-release` | `fv` (`FV-101` to `FV-104`, `BBT-201`, or `BBT-202`; required), `rate`: `low`, `medium`, `high` (default), `duration` (default 600 s) | CO2 release into the cellar |
| `jam` | `machine` (`rinser`, `filler`, `coder`, `labeler` (default), `packer`, `kegger`; `depalletizer` and `capper` are accepted and jam the rinser and the filler), `duration` (default 300 s) | Packaging jam |
| `weather-step` | `delta_f` (-60 to 60, required), `duration` (default 0: hold) | Step the outside temperature |
| `cip-panel` | `circuit`: `bh`, `fv101` .. `fv104`, `bbt201`, `bbt202`, or `none` (required) | Swing the CIP panel onto a circuit, as a cellar worker would before a CIP run. A cellar vessel takes no wort, beer, or hops until the line is swung away from it (`none`) |
| `co2-leak` | `zone`: `tank`, `filler`, or `draft` (required), `rate`: `low`, `medium`, `high` (default), `duration` (default 600 s) | CO2 leak on the supply piping at the bulk tank, the filler, or the cold room and draft system; at 30,000 ppm the supply shutoff closes the bulk valve and the leak stops. At `high`, the bulk tank and the cold room get there within about three minutes. The filler area is a large hall and needs about 19 minutes, so give it a `duration` of 1800. A `low` leak stays in tier 1 |
| `gas-detection` | `action`: `fail` (default), `restore`, `battery-fail`, or `battery-restore` | Fail the gas-detection panel: both relays drop (carbonation inhibited, CO2 supply shut off). `battery-fail` kills only its standby battery: the panel works, with its trouble signal on, until EP-1 loses power, and then both relays drop, also for the 10 s of a transfer to the genset (at once, if EP-1 has no power). An operator has to reset the CO2 supply after each such loss. `battery-restore` fits a new, empty battery, which EP-1 charges. `restore` does not repair the battery, nor `battery-restore` the panel |
| `refrigerant-leak` | `action`: `leak` (default), `repair`, or `recharge`; `rate`: `low`, `medium` (default), `high` | Chiller refrigerant leak; `recharge` tops it off and writes the charge record with its leak rate |
| `bess-thermal` | `action`: `start` (default) or `clear` | A BESS cell heats toward thermal runaway: the BMS trips the PCS, then the off-gas detector alarms |

Each event is posted as JSON to `POST /api/v1/events`, with the fields above
as keys (for example `{"event": "co2-release", "fv": "FV-102", "rate":
"high", "duration": 600.0}`).

## Examples

A brew day: ask for two brews when the run starts, and take back what has not started
when it ends or is canceled.

```yaml
components:
  - name: start-brew
    type: plantevent
    metadata:
      events:
        - event: start-batch
          recipe: fire-of-the-phenix
          batch_id: brew-day
  - name: withdraw-brew
    type: plantevent
    metadata:
      events:
        - event: withdraw-batch
          batch_id: brew-day
runs:
  - configure: []
    start: [start-brew]
    stop: [withdraw-brew]
    cleanup: [withdraw-brew]
```

A utility outage: open the breaker at the start, close it at the stop. phenix runs
no `stop` component after a run is canceled, so the breaker is also closed in
`cleanup`, which `phenix experiment scorch --cleanup` runs alone. To close a closed
breaker changes nothing.

```yaml
components:
  - name: outage-open
    type: plantevent
    metadata:
      events:
        - event: utility-breaker
          action: open
  - name: outage-close
    type: plantevent
    metadata:
      events:
        - event: utility-breaker
          action: close
runs:
  - configure: []
    start: [outage-open]
    stop: [outage-close]
    cleanup: [outage-close]
```

An outage ten minutes after the battery of the CO2 detection panel died. The CO2 supply
shuts off, and it stays shut off until an operator resets it. `outage-end` ends both
faults. Run 5 (`detection-battery`) of the full scenario is such an outage, with checks.

```yaml
components:
  - name: outage-dead-battery
    type: plantevent
    metadata:
      interval: 600
      events:
        - event: gas-detection
          action: battery-fail
        - event: utility-breaker
          action: open
  - name: outage-end
    type: plantevent
    metadata:
      events:
        - event: gas-detection
          action: battery-restore
        - event: utility-breaker
          action: close
runs:
  - configure: []
    start: [outage-dead-battery]
    stop: [outage-end]
    cleanup: [outage-end]
```

A monthly genset exercise with a 30 kW load bank (NFPA 110 asks for 30 % of
the 100 kW nameplate for 30 minutes; DESIGN.md 7.3).

```yaml
components:
  - name: genset-exercise
    type: plantevent
    metadata:
      events:
        - event: genset-exercise
          load_bank_kw: 30
          duration: 1800
runs:
  - configure: []
    start: [genset-exercise]
    stop: []
    cleanup: []
```

A cellar CO2 leak during a heat wave, through a fixed relay instead of the
tunnel lookup.

```yaml
components:
  - name: co2-leak
    type: plantevent
    metadata:
      sim_ctl:
        url: http://127.0.0.1:18080
        timeout: 5
      interval: 30
      events:
        - event: weather-step
          delta_f: 15
        - event: co2-release
          fv: FV-102
          rate: high
          duration: 900
runs:
  - configure: []
    start: [co2-leak]
    stop: []
    cleanup: []
```

To check a config before an experiment: `phenix-scorch-validate scenario.yaml`
(it checks the SCORCH structure; the event fields are checked when the stage
runs).

## Troubleshooting

| Error | Cause and fix |
|---|---|
| `no cc tunnel to sim-ctl:8081; is the VM's C2 client active, and does sim-ctl carry a phenix/startup-autotunnel entry for port 8081?` | `create_tunnel: false` and no tunnel exists. Wait for sim-ctl's C2 client, add the autotunnel entry, or allow the component to create the tunnel. |
| `sim-ctl has no active C2 client, so no cc tunnel can reach it` | sim-ctl has not booted or miniccc is not running. Check `cc clients`. |
| `no event was posted: after 60 s of waiting, GET /api/v1/health: ConnectionError` | The tunnel exists but nothing listens on port 8081 in sim-ctl. Check the event API service there. |
| `no event was posted: after 60 s of waiting, the simulation is starting` | The HELICS federation has not started: the broker still waits for a federate. Check the federates on the `sim-*` hosts, and raise `health_timeout` when they only need more time. |
| `... the simulation is stalled, its last step was 73.5 s ago`, or `... is degraded, nothing comes from building` | The simulation, or the named part of it, has stopped: see [sim/README.md](../../../sim/README.md). `check_health: false` posts anyway. |
| `POST /api/v1/events: HTTP 400 (<reason>)` | The API refused the event, and the text in parentheses is its reason. The events before it are in `plantevent_<stage>.json`. |
| `events.0: Input tag 'outage' found using 'event' does not match any of the expected tags` | Unknown event kind. Use one from the table above. |
| warning `metadata warning for component '<name>': events.0.fvv: unknown key, ignored` | A misspelled field; it is not sent. Fix the key. |

## Limitations

- The event API is part of `cherrymountain_sim` (the weather federate on
  sim-ctl serves it); the ci variant has no weather federate and so no API.
- A tunnel the component creates stays open until sim-ctl's C2 client goes.
- Each event is posted once; only the health check before the first one is
  repeated. Use SCORCH `loop` with `replace`
  to repeat or randomize them.
