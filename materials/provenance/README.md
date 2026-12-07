# Fixed supply configuration

These records document a fixed engineering scenario under historical weather.
Supply and workload use consistent scenario-energy units, not observed MWh,
procurement contracts or operator workloads. Numerical input files are supplied with SHA-256 checksums.

- `fixed_supply_parameters.csv`: 24 hub–source rows containing Q, reference
  capacity factor, Q/CF_ref, inherited lambda, reference total and mean hydro
  allocation. Blank wind/solar conversion fields for hydro are intentional.
- `within_hub_capacity_weights_2019.csv`: 24 province–technology weights. Each
  hub's weights sum to one separately for wind and solar.
- `inputs/`: the reference allocations, capacity factors, provincial capacities,
  generation statistics, rack shares, calibration table and scenario arrays.
- `source_index.json`: input roles, byte counts and hashes.

## Wind and photovoltaic supply

Hourly provincial capacity factors are averaged over complete 168-hour UTC
weeks, using 52 weeks starting on 1 January in each year. Provincial indicators
are aggregated with fixed 2019 capacity weights. The eight regions are Hebei;
Inner Mongolia; Gansu; Ningxia; Sichuan plus Chongqing; Guizhou; Shanghai plus
Jiangsu, Zhejiang and Anhui; and Guangdong.

`reference_allocations.csv` contains normalized engineering allocations, named
`generation` and `racks`. For each technology:

`Q[h,s] = racks_budget[h,s] * (sum(generation_budget[:,s]) + sum(racks_budget[:,s])) / (2 * sum(racks_budget[:,s]))`.

The rack-based energy shares include the reference wind/solar split. Q is not
measured procurement. `CF_ref` is the mean of the 2019 and 2020 annual capacity
factors in `reference_capacity_factors.csv`. These reference annual means use
Beijing time, whereas the varying weekly factors use UTC. Final wind/solar
supply is `weekly_CF * Q / CF_ref * lambda * 7 / d_m`, where the month is taken
from the actual historical week's first day and `d_m` uses fixed non-leap
month lengths.

## Calibration and hydropower

2018–2022 provincial wind, solar and hydro generation define each hub's source
shares. For each hub/source, `target = source_share * T_h` and
`lambda = target * 728 / sum(unscaled_2011_2024_supply)`, where 728 = 14 × 52.
The inherited `lambda_original.npy` and `lambda_used.npy` are identical. This is
a fixed calibration, with no year-by-year matching to measured generation.

Hydro is weekly river discharge divided by that river's 2003–2025 mean over
the included weeks, multiplied by the hub's mean hydro allocation in
`reference_portfolio_2003_2025.npy`. Guizhou averages two separately normalized
rivers; Gansu and Ningxia share Qingtongxia. Hydro lambda has already entered
the reference allocation and is not applied a second time. Inflow-based
energy is treated as a resource indicator without reservoir dispatch.

## Task reference and scope

The reference portfolio also defines the task profile. Monthly national energy
is averaged over 2003–2025 and converted to a weekly profile. Hub shares use
the reference week's midpoint month. Weeks 1–50 release tasks; weeks 51–52
settle eligible pending tasks. Mean release-week task electricity is
23.81695468849901 scenario units.

The public executable analysis begins from the supplied derived energy cube
and frozen plan. Raw global-data downloading and the entire earlier conversion
pipeline are not bundled. Parameter records document the fixed transformation;
they are not presented as a standalone raw-to-publication processing pipeline.
Upstream products and rights are listed in ../../DATA_SOURCES.md.
