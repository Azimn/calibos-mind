# Spec: sensorium report instrument (`mind sensorium`)

Date: 2026-12-09. From the daily Articles review, domain 11 Embodiment.
Design lead: daily articles review (Calibos). Status: spec for builder/critic loop.

## What

A new read-only report command `mind sensorium` (new module
`calibos_mind/sensorium.py`, wired into `calibos_mind/cli.py`), reporting the
mind's bodily-environment coupling as it actually stands:

1. **Live values.** The six sensorium channels from the engine state
   (`light`, `noise`, `temperature`, `novelty`, `social_presence`, `clutter`)
   plus `location`, each printed with its current value.
2. **Per-channel engine wiring.** For each channel, the need it moves and the
   per-tick delta at the live value, computed from the engine's own
   `_apply_sensorium` (digital_subject/engine.py) and the cartridge's
   `sensory_sensitivity`:
   - noise + clutter -> comfort `-(noise + clutter) * 0.002`
   - noise -> focus `-noise * 0.002`
   - temperature -> warmth `(temperature - 0.5) * sensitivity[temperature] * 0.004`
   - novelty -> curiosity `novelty * sensitivity[novelty] * 0.002`
     (novelty itself decays `x0.97` per tick)
   - light, social_presence: no per-tick need wiring in `_apply_sensorium`
     (report as unwired, not as zero-effect)
   - location: set only from event metadata (`_apply_environment_metadata`),
     never from the tick loop; sensorium keys likewise settable only from
     event metadata.
3. **Frozen-vs-varied verdict per channel.** Each channel compared against
   `DEFAULT_SENSORIUM` (digital_subject/models.py): a channel equal to its
   default is reported `frozen at default (never varied in vivo)`; a channel
   differing from default is reported `varied` with the delta. Location
   `unknown` is reported `never set`.
4. **Headline.** One line stating whether any channel is currently varied,
   so the routine read is a single glance.

The command owns no state: no sidecar, no file, no store write beyond what
CLI construction itself does (see genome note below).

## Why

Article 11 (Embodiment), V4 criterion: "demonstrated coupling between
represented bodily conditions and behavior", with the suggested probe "vary
sensing conditions... resulting choices should reflect those constraints."
The Dec 9 adversarial pass found the engine's `_apply_sensorium` IS wired
(code-live), but every channel sits at its frozen default in vivo
(temperature 0.55, social_presence 0.0, novelty ~9e-22, light 0.5,
noise 0.2, clutter 0.15) and location reads `unknown`, because no event in
vivo ever carries sensorium metadata. The coupling is unexercised, and no
instrument currently reports sensorium state or its wiring, so the gap is
invisible in routine operation. This instrument makes it visible. It
measures; it does not install fake embodiment (no synthetic sensorium
events, no staged location).

## Fitness function (synthetic stores only)

- Seeded store with known sensorium values (e.g. temperature 0.9, noise 0.8,
  novelty 0.5, social_presence 1.0) and known cartridge sensitivities ->
  every reported number exact, including each per-tick need delta computed
  from the seeded values and the sensitivities, and each channel's
  varied/frozen verdict.
- Seeded store with sensorium exactly at DEFAULT_SENSORIUM -> every channel
  reported frozen at default; headline says none varied.
- Seeded store with location set (e.g. "garden") -> location reported as
  set with that value; location absent/unknown -> reported never set.
- Channel with no per-tick wiring (light, social_presence) -> reported as
  unwired, never as a zero delta.
- Fresh store -> defined output (defaults, all frozen, location never set),
  no sidecar minted.
- Missing `workspace`/`records` section -> ValueError before any report
  line, never a quiet zero. Genuinely empty records list may report zero.
- Read-only sweep: store payload byte-identical (payload hash, not file
  md5 — see genome note), every sidecar byte-identical, no sidecar minted,
  no file created. Dream ticks leave tick/narrative unchanged.
- Determinism: byte-identical text on replay.
- `--help` lists sensorium.
- Full suite green; engine + cartridge byte-identical.

## Revert signal

- A reported value or delta disagreeing with a seeded store.
- A channel reported frozen that a seeded store shows varied, or vice versa.
- A per-tick delta computed from anything other than the engine's
  `_apply_sensorium` formula and the cartridge sensitivities.
- Any write from the command (payload change, sidecar created, file
  created) — this command owns no state, so any write is a defect.
- A malformed store producing a partial report or a quiet zero.
- Any existing test regresses.
- In vivo: a report disagreeing with a hand count is a data problem to
  adjudicate, not a mechanism revert. Instrument never run is inert, not a
  revert trigger.

## Genome notes for builder and critic

- Read `research/builder-critic-loop.md` first and check the regression
  genome item by item; the critic will do the same.
- **CLI construction is never mtime-silent** (2026-09-26): `cli._subject()`
  rewrites the SQLite payload row on construction. Scope no-write
  assertions to payload-content equality (hash the `subject.payload` string),
  never to file md5 or mtime.
- **Atomic-save shadows are publishable files**: this instrument owns no
  sidecar and must not create one; if any test helper writes a `.tmp` file,
  it must be cleaned up and the blanket `*.tmp` gitignore verified by a
  dry-run `git add -A`.
- **Silent defaults**: report "undefined"/"never set" for missing data,
  never a quiet zero.
- Tests run on synthetic `/tmp` stores ONLY, never the live store. Do not
  run any script, probe, or test helper against the live store
  (`~/workspace/calibos-mind/mind.db` or its sidecars). The Dec 8 incident
  (a critic probe ran against the live store and seeded 14 synthetic
  records) must not repeat: every standalone script must patch the COMPLETE
  path set (see `tests/conftest.py`) or run under pytest with the fixture.
  Never run test helpers outside pytest.

## Assess after

2026-12-23.
