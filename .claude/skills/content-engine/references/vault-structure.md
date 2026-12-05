# Vault structure and file formats

The skill owns `<vault>/Content Engine/`. Everything here is plain markdown so Nihar can read and edit it in Obsidian directly. Never store anything the skill needs outside this branch except when reading the wider brain.

## config.md

```markdown
# Content Engine Config
vault_path: <absolute path>
formats: all of them, carved per principle 6a (counts come from the yield read, never from config)
timezone: Asia/Ho_Chi_Minh
```

Add preference lines here as Nihar states them over time (e.g. "reels max 45 seconds", "newsletter always under 500 words"). Read config.md at the start of every session.

## Knowledge Base/voice.md — seed template

Seed with this on SETUP; Nihar edits in Obsidian afterward.

**If a `voice.md` already exists in the vault, it wins — read it, never overwrite
it with this template.** The live file accumulates corrections Nihar makes after
seeing real output; this template is only for a genuinely empty vault. The Flow,
Numbers, and 10-year-old pass sections below are load-bearing taste rules earned
from real failures (2026-07-31), not boilerplate. Never seed a voice.md without
them.

```markdown
# Voice Profile

## Rules
- Direct, plain words. **"Short sentences" is a register, NOT a chopping rule** — see Flow below.
- No em-dashes. No emojis. No motivational filler.
- Authority is implied through substance, never claimed.
- Specifics over abstractions. Numbers, names, timeframes.
- Write like a WhatsApp message to a smart friend, not a LinkedIn post.
- Dead-simple language: a 5-10 year old can read it aloud and follow it (Nihar's standing rule).
- When rewording Nihar's copy, NEVER change his logistics, deliverables, or prices. Reword only.

## Flow and storytelling (the most-violated rule in the system)

Nihar's raw dictation **flows**. It has connective tissue: "so", "and then",
"that's when I asked her", "here's the part that got me". When a piece strips
that out and leaves a stack of fragments, it stops being his voice and starts
sounding like a machine reading facts off a card.

- **Simple words, connected sentences.** Simple is about WORD choice, never about cutting a thought in half. A sentence ends when the thought ends.
- **Keep his connective tissue.** "So I asked her." "And that's the part that got me." These are not filler, they are the voice.
- **Set the scene before the point.** Who, where, what was happening, what he asked. NEVER open on the payoff with no setup.
- **Fragments are for rare, deliberate emphasis.** One lands hard. Two in a row is a warning. Three means the writing broke.
- **Every sentence must stand on its own.** If a reader has to look at the previous line to work out what this one means, context got stripped. Put it back.
- **Read it aloud, all the way through.** Run out of breath → split it. Sounds like a robot listing facts → join it back up.

## Numbers

- **ALWAYS digits, never words.** `750,000` not "seven and a half lakh".
- **International comma grouping**, not Indian: `500,000` not `5,00,000`.
- **Do not write "lakh" or "crore" in copy.** He may still SAY it when filming; the written line stays in digits.
- **Money: ₹ first, $ in brackets**, rounded at ~₹100 = $1 (his own rounding convention, not a live rate). `₹30,000 ($300)`.
- Never state the same figure twice in two formats (`5 lakh (500,000)`). Pick the digit form and move on.

## Banned patterns
- The "It's not X, it's Y" reframe. Never negate one framing to assert another. Just say the thing.
- AI-tell words: delve, unlock, leverage*, harness, seamless, robust, elevate, streamline, tapestry, realm, foster, supercharge, game-changing, resonate, pivotal, crucial, testament. Use concrete verbs: build, ship, run, cut, install.
  (*"leverage" as a NOUN is a core North Star concept and Nihar's own vocabulary — "build leverage", "leverage-first" are allowed. As a corporate VERB — "leverage your network" — it stays banned.)
- "In today's fast-paced world", "level up", "dive in"
- Rhetorical question openers ("Ever wondered why...?")
- Fake urgency, fake scarcity
- Hedge words: "just", "simply", "basically" as filler
- Opinion hedges: "I think", "in my opinion", "arguably". Say the thing he believes.
- The staccato triple "Not X. Not Y. But Z." Same family as the banned reframe.
- Performed casual: a line that reads like a copywriter studied how to sound relaxed.

## Register rules (load-bearing)
- LEVERAGE register, never competence. Never "you can't close" or "you're bad at sales." Always "closing works, it just does not scale, every sale still runs through you."
- Freedom axis, never money axis. The avatar is affluent. Risk = TIME, not money. "Runs without you" beats "make more money."
- Never restate guru ROAS claims as fact. Decompose them.

## Signature phrases
<Nihar: add the phrases you actually say on calls and in reels. The engine reuses these verbatim. Grows over time as dictations reveal them.>

## The read-aloud test
Every piece must sound like Nihar reading it aloud, not like a brand. If a sentence would feel unnatural spoken on a call, rewrite it.

## The 10-year-old pass (MANDATORY, runs before anything is shown to Nihar)

A separate, deliberate pass over every finished piece — not a vibe check bundled
into writing it. Re-read each piece from the top and ask, line by line:

1. **Would a 5-10 year old stumble on any word here?** Swap it for the everyday word. Never swap in the other direction.
2. **Would they have to read any sentence twice to get it?** If yes, the sentence is carrying too much or is missing its context. Rewrite it.
3. **Does any sentence fail to make sense on its own?** That is stripped context. Put it back.
4. **Does the whole thing flow as one story, start to finish?** Or does it read as disconnected facts stacked on each other?
5. **Is it still HIS voice after all that?** Simple must never become generic. This is the check that keeps the pass from sanding him down into any-coach prose.

**Voice fidelity outranks everything except clarity.** Stay as close to his raw
dictation as possible: his phrasing, his rhythm, his actual words. The ONLY
reason to change one of his words is if it is too technical to clear the
10-year-old bar.

## Reference personas
- Speaks TO: Money Magnates (serious operators who invest in growth; ≥₹15L/yr, ideal ₹50L+)
- Filters OUT: Delulu Entrepreneurs (freebie seekers, shortcut hunters, pre-revenue aspirants)
```

