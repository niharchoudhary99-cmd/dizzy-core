---
name: ad-angle-matrix
description: Interactive ad angle generator. Walks the user through a short guided intake about their offer, then builds a matrix of potential ad angles by crossing the Life-Force 8 desires with the five stages of market awareness, with a different example angle in every cell. Use this whenever the user wants to write or brainstorm ad angles, build an angle matrix, generate the "life force matrix," find fresh angles to test, or map angles for an offer/niche. Trigger on phrases like "give me angles for [offer]", "run the angle matrix", "build the matrix for [niche]", "what angles should I test", "I need fresh angles", "matrix this offer", or any request to systematically generate ad angles. Trigger even when casually phrased.
---

# Ad Angle Matrix

Build a matrix of potential ad angles for one specific offer. Rows are the Life-Force 8 desires (the user picks which ones). Columns are the five stages of market awareness. Every cell is a short, ready-to-test angle written for that offer at that drive × stage intersection.

The core idea: **an ad angle is a primal desire, aimed at a specific persona, at a specific stage of awareness.** Each desire crossed with each awareness stage is a different audience pocket. The matrix makes all those pockets visible at once. The angle is the targeting.

This skill is interactive. Don't generate from a thin brief. Run the guided intake first, keep asking until the offer is clear enough to write specific angles, then build.

## How to run it (interactive intake)

Use a tappable question/picker tool for anything that can be multiple-choice (the kind that shows buttons the user taps). It's faster than typing, especially on mobile. Ask the open, free-text things in plain prose. If no picker tool is available, ask the same questions as a short numbered list and let the user reply in one message.

Keep it to roughly 2-3 quick rounds. The goal is enough signal to be specific, not an interrogation.

### Round 1 - the offer (open question)

Ask the user, in prose, to tell you in a sentence or two:
- what they sell and the format (course, coaching, done-for-you service, physical product, app, etc.)
- the niche or market
- who the customer is
- what makes it different, if they know

Most people answer 3-4 of these in one paragraph. Read what they gave you and note what's still missing.

### Round 2 - fill the gaps (buttons + one or two short text asks)

Only ask about what's actually missing or vague. Prefer tappable questions. Good ones to batch:
- **Proof they can point to** (multi-select): big numbers / results - testimonials or case studies - credentials or authority - none yet
- **Price tier** (single-select): under $100 - $100-$1k - $1k-$5k - $5k+
- **Who it's really for** (single-select), only if the persona is still fuzzy: tailor the options to their niche

If the unique mechanism (the "why this works when other things didn't") or the main result the customer wants is still unclear, ask those as a quick one-line text question. These two matter most for writing good solution-aware and product-aware cells.

### Round 3 - pick the drives (multi-select buttons)

Look at `references/framework.md` for the full Life-Force 8 if you need it. Recommend the 3-6 drives most relevant to this offer, say in one line why each fits, then let the user confirm or change them with a multi-select. The chosen drives become the matrix rows. If the user already named the drives, skip this.

### Readiness gate - build only when it's good

Before generating, you should be able to clearly state, in one line back to the user: the offer, the niche, the customer, the main result they want, and at least a rough mechanism or proof point. Echo that one-line summary so they can correct it.

If any of those are still missing or generic, ask one more focused question instead of building. A matrix written from a vague brief will be full of generic fragments, which is the failure mode to avoid. Once it's clear, generate.

## Generate and render

For every drive × awareness-stage cell, write one tight angle fragment (see "Writing the cells"). Keep the offer fixed and let the angle morph across the row.

Read `references/matrix-widget.md` and build the visual grid with the visualizer (`show_widget`). The row labels render as clickable, so the user can tap a drive to expand it into full copy across all five stages. Lead with a quick read of the strongest two or three cells in prose, then show the grid. If no visualizer is available, output a clean markdown table instead.

After it's built, offer to expand any cell into full primary text, a video script, or a landing page hook, or to spin one core angle into a test batch using the angle shapes (identity, loved one, new mechanism, enemy, vision, cost of inaction). These are explained in `references/framework.md`.

## The framework (condensed)

Full version in `references/framework.md`. The essentials:

**Life-Force 8** (from *Cashvertising*) - the hardwired drives. Hit as many as a single angle can; the more it taps, the harder it lands:
1. Survival, health, life extension
2. Enjoyment of food and drink
3. Freedom from fear, pain, and danger
4. Sexual companionship
5. Comfortable living
6. Superiority and winning
7. Care and protection of loved ones
8. Social approval

**Five stages of market awareness** (from *Breakthrough Advertising*) - this sets what each angle leads with, so it sets the column:
- **Unaware** - doesn't know they have a problem. Lead with story and raw desire. No product yet.
- **Problem-aware** - feels the pain, no solution. Name the pain, agitate it.
- **Solution-aware** - comparing options. Beat the alternatives, show the mechanism.
- **Product-aware** - knows the brand, hasn't bought. Proof, objections, the offer.
- **Most-aware** - ready to buy. Price, deadline, guarantee, go.

**Sophistication (footnote):** most real markets are exhausted. Claiming louder doesn't work. Win with a fresh mechanism, identity, and specificity.

## Writing the cells

- Each cell is a **short angle fragment, ~3-8 words**, not a full ad. The matrix should be scannable.
- The fragment must fit **the column** (what to lead with at that awareness stage) and **the row** (the drive being pulled). A cell can stack a second drive if it strengthens it.
- Cold columns (unaware, problem-aware) build or name the problem. Warm columns (product-aware, most-aware) lean on proof and the offer.
- Write in plain, punchy, human voice. Short sentences. No agency jargon. Avoid the usual AI tells (em dashes, "unlock," "elevate," "in today's world," tidy rule-of-three lists). If the user has a house style, match it; lowercase-leaning fragments are fine when that fits the brand.
- Keep one consistent product/offer across the whole row so the matrix shows the angle morphing by awareness, not the offer changing.

Micro-examples for a longevity health program, across the row:
unaware "the silent thing aging you" - problem-aware "tired by 2pm every day?" - solution-aware "protocols beat another supplement" - product-aware "10,000 added years of energy" - most-aware "first month 50% off"

## Working on client offers (optional)

If the offer belongs to a real client and the output may be shared or published, keep it anonymous: skip identifying client names, exact revenue figures, and signature mechanisms that trace back to a specific account. Genericize to the niche instead (e.g. "a kettlebell coaching client" becomes "fitness coaching for busy parents"). If it's your own offer or internal-only, ignore this and be as specific as you want.
