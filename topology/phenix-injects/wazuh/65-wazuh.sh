#!/bin/bash
# phenix startup hook on the Wazuh VM (DESIGN.md 14). The first boot makes the
# certificates and passwords and starts the indexer, the manager, Filebeat, and the
# dashboard (cm-wazuh-provision); later boots find the services enabled. The app's
# 80-cm-wazuh-manager.sh runs later and turns on password enrollment.
# CM_WAZUH_ENV is for the tests.

# The zone of the approved-window rules. phenix's 2_timezone-start.sh, which runs before
# this script, puts the VM back on UTC at every boot, so another zone is set every time.
# analysisd reads the zone when it starts, and on a later boot systemd can start the
# manager before this script: a manager that is up starts again. After= lets a start that
# still runs finish first. A restart in the middle of it kills the start script alone, and
# the next start leaves an analysisd that is already up, with the old zone, as it is.
env_file="${CM_WAZUH_ENV:-/etc/default/cm-wazuh}"
if [ -r "$env_file" ]; then
  # shellcheck source=/dev/null
  . "$env_file"
fi
zone="${CM_WAZUH_TZ:-UTC}"
if [ "$zone" != UTC ]; then
  if timedatectl set-timezone "$zone"; then
    systemd-run --quiet --no-block --property=After=wazuh-manager.service \
      systemctl try-restart wazuh-manager.service
  else
    echo "65-wazuh: WARNING: cannot set the time zone ${zone}; the vendor's approved window is in UTC" >&2
  fi
fi

# --no-block: this script runs inside phenix.service during boot, and the first
# provisioning takes several minutes.
systemctl daemon-reload
systemctl enable --now --no-block cm-wazuh-provision.service
