# Offline ATU memory laboratory (development branch)

## Purpose and scope

This is a standalone Python research utility for modelling independent display-band
memory namespaces without changing the existing editor. It stores synthetic text
annotations in ordinary JSON, not amplifier tuning values. It does not read, build
or write firmware; does not connect to an amplifier; does not assign operating
frequencies, select filters, change safety protections or grant transmit permission.

The display labels `10m` and `11m` are supplied explicitly in the simulation.
There is no change to the on-amplifier screen or its frequency classification.

## Model coverage and evidence

| Family | Simulated memory context | Antenna connectors | Catalogue entries |
| --- | --- | ---: | ---: |
| Expert 1K-FA | Input 1 / Input 2 | 4 | 0 |
| Expert 2K-FA | Input 1 / Input 2 | 6 | 7 |
| Expert 1.3K-FA | Bank A / Bank B (third-series documented) | 4 | 13 |
| Expert 1.5K-FA | Bank A / Bank B | 4 | 7 |
| Expert 1.5K-FA Taurus | Bank A / Bank B | 4 | 0 |

Sources: manufacturer manuals for
[1K-FA](https://www.spetlc.com/images/download/1K-FA/serie3/EXPERT1K-FA-EN-rev.3.2.pdf),
[2K-FA](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.1.1.pdf),
[1.3K-FA third series](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.2.Third.Series.pdf),
[1.5K-FA original](https://www.spetlc.com/images/download/1.5K-FA/Expert_1.5K-FA-EN-rev.1.0.pdf),
[1.5K-FA third series](https://www.spetlc.com/images/download/1.5K-FA/User.Manual.EXPERT.1.5K-FA-EN-rev.3.2.Third.Series.pdf),
and [Taurus](https://www.spetlc.com/images/download/1.5K-FA_Taurus/User.Manual.EXPERT.1.5K-TAURUS.EN-rev.1.0.pdf).
The manuals describe antenna/tuning data by sub-band and memory context; this
demonstrates the architectural concept, not spare memory capacity or support for
additional bands. The 2K-FA reference investigation was limited to one release.
The model dimensions are illustrative, not a reconstruction of EEPROM layout.
Earlier hardware revisions require separate confirmation. Catalogue coverage is
metadata classification only: stock, recovered and modified candidates remain
unverified for this experiment. The original 2011 2K release remains read-only
in the editor; 1K and Taurus have no verified package in the catalogue.

## Run

Use Python 3.10 or later from this repository:

```sh
python atu_memory_lab.py
python atu_memory_lab.py --catalogue firmware_index.json
python -m unittest -v test_atu_memory_lab
```

The key is the combination of model, context, antenna, display band and arbitrary
synthetic slot name. No numerical slot is assumed to correspond to an actual device.
Missing records remain missing rather than falling back into another band.
JSON round-tripping retains separate records. Ten local tests passed, including
all five profiles and all 27 catalogue entries.

## What remains unverified

- Existing device frequency boundaries, display behaviour and CAT handling.
- Whether manufacturer-approved firmware supports the requested additional label.
- Actual hardware memory capacity, persistence, address ownership, calibration,
  RF filter performance and tuner behaviour.
- All model revisions, configurations without internal ATUs, and actual hardware tests.

The experiment does not change any of those behaviours. Any hardware deployment
would require manufacturer-approved firmware and validation for the exact model,
revision and authorised operating conditions. This branch is not a new release.
