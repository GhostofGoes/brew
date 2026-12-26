#!/bin/bash
# phenix startup hook on the sim-ctl of a site of the fleet (cherrymountain app): start
# the site's own HELICS broker, as the phenix helics app's 90-helics-broker.sh does for
# the single site. A site has no helics app (docs/multisite/PLANS.md, decision D8).
# This starts the first broker only. cm-federation (59-cm-federation.sh) waits for it, and
# starts every later one with the same command, for as many federates as there are
# (DESIGN.md 15.9). So this is no unit: systemd would start a broker of its own next to
# that one.
set -euo pipefail

# Rendered by the cherrymountain app: CM_BROKER_NAME (the host's name),
# CM_BROKER_FEDERATES (federate_count of the site's helics.json, less the federates that
# this experiment does not run), and CM_BROKER_ADDRESS (the host's MGMT address).
settings=/etc/default/cm-helics-broker
[ -f "${settings}" ] || { echo "cm-helics-broker: ${settings} is missing" >&2; exit 1; }
# shellcheck source=/dev/null
. "${settings}"

# A killed core otherwise stops the traffic of all once 1000 messages wait for it. HELICS
# 3.6.1 does not have the option, and does not start with one that it does not know. Read
# the whole help first: `grep -q` in a pipe with pipefail fails when it ends before the
# other side.
option=--disconnect_on_lost_connection
help=$(helics_broker --help 2>&1 || true)
[[ "${help}" == *"${option}"* ]] || option=

# The options of the helics app, without its web server, and with --local_interface: the
# broker listens on the site's own MGMT address only. With --ipv4 alone it listens on
# every address of the host, and a federate of another site that reaches one of them joins
# this federation without a word (spikes/site-brokers).
helics_broker --name "${CM_BROKER_NAME}" --local_interface "${CM_BROKER_ADDRESS}" \
  "-f${CM_BROKER_FEDERATES}" --ipv4 --loglevel summary \
  --logfile /var/log/helics-root-broker.log --autorestart ${option:+"${option}"} &
