---
description: Stop, restart, or delete the experiment, what each one erases inside the VMs, and where the exports of a stop are kept.
tags:
  - role:range-builder
  - component:phenix
---

# Stop, reset, and clean up

=== "ci"

    ```shell
    # Stop. This exports the FUXA history first.
    docker exec phenix phenix experiment stop cherrymountain-ci
    # Start again with a fresh plant and the same passwords.
    docker exec phenix phenix workflow apply -b cherrymountain-ci -c phenix-ci.yml cherrymountain-brewery
    # Remove it, passwords included.
    docker exec phenix phenix experiment delete cherrymountain-ci
    ```

=== "ferrofire"

    ```shell
    # Stop. This exports the FUXA history first.
    docker exec phenix phenix experiment stop cherrymountain-ferrofire
    # Start again with a fresh plant and the same passwords.
    docker exec phenix phenix workflow apply -b cherrymountain-ferrofire -c phenix-ferrofire.yml cherrymountain-brewery
    # Remove it, passwords included.
    docker exec phenix phenix experiment delete cherrymountain-ferrofire
    ```

=== "lite"

    ```shell
    # Stop. This exports the FUXA history and an InfluxDB backup first.
    docker exec phenix phenix experiment stop cherrymountain-lite
    # Start again with a fresh plant and the same passwords.
    docker exec phenix phenix workflow apply -b cherrymountain-lite -c phenix-lite.yml cherrymountain-brewery
    # Remove it, passwords included.
    docker exec phenix phenix experiment delete cherrymountain-lite
    ```

=== "full"

    ```shell
    # Stop. This exports the FUXA history and an InfluxDB backup first.
    docker exec phenix phenix experiment stop cherrymountain-brewery
    # Start again with a fresh plant and the same passwords.
    docker exec phenix phenix workflow apply cherrymountain-brewery
    # Remove it, passwords included.
    docker exec phenix phenix experiment delete cherrymountain-brewery
    ```

Some things worth knowing:

- **A stop and start gives you a fresh plant.** phenix builds the disk of every VM again from
  its image, so the simulation starts over, and the PLCs load and compile their programs again.
- **A stop deletes everything stored inside a VM:** the data of the historian, the batch count
  of the batch engine, the Malcolm and Wazuh data, and the Guacamole recordings. The passwords
  stay. Export what you want to keep before you stop.
- A stop writes its exports to a new folder in
  `/phenix/images/<experiment>/files/cherrymountain/`, named from the start time of the run
  (`20261224T220000Z`, in UTC). phenix doesn't remove these folders, and `experiment delete`
  keeps them too. They're small, so you can leave them. The size grows with the time that the
  range ran:

    | Variant | After a day | After a week |
    |---|---:|---:|
    | `ci` and `ferrofire` | 0.4 MB | 3 MB |
    | `lite` and `full` | 2 MB | 12 MB |

    To delete a folder that you don't need:

    ```shell
    du -sh /phenix/images/cherrymountain-lite/files/cherrymountain/*
    sudo rm -r /phenix/images/cherrymountain-lite/files/cherrymountain/20261224T220000Z
    ```

- Start with `workflow apply` or from the phenix page, and not with `phenix experiment start`.
  After that command, the five-minute status refresh of the app doesn't run. The forwards to
  the web pages do open. If you used it anyway, refresh by hand:
  `docker exec phenix phenix experiment trigger <experiment> running cherrymountain`.
  The planned `fleet` variant is the one exception: its apply won't start it
  ([How the fleet starts](../multisite/PLANS.md#how-the-fleet-starts)).
- The simulation ends after 7 days (24 hours in `ci` and `ferrofire`). For a longer exercise, stop and start
  the experiment.
