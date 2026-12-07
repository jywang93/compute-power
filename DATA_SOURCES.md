# Data sources and rights

## Climate and river-flow products

- **Copernicus Climate Change Service (C3S), global climate and energy indicators
  from reanalysis.** The dataset provides the wind and photovoltaic resource
  indicators underlying the derived weekly energy scenarios. Official catalogue:
  https://cds.climate.copernicus.eu/datasets/sis-energy-global-reanalysis?tab=overview
  The catalogue lists a Creative Commons Attribution license. Credit the
  Copernicus Climate Change Service and its identified dataset producers.
  This repository contains modified, aggregated and scaled research products.
  These derivative analyses have not been reviewed or approved by ECMWF or
  the Copernicus Climate Change Service and are not official ECMWF products.
- **GEOGLOWS retrospective river flows, v2.** River discharge underlies the
  inflow-based hydropower indicator; this is not measured power-station output
  or simulated reservoir operation. Documentation:
  https://training.geoglows.org/rfs/datasets/retrospective/
  Dataset registry and license (CC BY 4.0):
  https://github.com/awslabs/open-data-registry/blob/main/datasets/geoglows-v2.yaml
  Credit GEOGLOWS and the dataset producers identified in that registry.

The upstream license records were checked on 2026-12-08. This repository
contains aggregated and scaled research products, not copies of global raw
archives. Processing and scenario assumptions are described in
materials/provenance/README.md. Reanalysis, river-flow modelling and engineering
scaling remain distinct from historical measurements of electricity delivered
to data centres. Each original product retains its own terms; the repository's
licenses do not replace those product-specific conditions or imply endorsement
by any provider.

## Public electricity and computing-capacity statistics

China Electricity Council annual statistical tables and the China Electric
Power Statistical Yearbook inform the fixed provincial capacity and generation
weights. Provincial monthly generation records are identified by their source
and technology in the enclosed input tables. Public regional rack counts inform
one reference allocation; they do not constrain receiving capacity in the final
pooled-dispatch scenario.

The source archive records the 2024 edition of the China Electric Power
Statistical Yearbook, tables 2-22 and 2-24 (capacity), and tables 2-36 through
2-39 (utilization and changes), printed pages 42, 44 and 54–57. Its statistical
scope is plants of at least 6,000 kW. Public source copy:
https://pdf.dfcfw.com/pdf/H3_AP202512311811775347_1.pdf
This is a source link, not a redistributed publication. Only the selected
numerical inputs and derived parameters are enclosed; no scans are included.

Administrative wind statistics may include offshore wind, and solar statistics
may include solar thermal. The climate conversion uses onshore-wind and
photovoltaic resource indicators; no independent offshore or solar-thermal
simulation is claimed. The model scenario is fully stated in the parameter
documentation so these distinctions remain visible.

## Additional catalogues cited by the study

- NOAA ENSO/relative ENSO records:
  https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/ensostuff/RONI_v5.php
- NOAA PSL NCEP/NCAR reanalysis:
  https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html

These links identify contextual meteorological sources. The public package
does not contain a separate reproduction pipeline for every earlier
exploratory ENSO or atmospheric analysis.

## Fonts

Roboto is redistributed with its Apache 2.0 license and NOTICE in figures/fonts.
No other third-party illustration or journal figure is included.
