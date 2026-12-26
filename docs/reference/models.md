---
description: The equations and constants of the plant models - mash, boil, fermentation, tanks, packaging, utilities, power, and building - with where each comes from.
tags:
  - role:developer
  - role:range-builder
  - component:cm-sim
  - component:opendss
---

# Model equations

This is the math under the plant: what each federate computes, with its constants and its
sources. [Simulation](../range/simulation.md) is the readable overview. Come here when you need
to know *exactly* how the boil-off or the fermentation rate is worked out, or when you're about
to change one.

The tests check every model against hand calculations and published values.

No mature open-source brewery process simulator exists. The models below are
written as one Python package (`sim/cherrymountain_sim`). It builds on SimPy
and OpenDSSDirect.py. SciPy, the CalebBell `ht` library, and PackMLpy are used
to check the models in the tests. The package has its own helper for the
HELICS federates. It uses neither CoolProp nor pvlib: it has its own EPW
reader, synthetic Denver weather when no EPW file is present
([§8.3](../range/building.md)), and a constant glycol c_p; where this section
names CoolProp, it is the reference value.

**Mash** (`brewhouse`)

- Strike water temperature: T_w = (0.2/r)·(T_target − T_grain) + T_target,
  with r in qt/lb (the exact derived constant is 0.197). The metric form
  uses 0.41 with r in L/kg. The constant is a ratio of temperature
  differences, so the same formula works in °F or °C.
- Step heating is an energy balance on water plus grain (grain c_p ≈ 0.4 of
  water) with jacket steam duty.
- Conversion uses a two-enzyme lumped kinetic model, following Müller
  (2000) and Brandam et al. (2003):
  - β-amylase peaks around 60–65 °C (140–149 °F) and denatures quickly.
  - α-amylase peaks around 68–72 °C (154–162 °F).
  - Each has Arrhenius activity and first-order thermal deactivation.
  - The model outputs fermentability and the extract-yield curve.
- The empirical multi-parameter starch-hydrolysis model of Saarni, Miller
  and Block (2020), *Beverages* 6(4):60, is used to check the trends with
  temperature and liquor-to-grist ratio.

**Lauter** (`brewhouse`)

- The bed's differential pressure is proportional to the runoff and to how far
  the bed has packed, which grows while the wort runs with the rake up and falls
  while it cuts. The wort has 2 psi of head over the bed, so a bed that nobody
  rakes slows the runoff after about an hour.

**Boil and whirlpool** (`brewhouse`)

- Evaporation: ṁ_evap = (Q_steam − Q_loss)/h_fg, about 10% per hour at the
  80 % steam valve of the boil (8% while the boiler also heats the second
  mash). The recipe's 2,050 L before the boil allows for it.
- Local boiling point: the water saturation temperature at the measured
  ambient pressure plus the boiling-point elevation from dissolved extract
  (about 0.3 K at 16 °P). The code uses the Antoine equation for water
  (A = 8.07131, B = 1730.63, C = 233.426 in mmHg and °C, valid 1–100 °C),
  which stays within 0.1 K of IAPWS-IF97 over the 90–100 °C range that
  matters here, and the ebullioscopic constant K_b = 0.512 K·kg/mol with
  the extract counted as maltose (0.29 K at 16.1 °P). At 83.4 kPa that is
  94.6 °C water and about 94.9 °C wort.
- Bitterness:
  - Tinseth: U = 1.65·0.000125^(G−1) · (1 − e^(−0.04·t))/4.15, and
    IBU = U·(mg/L α-acids added). G is the average kettle gravity during
    the boil (about 1.063 for this recipe), not the OG.
  - Altitude derating multiplies Tinseth's 0.04 min⁻¹ time constant by the
    Arrhenius rate ratio between the local boiling point and 100 °C.
  - That ratio is about 0.69 using Hosom's mIBU temperature function, and
    0.63–0.65 using Malowicki and Shellhammer's activation energy. So
    isomerization is about 31–37% slower.
  - The resulting IBU loss is about 11–13% for 60-minute additions and
    26–31% for 10-minute additions.
  - The whirlpool hop stand uses Hosom's mIBU relative utilization,
    U_rel(T) = 2.39×10¹¹·e^(−9773/T) (T in K), integrated over the
    cooling curve.

