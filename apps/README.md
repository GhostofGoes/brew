# CherryMountain Brewery phenix apps

The topology's own phenix software
([DESIGN.md 16](../docs/development/software.md)), one Python
package with two executables:

| Executable | What | README |
|---|---|---|
| `phenix-app-cherrymountain` | User app: validates the scenario against `topology/plant/plant.yaml`, renders and injects every per-host file, watches provisioning and plant KPIs, exports data at cleanup | [cherrymountain_apps/cherrymountain/README.md](cherrymountain_apps/cherrymountain/README.md) |
| `phenix-scorch-component-plantevent` | SCORCH component: posts operational events (batch, outage, genset exercise, chiller fault, CO2 release and leak, gas-detection failure or its dead battery, refrigerant leak, BESS thermal event, jam, CIP panel, weather step) to the sim-ctl event API | [cherrymountain_apps/plantevent/README.md](cherrymountain_apps/plantevent/README.md) |

Both follow [sceptre-phenix-apps](https://github.com/sandialabs/sceptre-phenix-apps):
the app subclasses `AppBase` (stage on argv, experiment JSON on stdin, the
updated experiment on stdout, JSON logs on stderr), and the component
subclasses `ComponentBase` with a Pydantic `metadata_model`.

## Layout

```text
apps/
├── Dockerfile                 phenix image with the executables
├── pyproject.toml             package, entry points, ruff, pytest
└── cherrymountain_apps/
    ├── simctl.py              event API client and cc tunnel lookup (shared)
    ├── cherrymountain/        the app: metadata, validation, render, soh, kpi
    │   ├── brand.py           which brand file goes where on a FUXA or Grafana host
    │   ├── templates/         scripts, systemd units, .desktop, Mako configs
    │   └── tests/             stage tests on the recorded ci experiment
    └── plantevent/            the SCORCH component that posts events, and the tests of the scenario's runs
```

The scripts, units, and `.desktop` file in `templates/` are plain files, so the
repository's shellcheck, `systemd-analyze`, and `desktop-file-validate` hooks
check them as they are injected. Values reach them through rendered
`/etc/default/*` files.

## Build the phenix image

```shell
docker build -t cherrymountain-phenix apps
```

The image is `FROM` the image that the branch `brew` of the phenix fork publishes,
pinned by digest ([DESIGN.md 16](../docs/development/software.md)). It
already has the fork's phenix-apps and every dependency, so the package installs with
`--no-deps`. The `PHENIX_IMAGE` build argument names another base:

```shell
docker build --build-arg PHENIX_IMAGE=<image> -t cherrymountain-phenix apps
```

[tests/integration/phenix_image.sh](../tests/integration/phenix_image.sh) builds the
image and runs the app's `configure` and `pre-start` stages in it, on the default base
or on the one in `PHENIX_IMAGE`. The phenix image workflow runs it for each change of
`apps/`. [USER_GUIDE.md](../docs/get-started/index.md) has the whole sequence. The Python code of
the package needs nothing from the forks: where the fork has a helper that upstream
lacks (`utils.is_headnode`), the package falls back. The scenarios do need them: `qos`
and `pcap` have to undo a run in its `cleanup` stage, and the `mirror` app has to make
its ports with `df_default=false`.

## Develop and test

Python 3.12, with phenix-apps installed from a checkout (it is not on PyPI):

```shell
python3.12 -m venv .venv && . .venv/bin/activate
pip install /path/to/sceptre-phenix-apps/src/python
pip install -e 'apps[test,dev]'
cd apps
python -m pytest
ruff check .
```

The tests read plant.yaml, the plantgen output, the program ZIPs (Git LFS), and
the FUXA builder from this repository, and run the app's stages on three recorded
experiments, `cherrymountain_apps/cherrymountain/tests/fixtures/experiment-ci.json`,
`experiment-ferrofire.json`, and `experiment-full.json`. After a change to a ci,
ferrofire, or full topology or scenario file in `topology/phenix-configs/`, to
`topology/phenix-ci.yml`, to `topology/phenix-ferrofire.yml`, or to `topology/phenix.yml`,
re-record them:

```shell
python3 -I cherrymountain_apps/cherrymountain/tests/build_fixtures.py
```

## Contracts with the rest of the topology

- **Scenario order:** `ot-sim`, `cherrymountain`, `helics`. A site of the fleet has no
  `helics` app, because the `cherrymountain` app starts its broker
  ([A site of the fleet](cherrymountain_apps/cherrymountain/README.md#a-site-of-the-fleet)).
- **Event API** (cherrymountain_sim on sim-ctl, guest port 8081):
  `GET /api/v1/health`, `POST /api/v1/events` (`{"event": <kind>, ...}`), and
  `GET /api/v1/kpis` (see `cherrymountain/kpi.py` for the fields).
- **Program ZIPs:** `topology/phenix-injects/openplc/<program>.zip` for ci and
  `topology/phenix-injects/openplc/<variant>/<program>.zip` for full and lite; an OPC UA
  PLC also needs its compile's `debug_map.json` inside the ZIP.
- **BBMD:** the topology injects `cm-bbmd.service` and its settings from
  `topology/phenix-injects/bbmd/`; the app only checks the BBMD hosts.
