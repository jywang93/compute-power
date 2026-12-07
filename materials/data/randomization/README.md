# Regional year reassignment

`donor_years.npz` contains the 512 regional year-assignment arrays used in the
blocked historical evaluation. `annual_reserves.npz` contains the corresponding
annual reserve requirements. Their layout and consistency checks are specified
in `../../study/holdout.py`.

`full_record_reassigned.npz` contains 49,999 reassignment statistics (seed 2612),
`cyclic_shifts.npz` contains the 9,999 cyclic-shift sensitivity statistics
(seed 2613), and `full_record_statistics.npz` contains the observed statistic
and associated checks. The summary table is
`../../tables/full_record_randomization_statistics.csv`.

The full-record draw outputs support manuscript Figure 4. Its plotted values
are in `../../../figures/source_data/Fig3_distribution.csv` and
`Fig3_summary.csv`. The public analysis command uses the supplied arrays and
does not regenerate these full-record draws.
