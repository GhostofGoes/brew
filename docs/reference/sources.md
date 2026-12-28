---
description: Every source behind the design - open data, papers for the models, standards and regulations, brewery case studies, software, and prior ranges.
tags:
  - role:developer
  - role:range-builder
---

# Sources

These are all the sources used in the analysis behind the design. Links were current as of
2026-11-09, and those that had stopped working by 2026-12-25 were replaced or marked. The
standards that a law has made its own (NFPA 1, 70, and 72) were read on the Internet Archive, as
scans with machine-read text. Where a figure rests on a secondary source, both are listed.

## Open data

| Dataset | Use | Link | License / terms |
|---|---|---|---|
| Public Service Company of Colorado, *Electric Tariff*, COLO. PUC No. 8 Electric (the file of 2026-11-11, 545 pages), read 2026-12-25 | SV-SGT schedules, base rates, on-peak window, holidays, demand interval (§7.4) | <https://www.xcelenergy.com/company/rates_and_regulations/rates/rate_books> (the page links to the file) | Public tariff on file with the Colorado PUC |
| The same utility, *Summary of Electric Rates as of 10-19-26*, read 2026-12-25 | SV-SGT all-in rates: GRSA, riders, and totals (§7.4) | the same page | Public document |
| EnergyPlus TMY3 weather: `USA_CO_Golden-NREL.724666_TMY3.epw`, `USA_CO_Denver-Aurora-Buckley.AFB.724695_TMY3.epw` | Weather federate, building and PV models (§8.3, §9.2) | <https://github.com/NatLabRockies/EnergyPlus> (weather directory) | Distributed with EnergyPlus; confirm the EPW redistribution terms |
| NREL National Solar Radiation Database (NSRDB) | Alternative weather and irradiance source | <https://nsrdb.nlr.gov/>, <https://registry.opendata.aws/nrel-pds-nsrdb> | Free with an API key; CC BY (3.0 US / 4.0, listings differ) |
| Brewers Association 2014–2018 Five-Year Sustainability Benchmarking Report | Electricity, natural gas, and water benchmarks by size class (§5.4) | <https://cdn.brewersassociation.org/wp-content/uploads/2020/04/2014-2018-Five-Year-Sustainability-Benchmarking-Report.pdf> | BA publication |
| Brewers Association benchmarking tool and sustainability manuals | Energy, water, wastewater KPIs | <https://www.brewersassociation.org/> | BA members/public |
| Brewers Association *Energy Usage, GHG Reduction, Efficiency and Load Management Manual* (E Source and EPA data) | Electric end-use shares, 12 to 22 kWh/bbl (§5.4) | <https://cdn.brewersassociation.org/wp-content/uploads/2017/05/Sustainability_Energy_Manual.pdf> | BA publication |
| Galitsky et al., *Energy Efficiency Improvement and Cost Saving Opportunities for Breweries*, LBNL-50934 (2003) | Electric end uses of U.S. and U.K. breweries (§5.4) | <https://www.osti.gov/servlets/purl/819468> | U.S. government publication |
| Peterson et al., *Frontiers in Sustainable Food Systems* (2022), doi 10.3389/fsufs.2022.1028520 | Electricity of a California microbrewery by end use, its Figure 2 (§5.4) | <https://www.frontiersin.org/articles/10.3389/fsufs.2022.1028520/full> | CC BY |
| York YCAL air-cooled scroll chillers, form 150.67-EG1 (Johnson Controls, 2015) | EER by water and air temperature, glycol and altitude factors (§5.4, §9.3) | <https://ecochillers.net/wp-content/uploads/2023/07/ycal_chiller_specs.pdf> | Manufacturer's catalog |
| BiboCombi keg washers and fillers (Bibotech); Premier Stainless two-station keg washers | Rates of semi-automatic keg machines: 20 to 24 and up to 24 kegs/h (§3.1) | <https://bibotech.eu/bibocombi/>, <https://www.premierstainless.com/multiple-station-keg-washers/> | Manufacturers' pages |
| *Yours for Good Fermentables*, 2016-06-17, quoting the Brewers Association's economist on its survey | Draught share of small breweries (§3.1); the association's own article could not be read | <https://www.yoursforgoodfermentables.com/2016/06/buy-local-buy-good-and-buy-on-draft.html> | Blog |
| Idaho Power brewery and winery tip sheet (citing E-Source) | Electric end-use shares (§5.4) | <https://docs.idahopower.com/pdfs/energyefficiency/businesstips/Commercial_Tip_Sheets_Breweries_Wineries.pdf> | Public utility publication |
| BeerJSON schema, 1.0.2 | Recipe data format (§3.2) | <https://github.com/beerjson/beerjson>, <https://beerjson.github.io/beerjson/recipe.json.html> | MIT |
| Kaggle beer recipes (Brewer's Friend scrape, about 60k recipes) | Recipe plausibility reference | <https://arxiv.org/pdf/2505.17039> (study describing the data) | Per dataset terms |
| Kaggle "Brewery CSV" (batch-level operations data) | Evaluated; batch summaries only, no time series | <https://www.kaggle.com/datasets/abcbbong/brewery-csv> | Per dataset terms |
| Open Brewery DB | Evaluated; brewery directory only | <https://www.openbrewerydb.org/>, <https://github.com/openbrewerydb/openbrewerydb> | Open data |
| Fermentrack log format | Schema model for synthetic fermentation CSVs (§9.5) | <https://github.com/thorrak/fermentrack> | MIT |

## Papers and technical sources (models)

- Rodman, A. D. and Gerogiorgis, D. I. (2016). "Multi-objective process
  optimisation of beer fermentation via dynamic simulation." *Food and
  Bioproducts Processing*, doi:10.1016/j.fbp.2016.04.002. Reproduces the de
  Andrés-Toro beer fermentation model with corrected equations and
  parameters (8–24 °C, validated against over 200 fermentations). Two
  misprints matter here: Table 1's μ_e0 B constant and Table 2's diacetyl
  production rate (§9.3); its Table 4 is the validation target of the
  fermentation tests. Open accepted manuscript:
  <https://www.pure.ed.ac.uk/ws/files/24789868/FBP_03_2016.pdf>
- de Andrés-Toro, B. et al. (1998). "A kinetic model for beer production
  under industrial operational conditions." *Mathematics and Computers in
  Simulation* 48:65–74. The original source. Rodman's Table 1 (μ_e0) and
  Table 2 (k_dc) typos are resolved in §9.3.
- Rodman, A. D. (PhD thesis, University of Edinburgh), beer fermentation
  modeling and optimization: <https://era.ed.ac.uk/handle/1842/36020>
- Beer fermentation parameter estimation (2019), open access:
  <https://core.ac.uk/download/363992347.pdf>
- Gee, D. A. and Ramirez, W. F. (1988), *Biotechnology and Bioengineering*
  31:224; (1994) *Journal of the Institute of Brewing* 100:321. The model
  and parameters appear in the public COMSOL documentation:
  <https://doc.comsol.com/6.4/doc/com.comsol.help.models.chem.beer_fermentation/beer_fermentation.html>
- Saarni, A., Miller, K. and Block, D. (2020). "A Multi-Parameter,
  Predictive Model of Starch Hydrolysis in Barley Beer Mashes."
  *Beverages* 6(4):60, doi:10.3390/beverages6040060, open access:
  <https://mdpi-res.com/d_attachment/beverages/beverages-06-00060/article_deploy/beverages-06-00060.pdf>
- Brandam, C. et al. (2003). "An original kinetic model for the enzymatic
  hydrolysis of starch during mashing." *Biochemical Engineering Journal*.
  The two-enzyme mash kinetics.
- Müller (2000), high-temperature mashing ODE model:
  <https://pages.mtu.edu/~struther/Courses/OLD/Other/Older/3521_10/ClassNotebooks/EnzymeandMicroTech_V27_p337-344_2000_Brewing_ODE.pdf>
- Silveira, R. G. and Razuk, P. C. (2009). "Thermal analysis of direct
  cooling systems in cylindroconical fermenters." *Proceedings of COBEM 2009*
  (ABCM). States that fermentation releases 586.6 kJ (140 kcal) per kg of
  extract, the heat of fermentation used in §9.3, and calculates the jacket's U
  (Table 1, p. 7, and p. 8):
  <https://www.abcm.org.br/anais/cobem/2009/pdf/COB09-0046.pdf>
- Tinseth, G. (1997). Hop utilization formula. The original page on realbeer.com
  is gone; BeerSmith gives the same formula and constants:
  <https://beersmith.com/blog/2021/09/23/hop-utilization-models-for-beer-brewing-compared/>
- Rager, J. (1990). "Calculating Hop Bitterness in Beer." *Zymurgy* special
  issue.
- Palmer, J. *How to Brew* (Brewers Publications), the strike water
  temperature equation checked in §9.6: <https://howtobrew.com/>
- Sander, R. (2015). "Compilation of Henry's law constants (version 4.0) for
  water as solvent." *Atmospheric Chemistry and Physics* 15:4399–4981,
  doi:10.5194/acp-15-4399-2015. The CO₂ constant used to cross-check the
  Zahm-Nagel fit (§9.3, §9.6): <https://henrys-law.org/>
- ANSI C84.1, *Electric Power Systems and Equipment: Voltage Ratings (60
  Hertz)*, the Range A voltage limits used in the power-flow checks (§9.6).
- Hosom, J. P. mIBU (whirlpool/hop-stand utilization):
  <https://jphosom.github.io/alchemyoverlord/ibu_mIBU.html>; the method post
  that gives the temperature function used in §9.3, U_rel(T) =
  2.39×10¹¹·e^(−9773/T) (its Eq. [8], relative to boiling):
  <https://jphosom.github.io/alchemyoverlord/blog/06-a-modified-ibu-measurement-especially-for-late-hopping-and-whirlpool-hops/alchemyoverlord-blog-content06.html>;
  SMPH model FAQ:
  <https://jphosom.github.io/alchemyoverlord/ibu_SMPH_FAQ.html>
- Malowicki, M. G. and Shellhammer, T. H. (2005). Isomerization and
  degradation kinetics of hop acids in a model wort-boiling system. *Journal
  of Agricultural and Food Chemistry* 53(11). The basis for the altitude
  isomerization derating.
- Hop creep: Brewers Association technical brief (Stokholm and Shellhammer;
  Table 1, a beer 9 days after dry hopping):
  <https://cdn.brewersassociation.org/wp-content/uploads/2020/05/Hop-Creep-%E2%80%93-Technical-Brief.pdf>;
  the dextrins of the first 48 hours (PDF p. 24 of a thesis at Oregon State
  University): <https://ir.library.oregonstate.edu/downloads/kw52jg829>; hop
  amylase activity, *Journal of the Institute of Brewing*:
  <https://jib.cibd.org.uk/index.php/jib/article/view/75>
- "BT Troubleshooter: Hop Utilization, Keg Carbonation" (*Brewing Techniques*),
  Table I: volumes of CO₂ by pressure and temperature, adapted from Zahm and
  Nagel's chart, which the fit of §9.3 is checked against:
  <https://www.hogtownbrewers.org/brewschooldocs/Carbonation-Chart.pdf>
- brewday IBU utilities (Tinseth/Rager reference implementation):
  <https://brewday.readthedocs.io/en/latest/api/utilities/hops.html>
- High-elevation brewing (boiling point and utilization at altitude), *BYO*:
  <https://byo.com/articles/high-elevation-brewing/>
- ISO 13790 5R1C implementation (RC_BuildingSimulator):
  <https://github.com/architecture-building-systems/RC_BuildingSimulator>
- Brewery energy end uses, as cited from Scheller et al. (2008), *Tanzania
  Journal of Engineering and Technology*:
  <https://journals.udsm.ac.tz/index.php/tjet/article/download/5025/4283>
- Compressed air share of brewery electricity, Campden BRI:
  <https://www.campdenbri.co.uk/sustainablebrewing/brewing-energy-electricitycosts.php>

## Standards, regulations, and safety guidance

- ISA-88 batch control (overview): <https://sgsystemsglobal.com/glossary/isa-88-s88-batch-control-standard/>;
  phases and equipment modules: <https://sgsystemsglobal.com/glossary/isa-88-phases-equipment-modules/>
- ISA standards (ISA-88, ISA-95, ISA-101, ISA-18.2, ISA-5.1, ISA/IEC 62443):
  <https://www.isa.org/standards-and-publications>
- PackML (ANSI/ISA-TR88.00.02-2022): <https://en.wikipedia.org/wiki/PackML>;
  OPC UA PackML companion specification (OPC 30050):
  <https://reference.opcfoundation.org/specs/OPC-30050/4.2>; 2022 update:
  <https://www.controleng.com/updated-packml-standard-released/>
- RFC 7748, "Elliptic Curves for Security" (X25519), whose test vectors check
  plantgen's deterministic WireGuard keys (§16):
  <https://www.rfc-editor.org/rfc/rfc7748>
- IEEE 1547-2018 (DER interconnection and interoperability; clause 8.1.1
  unintentional islanding, 4.10.3 enter service, clause 10 communications):
  <https://standards.ieee.org/ieee/1547/5915/>
- Gonzalez, S. et al. "Unintentional Islanding Evaluation Utilizing Discrete
  RLC Circuit Versus Power Hardware-in-the-Loop Method," Sandia National
  Laboratories, SAND2019-6655C. The 2 s cease-to-energize requirement of
  IEEE 1547-2018 as it is type-tested (§7.3):
  <https://www.osti.gov/servlets/purl/1640766>
- NIST SP 800-82 Rev. 3, *Guide to Operational Technology (OT) Security*
  (September 2023), doi:10.6028/NIST.SP.800-82r3. The OT security baseline
  behind the zone model, the remote-access path, and the monitoring in §10,
  §13, and §14: <https://csrc.nist.gov/pubs/sp/800/82/r3/final>. Rev. 4 is an
  initial public draft (2026-09-21, comments until 2026-11-30), of which only the
  announcement and §2.5 (pp. 24–29) were read:
  <https://csrc.nist.gov/pubs/sp/800/82/r4/ipd>
- ISA/IEC 62443 series (ISA page listing the parts, including
  ANSI/ISA-62443-3-2-2020, security risk assessment for system design, which
  defines zones and conduits, and ISA-62443-3-3-2013, system security
  requirements and security levels):
  <https://www.isa.org/standards-and-publications/isa-standards/isa-iec-62443-series-of-standards>
- NFPA 70, *National Electrical Code*: Article 700 (emergency systems;
  700.10(B) keeps emergency wiring independent of other wiring), Articles 701
  and 702 (legally required and optional standby systems), and 705.12
  (busbar rules for interconnected power sources). The code notes in §7.2, from
  the 2023 edition. Table 240.6(A) (p. 70-95) and Table 450.3(A) with its Note 1
  (p. 70-332), the size of the main breaker, from the 2017 edition:
  <https://archive.org/details/gov.law.nfpa.nec.2017>
- OSHA and NIOSH CO₂ exposure limits: NIOSH Pocket Guide, carbon dioxide
  (REL TWA 5,000 ppm, ST 30,000 ppm; OSHA PEL TWA 5,000 ppm; IDLH
  40,000 ppm): <https://www.cdc.gov/niosh/npg/npgd0103.html>
- MBAA Brewery Safety, *Carbon Dioxide (CO₂) Safety* (a one-page toolbox talk;
  its PDF is no longer on MBAA's site), and the discussion "CO₂ monitor alarm
  levels" in MBAA's community (needs a sign-in now)
- Craft Brewers Conference 2015, CO₂ hazards and controls (D. Currier):
  <https://www.craftbrewersconference.com/wp-content/uploads/2015_presentations/W1440_David_Currier.pdf>
- TTB brewer recordkeeping, 27 CFR Part 25: 25.292 (daily records), 25.297
  (Report of Operations, F 5130.9 or 5130.26), 25.300 (retention):
  <https://www.ecfr.gov/current/title-27/chapter-I/subchapter-A/part-25>;
  Brewer's Report of Operations (TTB F 5130.9):
  <https://www.ttb.gov/system/files/images/forms_tutorials/documents/f51309.pdf>;
  Brewer's Report of Operations instructions:
  <https://www.pay.gov/public/static-assets/paygov/ATF/help/ATF_5130_9_v6.html>;
  27 CFR 25.297 as mirrored by Cornell LII (quarterly filing, on F 5130.9 or
  F 5130.26, for a brewer liable for not more than $50,000 of beer tax in
  the previous year and expecting the same in the current year):
  <https://www.law.cornell.edu/cfr/text/27/25.297>
- Colorado PUC, the 2026 rate case of the utility, Proceeding 25AL-0494E (§7.4):
  Decision C26-0554, issued 2026-08-24 (the new base revenue, paragraph 177):
  <https://www.dora.state.co.us/pls/efi/efi_p2_v2_demo.show_document?p_dms_document_id=1073664>;
  Decision C26-0654, issued 2026-10-12 (on rehearing, paragraph 23):
  <https://www.dora.state.co.us/pls/efi/efi_p2_v2_demo.show_document?p_dms_document_id=1076316>;
  the PUC newsletter of September 2026 (in effect from 2026-08-29):
  <https://content.govdelivery.com/accounts/CODORA/bulletins/42a8336>
- CIP practice: flow plate and proximity-switch route verification:
  <https://csidesigns.com/blog/articles/clean-in-place-how-cip-is-used-in-breweries>;
  CIP verification and maintenance:
  <https://oxmaint.com/industries/food-manufacturing/cip-system-maintenance-verification-beverage-plants>

The sources below were read for [§18A](../range/standards.md) on
2026-11-09 and 2026-12-25. The eCFR site refused the review's proxy, so the Code of
Federal Regulations was read on Cornell LII; Colorado regulations on LII's Colorado
mirror; and Colorado statutes from the General Assembly's 2024 Title 44 PDF.

*Alcohol*

- 26 U.S.C. 5051 (tax on beer; $3.50 on the first 60,000 barrels for a
  brewer producing not more than 2,000,000 barrels):
  <https://www.law.cornell.edu/uscode/text/26/5051>
- 27 CFR 25.142 (bottle marks and the 0.5 % quarterly net-contents
  tolerance), 25.152 (reduced rate), 25.156 (keg beer; the 2 % rule), 25.157
  and 25.158 (bottled beer computation and the case table), 25.292 (daily
  records), 25.300 (retention and place of records):
  <https://www.law.cornell.edu/cfr/text/27/25.142>,
  <https://www.law.cornell.edu/cfr/text/27/25.152>,
  <https://www.law.cornell.edu/cfr/text/27/25.156>,
  <https://www.law.cornell.edu/cfr/text/27/25.157>,
  <https://www.law.cornell.edu/cfr/text/27/25.158>,
  <https://www.law.cornell.edu/cfr/text/27/25.292>,
  <https://www.law.cornell.edu/cfr/text/27/25.300>
- 27 CFR 7.21 and 7.22 (COLAs; 7.21(c) intrastate exception), 7.65 (alcohol
  content, 0.3 point tolerance), 7.70 (net contents), 16.21 (Government
  Warning): <https://www.law.cornell.edu/cfr/text/27/7.21>,
  <https://www.law.cornell.edu/cfr/text/27/7.22>,
  <https://www.law.cornell.edu/cfr/text/27/7.65>,
  <https://www.law.cornell.edu/cfr/text/27/7.70>,
  <https://www.law.cornell.edu/cfr/text/27/16.21>
- TTB Ruling 2020-2 on gluten content statements:
  <https://www.ttb.gov/laws-regulations-and-public-guidance/rulings/r2020-2>
- Colorado Revised Statutes 2024, Title 44 (the Colorado Liquor Code):
  44-3-103(49) (sales room), 44-3-402 (manufacturer's license), 44-3-407(1)(b)
  (wholesaler's beer license and its sales room), 44-3-417 (brew pub), 44-3-503
  (excise tax, 8.0 cents per gallon, monthly return, three-year records):
  <https://leg.colorado.gov/sites/default/files/images/olls/crs2024-title-44.pdf>;
  the sections as mirrored by Colorado Public Law (current through fall 2025):
  <https://colorado.public.law/statutes/crs_44-3-402>,
  <https://colorado.public.law/statutes/crs_44-3-417>,
  <https://colorado.public.law/statutes/crs_44-3-503>

*Food safety*

- 21 CFR 1.226, 1.227, 1.230 (food facility registration: exemptions,
  definitions, timing and biennial renewal), 1.327 and 1.360 (traceability
  records: exclusions and retention), 117.5(i) (the alcoholic-beverage
  exemption from subparts C and G):
  <https://www.law.cornell.edu/cfr/text/21/1.226>,
  <https://www.law.cornell.edu/cfr/text/21/1.227>,
  <https://www.law.cornell.edu/cfr/text/21/1.230>,
  <https://www.law.cornell.edu/cfr/text/21/1.327>,
  <https://www.law.cornell.edu/cfr/text/21/1.360>,
  <https://www.law.cornell.edu/cfr/text/21/117.5>
- 6 CCR 1010-2, Colorado Retail Food Establishment Rules and Regulations:
  §2.3 applicability and §2.6 incorporation of the 2022 FDA Food Code
  (effective 2024-03-16):
  <https://www.law.cornell.edu/regulations/colorado/6-CCR-1010-2.3>,
  <https://www.law.cornell.edu/regulations/colorado/6-CCR-1010-2.6>

*Life safety, fire, and equipment*

- 29 CFR 1910.1000 Table Z-1 (CO₂ 5,000 ppm TWA): <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.1000TABLEZ1>;
  NIOSH IDLH documentation for carbon dioxide (40,000 ppm):
  <https://www.cdc.gov/niosh/idlh/124389.html>
- 29 CFR 1910.146 (permit-required confined spaces), 1910.147 (lockout/tagout),
  1910.212 (machine guarding), 1910.28 (fall protection), 1910.1200 (hazard
  communication, with the 2024 GHS Revision 7 compliance dates), 1910.119
  Appendix A (PSM threshold quantities):
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.146>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.147>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.212>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.28>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.1200>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.119AppA>;
  OSHA State Plans (Colorado has none): <https://www.osha.gov/stateplans>
- 2021 International Fire Code §5307 as adopted by the Colorado Division of
  Fire Prevention and Control (UpCodes mirror):
  <https://up.codes/viewer/colorado/ifc-2021/chapter/53/compressed-gases>
- Denver Fire Department policy, *Carbon Dioxide (CO₂) Systems Used in
  Beverage Dispensing Applications* (IFC 5307, effective 2020-06-15: the
  5,000/15,000/30,000 ppm set points, detector height, shutoff valve,
  permits):
  <https://www.denvergov.org/content/dam/denvergov/Portals/678/documents/FPB/policydocuments/Carbon_Dioxide_(CO2)_Systems_Used_in_Beverage_Dispensing_Applications_Policy.pdf>;
  the CIRSA hazard alert that points to it:
  <https://www.cirsa.org/wp-content/uploads/2021/03/Hazard-Alert_Carbon-Dioxide-Beverage-Systems.pdf>;
  the *2025 Denver Fire Code* (June 2025), §5307.3, pp. 114–120, with the same rules:
  <https://denvergov.org/files/assets/public/v/3/community-planning-and-development/documents/ds/building-codes/2025_denver_fire_code.pdf>
- NFPA 1, *Fire Code* (2024 edition), §63.11, pp. 1-399 and 1-400, which extracts
  NFPA 55 Chapter 13 (CO₂ beverage systems):
  <https://archive.org/details/pub.cfr.nfpa.1.2024>; the scopes of CGA G-6.1 and
  G-6.5: <https://legacy.cganet.com/Publication/Details.aspx?id=G-6.1>,
  <https://legacy.cganet.com/Publication/Details.aspx?id=G-6.5>
- Standby power of gas detection: the text of IFC §916.5, and the 2 hours, in
  the Florida Building Commission's review of the code changes:
  <https://floridabuilding.org/FBC/commission/FBC_0618/Code_Mod/TC-with-Monograph/IFC/IFC-IBC-E.pdf>;
  the 2021 IFC as Colorado has it, §1203 (standby power: 2 hours, and NFPA 110) and
  §1207 (energy storage):
  <https://up.codes/viewer/colorado/ifc-2021/chapter/12/energy-systems>
- NFPA 72, *National Fire Alarm and Signaling Code* (2025 edition): 10.6.7.2.1 (24
  hours, p. 72-79), 10.6.10.3.2 (48 hours to recharge, p. 72-81), and 17.10.2 (gas
  detection, p. 72-122): <https://archive.org/details/pub.cfr.nfpa.72.2025>
- Analox, *Ax60+* CO₂ alarm, user manual P0159-800-14 (January 2017), §5.1.3, p. 10,
  the battery unit with 24 hours of standby:
  <https://files.chartindustries.com/Analox_AX60_CO2_Safety_System_Product_Manual_ws.pdf>
- ANSI/ASHRAE Addendum w to Standard 62.1-2022 (2025-09-30), Table 6-1, which it
  prints again: the outdoor-air rates and the occupant density of a manufacturing
  floor (the rest of the standard was not read):
  <https://www.ashrae.org/file%20library/technical%20resources/standards%20and%20guidelines/standards%20addenda/62_1_2022_w_20250930.pdf>
- The CO₂ supply of a filler for 100 cans a minute (1/2 in at least, 20 SCFM; a
  specification sheet):
  <https://cdn.asp.events/CLIENT_Exhibiti_030C4FB2_97AC_2262_74166DECA5FD4BAB/sites/AusPack-2022/media/libraries/documents/17248-CB100R-Filler-&-seamer-lr.pdf>;
  adiabatic flow with friction in a pipe (Penn State ME 420, lecture 33):
  <https://www.me.psu.edu/cimbala/me420/Lectures/ME420_Lecture_33.pdf>
- Denver's 2025 Building and Fire Code adoption (2025-06-13; 2024 I-codes with
  the 2021 IECC):
  <https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Community-Planning-and-Development/Building-Codes-Policies-and-Guides/Building-and-Fire-Code-Adoption-Process>
- 7 CCR 1101-5, Colorado Boiler and Pressure Vessel Regulations: §1-6
  definitions (electric boiler; power boiler over 15 psig; Section IV at or
  under 15 psi), §1-7 scope (ASME I, IV, VIII), §2-1 inspection schedule:
  <https://www.law.cornell.edu/regulations/colorado/7-CCR-1101-5-1-6>,
  <https://www.law.cornell.edu/regulations/colorado/7-CCR-1101-5-1-7>,
  <https://www.law.cornell.edu/regulations/colorado/7-CCR-1101-5-2-1>
- Brewers Association, *Brewery Pressure-Rated Vessels FAQ* (its Maintenance and
  Engineering Subcommittee; the 15 psi limit):
  <https://www.brewersassociation.org/brewing-industry-updates/brewery-pressure-rated-vessels-faq/>
- ASME Boiler and Pressure Vessel Code, Section VIII Division 1 (1998), UG-125 to
  UG-137, reprinted with ASME's permission; UG-131(c)(3), the blowdown of a relief
  valve (PDF p. 37):
  <https://www.tubacero.com.uy/pdf/ASME%20Codes%20-%202nd%20Edition.pdf>
- Brewers Association, *Best Management Practice for the Management of Confined
  Spaces in Breweries* (2015):
  <https://www.brewersassociation.org/wp-content/uploads/2015/04/Best-Management-Practice-for-the-Management-of-Confined-Spaces-in-Breweries.pdf>
- ASHRAE Standard 15 machinery-room and detector requirements, as described
  by *ACHR News* (2023-09-06; the standard itself was not read):
  <https://achrnews.com/articles/163224-ashrae-standard-15-2022-plays-crucial-role-in-refrigerant-transition>;
  2021 International Mechanical Code as Colorado has it, §1104.2, §1105.3, and Table
  1103.1 (R-410A):
  <https://up.codes/viewer/colorado/imc-2021/chapter/11/refrigeration>
- EPA, *Leak Repair Requirements* fact sheet for the HFC Emissions Reduction
  and Reclamation rule (40 CFR 84 Subpart C; 15 lb; 2026-01-01):
  <https://www.epa.gov/system/files/documents/2026-01/er-r-fact-sheet-leak-repair-2026-01-13_1.pdf>;
  40 CFR 84.106 (leak repair; (g), when inspections apply):
  <https://www.law.cornell.edu/cfr/text/40/84.106>
- 40 CFR 84.54 (Subpart B, restrictions on new systems; (c)(5)(i), chillers for
  industrial process refrigeration from 2026-01-01):
  <https://www.law.cornell.edu/cfr/text/40/84.54>; EPA's GWP table (R-410A,
  2,088):
  <https://www.epa.gov/climate-hfcs-reduction/technology-transitions-gwp-reference-table>
- NFPA 855 as summarized by American Clean Power (2023 edition, January 2024):
  <https://in.gov/counties/white/files/ACP-NFPA-855-Safety-Explainer.pdf>; UL,
  *Understanding UL 9540A and NFPA 855* (2026 edition, Annex G.11, UL 9540A
  edition 6): <https://www.ul.com/thecodeauthority/knowledge/understanding-UL-9540A-NFPA-855>
- 40 CFR 370.10 (Tier II thresholds) and Appendix A to 40 CFR Part 355
  (extremely hazardous substances), 40 CFR 68.130 (RMP regulated substances):
  <https://www.law.cornell.edu/cfr/text/40/370.10>,
  <https://www.law.cornell.edu/cfr/text/40/appendix-A_to_part_355>,
  <https://www.law.cornell.edu/cfr/text/40/68.130>; EPA RMP overview:
  <https://www.epa.gov/rmp/risk-management-program-rmp-rule-overview>

*Environment*

- 40 CFR 403.5 (national pretreatment prohibitions):
  <https://www.law.cornell.edu/cfr/text/40/403.5>
- Metro Water Recovery, *Rules and Regulations Governing the Operation, Use,
  and Services of the System* (2026; §2 item 85 significant industrial user,
  §6.13 deleterious wastes, §6.14 prohibited discharges, §6.16 sector control
  programs, §6.18 local limits):
  <https://www.metrowaterrecovery.com/wp-content/uploads/2026/04/2026-Rules-and-Regulations-remediated.pdf>;
  its industrial pretreatment page (WDIF, permit types):
  <https://metrowaterrecovery.com/industrial-pretreatment/>
- CDPHE, general permit COR900000 (stormwater of non-extractive industry; issued
  2023-04-28, effective 2024-07-01): no-exposure certification p. 9, Sector U p. 94,
  its SIC codes p. 111. A copy in an EPA docket, because the CDPHE pages could not be
  fetched:
  <https://downloads.regulations.gov/EPA-HQ-OW-2024-0481-0074/content.pdf>
- 5 CCR 1001-5, Colorado Regulation Number 3, Part A §II (APEN thresholds,
  five-year term, exemptions):
  <https://www.law.cornell.edu/regulations/colorado/Article-5-CCR-1001-5-A-II>;
  Part B §II (permit exemptions; II.D.1.c, engines):
  <https://www.law.cornell.edu/regulations/colorado/Article-5-CCR-1001-5-B-II>
- EPA AP-42, §9.12.1, *Malt Beverages* (October 1996), Table 9.12.1-2, p. 9.12.1-9:
  <https://www.epa.gov/sites/default/files/2020-10/documents/c9s12-1.pdf>; §3.3,
  *Gasoline and Diesel Industrial Engines*, Table 3.3-1:
  <https://www.epa.gov/sites/default/files/2020-10/documents/c03s03.pdf>
- 5 CCR 1002-11, Colorado Primary Drinking Water Regulations, §11.3 (public water
  system): <https://www.law.cornell.edu/regulations/colorado/5-CCR-1002-11.3>
- 40 CFR 60.4211(f) (emergency engine hours):
  <https://www.law.cornell.edu/cfr/text/40/60.4211>

*Electrical, DER, and energy*

- Colorado State Electrical Board, 2026 NEC effective 2026-08-01 (DORA
  bulletin, 2026-09-29):
  <https://content.govdelivery.com/accounts/CODORA/bulletins/42d1c89>; the 2023
  NEC before it, effective 2023-08-01:
  <https://content.govdelivery.com/accounts/CODORA/bulletins/367d589>; Denver
  enforces the 2026 edition unamended:
  <https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Community-Planning-and-Development/Building-Codes-Policies-and-Guides>
- NFPA 110 Chapter 8 as summarized by the Minnesota Department of Health,
  *Inspection and Testing of Emergency Generators* (2010 edition; rev. June
  2024): <https://www.health.mn.gov/facilities/regulation/engineering/lscgensets24.pdf>;
  8.4.1 and 8.4.2 in NFPA's first revisions for the 2022 edition (pp. 1 and 20):
  <https://docinfofiles.nfpa.org/files/AboutTheCodes/110/110_A2021_EPS_AAA_FD_FRStatements.pdf>
- C.R.S. 40-2-124(1)(a)(VIII) (retail distributed generation up to 200 % of the
  expected annual consumption):
  <https://colorado.public.law/statutes/crs_40-2-124>
- Colorado PUC Rules Regulating Electric Utilities, 4 CCR 723-3: Rule 3664
  (net metering, 120 %; 200 % for a multi-unit property), 3853 (interconnection
  levels; Level 1 at 25 kW),
  3855 (Level 2 fast track limits), 3857 (certification codes and standards):
  <https://www.law.cornell.edu/regulations/colorado/4-CCR-723-3-3664>,
  <https://www.law.cornell.edu/regulations/colorado/4-CCR-723-3-3853>,
  <https://www.law.cornell.edu/regulations/colorado/4-CCR-723-3-3855>,
  <https://www.law.cornell.edu/regulations/colorado/4-CCR-723-3-3857>
- UL 1741 Supplement SB and IEEE 1547.1-2020, *pv magazine USA* (2022-03-31):
  <https://pv-magazine-usa.com/2022/03/31/evolving-requirements-in-the-solar-storage-industry/>
- NERC, *Bulk Electric System Definition Reference Document* (the BES
  definition, Inclusions I1–I5, Exclusions E1–E4):
  <https://www.nerc.com/pa/RAPA/BES%20DL/bes_phase2_reference_document_20140325_final_clean.pdf>
- Energize Denver: the hub page (5,000 sq ft threshold, the two size classes,
  rules adopted August 2026), the policy timeline (Ordinance 21-1310 passed
  2021-11-22; rules V5 April 2025, V6 August 2026), and a 2022 client alert
  (25,000 sq ft benchmarking by June 1 in Portfolio Manager):
  <https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Climate-Action-Sustainability-Resiliency/High-Performance-Buildings-and-Homes/Energize-Denver-Hub>,
  <https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Climate-Action-Sustainability-and-Resiliency/Denver-Climate-Regulations/Energize-Denver-Building-Performance-Policy/Energize-Denver-Policy-Timeline>,
  <https://chambers.com/articles/client-alert-energize-denver-building-performance-requirements>
- C.R.S. 25-7-142 (Building Performance Colorado; "covered building"):
  <https://colorado.public.law/statutes/crs_25-7-142>

*Building automation*

- 2021 International Energy Conservation Code as Colorado has it, C403.4.2,
  C403.5, C403.5.3.3, and C403.7.1:
  <https://up.codes/viewer/colorado/iecc-2021/chapter/CE_4/ce-commercial-energy-efficiency>
- ANSI/ASHRAE 135-2024 published (bacnet.org, 2024-12-31):
  <https://bacnet.org/news/ansi-ashrae-135-2024-now-published/>; the SSPC 135
  IT Working Group whitepaper *BACnet Secure Connect* (2018):
  <https://cdn.chipkin.com/assets/uploads/2022/Feb/BACnet-SC-Whitepaper-v10_Final_20180710_21-17-31-26.pdf>;
  Standard 223P first public review (bacnet.org, 2024-03-22):
  <https://bacnet.org/news/first-advisory-public-review/>
- Pritoni et al., *Digital and Interoperable: The future of building
  automation is on the horizon* (LBNL, 2024; Guideline 36-2018 and the 2021
  plant sequences, Standard 135 updated in 2024):
  <https://escholarship.org/content/qt191333wd/qt191333wd.pdf>

*ICS cybersecurity*

- IEC 62443-2-4:2023 (Edition 2.0, 2023-12-15): <https://webstore.iec.ch/en/publication/67631>
- NIST Cybersecurity Framework 2.0: <https://www.nist.gov/cyberframework>
- CISA Cross-Sector Cybersecurity Performance Goals 2.0 (released 2025-12-10):
  <https://www.cisa.gov/cybersecurity-performance-goals-2-0-cpg-2-0>,
  <https://content.govdelivery.com/accounts/USDHSCISA/bulletins/3ff7850>
- CISA, FBI, EPA, DOE, *Primary Mitigations to Reduce Cyber Threats to
  Operational Technology* (2025-05-06):
  <https://www.cisa.gov/resources-tools/resources/primary-mitigations-reduce-cyber-threats-operational-technology>
- CISA alert on the NSA/CISA *Selecting and Hardening Standards-based Remote
  Access VPN Solutions* (2021-09-28):
  <https://www.cisa.gov/news-events/alerts/2021/09/28/cisa-and-nsa-release-guidance-selecting-and-hardening-vpns>
- CISA, CIRCIA status (NPRM 2024-04-04):
  <https://www.cisa.gov/topics/cyber-threats-and-advisories/information-sharing/cyber-incident-reporting-critical-infrastructure-act-2022-circia>;
  the final rule at the Office of Information and Regulatory Affairs since
  2026-10-01 (*Inside Privacy*, 2026-10-08):
  <https://www.insideprivacy.com/critical-infrastructure/cisa-submits-final-circia-rule-for-omb-review/>;
  no final rule under its number, 1670-AA04, in the *Federal Register* on 2026-12-25:
  <https://www.federalregister.gov/api/v1/documents.json?conditions%5Bregulation_id_number%5D=1670-AA04>
- Food and Agriculture ISAC: <https://www.foodandag-isac.org/>
- Colorado Privacy Act applicability, C.R.S. 6-1-1304:
  <https://colorado.public.law/statutes/crs_6-1-1304>
- PCI Security Standards Council document library (PCI DSS v4.0.1):
  <https://www.pcisecuritystandards.org/document_library/>
- NIST SP 800-92 Rev. 1 (initial public draft, 2023-10-11):
  <https://csrc.nist.gov/pubs/sp/800/92/r1/ipd>; OMB M-21-31 (2021-08-27):
  <https://www.whitehouse.gov/wp-content/uploads/2021/08/M-21-31-Improving-the-Federal-Governments-Investigative-and-Remediation-Capabilities-Related-to-Cybersecurity-Incidents.pdf>

*Weights and measures*

- NIST Handbook 133, *Checking the Net Contents of Packaged Goods* (2026
  edition; Appendix A Table 2-6, MAVs for packages labeled by liquid volume):
  <https://www.nist.gov/pml/owm/nist-handbook-133-current-edition>,
  <https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=960914>

## Brewery automation case studies and practice

- Stone Brewing SCADA, HMI, and MES upgrade (Inductive Automation):
  <https://inductiveautomation.com/resources/customerproject/improved-scada-hmi-and-mes-for-ninthlargest-craft-brewer-in-united-states>
- Big and small brewers' automation upgrades, including Lakefront packaging
  (*Food Engineering*):
  <https://www.foodengineeringmag.com/articles/102294-big-and-small-brewers-launch-automation-upgrades>
- AutomationDirect, "Automation Helps Turn Homebrewer into Brewhouse" (cellar
  automation at 26° Brewing; its site asks for a sign-in now)
- Brewery electrical planning reference points:
  <https://brewsnews.com.au/planning-brewhouse-utilities-your-brewery-electrical-requirements>
- Ampco ROLEC, *DH90 and DH250 Dry Hop Induction* manual M-029 Rev. G (January 2025):
  3 minutes of purge for the DH90 (Step 2, p. 12), up to 110 lb of pellets (p. 4), a
  23 gal chamber (p. 9): <https://ampcopumps.com/wp-content/uploads/2020/12/DH90_250-25.pdf>
- Meheen, *M4 & M6 Bottle Filling Machine* operating manual, "R" series
  (2014-12-10): 25 psi of CO₂ at the machine (PDF pp. 9 and 21), and 95 to 100 psi of
  air (p. 3): <https://drinkrangercreek.com/s/M4-M6_R_Series-Manual.pdf>; Wild Goose
  Filling, Meheen data sheet, p. 2 (90 psi of air, CO₂ at 40 psi):
  <https://middleby-cdn.com/specsheets/WGF%20Spec%20Sheet_Meheen_Digital.pdf>
- American Beer Equipment, *LinCan* data sheet, p. 1 (at least 90 psi of air):
  <https://f.machineryhost.com/32fbdb033282386331afc82ecbe92b0c/A.B.E.%20LinCan%20Data%20Sheet.pdf>
- Keg washers: Premier Stainless, *User Guide KW-SA-1V-CS* (2019), p. 19 (air never
  below 60 psi): <https://www.premierstainless.com/wp-content/uploads/2019/06/2019-User-Guide-KW-SA-1V-CS.pdf>,
  and its manual of May 2007 (a 23 gal detergent tank, p. 4): <http://www.chickencake.com/files/Premiere%20Keg%20Washer.pdf>;
  Lawson Kegs, three-head washer, p. 2 (a 20 gal caustic tank, CO₂ at 60 psi):
  <https://lawsonkegs.com/wp-content/uploads/2020/02/LawsonKegs-keg-washers-3HeadSemiAutomatic.pdf>;
  Ss Brewtech, keg washer cut sheet, p. 1 (15 gal reservoirs): <https://ssbrewtech.zendesk.com/hc/en-us/article_attachments/115001893383/keg_washer_cut_sheet.pdf>
- CIP skids: DME (three tanks of 75 gal):
  <https://dme.ca/beer/supporting-equipment/clean-in-place/>; Brewmation (40 gal of
  caustic for tanks of 10 to 20 bbl): <https://www.brewmation.com/brewing/cip>
- Glycol chiller sizing calculator (crash and holding loads):
  <https://www.thermalcare.com/resource-center/calculators/brewery-calculator>
- Brewers Association, *Water and Wastewater: Treatment/Volume Reduction
  Manual* (effluent characteristics, pH equalization, side-streaming; read
  2026-11-09 for [§18A](../range/standards.md)):
  <https://cdn.brewersassociation.org/wp-content/uploads/2017/05/Sustainability_Water_Wastewater.pdf>
- ANSI/ISA-18.2-2016, ANSI/ISA-101.01-2015, and ANSI/ISA-88.00.01-2010, as
  listed current by the standards distributors (NSAI, Intertek Inform):
  <https://shop.standards.ie/en-ie/standards/ansi-isa-18-2-2016-575481_saig_isa_isa_1316941>,
  <https://www.intertekinform.com/en-au/standards/ansi-isa-101-01-2015-575556_saig_isa_isa_1317095/>,
  <https://shop.standards.ie/en-ie/standards/isa-88-00-01-2010-575491_saig_isa_isa_1316961>

## Software and platforms

- phēnix: <https://github.com/sandialabs/sceptre-phenix>, docs
  <https://phenix.sceptre.dev/latest>; apps:
  <https://github.com/sandialabs/sceptre-phenix-apps>; images:
  <https://github.com/sandialabs/sceptre-phenix-images>; bennu:
  <https://github.com/sandialabs/sceptre-bennu>
- ot-sim: <https://github.com/patsec/ot-sim>, docs <https://ot-sim.patsec.dev>
- FUXA: <https://github.com/frangoteam/FUXA>, <https://frangoteam.org/>,
  <https://deepwiki.com/frangoteam/FUXA>
- OpenPLC: v4 runtime <https://github.com/Autonomy-Logic/openplc-runtime>
  (its README documents the REST API on HTTPS 8443, the plugin system, and
  the GPL-3.0/commercial dual license; `autonomylogic.com/docs` now redirects
  to the Autonomy Edge cloud documentation, which does not cover the
  runtime); v3 (archived) <https://github.com/thiagoralves/OpenPLC_v3>;
  strucpp (compiler for v4 programs) <https://github.com/Autonomy-Logic/strucpp>
- HELICS: <https://github.com/GMLC-TDC/HELICS>, <https://github.com/GMLC-TDC/pyhelics>;
  configuration options reference (`real_time`, `rt_lag` and `rt_lead`,
  default 0.2 s, `period`), the settings `federate.run` uses (§9.2):
  <https://docs.helics.org/en/main/references/configuration_options_reference.html>
- OpenDSSDirect.py: <https://github.com/dss-extensions/OpenDSSDirect.py>;
  pandapower: <https://github.com/e2nIEE/pandapower>
- SimPy: <https://gitlab.com/team-simpy/simpy>; PackMLpy:
  <https://pypi.org/project/packmlpy/>
- CoolProp: <https://github.com/CoolProp/CoolProp>; CalebBell `ht`:
  <https://github.com/CalebBell/ht>; pvlib:
  <https://github.com/pvlib/pvlib-python>
- Brewtarget: <https://github.com/Brewtarget/brewtarget>; brewday:
  <https://github.com/chrisgilmerproj/brewday>
- phenix PR #130, a `serial` app with QEMU socket serial devices bridged by a
  host `socat` (draft, `activeshadow:serial-app`), tested in the `serial` spike
  (§15.2, §19): <https://github.com/sandialabs/sceptre-phenix/pull/130>;
  socat: <http://www.dest-unreach.org/socat/>
- node-bacnet, the BACnet driver FUXA 1.3.5 installs (0.2.4), read in the
  `bbmd` spike (§8.1, §10.4): <https://www.npmjs.com/package/node-bacnet>
- BACpypes3: <https://github.com/JoelBender/BACpypes3>, docs
  <https://bacpypes3.readthedocs.io/>; its `SimpleArgumentParser`
  (`--address` with a prefix, `--bbmd` taking the BDT list, `--foreign`),
  which `cm_bbmd.py` drives (§16):
  <https://github.com/JoelBender/BACpypes3/blob/main/bacpypes3/argparse.py>;
  BAC0: <https://github.com/ChristianTremblay/BAC0>
- BACnet/IP broadcast management (BBMD, BDT, foreign devices): ASHRAE 135
  Annex J; "Building Wide-Area Networks With BACnet, Part 2":
  <https://bacnet.org/wp-content/uploads/sites/4/2022/06/Building-Wide-Area-Networks-With-BACnet-Part-2.pdf>
- BOPTEST: <https://github.com/ibpsa/project1-boptest>; EnergyPlus:
  <https://github.com/NatLabRockies/EnergyPlus>; Alfalfa:
  <https://github.com/NatLabRockies/alfalfa>; Modelica Buildings:
  <https://github.com/lbl-srg/modelica-buildings>; FMPy:
  <https://github.com/CATIA-Systems/FMPy>; TESP:
  <https://github.com/pnnl/tesp>
- Malcolm: <https://github.com/cisagov/Malcolm>, docs
  <https://malcolm.fyi/docs/>, system requirements (8 cores and 24 GB
  minimum, 16+ cores and 32+ GB recommended; §11)
  <https://malcolm.fyi/docs/system-requirements.html>, supported protocols
  <https://malcolm.fyi/docs/protocols.html>; ICSNPP:
  <https://github.com/cisagov/ICSNPP>; Zeek: <https://github.com/zeek/zeek>;
  Suricata: <https://github.com/OISF/suricata>; Arkime:
  <https://github.com/arkime/arkime>; Wazuh: <https://github.com/wazuh/wazuh>
