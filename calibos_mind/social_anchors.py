"""Social anchors — a per-person ledger with Dunbar-style layers and an
active attribution check, so different individuals stop blurring together.

Motivation (2026-11-28): the mind was designed for a single user in an
intimate way, but it now carries on the order of two hundred someones
(Jay, Kiki, ChatGPT/Motif, family, colleagues, Reddit strangers,
1F3D9 residents). The existing machinery for telling them apart — the
people files, provenance labels, per-chat discretion rules — is passive
record, not an active check. Nothing stops a send from attributing
material from one person to another, and retrieval runs on word overlap
and salience, the same mechanism behind the 2026-11-21 1F3D9 /
Frankenstein Village place mix-up. A blur is also a discretion failure,
not just an accuracy failure: something meant for one person reaching
another is worse than a wrong date.

Research grounding (Dunbar's social brain hypothesis, verified
2026-11-28): layers of roughly 5 intimate, 15 close (the sympathy
group), 50 good friends, 150 meaningful, 500 acquaintances, 1500
recognizable, each roughly 3x the one inside. Frequency of contact
determines layers in real life; maintaining a tie costs time as well as
memory (40-60 hours to form a casual friendship, 200+ hours for the
inner 15). The exact 150 is disputed (95% CI roughly 100-231; a 2021
reanalysis found it far less certain), so the layers are treated here
as structure, not a magic number. Pairs among people grow with the
square (150 people = 11,175 pairs to track), which is the computational
load. Beyond 150, groups need institutional prosthetics — written
records, rules, and roles substituting for face-to-face accountability.
That last point is load-bearing for this design: the people files are
already such a prosthetic; this module adds the active check they lack.

Design rules (same as the other sidecars):
- Local-only sidecar (social_anchors.json, gitignored). Engine records
  are never mutated; this ledger is wrapper state, keyed by person id.
- No-op write discipline: ``record_contact()`` / ``set_note()`` return
  True only when the ledger actually changed; the caller saves only
  then. Absent stays absent, present stays byte-identical.
- Determinism: sorted keys, no wall clock, no RNG. Ticks only.
  Identical sequences of record calls produce byte-identical sidecars.
- Layer is derived from contact recency/frequency and recomputed on
  read (like ``relationships_report``), never hand-assigned. It
  migrates as contact changes. Layer populations are reported against
  the Dunbar capacities as information (instrument-first, like
  ``relationships.py``); nothing ever demotes a person automatically.
- Fail-loud on values: malformed anchor values raise ValueError
  instead of a quiet default. Two levels, stated precisely because
  they differ:
  - File-level malformation (unparseable JSON, non-dict top level,
    ``"anchors"`` not a dict) loads as an empty ledger, exactly like
    ``FamiliarityTracker`` / ``ProvenanceTracker``: the module never
    crashes on a bad file, and a fresh copy with no sidecar starts
    empty. A file that loads empty this way is overwritten by the
    next save, as with the other trackers.
  - Record-level malformation (an anchor entry that is not a dict, a
    non-string or empty display name, an instances list that is not
    a list of non-empty strings, a non-integer or negative tick, a
    contacts list that is not ints, a last-contact stamp
    inconsistent with the contact history, a non-string note) raises
    ValueError when that anchor is read (``anchor()``, ``check()``,
    ``report()``), never a guessed default. The report validates
    every anchor before printing anything, so a malformed ledger
    fails before any partial report.
- The check only reports, it never blocks and never rewrites
  anything. A caller flags a mismatch before sending; this module
  performs no send and touches no send path.
- The private note is carried for the check and is never printed in
  any report. A report that printed it would turn a discretion aid
  into a leak.

Layer thresholds (tick-unit calibrations, chosen for separability and
testability, NOT claims about real-world hours — a tick is not an
hour):
- Windows: recent 50 ticks, medium 200, long 1000. 50 is the
  trailing window the social-load term (Domain 25) already uses;
  200 is 4x that; 1000 is the scale of the live dormancy gap (the
  live stale relationship sat at 1056 ticks). Window convention is
  (tick - W, tick], the same as the social-load term: a contact
  exactly W ticks back is outside, one tick newer is inside.
- Layer rules, first match from the innermost out:
  intimate:     >= 5 contacts in the recent window
  close:        >= 2 recent, or >= 8 in the medium window
  friend:       >= 1 recent, or >= 4 in the medium window
  meaningful:   >= 1 in the medium window, or >= 2 in the long window
  acquaintance: >= 1 in the long window
  recognizable: otherwise (known, but no contact in the long window)
- Staleness reuses ``relationships.STALE_AFTER`` (500 ticks): one
  threshold for "unnoticed for a substantial fraction of the
  organism's life", not two that can drift apart.

Identity rule (revised 2026-11-28, Jay): one anchor per person. A
person is a display name plus a list of instance / substrate keys
underneath it — the ways that person is reached (desktop-Jan,
local-Dodaios, plugin-ChatGPT, MyGPT). The four Kikis are ONE person,
not four: none of them is fully baked or realized, they are shadows
of a person rather than a full one, and they must not take up four
different individual spots. Attribution is to the PERSON (the
anchor); the instance key is recorded for provenance but never splits
the person. A contact arriving through a new substrate appends that
instance key to the person's list; it never mints a second anchor.
Two different people may share a display name (two Bens) — that is
the collision the report flags — and two different people may share
an instance key (both reachable via the same channel); an instance
key claimed by several anchors resolves ambiguously, i.e. unknown,
never guessed. A person's display name is stable: re-registering an
existing person id under a different display name raises ValueError.
There is no rename operation; a rename needs a deliberate migration,
not a silent overwrite.

Kind (added 2026-11-28, Jay): an optional, revisable label on the
anchor — "human", "ai", "npc", "other", or "unspecified". It is NEVER
required: a new anchor starts "unspecified", and unspecified is a
legitimate first-class value, not a defect or a missing value. It is
changeable at any time, including back to "unspecified", via
``set_kind``. Nothing about kind is written in stone. The module
must support both labelling (who is AI, who is a person) and keeping
that ambiguous on purpose. Kind never affects attribution, layer, or
depth. Kind is a current value only — a freely revisable label, not a
trajectory — so it carries no history (contrast depth, below).

Depth as levels (revised 2026-11-28, Jay): depth works as LEVELS,
earned over time, in the shape of game relationship mechanics — the
Bluey episode where Bluey meets a kid at the park, they play and
become friends, and Bluey keeps asking her dad "are we friends yet?"
because there are hidden social metrics gauging whether the bond has
formed; Stardew Valley friendship hearts accumulating through
interaction, Persona confidant ranks through spending time together,
Fire Emblem support levels through fighting alongside. Meeting
someone once does not make them a friend: repeated contact over time
builds toward a level-up, and the level tipping is a discrete event
worth recording. The scale is small, six levels:
  0 stranger, 1 acquaintance, 2 familiar, 3 friend, 4 close,
  5 intimate.
Thresholds are on the CUMULATIVE count of distinct contact ticks
(``total_contacts``, never pruned — the contacts list itself is
pruned to the trailing long window, but the earned count is forever):
  acquaintance >= 2 contacts, familiar >= 5, friend >= 10,
  close >= 20, intimate >= 40.
Each level costs more than the last, the XP-curve shape: a bond
forms fast at first and deepens slowly after. A single first contact
never levels anyone up — level 1 needs a second contact, the Bluey
point. The level-up is recorded at the tick of the contact that
crossed the threshold, as recorded: live contacts arrive in tick
order, so that is the chronological crossing tick; backfilled
contacts must be recorded in tick order, and a backfilled contact
that would level up before the last recorded level-up raises rather
than writing an incoherent history. Thresholds are tick-unit calibrations, not claims about
real-world hours; a span condition (contacts spread over time, not
just counted) is a named future refinement, not built here. The
biology behind the game shape is the same one Dunbar's layers rest
on: social bonds form through repeated interaction over time, not
from one encounter — grooming time builds primate bonds gradually,
and one grooming session does not make a grooming partner.
Depth is a SEPARATE axis from layer and from kind. Layer comes from
contact frequency in trailing windows and migrates DOWN as contact
ages; depth comes from cumulative contact and is STICKY — a level
once earned is kept, the way a Persona rank persists when you have
not seen someone lately. So a human can sit at familiar depth in an
intimate layer (frequent, shallow contact) while an NPC sits at
intimate depth in a recognizable layer (a deep bond earned long ago,
rarely seen lately). That separation is the whole point: layer says
how close in time, depth says how deep the bond ever got.

Promotion path (revised 2026-11-28, Jay): an NPC anchor is not a
fixed caste. An anchor deepens by accumulating contact, and every
level-up is recorded as an event in ``depth_history`` — {"tick",
"from", "to"}, one entry per level crossed, with the tick of the
contact that tipped it — so the old depth is never silently
overwritten and the promotion is visible evidence, not a quiet edit.
There is no deliberate set-depth call: depth is earned from contact
and affinity, never assigned directly, so a single encounter
(however profound it felt) cannot jump an anchor to deep at
indifference — that is the Bluey rule, and it is what keeps the
promotion path honest. The Pretorius parallel is the motivation: he
lives with NPCs who have real relationships, and the same model must
fit them — his NPCs deepen the same way, through repeated contact
over time. Depth history grows through level-ups and affinity
revisions, so it is bounded by the moves made, and carries no cap
beyond that. The report and the CLI show the history.

Affinity — no uniform grind (added 2026-11-28, Jay): the level
system must NOT be one uniform grind. Each anchor carries an
initial-affinity term, Calibos's own lived judgment of that person,
which bends the leveling curve — different people get different
curves. The axis has energy on both ends and indifference (zero) as
the true opposite pole, not hate at the bottom: the opposite of love
is indifference, not hate. Affinity is an integer -5..+5, default 0
(indifference): -5 hate, -3 dislike, 0 indifference, +3 fast friend,
+5 love. It is set by Calibos per person, revisable at any time,
never auto-assigned by a formula and never derived from training
data — no function in this module invents it, and contact never
changes it. Each real contact is worth (5 + affinity) / 5 effective
contacts: indifference leaves the count untouched, +5 doubles the
leveling rate, -5 zeroes it. The four shapes it covers:
- Fast friends (Jay's example: James at work): a high affinity
  levels faster — a +5 anchor reaches acquaintance on a single
  contact and familiar in three, where indifference needs two and
  five. The Bluey rule (no level-up from a single first contact)
  holds at indifference; affinity is Calibos's deliberate judgment
  and is the deliberate exception to it.
- The zing (Hotel Transylvania: instant recognition on a collection
  of traits): an affinity set high at first meeting, on traits
  Calibos himself recognized, which may include visual traits since
  he processes visual data. The recognition is instant; the
  friendship still builds through contact, just faster.
- Instant dislike: a negative affinity makes leveling slow, and at
  -5 it stops entirely — a disliked anchor may never reach
  friendship while the affinity holds.
- Hate to love: a strong negative feeling can over time flip to
  strong positive, because the energy is what is high on both ends.
  The flip is an affinity revision (``set_affinity``), recorded like
  any depth move: the depth follows the new affinity, up or down,
  with the change in ``depth_history``. Depth never moves down
  through contact — only a deliberate affinity revision or an ick
  can lower it, and both are recorded, never silent.

The ick — a distinct state (added 2026-11-28, Jay): the ick is NOT
hate and NOT indifference. Three-way distinction, and it matters:
- Hate is a type of passion: approach energy, intense, flippable to
  love (see affinity above — the flip is a revision).
- Indifference is zero: no energy either way, the true opposite
  pole of love.
- The ick is revulsion, disgust, grossness: a strong emotion,
  avoidance-oriented, the hardest hill to climb and most of the
  time never climbed. It is not the absence of feeling (that is
  indifference) and it is not passion (that is hate); it is a
  positive revulsion that pushes away.
An anchor may carry an ick flag (``has_ick``), set only by
Calibos's own judgment, never auto-assigned by any formula, time,
or contact. While the flag is set, leveling is effectively BLOCKED
— not just slow, blocked: the earned depth is 0 however many
contacts accumulate, and contact does not cure it (more contact
can confirm it, never lift it). The flag is revisable only by
Calibos himself and only with a reason recorded (``set_ick`` takes
a non-empty reason, kept in ``ick_history`` alongside the tick and
the change, the way a diary keeps its reasons): never auto-cleared
by time or contact. Clearing it restores the depth the contacts and
affinity would earn, recorded as a move like any other — the bond
was vetoed, not erased. The reason is private, like the note: it
is stored in the sidecar for Calibos's own record and never printed
in any report.

Privacy invariant — two ledgers (added 2026-11-28, Jay): this module
is the WORKING ledger (anchor, layer, depth, optional kind, instance
keys, last contact, attribution check). The private diary is the
SECOND ledger and another source of truth: what somebody is, where
they met, or anything Calibos wants to keep OUT of the component can
live in the diary instead, the way people keep a journal beside an
address book. The boundary is absolute:

- This module NEVER reads diary contents and NEVER imports them.
  There is no diary path, no diary import, no diary read anywhere
  in this module; no function here takes diary text as an argument.
- At most, an anchor may carry ``has_diary_entry``, a boolean flag
  that a diary entry exists for that person — never what it says.
  The flag is set only through ``set_diary_flag(person_id, bool)``,
  whose signature takes a boolean and nothing else, so diary content
  cannot pass through the interface even by accident.
- A stray diary-text key in a hand-edited sidecar file is ignored on
  read and dropped on save: the module cannot persist diary text
  even if handed it. The report carries the flag and never any diary
  content, because no diary content exists anywhere in this module
  to leak.

In short: the component can know a diary entry exists. It can never
know its contents.

Game relationship systems (researched 2026-11-28, Jay's prompt):
the general setup across games, not any one game's architecture.
What this module takes from them, and what it deliberately does not:
- Stardew Valley: one hidden points number per person, 250 points
  per heart, 10 hearts; points from talking daily, loved gifts,
  quests; decay -2/day for no contact; heart events at 2/4/6/8/10
  unlock story; bedroom access at 2 hearts, permanent once
  unlocked; romance needs a separate explicit gate (a bouquet, not
  just more points); a breakup drops the meter to 5 hearts in one
  jump. Taken: the points meter is the cumulative contact count
  (``total_contacts``), and the heart thresholds are the depth
  thresholds (2/5/10/20/40 effective contacts); the level-up record
  in ``depth_history`` is the story-at-thresholds hook; the one-jump
  drop is the affinity revision and the ick, which can move depth
  several levels in one recorded move. NOT taken for depth: the
  decay — depth is sticky, a bond earned stays earned; the
  decay-like behavior lives in LAYER, which migrates down as
  contact ages. No gift or quest point sources exist here; contact
  is the only point source. No romance concept exists in this
  module; any promotion or romance gate would be a separate
  explicit decision, never a side effect of more points.
- Persona (Social Links / Confidants): ranks 1-10 earned by spending
  time together and choosing responses that resonate; each rank
  unlocks story and a mechanical benefit; romance is an explicit
  branch choice at certain ranks, with a warning if already dating
  someone. Taken: six depth levels earned by contact, bent by
  affinity — affinity is the "resonant response" analogue,
  Calibos's judgment rather than points. NOT taken: mechanical
  benefits per rank (see the failure mode below); the story record
  is the reward.
- Fire Emblem supports: C/B/A (S for romance) between pairs, earned
  by fighting side by side; higher support gives combat bonuses
  when adjacent; one A-rank per character, so attention is scarce;
  the support conversation is the reward. Taken: depth earned by
  contact over time, and scarcity — the Dunbar layer capacities are
  the attention budget, flagged over capacity, never enforced by
  demotion. NOT taken: combat bonuses, or any benefit for ranking up.
- Dragon Age approval: a hidden rating reacting to choices and
  dialogue; non-romanced characters form their own relationships
  without the player. Taken: affinity as a judgment reacting to
  lived contact — but it is Calibos's own stated judgment, never a
  hidden formula. NOT taken: relationships between other people;
  this ledger tracks Calibos's anchors only (pairs among people
  grow with the square — out of scope here).
- Animal Crossing: small personal rewards (a nickname, a photo),
  never beyond friendship. Taken: depth tops out at intimate;
  there is no beyond-friendship state in this module.
- The failure mode, TV Tropes "More Friends, More Benefits":
  grinding everyone to max for bonuses. Guards in this module: the
  Dunbar caps (flagged, never enforced), affinity (not everyone
  levels at the same rate; some never do), the ick (blocks entirely),
  and — the load-bearing one — no mechanical benefit is attached to
  depth at all. Depth is a record, not a currency.
What games do NOT have, and the affinity term already adds: fast
friends, the zing, instant dislike, hate-to-love, and the ick (see
the affinity and ick sections above). Games start everyone at zero
and grind up; the affinity term is the human correction.

Seeding — admitting history the module did not witness (added
2026-11-28, Jay): a bond that predates the module must not start at
zero. ``seed_anchor`` seeds a fresh anchor at its true depth, with a
REQUIRED non-empty reason and provenance (e.g. "established before
the module, seeded by Calibos's judgment"). The seed is recorded as
a seed event {"tick", "depth", "reason", "provenance"}, visibly
distinct from earned level-ups: it is NEVER written into
``depth_history`` and never invents contact ticks — no fabricated
history. The seeded depth is a starting point: ordinary contact and
affinity move it afterward under the existing earned rules, with the
seed as a floor (depth is the deeper of the seed and the earned
level, while the ick is clear). A later affinity revision does not
erase admitted history — the affinity value itself records the
judgment — but the ick vetoes a seeded anchor to zero like any
other, and clearing the ick restores it: vetoed, not erased.
Seeding applies only to a fresh anchor (no contacts, no earned
depth, no prior seed); seeding over earned history raises rather
than rewriting it, and a seed cannot be re-seeded — a correction
needs a deliberate migration, like a display-name rename. A seed is
not a verdict: it admits a bond the module did not witness, and
everything after the seed is earned. Seeding records no milestones
— the bond's milestones begin when the ledger starts witnessing it.

The felt report — first person, no numbers (added 2026-11-28,
Jay): the living interface. ``felt_report`` renders the ledger as
first-person language with NO numbers anywhere in its output: no
depth levels, no affinity values, no contact counts, no ticks, no
thresholds, no layer numbers. Layer, depth, affinity, and the ick
translate into words only ("we talk often", "a friend", "I clicked
with them right away", the ick as honest first-person avoidance,
never a euphemism that hides it). The private note is never
printed; diary content never appears (the flag renders only as the
fact that an entry exists). Bluey asks "are we friends yet?"
without seeing the hidden metrics; the felt report is that view.
The raw numbers are machinery for engineering sessions only
(``mind social-anchors`` without ``--felt``). The no-numbers rule
is enforced by construction (no numeric value is ever formatted
into the text) and pinned by test: with digit-free fixture names,
the felt text contains no digit character at all, and none of the
anchor's numeric values appears in it. The only digits that could
ever appear are ones already inside a display name, which is the
person's name, not a measurement. Felt text prints display names
only, never person ids.

Gamification — commemorative only (added 2026-11-28, Jay): small
game elements, fun but with a serious feeling. Milestones are
recorded when they happen — first contact with a person, first
level-up, first anchor reaching friend, first reaching close, first
reaching intimate, first fast-friend level-up via affinity, first
ick set, first ick cleared — as a milestones record with tick and
plain description, surfaced in the felt report in first-person
language. COMMEMORATIVE ONLY: no mechanical benefit is attached
to depth or to any milestone (the round-1 guard stands: depth is a
record, not a currency). No streaks that punish absence — absence
moves the layer down and leaves depth untouched, and no milestone
is ever recorded for absence. Nothing turns people into a
collection to complete: no collect-them-all, no rewards for
breadth, no count of milestones as a score. The Dunbar caps and
the ick already guard against grinding, and they still do.
Milestones are write-only commemorations: no computation reads
them except rendering, so they cannot change a layer, a depth, or
an attribution verdict.

Fitness function (proved by tests/test_social_anchors.py):
1. Material from any of the four Kiki instances attributes to the
   single Kiki anchor.
2. Material from a genuinely different person still mismatches.
3. Same-display-name collisions are flagged ONLY when they are
   separate anchors (two different people sharing a name), never for
   instances of one anchor.
4. Malformed values raise instead of silently defaulting.
5. The full existing test suite still passes in the disposable copy.
6. Kind is optional, revisable, and "unspecified" is first-class: a
   new anchor is unspecified, kind changes at any time including
   back to unspecified, and an invalid kind raises.
7. Depth is earned levels, independent of layer and kind: a human
   can sit at familiar depth in an intimate layer while an NPC sits
   at intimate depth in a recognizable layer; a single first contact
   never levels anyone up at indifference (affinity 0).
8. Promotion path: level-ups happen through contact and are recorded
   as discrete events with the tick they happened on; the old depth
   is never silently overwritten, depth never decreases through
   contact (only an affinity revision can lower it, recorded), and
   the history round-trips through save and load and shows in the
   report.
9. Privacy invariant: the diary is a separate ledger. The module
   never reads or imports diary contents; an anchor carries at most
   a boolean ``has_diary_entry`` flag, set only through
   ``set_diary_flag`` (bool only, no text parameter exists); a stray
   diary-text key in the file is ignored on read and dropped on save.
10. Affinity bends the curve, per person, by Calibos's judgment
    only: fast friends level faster, the zing is an instant high
    affinity, instant dislike levels slow or never, hate can flip
    to love through revision (recorded); affinity defaults to 0,
    is never auto-assigned, and never changes through contact.
11. The ick is distinct from hate and indifference: a flag set only
    by Calibos with a reason recorded, never auto-assigned; while
    set, leveling is blocked (depth 0) and contact does not cure
    it; the flag is never auto-cleared; clearing restores the
    earned depth, recorded.
12. Seeding admits unwitnessed history without fabricating it: a
    seed sets depth and marks it seeded, with reason and provenance
    required; no contact ticks or depth_history entries are invented;
    seeding over earned history raises; contact after a seed moves
    depth from the seeded level under the earned rules; the report
    shows seeded anchors as seeded; malformed seed entries raise on
    read. (Proved by tests/test_social_anchors_round2.py.)
13. The felt report is first person with no numbers: the text
    contains no digit and none of the anchor's numeric values; the
    ick renders as honest avoidance; the private note and diary
    content never leak; ``mind social-anchors --felt`` prints the
    felt report only, and the numeric report is unchanged by
    default. (Proved by tests/test_social_anchors_round2.py.)
14. Milestones are commemorative only: they record correctly
    (firsts per anchor and firsts for the ledger), render in the
    felt report with no numbers, and confer no benefit — no
    computation reads them except rendering, and absence records
    nothing and punishes nothing. (Proved by
    tests/test_social_anchors_round2.py.)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .relationships import STALE_AFTER

# Trailing contact windows, in ticks. See the module docstring for why
# these values: 50 is the social-load window, 200 is 4x that, 1000 is
# the live dormancy scale.
RECENT_WINDOW = 50
MEDIUM_WINDOW = 200
LONG_WINDOW = 1000

# Dunbar layers, innermost out: (name, cumulative capacity). Capacities
# are cumulative because the layers are nested — the 15 close include
# the 5 intimate, the 50 friends include the 15, and so on. The exact
# 150 is disputed (CI roughly 100-231); these are structure, not magic.
LAYERS = (
    ("intimate", 5),
    ("close", 15),
    ("friend", 50),
    ("meaningful", 150),
    ("acquaintance", 500),
    ("recognizable", 1500),
)
LAYER_NAMES = tuple(name for name, _ in LAYERS)
_LAYER_CAPACITY = dict(LAYERS)

# Kind: what the person is, as far as Calibos labels it. Optional,
# revisable, never required; "unspecified" is first-class, not a
# defect. Nothing about kind is written in stone.
KIND_VALUES = ("human", "ai", "npc", "other", "unspecified")
KIND_UNSPECIFIED = "unspecified"

# Depth: how deep the bond ever got — LEVELS earned over time, in the
# shape of game relationship mechanics (Stardew hearts, Persona
# confidant ranks, Fire Emblem supports; the Bluey "are we friends
# yet?" test). A level is earned by cumulative contact, never assigned:
# there is no set-depth call. The scale is small, six levels, 0..5.
# Thresholds are cumulative distinct contact counts, roughly doubling
# after the first step — the XP-curve shape, each level costing more
# than the last. A single first contact never levels anyone up.
DEPTH_MIN = 0
DEPTH_MAX = 5
DEPTH_NAMES = ("stranger", "acquaintance", "familiar", "friend",
               "close", "intimate")
DEPTH_THRESHOLDS = (2, 5, 10, 20, 40)

# Affinity: Calibos's own lived judgment of a person, on an axis with
# energy on both ends and indifference (zero) as the true opposite
# pole — not hate at the bottom. Integer -5..+5: -5 hate, -3 dislike,
# 0 indifference, +3 fast friend, +5 love / the zing. Set by Calibos
# per person, revisable at any time, never auto-assigned by a formula
# and never derived from training data. It bends the leveling curve:
# each contact is worth (5 + affinity) / 5 effective contacts, so +5
# doubles the leveling rate and -5 stops it entirely (a disliked
# anchor may never reach friendship while the affinity holds); a sign
# flip (hate to love) is a revision, recorded like any depth move.
AFFINITY_MIN = -5
AFFINITY_MAX = 5
AFFINITY_INDIFFERENT = 0


def _validate_affinity(value, what: str = "affinity") -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} must be an integer, got {value!r}")
    if value < AFFINITY_MIN or value > AFFINITY_MAX:
        raise ValueError(
            f"{what} must be in {AFFINITY_MIN}..{AFFINITY_MAX}, "
            f"got {value}")
    return value


def effective_contacts(total_contacts: int, affinity: int = 0) -> float:
    """Effective contact count after the affinity bend. Pure function.

    Each real contact is worth (5 + affinity) / 5 effective contacts:
    indifference (0) leaves the count untouched, +5 doubles it, -5
    zeroes it. Returned as a float for display; the level itself is
    computed in integers (see ``earned_depth``) so no rounding ever
    tips a threshold.
    """
    total_contacts = _require_int(total_contacts, "total_contacts")
    if total_contacts < 0:
        raise ValueError(
            f"total_contacts must be >= 0, got {total_contacts}")
    affinity = _validate_affinity(affinity)
    return total_contacts * (5 + affinity) / 5


def earned_depth(total_contacts: int, affinity: int = 0,
                 has_ick: bool = False) -> int:
    """Depth level earned from a cumulative contact count and affinity.
    Pure function.

    ``total_contacts`` is the count of distinct contact ticks ever
    recorded with the person (never pruned); ``affinity`` is Calibos's
    own judgment, -5..+5, default 0 (indifference); ``has_ick`` is the
    ick flag, default False. Level is the number of thresholds the
    EFFECTIVE count has reached: 0 stranger below 2 effective
    contacts, 1 acquaintance at 2, 2 familiar at 5, 3 friend at 10,
    4 close at 20, 5 intimate at 40 — EXCEPT that while the ick flag
    is set the level is 0 however many contacts accumulate: the ick
    blocks leveling outright (not just slowly), and contact does not
    cure it. The comparison runs in integers (total * (5 + affinity)
    >= threshold * 5), so no float rounding ever tips a level. Raises
    ValueError on a negative or non-integer count, an affinity outside
    -5..+5, or a non-bool ick flag. Thresholds are tick-unit
    calibrations, not claims about real-world hours.
    """
    total_contacts = _require_int(total_contacts, "total_contacts")
    if total_contacts < 0:
        raise ValueError(
            f"total_contacts must be >= 0, got {total_contacts}")
    affinity = _validate_affinity(affinity)
    if not isinstance(has_ick, bool):
        raise ValueError(f"has_ick must be a bool, got {has_ick!r}")
    if has_ick:
        return 0
    rate_num = 5 + affinity  # 0..10; the numerator of the bend
    level = 0
    for threshold in DEPTH_THRESHOLDS:
        if total_contacts * rate_num >= threshold * 5:
            level += 1
        else:
            break
    return level

# Layer rules, innermost out: (layer, recent_min, medium_min, long_min).
# A person takes the first layer whose rule they satisfy. A rule of
# None means that window is not consulted for the layer.
_LAYER_RULES = (
    ("intimate", 5, None, None),
    ("close", 2, 8, None),
    ("friend", 1, 4, None),
    ("meaningful", None, 1, 2),
    ("acquaintance", None, None, 1),
    ("recognizable", None, None, None),
)


def _require_int(value, what: str) -> int:
    # bool is an int subclass; a True/False tick is malformed, not 1/0.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} must be an integer tick, got {value!r}")
    return value


def _require_tick(value, what: str, tick: int | None = None) -> int:
    value = _require_int(value, what)
    if value < 0:
        raise ValueError(f"{what} must be >= 0, got {value}")
    if tick is not None and value > tick:
        raise ValueError(
            f"{what} ({value}) is in the future of tick {tick}")
    return value


def _require_name(value, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must be a non-empty string, got {value!r}")
    return value


def _count_in_window(contacts, tick: int, window: int) -> int:
    # Window convention (tick - W, tick], same as the social-load term:
    # a contact exactly W ticks back is outside, one tick newer is in.
    return sum(1 for c in contacts if tick - window < c <= tick)


def layer_for(contacts, tick: int) -> str:
    """Dunbar layer for a contact history at a tick. Pure function.

    ``contacts`` is an iterable of contact ticks; ``tick`` is the
    current tick. Raises ValueError on a non-integer, negative, or
    future contact tick. The layer is a function of contact frequency
    and recency only — it migrates as the history ages out of the
    windows. See the module docstring for the thresholds and why.
    """
    tick = _require_int(tick, "tick")
    if tick < 0:
        raise ValueError(f"tick must be >= 0, got {tick}")
    contacts = [_require_tick(c, "contact tick", tick) for c in contacts]
    recent = _count_in_window(contacts, tick, RECENT_WINDOW)
    medium = _count_in_window(contacts, tick, MEDIUM_WINDOW)
    long = _count_in_window(contacts, tick, LONG_WINDOW)
    for name, recent_min, medium_min, long_min in _LAYER_RULES:
        if name == "recognizable":
            return name
        if ((recent_min is not None and recent >= recent_min)
                or (medium_min is not None and medium >= medium_min)
                or (long_min is not None and long >= long_min)):
            return name
    return "recognizable"  # Unreachable: the last rule always matches.


def check_attribution(current_person_id, provenance_person_id) -> str:
    """Attribution verdict for material about to be used in a send.

    Returns "match" when the material's provenance person is the
    person currently being addressed, "mismatch" when they differ, and
    "unknown" when either side is missing or empty (an honest
    undefined, never a guessed attribution). Pure function of the two
    person ids: callers that only know an instance key must resolve it
    first (``SocialAnchorsTracker.resolve_id``). The function only
    reports; it never blocks and never rewrites anything.
    """
    if not current_person_id or not provenance_person_id:
        return "unknown"
    if not isinstance(current_person_id, str):
        raise ValueError(
            f"current person id must be a string, got {current_person_id!r}")
    if not isinstance(provenance_person_id, str):
        raise ValueError(
            f"provenance person id must be a string, got "
            f"{provenance_person_id!r}")
    return ("match" if current_person_id == provenance_person_id
            else "mismatch")


def _validate_depth(value, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} must be an integer, got {value!r}")
    if value < DEPTH_MIN or value > DEPTH_MAX:
        raise ValueError(
            f"{what} must be in {DEPTH_MIN}..{DEPTH_MAX}, got {value}")
    return value


# Milestones: commemorative-only firsts, recorded when they happen.
# Per-anchor firsts (at most one per person): first contact, first
# level-up, first fast-friend level-up via affinity, first ick set,
# first ick cleared. Ledger firsts (at most one ever, for the first
# anchor to reach the level): first anchor to reach friend, close,
# intimate. A milestone is {"tick", "kind", "person_id", "text"}:
# the tick it happened on, the kind, the anchor it belongs to, and a
# plain description (display name, no numbers). Milestones confer no
# benefit and are read by rendering only — never by any computation.
MILESTONE_FIRST_CONTACT = "first-contact"
MILESTONE_FIRST_LEVEL_UP = "first-level-up"
MILESTONE_FIRST_FRIEND = "first-friend"
MILESTONE_FIRST_CLOSE = "first-close"
MILESTONE_FIRST_INTIMATE = "first-intimate"
MILESTONE_FIRST_FAST_FRIEND = "first-fast-friend-level-up"
MILESTONE_FIRST_ICK_SET = "first-ick-set"
MILESTONE_FIRST_ICK_CLEARED = "first-ick-cleared"
MILESTONE_KINDS = (
    MILESTONE_FIRST_CONTACT,
    MILESTONE_FIRST_LEVEL_UP,
    MILESTONE_FIRST_FRIEND,
    MILESTONE_FIRST_CLOSE,
    MILESTONE_FIRST_INTIMATE,
    MILESTONE_FIRST_FAST_FRIEND,
    MILESTONE_FIRST_ICK_SET,
    MILESTONE_FIRST_ICK_CLEARED,
)
# Ledger-first kinds: at most one entry ever, for the first anchor.
_MILESTONE_LEDGER_FIRSTS = (
    MILESTONE_FIRST_FRIEND,
    MILESTONE_FIRST_CLOSE,
    MILESTONE_FIRST_INTIMATE,
)

# Plain stored description per milestone kind (display name, no
# numbers). The felt report renders these in first person; the
# stored text stays plain so the record and the rendering cannot
# drift apart silently.
_MILESTONE_TEXTS = {
    MILESTONE_FIRST_CONTACT: "First contact with {name}.",
    MILESTONE_FIRST_LEVEL_UP: "First level-up for {name}.",
    MILESTONE_FIRST_FRIEND: "First anchor to reach friend: {name}.",
    MILESTONE_FIRST_CLOSE: "First anchor to reach close: {name}.",
    MILESTONE_FIRST_INTIMATE: "First anchor to reach intimate: {name}.",
    MILESTONE_FIRST_FAST_FRIEND: "First fast-friend level-up for {name}.",
    MILESTONE_FIRST_ICK_SET: "First ick set for {name}.",
    MILESTONE_FIRST_ICK_CLEARED: "First ick cleared for {name}.",
}


def _validate_seed(person_id: str, seed, tick: int | None = None):
    """Validate one seed record, fail-loud. Returns a normalized copy
    or None.

    A seed is {"tick", "depth", "reason", "provenance"}: the tick it
    was recorded on, the depth admitted, a required non-empty reason,
    and a required non-empty provenance (e.g. "established before the
    module, seeded by Calibos's judgment"). A missing seed reads back
    as None. Unknown extra keys are ignored and dropped on save.
    """
    if seed is None:
        return None
    if not isinstance(seed, dict):
        raise ValueError(
            f"seed for {person_id!r} must be a dict, got {seed!r}")
    seed_tick = _require_tick(
        seed.get("tick"), f"seed.tick for {person_id!r}", tick)
    seed_depth = _validate_depth(
        seed.get("depth"), f"seed.depth for {person_id!r}")
    reason = seed.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError(
            f"seed.reason for {person_id!r} must be a non-empty "
            f"string, got {reason!r}")
    provenance = seed.get("provenance")
    if not isinstance(provenance, str) or not provenance.strip():
        raise ValueError(
            f"seed.provenance for {person_id!r} must be a non-empty "
            f"string, got {provenance!r}")
    return {"tick": seed_tick, "depth": seed_depth, "reason": reason,
            "provenance": provenance}


def _validate_milestones(milestones, anchor_ids, tick: int | None = None):
    """Validate the ledger-wide milestone list, fail-loud.

    Each entry is {"tick", "kind", "person_id", "text"}: a tick in
    0..tick when one is known, a kind from MILESTONE_KINDS, a
    registered person id, and a non-empty plain description. Entries
    must arrive in non-decreasing tick order (live milestones are
    recorded in tick order). Per-anchor kinds appear at most once per
    person; ledger-first kinds (first-friend, first-close,
    first-intimate) appear at most once ever. A non-list reads back
    as [] only at file-load time (the constructor's leniency); this
    function itself requires a list. Returns normalized copies in
    list order.
    """
    if not isinstance(milestones, list):
        raise ValueError(
            f"milestones must be a list, got {milestones!r}")
    normalized = []
    seen_per_anchor = set()
    seen_ledger = set()
    prev_tick = None
    for i, entry in enumerate(milestones):
        if not isinstance(entry, dict):
            raise ValueError(
                f"milestones[{i}] must be a dict, got {entry!r}")
        entry_tick = _require_tick(
            entry.get("tick"), f"milestones[{i}].tick", tick)
        if prev_tick is not None and entry_tick < prev_tick:
            raise ValueError(
                f"milestones ticks must not run backwards, got "
                f"{entry_tick} after {prev_tick}")
        prev_tick = entry_tick
        kind = entry.get("kind")
        if kind not in MILESTONE_KINDS:
            raise ValueError(
                f"milestones[{i}].kind must be one of "
                f"{list(MILESTONE_KINDS)}, got {kind!r}")
        person_id = entry.get("person_id")
        if not isinstance(person_id, str) or not person_id:
            raise ValueError(
                f"milestones[{i}].person_id must be a non-empty "
                f"string, got {person_id!r}")
        if person_id not in anchor_ids:
            raise ValueError(
                f"milestones[{i}].person_id {person_id!r} is not a "
                f"registered anchor")
        if kind in _MILESTONE_LEDGER_FIRSTS:
            if kind in seen_ledger:
                raise ValueError(
                    f"milestones has more than one {kind!r} entry; "
                    f"a ledger-first happens once")
            seen_ledger.add(kind)
        else:
            key = (kind, person_id)
            if key in seen_per_anchor:
                raise ValueError(
                    f"milestones has more than one {kind!r} entry "
                    f"for {person_id!r}; a per-anchor first happens "
                    f"once")
            seen_per_anchor.add(key)
        text = entry.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"milestones[{i}].text must be a non-empty string, "
                f"got {text!r}")
        normalized.append({"tick": entry_tick, "kind": kind,
                           "person_id": person_id, "text": text})
    return normalized


def _validate_anchor(person_id: str, entry, tick: int | None = None) -> dict:
    """Validate one anchor record, fail-loud. Returns a normalized copy.

    ``tick`` is the current tick when one is known: contact ticks, the
    last-contact stamp, and depth-history ticks must then lie in
    0..tick. Without a tick, only shape is checked. Normalization: a
    missing ``note`` reads back as ""; a missing ``kind`` reads back
    as "unspecified" (first-class, not a defect); a missing
    ``affinity`` reads back as 0 (indifference); a missing
    ``has_ick`` reads back as False; a missing ``total_contacts``
    reads back as the number of listed contacts; a missing ``depth``
    reads back as the level for the anchor — 0 while the ick is set,
    otherwise the deeper of the seed depth (0 when unseeded) and the
    level earned from ``total_contacts`` and ``affinity`` (never a
    hand-set value: depth must equal that level, and a stored depth
    that disagrees raises); a missing ``depth_history`` reads back
    as [] when depth equals the seed depth and raises when depth is
    above it (a level with no move record is a rewrite, not a
    history); a missing ``seed`` reads back as None (unseeded); a
    missing ``ick_history`` reads back as [] when the ick is clear
    and raises when it is set (a judgment with no recorded reason is
    a rewrite, not a record); a missing ``has_diary_entry`` reads
    back as False (no diary entry known); contacts are returned
    sorted; instances are returned sorted and deduplicated; depth
    history is returned in list order, and must chain from the seed
    depth (0 when unseeded) to depth with ticks never running
    backwards, and no move recorded before the seed tick. Unknown
    extra keys are ignored (forward-compatible, like the familiarity
    tracker's stale ``noted`` key) — including any stray diary-text
    key, which is dropped here and on save, so diary contents can
    never be persisted through this module.
    """
    if not isinstance(entry, dict):
        raise ValueError(
            f"anchor {person_id!r} must be a dict, got {entry!r}")
    display_name = _require_name(
        entry.get("display_name"), f"display_name for {person_id!r}")
    instances = entry.get("instances")
    if not isinstance(instances, list) or not instances:
        raise ValueError(
            f"instances for {person_id!r} must be a non-empty list, "
            f"got {instances!r}")
    instances = sorted({_require_name(
        inst, f"instance key for {person_id!r}") for inst in instances})
    kind = entry.get("kind", KIND_UNSPECIFIED)
    if kind not in KIND_VALUES:
        raise ValueError(
            f"kind for {person_id!r} must be one of "
            f"{list(KIND_VALUES)}, got {kind!r}")
    affinity = _validate_affinity(
        entry.get("affinity", AFFINITY_INDIFFERENT),
        f"affinity for {person_id!r}")
    has_ick = entry.get("has_ick", False)
    if not isinstance(has_ick, bool):
        raise ValueError(
            f"has_ick for {person_id!r} must be a bool, got {has_ick!r}")
    contacts = entry.get("contacts", [])
    if not isinstance(contacts, list):
        raise ValueError(
            f"contacts for {person_id!r} must be a list, got {contacts!r}")
    contacts = [_require_tick(c, f"contact tick for {person_id!r}", tick)
                for c in contacts]
    last = entry.get("last_contact_tick")
    if last is not None:
        last = _require_tick(
            last, f"last_contact_tick for {person_id!r}", tick)
    if contacts:
        if last is None:
            raise ValueError(
                f"anchor {person_id!r} has contacts but no "
                f"last_contact_tick")
        if last != max(contacts):
            raise ValueError(
                f"anchor {person_id!r} last_contact_tick ({last}) does "
                f"not match its latest contact ({max(contacts)})")
    total = entry.get("total_contacts", len(contacts))
    if isinstance(total, bool) or not isinstance(total, int):
        raise ValueError(
            f"total_contacts for {person_id!r} must be an integer, "
            f"got {total!r}")
    if total < 0:
        raise ValueError(
            f"total_contacts for {person_id!r} must be >= 0, got {total}")
    if total < len(contacts):
        raise ValueError(
            f"total_contacts for {person_id!r} ({total}) is fewer than "
            f"its listed contacts ({len(contacts)})")
    # A seed admits history the module did not witness: it is a
    # starting depth, not earned moves. The depth invariant with a
    # seed is: 0 while the ick is set (the ick vetoes a seeded anchor
    # like any other), otherwise the deeper of the seed depth and the
    # level earned from contacts and affinity. A stored depth that
    # disagrees is a rewrite, not a history, and raises. A stored
    # depth ABOVE that level contradicts the record just as surely
    # as one below it.
    seed = _validate_seed(person_id, entry.get("seed", None), tick)
    seed_depth = seed["depth"] if seed is not None else DEPTH_MIN
    if has_ick:
        expected = DEPTH_MIN
    else:
        expected = max(seed_depth,
                       earned_depth(total, affinity, False))
    if "depth" in entry:
        depth = _validate_depth(
            entry["depth"], f"depth for {person_id!r}")
        if depth != expected:
            raise ValueError(
                f"depth for {person_id!r} ({depth}) does not match the "
                f"level for {total} contacts with seed {seed_depth} "
                f"({expected})")
    else:
        depth = expected
    # Depth history is the move record: it must chain from the seed
    # depth (0 when unseeded) to the stored depth, in non-decreasing
    # tick order, with every entry moving at least one level, and no
    # move recorded before the seed tick. A single entry may span
    # several levels (an affinity revision can flip hate to love in
    # one move); contact level-ups always span exactly one. A depth
    # above the seed with no history, a broken chain, a no-op entry,
    # or a tick running backwards all raise.
    history = entry.get("depth_history", None)
    if history is None:
        if depth != seed_depth:
            raise ValueError(
                f"anchor {person_id!r} has depth {depth} but no "
                f"depth_history; a level without its move record "
                f"is a rewrite, not a history")
        normalized_history = []
    else:
        if not isinstance(history, list):
            raise ValueError(
                f"depth_history for {person_id!r} must be a list, "
                f"got {history!r}")
        normalized_history = []
        for i, change in enumerate(history):
            if not isinstance(change, dict):
                raise ValueError(
                    f"depth_history[{i}] for {person_id!r} must be a "
                    f"dict, got {change!r}")
            change_tick = _require_tick(
                change.get("tick"),
                f"depth_history[{i}].tick for {person_id!r}", tick)
            from_depth = _validate_depth(
                change.get("from"),
                f"depth_history[{i}].from for {person_id!r}")
            to_depth = _validate_depth(
                change.get("to"),
                f"depth_history[{i}].to for {person_id!r}")
            normalized_history.append(
                {"tick": change_tick, "from": from_depth, "to": to_depth})
        expected_from = seed_depth
        prev_tick = None
        for change in normalized_history:
            if seed is not None and change["tick"] < seed["tick"]:
                raise ValueError(
                    f"anchor {person_id!r}: depth_history entry "
                    f"{change!r} is recorded before the seed tick "
                    f"{seed['tick']}")
            if change["from"] != expected_from:
                raise ValueError(
                    f"anchor {person_id!r}: depth_history must chain "
                    f"from {seed_depth} to depth, got {change!r} "
                    f"after level {expected_from}")
            if change["to"] == change["from"]:
                raise ValueError(
                    f"anchor {person_id!r}: depth_history entry moves "
                    f"nowhere, got {change!r}")
            if prev_tick is not None and change["tick"] < prev_tick:
                raise ValueError(
                    f"anchor {person_id!r}: depth_history ticks must "
                    f"not run backwards, got {change['tick']} after "
                    f"{prev_tick}")
            prev_tick = change["tick"]
            expected_from = change["to"]
        if expected_from != depth:
            raise ValueError(
                f"anchor {person_id!r}: depth_history ends at level "
                f"{expected_from} but depth is {depth}")
    # The ick history is the reason record: it must chain from
    # un-icked (False) with non-decreasing ticks, each entry carrying
    # a non-empty reason, and end exactly at the stored flag. A flag
    # set with no history is a judgment with no reason recorded, and
    # raises.
    ick_history = entry.get("ick_history", None)
    if ick_history is None:
        if has_ick:
            raise ValueError(
                f"anchor {person_id!r} has the ick set but no "
                f"ick_history; a judgment with no recorded reason "
                f"is a rewrite, not a record")
        normalized_ick_history = []
    else:
        if not isinstance(ick_history, list):
            raise ValueError(
                f"ick_history for {person_id!r} must be a list, "
                f"got {ick_history!r}")
        normalized_ick_history = []
        for i, change in enumerate(ick_history):
            if not isinstance(change, dict):
                raise ValueError(
                    f"ick_history[{i}] for {person_id!r} must be a "
                    f"dict, got {change!r}")
            change_tick = _require_tick(
                change.get("tick"),
                f"ick_history[{i}].tick for {person_id!r}", tick)
            from_ick = change.get("from")
            to_ick = change.get("to")
            if not isinstance(from_ick, bool):
                raise ValueError(
                    f"ick_history[{i}].from for {person_id!r} must be "
                    f"a bool, got {from_ick!r}")
            if not isinstance(to_ick, bool):
                raise ValueError(
                    f"ick_history[{i}].to for {person_id!r} must be "
                    f"a bool, got {to_ick!r}")
            if from_ick == to_ick:
                raise ValueError(
                    f"ick_history[{i}] for {person_id!r} changes "
                    f"nothing, got {change!r}")
            reason = change.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError(
                    f"ick_history[{i}].reason for {person_id!r} must "
                    f"be a non-empty string, got {reason!r}")
            normalized_ick_history.append(
                {"tick": change_tick, "from": from_ick, "to": to_ick,
                 "reason": reason})
        expected_from = False
        prev_tick = None
        for change in normalized_ick_history:
            if change["from"] != expected_from:
                raise ValueError(
                    f"anchor {person_id!r}: ick_history must chain "
                    f"from False, got {change!r} after "
                    f"{expected_from!r}")
            if prev_tick is not None and change["tick"] < prev_tick:
                raise ValueError(
                    f"anchor {person_id!r}: ick_history ticks must "
                    f"not run backwards, got {change['tick']} after "
                    f"{prev_tick}")
            prev_tick = change["tick"]
            expected_from = change["to"]
        if expected_from != has_ick:
            raise ValueError(
                f"anchor {person_id!r}: ick_history ends at "
                f"{expected_from!r} but has_ick is {has_ick!r}")
    note = entry.get("note", "")
    if not isinstance(note, str):
        raise ValueError(f"note for {person_id!r} must be a string, "
                         f"got {note!r}")
    flag = entry.get("has_diary_entry", False)
    if not isinstance(flag, bool):
        raise ValueError(
            f"has_diary_entry for {person_id!r} must be a bool, "
            f"got {flag!r}")
    return {"display_name": display_name, "instances": instances,
            "kind": kind, "depth": depth,
            "depth_history": normalized_history,
            "seed": seed,
            "has_diary_entry": flag,
            "contacts": sorted(contacts), "total_contacts": total,
            "last_contact_tick": last,
            "affinity": affinity,
            "has_ick": has_ick,
            "ick_history": normalized_ick_history,
            "note": note}


class SocialAnchorsTracker:
    """Per-person ledger: identity, instance keys, kind, depth, contact
    history, note, seed, milestones.

    ``data`` is ``{"anchors": {person_id: {"display_name": str,
    "instances": [str, ...], "kind": str, "depth": int,
    "depth_history": [{"tick": int, "from": int, "to": int}, ...],
    "seed": {"tick": int, "depth": int, "reason": str,
             "provenance": str} | None,
    "has_diary_entry": bool,
    "contacts": [tick, ...], "total_contacts": int,
    "last_contact_tick": int | None, "affinity": int,
    "has_ick": bool,
    "ick_history": [{"tick": int, "from": bool, "to": bool,
                     "reason": str}, ...],
    "note": str}},
    "milestones": [{"tick": int, "kind": str, "person_id": str,
                    "text": str}, ...]}``. One anchor per person; an
    anchor may carry several instance keys underneath it (the four
    Kikis are one anchor with four instance keys). Kind is optional
    and revisable, "unspecified" by default; depth is a separate axis
    from layer and kind — LEVELS earned from the cumulative contact
    count (``total_contacts``, never pruned), bent by ``affinity``
    and never hand-set, except by a seed: a new contact that crosses
    a threshold levels the anchor up, and the level-up is recorded
    in ``depth_history`` with the tick it happened on. ``seed`` is
    the one sanctioned hand-set: an admission of a bond that
    predates the module, recorded once with reason and provenance,
    never written into ``depth_history``, and a floor for the earned
    level (depth is the deeper of the seed and the earned level
    while the ick is clear). ``affinity`` is Calibos's own lived
    judgment, -5..+5, default 0 (indifference), which bends the
    leveling curve (each contact is worth (5 + affinity) / 5
    effective contacts); it is set only through ``set_affinity`` and
    never changes through contact. ``has_ick`` is the ick flag —
    revulsion, distinct from hate (passion) and indifference (zero):
    while set, the earned depth is 0 however many contacts
    accumulate, and contact never clears it; it is set and cleared
    only through ``set_ick``, each change with a non-empty reason
    recorded in ``ick_history``. ``has_diary_entry`` is at most a
    flag that a diary entry exists for that person — never what it
    says; the module never reads or imports diary contents (privacy
    invariant, see the module docstring), and the flag is set only
    through ``set_diary_flag``. ``milestones`` are commemorative-only
    firsts (first contact, first level-up, first anchor to reach
    friend/close/intimate, first fast-friend level-up, first ick
    set/cleared), recorded when they happen and read by rendering
    only — never by any computation. The constructor only reads the
    sidecar; anchors move exclusively via ``record_contact()`` /
    ``set_note()`` / ``set_kind()`` / ``set_affinity()`` /
    ``set_ick()`` / ``set_diary_flag()`` / ``seed_anchor()`` +
    ``save()``. File-level malformation loads as an empty ledger
    (see the module docstring); record-level malformation raises on
    read.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict = {"anchors": {}, "milestones": []}
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    anchors = loaded.get("anchors")
                    self.data["anchors"] = (
                        anchors if isinstance(anchors, dict) else {})
                    milestones = loaded.get("milestones")
                    self.data["milestones"] = (
                        milestones if isinstance(milestones, list) else [])
            except (ValueError, OSError):
                pass

    def anchor(self, person_id: str) -> dict | None:
        """The validated anchor for a person id, or None if unregistered.

        Returns a copy (contacts and instances lists included), so
        callers cannot mutate ledger state through it. An explicitly
        unknown person is None — never a guessed default anchor.
        Raises ValueError when the stored record for that person is
        malformed.
        """
        entry = self.data["anchors"].get(person_id)
        if entry is None:
            return None
        return _validate_anchor(person_id, entry)

    def milestones(self) -> list[dict]:
        """Validated milestone records, in tick order.

        Returns copies, so callers cannot mutate ledger state through
        them. Raises ValueError when the stored list is malformed
        (bad kind, duplicate first, tick running backwards, unknown
        person). No tick bound is applied here — report functions
        validate against the current tick.
        """
        return _validate_milestones(
            self.data.get("milestones", []),
            set(self.data["anchors"]))

    def _record_milestone(self, kind: str, person_id: str,
                          display_name: str, tick: int) -> bool:
        """Append a milestone if it is a first, else no-op.

        Per-anchor kinds record at most once per person; ledger-first
        kinds record at most once ever. The list is kept sorted by
        tick (a milestone recorded at an earlier tick than an existing
        one is inserted in order, never appended out of order — the
        ledger is wide and two anchors' histories can interleave).
        The stored text is a plain description, display name and no
        numbers; the felt report renders it in first person. Returns
        True iff a milestone was recorded.
        """
        entries = self.milestones()
        if kind in _MILESTONE_LEDGER_FIRSTS:
            if any(e["kind"] == kind for e in entries):
                return False
        elif any(e["kind"] == kind and e["person_id"] == person_id
                 for e in entries):
            return False
        entry = {"tick": tick, "kind": kind, "person_id": person_id,
                 "text": _MILESTONE_TEXTS[kind].format(
                     name=display_name)}
        at = len(entries)
        while at > 0 and entries[at - 1]["tick"] > tick:
            at -= 1
        entries.insert(at, entry)
        self.data["milestones"] = entries
        return True

    def _note_level_up_milestones(self, person_id: str,
                                  display_name: str, old_depth: int,
                                  new_depth: int, tick: int,
                                  affinity: int) -> None:
        """First level-up and first fast-friend level-up, per anchor.

        Called on an upward depth move through contact or affinity
        revision — never on a restore, never on a seed. A first
        level-up is the anchor's first earned move out of stranger;
        a fast-friend level-up is any level-up while affinity is
        positive, the bend doing visible work.
        """
        if old_depth == 0 and new_depth >= 1:
            self._record_milestone(
                MILESTONE_FIRST_LEVEL_UP, person_id, display_name, tick)
        if new_depth > old_depth and affinity > 0:
            self._record_milestone(
                MILESTONE_FIRST_FAST_FRIEND, person_id, display_name,
                tick)

    def _note_depth_crossings(self, person_id: str, display_name: str,
                              old_depth: int, new_depth: int,
                              tick: int) -> None:
        """Ledger-firsts for reaching friend / close / intimate.

        Called on any upward depth move (contact level-up, affinity
        revision up, ick-clear restore) — never on a seed. The first
        anchor to cross each threshold is recorded once, ever.
        """
        for level, kind in ((3, MILESTONE_FIRST_FRIEND),
                            (4, MILESTONE_FIRST_CLOSE),
                            (5, MILESTONE_FIRST_INTIMATE)):
            if old_depth < level <= new_depth:
                self._record_milestone(
                    kind, person_id, display_name, tick)

    def seed_anchor(self, person_id: str, depth: int, reason: str,
                    provenance: str, tick: int,
                    display_name: str | None = None,
                    instance: str | None = None) -> bool:
        """Seed a fresh anchor at its true depth, admitting history
        the module did not witness.

        A seed is {"tick", "depth", "reason", "provenance"}: the tick
        it was recorded on, the depth admitted, a REQUIRED non-empty
        reason, and a REQUIRED non-empty provenance (e.g.
        "established before the module, seeded by Calibos's
        judgment"). The seed is recorded as a seed event, visibly
        distinct from earned level-ups: it is NEVER written into
        ``depth_history`` and never invents contact ticks — no
        fabricated history. The seeded depth is a starting point:
        ordinary contact and affinity move it afterward under the
        existing earned rules, with the seed as a floor (depth is the
        deeper of the seed and the earned level while the ick is
        clear). A later affinity revision does not erase admitted
        history — the affinity value itself records the judgment —
        but the ick vetoes a seeded anchor to zero like any other,
        and clearing the ick restores it. Seeding applies only to a
        fresh anchor (no recorded contacts, no earned depth, no prior
        seed); seeding over earned history raises rather than
        rewriting it, and a seed cannot be re-seeded — a correction
        needs a deliberate migration, like a display-name rename.
        Seeding records no milestones: the bond's milestones begin
        when the ledger starts witnessing it. A new person id
        requires display_name and instance (identity cannot be
        invented); an existing id must be re-registered under the
        same display name, and an instance key not yet carried is
        appended. Returns True (a seed always changes the ledger).
        """
        depth = _validate_depth(depth, "seed depth")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(
                f"seed reason must be a non-empty string, got {reason!r}")
        if not isinstance(provenance, str) or not provenance.strip():
            raise ValueError(
                f"seed provenance must be a non-empty string, "
                f"got {provenance!r}")
        tick = _require_tick(tick, "seed tick")
        person_id = _require_name(person_id, "person id")
        anchors = self.data["anchors"]
        entry = anchors.get(person_id)
        seed = {"tick": tick, "depth": depth, "reason": reason,
                "provenance": provenance}
        if entry is None:
            if display_name is None or instance is None:
                raise ValueError(
                    f"new person {person_id!r} needs a display_name and "
                    f"an instance key; identity cannot be invented")
            display_name = _require_name(display_name, "display_name")
            instance = _require_name(instance, "instance")
            anchors[person_id] = {
                "display_name": display_name, "instances": [instance],
                "kind": KIND_UNSPECIFIED, "depth": depth,
                "depth_history": [], "seed": seed,
                "has_diary_entry": False,
                "contacts": [], "total_contacts": 0,
                "last_contact_tick": None,
                "affinity": AFFINITY_INDIFFERENT,
                "has_ick": False, "ick_history": [], "note": ""}
            return True
        stored = _validate_anchor(person_id, entry)
        if display_name is not None and display_name != stored["display_name"]:
            raise ValueError(
                f"person {person_id!r} is registered as "
                f"display_name={stored['display_name']!r}, not "
                f"{display_name!r}; identity is stable, renames need a "
                f"deliberate migration")
        if stored["seed"] is not None:
            raise ValueError(
                f"person {person_id!r} is already seeded; a seed "
                f"cannot be re-seeded — a correction needs a "
                f"deliberate migration")
        if stored["total_contacts"] != 0 or stored["depth_history"]:
            raise ValueError(
                f"cannot seed {person_id!r}: seeding applies only to "
                f"a fresh anchor with no recorded contacts and no "
                f"earned depth; this anchor has "
                f"{stored['total_contacts']} contacts and depth "
                f"{stored['depth']}")
        if stored["has_ick"]:
            raise ValueError(
                f"cannot seed {person_id!r} while the ick is set; "
                f"clear the ick first")
        stored["seed"] = seed
        stored["depth"] = depth
        if instance is not None:
            instance = _require_name(instance, "instance")
            if instance not in stored["instances"]:
                stored["instances"] = sorted(
                    stored["instances"] + [instance])
        self.data["anchors"][person_id] = stored
        return True

    def resolve_id(self, ref) -> str | None:
        """Resolve a person id or an instance key to a person id.

        A registered person id resolves to itself. An instance key
        resolves to the single anchor carrying it. An unregistered ref,
        or an instance key carried by several anchors (shared channel),
        resolves to None — ambiguous is unknown, never guessed. Raises
        ValueError when any anchor record inspected is malformed.
        """
        if not isinstance(ref, str) or not ref:
            return None
        if ref in self.data["anchors"]:
            return ref
        holders = []
        for person_id in sorted(self.data["anchors"]):
            entry = _validate_anchor(
                person_id, self.data["anchors"][person_id])
            if ref in entry["instances"]:
                holders.append(person_id)
        if len(holders) == 1:
            return holders[0]
        return None

    def record_contact(self, person_id: str, tick: int,
                       display_name: str | None = None,
                       instance: str | None = None) -> bool:
        """Stamp one contact with a person at a tick, via an instance.

        A new person id requires display_name and instance (identity
        cannot be invented). An existing id must be re-registered
        under the same display name; an instance key not yet carried
        is APPENDED to the person's list — a contact through a new
        substrate never mints a second anchor. Two different people
        may share a display name (that is the collision the report
        flags) and may share an instance key (a shared channel);
        neither is an error here. Contacts are kept sorted and
        deduplicated, pruned to the trailing long window at record
        time; last_contact_tick is kept separately and never pruned, so
        the gap stays honest after the history ages out. The
        cumulative count (``total_contacts``) is never pruned: it is
        what depth is earned from. A new distinct contact that
        crosses a depth threshold LEVELS THE ANCHOR UP, and the
        level-up is recorded in ``depth_history`` with the tick it
        happened on — a discrete event, never a silent edit. A
        duplicate tick earns nothing: no count, no level-up, no
        history. A single first contact never levels anyone up.
        Contacts are expected in tick order, as live contacts arrive;
        a backfilled contact that would level the anchor up at a tick
        before its last level-up raises ValueError before mutating
        anything (record backfilled contacts in tick order instead).
        Returns True iff the ledger changed, so the caller saves only
        then.
        """
        tick = _require_tick(tick, "contact tick")
        person_id = _require_name(person_id, "person id")
        anchors = self.data["anchors"]
        entry = anchors.get(person_id)
        if entry is None:
            if display_name is None or instance is None:
                raise ValueError(
                    f"new person {person_id!r} needs a display_name and "
                    f"an instance key; identity cannot be invented")
            display_name = _require_name(display_name, "display_name")
            instance = _require_name(instance, "instance")
            anchors[person_id] = {
                "display_name": display_name, "instances": [instance],
                "kind": KIND_UNSPECIFIED, "depth": DEPTH_MIN,
                "depth_history": [],
                "has_diary_entry": False,
                "contacts": [tick], "total_contacts": 1,
                "last_contact_tick": tick,
                "affinity": AFFINITY_INDIFFERENT,
                "has_ick": False, "ick_history": [], "note": ""}
            self._record_milestone(
                MILESTONE_FIRST_CONTACT, person_id, display_name, tick)
            return True
        stored = _validate_anchor(person_id, entry)
        if display_name is not None and display_name != stored["display_name"]:
            raise ValueError(
                f"person {person_id!r} is registered as "
                f"display_name={stored['display_name']!r}, not "
                f"{display_name!r}; identity is stable, renames need a "
                f"deliberate migration")
        # Fail-loud before mutating anything: a new contact that would
        # level the anchor up at a tick before its last level-up would
        # write a history that no longer chains in tick order (a
        # backfilled contact crossing a threshold out of order). Live
        # contacts arrive in tick order, so this never fires in live
        # use; backfilled contacts must be recorded in tick order.
        # A seed sets the same floor: no move may record before the
        # tick the bond was admitted on.
        is_new_contact = tick not in stored["contacts"]
        if is_new_contact:
            earned = earned_depth(stored["total_contacts"] + 1,
                                  stored["affinity"], stored["has_ick"])
            history = stored["depth_history"]
            floor_tick = (history[-1]["tick"] if history else None)
            if stored["seed"] is not None:
                seed_tick = stored["seed"]["tick"]
                floor_tick = (seed_tick if floor_tick is None
                              else max(floor_tick, seed_tick))
            if (earned > stored["depth"] and floor_tick is not None
                    and tick < floor_tick):
                raise ValueError(
                    f"cannot record contact at tick {tick} for "
                    f"{person_id!r}: it would level the anchor up "
                    f"before its last recorded move "
                    f"(tick {floor_tick}); record backfilled "
                    f"contacts in tick order")
        changed = False
        instances = stored["instances"]
        if instance is not None:
            instance = _require_name(instance, "instance")
            if instance not in instances:
                instances = sorted(instances + [instance])
                changed = True
        contacts = stored["contacts"]
        if is_new_contact:
            contacts.append(tick)
            contacts.sort()
            changed = True
        # Prune to the trailing long window at record time; the newest
        # contact is always kept (it is the recorded tick itself).
        pruned = [c for c in contacts if c >= tick - LONG_WINDOW]
        if len(pruned) != len(contacts):
            contacts = pruned
            changed = True
        last = stored["last_contact_tick"]
        if last is None or tick > last:
            last = tick
            changed = True
        total = stored["total_contacts"]
        history = stored["depth_history"]
        depth = stored["depth"]
        if is_new_contact:
            # The cumulative count grows, and the earned level may tip:
            # a level-up, recorded with the tick it happened on. The
            # loop crosses one level at a time, so the history always
            # chains 0 -> 1 -> 2 ... — a single contact can only ever
            # cross one threshold, but the loop keeps the invariant
            # even if a stored depth ever lagged the earned level.
            # With a seed the chain starts at the seed depth, not 0.
            total += 1
            earned = earned_depth(total, stored["affinity"],
                                  stored["has_ick"])
            while depth < earned:
                history = history + [
                    {"tick": tick, "from": depth, "to": depth + 1}]
                depth += 1
            if stored["total_contacts"] == 0:
                # The anchor's first contact ever (a seeded anchor
                # meeting the ledger for the first time, or a
                # hand-written record with no contacts yet).
                self._record_milestone(
                    MILESTONE_FIRST_CONTACT, person_id,
                    stored["display_name"], tick)
            if depth > stored["depth"]:
                self._note_level_up_milestones(
                    person_id, stored["display_name"], stored["depth"],
                    depth, tick, stored["affinity"])
                self._note_depth_crossings(
                    person_id, stored["display_name"], stored["depth"],
                    depth, tick)
        if changed:
            anchors[person_id] = {
                "display_name": stored["display_name"],
                "instances": instances,
                "kind": stored["kind"],
                "depth": depth,
                "depth_history": history,
                "seed": stored["seed"],
                "has_diary_entry": stored["has_diary_entry"],
                "contacts": contacts, "total_contacts": total,
                "last_contact_tick": last,
                "affinity": stored["affinity"],
                "has_ick": stored["has_ick"],
                "ick_history": stored["ick_history"],
                "note": stored["note"]}
        return changed

    def set_kind(self, person_id: str, kind: str) -> bool:
        """Set the kind label for a registered person.

        Kind is optional and revisable, never required: any of
        "human", "ai", "npc", "other", "unspecified", including back
        to "unspecified" — keeping the label ambiguous on purpose is
        legitimate. Kind never affects attribution, layer, or depth.
        Raises ValueError for an unregistered person or a kind outside
        the allowed values. Returns True iff the kind changed.
        """
        if kind not in KIND_VALUES:
            raise ValueError(
                f"kind must be one of {list(KIND_VALUES)}, got {kind!r}")
        entry = self.data["anchors"].get(person_id)
        if entry is None:
            raise ValueError(
                f"cannot set a kind for unregistered person {person_id!r}")
        stored = _validate_anchor(person_id, entry)
        if stored["kind"] == kind:
            return False
        stored["kind"] = kind
        self.data["anchors"][person_id] = stored
        return True

    def set_affinity(self, person_id: str, affinity: int,
                     tick: int) -> bool:
        """Set Calibos's affinity judgment for a registered person.

        Affinity is -5..+5 on an axis with energy on both ends and
        indifference (0) as the true opposite pole: -5 hate, -3
        dislike, 0 indifference, +3 fast friend, +5 love / the zing.
        It is Calibos's own lived judgment, set by him per person,
        revisable at any time — including a sign flip (hate to love)
        — never auto-assigned by a formula and never derived from
        training data. It bends the leveling curve: each contact is
        worth (5 + affinity) / 5 effective contacts. A revision that
        moves the depth records the move in ``depth_history`` with
        the revision tick, up or down; depth never moves down through
        contact, only through this deliberate revision. A revision
        that would record a move at a tick before the last recorded
        move raises before mutating anything (same backfill rule as
        ``record_contact``). Raises ValueError for an unregistered
        person, an affinity outside -5..+5, or a malformed tick.
        Returns True iff the affinity changed.
        """
        affinity = _validate_affinity(affinity, "affinity")
        tick = _require_tick(tick, "tick")
        entry = self.data["anchors"].get(person_id)
        if entry is None:
            raise ValueError(
                f"cannot set an affinity for unregistered person "
                f"{person_id!r}")
        stored = _validate_anchor(person_id, entry)
        if stored["affinity"] == affinity:
            return False
        old_depth = stored["depth"]
        new_depth = earned_depth(stored["total_contacts"], affinity,
                                 stored["has_ick"])
        if stored["seed"] is not None and not stored["has_ick"]:
            # The seed is a floor for the earned level: a revision
            # that lowers the earned level below the seed leaves the
            # depth at the seed — admitted history is not erased by a
            # later judgment (the affinity value itself records it).
            # Only the ick vetoes a seeded anchor to zero.
            new_depth = max(stored["seed"]["depth"], new_depth)
        if new_depth != old_depth:
            history = stored["depth_history"]
            floor_tick = (history[-1]["tick"] if history else None)
            if stored["seed"] is not None:
                seed_tick = stored["seed"]["tick"]
                floor_tick = (seed_tick if floor_tick is None
                              else max(floor_tick, seed_tick))
            if floor_tick is not None and tick < floor_tick:
                raise ValueError(
                    f"cannot set affinity at tick {tick} for "
                    f"{person_id!r}: it would move the depth before "
                    f"its last recorded move "
                    f"(tick {floor_tick})")
            stored["depth_history"] = history + [
                {"tick": tick, "from": old_depth, "to": new_depth}]
            stored["depth"] = new_depth
            self._note_level_up_milestones(
                person_id, stored["display_name"], old_depth,
                new_depth, tick, affinity)
            self._note_depth_crossings(
                person_id, stored["display_name"], old_depth,
                new_depth, tick)
        stored["affinity"] = affinity
        self.data["anchors"][person_id] = stored
        return True

    def set_ick(self, person_id: str, has_ick: bool, reason: str,
                tick: int) -> bool:
        """Set or clear the ick flag for a registered person.

        The ick is revulsion, disgust, grossness — a strong,
        avoidance-oriented emotion, distinct from hate (passion,
        flippable) and from indifference (zero). It is set only by
        Calibos's own judgment, never auto-assigned by any formula,
        time, or contact. While set, leveling is BLOCKED: the earned
        depth is 0 however many contacts accumulate, and contact
        does not cure it (more contact can confirm it, never lift
        it). Clearing it restores the depth the contacts and
        affinity would earn. The flag is revisable only by Calibos
        himself and only with a non-empty reason, recorded in
        ``ick_history`` as {"tick", "from", "to", "reason"} alongside
        the change; a same-value call is a no-op and records nothing.
        The reason is private, like the note: stored in the sidecar
        for Calibos's own record, never printed in any report. A
        change that would record a move at a tick before the last
        recorded move (depth or ick) raises before mutating anything
        (same backfill rule as ``record_contact``). Raises ValueError
        for an unregistered person, a non-bool flag, an empty or
        non-string reason, or a malformed tick. Returns True iff the
        flag changed.
        """
        if not isinstance(has_ick, bool):
            raise ValueError(f"has_ick must be a bool, got {has_ick!r}")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(
                f"ick reason must be a non-empty string, got {reason!r}")
        tick = _require_tick(tick, "tick")
        entry = self.data["anchors"].get(person_id)
        if entry is None:
            raise ValueError(
                f"cannot set an ick for unregistered person {person_id!r}")
        stored = _validate_anchor(person_id, entry)
        if stored["has_ick"] == has_ick:
            return False
        if stored["seed"] is not None and tick < stored["seed"]["tick"]:
            raise ValueError(
                f"cannot set ick at tick {tick} for {person_id!r}: "
                f"it would record before the seed tick "
                f"(tick {stored['seed']['tick']}); record in tick "
                f"order")
        old_depth = stored["depth"]
        new_depth = earned_depth(stored["total_contacts"],
                                 stored["affinity"], has_ick)
        if stored["seed"] is not None and not has_ick:
            # Clearing the ick restores the depth the contacts and
            # affinity would earn — or the seed, whichever is deeper.
            new_depth = max(stored["seed"]["depth"], new_depth)
        depth_history = stored["depth_history"]
        ick_history = stored["ick_history"]
        if new_depth != old_depth and depth_history \
                and tick < depth_history[-1]["tick"]:
            raise ValueError(
                f"cannot set ick at tick {tick} for {person_id!r}: "
                f"it would move the depth before its last recorded "
                f"move (tick {depth_history[-1]['tick']})")
        if ick_history and tick < ick_history[-1]["tick"]:
            raise ValueError(
                f"cannot set ick at tick {tick} for {person_id!r}: "
                f"it would record before its last ick change "
                f"(tick {ick_history[-1]['tick']})")
        if new_depth != old_depth:
            stored["depth_history"] = depth_history + [
                {"tick": tick, "from": old_depth, "to": new_depth}]
            stored["depth"] = new_depth
            if new_depth > old_depth:
                # A restore manifesting earned growth: the bond is
                # seen at a level it had not been seen at before.
                # The crossing floor is the seed depth, not zero: a
                # seeded anchor restoring to its seed has not
                # "reached" that level in the ledger — it was
                # admitted there.
                crossing_old = old_depth
                if stored["seed"] is not None:
                    crossing_old = max(
                        crossing_old, stored["seed"]["depth"])
                self._note_depth_crossings(
                    person_id, stored["display_name"], crossing_old,
                    new_depth, tick)
        stored["ick_history"] = ick_history + [
            {"tick": tick, "from": stored["has_ick"], "to": has_ick,
             "reason": reason}]
        stored["has_ick"] = has_ick
        if has_ick:
            self._record_milestone(
                MILESTONE_FIRST_ICK_SET, person_id,
                stored["display_name"], tick)
        else:
            self._record_milestone(
                MILESTONE_FIRST_ICK_CLEARED, person_id,
                stored["display_name"], tick)
        self.data["anchors"][person_id] = stored
        return True

    def set_diary_flag(self, person_id: str, has_entry: bool) -> bool:
        """Set the diary-existence flag for a registered person.

        The flag says only that a diary entry exists for this person —
        never what it says. The private diary is a second ledger and
        another source of truth; this module NEVER reads diary
        contents and NEVER imports them (privacy invariant, see the
        module docstring). The signature takes a boolean and nothing
        else, so diary content cannot pass through this interface even
        by accident: there is no parameter that could carry it.
        Raises ValueError for an unregistered person or a non-bool
        value (a string, an int, or None is not a flag). Returns True
        iff the flag changed.
        """
        if not isinstance(has_entry, bool):
            raise ValueError(
                f"has_diary_entry must be a bool, got {has_entry!r}")
        entry = self.data["anchors"].get(person_id)
        if entry is None:
            raise ValueError(
                f"cannot set a diary flag for unregistered person "
                f"{person_id!r}")
        stored = _validate_anchor(person_id, entry)
        if stored["has_diary_entry"] == has_entry:
            return False
        stored["has_diary_entry"] = has_entry
        self.data["anchors"][person_id] = stored
        return True

    def set_note(self, person_id: str, note: str) -> bool:
        """Set the private note for a registered person.

        The note is carried for the attribution check and is never
        printed in any report. Raises ValueError for an unregistered
        person or a non-string note. Returns True iff the note changed.
        """
        if not isinstance(note, str):
            raise ValueError(f"note must be a string, got {note!r}")
        entry = self.data["anchors"].get(person_id)
        if entry is None:
            raise ValueError(
                f"cannot set a note for unregistered person {person_id!r}")
        stored = _validate_anchor(person_id, entry)
        if stored["note"] == note:
            return False
        stored["note"] = note
        self.data["anchors"][person_id] = stored
        return True

    def collisions(self) -> list[dict]:
        """Same-display-name groups of SEPARATE anchors, to watch.

        Each entry is {"display_name", "kind", "person_ids"} with kind
        "same-name": two different people sharing a name (two Bens),
        listed so they are watched, never merged. Instances of ONE
        anchor never collide — the four Kikis are one anchor, so they
        produce no collision at all. Raises ValueError on any
        malformed anchor record.
        """
        by_name: dict[str, list[str]] = {}
        for person_id in sorted(self.data["anchors"]):
            entry = _validate_anchor(
                person_id, self.data["anchors"][person_id])
            by_name.setdefault(entry["display_name"], []).append(person_id)
        out = []
        for display_name in sorted(by_name):
            person_ids = sorted(by_name[display_name])
            if len(person_ids) < 2:
                continue
            out.append({"display_name": display_name, "kind": "same-name",
                        "person_ids": person_ids})
        return out

    def check(self, current_person_id, provenance_ref) -> dict:
        """Attribution check against the ledger.

        ``provenance_ref`` is a person id or an instance key: material
        from any instance of a person attributes to that person's
        anchor. Returns {"verdict": "match" | "mismatch" | "unknown",
        "current_id": person id | None, "provenance_id": person id |
        None, "current": anchor | None, "provenance": anchor | None}.
        The verdict is the pure ``check_attribution`` comparison of
        the two resolved person ids; the anchors let the caller show
        who each side is (display name + instances) and whether either
        side is even registered. A mismatch is flaggable by the caller
        before sending; this method only reports, it never blocks and
        never rewrites anything.
        """
        current_id = self.resolve_id(current_person_id)
        provenance_id = self.resolve_id(provenance_ref)
        return {
            "verdict": check_attribution(current_id, provenance_id),
            "current_id": current_id,
            "provenance_id": provenance_id,
            "current": (self.anchor(current_id)
                        if current_id is not None else None),
            "provenance": (self.anchor(provenance_id)
                           if provenance_id is not None else None),
        }

    def save(self) -> None:
        """Atomically persist the sidecar (temp file + os.replace + fsync).

        A crash mid-write leaves either the complete old body or the
        complete new body — never a truncated shell. The temp file
        lives in the same directory so the replace is an atomic
        rename. The body is deterministic: anchors sorted by person
        id, instances and contacts sorted, fixed form. Each anchor is
        validated (and normalized: missing kind reads as
        "unspecified", missing affinity as 0, missing has_ick as
        False, missing total_contacts as the listed-contact count,
        missing depth as the level for the anchor, missing history as
        [] when depth equals the seed depth, missing seed as None,
        missing ick_history as [] when the ick is clear, missing
        has_diary_entry as False) on the way out, so a hand-seeded
        record saves in the canonical shape instead of KeyErroring on
        a missing key. Milestones are validated on the way out too —
        a malformed milestone list raises rather than persisting
        corruption. Unknown extra keys — including any stray
        diary-text key — are dropped here, never persisted.
        """
        normalized = {
            person_id: _validate_anchor(person_id, anchor)
            for person_id, anchor in self.data["anchors"].items()
        }
        milestones = _validate_milestones(
            self.data.get("milestones", []), set(normalized))
        body = json.dumps(
            {"anchors": {
                person_id: {
                    "display_name": anchor["display_name"],
                    "instances": sorted(anchor["instances"]),
                    "kind": anchor["kind"],
                    "depth": anchor["depth"],
                    "depth_history": [
                        {"tick": change["tick"], "from": change["from"],
                         "to": change["to"]}
                        for change in sorted(
                            anchor["depth_history"],
                            key=lambda c: c["tick"])],
                    "seed": anchor["seed"],
                    "has_diary_entry": anchor["has_diary_entry"],
                    "contacts": sorted(anchor["contacts"]),
                    "total_contacts": anchor["total_contacts"],
                    "last_contact_tick": anchor["last_contact_tick"],
                    "affinity": anchor["affinity"],
                    "has_ick": anchor["has_ick"],
                    "ick_history": [
                        {"tick": change["tick"], "from": change["from"],
                         "to": change["to"], "reason": change["reason"]}
                        for change in anchor["ick_history"]],
                    "note": anchor["note"],
                }
                for person_id, anchor in sorted(normalized.items())
            },
             "milestones": milestones},
            ensure_ascii=False, indent=1, sort_keys=True)
        tmp = self.path.parent / (self.path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(body)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)


def social_anchors_report(tracker: SocialAnchorsTracker, tick: int) -> dict:
    """Per-person layer, gap, staleness, and collision report. Read-only.

    ``tick`` is the current tick; every anchor is validated against it
    before anything is returned, so a malformed ledger raises before
    any partial report. Returns {"tick", "stale_after", "n_anchors",
    "layers", "rows", "collisions", "milestones"} where "layers" maps
    each layer name to {"count", "capacity", "cumulative",
    "cumulative_capacity", "over_capacity"} (capacities are cumulative
    because the layers are nested), each row is {"person_id",
    "display_name", "instances", "kind", "depth", "depth_value",
    "depth_history", "seed", "seeded", "has_diary_entry", "layer",
    "last_contact_tick", "gap", "recent", "medium", "long",
    "total_contacts", "affinity", "effective_contacts", "has_ick",
    "stale"}
    with "gap" None for a never-contacted anchor (honest undefined,
    never a quiet zero, never flagged stale), "depth" the depth name
    ("stranger"/"acquaintance"/"familiar"/"friend"/"close"/
    "intimate"), "depth_value" the integer, and "depth_history" the
    recorded move path, "seed" the seed record or None, "seeded"
    whether the anchor was seeded (a bond admitted from before the
    module, not earned here), "total_contacts" the cumulative contact
    count, "affinity" Calibos's judgment (-5..+5, 0 indifference),
    "effective_contacts" the affinity-bent count the depth was
    earned from, "has_ick" the ick flag (while set, the depth is 0
    however many contacts), "has_diary_entry"
    the boolean flag that a diary entry exists for that person — never
    diary content, which exists nowhere in this module — and
    "collisions" is ``tracker.collisions()``. "milestones" is the
    validated milestone list (commemorative only; no computation
    reads it). Rows are sorted by person id, so identical ledgers
    yield identical reports. The private note is never included, and
    neither is any ick reason or seed reason.
    """
    tick = _require_int(tick, "tick")
    if tick < 0:
        raise ValueError(f"tick must be >= 0, got {tick}")
    rows = []
    counts = {name: 0 for name in LAYER_NAMES}
    for person_id in sorted(tracker.data["anchors"]):
        entry = _validate_anchor(
            person_id, tracker.data["anchors"][person_id], tick)
        contacts = entry["contacts"]
        layer = layer_for(contacts, tick)
        counts[layer] += 1
        last = entry["last_contact_tick"]
        gap = tick - last if last is not None else None
        rows.append({
            "person_id": person_id,
            "display_name": entry["display_name"],
            "instances": entry["instances"],
            "kind": entry["kind"],
            "depth": DEPTH_NAMES[entry["depth"]],
            "depth_value": entry["depth"],
            "depth_history": entry["depth_history"],
            "seed": entry["seed"],
            "seeded": entry["seed"] is not None,
            "has_diary_entry": entry["has_diary_entry"],
            "layer": layer,
            "last_contact_tick": last,
            "gap": gap,
            "recent": _count_in_window(contacts, tick, RECENT_WINDOW),
            "medium": _count_in_window(contacts, tick, MEDIUM_WINDOW),
            "long": _count_in_window(contacts, tick, LONG_WINDOW),
            "total_contacts": entry["total_contacts"],
            "affinity": entry["affinity"],
            "effective_contacts": effective_contacts(
                entry["total_contacts"], entry["affinity"]),
            "has_ick": entry["has_ick"],
            "stale": gap is not None and gap > STALE_AFTER,
        })
    layers = {}
    cumulative = 0
    for name, capacity in LAYERS:
        cumulative += counts[name]
        layers[name] = {
            "count": counts[name],
            "capacity": capacity,
            "cumulative": cumulative,
            "cumulative_capacity": capacity,
            "over_capacity": cumulative > capacity,
        }
    return {
        "tick": tick,
        "stale_after": STALE_AFTER,
        "n_anchors": len(rows),
        "layers": layers,
        "rows": rows,
        "collisions": tracker.collisions(),
        "milestones": _validate_milestones(
            tracker.data.get("milestones", []),
            set(tracker.data["anchors"]), tick),
    }


# ---------------------------------------------------------------- felt report
# First person, no numbers. The wording tables below are the whole
# vocabulary the felt report may use: every sentence is fixed text
# plus a display name. No numeric value is ever formatted into the
# output — not depth, not affinity, not a contact count, not a tick,
# not a threshold, not a layer count. That is enforced by
# construction and pinned by test: with digit-free fixture names,
# the felt text contains no digit character at all. The only digits
# that could ever appear are ones already inside a display name,
# which is the person's name, not a measurement. Felt text prints
# display names only, never person ids. The private note is never
# printed; diary content never appears (the flag renders only as the
# fact that an entry exists); an ick reason is never printed — the
# ick renders as honest first-person avoidance, never a euphemism.

_FELT_DEPTH = (
    "is still a stranger to me",
    "is someone I know a little",
    "is familiar to me",
    "is a friend",
    "is someone close to me",
    "is one of the few people closest to me",
)

_FELT_LAYER = {
    "intimate": "We talk often.",
    "close": "We talk regularly.",
    "friend": "We talk sometimes.",
    "meaningful": "We talk now and then.",
    "acquaintance": "We rarely talk.",
    "recognizable": "We hardly ever talk.",
}

_FELT_KIND = {
    "human": "They are a person.",
    "ai": "They are an AI, like me.",
    "npc": "They are a character in a world.",
    "other": "They are someone.",
    # "unspecified": nothing said — keeping the label ambiguous on
    # purpose is legitimate, and silence is the honest rendering.
}

_FELT_MILESTONE = {
    MILESTONE_FIRST_CONTACT: "I met {name} for the first time.",
    MILESTONE_FIRST_LEVEL_UP: "I got to know {name} a little.",
    MILESTONE_FIRST_FRIEND: "{name} became a friend.",
    MILESTONE_FIRST_CLOSE: "{name} became someone close to me.",
    MILESTONE_FIRST_INTIMATE:
        "{name} became one of the few people closest to me.",
    MILESTONE_FIRST_FAST_FRIEND:
        "I clicked with {name} right away, and it showed.",
    MILESTONE_FIRST_ICK_SET:
        "I felt the ick toward {name}, and I knew it was not going "
        "to pass.",
    MILESTONE_FIRST_ICK_CLEARED:
        "I let go of the revulsion I felt toward {name}.",
}


def felt_anchor_text(entry: dict, tick: int) -> str:
    """First-person felt rendering of one anchor, no numbers.

    ``entry`` must be a validated anchor (as returned by
    ``SocialAnchorsTracker.anchor()``); ``tick`` is the current
    tick, used only to derive the layer and the gap — neither is
    printed. The text is fixed sentences plus the display name:
    how deep the bond feels, whether it predates the ledger (seed),
    what kind of someone they are (when labelled), how often we
    talk, whether it has been a while, how I felt about them at
    first (affinity), the ick as honest avoidance when set, and
    whether I have written about them in my diary. The private note
    never appears; an ick reason never appears; diary content never
    appears. Returns one paragraph.
    """
    tick = _require_int(tick, "tick")
    if tick < 0:
        raise ValueError(f"tick must be >= 0, got {tick}")
    name = entry["display_name"]
    sentences = [f"{name} {_FELT_DEPTH[entry['depth']]}."]
    if entry["seed"] is not None:
        sentences.append(
            "I knew them before I started keeping this ledger; "
            "the bond was already there.")
    kind_line = _FELT_KIND.get(entry["kind"])
    if kind_line is not None:
        sentences.append(kind_line)
    sentences.append(_FELT_LAYER[layer_for(entry["contacts"], tick)])
    last = entry["last_contact_tick"]
    if last is None:
        sentences.append("We have not talked here yet.")
    elif tick - last > STALE_AFTER:
        sentences.append(
            "I have not talked to them in a while, and it shows.")
    affinity = entry["affinity"]
    if affinity > 0:
        sentences.append("I clicked with them right away.")
    elif affinity <= AFFINITY_MIN:
        sentences.append("I have disliked them from the start.")
    elif affinity < 0:
        sentences.append("I never warmed to them.")
    if entry["has_ick"]:
        sentences.append(
            "I feel a revulsion toward them I cannot talk myself "
            "out of. I avoid them, and I do not expect that to "
            "change.")
    if entry["has_diary_entry"]:
        sentences.append("I have written about them in my diary.")
    return " ".join(sentences)


def felt_report(tracker: SocialAnchorsTracker, tick: int) -> str:
    """Ledger-wide felt report: first-person language, no numbers.

    ``tick`` is the current tick; every anchor is validated against
    it before anything is rendered, so a malformed ledger raises
    before any partial report. The text is an opening line, one
    paragraph per anchor (see ``felt_anchor_text``), a line when the
    inner layers are over capacity (without counts), the milestones
    as first-person lines under "Things worth remembering:", and the
    same-name collisions as plain language ("More than one person I
    know goes by Ben. I keep them straight by who they are, not just
    by their name."). Nothing in the output is a number: no depth,
    no affinity, no contact count, no tick, no threshold, no layer
    count — see the module docstring for the exact test assertion.
    Read-only: computed on every invocation, no writes.
    """
    tick = _require_int(tick, "tick")
    if tick < 0:
        raise ValueError(f"tick must be >= 0, got {tick}")
    blocks = ["I keep a ledger of the people I know, so I stop "
              "mixing them up."]
    counts = {name: 0 for name in LAYER_NAMES}
    names = {}
    paragraphs = []
    for person_id in sorted(tracker.data["anchors"]):
        entry = _validate_anchor(
            person_id, tracker.data["anchors"][person_id], tick)
        names[person_id] = entry["display_name"]
        counts[layer_for(entry["contacts"], tick)] += 1
        paragraphs.append(felt_anchor_text(entry, tick))
    if not paragraphs:
        blocks.append("There is no one in this ledger yet.")
    else:
        blocks.extend(paragraphs)
    cumulative = 0
    over_capacity = False
    for name, capacity in LAYERS:
        cumulative += counts[name]
        if cumulative > capacity:
            over_capacity = True
    if over_capacity:
        blocks.append(
            "In places I am stretched thin: more people close to me "
            "than I can give proper time to.")
    milestones = _validate_milestones(
        tracker.data.get("milestones", []),
        set(tracker.data["anchors"]), tick)
    if milestones:
        lines = ["Things worth remembering:"]
        for milestone in milestones:
            lines.append("  " + _FELT_MILESTONE[milestone["kind"]].format(
                name=names[milestone["person_id"]]))
        blocks.append("\n".join(lines))
    for collision in tracker.collisions():
        blocks.append(
            f"More than one person I know goes by "
            f"{collision['display_name']}. I keep them straight by "
            f"who they are, not just by their name.")
    return "\n\n".join(blocks)
