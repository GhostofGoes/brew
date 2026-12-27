#!/bin/bash
# phenix startup hook on malcolm (DESIGN.md 14, capture requirement 1). The mirror
# app's setupOVS script (99-setup-ovs.sh, which sorts before this one) creates the
# in-guest bridge `phenix` and a `sniffer` GRE port, and adds the OpenFlow flow that
# sends every frame from `sniffer` to the bridge's local port. Without the flow, the
# stock bridge learns the mirrored MACs on `sniffer` and then drops frames for them,
# so only the first flooded frames reach the capture port. The app's script runs one
# time, at boot. cm-malcolm-capture sets the same flow, and a unit runs it, not this
# script, so that it waits for the bridge, is retried, and runs again when Open
# vSwitch restarts. --no-block: this script runs inside phenix.service during boot.
systemctl daemon-reload
systemctl enable --now --no-block cm-malcolm-capture.service
