# Operator files

Use [the physical protocol](../BENCH.md) and [the assembly drawing](../paper/assembly.png) with [stock counts](parts.csv) and [nominal settings](settings.csv). All dimensions are millimetres unless specified. The ideal piston depth is 1,000 times the volume in mL divided by the cross-sectional area in square millimetres. Gauge the true bore and account for port volume.

## Prepare the actual record sheets

The optional utility creates blank JSON forms and hashes files locally. It never creates an observation, chooses a kit, signs a declaration or awards a pass. Use a separate operator workspace containing the public code and only that operator's redacted tickets. Do not give them the private round directory. All relative filenames must start with `private/`. Retain this structure when returning signed records to the custodian.

Create the intake sheet before commissioning. Use the named rig, geometry, unique serials and clocked brackets in the protocol. Fill all null values except hashes, including the two signed logs. The custody command validates the completed file.

```sh
python forms.py intake private/intake-blank.json
# Fill a copy named private/intake-filled.json.
python forms.py hashes private/intake-filled.json private/intake.json
```

After the plan witness, operator 1 receives only the source deck. Preserve the order in that file even when the form displays keys alphabetically.

```sh
python forms.py probes private/probe-tickets.json private/probes-blank.json
# Fill a copy named private/probes-filled.json.
python forms.py hashes private/probes-filled.json private/probes.json
```

After the forecast and dispatch witnesses, operator 2 receives only the target deck. Record the fixed A then B sentinel before and after each block. Every coded kit and geometry in the form comes from its ticket. Neither the role of a target nor forecasts are required to fill the sheet.

```sh
python forms.py delivery private/tickets.json private/delivery-blank.json
# Fill a copy named private/delivery-filled.json.
python forms.py hashes private/delivery-filled.json private/delivery.json
```

Set `synthetic` to false only for a real physical bracket. The temperature and humidity fields are numbers. Use time-zone-aware ISO 8601 times. A log is the actual file and a digest. Put any comments about failures in the signed log. Never sign an unresolved failure as successful. Hashing never refreshes a conflicting supplied digest. The custodian recomputes every digest and verifies timing and controls.

The [digital example](../raw/README.md) has an artificial timestamp and cannot enter physical scoring. No kit has been commissioned.
