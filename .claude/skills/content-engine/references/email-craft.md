# Email craft — the Taki architecture

**Read this before writing any newsletter. It supersedes the generic prose
guidance in `formats.md` for the newsletter format.** Added 2026-08-26.

## Why this file exists

Every newsletter the engine produced still needed Nihar's hand on it before it
could go out. The cause was not voice — voice.md was being followed. The cause
was **shape**: the old spec said "400-800 words, scene → pain → wrong turn →
reframe → proof → close," which is a description of a good email, not a
buildable one. Six abstract beats produce six different emails on six different
days, so every draft arrived needing a structural decision Nihar had to make by
hand.

This file replaces the description with an **architecture**: pick one of six
archetypes, fill a fixed skeleton, run a fixed closing sequence. The decisions
that used to be left to the draft are made before the first line is written.

**Source:** Taki Moore's daily broadcast list (`takimoore@milliondollarcoach.com`),
mined from Nihar's Gmail 2026-08-26 — 14 full emails and ~100 subject lines,
deposited at `Content Engine/Swipe/Taki Moore Email Corpus.md` in the vault. Go
to the corpus whenever this file is not specific enough; it is the primary
source. Nihar's own assessment: Taki is the closest public writer to how he
already writes, ~90% match. **Only that sender is the model.** His other list
(`takimoore@moreclients.com.au`) writes flat how-to lessons and is not.

---

## 1. Pre-flight — four decisions, made BEFORE writing a word

Write these four lines out at the top of the working draft. They are what makes
the output final instead of a first pass.

```
ARCHETYPE:   <A-F, from §2>
STORY:       <the specific lived moment, borrowed story, or client win it runs on>
MECHANISM:   <the named thing from mechanisms.md this installs, or "none">
SIGN-OFF:    <Nihar "<callback>" Choudhari — the callback comes from THIS email's story>
```

If the STORY line is empty, stop. **There is no such thing as a Taki email
without a story in it**, including the pitch emails. An email with no story is a
different format (that is a WhatsApp message or a long post), and building one
anyway is what produces the drafts that need rewriting. Go get the story via the
gap-question rule instead.

If MECHANISM is empty that is fine — roughly half his emails name one.

---

## 2. The six archetypes

Pick one. Never blend two. The archetype decides the skeleton, the length and
where the turn lands.

### A — The lived moment
*Corpus: "They chase. You choose.", "Pianos and chemotherapy", "Woke up in
Thailand with an exotic rash".*

Something that actually happened to him, told at full sensory detail, then turned
into the business lesson. The most valuable and the hardest to fake — it needs a
real moment, which is why DEVELOP hunts for one.

Beats: cold open mid-scene → the scene at detail → the turn line → the parallel
to their business → the principle → the ask.
Length: 450-700 words. The longest archetype; the scene earns the room.

### B — The borrowed story
*Corpus: "Return of the Thunderlizard" (Guy Kawasaki), "Put that sh!t down"
(Lombardi), "I stole this from an airline" (Jan Carlzon), "The Marketing
Bystander Effect" (Kitty Genovese).*

A famous person or historical event whose shape maps exactly onto the reader's
problem. Use when the principle is strong and Nihar has no lived story for it.
The borrowed story must be **true and checkable** — same anti-invention rule as
everything else.

Beats: name the figure + the strange detail → tell their story → the line that
turns it ("And it's the same trap coaches fall into") → the mapping, made
explicit → the principle → the ask, often echoing the story's ending.
Length: 400-600 words.

### C — The confession
*Corpus: "Nurture Nerds finish last.", "Email is dead.", "YouTube c*ckblocked
me", "Taught this on Tuesday. Failed on Thursday."*

He is the idiot in the story. He did the wrong thing for years, something showed
him, he changed. **This is the archetype that builds the most trust per word**,
because the reader is currently doing the wrong thing and is not being told off
for it — Nihar did it too.

Beats: name the failure as an identity ("For years, I was a Nurture Nerd") → how
bad it was, with the real number → the moment it broke → what he actually learned
→ "don't be an idiot like me" → the fix, named → the ask.
Length: 450-650 words.

### D — The client win
*Corpus: "Green boxes = $$", "The 2 sentence email that made $230k", "Magicians
& Margaritas".*

A client did something, here are the numbers, here is what you steal from it.
Anonymised per the DIG rule ("I won't tell you his name or his niche, because
that's not the point" is the corpus's own move — use it).

Beats: the result up front → what they actually did, concretely → the takeaway
line ("Here's the takeaway for us:") → the principle generalised → the ask.
Length: 250-450 words. Can be very short.

### E — The flat contrarian take
*Corpus: "Donkeys & Dopamine", "Stupid", "Rent me for $100", "Your content's
doing the wrong job".*