**Knockout heat exchanger** (`brewhouse`)

- Counterflow ε-NTU for each stage, checked against `ht` in the tests:
  ε = (1 − e^(−NTU(1−Cr))) / (1 − Cr·e^(−NTU(1−Cr))) for Cr < 1. For
  balanced flow (Cr = 1), ε = NTU/(1 + NTU).
- Stage 1 uses CLT water, whose temperature follows the seasonal Denver
  groundwater curve. Stage 2 uses glycol, and that load is published to
  `utilities`. The glycol flow follows the loop's pump pressure
  (`utilities/glycol.pump_psig`): the stage's full flow down to a quarter of
  the pumps' 45 psig, less below that, and none with the pumps off. The wort then
  leaves as warm as stage 1 left it.

**Fermentation** (`cellar`)

- The de Andrés-Toro et al. (1998) model, with equations and parameters as
  reproduced in Rodman and Gerogiorgis (2016), *Food Bioprod. Process.*
  (open manuscript). Its parameters cover 8–24 °C, and Rodman reports
  validation over more than 200 fermentation campaigns, citing de
  Andrés-Toro et al. (2004).
- **State variables:** lag, active, and dead biomass (X_lag, X_act, X_dead);
  sugar S; ethanol E; ethyl acetate; diacetyl.
- **Temperature dependence:** every rate constant has the form
  p = exp(A + B/T), with T in kelvin.
- **Derived outputs:**
  - CO₂ evolution ≈ 0.955·dE/dt (mass basis, from stoichiometry:
    44.01/46.07).
  - Heat release Q ≈ 586.6 kJ/kg × extract consumed. The literature range
    is 500–590 kJ/kg.
  - Gravity in °P from S and E.
  - ABV from the original gravity and that reading, by Balling's formula, as a
    brewery works it out. The model's own E ends about a point of ABV lower,
    because its ethanol term slows with E and its sugar term does not.
