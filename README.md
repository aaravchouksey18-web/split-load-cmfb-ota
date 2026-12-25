# Two-stage OTA with split-load CMFB: avoiding a stuck common-mode state

Design study of a 0.9 V fully differential two-stage OTA for a gain-of-4 switched-capacitor stage (350 fF load), simulated in ngspice with 28-nm-class BSIM4 cards.

![Paired 45-corner maps of original and revised OTA sizing; six original stuck cases, none after revision.](docs/pvt-escape-map.svg)

*Read the crosses by row: the six failures are all at −25 °C, across the three supplies in SS and SF. Sources: [original corner sweep](results/data/pvt_original.csv), [revised sweep](results/data/pvt.csv) and [nominal settling data](results/data/nominal.json).*

## Main result
Only part of the first-stage load is driven by the common-mode feedback (CMFB). If that part is too small, the amplifier has a second stable state with **both outputs stuck at 0 V**. The original sizing has it in 6 of 45 process, voltage and temperature corners. The revised sizing removes it.

![Stuck state](docs/latch.png)

| | Original | Revised |
|---|---|---|
| Corners with a stuck state | 6 of 45 | 0 of 45 |
| Settling time, nominal | 6.30 ns | 7.31 ns |
| Overshoot, nominal | 3.0 % | 7.6 % |

> **Simulation only.** Schematic level, no layout, no silicon. The model cards are generic and have not been checked against a real process.

## What is here

![Schematic](docs/schematic.png)

| Path | Contents |
|---|---|
| `netlists/` | original and revised circuit (the revised one uses a 0.53 V reset level) |
| `scripts/ota.py`, `run_all.py` | testbenches, and one script that runs them all |
| `scripts/make_figures.py`, `make_numbers.py`, `check_methods.py` | plots, numbers and method checks |
| `results/data` | saved results of every simulation |
| `docs/` | figures |
| `models/` | generic 28-nm-class BSIM4 cards (not a foundry kit) |

## Run
Needs ngspice and Python 3. Plots are written to `paper/figures`.
```
pip install -r requirements.txt
make all
```
Monte Carlo seeds are fixed, so results repeat.

For a lighter reproduction pass, `make figures` regenerates plots and numbers from the saved results. Use `make checks` to examine sensitivity to the escape-test criterion, transient time step and deliberate device mismatch. These checks are still schematic-level simulations, not process-qualified silicon validation.

## Authors
Aarav Chouksey, Ankur Beohar, Devansh Joshi and Divyarth Jain, Department of ECE, VIT Bhopal University.

This repository preserves the history of the [original collaborative project](https://github.com/divyarthjain/split-load-cmfb-ota). All four authors retain credit for the study.

No licence has been chosen yet, so all rights are reserved.
