(*
  CmApproach: holds the on-delay of a deviation alarm at its start while the value
  is on its way to the setpoint (DESIGN.md 6.5, plant.yaml ``approach`` and
  ``fill``). plcbuild.py prepends this block to a program that has such an alarm
  and calls one instance before that alarm.

  Warm beer in a cold tank is no fault: the jacket needs an hour to cool it. So the
  delay starts over each time the value has come STEP nearer to the setpoint, and
  each time the vessel's level has gone up by LEVEL_STEP: while it fills, the beer
  that comes in sets the temperature. A value that holds or goes away from the
  setpoint alarms ON_DELAY after the last step it made.

  INSIDE     the value is inside the limit by the deadband (CmAlarm's COND_CLEAR)
  DISTANCE   how far it is from the setpoint
  ALARM      the alarm is raised: it then stays until the value is back inside the limit
  HOLD       TRUE for the scan in which the delay starts over (CmAlarm's SUPPRESS)
*)
FUNCTION_BLOCK CmApproach
  VAR_INPUT
    INSIDE : BOOL;
    DISTANCE : DINT;
    SETPOINT : DINT;
    STEP : DINT;
    LEVEL : DINT;
    LEVEL_STEP : DINT;
    ALARM : BOOL;
  END_VAR
  VAR_OUTPUT
    HOLD : BOOL;
  END_VAR
  VAR
    nearest : DINT;      (* the distance at the last step *)
    last_level : DINT;   (* the level at the last step of a fill, or the lowest since *)
    last_setpoint : DINT;
  END_VAR

  HOLD := LEVEL >= last_level + LEVEL_STEP;
  IF HOLD OR LEVEL < last_level THEN
    last_level := LEVEL;
  END_IF;
  IF HOLD OR INSIDE OR SETPOINT <> last_setpoint THEN
    nearest := DISTANCE;  (* a fill or a new setpoint has moved it, and not the jacket *)
  ELSIF DISTANCE <= nearest - STEP THEN
    nearest := DISTANCE;
    HOLD := TRUE;
  END_IF;
  last_setpoint := SETPOINT;
  HOLD := HOLD AND NOT ALARM;
END_FUNCTION_BLOCK
