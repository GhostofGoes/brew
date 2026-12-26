---
description: The regulations, codes, and standards a real brewery like this answers to, and for each one whether the range models it, records it, or only documents it.
tags:
  - role:range-builder
  - role:blue-team
  - role:developer
---

# Standards and regulations

If CherryMountain were real, it would answer to the TTB, the FDA, OSHA, the Denver Fire
Department, the sewer district, the utility, and a few more. This page maps each rule onto the
part of the range it touches, and says what the range does with it.

Why should you care, on a cyber range? Because **the records these rules ask for are what an
attacker could falsify**, and the interlocks they ask for are what an attacker could defeat.
The range keeps the records and builds the interlocks. It doesn't do the paperwork.

!!! note "Read this before you quote it"

    The sources were read on 2026-11-09, by an AI agent, for a notional brewery. A row says so
    where only a secondary source could be reached (NFPA texts, ASHRAE 15 and 90.1, CGA G-6.5,
    ASME Section VIII, TTB rulings). **This isn't compliance advice.** Where a rule depends on
    the city or county, the stand-in jurisdiction is the City and County of Denver.

Every row ends with one of four words:

| Word | Meaning |
|---|---|
| **Modeled** | The control, interlock, or physics is in the range |
| **Recorded** | The range produces the record the rule asks for, in ground truth or the historian |
| **Documented** | Described here only. A real brewery would need it, and the range leaves it out on purpose |
| **N/A** | The rule doesn't reach a plant like this, and the row says why |

