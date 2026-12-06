# Spec: motivation report instrument (`mind motivation`)

Date: 2026-12-05. Source: Articles daily review, domain 7 Motivation.
Motivation: V4 Article 7 reframes the article as a test of whether represented
motivations exert measurable causal pressure under competing demands, and
whether changes in stated priorities correspond to changes in actual selection
and effort. The Dec 5 review (tick 1462) found the conduct side of that test
measurable but scattered (ambivalence markers, followthrough shifts, goals
instrument) and the stated-priority side vacuous (only 2 narrative claims, both
at the ~0.5 floor, updated ticks 144 and 612), with no single place that puts
pressure, selection, contest, and stated priority side by side. This mutation
builds only the instrument — a read-only report — and changes no selection,
retrieval, salience, or conduct outcome. Whether any finding later becomes a
mechanism is a separate decision, not this mutation.

## What changes
- New module `calibos_mind/motivation.py`: a read-only report over live state.
  No sidecar of its own; it reads the engine needs/pressures, the ambivalence
  sidecar (read-only), the goals sidecar (read-only), the followthrough sidecar
  (read-only), and the narrative claims. It mints nothing and writes nothing.
- New read-only CLI command `mind motivation`: one row per need (the 13 engine
  needs), each showing:
  - current level (graded value) and felt band, using the same banding `mind
    status` uses (pressing / stirring / settled);
  - last tick the need drove conduct, and its share of conduct over the last
    100 waking ticks, derived from the same conduct history `mind status`
    uses for its recent-conduct line, mapped through trigger->action
    (authored + formed habits). The drive-set for a need is its
    `NEED_ACTIONS[need]` options, plus strength >= 0.65 habits with this
    trigger whose action is one of those options; a habit whose action is
    outside the need's options can never fire for that need (the engine
    requires `habit.action in options`) and is never credited. CONCEAL is in
    no need's options and is therefore never credited to any need. A need
    with no conduct in the window reports share 0.00 and last tick "never in window", never a quiet zero that could
    be mistaken for a measured zero: the line must distinguish "no conduct in
    window" from "share 0.00 after N selections" explicitly where they differ;
  - near-tie involvement over the last 100 ticks from the ambivalence sidecar:
    count of onsets naming the need as a contender, and the minimum margin
    among them (or "none"). Margins are read as absolute values throughout:
    the near-tie threshold is |margin| < 0.01 and the reported minimum is the
    minimum |margin| (the closest contest), so a signed margin can never
    hide a genuine near-tie behind a raw minimum.
  - any narrative claim naming the need's concept, with confidence and
    staleness (current tick minus updated_tick). A claim record missing its
    proposition is malformed and fails loud with ValueError, like every other
    malformed input this report reads.
- Summary lines: open commitments / open expectations (same numbers as `mind
  goals`); contested-margin onsets in the last 100 ticks and how many were
  near-ties (margin < 0.01); and the correspondence line: narrative claims
  within 0.001 of the 0.5 floor are listed as "at floor / uninformative for
  the stated-priority correspondence test", never presented as evidence of a
  stated priority.
- Dated CHANGELOG.md entry. No commit.

## What does NOT change
- No store records are minted, no prose is composed, no retrieval / salience /
  drift / conduct outcome changes. View construction and conduct selection are
  byte-identical with and without the report.
- Engine (frozen engine files) and cartridge are byte-identical.
- Dream ticks and read-only commands never touch any sidecar; this command
  owns no sidecar and must mint none.

## Fitness function (synthetic /tmp stores only, never the live store)
- Synthetic store built through the public tick path with known needs: a need
  graded high (e.g. loneliness 0.68) that drove 3 of the last 10 conduct
  selections reports level 0.68 (within rounding), band pressing, share 0.30
  over a 10-tick window (or the exact window the implementation documents),
  and the correct last-won tick.
- A need with no conduct in the window reports share 0.00 with an explicit
  "no conduct in window" marker, not a bare 0.00 that hides the distinction.
- Ambivalence markers on a synthetic sidecar: a need named in 2 onsets with
  margins 0.0031 and 0.11 reports count 2, min margin 0.0031; a need named in
  no onset reports "none".
- A narrative claim at confidence 0.5 (floor) naming a need is listed as at
  floor / uninformative; a claim at 0.59 is listed with its confidence and
  staleness. Staleness arithmetic is exact (current tick minus updated_tick).
- Summary lines match `mind goals` counts on the same synthetic store
  (commitments/expectations), and the near-tie count matches the ambivalence
  fixture (margin < 0.01 threshold, boundary 0.01 excluded, 0.0099 included).
- Missing ambivalence sidecar -> defined output (near-tie columns "none"),
  no crash, no sidecar minted. A present sidecar missing its `markers` key
  is malformed and fails loud with ValueError (the absent-*file* case stays
  defined output); a `markers` section that is not a list likewise raises.
- A habit whose action is outside the need's `NEED_ACTIONS` options is never
  credited to that need, even at strength >= 0.65: a loneliness-triggered
  habit with action REST contributes nothing to loneliness's share or
  last-won tick.
- The reported minimum margin is the minimum |margin|: onsets at -0.11 and
  0.0031 report min margin 0.0031 and near-tie count 1.
- A narrative claim record missing its proposition fails loud with ValueError,
  not KeyError.
- Fresh store: defined "no motivation signals" output; mints no sidecar;
  every row present with levels from the seeded defaults.
- Read-only sweep (drift/status/selfmodel/access/conflicts/motivation report)
  leaves every sidecar byte-identical and mints nothing; dream ticks leave
  everything untouched.
- `mind init --force` wipes nothing this mutation owns (it owns no sidecar);
  the report still runs on the reseeded store.
- Determinism: identical synthetic stores -> byte-identical report output.
- Full test suite green (excluding the known pre-existing home_sim ordering
  artifact, verified pre-existing on a pristine worktree if it manifests).

## Revert signal
- Any write from the report path (sidecar bytes change, record minted, store
  change-counter moves).
- A reported number that disagrees with the synthetic fixture it was computed
  from (level, share, last-won tick, near-tie count/min margin, staleness).
- A floor narrative claim presented as a stated priority, or a "no conduct in
  window" case reported as a measured 0.00 share.
- Crash on a missing ambivalence sidecar or a fresh store.
- Any existing test regresses.

## Assess after
2026-12-19
