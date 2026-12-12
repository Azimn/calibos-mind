# Spec: surprise-triggered reflection gate (domain 13, 2026-12-11)

## What
`calibos_mind/narrative.py` `maybe_reflect_bidirectional` currently fires only
on the reflection-interval gate: `tick % reflection_interval == 0`
(`reflection_interval` defaults to 12, no `[reflection]` override in
`calibos.toml`). The Article 13 (Cognitive Rhythm) pass on 2026-12-11 found
this is the most uniform appraisal sequence in the mind: reflection cadence
never varies with urgency, familiarity, uncertainty, or surprise, while V4
asks whether processing choices change under varying conditions.

Change: the gate also fires on the tick immediately after a genuine surprise
event — a closed interoceptive realization episode (a realization record
minted). Concretely, at tick T the gate fires when `T % 12 == 0` OR a
realization record exists with `tick == T - 1`.

## Why
A reflection cadence that only ever counts to 12 is a uniform appraisal
sequence by construction. A realization (felt/actual gap swung and converged)
is the engine's own surprise signal: the one event class the heartbeat itself
produces that says "something just changed that I misjudged." Letting it
pull reflection forward is adaptive processing dynamics, not installed
theater: no feeling is scripted, no quirk is performed; an existing
mechanism's schedule becomes state-sensitive.

## Scope (deliberately narrow)
- Only ONE surprise class: closed realization episodes. Contradiction flags
  are out of scope: flags are raised by the waker-invoked `consolidate`
  dry-run, outside the heartbeat, so the gate cannot observe a flag's
  raising tick; do not wire the proposals journal into the gate.
- Only the interval condition changes. The minimum-evidence gate (recent 24
  memories, >= 3) and the >= 3-repeated-tag requirement for claim minting
  are untouched. A surprise-triggered gate that finds no repeated tag still
  applies decay to unrehearsed claims, exactly as an interval gate does.
- Identification of a realization record must use the existing
  `parse_realization_text` discriminator (interoception.py), never a text
  substring. Follow-through temporal records (`source == "temporal"`,
  `generated_by == "cognition"`, non-realization text) must NOT trigger.
- Ordering fact the implementation relies on: in `cli._run_tick` the
  heartbeat runs first and the interoception update + `mint_realization`
  runs after, so a realization minted at tick T is visible to the gate at
  tick T+1. Do not reorder the tick pipeline.
- Dream ticks must never fire the surprise gate (dream isolation: body, tick,
  conduct frozen). Verify what `_maybe_reflect` does on the dream path today
  and keep it unchanged.
- Decay stays time-based from `claim.updated_tick` (already the case), so an
  extra gate neither loses nor double-counts decay.

## Fitness function (synthetic /tmp stores only, never the live store)
1. Seeded store with a parseable realization record at tick T-1, T % 12 != 0,
   and a repeated-tag evidence basis present -> the gate fires at T (claim
   decay applied to unrehearsed claims and/or the repeated-tag claim revised
   or minted, as the existing gate logic dictates).
2. Same store with no realization record and T % 12 != 0 -> gate does not
   fire; narrative claims byte-identical to the pre-tick state.
3. Realization record at tick T-2 only (none at T-1) -> gate does not fire
   at T (no stale trigger; each realization pulls at most one extra gate).
4. Follow-through temporal record (non-realization text) at T-1 -> gate does
   not fire.
5. Two realizations at consecutive ticks T-2 and T-1 -> exactly one extra
   gate (at T), no double fire.
6. Dream ticks: a realization at the last waking tick does not cause a
   reflection gate on a dream tick; dream isolation assertions still pass
   (body/tick/conduct/trace unchanged across the dream tick).
7. Decay honesty: running an extra surprise gate and then the next interval
   gate produces the same claim confidences as the interval gate alone over
   the same elapsed ticks (no double-decay).
8. Determinism: identical tick sequences produce byte-identical narrative
   state.
9. Read-only commands (`drift`, `status`, `selfmodel`, `conflicts`,
   `sensorium`, `attention`, `mood`, `gains`, `followthrough`, `motivation`,
   `consolidate --list`) never trigger a gate and never change narrative
   claims.
10. Full test suite green; engine (frozen venv) and cartridge byte-identical
    (overlay only, same precedent as the bidirectional-confidence patch:
    revertible by deleting the change and its import).

## Revert signal
- A gate firing at a tick with no realization at T-1 and T % 12 != 0.
- A realization at T-1 not pulling a gate at T (dead instrument).
- Claim decay after extra gates differing from the time-based expectation
  (double-decay).
- A surprise gate firing on a dream tick, or any dream-isolation failure
  traced to this change.
- Any existing test regresses.

## Assess after
2026-12-25.

## Changelog
Dated CHANGELOG.md entry, no commit (the backup job handles that).
