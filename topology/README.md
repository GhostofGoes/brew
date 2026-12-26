# The topology directory

This directory is the CherryMountain Brewery range as phenix reads it. On a
phenix host it is `/phenix/topologies/cherrymountain-brewery`, and it holds
everything that a running range needs from this repository. The
[user guide](../USER_GUIDE.md) has the whole procedure; the short form is:

```shell
git clone https://github.com/GhostofGoes/brew.git /phenix/brew
git -C /phenix/brew lfs pull
mkdir -p /phenix/topologies
ln -s ../brew/topology /phenix/topologies/cherrymountain-brewery
docker exec phenix phenix workflow apply cherrymountain-brewery
```

The clone must be under `/phenix`, because the phenix container sees only that
part of the host. A copy of this directory at the same path works too. The
directory's name on the host is the name of the full variant's experiment, so
do not apply it as `topology`.

## Contents

| Path | Contents | Read by |
|---|---|---|
| `phenix.yml`, `phenix-lite.yml`, `phenix-ci.yml` | The workflow of each variant (full, lite, ci) | `phenix workflow apply` |
| `phenix-site-<code>.yml`, `phenix-wan.yml` | The workflow of each site of the fleet (`fr`, `ep`, `cs`, `fc`) and of the WAN between the sites. None of them has run yet ([The multi-site variant](../USER_GUIDE.md#the-multi-site-variant-fleet)) | `phenix workflow apply` |
| `phenix-configs/` | The topologies and scenarios | `phenix workflow apply` |
| `phenix-injects/` | The files that go onto the VMs. phenix copies the directory to `/phenix/injects/<name>` | `phenix workflow apply`, the `cherrymountain` app |
| `plant/` | `plant.yaml`, the plant model, `sites.yaml`, the sites of the fleet, and the plantgen output for each variant and each site | The `cherrymountain` app |
| `wan/` | `wan.yaml`, the model of the WAN between the sites. `tools/wangen/` at the repository root writes the WAN's topology, scenario, and workflow from it | The `cherrymountain` app, for the tunnels of a site |
| `tools/plantgen/` | The generator that writes `plant/generated/` ([README](tools/plantgen/README.md)) | The `cherrymountain` app, which loads the plant model with it |
| `fuxa/` | The builder of the FUXA projects, and the projects ([README](fuxa/README.md)) | The `cherrymountain` app, which builds each FUXA host's project |
| `recipes/` | The recipe that the batch engine and the simulation brew, in BeerJSON | The FUXA builder, plantgen |

The `cherrymountain` app reads its part when an experiment starts, from the
`sourceDir` of its metadata
([its README](https://github.com/GhostofGoes/sceptre-phenix-apps/blob/feat-cherrymountain-apps/src/python/phenix_apps/apps/cherrymountain/README.md#inputs-it-reads)).
So nothing here can read a file from outside this directory when the range
runs. The tests and the generators can: `sync.py` at the repository root
copies the generated files and the brand into `phenix-injects/`, and the
scripts in `plc/` build the PLC program archives there.

The other parts of the range are not in this directory, because a phenix host
gets them in another way: the phenix container installs the app from `apps/`,
the image `cm-sim` installs `sim/` and `viz/` from GitHub, and the images
themselves are pulled from the registry or built from the configs in
[`images/`](../images/README.md).
[The repository's README](../README.md#what-exists) lists every directory.
