# Spec: `mind learning` report instrument (2026-12-13)

## What
New read-only CLI command `mind learning` (new module `calibos_mind/learning.py`,
wiring in `cli.py`) aggregating existing learning signals into one readout,
following the pattern of selfmodel/motivation/decisions reports. It installs
NO new learning mechanism; it only makes existing learning inspectable.

Sections:
1. Parameter-like change (durable dispositions altered by experience):
   - formed habits: each `formed:<trigger>:<action>` with strength, count,
     how many at/above bypass threshold (>=0.65), max strength.
   - preferences: learned vs authored counts.
   - narrative claims: each claim confidence, staleness (tick - updated_tick),
     at-floor flag (confidence <= 0.501, matching motivation's floor rule).
2. Memory-assisted change:
   - grown vs authored record counts and salience share R (reuse drift data).
   - expectations: confirmed / violated / expired / pending counts.
3. Prediction-error learning:
   - prediction-carrying events, suprathreshold traces, trace rate over last
     100 (reuse prediction_errors data if cleanly importable; otherwise read
     its sidecar with the same validation discipline).
4. Headline distinction line: explicitly label which signals are
   parameter-like vs memory-assisted, per V4 Article 15 ("Memory-assisted
   improvement and parameter change should be distinguished"). Never present
   a count as evidence of felt learning.

## Why
Article 15 (Learning) pass 2026-12-13: learning signals are scattered across
drift/goals/predictions/selfmodel; narrative claims frozen at floor and
0/120 prediction traces are invisible without hand-reading. V4 asks whether
claimed learning predicts durable scoped change and to distinguish
memory-assisted from parameter change. This instrument makes that checkable.

## Fitness function (synthetic, pytest only)
- Seeded store with known formed habits (incl. one >=0.65, one below),
  known learned/authored preferences, known narrative claims (one at floor
  stale exactly N, one informative), known expectation outcomes, known
  prediction traces -> every reported number exact.
- Fresh store -> defined output (zeros/undefined labelled, never quiet
  collapse), no sidecar minted.
- Missing workspace/records -> ValueError before any report line.
- Malformed inputs (non-dict claim, non-finite confidence, wrong-typed
  habit strength, malformed prediction sidecar) -> ValueError, no partial
  report, no non-ValueError leak.
- Read-only: payload content byte-identical, every sidecar byte-identical,
  no file created/modified under store tree, no .tmp shadow.
- Dream ticks leave report inputs unchanged; determinism byte-identical text.
- --help lists learning; full suite green; engine + cartridge byte-identical.

## Revert signal
Any reported number disagreeing with a seeded hand count; any write from
the command; malformed input producing partial report/quiet zero/non-
ValueError leak; floor claim presented as informative learning; any
existing test regresses. In vivo disagreement = data problem to adjudicate;
instrument never run = inert, not a revert trigger.

## Assess after
2026-12-27

## Safety (binding)
Tests ONLY under pytest (autouse conftest fixture redirects all store
paths). Never run standalone probes/helpers outside pytest; never call
cmd_init/_init_store/_mint/_write_sidecar outside pytest. Never touch the
live store except the design lead's read-only verification after ship.
Run suite: PYTHONPATH=/home/hatch/workspace/projects/Jelly-Psiduck
~/workspace/.venv-house/bin/python -m pytest tests/ -q --ignore=tests/home_sim
from ~/workspace/calibos-mind/. Dated CHANGELOG.md entry. No commit.
