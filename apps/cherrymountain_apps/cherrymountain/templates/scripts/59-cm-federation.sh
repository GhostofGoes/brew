#!/bin/bash
# phenix startup hook on sim-ctl (cherrymountain app): start the coordinator of the
# HELICS federation (DESIGN.md 15.9). The federates of every host wait for it. It waits
# for the broker, which the helics app's 90-helics-broker.sh starts after this script.
# --no-block: this runs inside phenix.service.
set -euo pipefail

systemctl daemon-reload
systemctl enable --now --no-block cm-federation.service