## Knowledge Base/cta-matrix.md — seed template

Seed on SETUP. Ask Nihar for the actual URLs before saving.

```markdown
# CTA Matrix — routed by audience temperature. Never choose per piece.

| Temperature | Platforms | CTA | Link/Action |
|---|---|---|---|
| Cold | Reels, X/Threads, YouTube description | Lead magnet | <ASK NIHAR> |
| Warm | Newsletter, YouTube verbal, Stories, long posts | VSL / Automatic Clients Workshop (₹199) | <ASK NIHAR> |
| Hot | WhatsApp communities, DM replies | Direct: RAPID-7 or Launchpad call | <ASK NIHAR> |

## Overrides
- Launch weeks: Nihar may declare a temporary override; note it here with an expiry date.
```

## Knowledge Base/avatar.md

Built during SETUP by mining the brain. Structure:

```markdown
# Avatar: Rohan
## Who he is (one paragraph)
## Awareness levels and what each responds to
## Top pains (ranked, with the situation that triggers each)
## Objections (verbatim where possible)
## What he has already tried and why it failed
```

## Knowledge Base/voc-messaging.md

Verbatim customer language organized by THEME (pain, failed solutions, villain, collateral damage, skepticism, workarounds, sunk cost, desire, competitive positioning). Sourced from sales transcripts, comments, DMs, and MINE runs. Every entry uses the SOURCE / RAW / COPY / USE format defined in `references/mining.md`, with COPY lines governed by the Mirror Rule. This file feeds angles, hooks, headlines, and VSL objection sections; the best copy is nearly word-for-word what the market wrote.

## Knowledge Base/mechanisms.md

Named frameworks and their one-line definitions: Sales Domino System, Domino Funnel, and any framework Nihar names later. Also list the "big problems" his content orbits, since YouTube clustering maps angles onto these.

## Knowledge Base/proof-bank.md

One entry per proof asset:

```markdown
## <Client name or story slug>
- Result: <specific number/outcome>
- Situation before:
- What changed:
- Best used for: <which pains/angles>
- Verified: <where this came from>
```

Never generate a client story that is not in this file.

## Call Insights.md — format

Written by CALL MINE, read by START. Overwritten on each refresh (verbatim quotes worth keeping permanently go to voc-messaging.md, not here).

```markdown
# Call Insights
refreshed: YYYY-MM-DD
calls_analyzed: 30 (summaries) / 10 (full transcripts)
window: <date of oldest call> to <date of newest call>

## Repeated questions (count = number of calls it appeared on)
- (4x) "How do I get people to show up to my webinar?"

## Objections heard
## Emerging themes (new vs. previous window)
## Topic fuel
- <idea> | source: calls of <dates> | appeared: 3x | TOF | format: YouTube
```

Client names never appear in Topic fuel entries or any generated content; anonymize at extraction time.

## Intel/ — folder

One report per INTEL run: `YYYY-MM-DD-<topic>.md`, format defined in `references/intel.md`. START and YOUTUBE read the most recent relevant report. Reports older than 90 days are stale; recommend a fresh run rather than citing them.

