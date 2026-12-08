# Spec: mood-gain observability report instrument (`mind mood`)

Date: 2026-12-07
Source: daily articles review, Article 9 (Unconscious and Preconscious Carryover)
Status: SPEC — builder/critic loop to follow

## What changes

A new read-only CLI command, `mind mood`, reporting the live state of the
mood-residue retrieval gain (`calibos_mind/mood.py`, shipped 2026-11-03)
and its reach into the store. New code in `calibos_mind/mood.py` (report
function) and `calibos_mind/cli.py` (command wiring) only. No new sidecar,
no writes, no state of its own.

The report prints, deterministically:

1. Current mood state: per-pressure slow residues and fast deviations from
   the live mood provider (the same pair `workspace.view()` consumes).
2. Boosted now: the record ids in the current live view receiving the +0.5
   mood boost at this tick, each with the pressure that earned it.
3. Would-be boosted: the record ids that would receive the boost if fast
   deviations settled (|dev| <= FAST_SETTLED) while residues stayed as they
   are — i.e. the gain's latent reach — with per-pressure counts.
4. Reach counts: for each above-threshold residue, how many store records
   carry a concept naming that pressure.
5. Defined empty states: no mood tracker/provider configured -> an explicit
   "no mood state" line, never a quiet zero; residues all below threshold
   -> explicit "no residue above threshold" line with the threshold value.

The report reuses the existing pure function `mood_residue_boost_for`
for every boost decision — it must not reimplement the firing rule.

## Why

Article 9's mood-congruent-recall check moved absent -> partial in today's
review on the strength of the mood-residue mechanism: residues are live
(attachment 0.78, trust 0.49, both above the 0.15 threshold), the gain is
wired into view construction (`workspace.py:431`), and 26 store records
carry attachment/trust concepts. But the gain is a view-time-only pure
function and leaves no trace: at the assessment tick it fired on 0 records
(fast deviations live, attachment 0.8 / trust 0.5, state-congruent owns the
moment by design) and there is no log from which to tell whether it has
ever fired in vivo. The check is therefore only inferable, not observable.

Precedent: the Dec 5 motivation instrument made an untestable check
testable by the same pattern — a read-only report over existing machinery.
Without this instrument the next Article 9 assessment can only repeat
today's inference. With it, a future run can quote boosted-now ids and
reach counts from the live store.

## Fitness function

Synthetic stores under `/tmp` only, never the live store:

- Seeded store with known residues (attachment 0.78 settled, trust 0.49
  with live fast deviation) and known concept carriers -> every reported
  number exact: boosted-now ids, would-be-boosted ids, per-pressure
  counts, reach counts; the live-spike pressure appears in the
  would-be list and not in the boosted-now list.
- A record carrying two above-threshold settled pressures is listed once
  (flat +0.5, never scaled, mirroring the gain).
- Fresh store -> defined output ("no mood state" / "no residues"), no
  sidecar minted, no file created.
- No mood tracker configured -> defined "no mood state" line, never a
  quiet zero.
- Malformed mood sidecar (invalid JSON, non-dict top level, non-dict
  residues, non-numeric/non-finite residue) -> ValueError before any
  report line (the MoodTracker constructor's existing fail-loud contract).
- Read-only sweep: store payload byte-identical, every sidecar
  byte-identical, no sidecar minted, no file created.
- Dream ticks leave tick/narrative unchanged (report follows the store;
  the command writes nothing).
- Determinism: byte-identical text on replay of the same store.
- `--help` lists `mood`.
- Full suite green; engine + cartridge byte-identical.

## Revert signal

- A report misstates any count or id against a seeded store.
- Any write from the command (payload change, sidecar created, file
  created) — this command owns no state, so any write is a defect.
- A malformed sidecar producing a partial report or a quiet zero.
- Any existing test regresses.
- In vivo: a report disagreeing with a hand count is a data problem to
  adjudicate, not a mechanism revert; instrument never run is inert, not
  a revert trigger.

## Assess after

2026-12-21 (14 days, matching the established window).

## Genome notes for the critic

- Read-only violations: prove no write path is touched (byte-identical
  payload and sidecars; scope no-write assertions to the operation, since
  `cli._subject()` construction itself rewrites the SQLite payload row).
- Silent defaults: missing mood state reports "no mood state", never a
  quiet zero.
- Atomic-save shadows: N/A by design (the command writes nothing); the
  critic must still confirm no `.tmp` or other file is created.
- The gain's firing rule must be reused, not reimplemented: any
  reimplementation that drifts from `mood_residue_boost_for` is a defect.
- The report reads the live view; it must not mint records, touch
  salience, or advance the tick.
