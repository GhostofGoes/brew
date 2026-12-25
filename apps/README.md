# CherryMountain Brewery phenix apps

The topology's own phenix software
([DESIGN.md 16](../docs/DESIGN.md#16-new-and-extended-software)), one Python
package with three executables:

| Executable | What | README |
|---|---|---|
| `phenix-app-cherrymountain` | User app: validates the scenario against `topology/plant/plant.yaml`, renders and injects every per-host file, watches provisioning and plant KPIs, exports data at cleanup | [cherrymountain_apps/cherrymountain/README.md](cherrymountain_apps/cherrymountain/README.md) |
| `phenix-scorch-component-plantevent` | SCORCH component: posts operational events (batch, outage, genset exercise, chiller fault, CO2 release and leak, gas-detection failure or its dead battery, refrigerant leak, BESS thermal event, jam, CIP panel, weather step) to the sim-ctl event API | [cherrymountain_apps/plantevent/README.md](cherrymountain_apps/plantevent/README.md) |
| `phenix-scorch-component-undo` | SCORCH component: in `cleanup`, clears the `qos` impairments and stops the `pcap` captures of its run, which `phenix experiment scorch --cleanup` needs after a run is canceled | [cherrymountain_apps/undo/README.md](cherrymountain_apps/undo/README.md) |

All follow [sceptre-phenix-apps](https://github.com/sandialabs/sceptre-phenix-apps):
the app subclasses `AppBase` (stage on argv, experiment JSON on stdin, the
updated experiment on stdout, JSON logs on stderr), and the components
subclass `ComponentBase`, `plantevent` with a Pydantic `metadata_model`.

## Layout

```text
apps/
├── Dockerfile                 phenix image with the executables
├── pyproject.toml             package, entry points, ruff, mypy, pytest
└── cherrymountain_apps/
    ├── simctl.py              event API client and cc tunnel lookup (shared)
    ├── cherrymountain/        the app: metadata, validation, render, soh, kpi
    │   ├── brand.py           which brand file goes where on a FUXA or Grafana host
    │   ├── templates/         scripts, systemd units, .desktop, Mako configs
    │   └── tests/             stage tests on the recorded ci experiment
    ├── plantevent/            the SCORCH component that posts events, and its tests
    └── undo/                  the SCORCH component for `cleanup`, and its tests
```

The scripts, units, and `.desktop` file in `templates/` are plain files, so the
repository's shellcheck, `systemd-analyze`, and `desktop-file-validate` hooks
check them as they are injected. Values reach them through rendered
`/etc/default/*` files.

## Build the phenix image

```shell
docker build -t cherrymountain-phenix apps
```

By default the image is `FROM` the upstream release
`ghcr.io/sandialabs/sceptre-phenix/phenix:v2026.12.02`, pinned by digest. It already
has phenix-apps and every dependency, so the package installs with `--no-deps`.
DESIGN.md 16 runs the range on the phenix fork, built with the forked
sceptre-phenix-apps (`APPS_REPO`, `APPS_BRANCH`). The image that the fork publishes
has the phenix-apps of sandialabs' `main` instead, so it does not replace this build.
Build the image first, then name it with the `PHENIX_IMAGE` build argument
(a locally built image has no registry digest to pin):

```shell
docker build --build-arg PHENIX_IMAGE=phenix:cherrymountain \
  -t cherrymountain-phenix apps
```

[tests/integration/phenix_image.sh](../tests/integration/phenix_image.sh) builds the
image and runs the app's `configure` and `pre-start` stages in it, on the default base
or on the one in `PHENIX_IMAGE`. The phenix image workflow runs it for each change of
`apps/`. [USER_GUIDE.md](../USER_GUIDE.md) has the whole sequence. The package needs
nothing from the fork: where the fork has a helper upstream lacks
(`utils.is_headnode`), the package falls back.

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
the FUXA builder from this repository, and run the app's stages on two recorded
experiments, `cherrymountain_apps/cherrymountain/tests/fixtures/experiment-ci.json`
and `experiment-full.json`. After a change to a ci or full topology or scenario
file in `topology/phenix-configs/`, to `topology/phenix-ci.yml`, or to `topology/phenix.yml`,
re-record both:

```shell
python3 -I cherrymountain_apps/cherrymountain/tests/build_fixtures.py
```

## Contracts with the rest of the topology

- **Scenario order:** `ot-sim`, `cherrymountain`, `helics`; and, where the scenario
  has one, `mirror` before `cherrymountain`, so the mirror's GRE ports are recorded
  when this app's post-start sets `df_default=false` on them.
- **Event API** (cherrymountain_sim on sim-ctl, guest port 8081):
  `GET /api/v1/health`, `POST /api/v1/events` (`{"event": <kind>, ...}`), and
  `GET /api/v1/kpis` (see `cherrymountain/kpi.py` for the fields).
- **Program ZIPs:** `topology/phenix-injects/openplc/<program>.zip` for ci and
  `topology/phenix-injects/openplc/<variant>/<program>.zip` for full and lite; an OPC UA
  PLC also needs its compile's `debug_map.json` inside the ZIP.
- **BBMD:** the topology injects `cm-bbmd.service` and its settings from
  `topology/phenix-injects/bbmd/`; the app only checks the BBMD hosts.
