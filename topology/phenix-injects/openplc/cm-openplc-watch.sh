#!/usr/bin/env bash
# Start the PLC program again after the runtime's watchdog stopped it (DESIGN.md 12.1).
# Installed as /usr/local/bin/cm-openplc-watch and run by cm-openplc-watch.service.
#
# When the VM gets no CPU for about a second, OpenPLC v4 stops the program or restarts
# without it (safe mode). All outputs go to 0, /api/status says STATUS:ERROR, and nothing
# in the runtime starts the program again. This does, on that state only:
# STATUS:STOPPED is the stop of a person, an engineer or an attacker, and has to stay
# visible, and STATUS:EMPTY has no program.
#
# The runtime also says STATUS:ERROR for a moment while its core starts, so one reading
# is not enough. A program that faults again and again waits longer before each start:
# 10 s, 20 s, ... 10 minutes, until it has run for 10 minutes.
#
# Env (from /etc/default/cm-openplc): OPENPLC_USER, OPENPLC_PASSWORD, OPENPLC_PORT.
set -uo pipefail

USER_NAME="${OPENPLC_USER:-admin}"
USER_PASS="${OPENPLC_PASSWORD:?set OPENPLC_PASSWORD}"
BASE="https://127.0.0.1:${OPENPLC_PORT:-8443}/api"
CHECK=10          # seconds between two looks at the status
LONGEST=60        # looks: the longest pause before the next start
STEADY=60         # looks: a program that ran this long starts afresh

log() { echo "cm-openplc-watch: $*"; }
json_field() {
  python3 -c '
import json, sys
try:
    doc = json.load(sys.stdin)
except ValueError:
    doc = {}
print(doc.get(sys.argv[1], "") if isinstance(doc, dict) else "")
' "$1"
}
# The password and the token go in on stdin, so that they are on no command line. The
# certificate is the runtime's own, so curl runs with -k.
login() {
  CM_USER="${USER_NAME}" CM_PASS="${USER_PASS}" python3 -c '
import json, os
print(json.dumps({"username": os.environ["CM_USER"], "password": os.environ["CM_PASS"]}))' |
    curl -ksS --max-time 30 -H 'Content-Type: application/json' --data-binary @- "${BASE}/login" |
    json_field access_token
}
api() {
  printf 'Authorization: Bearer %s\n' "${token}" |
    curl -ksS --max-time 30 -H @- "${BASE}/$1" | json_field status
}

token=""
faults=0          # readings of STATUS:ERROR in a row
running=0         # ... of STATUS:RUNNING
pause=1           # looks between this start and the next one
left=0            # looks until a start is allowed
while sleep "${CHECK}"; do
  [ -n "${token}" ] || token=$(login)
  [ -n "${token}" ] || continue
  left=$((left > 0 ? left - 1 : 0))
  status=$(api status)
  case "${status}" in
    STATUS:ERROR*) faults=$((faults + 1)); running=0 ;;
    STATUS:RUNNING*)
      faults=0; running=$((running + 1))
      [ "${running}" -lt "${STEADY}" ] || pause=1
      ;;
    STATUS:*) faults=0; running=0 ;;
    *) faults=0; token="" ;;   # no answer, or the token has expired
  esac
  if [ "${faults}" -lt 2 ] || [ "${left}" -gt 0 ]; then continue; fi
  # An upload takes the program away and compiles the new one: its owner starts it.
  case "$(api compilation-status)" in UNZIPPING | COMPILING) continue ;; esac
  log "the runtime stopped the program (STATUS:ERROR); start-plc says $(api start-plc)"
  left="${pause}"
  pause=$((pause * 2 < LONGEST ? pause * 2 : LONGEST))
done