- InfluxDB: <https://github.com/influxdata/influxdb>; Telegraf:
  <https://github.com/influxdata/telegraf>; Grafana:
  <https://github.com/grafana/grafana>; Mosquitto:
  <https://github.com/eclipse-mosquitto/mosquitto>
- VyOS: <https://github.com/vyos/vyos-1x>; vyos-build T9547, rolling images
  reported as 1.5 (fixed by vyos-build PR 1341, 2026-10-31):
  <https://vyos.dev/T9547>; WireGuard:
  <https://www.wireguard.com/>; Apache Guacamole:
  <https://guacamole.apache.org/>; its Docker image manual (the reverse
  proxy variables `REMOTE_IP_VALVE_ENABLED` and `REMOTE_IP_VALVE_INTERNAL_PROXIES`
  that `topology/phenix-injects/guacamole/docker-compose.yml` sets):
  <https://guacamole.apache.org/doc/gug/guacamole-docker.html>; the TOTP
  extension (`TOTP_ENABLED`, `TOTP_ISSUER`; 6 digits, 30 s, SHA-1 by
  default, which `cm_vendor_session.py` matches):
  <https://guacamole.apache.org/doc/gug/totp-auth.html>; the PostgreSQL
  backend's `POSTGRESQL_*` variables:
  <https://guacamole.apache.org/doc/gug/postgresql-auth.html>
