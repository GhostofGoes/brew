(*
  plc-utilities: CherryMountain Brewery utilities PLC, full and lite variants
  (DESIGN.md 6.3, 12.1). Built by plc/common/build_zip.sh.

  - Glycol: the chiller's supply setpoint passed to the OEM controller (which
    stages the compressors itself), and the glycol pump speed held on supply
    pressure by an integral controller. The header answers the pumps at once, but
    the remote I/O passes values on once a second, so the speed moves slowly.
  - Steam and air: enables and the boiler pressure setpoint (12 psig: the
    boiler is an ASME Section IV unit with its safety valve at the 15 psig
    MAWP, DESIGN.md 18A.3). The boiler's low-water cutoff is a hardwired trip;
    the PLC also drops the enable.
  - RO skid: on demand, by the level of the permeate tank that the cold liquor
    tank draws from (UTL.PWT.LT01): on below RO_START, off at RO_STOP.
  - CO2 supply shutoff (DESIGN.md 6.7, Denver IFC 5307): UTL.CO2.XS01.CO2_OK is
    the bas-vent shutoff relay, hardwired and de-energize to trip (it drops at
    30,000 ppm in any area and when the detection panel has failed or its
    battery is empty). The valve's solenoid is wired through the same contact, so
    the valve fails closed without the PLC; the PLC also drops its command and
    latches XS02.SHUTOFF, which only the operator's reset (XC01.RESET) clears,
    and only once the relay has been healthy for CO2_RESET_DELAY. The latch
    arms the first time the relay is healthy, so a power-up is not a trip. A
    remote I/O that restarted answers 0 for everything until the simulation runs
    again: that is no trip either, and it disarms the latch until the relay is
    healthy again. The latch itself is co2_shutoff, which is retained: a restart
    of the PLC does not reopen the supply, and XS02.SHUTOFF is only its copy, so
    a write to that coil does not either.
  - Wastewater neutralization: caustic below pH 6.5, acid above pH 8.5 (each
    with hysteresis), and the discharge valve only between pH 6.0 and 9.0, from
    25 % of the tank down to 15 %. No dosing at pH 0, which is not a reading: the
    remote I/O has not been read yet.
  - CIP: route verification, then pre-rinse, caustic, rinse, acid, rinse,
    sanitize. A start (XC01.CMD 1) is taken only while idle or done and with
    the route verified; a refused start is dropped, not kept for later, and a
    held wash stays held. A circuit number above 7 is no circuit: it is set to 0,
    which has no route. The circuit is the one selected at the start: a wash
    writes it back to the selector until it ends. The skid's lamp (YL01) is on
    all that time, in a hold too: lines and vessel then stand full of chemical.
    A wash whose return pump runs for 30 s without the return flow switch
    making is held and stays held (XA01.PV, an alarm): the hold stops the
    pumps, so the flow could never prove itself again. So is a wash whose swing
    panel leaves the circuit or whose vessel loses its permit (locked out for
    entry, or filled), because nobody expects the pumps to start when the panel
    or the permit comes back.
    The operator finds the cause, then commands Hold and Resume to try again, or
    Abort. A cellar transfer only pauses a wash. The
    cellar circuits also need plc-cellar's CIP permit, read
    peer to peer (CEL.XFER.XS02.CIP_PERMIT into UTL.CIP.XS04.PV, which reads 0
    when plc-cellar is unreachable, so CIP fails safe; DESIGN.md 6.6 #4). A cellar vessel that
    is not empty and vented, or is locked out for confined-space entry (its
    CEL.ENTRY.XS1n.CIP_OK, read the same way into UTL.CIP.XS05..XS10), is never
    a permitted CIP circuit.
  Alarms are generated from alarms.json by plcbuild.py at the ALARMS marker.

  Units: raw registers, engineering value x 10^scaling (degF x 10, psig x 10,
  pH x 100, % x 10).
*)

