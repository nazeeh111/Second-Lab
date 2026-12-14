# Evidence and reproduction

The paper uses a single LaTeX entry point with a built-in bibliography. The archive has four regular files at its root, with no nested paper, custom style, network fetch, shell escape, private inputs or absolute paths. It is prepared for author review. No author name, affiliation or submission approval was inferred. Add the accountable human authors before submission. AI assistance was used for implementation, analysis, drafting and checks. An arXiv submission has not been made.

## Check the released evidence

Run `python verify.py` at the root of a clean Git checkout before generating
new files. The verifier anchors the [published panels](https://github.com/nazeeh111/Second-Lab/blob/fdc0108fe7cace1e970435f464100be3b9b091e3/study/panels.json)
and [trial receipts](https://github.com/nazeeh111/Second-Lab/blob/4a2a9f983ffa55f050bf2e0e069d3de9200693da/study/receipts.json)
to their release hashes. It checks all four CSVs in column and row order,
including IDs, counts and the full revision text. Numeric measurements use
the reference scorer’s relative and absolute tolerances of `1e-11`. A
failure exits 2 and reports the file, row and column when available.

The regenerated summary determines each field and its type. Counts such
as the 32 panels and 5,120 simulated curves must be exact integers. Only
continuous estimates from recomputation allow roundoff. The published
blind report and source IDs must match their committed values.

The check regenerates the TeX values in memory, checks the full gzip
stream including the trailer, and compares the four archive members
to the source tree. It does not render the PDF. Use
`python bundle.py --verify` for a separate compilation check. Use
`python paper.py --out work/figures` to explore a new build while
keeping the published comparison intact.

The paired loss columns use the same panel on both sides. In the first
comparison each policy chooses its probe. In the second comparison both
interpreters receive the wider-bore history. The blind table checks
agreement with the published aggregate report. Only the separate custodian
audit can check the withheld target curves.

## Build

Use Python 3.13 with [the pinned packages](../requirements.txt). Run from the repository root. Tectonic needs its normal TeX resources on first use. With a populated bundle cache add `--cached` to either bundle command.

```sh
python replay.py
python verify.py --recompute
python trial.py sensitivity work/panels
python paper.py --panels work/panels/panels.json
python bundle.py
python bundle.py --verify
```

For a quick build use `python paper.py` with [the committed panel records](../study/panels.json) and omit the sensitivity command. The bundler writes a new archive, extracts the four allowlisted inputs to a new directory and compiles **from the extracted files**. The verification option separately checks the committed source archive against the tree. The article uses ordinary LaTeX and PDF figures. The figure scripts use Matplotlib’s bundled fonts so a fresh build does not require access to the system font inventory. PDF timestamps and some numerical reductions can vary between machines. To compile the archive alone, unpack it into a clean folder and run `tectonic main.tex`. The full simulation includes 32 panels. Individual panels and temporary files stay in the requested output directory.

## Result map

| Evidence | What can be reproduced |
|---|---|
| [Response data](curves.csv) and [model code](../physics.py) | Figure 1, anchor fit, interpolation grid, pre-probe gap and fixed-correction comparisons. The dB curves include only the retired practice simulation. |
| [Projection code](../tolerance.py) | Single-build deterministic and Gaussian limits. Sample SD refers to ten independent projections, with no division by the square root of the number of bins. |
| [48 crossed reference scores](cells.csv) | Three cases × four selectors × four interpreters. [Revision statements](revisions.csv) are extracted directly from [the public lock](../release/lock.json). The case J and K p1 rows for native supply 1.708 and 0.991 in Section 4. [Reference code](../reference.py) regenerates the retired targets. |
| [Panel inputs and procedure](../STUDY.md), [paired observations](paired.csv), [computed summaries](results.json) | Means, pooled errors, family results and Monte Carlo errors for 32 independent four-case panels. [Analysis](../analysis.py) uses paired within-panel contrasts. No resampling across frequencies. |
| [Separate trial forecasts](../blind/lock.json), [draw receipt](../study/draw.json), [aggregate report](../blind/report.json) and [digests](../study/receipts.json) | The public can check timing consistency and reproduce every policy distribution before scoring. Custodian replay alone can check the hidden target values against the private keys. Table entries for this trial are rendered from the reported aggregates. The local timestamps are self-reported. |
| [Instrument and stock checks](../BENCH.md) | Prospective physical tests only. Software tests use generated signals or deliberately stubbed spectra. Both measured repeatability and external replication are open. |

## Reference checks

These checks used primary texts, publisher records, archived conference material and repository content. They are an automated literature check with source locators for human review. They do not imply a systematic search for a discovery.

| Reference | Checked support |
|---|---|
| [Papadakis and Stavroulakis (2023)](https://www.mdpi.com/2072-666X/14/10/1932) | Section 2.1.1, after Eq. 1. The coefficient multiplies diameter. 0.75 and 0.85 therefore become 1.5 and 1.7 per radius. These are geometry-dependent approximations. |
| [Atkinson and Fedorov (1975)](https://academic.oup.com/biomet/article-abstract/62/1/57/220443) | Publisher title, volume 62, pp. 57–70 and abstract on discrimination between two rival regressions. The study maximizes disagreement for frozen curves over a discrete menu. It does not implement an unrestricted rival refit. |
| [X-Factor source](https://github.com/nazeeh111/X-Factor/blob/45fef7e96c6bfeaa657dfe7e4381d8e22ce9542a/.agents/skills/x-factor/SKILL.md) | The local skill file's Git blob matched the file at the recorded revision, `ccaf07640a2857ae9bd816d611b2a754bc4bb5d1`. See [the generation record](../GENERATION.md) for matched prompts and limits. |
| [Gneiting and Raftery (2007)](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf) | Article title, DOI and logarithmic scoring of predictive densities. We use negative log density in dB, averaged over marginals. |
| [Brandão and Schnitzer, cylindrical orifice](https://arxiv.org/pdf/2001.04904) | Figure 1 and Eq. 1.5. With length 2ha, the long-orifice correction is about 0.8217 radii at each end. Eq. 1.6 addresses the opposite limit. |
| [Brandão and Schnitzer, thermoviscous effects](https://arxiv.org/abs/2001.09353) | Abstract and [published account](https://www.sciencedirect.com/science/article/pii/S0165212520300317) cover geometry, thermoviscous effects and multiple resonators. This benchmark simulates a much simpler oscillator. |
| [NIST/SEMATECH handbook](https://www.itl.nist.gov/div898/handbook/prc/section2/prc231.htm) | Section 7.2.3.1, confidence limits for a normal population SD. Only the upper side is used, with 9 degrees of freedom. |
| [OpticsLab](https://arxiv.org/abs/2612.13082v2) | Qian et al., abstract. Explicit fabrication, drift and detector imperfections motivate control tests. |
| [TwinLab-Bench](https://arxiv.org/abs/2611.26248v1) | Wan and Zhu, abstract. The action proposer and the environment are separate roles. The resonator task has a smaller action space. |
| [Physical optimization testbed](https://arxiv.org/abs/2611.11690v1) | Qin et al., abstract. Repeated physical color-formulation campaigns are an example of a real closed loop. Their metrics and material system differ. |
| [Tsuruha (2025)](https://doi.org/10.1121/10.0040428) | JASA 158, A150. Meeting abstract corroborated by the [ASA program](https://acousticalsociety.org/wp-content/uploads/2025/11/honolulu-programrevised1.pdf#page=149), 2pAAa7. Duct transmission loss differs from the present pressure ratio. |

For the source layout see [arXiv's TeX guidance](https://info.arxiv.org/help/submit_tex.html). Successful local compilation is not an arXiv processing receipt.
