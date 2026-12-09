# Spec: affect-gain firing ledger (`gain_firings.json` + `mind gains`)

Date: 2026-12-08. Author: daily articles review (design lead). Domain: 10 Affect and Emotion, cycle 3.

## What changes

A new ledger sidecar `gain_firings.json` plus a read-only `mind gains` report
command. The ledger records, per waking tick, the affect-gain firings that
touched the admitted cognition view:

- For each admitted (in-view) record carrying a nonzero state-congruent boost
  (`statecongruence.state_congruent_boost_for`, +0.5) and/or a nonzero
  mood-residue boost (`mood.mood_residue_boost_for`, +0.5): the tick, the
  record id, and which gain(s) fired.
- The count of boosted records in the ranked set that were NOT admitted
  (near-miss context), per gain.

Design constraints (hard):

- No changes to the ranking in `workspace.view()` or to either gain function.
  The waking-tick path re-derives the boosts for admitted records by calling
  the gain functions with the live providers, exactly as an external probe
  would. (The Dec 8 cycle-3 probe did this on a /tmp copy; the ledger does
  the same computation in the live tick path.)
- **Amendment, design lead, Dec 8 (after critic round 2):** the re-derivation
  approach cannot be exact for fast deviations, which move inside the
  heartbeat's event steps, and the near-miss set cannot be re-derived over
  the hook-time store (a thought minted after the view was built is not a
  near-miss). The exact source for both is the view build itself. `view()`
  MAY therefore gain a minimal read-only side-channel, in the established
  `_last_view_ids` / `_last_near_miss_ids` pattern: it records the provider
  values it already read during that build (felt levels, mood residues, fast
  deviations) and the ranked record-id set into side-channel attributes.
  The side-channel changes nothing about ranking, nothing about what
  `view()` returns, and nothing about either gain function. The ledger hook
  reads the side-channel of the observed view (and the existing
  `_last_near_miss_ids` for the near-miss set) instead of re-deriving over
  the hook-time store. Any view() change beyond this side-channel recording
  is out of scope.
- The ledger is written ONLY from the waking-tick path (`_run_tick` or the
  activation path it calls), and ONLY when >= 1 admitted record carries a
  gain. Quiet ticks write nothing and mint no sidecar.
- Read-only commands (`drift`, `status`, `mood`, `stakes`, `gains`, ...) and
  dream ticks never write the ledger and never mint the sidecar.
- `mind gains` is a read-only report: total firings per gain, most recent
  firings (tick, record id, gain), firings-per-100-ticks rate, and the current
  would-be counts (records that would fire if fast deviations settled, as
  `mind mood` reports them). Fresh store: defined output, no sidecar minted.
  Malformed sidecar: fail loud (ValueError) before any report line, never a
  quiet zero or partial report.
- `mind init --force` wipes the ledger (add the path to the canonical redirect
  set in `tests/conftest.py` REDIRECTED + `_FILENAMES`, and to the cli path
  constants, so the sidecar guard and reseed paths cover it).
- Atomic save via `<sidecar>.tmp` + `os.replace` (the blanket `*.tmp`
  gitignore already covers the shadow; verify with a `git add -A` dry run
  with a planted leftover shadow, per the regression genome).
- Determinism: identical tick sequences produce a byte-identical sidecar.
- Engine + cartridge byte-identical (no engine or cartridge change).

## Why

Article 10 cycle 3 (Dec 8, tick 1510) found the affect-to-memory link rests
on mechanism-only evidence:

- The state-congruent gain fires on 68 store records but admitted none at
  tick 1510 (best boosted record rank 47 pre-dedupe, key gap 1.089 > the 0.5
  boost; zeroing both affect gains leaves the 16-admission view identical).
- The mood-residue gain has fired on 0 records in vivo since shipping Nov 3
  (fast deviations 0.800 / 0.500 vs FAST_SETTLED 0.05; `mind mood` shows
  boosted-now none, would-be 26).

Without a firing record, "never fired" is an absence of evidence, not
evidence. The ledger converts it into a checkable rate, and tells us whether
the FAST_SETTLED window ever occurs or the mood gain is structurally
unreachable. This is diagnostic instrumentation, not a behavior change: it
does not tune any gain, threshold, or rate.

## Fitness function (all on synthetic /tmp stores, never the live store)

- Seeded store with known boosted records admitted to the view: exactly those
  ids logged, with the correct gain name(s), tick, and no extras.
- Seeded store with boosted records none admitted: ledger records the
  near-miss count per gain and zero admitted firings.
- Seeded store where both gains fire on the same admitted record: one entry,
  both gains named (no double entry).
- Fresh store: `mind gains` reports a defined empty state, mints no sidecar.
- Read-only sweep (drift/status/mood/stakes/gains) leaves the sidecar
  byte-identical and mints nothing; no file created under the live tree.
- Dream ticks leave the sidecar byte-identical and mint nothing.
- `init --force` wipes the ledger, including a corrupt sidecar.
- Corrupt sidecar (bad JSON, non-dict top level, entry missing tick/id/gain,
  unknown gain name): `mind gains` raises ValueError before any report line.
- Determinism: same tick sequence replayed twice yields a byte-identical
  sidecar.
- `--help` lists `gains`. Full suite green. Engine + cartridge byte-identical.

## Revert signal

- A logged id that a hand check shows carried no gain at that tick.
- Any write from a read-only or dream path (sidecar bytes change, sidecar
  minted, file created).
- Sidecar surviving `init --force`.
- Any existing test regresses.
- In vivo: zero firings across a long window while `mind mood` keeps showing
  would-be > 0 is a finding about the gain (adjudicate the gain), not a
  ledger revert; the ledger's job is to record that. A ledger that logs
  firings nobody can reproduce from the gain functions is a defect, not a
  finding.

## Assess after

2026-12-22.

## Notes for the builder

- Read `research/builder-critic-loop.md` first; the regression genome applies
  in full, item by item, including the atomic-save-shadow rule and the
  CLI-construction mtime rule (scope no-write assertions to the operation
  under test: byte-identical payload content, mtime delta bounded by
  construction).
- Look at `calibos_mind/counterfactual.py` + `cli.py` for the established
  tick-path trace-writing pattern, and at `calibos_mind/mood.py` /
  `calibos_mind/stakes.py` for the report-instrument pattern (including how
  `mind mood` computes would-be counts).
- Tests run on synthetic /tmp stores via the `tests/conftest.py` fixture
  (`redirect_all_cli_paths` covers the new sidecar once registered). Never
  touch the live store (`mind.db`, live sidecars) from a test or a script.
- Dated CHANGELOG.md entry, mandatory. No commit.
