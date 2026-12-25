(*
  CmFollowAlarm: a high alarm whose limit is a setpoint (alarms.json ``setpoint``
  of a ``high`` alarm, DESIGN.md 6.5). plcbuild.py prepends this block, after
  CmAlarm, to a program that has such an alarm.

  The alarm comes on when PV has been above SP for ON_DELAY, and clears when PV
  is back under it by DEADBAND. A change of the setpoint alone does not reset it:
  PV has to come back under ``lowest``, which takes a lower setpoint at once, and a
  higher one only when no lower one was set for ON_DELAY. So a setpoint that somebody
  writes up and down does not keep the alarm away: it comes when the setpoint is back
  at ``lowest`` and PV has not been under that for ON_DELAY. While a higher setpoint
  waits, only an excess over it that lasts ON_DELAY brings the alarm, and a short one
  does not. When the higher setpoint counts, a PV within it ends the alarm.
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
    least : DINT;                   (* the lowest one since the setpoint went over that *)
    raised : TON;
    over : TON;
    core : CmAlarm;
  END_VAR

  raised(IN := started AND SP > lowest AND NOT raised.Q, PT := ON_DELAY);
  IF NOT started OR SP < lowest THEN
    lowest := SP;
  ELSIF raised.Q THEN
    lowest := MIN(least, SP);
  END_IF;
  IF SP > lowest AND least > lowest THEN
    least := MIN(least, SP);
  ELSE
    least := SP;
  END_IF;
  started := TRUE;
  over(IN := PV > SP, PT := ON_DELAY);
  core(COND_ON := PV > SP, COND_CLEAR := PV <= lowest - DEADBAND OR (raised.Q AND PV <= lowest),
    SUPPRESS := SUPPRESS, ON_DELAY := ON_DELAY, OFF_DELAY := OFF_DELAY);
  ALM := core.ALM AND (ALM OR over.Q OR (PV > SP AND SP = lowest));
END_FUNCTION_BLOCK
