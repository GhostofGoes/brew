---
description: Create and start the experiment with one phenix workflow apply command, and the rules that keep a second apply from surprising you.
tags:
  - role:range-builder
  - component:phenix
---

# Start the range

One command does the whole job. `phenix workflow apply` stores every config in
`topology/phenix-configs/` and copies `topology/phenix-injects/` to `/phenix/injects/<name>`.
Then it creates and starts the experiment.

**Start with `ci`**, even if you're headed for `full`. The first line (`-n`) only examines the
files and changes nothing:

```shell
cd /phenix
T=cherrymountain-brewery    # phenix looks the name up under /phenix/topologies
docker exec phenix phenix workflow apply -n -b cherrymountain-ci -c phenix-ci.yml $T
docker exec phenix phenix workflow apply    -b cherrymountain-ci -c phenix-ci.yml $T
```

When `ci` works, stop it and start a larger variant. Use the same shell, or set `T` again:

=== "lite"

    ```shell
    docker exec phenix phenix experiment stop cherrymountain-ci
    docker exec phenix phenix workflow apply -b cherrymountain-lite -c phenix-lite.yml $T
    ```

=== "full"

    ```shell
    docker exec phenix phenix experiment stop cherrymountain-ci
    docker exec phenix phenix workflow apply $T
    ```

The experiment gets its name from the variant, and you'll type that name a lot:

| Variant | Experiment name |
|---|---|
| `ci` | `cherrymountain-ci` |
| `lite` | `cherrymountain-lite` |
| `full` | `cherrymountain-brewery` |

## Rules for the apply

- **Use `workflow apply`, not `phenix experiment create`.** The configs find their injected
  files through a name that only the workflow fills in.
- To apply again over a running experiment, add `-f`. An apply over a stopped experiment
  updates it and starts it.
- Read the output. A missing image stops the start: phenix names the VM and the file, and the
  experiment stays stopped. Pull the image and apply again. The dry run (`-n`) doesn't look for
  the images.
- To run `full` without Kali Purple, add the `--set` option from
  [Running full on a smaller host](variants.md#running-full-on-a-smaller-host). Without it, a
  missing `kali-purple.qc2` stops the start of the whole range.

In `full`, the packet mirror of Malcolm needs one option on its tunnel port
(`df_default=false`). Without it, packets of full size are lost. The app of the range sets the
option after every start, and [Check health](health.md) shows you how to make sure it's set.

Next: [Check health](health.md).
