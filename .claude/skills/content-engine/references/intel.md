# Market intelligence protocol

Adapted from the content-market-intelligence method. Used by the INTEL command (full runs) and the YOUTUBE supply check (light runs). Purpose: know what the market wants, what already exists, and where the gaps are, before committing content to a territory.

## Research rules (apply to every run)

- **Never rely on memory.** Every claim comes from a live search in this session.
- **Show the math.** Every score shows brief working ("320K views ÷ 45 days = 7.1K/day vs channel avg 1.2K/day = 5.9x → Velocity 8").
- **Quote real people verbatim.** Audience language is never paraphrased; harvested quotes flow into voc-messaging.md via the Mirror Rule format.
- **Flag uncertainty.** Estimated or unavailable data is marked *(estimated)* or *(unconfirmed)*. Never inflate scores; low scores are useful data.
- **Recency weighting.** Content from the last 90 days carries 2x the signal weight of older content.

## Step 0 — Topic decomposition

Before searching, break the topic into: **core topic**, **4-6 sub-angles** (beginner, advanced, tool-specific, fear-based, aspirational, contrarian), **3-4 adjacent topics** sharing the same audience. Write the matrix out first; it becomes the search plan.

## Platform passes (full INTEL run)

Adapt query counts to what the session's tools support. Plain natural-language queries; fetch rich pages rather than trusting snippets.

1. **YouTube** — 6-10 searches across the matrix ("[topic] 2026", "[topic] mistakes", "[topic] case study", "[topic] for [avatar]", "how to [outcome]"). For top results capture: title, views, channel, subs, age. Calculate views_per_day and compare to the channel's baseline (fetch its videos page when needed). Velocity 1-10 (below channel avg = 1-3, 3-5x = 6-7, 10x+ = 10). Note the content age of top results: old winners = open gap.
2. **Reddit and forums** — pain, "what actually works", "tried everything nothing works", tool-recommendation threads. Capture upvotes (demand signal), repeated unanswered questions (gaps), and verbatim language. Access Reddit via **Agent Reach** (see `references/mining.md` for commands and the doctor-check/fallback rule) — generic search can't reach it.
3. **X and LinkedIn** — viral posts, hot takes, debates, emerging terminology nobody else uses yet. For Nihar's market, LinkedIn and X are where Indian coaches and consultants argue publicly; debates are content opportunities. Access both via **Agent Reach**; LinkedIn's tools are profile/company/job lookup (good for the Key Voices pass below), not discussion search.
4. **Trend signals** — is search interest rising, flat, or falling; related rising queries; seasonality.
5. **Short-form** — which formats dominate the topic on reels/TikTok (talking head, screencast, skit); short-form often shows trends 3-6 months before YouTube.
6. **Key voices** — top 5 creators per platform: size, best-performing topic, the gap they miss. Two questions worth answering every run: who dominates text but has no video presence (first-mover opening), and which successful creator wins despite weak quality (low bar to beat).

For Nihar specifically, always include India-market qualifiers in at least a third of queries ("for Indian coaches", "in India", INR pricing terms), since global results overstate supply for his actual market.

## Opportunity scoring

Per sub-angle or idea:
- **Demand (1-10):** search/view volume, thread activity, conversation volume.
- **Supply (1-10):** number and quality of existing pieces on the exact angle; recency of the best one (old = gap, so low supply score).
- **Velocity (1-10):** growing or declining interest; recent viral content; emerging language.

**Opportunity Score = Demand + Velocity − Supply.** Range −8 to +18. Above +10 is a strong opportunity. Show the working for every score.

## Report format (saved to Intel/YYYY-MM-DD-topic.md)

```markdown
# Intel: <topic>
date, market health (growing/mature/declining) + one-line why

## Platform signals (only platforms actually researched)
## Key voices and the gaps they miss
## Audience language map (verbatim: pain / aspiration / question language)
   → also append the best quotes to voc-messaging.md in RAW/COPY/USE format
## Gap analysis table (angle | demand | supply | velocity | score | why)
## Ranked content ideas (10-15)
   each: proposed title, opportunity score, funnel position (TOF/MOF/BOF),
   hook direction (fear/curiosity/transformation/proof/contrarian),
   why it wins (specific data point), best format
## Top 3 if only 3 get made
## Differentiation playbook: what everyone does / what nobody does /
   the contrarian angle / the underserved audience / the format opportunity
```

## Light run (YOUTUBE supply check)

3-4 YouTube searches on the chosen angle only. Capture top results' age, quality, and shared pattern. Output one differentiation line for the spine plus a per-title opportunity note. No report file; note findings in the spine itself.
