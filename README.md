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
python python/test_model.py
python python/run_instance.py --instance A1 --seconds 60
```

The A1 baseline objective is approximately 218.198550. A valid solution contains complete routes and service starts, six independently recomputed measures, solver status, lower bound and relative gap. The eleven regression tests cover important scheduling invariants and the optional incumbent bounds.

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