[Sources](../reference/sources.md#standards-regulations-and-safety-guidance) lists what was
read.

## Alcohol

| Rule | What it requires of a brewery like this | Range |
|---|---|---|
| 26 U.S.C. 5051(a)(2); 27 CFR 25.152 | Federal excise at $3.50/bbl on the first 60,000 bbl for a brewer producing not more than 2,000,000 bbl a year (no end date since Pub. L. 116-260); the general rate is $18/bbl. The brewer's notice, bond, and bonded premises of Part 25 come with it | Documented. The tax estimate is in [§5.3](../background/automation.md#practices-the-range-encodes) |
| 27 CFR 25.292, 25.293 | Daily records of materials, beer produced, bottled, racked, removed taxpaid and tax-free, returned, lost, destroyed, and tests of measuring devices, with daily summaries | Recorded in part: the packaging federate's bottle, case, and keg counts and the batch counts; FUXA's batch records are the record today, and its daily production report once it is built ([§12.2](control.md)). Materials, losses, and returns are not modeled |
| 27 CFR 25.297 | Brewer's Report of Operations, quarterly for a brewer owing not more than $50,000 a year | Documented |
| 27 CFR 25.300 | Records kept at the brewery, available in business hours, for not less than three years (TTB may add three); data-processing copies elsewhere must be retrievable within five business days | Recorded: the historian's `records` bucket keeps a daily copy of the packaging counts, rejects, BBT levels, and fermenter extract for three years, while the raw buckets keep 30 days ([§12.4](control.md)) |
| 27 CFR 25.142, 25.156, 25.157, 25.158 | Bottle marks (brewer, net contents, nature, place); net contents exact except for good-commercial-practice filling variation, and the quarterly barrel equivalent within 0.5 %; a keg more than 2 % over its rating taxed on the actual quantity; bottled beer computed from the case table (24 × 12 fl oz = 0.07258 bbl) to five decimals | Modeled and Recorded: the fill-level model, the quarterly variance, and the TTB barrel figures ([§9.6](../archive/simulation-validation.md)) |
| 27 CFR 7.21, 7.22 | A COLA before bottling or removal, unless the beer will not be shipped in interstate or foreign commerce (7.21(c)); label changes within TTB's allowances need no new COLA | Documented. A 2,500 bbl brewery selling through Colorado wholesalers may be intrastate-only |
| 27 CFR 7.65, 7.70; 27 CFR 16.21 | Alcohol content, if stated, within 0.3 percentage points of the label; net contents in U.S. units (metric optional, same field of vision); the Government Warning | Recorded in part: the cellar's ground truth carries each tank's ABV, worked out from its gravity readings, against the recipe's 7.1 % ([§9.6](../archive/simulation-validation.md)) |
| TTB Ruling 2020-2 (read through a secondary report) | A barley beer treated to remove gluten may say so with a qualifying statement, but not "gluten-free" | N/A: the flagship is a barley IPA with no such claim |
| C.R.S. 44-3-402 | The state manufacturer's (brewery) license: brewing, and sales to wholesalers; a brewer that wants to sell to retailers or consumers directly must hold a wholesaler's license (44-3-402(1)(b)). The sales-room privileges in 44-3-402(2) and (7) are for wineries and spirits manufacturers | Documented |
| C.R.S. 44-3-407(1)(b), 44-3-103(49) | A wholesaler's beer license may operate one sales room that sells and serves for on-premises consumption and sells sealed containers to go; the application is copied to the local licensing authority, which has 45 days to object on traffic, noise, or neighborhood grounds. This is how the taproom of a production brewery is licensed | Documented: CherryMountain is a manufacturer plus wholesaler's beer licensee with the taproom as its sales room. (The alternative, a brew pub license under 44-3-417, needs 15 % of on-premises income from food and caps wholesale sales to retailers at 300,000 gal/yr) |
| C.R.S. 44-3-503 | State excise of 8.0 cents per gallon on malt liquor, paid by the manufacturer by the 20th of the following month on a monthly return, with three-year records | Documented |

## Food safety

| Rule | What it requires | Range |
|---|---|---|
| 21 CFR 1.225–1.230 | A brewery manufactures food and must register as a food facility before operating and renew between October 1 and December 31 of each even-numbered year. It is not a "retail food establishment" (1.227) when most sales are to wholesalers; the taproom, which sells directly to consumers, would be | Documented |
| 21 CFR 117.5(i) | Subparts C (hazard analysis and preventive controls) and G (supply chain) do not apply to the alcoholic beverages at a TTB-regulated facility, nor to prepackaged non-alcohol food under 5 % of sales; subpart B current good manufacturing practice still applies | Documented. CIP is the sanitation control a CGMP program would audit, and its runs are Recorded ([§9.6](../archive/simulation-validation.md)) |
| 21 CFR Part 1 Subpart J (1.327, 1.337, 1.360) | One-up, one-down traceability records; no exclusion for alcoholic beverages; retention two years for food with a shelf life over six months, one year for 60 days to six months, six months under 60 days | Documented. Lot codes on cases and kegs would come from the date coder and the batch ID ([§6.3](process.md#brewhouse)) |
| 6 CCR 1010-2 (Colorado Retail Food Establishment Rules) | Incorporates the 2022 FDA Food Code (as of 2023-01-18), effective 2024-03-16, for establishments that store, prepare, or package food for consumers; enforced by the local public health agency | Documented for the taproom. The cold room's 36 °F setpoint and door-open minutes are Modeled on the BAS ([§8.1](building.md)) |

## Life safety, fire, and equipment

| Rule | What it requires | Range |
|---|---|---|
| 29 CFR 1910.1000 Table Z-1; NIOSH | CO₂ PEL 5,000 ppm TWA (no OSHA STEL); NIOSH REL 5,000 ppm TWA and 30,000 ppm STEL; IDLH 40,000 ppm | Modeled: the alarm tiers ([§5.3](../background/automation.md#practices-the-range-encodes), [§6.7](co2-life-safety.md)) |
| 2021 IFC §5307.3 (Colorado DFPC adopts the 2021 IFC unamended) | For an insulated liquid CO₂ beverage system over 100 lb indoors: ventilation or gas detection with sensors within 12 in of the floor, a supervisory alarm at 5,000 ppm and a local alarm at 30,000 ppm | Modeled in the cellar: four low-mounted sensors, purge fans at 5,000 ppm, alarms at 15,000 and 30,000 ppm |
| Denver Fire Department policy *IFC 5307* (effective 2020-06-15; Denver's amended §5307, with NFPA 55 Chapter 13; written for an earlier fire code, and whether it still applies under Denver's 2025 code was not confirmed) | Alarm set points of **5,000 ppm TWA (self-resetting), 15,000 ppm (latching), 30,000 ppm (latching)**; detectors 12–24 in above the floor at every point of use and supply tank area; exhaust within 12 in of the floor at 1 cfm/ft², negative pressure, held under 5,000 ppm; at 30,000 ppm, strobes and horns, **an automatic system shutoff valve that fails closed on loss of power or detection**, evacuation, and an annunciator and graphic map outside the hazard area; signage; construction permits over 100 lb, a separate compressed-gas permit at 686 lb of CO₂ (1,100 lb liquid), an engineered foundation and permit for bulk tanks over 2,000 lb; annual operational permit and inspection; relief valves piped outdoors; hydrostatic test dates on tanks | Modeled: the three tiers, the sensor height, the carbonation inhibit at 15,000 ppm, the **automatic fail-closed supply shutoff** at 30,000 ppm (a hardwired relay in series with the bulk valve's solenoid, latched in plc-utilities until an operator reset; the valve also closes, without a latch, while its supply EP-1 is dead, and the detection has a battery), **detection at the bulk tank and vaporizer, the filler, and the cold room and draft system** with the same tiers, the area exhaust, and the horns and strobes ([§6.7](co2-life-safety.md)). Documented: the annunciator with its graphic map and the fire-alarm tie-in (the range has no fire alarm system), latching of tiers 2 and 3 at the detection panel itself (the BAS tiers self-clear with a 10 % deadband; the latch is at the shutoff and in FUXA's acknowledged alarms), signage, and permits |
| 29 CFR 1910.146 | Fermenters, bright tanks, the mash tun, and the kettle are permit-required confined spaces when CO₂ or oxygen deficiency can be present: a written program, an entry permit signed by the entry supervisor, an attendant, atmospheric testing in the order oxygen, flammables, toxics, rescue arrangements, and canceled permits kept one year | Modeled in part: a per-vessel entry permit bit on plc-cellar and plc-brewhouse locks out the vessel's CO₂, glycol, steam, outlet, and CIP, and a Critical alarm latches when a locked output is written ([§6.8](confined-space.md)). The written program, permit, attendant, testing, and rescue are Documented. The CO₂ readings an attendant would log are Recorded |
| 29 CFR 1910.147 | Lockout/tagout procedures for servicing, training, and an annual inspection of each procedure, certified | Documented. PackML's Maintenance mode is the nearest control-system feature ([§6.3](process.md#brewhouse)) |
| 29 CFR 1910.212; 1910.28 | Point-of-operation and nip-point guarding on the mill, conveyors, filler, and labeler; fall protection at 4 ft on the fermenter platforms and stair landings | Documented; packaging jam photo-eyes are Modeled |
| 29 CFR 1910.1200 | Hazard communication: a written program, GHS labels, SDSs available each shift, training; the 2024 update (GHS Revision 7) with employer compliance dates of 2026-11-20 for substances and 2028-05-19 for mixtures | Documented (caustic, acid, PAA, glycol, CO₂) |
| 29 CFR 1910.119 Appendix A; 40 CFR 68.130 | PSM and RMP list ammonia (10,000 lb), chlorine, peracetic acid above 60 % (PSM 1,000 lb; RMP 10,000 lb), nitric acid; CO₂, sodium hydroxide, phosphoric acid, and propylene glycol are not listed | N/A: no ammonia (glycol chiller), CIP chemicals below listing concentrations or quantities. Colorado has no state OSHA plan, so federal OSHA applies |
| 40 CFR 370.10; 40 CFR 355 Appendix A | EPCRA Tier II at 10,000 lb for a hazardous chemical, or 500 lb (or the TPQ if lower) for an extremely hazardous substance: peracetic acid TPQ 500 lb, nitric acid 1,000 lb, sulfuric acid 1,000 lb; CO₂ and NaOH are not EHS | Documented. The 6,000 lb bulk CO₂ tank is under 10,000 lb; a PAA inventory over 500 lb or a caustic inventory over 10,000 lb would trigger reporting, and the CIP tank sizes are not specified |
| 7 CCR 1101-5 (Colorado Boiler and Pressure Vessel Regulations) | Boilers and pressure vessels within the scope of ASME Sections I, IV, and VIII; an electric boiler is a boiler; steam over 15 psig is a Section I power boiler (annual internal and external inspection), steam at or under 15 psi a Section IV heating boiler (certificate inspection every two years); pressure vessels as ASME VIII scopes them | Modeled: the 200 kW electric boiler is specified as an ASME Section IV low-pressure steam boiler, 15 psig MAWP with the safety valve set at 15 psig (`UTL.STM`), and operates at 12 psig so it does not ride its safety valve; the valve caps the header in the simulation and its lifts are counted, and the low-water cutoff is Modeled. The certificate inspection is Documented. Whether the 15 psig MAWP unitanks fall inside Section VIII's scope turns on U-1(c)(2), which was not read; the Brewers Association's position (not fetched) is that brewery pressure vessels do |
| ASHRAE 15 (read through ACHR News) and EPA 40 CFR 84 Subpart C | A machinery room, with a refrigerant detector that alarms at the occupational exposure limit for an A1 refrigerant, when the charge per circuit exceeds the refrigerant concentration limit for the room; from 2026-01-01, leak-rate calculation at every top-off of an appliance holding 15 lb or more of HFC, and repair within 30 days above 30 % a year for industrial process refrigeration. An appliance of 15 lb to under 500 lb that went above that rate is then inspected once a year after the repair is verified, until it has stayed below the rate for a year (84.106(g)) | Modeled and Recorded: the chiller holds 45 lb of R-410A (an HFC appliance over 15 lb), its detector `UTL.CHL.AT01.PV` alarms High at the 1,000 ppm exposure limit, a large loss trips the OEM controller on low suction, and each recharge writes a ground-truth charge record with the leak rate by the annualizing method against the 30 %/yr trigger (`refrigerant-leak` event). The machinery-room requirements and the inspections after a leak are Documented |
| EPA 40 CFR 84 Subpart B, 84.54(c)(5)(i) | From 2026-01-01, no new chiller for industrial process refrigeration may be installed with a refrigerant of GWP 700 or more, when its fluid leaves above −30 °C | Documented. R-410A has a GWP of 2,088, so the range's chiller is one that was installed before 2026. A replacement would need a refrigerant under 700, today mostly mildly flammable (A2L), for which the detector's purpose and set point would change |
| NFPA 855 (2023 edition per the ACP explainer; 2026 edition per UL) and UL 9540/9540A | ESS listed to UL 9540, UL 9540A fire-propagation test data, hazard mitigation analysis, emergency response plan, explosion control (NFPA 68 or 69), commissioning and decommissioning plans; the 2026 edition adds installation-level large-scale fire testing | Modeled: the BMS hottest-cell temperature and an enclosure off-gas detector on `bess-pcs`, with the PCS tripping at 140 °F or on off-gas (`bess-thermal` event). Listing, test data, the hazard mitigation analysis, explosion control, and the plans are Documented ([§7.2](power.md)) |
| CGA G-6.5 (edition not verified) and NFPA 55 Chapter 13 | Small stationary insulated CO₂ supply systems; the Denver policy incorporates NFPA 55 Chapter 13 by reference | Documented |

## Environment

| Rule | What it requires | Range |
|---|---|---|
| 40 CFR 403.5 | No discharge with pH under 5.0 (unless the works is designed for it), no heat that takes the plant above 40 °C, no oxygen-demanding slug that causes interference; local limits where the POTW has a pretreatment program | Modeled: the discharge permissive at pH 6.0–9.0 |
| Metro Water Recovery Rules and Regulations (2026): §2 item 85, §6.13, §6.14, §6.16, §6.18 | Significant industrial user at 25,000 gal/day of process wastewater, 5 % of plant capacity, or by designation; prohibited discharges as above plus a slug limit of five times the 24-hour average for 15 minutes; sector control programs; local limits; a Wastewater Discharge Information Form from every non-domestic user | Recorded: the daily discharge record and hourly pH samples a permit's self-monitoring asks for ([§9.6](../archive/simulation-validation.md)). The WDIF, permit, surcharges (BOD and TSS), and slug control plan are Documented |
| Colorado industrial stormwater general permit COR900000 (renewed effective 2024-07-01; read through a consultant's summary) | Coverage, or a no-exposure certification, for industrial activity exposed to stormwater (grain silo, CO₂ tank, loading dock) | Documented |
| 5 CCR 1001-5 Regulation 3, Part A §II (APEN) | An APEN for any point with uncontrolled actual emissions of 2 tons/yr of a criteria pollutant (1 ton/yr for the nonattainment pollutant in a nonattainment area; 250 lb/yr of a non-criteria pollutant), renewed every five years; CO₂ is not a reportable pollutant (II.D.1.oo); the small gas-fired equipment exemption excludes internal combustion engines (II.D.1.k) | Documented. The electric boiler has no combustion emissions; fermentation CO₂ is exempt; the fermentation and filling ethanol are not quantified here; the 100 kW diesel is the one source that needs an APEN determination |
| 40 CFR 60 Subpart IIII (60.4211(f)) | An emergency stationary engine: unlimited emergency hours, at most 100 hours a year of maintenance checks and readiness testing, of which at most 50 may be non-emergency use, and none of those for peak shaving | Recorded: the genset's calendar-year test hours against the 100 h cap ([§7.3](power.md)). The BESS, not the genset, does the peak shaving |
| Water supply | Municipal supply assumed ([§3.1](process.md#the-site)); a well would bring Division of Water Resources permitting and, with 25 or more regular users, public water system rules (not researched to primary sources) | N/A by assumption |

## Electrical, DER, and energy

| Rule | What it requires | Range |
|---|---|---|
| NFPA 70 (2023 edition as read; Colorado has been on the 2026 NEC since 2026-08-01) Articles 700, 701, 702, 705.12 | Emergency wiring independent of other wiring; standby classifications; interconnected-source busbar limits | Documented ([§7.2](power.md)) |
| NFPA 110 (read through the Minnesota Department of Health summary of the 2010 edition) | Weekly inspection; monthly exercise of a diesel set for at least 30 minutes at not less than 30 % of nameplate kW or the manufacturer's exhaust temperature; an annual supplemental load test (50 % for 30 minutes, then 75 % for 60 minutes) when the monthly load falls short; monthly transfer-switch operation; written records of inspections, tests, exercising, and repairs (8.3.4) | Modeled and Recorded: the exercise under load and the run log ([§7.3](power.md)) |
| IEEE 1547-2018, IEEE 1547.1-2020, UL 1741 SB (September 2021) | Cease to energize within 2 s of an island; enter-service delay; ride-through; a communications interface; certification to SB where the jurisdiction requires it | Modeled ([§7.3](power.md), [§7.5](power.md)) |
| 4 CCR 723-3 Rules 3853, 3855, 3857 | Level 1 for inverter systems up to 25 kW AC; Level 2 fast track above that, up to 2 MW on a 5–15 kV line (3 MW near a substation); certification to IEEE 1547-2018 and UL 1741 (UL 1741 SA was the transitional listing); commissioning tests per IEEE 1547.1 | Documented: 100 kW of PV and 100 kW of BESS go through Level 2 |
| 4 CCR 723-3 Rule 3664 | Net metering for an investor-owned utility's customer up to 120 % of average annual consumption and the service entrance capacity; monthly 1:1 credit carryover; annual true-up at the utility's average hourly incremental cost. The statute behind it allows retail distributed generation up to 200 % of the expected annual consumption (C.R.S. 40-2-124(1)(a)(VIII)); the rule has 200 % only for the shares of a multi-unit property (3664(i)) | Modeled in part: the meter counts export as zero revenue ([§9.3](simulation.md)); the 100 kWac array is well under the stricter 120 % of a 340 MWh/yr load. The model has no cap of its own |
| NFPA 855, UL 9540 | See [§18A.3](#life-safety-fire-and-equipment) | Documented |
| NERC CIP | Applies to Bulk Electric System facilities: transmission at 100 kV or higher and generation over 20 MVA (75 MVA aggregate), with behind-the-meter generation excluded when its net capacity to the BES is 75 MVA or less (BES definition, Inclusion I2, Exclusion E2) | N/A: a 480 V retail customer with 0.2 MW of DER. The utility DERMS link ([§7.5](power.md)) is a distribution matter |
| Energize Denver (Ordinance 21-1310, passed 2021-11-22; rules V6 adopted August 2026) | Buildings of 5,000 sq ft and over: 25,000 sq ft and larger benchmark annually by June 1 in ENERGY STAR Portfolio Manager and meet EUI targets; 5,000–24,999 sq ft meet prescriptive options | Documented: at about 18,000 sq ft the brewery is in the prescriptive class. The revenue meter, PV, and HVAC points carry the data benchmarking would use |
| Building Performance Colorado (HB21-1286) | Benchmarking and performance standards for buildings of 50,000 sq ft and larger (the threshold is confirmed only indirectly, by Denver's reference to aligning its large-building options with the state program) | N/A at 18,000 sq ft |

## Building automation

| Standard | What it says | Range |
|---|---|---|
| ANSI/ASHRAE 135-2024 | The current BACnet standard, including BACnet/SC configuration and certificate management | Modeled as BACnet/IP with BBMDs on purpose ([§8.3](building.md), [§10.4](network.md)) |
| BACnet Secure Connect (SSPC 135 whitepaper) | TLS, hub-and-spoke, no broadcasts, no BBMDs, firewall-friendly | Documented as the real-world upgrade the range deliberately does not adopt |
| 2021 IECC / ASHRAE 90.1, 62.1 (not read) | DCV, economizer, scheduling and setback for a unit like RTU-1 | Modeled in simplified form ([§8.1](building.md), [§8.3](building.md)) |
| ASHRAE Guideline 36 (2018; 2021 added plants); 223P (public review 2024) | Standard sequences; semantic tags | Documented |

## ICS cybersecurity

| Source | What it asks for | Range |
|---|---|---|
| ISA/IEC 62443-3-2, 3-3 | Zones and conduits, security level targets | Modeled ([§10](network.md)) |
| IEC 62443-2-4:2023 (Edition 2.0, 2023-12-15) | Security program requirements for the integrator and service provider during integration and maintenance, remote access among them | Modeled in part: the vendor path has a jump host, TOTP, session recording, a tunnel allow-list, and approved-window detections ([§13](vendor-access.md), [§14](monitoring.md)). Named accounts per technician are Modeled ([§13](vendor-access.md)). TOTP is not phishing-resistant MFA: an accepted training-range risk, with FIDO2/WebAuthn as what a real site would use (§13). **Not in the range, by the owner's decision:** a per-session authorization (ticket) and time-boxed enablement of the vendor's tunnel peer |
| NIST SP 800-82r3 (the draft of Rev. 4 came out on 2026-09-21 and was not read) | OT security baseline | Modeled ([§10](network.md), [§13](vendor-access.md), [§14](monitoring.md)) |
| NIST CSF 2.0 | Govern, Identify, Protect, Detect, Respond, Recover | The Govern function (policy, roles, supplier risk) is Documented only |
| CISA Cross-Sector CPGs 2.0 (2025-12-10) | Goals most relevant here: 2.A asset inventory, 2.E network topology, 3.A default passwords, 3.F MFA, 3.I segmentation, 3.O backups, 3.Q log collection and storage, 3.R unauthorized devices, 3.S internet-facing devices, 1.C incident response plans, 5.B incident reporting | Modeled: 2.A (plant.yaml, NetBox in Malcolm), 2.E (this document), 3.A (per-experiment secrets), 3.F (Guacamole TOTP), 3.I (§10), 3.Q (Wazuh, Malcolm), 3.R (new-host detection), 3.S (only WireGuard UDP 51820 is exposed). Documented: 3.O (exports at cleanup, no restore drill), 1.C, 5.B |
| CISA, FBI, EPA, DOE, *Primary Mitigations to Reduce Cyber Threats to OT* (2025-05-06) | Remove OT from the public internet; change default passwords; secure remote access with a private connection, VPN, and phishing-resistant MFA; segment IT and OT with a DMZ; keep the ability to run OT manually | Modeled, with the MFA caveat above; the autopilots and the hardwired CO₂ relay are the manual-operation case ([§6.7](co2-life-safety.md), [§9.6](../archive/simulation-validation.md)) |
| NSA/CISA, *Selecting and Hardening Standards-based Remote Access VPN Solutions* (2021-09-28) | Prefer standards-based (IKE/IPsec) validated VPNs, strong authentication, minimal features, prompt patching | Documented: the range uses WireGuard for the vendor and IPsec for the utility, which is a teaching contrast, not a compliance claim |
| NERC CIP; TSA pipeline and rail directives; FDA | See [§18A.5](#electrical-der-and-energy); no pipeline or rail; FDA has no cybersecurity rule for food facilities | N/A |
| Food and Ag-ISAC | Sector threat intelligence and practices (its report on managing end-of-life technology, written after attacks on refrigeration controllers, is on point for `glycol-chiller`) | Documented |
| Colorado Privacy Act, C.R.S. 6-1-1304 | Applies to controllers processing data of 100,000 or more Colorado consumers a year, or 25,000 with data sales | N/A for a brewery of this size; the taproom's customer data is business IT, out of scope |
| PCI DSS v4.0.1 | Cardholder data environment segmentation and controls | N/A: no POS is deployed ([§2](goals.md)); the CORP zone is the attach point |
| NIST SP 800-92 Rev. 1 (draft, 2023-10-11); OMB M-21-31 (2021-08-27) | Log management planning; the federal benchmark of 12 months active plus 18 months cold storage (30 months) | Modeled for the range: a retention target per store (Wazuh alerts 30 days and archives 7, Malcolm metadata pruned at 24 GB, Arkime pcap by free space, historian 30 days with a 3-year records bucket), with the disks sized to it; the 30-month M-21-31 model and its 72 h of full pcap are Documented as a shortfall ([§14](monitoring.md)) |
| CIRCIA | 72-hour covered-incident and 24-hour ransom-payment reporting once the final rule is in force; the April 2024 proposal reached the Food and Agriculture sector only through the size-based criterion. CISA sent the final rule to the White House for review on 2026-10-01, and on 2026-12-25 no publication of it was found | Documented: a brewery below the small-business size standard would likely be outside it; the SOC's evidence (Malcolm, Wazuh, Guacamole recordings) is what a report would draw on |

## Industry practice

| Source | Practice | Range |
|---|---|---|
| Brewers Association, *Water and Wastewater: Treatment/Volume Reduction Manual* | Untreated brewery effluent pH 3–12, BOD 600–5,000 ppm, TSS 200–1,500 ppm; pre-treated end of pipe pH 6–9, BOD 100–400 ppm; fermentation and filtration waste are about 3 % of volume but 97 % of BOD, so side-stream them; equalize pH in a tank before the sewer (a Colorado small-brewer example uses a 500 gal tank) | Modeled: the neutralization tank, dosing, and permissive; the BA ratios check [§5.4](../background/automation.md#energy-benchmarks) |
| MBAA CO₂ safety; Brewers Association confined-space guidance (the BA page could not be fetched) | Detection, ventilation, evacuation alarms; permit-required entry | Modeled and Documented as above |
| ANSI/ISA-18.2-2016, ANSI/ISA-101.01-2015, ANSI/ISA-88.00.01-2010, ISA-TR88.00.02-2022 | Alarm management, HMI, batch, PackML (all current editions) | Modeled ([§5.2](../background/automation.md#the-standards), [§6.5](process.md#alarms)) |

## Gaps the review found

| # | Gap | Source | Disposition |
|---|---|---|---|
| 1 | The genset exercise ran unloaded, and nothing recorded runs or hours | NFPA 110 (monthly test under load, records); 40 CFR 60.4211(f) | Implemented in the power federate with tests; `genset-exercise` event ([§7.3](power.md)) |
| 2 | No wastewater discharge record for the POTW permit | 40 CFR 403.5; Metro §6.14; permit self-monitoring | Implemented in the utilities federate (ground truth) |
| 3 | CIP "verification record" of [§5.3](../background/automation.md#practices-the-range-encodes) existed only as a sentence | FDA CGMP sanitation records; BA practice | Implemented in the utilities federate |
| 4 | Fill-level inspection was a fixed 0.5 % reject with no net-contents basis | NIST HB 133 Table 2-6; 27 CFR 25.142(d), 25.156, 25.158 | Implemented in the packaging federate |
| 5 | No automatic CO₂ supply shutoff at the 30,000 ppm tier | Denver DFD policy IFC 5307 | Implemented: a hardwired shutoff relay in series with the valve, latched in plc-utilities, in the sim, plant.yaml, the PLC, and the detections ([§6.7](co2-life-safety.md)) |
| 6 | CO₂ detection only in the cellar; none at the bulk tank and vaporizer, the filler, or the taproom cold room and draft system | Denver DFD policy IFC 5307 (every point of use and supply tank area) | Implemented on bas-vent: three sensors with the cellar's tiers, area exhaust, horns and strobes; the annunciator and fire-alarm tie-in are documented ([§6.7](co2-life-safety.md)) |
| 7 | No confined-space entry interlock on the vessels | 29 CFR 1910.146 | Implemented in plc-cellar and plc-brewhouse, with the CIP peer bits and detections ([§6.8](confined-space.md)) |
| 8 | No refrigerant leak detection or charge record for the chiller | ASHRAE 15; 40 CFR 84 Subpart C | Implemented: detector point, alarm, low-charge trip, charge record |
| 9 | No BESS cell-temperature or off-gas monitoring | NFPA 855 | Implemented: cell temperature and off-gas points, alarms, PCS trip |
| 10 | Boiler class not stated | 7 CCR 1101-5 | Implemented: Section IV, 15 psig MAWP, safety valve at 15 psig, operated at 12 psig |
| 11 | Historian keeps 30 days; TTB and Colorado want three years of records | 27 CFR 25.300; C.R.S. 44-3-503(6) | Implemented: a 3-year `records` bucket fed daily by an InfluxDB task, not a longer raw retention ([§12.4](control.md)) |
| 12 | Vendor access has no per-session approval, per-technician accounts, or time-boxed enablement; TOTP is not phishing-resistant | IEC 62443-2-4; CISA primary mitigations | Named accounts implemented; TOTP recorded as an accepted risk with FIDO2/WebAuthn as the real-site answer; per-session approval and time-boxed peers excluded by the owner ([§13](vendor-access.md)) |
| 13 | SIEM and NSM retention not set against any target | NIST SP 800-92r1; M-21-31 | Implemented: per-store targets, ISM and Malcolm pruning; the pcap shortfall documented ([§14](monitoring.md)) |
| 14 | Licensing, permits, registrations, training, written programs, APEN, stormwater, Tier II | TTB, Colorado LED, FDA, OSHA, DFD, CDPHE, EPCRA | Documented only (notional range) |
| 15 | The `plantevent` SCORCH component does not know `genset-exercise` | this review | Implemented: plantevent posts `genset-exercise` (and `cip-panel`), and the app's KPIs carry the genset test hours left under the cap |