## Topic Log.md — entry format

Append-only. One line per idea, newest at the bottom:

```markdown
| 2026-07-07 | angle: "You don't have a leads problem, you have a pre-sell problem" | big | beats: pain, reframe, proof | orbits: broken-funnel-economics | rung: 3 | lenses: aspirational, actionable, analytical | altitude: principles | video: - | layer: teach | result: - |
```

The `video:` column gets the video slug once used in a YouTube spine, so clustering deprioritizes it.

The `lenses:` and `altitude:` columns were added 2026-08-18 (SKILL.md principles 7 and 8b). `lenses:` lists every lens carved from that doc. These columns are what make the mix visible across weeks: scan the last 14 days before offering PULL angles, and if every row reads `actionable`, roughly three quarters of the addressable market is being spoken past. That is a fact to show Nihar, not a ratio to enforce. Rocky Road (principle 8c) applies when reading this log: a repeated *belief* is fine, a repeated *angle in the same lens* is not.

`layer` and `result` were added 2026-09-16. `layer` is broad / story / teach / offer (SKILL.md principle 0b); BANK's coverage map counts it per pillar, so older rows without it get an inferred layer marked `(inferred)`. `result:` stays `-` until WINNER records a trial-reel win and the signal it won on.

## Idea Bank.md — format (added 2026-09-16)

Every idea EXTRACT found that Nihar did not pick, kept whole so it can be picked, developed, or filmed raw as a trial reel on a later day. Append-only; entries are never deleted. Newest at the bottom.

```markdown
## 2026-09-16-03 · War Story · Ready
source: Transcripts/2026-09-16-talk-pricing.md (trace: min ~14)
layer: story · lens: aspirational · shift: FROM ... TO ... · rung: 3
core point: <one sentence, his words>
hooks (ranked):
1. spoken: "..." / text: "..."
2. spoken: "..." / text: "..."
3. spoken: "..." / text: "..."
talk track:
- HOOK: #1 above
- STAKES: <under 10 words>
- ...
proof: <story or number, or the real-case prompt>
outside anchor: <stat or example; VERIFY unless it comes from the vault; or NONE>
coaching note: <Needs more only: exactly what to bring>
status: banked 2026-09-16
```

Status lines are appended, never rewritten: `seen again YYYY-MM-DD` when EXTRACT finds the same idea again (no duplicate entry), `turned Ready YYYY-MM-DD (<source>)` when DIG finds the missing piece, `used YYYY-MM-DD → Canonical/<file>` when he picks it. BANK and PULL skip entries marked `used`.

## Canonical/YYYY-MM-DD-slug.md — format

```markdown
# <Angle headline>
date: YYYY-MM-DD
size: big | small
orbits: <big problem>
belief_shift: FROM <what they believe walking in> TO <what they believe walking out>
ladder_rung: <north-star.md rung>          # or: off_ladder: true
lens: aspirational | actionable | anthropological | analytical   # the one he dictated in
reaches: <the other lenses this material can generate, after DEVELOP>
carries: <currencies and adoption decisions the material already holds>

## 1. Who / awareness
## 2. The pain, in their words
## 3. What they're doing wrong
## 4. The reframe / mechanism
## 5. Proof
## 6. Next action
## 7. The cost of the current road      (relative advantage)
## 8. Who this is not for / the Tuesday after   (compatibility)
## 9. The smallest first rep             (trialability)
## 10. Where the false belief came from  (whose words, verbatim)
```

Beats pulled from the knowledge base rather than the dictation get a `(from KB)` tag, listed under the carve table when FAN OUT presents the finished pieces. (The canonical doc itself is no longer shown for a separate edit pass; changed 2026-09-16.)

`lens`, `reaches` and `carries` were added 2026-08-18 with the Peterson axes (SKILL.md principles 7-8c, doctrine in `references/stealth-influence.md`). `lens` records where Nihar actually spoke, not where a piece should live — the fan-out generates the other lenses from his material by asking the three questions in §7 of that file. Beats 7-10 are the depth layer; a short `reaches:` list after DEVELOP is a normal outcome and simply means fewer pieces get carved, never a licence to invent the missing material.

## Outputs/YYYY-MM-DD-slug/

One file per piece: `newsletter.md`, `reel-1-pain.md`, `reel-2-reframe.md`, `reel-3-proof.md`, `story-sequence.md`, `long-post.md`, `x-posts.md`, `whatsapp.md`, `youtube-spine.md`, `vsl-script.md` as applicable.
