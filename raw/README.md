# Audio ledger

**Zero physical recordings.** drive.wav is a generated six-second excitation. synthetic/ holds an equal-pressure pair of calibrations and one digital oscillator signal solely for software checks. Their artificial timestamp is a sentinel. They are ineligible for physical scoring. Recover the calibrated dB array with `python3.13 bench.py audit raw/synthetic/record.json`. Rebuild the example in a fresh directory with `python3.13 audio_fixture.py work/fixture`.

Use [record.json](synthetic/record.json) for the signal-processing example. For **SL1-P** follow [BENCH.md](../BENCH.md). Create a new RECORD for each bracket. Set synthetic to false only for real hardware. Add the field `g` with the assigned nominal [radius mm, plate thickness mm, free volume mL]. Record measured dimensions in the signed log. Use a unique kit ID, stable instrument ID and operator pseudonym, actual temperature_C, rh_percent, ISO 8601 begin and end with zone, and root-relative paths inside private/ for pre, cell and post. Supply sha256 mapping each role to its raw file hash. Use unedited WAV bytes. Run `shasum -a 256 FILE.wav` on each. Retain serial-number maps privately for the independent audit. Bring only reviewed local paths to the scoring environment.

The following file shapes are the legacy SL1 rehearsal inputs. For the current physical eligibility checks, wrap the records in the [SL1-P intake, probe and delivery manifests](../BENCH.md).

| File | JSON shape | Collector |
|---|---|---|
| pilot.json | `{"anchor": RECORD, "rebuilds": [RECORD, ...]}` | Commissioning, ten p1 assemblies plus anchor per rig |
| starts.json | `{"R1": RECORD}` | Operator 1, apparatus A |
| probes.json | `{"R1": {"p1": RECORD, "p3": RECORD}}` | Operator 1, A, keys must exactly match selected IDs |
| targets.json | `{"ticket_from_order": RECORD, ...}` | Operator 2, apparatus specified on each ticket |

RECORD denotes the object, never a filename. Individual brackets last 18–900 seconds. Include a separate signed log of calibration checks, kit assignment, deviations, rejects, assembly dimensions, time, environmental conditions and purchased parts. Keep unreleased sessions under private/ on a custodian-controlled machine. Archive the code version, order and the complete relative file tree so another scorer can read every signed WAV. Never promote the digital fixture to measured evidence.
