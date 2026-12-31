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

Run `docker exec phenix phenix vm forward list <experiment> <vm>` and read the status
([Connect](connect.md#more-about-the-tunneler-and-the-phenix-page)):

- `waiting`: the VM doesn't run, or its agent doesn't answer yet. Open the console of the VM.
- `retrying`: `-o json` shows the error, and phenix tries again by itself. If the error is
  `the miniccc client of the VM is not active`, open the console of the VM too.
- An empty table, for a VM that [Connect](connect.md) names: the experiment doesn't run.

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

`ci` and `ferrofire` have no `ews`. There, run `systemctl restart openplc-runtime` on the
console of the PLC, and the program starts by itself within about a minute.

### Nothing moves in FUXA

Run `curl -s http://localhost:18080/api/v1/health`. If it says `starting`, a part of the
simulation didn't join.

- On the console of `sim-ctl`, run `cm-federation status`: `missing` names the parts that
  didn't come.
- On the device, run `journalctl -u ot-sim` (in the `ferrofire` variant, `journalctl -u ferrofire`).
- On each of the two, `nft list table inet cm_mgmt` shows whether the firewall of the
  simulation network drops packets.
- The log of the broker is `/var/log/helics-root-broker.log` on `sim-ctl`.

See also [When a part of the simulation stops](#when-a-part-of-the-simulation-stops).

### The event API says `degraded`, or the values of one device stand still

A part of the simulation stopped. **Usually the simulation starts again by itself within a
minute.** If it doesn't, see
[When a part of the simulation stops](#when-a-part-of-the-simulation-stops).

In the reply of the health check, `silent` names the parts of `sim-process`, `sim-power`,
`sim-building`, and `sim-ctl` that sent nothing: the one with the most seconds stopped first.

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

Run `cm-malcolm-health` on its console. Then run this on the phenix host:

```shell
docker exec minimega ovs-vsctl --columns=name,options find interface type=gre
```

It must show one tunnel port with `df_default="false"`. Without that option, packets of full
size are lost: the phenix image is then not the one of
[Install phenix](install.md#get-and-start-phenix).

If there's no tunnel port, the `mirror` app failed at the start. Read `docker logs phenix`.

### SCORCH run 0 doesn't continue after `analyst-review`

It waits for the analyst. End the pause on the phenix page
([Scripted runs](../exercises/scripted-runs.md#ending-the-analyst-pause)). `exit` in the shell
of the command does nothing.

## When a part of the simulation stops

The simulation is made of many programs that start together: some on the `sim-*` VMs, and one
on each field device. If one is lost, all of them must start again. **The range does this by
itself:**

- If a program crashes, or a VM of the simulation restarts, all parts start again. The plant
  continues from the state that it had. The values stand still for about half a minute. In the
  `ferrofire` variant the field device ends too, and may read 0 for a moment before its values
  move again ([why](../range/ferrofire.md#when-the-federation-forms-again)).
- If a VM doesn't come back, the others start again without it after 2 minutes. The devices
  keep the last values of the missing part. In the `ferrofire` variant they read 0.
- If you stop a part with `systemctl stop`, it stays stopped and the others continue.
  `systemctl start` brings it back.
- A part that was away comes back as it was when it left, and its simulated clock stays behind
  the others by that time. If this is a problem, use `--fresh` (below).
- After four restarts within an hour, the range waits for you. Find the cause first.

Use these commands on the console of `sim-ctl`:

```shell
cm-federation status            # which parts run, what is missing, and every restart
cm-federation restart           # start all parts again; the plant continues
cm-federation restart --fresh   # the same, but the plant begins from its first state
```

- `cm-federation restart` is also the command for you when a part runs but does nothing. The
  range doesn't see that by itself.
- Before you use `--fresh`, end the brew
  ([Operations](../range/operations.md#restarting-the-federation-by-hand)).
- The ground truth has a `federation-restart` event for each restart, with the reason. So you
  can see later that values stood still for that reason and not because of an attack.
- For an exercise in which a lost part must stay lost, set `federation: {automatic: false}` in
  the metadata of the `cherrymountain` app in the scenario, and apply the experiment again.
