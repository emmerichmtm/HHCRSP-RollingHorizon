# Home health care routing and scheduling

Research software for the interdependent-service HHCRSP of Mankowska, Meisel and Bierwirth, extended with rolling-horizon execution, caregiver familiarity, appointment stability and multiobjective schedule exploration.

The software uses SciPy/HiGHS. It preserves hard earliest starts, soft preferred latest starts, distinct caregivers for double services, both lag bounds and the equal-third baseline objective. It is an experimental research implementation, not clinical scheduling software.

## Install and run

Use Python 3.13. The dependency versions below reproduce the recorded environment.

```sh
git clone https://github.com/emmerichmtm/HHCRSP-RollingHorizon.git
cd HHCRSP-RollingHorizon
python -m venv .venv
```

Activate with `.venv\Scripts\activate` on Windows or `source .venv/bin/activate` on Linux/macOS, then run:

```sh
python -m pip install -r requirements.txt
python python/download_data.py
python -m unittest discover -s python
python python/run_instance.py --instance A1 --seconds 60
```

The A1 baseline objective is approximately 218.198550. A valid solution contains complete routes and service starts, six independently recomputed measures, solver status, lower bound and relative gap. The fourteen regression tests cover important scheduling invariants and the optional incumbent bounds.

To give the larger B1 instance twenty minutes:

```sh
python python/run_instance.py --instance B1 --seconds 1200
```

Then use the independently validated incumbent to tighten start-time bounds in an additional ten-minute solve:

```sh
python python/run_instance.py --instance B1 --seconds 600 --incumbent results/B1_1200s.json
python python/summarize_b1.py
```

This is a sequential experiment with 1800 seconds of requested optimization time. It does not pass a warm start to HiGHS. The additional bounds use the original equal-third objective and preserve improving schedules. They do not turn soft patient deadlines into hard limits.

Results are saved under `results/`. A time-limited incumbent must not be called optimal. Read its validation flag, status and gap. Timings and alternate optimal schedules can vary across machines and solver builds.

## Reproduce the study

```sh
python python/experiments.py static
python python/experiments.py dynamic
python python/experiments.py pareto
python python/experiments.py plots
python python/build_assets.py
python python/toy_pareto_demo.py --out results/toy
```

`all` runs the first four stages. The static experiment uses 60 seconds per instance. The dedicated command above reproduces the longer B1 run separately and preserves the earlier result. Dynamic solves use 15 seconds and preference solves 30 seconds. Epsilon CSV entries record the second solve's time, not total two-stage latency.

Open `navigator.html` in a browser to compare stored schedules. Preference controls select among validated cached schedules. They do not launch a new optimization or establish the complete Pareto frontier. The Python `solve` function supports fresh weighted, augmented Chebyshev and epsilon-constrained solves.

## Contents and evidence

* `python/hhcrsp.py` contains the instance parser, model and independent validator.
* `python/experiments.py` defines the scenarios, policies, preference sweeps and plots.
* `python/run_instance.py` supplies a small command-line entry point with a configurable time limit.
* `python/download_data.py` downloads authentic inputs and verifies their SHA256 hashes.
* `results/` contains the executed numerical evidence and scenario logs. A1–A10 match the published one-decimal objectives. B1 is reported with its remaining optimality gap.
* The dynamic pilot has four policies, three seeds and three sequential days per seed. Days within a seed share a familiarity history and are not independent replications.
* `python/toy_pareto_demo.py` uses four explicitly invented objective vectors. It is not benchmark data or an HHCRSP solver.

The original paper's seven-patient illustration has not been numerically replicated because its authenticated distance matrix was not found. The public benchmark archive starts at ten patients. Other current limitations include the small dynamic sample, no staff-absence scenarios, deterministic known daily durations, no live solver-backed browser interface, and no DESDEO integration. The explicit state transfers, validator and stored scenarios provide a basis for studying these extensions.

## Data, attribution and license

The original benchmark data are downloaded from the authors' [research-data page](https://prodlog.wiwi.uni-halle.de/forschung/research_data/hhcrsp/) and are not included or relicensed here. Cite:

