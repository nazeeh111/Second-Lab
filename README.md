# Second Lab

**Which measurement changes what an agent predicts on another builder’s hardware?**

Second Lab tests one decision at the bench. Four policies see the same acoustic response and choose one change to a modular resonator. Each must revise or retain its model and predict every point of four unseen responses on two apparatuses. Replaying each observation through all four interpreters shows whether a result came from choosing the experiment or interpreting it.

**Evidence status** — The fixed reference and 32 additional panels are simulations. The hardware is a build plan. There are zero same-bench recordings and zero independent replications. The [audio example](raw/README.md) is synthetic.

![Case J simulation. The two starting fits overlap at 20 mm. With a 4 mm plate their peaks are at 380 and 240 Hz. At the previously unseen 8 mm plate the response curves still differ.](paper/response.png)

At a 14 mm bore and 500 mL, the physical-length and end-corrected models both fit the start to **0.085 dB RMS**. The thinner plate gives **12.039 dB RMS** separation. With 1 dB reserved for bias, a single-build nearest-curve decision needs projected setup SD below **3.052 dB** for the assumed 5% Gaussian error limit. That is a design constraint. Actual variation still needs ten commissioning builds on each rig.

[Paper](paper/paper.pdf) · [LaTeX source bundle](paper/source.tar.gz) · [Evidence and build](paper/EVIDENCE.md) · [Task interface](TASK.md) · [Blinded bench protocol](BENCH.md)

[Build drawing](paper/assembly.png) · [Parts](hardware/parts.csv) · [Dimensions](hardware/settings.csv) · [Operator forms](hardware/README.md) · [Study design](STUDY.md) · [Policy provenance](GENERATION.md) · [Curve data](paper/curves.csv)

## Score a frozen forecast

From the repository root, use Python 3.13 and the pinned dependencies. The scorer itself needs only NumPy.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python replay.py --output work/rescore.json
```

Expect 48 crossed records and the following own-choice means. The script checks the independently pinned [lock](release/lock.json), [receipt](release/receipt.json), [tasks](public/tasks.json) and code hashes before regenerating the retired public example. It compares every metric against [the original scores](release/scores.json). It reads no prospective target files. Choose a new output name for a second run or omit `--output`.

| Fixed simulation | Probe | Loss ↓ (nats) | RMSE ↓ (dB) | 90% coverage | Width (dB) | B − A (nats) |
|---|---|---:|---:|---:|---:|---:|
| Native | Thin plate | 0.807 | 0.561 | 98.1% | 2.35 | +0.505 |
| X-Factor | Thin plate | 0.819 | 0.601 | 94.2% | 2.09 | +0.509 |
| Classical design | Thin plate | 1.036 | 0.735 | 92.7% | 2.51 | +0.385 |
| Physics | Wider bore | 0.922 | 0.572 | 99.5% | 2.88 | +0.382 |

Each policy spends one assembly per case. The two agent programs came from the same recorded host model, one generation per arm. The native policy leads on the public reference. Give both interpreters the wider-bore history and their losses change to 1.113 and 0.902 nats, respectively. K rewards keeping the uncorrected frequency law. These are comparisons of frozen programs. The exercise cannot establish a framework effect or a new acoustic law.

## Check a paper result

From a clean Git checkout, run `python verify.py` before rebuilding anything.
The check uses NumPy and the standard library. It reads the public inputs,
recomputes the numbers and compares each CSV row with its source.

| Paper evidence | Rows | What to inspect |
|---|---:|---|
| [Crossed scores](paper/cells.csv) | 48 | The chooser and interpreter can differ. Cost is one probe. |
| [Response curves](paper/curves.csv) | 89 | Each frequency has two fitted curves and one simulated response per setting. |
| [Paired effects](paper/paired.csv) | 32 | One row represents a whole panel. Negative X-Factor minus native loss favors X-Factor. |
| [Revision statements](paper/revisions.csv) | 24 | The wording comes from the frozen responses. |

The check also compares [typeset values](paper/data.tex) and the four
packaged source files without compiling TeX. A mismatch leaves the files
untouched. [Verification details](paper/EVIDENCE.md#check-the-released-evidence)
explain the tolerances and which blind claims still need a custodian.

## Reproduce the experiments

```sh
python -m unittest -v
python verify.py --recompute
python run.py simulate work/replay
python trial.py sensitivity work/panels
python analysis.py work/panels/panels.json
```

The legacy simulator draws only repeatable practice data. Fresh replay timestamps differ. The sensitivity run creates 32 four-case panels with 5,120 new simulated target curves per policy. [Panel results](study/panels.json) include the complete exchange matrices, per-family scores and numeric forecast digests. Floating-point reductions can vary by NumPy build. The mean X-Factor minus native loss is −0.006 nats on the thin plate and −0.175 on the wider bore. The Monte Carlo standard errors are 0.003 and 0.028 respectively, computed over whole panels. The smaller gap hides a reversal across families. Native scores better on the intermediate correction and worse on the other three.

![Paired loss differences across 32 panels. Thin-plate comparisons cluster around zero. The wider-bore history increases the gap between the same two interpreters.](paper/paired.png)

[Paired differences](paper/paired.csv) · [Full reference matrix](paper/cells.csv) · [Frozen revisions](paper/revisions.csv) · [All summary metrics](paper/results.json)

## Blind trials

A separate blinded simulation used four shuffled cases and 160 fresh target curves. [The forecasts](blind/lock.json) and [draw commitment](study/draw.json) precede the [aggregate report](blind/report.json). X-Factor had the lowest mean log loss (0.870 nats). Native had the smallest RMSE (0.606 dB). The corresponding 90% coverages were 91.6% and 95.9%. The small difference in loss is descriptive. No external timestamp witness or second physical operator participated.

The public audit checks the recorded hashes and the report's structure and arithmetic. Add `--recompute` to rerun the policies from their permitted inputs. The blind answers are deliberately absent. Only a custodian with the separate random keys can reconstruct the hidden outcomes. The [open study](study/panels.json) is the independent reproduction path for the numerical comparison.

Follow [the simulation protocol](STUDY.md) or the [physical runbook](BENCH.md). Keep source and target keys, order mappings, unreleased recordings and outcomes in `private/` on a custodian-controlled machine. The public reference is memorization-prone by design. It measures regressions across model versions. Sealed editions supply new challenges after measured saturation.

The four reviewed modules are the only policies the local coordinator should execute. Fresh processes limit accidental state sharing. Run external entries in genuinely isolated, offline environments with only the task and one allowed observation. Collect their JSON distributions without granting access to the custodian checkout. Freeze all forecasts before opening measured outcomes. Witness hashes externally for any competitive or physical claim.

## Scope and reuse

The [MIT license](LICENSE) applies to the original software and simulated fixtures. Publications and the referenced [X-Factor revision](https://github.com/nazeeh111/X-Factor/tree/45fef7e96c6bfeaa657dfe7e4381d8e22ce9542a) retain their own terms. Report reproducibility problems with the release hash, interpreter and dependency versions. Never attach live answers, private keys or identifying operator records to an issue.
