---
description: Failures you may hit while installing, starting, or running the range, listed by symptom with the command that finds the cause.
tags:
  - role:range-builder
  - role:operator
  - component:phenix
  - component:openplc
  - component:fuxa
  - component:helics
  - component:malcolm
---

# Troubleshooting

Find your symptom, in roughly the order you'd hit them. If yours isn't here, please
[open an issue](https://github.com/GhostofGoes/brew/issues) with the variant, the commit, and
what you saw. I'd much rather hear about it than not.

## Installing

### `... is a Git LFS pointer; run git lfs pull`

Run `git -C /phenix/brew lfs pull`, then apply again.

### No `/dev/kvm`

Run `kvm-ok`. On a cloud VM, turn on nested virtualization.

### `oras pull` says the image or the tag doesn't exist

Make sure the name and the tag are correct ([Pull the VM images](images.md)). A branch other
than `main` has images only after someone ran the Images workflow on it.

### An image build fails

Read the end of `/phenix/images/<name>.log` for the URL or package that failed, and try again.
The builds download from Ubuntu, GitHub, PyPI, npm, and vendor repositories.

### The VyOS build fails

It builds the rolling branch of VyOS, which is sometimes broken for a day. Pull the published
`vyos.qc2` instead ([Pull the VM images](images.md)), or try later and keep a `vyos.qc2` that
works.

## Starting

### `workflow apply` says a second experiment can't use the bridge or VLANs

A different variant is running. Stop it first.

### `phenix-tunneler` lists nothing, or a VM is missing

phenix opens the forwards after the last VM started, so wait until all VMs run. A forward is
also missing when the agent in its VM didn't answer within 5 minutes, when the VM or phenix
restarted, and when the experiment was started with `phenix experiment start`. Add it again
with `phenix vm forward add`
([Connect](connect.md#more-about-the-tunneler-and-the-phenix-page)).

### A page doesn't answer on its local port

The service of that VM is still starting. Open the console of the VM and look at the service.

### SoH fails on a PLC

On the console of the PLC, `journalctl -u cm-openplc-provision` shows the upload and the
compile. If the check says `STATUS:STOPPED`, somebody stopped the program. If it says
`STATUS:ERROR`, see the next one.

## Running

### A PLC stopped by itself, and all its outputs are 0

The PLC runtime stops its program when the VM gets no CPU for about one second. The status is
then `STATUS:ERROR`, and `journalctl -u openplc-runtime` on the console of the PLC says
`stuck in one scan` or `Exiting with code 42 for a safe-mode restart`.

The PLC starts the program again by itself after about half a minute, and
`journalctl -u cm-openplc-watch` has a line for each start. If there are many lines, find out
why the VM stands still: a paused VM, a snapshot, or a host with too little CPU or memory.

A program with the status `STATUS:STOPPED` was stopped by a person and stays stopped. To start
it, run this on `ews`, with the name and the address of the PLC:

```shell
python3 -I /usr/local/lib/cm-ews/cm_plc_tool.py start --plc plc-cellar --host 10.20.10.12
```

`ci` has no `ews`. There, run `systemctl restart openplc-runtime` on the console of the PLC, and
the program starts by itself within about a minute.

### Nothing moves in FUXA

Run `curl -s http://localhost:18080/api/v1/health`. If it says `starting`, a part of the
simulation didn't join.

- On `sim-ctl`, read `/var/log/helics-root-broker.log`.
- On the device, run `journalctl -u ot-sim`.
- On each of the two, `nft list table inet cm_mgmt` shows whether the firewall of the
  simulation network drops packets.

**Don't restart one service or one VM of the simulation while it says `starting`.** If a log
says `duplicate federate name detected`, that has happened, and the simulation never starts.
Restart the experiment or the whole simulation, as the next entry says.

### The event API says `degraded`, or the values of one device stand still

A part of the simulation stopped. It can't join again, and a try to start it again stops
another part, so don't restart one service or one VM of the simulation.

Use **Restart** on the phenix page, or stop the experiment and apply it again
([Stop, reset, and clean up](stop.md)). Both delete the logs and the evidence in the VMs. To
keep them, restart only the simulation ([Operations](../range/operations.md)). Don't use the
command `phenix experiment restart`: like `start`, it opens no forwards.

To find the part, read `silent` in the reply of the health check: the one with the most seconds
stopped first. If all have about the same number, a device or the broker on `sim-ctl` stopped.
For a device, run `journalctl -u ot-sim` on its console: `already in initialization mode` means
the simulation refused the device.

### bas-fuxa shows no values

On a `bas-*` console, `journalctl -u ot-sim | grep bacnet-server` must say "first values from
the message bus". The
[ot-sim notes](https://github.com/GhostofGoes/brew/blob/main/topology/phenix-injects/otsim/README.md)
have more.

### FUXA doesn't take a value or a button

In your own browser, you aren't signed in. Sign in as `operator`
([Passwords](../reference/passwords.md)).

On an operator station, the sign-in of the station didn't work yet.
`cat /run/cm-kiosk/status` on its console says why. The station keeps trying, and the SoH check
`kiosk-operator-session` shows the same.

### A brew doesn't start

Read **Status** on the Batch view. `start refused` names the cause:

- The brewhouse PLC isn't idle. Press **Abort** if it runs or holds a phase outside a batch, or
  **Reset** if its last phase is Complete or Aborted, then **Start** again.
- A vessel has an entry permit.
- No fermenter is empty.
- There's no link to the PLC.

If the view shows nothing, run this on the scada-fuxa console:
`journalctl -u fuxa | grep cmBatchEngine`.

### Malcolm shows no traffic

Run `cm-malcolm-health` on its console. If the status of the app doesn't say
`"dfDefault": "set"` ([Check health](health.md#5-make-sure-the-mirror-option-is-set-full)), set
the option by hand:

```shell
docker exec minimega sh -c 'for p in $(ovs-vsctl --bare --columns=name find interface type=gre); do ovs-vsctl set interface "$p" options:df_default=false; done'
```

### SCORCH run 0 doesn't continue after `analyst-review`

It waits for the analyst. End the pause on the phenix page
([Scripted runs](../exercises/scripted-runs.md#ending-the-analyst-pause)). `exit` in the shell
of the command does nothing.
