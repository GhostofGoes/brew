#!/bin/bash
# phenix startup hook on every PLC (plc-cellar in ci). --no-block: this script runs inside
# phenix.service during boot, and provisioning waits for the runtime. The watch waits for
# the provisioning (After=).
systemctl daemon-reload
systemctl enable --now --no-block cm-openplc-provision.service cm-openplc-watch.service
