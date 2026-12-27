#!/bin/bash
# phenix startup hook on sim-ctl (cherrymountain app): start the coordinator of the
# HELICS federation (DESIGN.md 15.9). The federates of every host wait for it. It waits
# for the broker, which another startup script starts: the helics app's
# 90-helics-broker.sh, or at a site of the fleet 55-cm-helics-broker.sh.
# --no-block: this runs inside phenix.service.
set -euo pipefail

systemctl daemon-reload
systemctl enable --now --no-block cm-federation.service
