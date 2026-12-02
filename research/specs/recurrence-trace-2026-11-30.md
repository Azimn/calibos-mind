# Spec: recurrence trace (admission-recurrence marker)

Date: 2026-11-30. Source: Articles daily review, domain 2 Spontaneous Thought.
Motivation: V4 Article 2's "why am I thinking about this again?" check is absent
(0 records). It must emerge, not be installed as composed prose. The engine-level
substrate is a measurable recurrence signal: a record that keeps being admitted
to the view across widely separated ticks is, measurably, something that keeps
coming back. This mutation builds only the instrument — a tracker plus a
read-only report — and composes no prose about any record. Whether the marker
later surfaces into the view is a separate decision, not this mutation.

## What changes
- New module `calibos_mind/recurrence.py`: a tracker observing view admissions
  (record ids admitted to the top-16 view) on waking/heartbeat ticks only.
  Sidecar `recurrence.json` holds, per tracked record id: first admission tick,
  last admission tick, admission count, and marker state.
- A record becomes a recurrence when it reaches >= 3 admissions spanning
  >= 100 ticks (last_tick - first_tick >= 100). Exactly one marker per record;
  further admissions update count/span but mint no second marker.
- New read-only CLI command `mind recurrence`: reports marked recurrences
  (record id, first/last tick, span, admission count), or a defined
  "no recurrences recorded" output on a fresh store. The command owns no state
  and must mint no sidecar.
- Dated CHANGELOG.md entry. No commit.

## What does NOT change
- No store records are minted, no prose is composed, no retrieval / salience /
  drift / conduct outcome changes. View construction is byte-identical with and
  without the tracker. The tracker is an observer, never a selector.
- Engine (`calibos_mind/engine/` or frozen engine files) and cartridge are
  byte-identical.
- Dream ticks and read-only commands never touch the sidecar.

## Fitness function (synthetic /tmp stores only, never the live store)
- Record admitted at ticks 100, 250, 400 (span 300, 3 admissions) -> exactly
  one recurrence marker naming the record id, first tick 100, last tick 400,
  count 3.
- 3 admissions within a < 100-tick span -> no marker.
- 2 admissions spanning > 100 ticks -> no marker.
- Further admissions after marking (e.g. tick 500) update count to 4 and
  last_tick to 500, and mint no second marker.
- A second record recurring independently gets its own marker; no cross-talk.
- Marker state survives save/load round-trip.
- Read-only sweep (drift/status/selfmodel/access/recurrence report) leaves the
  sidecar byte-identical and mints nothing; dream ticks leave it untouched.
- `mind recurrence` on a fresh store reports no recurrences and mints no sidecar.
- `mind init --force` wipes the sidecar.
- Determinism: identical admission sequences -> byte-identical sidecar.
- Sidecar growth is bounded (documented cap with eviction; e.g. keep the most
  recent 512 tracked records by last_tick). A 1000-admission soak stays bounded.
- Malformed sidecar (bad JSON, wrong types, negative ticks) fails loud with
  ValueError before any tick advances; no partial write.
- Full test suite green (excluding the known pre-existing home_sim ordering
  artifact, verified pre-existing on a pristine worktree if it manifests).

## Revert signal
- A marker for a record admitted fewer than 3 times or spanning < 100 ticks.
- A duplicate marker for one record.
- Any write from a read-only or dream path.
- Sidecar surviving `mind init --force`.
- Any existing test regresses.
- In vivo: instrument never marking across a long window is inert, not a
  revert trigger; a marker the waker judges mismeasured is a data problem
  (adjudicate the record), not a mechanism revert.

## Assess after
2026-12-14.

## Regression genome
Follow research/builder-critic-loop.md. The critic checks the genome item by
item, including: read-only violations, silent defaults (fresh store must report
"undefined"/no-recurrences, never a quiet zero), sidecar/state reset on reseed,
dream/conduct isolation, atomic-save shadows are publishable files (any
`<sidecar>.tmp` + os.replace writer must be covered by the blanket `*.tmp`
gitignore — dry-run `git add -A` with a planted leftover shadow), and
CLI construction is never mtime-silent (scope no-write assertions to the
operation under test, byte-identical payload content).
