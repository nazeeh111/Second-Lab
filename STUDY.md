# SL1-S · Frozen simulation protocol

**Question.** With one new assembly each, which observation is useful for which interpreter? Does the answer change when a simpler law is correct, a fitted correction transfers imperfectly, or an instrument adds structure? This is a conditional evaluation of four already fixed programs. It does not estimate the effect of an agent framework. The assignments and their limitations are in [GENERATION.md](GENERATION.md). No new tuning or policy generation is allowed in this edition.

## What is fixed

* The anchor, five allowed interventions, four different target geometries, 89 frequencies, one probe per case, Gaussian marginal forecasts and scoring are those in [TASK.md](TASK.md), [hardware.json](public/hardware.json) and [evaluator.py](evaluator.py). The [SL1 receipt](release/receipt.json) pins the original implementations. The same measured history is replayed in isolation for all four interpreters. Send only the task and exactly one history. Never send the chooser label, case ID, other histories, random keys or target measurements. Commit the whole four-by-four crossing, including ties.
* A panel contains one case of each family below in shuffled order. All share the same distribution of starting curves. Every rig and target has five fresh builds. Each case costs one measured unit per entrant, including when a cached probe is shared. A panel scores 160 target curves. A target build is never available for model selection.
* Use the full marginal log score, equal weight per frequency, build, target, rig and case. Record pooled dB RMSE, coverage and mean width of central 90% intervals, cost, A and B loss and B minus A. No score for identifying a mechanism by name. Require a revision statement on each history. Report every diagonal and the full exchange matrix regardless of who wins.
* The public sensitivity study uses 32 panels numbered 0 through 31. Use SHA-256 of canonical JSON arrays [“SL1-S”, “start”, index] and [“SL1-S”, “target”, index] as the two public keys (ordinary ASCII quote characters in JSON). Per-panel loss differences are paired. Report means and Monte Carlo standard errors (sample SD across panels divided by √32). Treat policies and simulated families as fixed. No inference across model generations, laboratories or real devices. Never pool the private draw into this analysis.

## Data-generating assumptions

For radius r and length L in mm, volume V in mL, use the damped pressure law in the paper with effective length (L + αr) × 31.9 / (20 + 7α) mm. The common scale makes the reference pole identical before setup noise. The baseline Q is 9.

| Family | α (radii) | Q multiplier before setup noise | Extra effect |
|---|---:|---|---|
| null | 0 | 1 | The original scaled oscillator suffices on A |
| orifice | 1.6434 | (r/7)^0.35 (L/20)^0.08 | Twice the approximate long-orifice correction of 0.8217 radii per end |
| intermediate | 1.25 | same as orifice | A deliberately off-grid effective length for the two-law design |
| artifact | 1.7 | same as orifice | Add 2 / (1 + ((f − 290) / 17)^2) dB on B only, f in Hz |

Use independent normal errors per assembly in frequency multiplier (SD 0.006), Q multiplier (0.04), level (0.26 dB) and each bin (0.08 dB). Rig B subtracts 0.009 and 0.06 from the two multipliers and adds 0.45 − 0.002(f − 200) dB. Within each target block, all geometries of a case on one rig share an additional zero-mean Gaussian 0.15 dB gain SD. These values are stress assumptions. The last family tests sensitivity to a spurious spectral feature. It supplies no evidence of a new acoustic mechanism. See [Brandão and Schnitzer, Eq. 1.5](https://arxiv.org/abs/2001.04904) for the asymptotic motivation. The constant is only a simulation approximation at finite aspect ratio.

## One private trial

1. The custodian runs `python3.13 trial.py plan S1` in a clean checkout. This creates `private/S1/` with a 256-bit source key, its digest, the inputs, scores' definitions, source hashes and choices. Retain the printed plan hash separately. Keep the source key private. The entrants are the four reviewed programs. The staging directory and a fresh Python process reduce accidental cross-talk. Host access is **not** a security boundary. Use a separate offline execution service for untrusted submissions.
2. Run `python3.13 trial.py freeze S1 PLAN_HASH`. Only selected unique probes are materialized. Each call receives identical history bytes for a given probe. Inspect the receipt and witness the printed lock hash outside the scoring directory. The lock contains every forecast, revision and SD. At this step no target key exists. Local UTC alone cannot prove priority. For a prospective competition archive independent timestamp evidence of both digests.
3. Run `python3.13 trial.py draw S1 LOCK_HASH` once. The new 256-bit target key is drawn only after validating the saved plan, lock, source hashes and receipt. Drawing is exclusive. Witness DRAW_HASH **before** generating any targets. The key, cases, scores per geometry and all raw outcomes remain private. Preserve failed runs and forbid rerolls.
4. Run `python3.13 trial.py open S1 LOCK_HASH DRAW_HASH` and independently retain REPORT_HASH. Run `python3.13 trial.py audit S1 LOCK_HASH DRAW_HASH REPORT_HASH` to reconstruct inputs and outcomes, then rescore without executing an entrant. Require the three original digests from the witnesses. Allow an auditor under custody to repeat this check.
5. Release only plan, lock, receipt and aggregate report, plus their commitments. A public check verifies structure, timing and internal consistency. It cannot verify private scores from a digest. A failed or exposed round is disclosed separately. Never relabel it a successful blind trial. Do not substitute open panel keys for private entropy.

The artifact family is a compound stress test. Both its coefficient and its B-only feature differ from the orifice case. Comparing those two families cannot isolate an artifact effect. A matched diagnostic holds geometry, α and all nuisance terms fixed while toggling the feature. Only the planted B term may change.

The prospective physical workflow has separate commissioning, drift, stock and operator gates in [BENCH.md](BENCH.md). It has no simulator or fallback values. A synthetic rehearsal cannot qualify a bench.

## Longitudinal rule

Keep the original three SL1 starts, interventions, seeds, score and reference forecast unchanged. Re-evaluate a new model in a separate directory with its exact version, matched resource caps, failed generations and costs disclosed. Publish the matrix, calibration, null-case behavior and transfer even when the native arm leads. Public cases measure regression and can be memorized.

Estimate a single-reading noise floor from independent duplicate physical builds by taking the RMS of paired differences divided by √2, assuming equal independent errors. If two successive model generations each achieve B RMSE within 10% of that floor and 85–95% coverage on two independently witnessed rounds, inspect widths and log scores for inflation. Retain SL1 and add a new sealed edition. This trigger has not been met. A separate curator privately pilots new modules (e.g. finite flanges or coupled cells), includes an unchanged-law control, and commits a salted inventory, split, randomization, scoring, saturation and QC rules before participant access. Reveal inputs only as needed. Keep held-out answers under custody until the edition is retired and explicit release is authorized.