PROGRAM plc_utilities
  (* LOCATED_VARS: plcbuild.py splices the located variables and alarm instances here. *)

  VAR CONSTANT
    GLYCOL_SP_MIN : UINT := 200;      (* 20.0 degF *)
    GLYCOL_SP_MAX : UINT := 400;      (* 40.0 degF *)
    PUMP_SPEED_MIN : REAL := 200.0;   (* 20 % *)
    PUMP_SPEED_MAX : REAL := 1000.0;
    PUMP_RATE : REAL := 0.02;         (* % x 10 per scan and psig x 10 of error: 2 % a second at 10 psig *)
    BOILER_SP : UINT := 120;          (* 12.0 psig, below the 15 psig safety valve *)
    CO2_RESET_DELAY : TIME := T#60s;  (* relay healthy this long before a reset *)
    RO_START : UINT := 800;           (* 80 % *)
    RO_STOP : UINT := 950;            (* 95 % *)
    PH_CAUSTIC_ON : UINT := 650;
    PH_CAUSTIC_OFF : UINT := 700;
    PH_ACID_ON : UINT := 850;
    PH_ACID_OFF : UINT := 800;
    PH_PERMIT_LOW : UINT := 600;
    PH_PERMIT_HIGH : UINT := 900;
    WWN_DISCHARGE_HIGH : UINT := 250; (* the discharge starts above 25 % ... *)
    WWN_DISCHARGE_LOW : UINT := 150;  (* ... and empties the tank to 15 % *)
    CIP_STEP_TIME : TIME := T#300s;   (* each wash step, compressed for the range *)
    CIP_FLOW_PROVE : TIME := T#30s;   (* the return flow switch makes within this of the pumps starting *)
    CIP_CIRCUITS : UINT := 7;
    CIP_HEAT_GAIN : DINT := 20;       (* % x 10 per degF x 10 of error *)
    CIP_CMD_START : UINT := 1;
    CIP_CMD_HOLD : UINT := 2;
    CIP_CMD_ABORT : UINT := 3;
    CIP_STEP_DONE : INT := 7;
  END_VAR

  VAR
    started : BOOL := FALSE;
    err : DINT;
    pump_speed : REAL := 800.0;       (* % x 10; 82 % holds 30 psig *)
    ro_fill : BOOL;
    caustic_dose : BOOL;
    acid_dose : BOOL;
    discharge : BOOL;
    cip_step : INT := 0;
    cip_last_step : INT := 0;
    cip_hold : BOOL;
    cip_panel_ok : BOOL;
    cip_permit_ok : BOOL;
    cip_timer : TON;
    cip_wash : BOOL;
    cip_vessel_ok : BOOL;
    cip_flow_t : TON;
    cip_flow_lost : BOOL := FALSE;
    cip_route_lost : BOOL := FALSE;
    cip_held : BOOL := FALSE;         (* held by the operator's command *)
    cip_circuit : UINT := 0;          (* the circuit of the wash in progress *)
    io_unread : BOOL;                 (* rio-utilities has no values yet *)
    co2_healthy : TON;
    co2_armed : BOOL := FALSE;
  END_VAR

  VAR RETAIN
    co2_shutoff : BOOL := FALSE;
  END_VAR

  IF NOT started THEN
    UTL_CHL_TT01_SP := 280;      (* 28.0 degF *)
    UTL_GLY_PT01_SP := 300;      (* 30.0 psig *)
    UTL_CIP_TT01_SP := 1750;     (* 175.0 degF *)
    UTL_CIP_XC01_CIRCUIT := 0;
    UTL_CIP_XC01_CMD := 0;
    started := TRUE;
  END_IF;
  UTL_CHL_TT01_SP := LIMIT(GLYCOL_SP_MIN, UTL_CHL_TT01_SP, GLYCOL_SP_MAX);
  UTL_GLY_PT01_SP := MIN(UTL_GLY_PT01_SP, 1000);
  UTL_CIP_TT01_SP := LIMIT(320, UTL_CIP_TT01_SP, 2000);
  IF UTL_CIP_XC01_CIRCUIT > CIP_CIRCUITS THEN
    UTL_CIP_XC01_CIRCUIT := 0;   (* not a circuit: no route, so no wash starts on it *)
  END_IF;

  (* ---- glycol ------------------------------------------------------------------- *)
  UTL_CHL_HS01_CMD := TRUE;
  UTL_CHL_TIC01_SP := UTL_CHL_TT01_SP;
  UTL_GLY_HS01_CMD := TRUE;
  err := UINT_TO_DINT(UTL_GLY_PT01_SP) - UINT_TO_DINT(UTL_GLY_PT01_PV);
  pump_speed := LIMIT(PUMP_SPEED_MIN, pump_speed + PUMP_RATE * DINT_TO_REAL(err), PUMP_SPEED_MAX);
  UTL_GLY_SC01_OUT := REAL_TO_UINT(pump_speed);

  (* ---- steam, air, CO2, RO ----------------------------------------------------------- *)
  UTL_STM_HS01_CMD := NOT UTL_STM_LSL01_PV;
  UTL_STM_PC01_SP := BOILER_SP;
  UTL_AIR_HS01_CMD := TRUE;

  (* ---- CO2 supply shutoff (DESIGN.md 6.7) ------------------------------------------ *)
  (* The tank's pressure and level and the wastewater pH are not all 0 in the plant.
     One of them alone can be: an empty tank, or a transmitter that failed. *)
  io_unread := UTL_CO2_PT01_PV = 0 AND UTL_CO2_LT01_PV = 0 AND UTL_WWN_AT01_PV = 0;
  co2_healthy(IN := UTL_CO2_XS01_CO2_OK, PT := CO2_RESET_DELAY);
  IF UTL_CO2_XS01_CO2_OK THEN
    co2_armed := TRUE;
  ELSIF io_unread THEN
    co2_armed := FALSE;   (* the first values can come before the first state of the relay *)
  ELSIF co2_armed THEN
    co2_shutoff := TRUE;
  END_IF;
  IF UTL_CO2_XC01_RESET THEN
    IF co2_healthy.Q THEN
      co2_shutoff := FALSE;
    END_IF;
    UTL_CO2_XC01_RESET := FALSE;
  END_IF;
  UTL_CO2_XS02_SHUTOFF := co2_shutoff;
  UTL_CO2_XV01_CMD := UTL_CO2_XS01_CO2_OK AND NOT co2_shutoff;
  (* A tank that has not been read yet shows 0 and starts the skid: it does no harm. *)
  IF UTL_PWT_LT01_PV < RO_START THEN
    ro_fill := TRUE;
  ELSIF UTL_PWT_LT01_PV >= RO_STOP THEN
    ro_fill := FALSE;
  END_IF;
  UTL_RO_HS01_CMD := ro_fill;

  (* ---- wastewater neutralization --------------------------------------------------- *)
  IF UTL_WWN_AT01_PV < PH_CAUSTIC_ON THEN
    caustic_dose := TRUE;
  ELSIF UTL_WWN_AT01_PV >= PH_CAUSTIC_OFF THEN
    caustic_dose := FALSE;
  END_IF;
  IF UTL_WWN_AT01_PV > PH_ACID_ON THEN
    acid_dose := TRUE;
  ELSIF UTL_WWN_AT01_PV <= PH_ACID_OFF THEN
    acid_dose := FALSE;
  END_IF;
  IF UTL_WWN_AT01_PV = 0 THEN
    caustic_dose := FALSE;
    acid_dose := FALSE;
  END_IF;
  UTL_WWN_XV01_CMD := caustic_dose;
  UTL_WWN_XV02_CMD := acid_dose;
  UTL_WWN_XS01_INHIBIT := (UTL_WWN_AT01_PV < PH_PERMIT_LOW) OR (UTL_WWN_AT01_PV > PH_PERMIT_HIGH);
  (* Between two levels: at one level the valve followed every small inflow. The
     inhibit ends the discharge: it starts again above WWN_DISCHARGE_HIGH. *)
  IF UTL_WWN_XS01_INHIBIT OR UTL_WWN_LT01_PV <= WWN_DISCHARGE_LOW THEN
    discharge := FALSE;
  ELSIF UTL_WWN_LT01_PV > WWN_DISCHARGE_HIGH THEN
    discharge := TRUE;
  END_IF;
  UTL_WWN_XV03_CMD := discharge;

  (* ---- CIP --------------------------------------------------------------------------- *)
  (* Circuits: 1 brewhouse, 2-5 FV-101..104, 6-7 BBT-201/202 (swing panels ZS01..ZS07).
     The selector cannot move a wash in progress to another circuit: that vessel has
     had none of the steps before, and nobody has started a wash on it. *)
  IF cip_step >= 1 AND cip_step <= 6 THEN
    UTL_CIP_XC01_CIRCUIT := cip_circuit;
  END_IF;
  CASE UTL_CIP_XC01_CIRCUIT OF
    1: cip_panel_ok := UTL_CIP_ZS01_PV;
    2: cip_panel_ok := UTL_CIP_ZS02_PV;
    3: cip_panel_ok := UTL_CIP_ZS03_PV;
    4: cip_panel_ok := UTL_CIP_ZS04_PV;
    5: cip_panel_ok := UTL_CIP_ZS05_PV;
    6: cip_panel_ok := UTL_CIP_ZS06_PV;
    7: cip_panel_ok := UTL_CIP_ZS07_PV;
  ELSE
    cip_panel_ok := FALSE;
  END_CASE;
  (* Cellar circuits need plc-cellar's permit (no transfer in progress) and the
     vessel's own: empty and vented, and not locked out for confined-space entry. *)
  CASE UTL_CIP_XC01_CIRCUIT OF
    2: cip_vessel_ok := UTL_CIP_XS05_PV;
    3: cip_vessel_ok := UTL_CIP_XS06_PV;
    4: cip_vessel_ok := UTL_CIP_XS07_PV;
    5: cip_vessel_ok := UTL_CIP_XS08_PV;
    6: cip_vessel_ok := UTL_CIP_XS09_PV;
    7: cip_vessel_ok := UTL_CIP_XS10_PV;
  ELSE
    cip_vessel_ok := TRUE;
  END_CASE;
  cip_permit_ok := (UTL_CIP_XC01_CIRCUIT = 1)
    OR (UTL_CIP_XS04_PV AND NOT UTL_CIP_XS03_PV AND cip_vessel_ok);
  UTL_CIP_XS02_ROUTE_OK := cip_panel_ok AND cip_permit_ok;

  IF UTL_CIP_XC01_CMD = CIP_CMD_ABORT THEN
    cip_step := 0;
    UTL_CIP_XC01_CMD := 0;
  ELSIF UTL_CIP_XC01_CMD = CIP_CMD_START THEN
    (* A start that is refused (a wash in progress, or no verified route) is
       dropped. Left pending, it would start a wash by itself later: when the
       running one ends, or when someone swings a panel. It took the place of a
       Hold in the same register, and 0 is Resume, so the Hold is put back. *)
    IF (cip_step = 0 OR cip_step = CIP_STEP_DONE) AND UTL_CIP_XS02_ROUTE_OK THEN
      cip_step := 1;
      cip_circuit := UTL_CIP_XC01_CIRCUIT;
    END_IF;
    UTL_CIP_XC01_CMD := 0;
    IF cip_held THEN
      UTL_CIP_XC01_CMD := CIP_CMD_HOLD;
    END_IF;
  END_IF;
  (* The return pump has run for CIP_FLOW_PROVE and the flow switch has not made:
     the return flow is lost. That is latched, because the hold it causes stops the
     pumps, and the flow can then never prove itself. A Hold command (the operator
     has seen it), an abort, or the end of the wash clears it. *)
  cip_flow_t(IN := UTL_CIP_HS02_CMD AND NOT UTL_CIP_FS01_PV, PT := CIP_FLOW_PROVE);
  IF cip_flow_t.Q THEN
    cip_flow_lost := TRUE;
  END_IF;
  (* The panel has left the circuit, or the vessel is locked out for entry or no
     longer empty and vented (or plc-cellar cannot be read): latched too, so that the pumps do
     not start by themselves when it comes back. *)
  IF NOT cip_panel_ok OR NOT cip_vessel_ok THEN
    cip_route_lost := TRUE;
  END_IF;
  IF cip_step = 0 OR cip_step = CIP_STEP_DONE OR UTL_CIP_XC01_CMD = CIP_CMD_HOLD THEN
    cip_flow_lost := FALSE;
    cip_route_lost := FALSE;
  END_IF;
  UTL_CIP_XA01_PV := cip_flow_lost OR cip_route_lost;
  (* Hold on command, when the return flow or the route is lost, or while the
     cellar moves beer (a pause: the wash goes on when the transfer ends). *)
  cip_hold := (UTL_CIP_XC01_CMD = CIP_CMD_HOLD) OR (NOT UTL_CIP_XS02_ROUTE_OK) OR UTL_CIP_XA01_PV;
  cip_wash := cip_step >= 1 AND cip_step <= 6;
  cip_held := cip_wash AND UTL_CIP_XC01_CMD = CIP_CMD_HOLD;
  IF cip_step <> cip_last_step THEN
    cip_timer(IN := FALSE, PT := CIP_STEP_TIME);  (* restart the step timer *)
    cip_last_step := cip_step;
  END_IF;
  cip_timer(IN := cip_wash AND NOT cip_hold, PT := CIP_STEP_TIME);
  IF cip_wash AND cip_timer.Q THEN
    cip_step := cip_step + 1;
  END_IF;
  UTL_CIP_XS01_STEP := INT_TO_UINT(cip_step);
  UTL_CIP_HS01_CMD := cip_wash AND NOT cip_hold;
  UTL_CIP_HS02_CMD := cip_wash AND NOT cip_hold;
  UTL_CIP_YL01_CMD := cip_wash;  (* the skid's lamp: a held wash is still a wash *)
  UTL_CIP_XV01_CMD := cip_step = 2 AND NOT cip_hold;                    (* caustic *)
  UTL_CIP_XV02_CMD := (cip_step = 4 OR cip_step = 6) AND NOT cip_hold;  (* acid, sanitizer *)
  IF cip_step = 2 AND NOT cip_hold THEN
    err := UINT_TO_DINT(UTL_CIP_TT01_SP) - UINT_TO_DINT(UTL_CIP_TT01_PV);
    UTL_CIP_TV01_OUT := DINT_TO_UINT(LIMIT(0, CIP_HEAT_GAIN * err, 1000));
  ELSE
    UTL_CIP_TV01_OUT := 0;
  END_IF;

  (* ALARMS: plcbuild.py generates the alarm logic here. *)
END_PROGRAM
