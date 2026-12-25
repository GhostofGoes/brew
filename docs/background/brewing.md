---
description: Enough brewing to read the screens - the path from grain to bottle, what each vessel does, and the words brewers use for it.
tags:
  - role:operator
  - role:red-team
  - role:blue-team
---

# Brewing primer

You don't need to brew to use the range. You do need about twenty words, because the screens,
the tags, and the alarms are written in them.

## Grain to glass, in one paragraph

Milled malt (**grist**) is mixed with hot water (**liquor**) in the **mash tun**, where enzymes
turn starch into sugar. The sugary liquid (**wort**) is drained off the grain (**lautering**)
into the **kettle**, boiled with hops, spun so the solids settle (**whirlpool**), and then
cooled through a heat exchanger on its way to a **fermenter** (**knockout**). Yeast eats the
sugar and makes alcohol, CO₂, and heat. After about two weeks the beer is chilled (**cold
crash**), moved to a **bright tank**, carbonated, and packaged.

That's it. Everything else is detail about temperature, pressure, and keeping things clean.

```mermaid
flowchart LR
  A[Mill] --> B[Mash] --> C[Lauter] --> D[Boil] --> E[Whirlpool] --> F[Knockout]
  F --> G[Ferment] --> H[Cold crash] --> I[Carbonate] --> J[Package]
```

## Why any of it matters to you

A few physical facts drive most of what happens in the range:

- **Fermentation makes CO₂, a lot of it, and CO₂ is heavier than air.** It pools in a cellar.
  That's why the cellar has gas detection, purge fans, and a
  [life-safety interlock](../range/co2-life-safety.md), and why a vented tank is a hazard and
  not just a mess.
- **Fermentation makes heat, and yeast is picky about temperature.** Every tank has cooling
  jackets fed with cold glycol. Lose the glycol and you lose the beer, slowly.
- **Tanks are pressure vessels, rated for 15 psig.** A relief valve protects each one. A
  control system can ask for more pressure than that. The valve says no.
- **Everything that touches beer must be cleaned in place**, with hot caustic and acid. Those
  chemicals must never meet product or a person, which is what the route checks and the
  [entry lockout](../range/confined-space.md) are for.
- **The brewhouse is a batch process.** A double-brew day is about 11.5 hours of steps that
  depend on each other, so a stoppage in the middle costs more than the minutes it lasts.

## The words

| Term | Meaning |
|---|---|
| Liquor | Brewing water. Hot liquor is held in the HLT, cold liquor in the CLT |
| Grist | Milled malt |
| Mash / MLT | Grist mixed with hot liquor so enzymes convert starch to sugar. The mash/lauter tun (MLT) does both mashing and lautering |
| Vorlauf | Recirculating the first runnings until they run clear |
| Lauter / sparge / runoff | Separating sweet wort from the grain bed (lauter), rinsing the bed with hot liquor (sparge), and transferring wort to the kettle (runoff) |
| Wort | The sugary liquid before fermentation |
| Kettle / boil | Boiling wort to sterilize it, extract bitterness from hops, and drive off volatiles |
| Whirlpool | Swirling hot wort so the solids settle in a cone. Also used for a hop stand below boiling |
| Knockout | Transferring hot wort through the heat exchanger to the fermenter |
| Heat exchanger (HX) | A plate heat exchanger. Stage 1 uses cold liquor, stage 2 uses glycol |
| Aeration / oxygenation | Adding oxygen to wort at knockout, about 8 to 10 ppm, for yeast growth |
| Pitching | Adding yeast to the wort |
| FV / unitank | Fermentation vessel. A unitank is a conical, jacketed, pressure-rated tank used for both fermentation and conditioning |
| Krausen | The foam head during active fermentation |
| Diacetyl rest | Holding warm at the end of fermentation so yeast reabsorbs diacetyl (a buttery off-flavor) |
| Dry hop | Adding hops to fermenting or finished beer for aroma |
| Hop creep | Refermentation caused by hop enzymes after dry hopping. It produces extra CO₂ and pressure |
| Spunding | Capturing fermentation CO₂ by holding tank pressure with a relief (spunding) valve |
| Cold crash | Chilling to about 32 to 34 °F to drop yeast and haze |
| BBT | Bright beer tank: holds finished beer for carbonation and packaging |
| Volumes (CO₂) | Carbonation level. 1 volume is about 1.96 g/L of CO₂ |
| DO / TPO | Dissolved oxygen / total package oxygen: quality limits on oxygen pickup |
| Filler / crowner | A counter-pressure bottle filler and crown capper, usually one machine (a monoblock) |
| Keg washer/filler | Cleans, sanitizes, purges, and fills kegs |
| CIP | Clean-in-place: automated caustic, acid, and sanitizer cycles through tanks and lines |
| Swing panel / flow plate | A manual U-bend panel that routes CIP or product. Proximity switches prove where the bend is |
| Glycol | A propylene glycol solution (about 35%) chilled to about 28 °F and pumped through tank jackets |
| °P / SG | Degrees Plato / specific gravity: the sugar concentration |
| IBU / SRM | International Bitterness Units / Standard Reference Method (color) |
| bbl / hL | US beer barrel (31 gal) / hectoliter (100 L). 1 bbl is about 1.173 hL |
| TTB | The US Alcohol and Tobacco Tax and Trade Bureau, which sets federal excise and recordkeeping rules for brewers |

## Where to go from here

- [Tour: brew a batch](../tour/brew.md) puts the words on a screen.
- [Process design](../range/process.md) has this brewery's equipment and numbers.