Opens on a claim that sounds wrong, then earns it. No lived scene needed, but
still needs a concrete illustration — the donkey, the 37-page PDF, the keys to
your Google Drive. This is where a polarising take from a PULL session lands.

Beats: the wrong-sounding claim → "Lemme explain." → why the old way worked and
stopped working → the switch, stated as a pair → the named alternative → proof
number → the ask.
Length: 350-550 words.

### F — The straight invitation
*Corpus: "Belonging Voodoo", "Coaching invitation", "September group", "Zoom
tomorrow?"*

Short. One idea, one mechanism, one deadline, one link. No build-up. Used when a
deadline is genuinely close, and it still opens on something ("I run a cult. So
do you.").

Beats: one-line hook → one idea explained in 3-5 short paragraphs → what's
happening and when → the ask → sign-off.
Length: 120-300 words.

**Selection rule when fanning out:** the yield read (`SKILL.md` FAN OUT step 3a)
tells you what the source holds. A lived moment → A. A client number → D. A
belief shift with no story → E. A failure Nihar admitted → C. Nothing but a
principle → B, and go find the borrowed story. Multiple newsletters from one
canonical doc take **different archetypes** — that is a second axis on top of the
belief-shift carve in `formats.md`, and two newsletters in the same archetype
from the same source will read as the same email twice.

---

## 3. The skeleton

Every archetype fills this. Beats in order, no exceptions.

### Preheader (one line)
The line that shows next to the subject in the inbox. Short, flat, no cleverness:
`I'm picking my team.` / `Your replay link is here.` Write it as a plain
statement of what is inside — the subject carries the curiosity, so the preheader
does not have to. Output it labelled `PREHEADER:` above the subject options.

### Greeting
`Hey Nihar,` — first name, comma. That is the whole rule. For Nihar's list:
`Hey <FIRSTNAME>,`. Never "Hi there", never "Hey friend", never a greeting-free
open except on a deadline email, which may open `<FIRSTNAME> —`.

### The opener (the first line after the greeting)
**This is the hook and it does 90% of the work.** It must do one of these five,
and nothing else:

1. **Drop the reader mid-scene.** "I rolled over in bed, and Kiri-Maree gasped in
   horror." No setup, no date, no "so last week I was thinking about."
2. **State something that sounds wrong.** "I run a cult. So do you." / "You don't
   have enough leads because you're still trying to ride a donkey to the coffee
   shop."
3. **Name a person and a strange fact about them.** "Silicon Valley gave Guy
   Kawasaki one of the coolest job titles ever."
4. **Confess.** "For years, I was a Nurture Nerd." / "I am a hypocrite."
5. **Lead with the result.** "A drunk magician accidentally built the perfect
   YouTube strategy."

**Never**: state what the email is about, set context, thank them for reading,
reference the previous email except as a deliberate serial callback, or open on a
rhetorical question (still banned by `voice.md`).

Generate **3 opener options** alongside the subject lines and pick, same as the
hook doctrine in `formats.md`.

### The bridge (one line, optional but common)
A single line that promises the payoff and buys the next 30 seconds:
`Lemme explain.` / `Here's what happened:` / `This is where it gets crazy:` /
`Just a quickie today.`

### The body
Told in the archetype's beats. Formatting rules in §4.

### The turn (a named, deliberate line)
The seam between story and lesson, and the one beat writers skip. It is always
short and always explicit:

> `Here's the takeaway for us:`
> `And it's the same trap coaches fall into.`
> `It's the same in business.`
> `Here's the switch:`
> `Here's where it gets crazy:`
> `Let's land this plane:`

Without it the reader has to work out why they were told a story about a piano.
Write the turn as its own paragraph, on its own line.

### The principle
The transferable point. Short absolute lines. Very often an **antithesis pair** —
two sentences, parallel structure, second one flips the first:

> A coach without demand has to chase.
> A coach with demand gets to choose.

> Discipline runs out. Fun doesn't.

> Lead magnets worked in 2023.
> Micromagnets™ work now.

> The first one gets you clients. The second one keeps them.

**This device is not the banned "It's not X, it's Y" pattern** (see §6) — it is
two full sentences with real content on both sides, not a negation used as a
rhetorical shortcut. It is the highest-value single move in the corpus and Nihar
should use it in every email.

### The proof
One real number, dropped mid-lesson, never in a block. `The first Micromagnet we
posted organically got 1,256 new leads in 24 hours.` / `The industry average
shows only 15% of buyers buy in the first 90 days. We're now at 46%.` From
proof-bank or the canonical doc, never invented. Digits, international grouping,
`₹30,000 ($300)` per `voice.md`.

### The ask
One CTA, conversational, phrased as an **invitation, not a pitch**:
- `Would you like to join us?`
- `If you're sick of chasing, it's time to build demand.`
- `It'd be fun to help you do the same.`
- `So...... how bout it?`

Real scarcity and real deadlines only, and stated as fact: `There are 18 spots
left.` / `Doors close tomorrow.` Fake scarcity stays banned by `voice.md`, and
the corpus agrees with that rule rather than contradicting it — the client-win
email explicitly praises "REAL scarcity."

### The sign-off (the signature device)
```
Go make history.

Nihar "<callback>" Choudhari
```

The callback is **two to four words pulled from this email's own story**, in
quotes, sitting inside his name. Corpus: `Taki "Face down, funnel up" Moore`
after the massage table, `Taki 'Green boxes' Moore` after the green boxes,
`Taki 'okay dad and husband' Moore` after the piano, `Taki 'Never forget the *'
Moore` after the YouTube ban.

It is the single most recognisable thing about these emails and it costs one
line. **Adopted as the default 2026-08-26** — it replaces the bare `- Nihar`
line, and `Go make history.` stays above it as Nihar's own tagline. If he wants
the plain sign-off back, revert this beat only; nothing else in the file depends
on it.

Rules: never reuse a callback, never use one that doesn't trace to that email's
story, never explain the joke.

### The P.S. stack
Two slots, in this order:

**P.S.** — one of three jobs, pick the one the email earns:
- a **cliffhanger** for tomorrow ("There's a second thing he did right that you
  can steal. I'll share it tomorrow.") — use this to build a two-email serial,
  which the corpus does deliberately and which is the cheapest retention device
  available;
- a **second callback joke** ("You'll notice I used the asterisk in the subject
  line this time. I learn.");
- the **offer restated** with the deadline, when a deadline is live.

**P.P.S.** — the standing 3-ways stack, unchanged from his current fixed footer
(free → ₹999 workshop → one-to-one), ascending commitment, links as
`[YOUTUBE LINK]` / `[ACW LINK]` / `[VSL LINK]` placeholders. Full text and rules
in `formats.md` Newsletter footer.

When there is no live deadline and no cliffhanger, skip P.S. and go straight to
P.P.S. Never write a P.S. with nothing to say.

---

## 4. Formatting — the part that carries the voice

These are mechanical and they matter more than they look. Half of "sounds like
Taki" is line breaks.

- **One to two sentences per paragraph. Blank line between every one.** A
  three-line paragraph is the maximum and should be rare. This is not a style
  preference; it is what makes the email readable on a phone at speed, and it is
  the most visible difference between the corpus and a normal newsletter.
- **The most important lines get their own paragraph.** "Nobody sold them." /
  "They bought." are two paragraphs, not one line.
- **Dialogue gets its own lines**, one line per speaker, no attribution when the
  speaker is obvious:
  > "What happened to you?"
  >
  > "What do you mean?"
  >
  > "You're covered in ugly red spots."
- **Parenthetical asides are the humour mechanism.** A short aside in brackets,
  dropped after a claim, is how the corpus is funny without telling jokes:
  `(Never works.)` / `(I've tried. You never actually fix any of them.)` /
  `(luckily, it's the good kind of cult, without the goat sacrifices)`. Use one
  or two per email. More than three and it reads as nervous.
- **Fragments are allowed here, as rhythm punctuation only.** "Rough choice." /
  "Forty. One." / "Limp." / "Exactly." They land *after* a passage of flowing
  connected prose, as a beat. They are never a substitute for the connective
  tissue the joining pass restores. `voice.md`'s rule stands unchanged: one lands,
  two in a row is a warning, three means the writing broke.
- **Lists run inline in prose, not as bullets**, unless the email is teaching a
  numbered framework (archetype D/F), in which case number them 1., 2., 3. with
  a line of explanation each.
- **Sensory detail carries numbers.** "45 kilos. Hands like an excavator."
  Concrete beats descriptive.
- **Repeat a phrase to land it.** "Lots of close-up videos. / Lots of close-up
  videos… of me." The corpus repeats deliberately; it is not padding.

---

## 5. Subject lines

Generate **3 options, each from a different family below.** Never three
variations of one idea. Median length in the corpus is 3-4 words; the ceiling is
about 8.

| Family | Shape | Corpus examples |
|---|---|---|
| **Two-noun collision** | Two unrelated nouns joined by & or "and" | Donkeys & Dopamine · Pianos and chemotherapy · Duct tape & scissors |
| **Blunt declarative** | A flat contrarian statement, often with a full stop | Email is dead. · Nurture Nerds finish last. · Good coach. Still broke. · You're too small to be cheap |
| **Weird confession** | Something personal and slightly embarrassing | Woke up in Thailand with an exotic rash · David made me cry · Taught this on Tuesday. Failed on Thursday. |
| **Coined term** | The email's named mechanism, alone | Belonging Voodoo · Mid-Pitch Puberty · The Marketing Bystander Effect |
| **Named number** | A specific result or figure | The 2 sentence email that made $230k · We give every new client $10K · Rent me for $100 |
| **Overheard quote** | Something someone said, in quotes | "WHEN CLIENTS?" · "Start Ya B@stard!" · I'm begging you to just copy my funnel! |
| **Plain invitation** | For pitch emails only. No cleverness at all | Coaching invitation · September group (leads & clients) · Zoom tomorrow? |

**Hard rules, all observed across ~100 subjects:**
- The subject **almost never says what the email is about.** Curiosity, not
  summary. "We can tell" and "She took our phones" tell you nothing and that is
  the point.
- **No "How to X"** (one exception in 100, and it carried a time cap: "How to fix
  your churn in 2 hours:").
- **No colon-subtitle construction.** No "The 5 Reasons X: A Guide to Y".
- **No personalisation token** except on deadline/reminder emails.
- The Mirror Rule still runs first: check `voc-messaging.md` for a COPY VERSION
  line before inventing (`SKILL.md` principle 3a).

---

## 6. Where Taki collides with Nihar's rules — resolved

Do not import the corpus wholesale. Five things in it are Taki's and not
Nihar's, and the resolution is fixed:

1. **Em-dashes.** Taki uses them constantly. **Nihar's ban stands.** They are not
   load-bearing — his rhythm comes from line breaks and short paragraphs, both of
   which survive the swap. Use a full stop, a comma, or a new paragraph.
2. **Emojis.** Taki drops 🤣 😉 👀. **Nihar's ban stands.** The parenthetical
   aside already carries the same job (`(murderer)` does the work without the
   emoji after it).
3. **Swearing.** Taki swears freely, in subject lines included. **Default: no.**
   Not banned by voice.md, but it is not established in Nihar's register and
   putting it in unasked would be inventing a voice trait. If Nihar wants it,
   he says so once and it goes in voice.md.
4. **The competence register.** "You're cooked." / "Good coach. Still broke." are
   Taki writing at the reader's competence. **Nihar's register rule overrides
   this** (`voice.md` Register rules): leverage, never competence. Keep the
   bluntness, move the target — not "you can't close", but "closing works, it
   just doesn't scale, and every sale still runs through you." The bluntness is
   the borrowable part; the aim is not.
5. **The antithesis pair vs. the banned reframe.** The ban in `voice.md` is on
   the compressed cliché **"It's not X, it's Y"** used as a single-sentence
   rhetorical shortcut. It is NOT a ban on contrast. The corpus's pair —
   two full sentences, parallel structure, real content on both sides ("A coach
   without demand has to chase. / A coach with demand gets to choose.") — is a
   different device and is **encouraged**. Clarified 2026-08-26 because the old
   wording would have killed the single best move in the corpus.

Also imported deliberately: **the typos stay in when they are real.** The corpus
ships "connnection", "Ranom", lowercase sentence starts, and once an explicit
"That's unprofessional, and i should edit it… I'm gonna send it as is." That is
not sloppiness, it is the proof a human wrote it at speed. Do not manufacture
typos — never introduce an error on purpose — but when Nihar's dictation carries
a rough phrasing that reads as him, leave it rather than smoothing it. Smoothing
is the failure mode `SKILL.md` principle 2 already warns about; this is where it
shows up worst.

---

## 7. The final check — run before showing him anything

On top of the standard quality gate in `SKILL.md`, a newsletter must pass all
nine:

1. **Archetype named**, and the email sits in exactly one.
2. **A real story is in it**, traceable to the canonical doc, proof-bank or a
   transcript. Nothing invented.
3. **The opener does one of the five jobs** in §3 and gives zero context.
4. **The turn line exists**, on its own line, in the words of §3.
5. **There is an antithesis pair** in the principle beat.
6. **One real number**, in digits, from a real source.
7. **The sign-off callback traces to this email's story** and has not been used
   before. Check the last 30 days of `Topic Log.md`.
8. **Paragraph audit:** no paragraph over three lines, blank line between every
   one, no bullet lists outside a numbered framework.
9. **The read-it-as-a-stranger test:** cover the greeting and the footer. Would
   this read as a person writing to one person, or a brand writing to a list? If
   the second, the asides and the story detail are missing, not the voice.

If a piece fails 2 or 5, it is not a newsletter yet — go back to the gap
questions rather than writing around the hole.