- Repository tooling: prek <https://prek.j178.dev>; check-jsonschema
  <https://github.com/python-jsonschema/check-jsonschema>; the sceptre-phenix
  JSON Schemas at the pinned commit
  <https://github.com/sandialabs/sceptre-phenix/tree/5667edf8ff2a599cbdb80fc332ba1aaba309c3c4/schemas>;
  hadolint <https://github.com/hadolint/hadolint>; dclint
  <https://github.com/docker-compose-linter/docker-compose-linter>;
  `systemd-analyze`
  <https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html>;
  Pydantic <https://docs.pydantic.dev/latest/>

## Prior art (ICS ranges and testbeds)

- GRFICSv3 (OpenPLC remote-I/O pattern and unattended provisioning):
  <https://github.com/Fortiphyd/GRFICSv3>
- rsb-lab (MIT brewery ICS lab; review its ST programs and FUXA screens
  before reuse): <https://github.com/0xC00BE/rsb-lab>
- ICSSIM (bottle-filling example): <https://github.com/AlirezaDehlaghi/ICSSIM>
- libremfg PackML-MQTT-Simulator:
  <https://github.com/libremfg/PackML-MQTT-Simulator>
- Beckhoff PackML PLC example (MIT):
  <https://github.com/Beckhoff-USA-Community/PackML_PLC_Example>
- MITRE caldera-ot (future attach point): <https://github.com/mitre/caldera-ot>
- Excluded for licensing:
  - Labshock (non-commercial): <https://github.com/zakharb/labshock>
  - Security Onion (Elastic License 2.0):
    <https://github.com/Security-Onion-Solutions/securityonion>
  - EMQX (BSL): <https://www.emqx.com/en/content/license-faq>

## Threat context (brewery cyber incidents)

- Molson Coors (March 2021) and an industry history:
  <https://www.americancraftbeer.com/?p=127820>
- Duvel Moortgat (March 2024):
  <https://www.vrt.be/vrtnws/en/2024/03/06/cyber-attack-brings-production-at-duvel-moortgat-breweries-to-a/>,
  <https://www.bleepingcomputer.com/news/security/duvel-says-it-has-more-than-enough-beer-after-ransomware-attack/>
- Asahi (September–October 2025):
  <https://www.bloomberg.com/news/articles/2025-10-03/asahi-warns-of-data-loss-in-attack-that-crippled-beer-plants>
