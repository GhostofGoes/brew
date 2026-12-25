(*
  CmFollowAlarm: a high alarm whose limit is a setpoint (alarms.json ``setpoint``
  of a ``high`` alarm, DESIGN.md 6.5). plcbuild.py prepends this block, after
  CmAlarm, to a program that has such an alarm.

  The alarm comes on when PV has been above SP for ON_DELAY, and clears when PV
  is back under it by DEADBAND. A change of the setpoint alone does not reset it:
  PV has to come back under ``lowest``, which takes a lower setpoint at once and a
  higher one only when it has stood for ON_DELAY. So a setpoint that somebody
  writes up and down does not keep the alarm away, and one that is raised for
  good ends it. The alarm never comes on while PV is within the setpoint of that
  moment.
*)
FUNCTION_BLOCK CmFollowAlarm
  VAR_INPUT
    PV : DINT;
    SP : DINT;
    DEADBAND : DINT;
    SUPPRESS : BOOL;
    ON_DELAY : TIME;
    OFF_DELAY : TIME;
  END_VAR
  VAR_OUTPUT
    ALM : BOOL;
  END_VAR
  VAR
    started : BOOL := FALSE;
    lowest : DINT;                  (* the setpoint for the way back *)
    last_sp : DINT;
    stood : TON;
    core : CmAlarm;
  END_VAR

  stood(IN := started AND SP = last_sp AND SP > lowest, PT := ON_DELAY);
  IF NOT started OR SP < lowest OR stood.Q THEN
    lowest := SP;
  END_IF;
  last_sp := SP;
  started := TRUE;
  core(COND_ON := PV > SP, COND_CLEAR := PV <= lowest - DEADBAND, SUPPRESS := SUPPRESS,
    ON_DELAY := ON_DELAY, OFF_DELAY := OFF_DELAY);
  ALM := core.ALM AND (ALM OR PV > SP);
END_FUNCTION_BLOCK