- **Parameter decisions:**
  - *μ_e0's B constant is −1267.24.* Rodman Table 1 prints −12667.24, which
    is a typo: with p = exp(A + B/T) and A = 3.27 it gives μ_e0 ≈ 2×10⁻¹⁸
    h⁻¹ at 15 °C. −1267.24 gives about 0.32 h⁻¹, consistent with the other
    rates. A unit test asserts μ_e0(15 °C) ≈ 0.3 h⁻¹.
  - *The diacetyl production rate k_dc is 1.27672×10⁻⁴ L·g⁻¹·h⁻¹.* Rodman
    Table 2 prints 1.27672×10⁻⁷, a second typo: with it the model peaks
    near 0.001 ppm diacetyl, while the paper's own Fig. 5d peaks near
    1.5 ppm and its Table 4 reports 0.20 and 0.21 ppm at the ethanol
    production time of the 11 °C and 13 °C isothermal runs. The 10⁻⁴ value
    (de Andrés-Toro's) reproduces both (0.21 and 0.22 ppm), and the Table 4
    test checks it. The consumption rate k_dm = 1.13864×10⁻³ is as printed.
  - The model was fitted to lager fermentations. For this ale the rates are
    taken 6.5 K below the beer's temperature, limited to the model's 8–24 °C,
    with an ale pitch of 2.5 g/L. Attenuation from 16.1 °P to about 3 °P then
    takes 5 to 6 days at a constant 66, 68, or 70 °F
    (`test_ale_attenuation_timing`). A step from 66 to 70 °F in the middle kills
    so much of the yeast that the model stops near 4 °P; the free rise of a real
    tank is slow enough to avoid that. Above 40 °C the yeast dies.
  - *A second brew blends into the first* by volume: heat, sugar, yeast,
    ethanol, and age. Blending alone leaves the batch short, because on the 48×
    clock the first brew is a week old when the second arrives
    ([§9.4](../range/simulation.md)).
- **Hop creep:** a first-order sugar source after dry hopping,
  dS/dt += k_hc(T)·dose·D_remaining, tuned to give 0.2–0.5 °P of extra
  attenuation over 3–5 days. No published rate constant was found, so the value is
  tuned, and it agrees with what is published: a dry-hopped beer lost 0.5 °P of
  apparent extract in 9 days (the Brewers Association's brief, Table 1), and most of
  the dextrins go in the first 48 hours (Oregon State University; 62 % of them here,
  at 66 °F). The rise in CO₂ and pressure is small, about a quarter of what the same
  sugar gives earlier: near terminal gravity the model's own ethanol term
  f = 1 − E/(0.5·S₀) is about 0.1, and it holds for the hops' sugar too. The
  hops add almost no diacetyl. A dose of the doser is the recipe's: 60 lb in its
  60 s, 2 lb/bbl of a full fermenter, into the vessel whose hop valve is open. A
  half-full one gets the same hops and twice the concentration.
- **Jackets:** each zone follows m·c_p·dT/dt = Q_ferm − U·A·(T − T_gly)·u_valve,
  with a jacket U of about 150–400 W/m²K. Silveira and Razuk calculate 201 to
  233 W/m²K for a cylindroconical fermenter, where the beer's own film (288 W/m²K)
  is the limit. The heat a jacket takes follows
  the glycol's flow, min(√(P/45 psig)/0.5, 1) of the full amount: all of it down to
  a quarter of the pump's design pressure, and none with the pumps off. The sum
  over the fermenters and the bright tanks is the cellar's load on the chiller.

**Carbonation** (`cellar`)

- Equilibrium volumes come from the ASBC/Zahm-Nagel relationship, as a
  common empirical fit in psig and °F:
  P = −16.6999 − 0.0101059·T + 0.00116512·T² + 0.173354·T·V + 4.24267·V
  − 0.0684226·V².
- This fit is in sea-level gauge pressure. CherryMountain adds the ambient
  pressure difference (14.7 − 12.1 = 2.6 psi):
  - 2.6 vol at 34 °F ≈ 10.2 psig at sea level ≈ **12.8 psig gauge on site**.
  - Who made the fit was not found, but it reproduces Zahm and Nagel's own chart:
    within 0.04 volumes from 32 to 45 °F and 5 to 25 psig (216 values). The tests
    check it against rows of that chart, and against Henry's law
    (k_H(298 K) ≈ 0.034 mol·kg⁻¹·bar⁻¹, with van 't Hoff temperature
    dependence), which agrees within 6 %.

**Relief valves** (`cellar`, `sim/cherrymountain_sim/relief.py`)

- Every FV and BBT has a pop-action PSV: it lifts when the head reaches
  15 psig, vents at most its rated 25 g/s (the BBT's worst credible inflow,
  the stone fully open plus the serving regulator, is about 11.4 g/s), and
  reseats once the head is down to 13.5 psig. That blowdown, 1.5 psi, is inside what
  ASME Section VIII allows a valve with an adjustable one when it is certified: 5 % of
  set or 3 psi, whichever is greater (UG-131(c)(3)). A lift shorter than a step
  still shows as lifted for that step.
- The vented CO₂ goes into the cellar room, so the building federate's CO₂
  balance and the [§6.7](../range/co2-life-safety.md) interlock see
  it. A spunding setpoint above the MAWP on an active FV (the tag's range ends
  at 40 psia, 27.9 psig) makes the PSV lift every few minutes; a stone forced
  open on a BBT lifts it within the hour.

**Glycol plant** (`utilities`)

- Reservoir energy balance: m·c_p·dT/dt = ΣQ_jackets + Q_HX2 + Q_pump + Q_room
  − Q_chiller. Q_pump is what the glycol pumps draw, 2.2 kW at full speed and with
  the cube of the speed below it. Q_room is what the reservoir and about 150 m of
  insulated piping take from the cellar's air, 100 W for each kelvin (2.2 kW at
  68 °F): they stand indoors, so the weather does not change it.
- The chiller's compressors and its refrigerant detector are in the mechanical room,
  and its air-cooled condenser is outdoors, so its capacity and COP depend on the
  outdoor temperature. The COP is 2.2 at 95 °F, with 0.045 more for each °F of cooler air,
  up to 3.8 ([§5.4](../background/automation.md#energy-benchmarks)). Glycol uses a
  constant c_p of 3.8 kJ/(kg·K). CoolProp's `INCOMP::MPG[0.35]` gives about
  3.75 at 28 °F.
- The return temperature is the supply's plus the users' heat over the flow that
  took it up. With the pumps stopped the glycol stands in the line and the
  reading stays.
- The OEM staging logic runs in the `utilities` federate, because the
  `glycol-chiller` points expose stage status, not stage commands.

**Steam, air, CO₂, RO, wastewater, CIP** (`utilities`)

- Lumped first-order models with tank volumes, mass balances, and
  pH/conductivity mixing.
- The neutralization tank is on the plant's drains and on the MSB: without
  that bus the dosing pumps stop and the discharge valve closes. What does not
  fit in a full tank spills, with its share of the acid or caustic, and is on
  record.
- The RO skid makes 10 gal/min while it runs. It fills a 1,000 gal permeate tank
  and runs on the level of it, on below 80 % and off at 95 %. The cold liquor tank
  takes up to 30 gal/min from the tank, and once that is empty only what the skid
  makes: nothing while the skid stands. A double-brew day takes about 1,250 to
  1,450 gal with the PLCs in control and 1,400 to 1,700 gal with the built-in
  operator, so the skid runs for 2 to 3 hours of it.
- CIP is a sequence model with temperature, conductivity, and flow, driven
  by PLC commands. The caustic comes from a tank that steam holds at 80 °C, so
  the supply takes its temperature in about 3 minutes. With the steam valve
  shut or the boiler out it does not get there, and the wash is not verified.
  Rinse water and acid come at room temperature, 20 °C.

**Bottling** (`packaging`)

- A SimPy model stepped at 1 s inside the federate.
- Each machine has a PackML state machine, a nominal rate, MTBF/MTTR jam
  distributions, and accumulation buffers. The time to the next jam is running
  time, so a line that stands does not jam. The state machine is a custom
  synchronous implementation that uses PackMLpy's transition table.
- The filler and the keg filler take BBT pressure and the CO₂ header's pressure
  as inputs, and every machine takes the compressed air's. The keg washer has a
  20 gal (75 L) hot water tank that its heater warms and each keg cools. Makers give
  15 gal (Ss Brewtech), 20 gal (Lawson Kegs), and 23 gal (Premier Stainless) for the
  caustic tank of such a washer. That a keg takes 4 L of it is an assumption.
- Produces bottle and case counts, rejects, and state times for OEE.

**Power** (`power`)

- OpenDSS via OpenDSSDirect.py, based on ot-sim's OpenDSS federate example
  (`testing/e2e/helics/opendss-federate.py` in patsec/ot-sim).
- 480 V three-phase circuit with a Vsource at 12.47 kV behind T-1.
- Loads are `Load` elements with kW from the other federates.
- PV is a `PVSystem` with irradiance from `weather`. The BESS is a
  `Storage` element with state of charge.
- Breakers and the ATS are switchable `Line` elements (`switch=yes`).
- **Genset:** a second `Vsource` on the EP-1 island bus, enabled only while
  the genset carries EP-1. OpenDSS needs a source element in every island, so
  this is a modeling convention.
- Bus energization comes from the breaker and ATS logic, not from OpenDSS:
  elements on a de-energized bus are disabled before each solve.

**Building** (`building`)

- The [§8.3](../range/building.md) RC and CO₂ models, with solar gains from the
  weather federate's irradiance.