Mankowska, D. S., Meisel, F., and Bierwirth, C. (2014). *The home health care routing and scheduling problem with interdependent services*. Health Care Management Science 17, 15–30. [DOI](https://doi.org/10.1007/s10729-013-9243-1).

The new Python code is released under the MIT license. The separate book chapter, earlier manuscripts, prompt and publisher template are not part of this software release. Software preparation used AI assistance. The repository records a reproducible research prototype and makes no claim of clinical validation or editorial acceptance.

## Preserved B1 comparisons

| Run | Seconds | Objective | Lower bound | Gap |
|---|---:|---:|---:|---:|
| Original | 60.1 | 1676.326 | 320.684 | 80.87% |
| Longer run | 1200.1 | 462.429 | 366.738 | 20.69% |

All listed schedules are independently validated. Each gap is the certificate from that run. The original paper reports a heuristic value of 458.9. Different hardware and search budgets prevent a controlled speed comparison.

The additional 600-second experiment with incumbent-based bounds returned no new incumbent. The validated 1200-second solution is retained. The unsuccessful attempt is preserved in `results/B1_600s_bounded.json`. Bounds alone did not accelerate feasible-solution discovery in this experiment. A solver interface accepting the known feasible incumbent would enable a useful follow-up comparison.

## Comparing attainable schedules

Run `python python/plot_pareto.py` to redraw the stacked-bar comparison from stored results without solving any model. The figure shows eight distinct six-objective profiles from the 13 recorded runs, ordered by distance. Its segments show distance, total tardiness and unfamiliarity, each scaled from its observed minimum to maximum. Raw values remain beside the bars. Total bar length is not a decision-maker ranking. `results/pareto_comparison.csv` records the original IDs, duplicate groups, displayed measures and normalized values. `results/pareto_display_scales.json` makes the display scales explicit. The other three objectives remain in the comparison CSV and schedule navigator.

## Two rolling-horizon examples

The chapter retains the smaller A1 example first: three caregivers, ten patients and thirteen service operations. It compares four policies over three seeds and three successive days per seed. The larger B1 example follows, with five caregivers, 25 patients and 33 operations. Both preserve the Mankowska baseline's qualifications, soft latest starts, hard earliest starts, distinct caregivers and clinical lag bounds.

The B1 extension starts with 21 known patients, reveals patients 6 and 3 at minute 180, and reveals patients 1 and 4 at minute 300. All four requests arrive before their original earliest service times. Original benchmark data are unchanged. The example uses policy-D weights, familiarity seed 11, deterministic original durations and no additional freeze interval. Travel and services already begun remain committed.

```sh
python python/rolling_example.py --seconds 3600 --initial-seconds 3300 --solver-log
python python/summarize_rolling.py --compare results/B1_rolling_1800s.json
python -m unittest discover -s python
```

The 3600-second wall-clock budget covers the three epochs together. The first call receives at most 3300 seconds. Later calls share the actual remaining budget. The runner checkpoints every decision in `results/B1_rolling_3600s.json`. The original 1800-second-budget run is preserved. To repeat that allocation, use `--seconds 1800` without `--initial-seconds`. To draw the old result, pass `--input results/B1_rolling_1800s.json` to the summarizer.

A feasible constructive fallback is independently validated before each call and retained if the optimizer fails to improve it. It is not passed to HiGHS as a warm start. Existing announced work is retained in the fallback and new single-service requests are appended. The extended solve starts afresh and does not resume a saved search tree.

| Total budget | Initial solve (seconds) | Initial objective | Lower bound | Gap |
|---|---:|---:|---:|---:|
| 30 minutes | 599.0 | 539.768 | 440.764 | 18.34% |
| 60 minutes | 2401.8 | 513.669 | 513.669 | 0.00% |

The extended episode used 2424.1 seconds (40.4 minutes). All 33 operations are served, with distance 1442.064, total tardiness 42.826 minutes, maximum tardiness 16.620 minutes and unfamiliarity 3.000. There are 0 caregiver-assignment revisions and 156.823 minutes of accumulated absolute appointment-time revisions. Per-epoch status and gaps are stored in `results/rolling_B1_epochs.csv`. The independent validator checks both the residual plans and their reconstruction with retained prefixes.

Only the initial states are identical between the budget runs. Later residual problems may differ because different initial plans produce different commitments. The bounds certify each residual optimization, not an optimal online policy or a clairvoyant full-day solution. Physical simulation time is paused while optimizing. The result files contain the original input checksum rather than redistributing the input matrix.

## Laptop and prospective hardware improvement

The measured machine is a Lenovo ThinkPad T14s Gen 1, AMD Ryzen 7 PRO 4750U, 8 cores and 16 threads, 16 GiB DDR4-3200 RAM, Windows 11 Pro 64 bit. Manufacturer CPU frequencies are 1.7 GHz base and up to 4.1 GHz boost, not measured sustained clocks. Python 3.13.15, NumPy 2.5.5, SciPy 1.18.1 and bundled HiGHS 1.12.0 were used. The optimization uses the CPU without GPU acceleration.

For an illustrative high-performance laptop with a Core Ultra 9 275HX and 32 GiB DDR5 memory, the published single-thread score ratio is 4693/2441 = 1.923. Proportional scaling would reduce the measured 40.0-minute initial search to 20.8 minutes, about 48% less time. This is a general-benchmark estimate, not a measured HHCRSP improvement. The entire recorded extended episode would project to 21.0 minutes under the same assumption. A sub-30-minute response is a plausible target, which must be tested at the same objective and gap. A controlled comparison should use the same validated objective and gap, rather than simply leaving the time limit unchanged.

PassMark sources, accessed 7 December 2026: [Ryzen 7 PRO 4750U](https://www.cpubenchmark.net/cpu.php?cpu=AMD+Ryzen+7+PRO+4750U) and [Core Ultra 9 275HX](https://www.cpubenchmark.net/cpu.php?cpu=Intel+Core+Ultra+9+275HX). [HiGHS 1.12.0 documentation](https://github.com/ERGO-Code/HiGHS/blob/v1.12.0/docs/src/parallel.md) describes the limited parallelism of this recorded MIP solver version. Runtime cannot be predicted simply from total core count or RAM capacity. Cooling, power, memory behavior, competing workloads and search paths need direct measurement. Assumed speedups of 1.5 to 2.0 put the entire 40.4-minute episode between 26.9 and 20.2 minutes. This is an illustrative sensitivity range, not a confidence interval. Details are recorded in `results/hardware_observation.json` and `results/hardware_estimate.json`.

## First working open-source prototype and future tests

This is a first working prototype with fully open-source software. New code is MIT licensed, and optimization uses open-source SciPy/HiGHS. It requires neither Gurobi nor CPLEX. The benchmark data retain their original attribution and are not relicensed with the code.

Systematic robustness and reliability testing remains future work. Planned robustness tests vary travel and service uncertainty, request bursts and caregiver absence on shared event streams. Reliability tests should inject interrupted solves, invalid inputs and restart failures, then measure preservation of commitments, feasible-plan recovery, failure reporting and runtime distributions. Current regression checks and schedule validation establish particular implementation properties. They do not establish clinical reliability. The saved states, checkpoints and feasible fallbacks supply a reproducible starting point for the broader study.
