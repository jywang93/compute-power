# Historical analysis materials

The weekly supply array covers 1951–2025, with 52 weeks, eight hubs and three
sources per year. Hub order is Beijing–Tianjin–Hebei, Inner Mongolia, Gansu,
Ningxia, Chengdu–Chongqing, Guizhou, Yangtze River Delta and Greater Bay Area.
Source order is wind, solar photovoltaic and inflow-based hydro.
Each year uses 52 complete 168-hour UTC weeks starting on 1 January; the
remaining one or two calendar days are outside the weekly supply array.

The fixed task profile releases work in weeks 1–50 and uses weeks 51–52 to
settle pending eligible tasks. Mean release-week task electricity is
23.81695468849901 scenario units. Supply weights and conversion assumptions
are documented in provenance/README.md.

`study/contracts.py` evaluates delivery by release cohort;
`study/matched.py` compares 13-week periods with similar national supply;
`study/holdout.py` evaluates reserve selection in five 15-year blocks.
`study/plan_definition.py` contains the calendar and task-profile functions.
The research protocol is in `study/protocol.txt`.

From the repository root, `python materials/reproduce.py --check` verifies
the core files. `python materials/reproduce.py --run` executes the three
analyses in sequence and writes `materials/recomputed/`. The latter starts
from the included derived inputs, not from global raw-data downloads.

`tables/` contains reported results and `table_index.csv` identifies each
analysis. `data/randomization/` includes donor assignments and reserve arrays
used in blocked evaluation, plus the full-record randomization outputs.
The quantitative plots can be regenerated independently from figures/source_data.
