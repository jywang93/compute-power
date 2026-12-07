# Climate variability and renewable-powered computing

Data and analysis code for a historical assessment of renewable-powered computing
across China's eight national computing hubs. The study combines wind,
photovoltaic and inflow-based hydropower supply for 1951–2025 to examine how
regional climate relationships affect spatial task sharing, task deferral and
reserve requirements.

[中文说明](README_zh.md) · [Data sources](DATA_SOURCES.md)

## Reproduce the analysis

Use Python 3.10 or later and install the dependencies:

```bash
python -m pip install -r requirements.txt
python verify_package.py
python materials/reproduce.py --check
python figures/make_figures.py
```

The checking commands verify file integrity. The plotting command creates the
five quantitative figures from the supplied source tables. To recompute task
delivery, matched-period comparisons and blocked reserve selection, run:

```bash
python materials/reproduce.py --run
```

Results are written to `materials/recomputed/`. This calculation can take
substantial time. The release has been checked for file integrity and executable
entry points; the full historical experiments were not rerun during packaging.

## Repository contents

| Directory | Contents |
| --- | --- |
| `materials/data/climate` | Weekly three-source supply and annual reserve requirements |
| `materials/data/reference` | Fixed task plan, reference-period supply and validation arrays |
| `materials/data/randomization` | Regional year assignments, reserve results and full-record draw outputs |
| `materials/study` | Task-delivery, matching and reserve-selection methods |
| `materials/tables` | Numerical results reported in the study |
| `materials/provenance` | Fixed supply weights, calibration inputs and source definitions |
| `figures` | Plotting code, figure source tables and fonts |

The energy cube has dimensions 75 years × 52 weeks × 8 hubs × 3 sources. Its
values describe a fixed engineering scenario in normalized energy units.
Hydropower follows river inflow at a fixed scale. The eight hubs remain distinct
throughout the analysis; specified year-reassignment experiments group them by
climate region.

The executable workflow starts from the supplied derived energy cube and task
plan. Raw meteorological and river-flow products can be obtained from the
providers listed in DATA_SOURCES.md. The full-record 49,999 reassignment draws
and 9,999 cyclic-shift draws are supplied as numerical outputs; their generation
is not part of the public execution command. See the directory READMEs for
variable definitions and method details.

## License and citation

Original code and documentation use the MIT license. Derived research data use
CC BY 4.0, with upstream attribution and rights retained as described in
DATA_LICENSE.md. Roboto fonts use Apache 2.0. Cite this repository at the commit
or release used and acknowledge the source-data providers. The article citation
will be added after publication.
