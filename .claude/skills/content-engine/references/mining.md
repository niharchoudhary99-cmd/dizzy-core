# Mining protocol and the Mirror Rule

Adapted from the Market Copy Miner method. The core law: **the market has already written the copy. The job is to find it and feed it back.** Nihar's avatar has already described his own pain better than any generated line will. This file governs both the MINE command and every hook, headline, and subject line the engine writes.

## The Mirror Rule (non-negotiable)

A COPY VERSION stays as close to its RAW quote as possible. Only two changes are allowed:
1. Shift first person to second person ("I" → "you").
2. Break one long sentence into two for rhythm.

Nothing else. Forbidden: adding words, images, or ideas not in the raw; inventing metaphors; editorializing; making it "better"; extending it by even one sentence.

**The test:** every word in the copy version must trace back to a word in the raw. If a word was added, delete it.

- Raw: "I'm spending 40k a month on ads and closing maybe one client" → "You're spending 40k a month on ads and closing maybe one client."
- WRONG: adding "while your competitors laugh" when nobody said it. That is editorializing.

## voc-messaging.md entry format

Organize by THEME, not by source. Under each theme:

```markdown
### THEME: <name>
SOURCE: <platform + title, or "sales call, <date/client>">
RAW: "<exact quote, verbatim>"
COPY: <mirrored line per the Mirror Rule>
USE: <where it goes: reel hook, subject line, VSL objection section, "tried everything" block>
```

## The themes (mine against these)

1. **Pain description** — vivid, physical, specific complaints. The 11pm-DM version.
2. **Failed solutions** — what they tried that didn't work: courses bought, agencies hired, funnels copied. Named, with how long and the emotional reaction. Feeds the "I know you've tried everything" sections.
3. **The villain** — who or what they blame: gurus who sold them templates, the algorithm, fake-screenshot coaches, "just post more" advice. Naming the villain creates the us-vs-them bond.
4. **Collateral damage** — what the problem destroyed beyond revenue: confidence, family time, the gap between who they were when they started and who they've become.
5. **Skepticism** — their exact disbelief language ("another guru", "too good to be true", "show me real results"). Tells you which objections to kill and what proof they will accept.
6. **Workarounds** — the compensating behaviors they invented: manual DM follow-ups at midnight, discounting on calls, chasing every lead personally. Hyper-specific "that's exactly me" moments.
7. **Sunk cost** — money, time, and energy already spent. Naming it proves understanding.
8. **Desire / transformation** — how they describe the after-state in their own words.
8a. **Guru language — the words that installed the false belief** (added 2026-08-18, from Nic Peterson's belief work; see `references/stealth-influence.md` §3). Not how the market describes its pain, but how the *other coaches in the market phrase the advice Nihar disagrees with*, verbatim. "You have to know how they developed their belief. If you're not sure, ask them." A false belief always arrived from somewhere — a course, a YouTube channel, a guru with a catchphrase — and the piece that cracks it has to repeat that phrasing back before disagreeing: "I know they told you this, and here's why I disagree" beats "they're wrong, listen to me." Harvest these in MINE and CALL MINE alongside the pain language, in the same RAW / COPY / USE format, tagged with which guru or source it came from.
9. **Competitive positioning** — what actually worked for them elsewhere, what it cost, how long it took. Not testimonials; intelligence. Yields "Without spending X... Without waiting Y..." positioning lines.

## What makes a quote gold-worthy

Prioritize: visceral or physical metaphors; duration and repetition ("for two years now"); exhaustion with failed solutions; shame, isolation, feeling misunderstood; a breaking point; vivid comparisons that explain the pain to an outsider; sarcasm as coping. Specific quotes produce copy that converts. Generic quotes produce generic copy; skip them.

## Sourcing rules

**Internal first.** Nihar's own sales call transcripts (vault, or Fathom if connected) outrank everything: these are his actual prospects using their actual words about his actual offer. Mine every new sales transcript that lands in the vault.

**External second — mine these named sources, in this order:**
1. **Reddit and niche forums** — relevant subreddits (r/Entrepreneur, r/coaching, r/marketing-adjacent threads, niche Indian-coach communities where they surface). Access via **Agent Reach** (see below), not generic search — Reddit's anonymous JSON endpoints are blocked, so plain WebFetch mostly dead-ends here.
2. **X/Twitter and LinkedIn** — where Indian coaches and consultants argue in public; debates and hot takes are gap-language goldmines. Access via **Agent Reach**.
3. **Facebook groups** — same theme coverage as subreddits, often the highest-signal source for Indian coach communities specifically. Access via **Agent Reach**.
4. **Reviews of the tools and programs his avatar buys** — **Trustpilot, G2, Capterra** (coaching software, CRM, funnel-builder, course-platform reviews), plus Amazon/app-store reviews for any book or app in the niche. 1-star reviews are failure/skepticism language; 5-star reviews are desire/transformation language.
5. **Quora and niche forums** — storytelling-heavy; best for analogies and "how do I explain this to someone who doesn't get it" language.
6. **YouTube comments** under coaching-business videos — raw, niche-specific, emotional.

Never settle for "reviews" or "forums" as a generic target — name the actual platform (Reddit, Twitter/X, Facebook, LinkedIn, Trustpilot, G2, Capterra, Quora) before searching, the way market-copy-miner does, so the search queries land on real pages instead of drifting generic.

## Agent Reach — the internet-access layer

Nihar has Agent Reach installed (`~/.claude/skills/agent-reach/`). It exists specifically to solve the problem this skill has always had: generic search-then-fetch can't cross login walls or anti-bot defenses, so Reddit, Twitter/X, Facebook, Instagram, and LinkedIn were effectively unreachable for VOC mining before. Agent Reach gives real backend access to those platforms. **Use it for them.** For everything else (Trustpilot, G2, Capterra, Quora, general blogs/forums), keep doing search-then-fetch as above, but route it through Agent Reach's own search and reader tools — Exa for search, Jina Reader for fetch — since they are more reliable than generic WebSearch/WebFetch for exactly this job (Exa is built for this; Jina Reader handles JS-heavy pages, including the Quora shells that used to get skipped).

**How the balance works, session to session:** this is not a rigid platform-by-platform rulebook — which sources are worth hitting depends on the angle being mined that session. The rule that doesn't change: authenticated platforms (Reddit, Twitter/X, Facebook, Instagram, LinkedIn) go through Agent Reach; everything else goes through Exa search + Jina Reader fetch. Which of those to actually run, and how many passes, is a judgment call based on where the angle's language is likely to live.

**`agent-reach doctor --json` is a config check, not a live-status check — do not trust its "warn"/`active_backend: null` as "not working."** By design it never executes an actual platform command (to avoid side effects like writing a device-id or triggering a browser-cookie read), so Reddit, Twitter/X, Facebook, Instagram, and LinkedIn will show `warn` even when they work perfectly. Run it once at the start of a session as a config sanity-check, but the real test is just running the mining command itself — if it returns data, the platform is live; if it errors, handle per platform below.

**Commands relevant to this vault's market, verified working directly from this skill's Bash access** (Indian coaches/consultants — skip Agent Reach's China-specific channels: 小红书/Xiaohongshu, B站/Bilibili, V2EX, 雪球, 小宇宙, none of which serve this avatar):

```bash
# Search (replaces generic WebSearch for external mining)
mcporter call 'exa.web_search_exa(query: "query", numResults: 5)'

# General page fetch (replaces generic WebFetch — handles JS shells better, e.g. Quora)
curl -s "https://r.jina.ai/URL"

# Reddit — works directly, no setup, reuses Nihar's logged-in Chrome session.
# Use `search`, not `hot` (hot has returned empty in testing; search is reliable).
opencli reddit search "query" -f yaml

# Facebook groups — works directly, reuses Chrome session.
opencli facebook groups -f yaml
opencli facebook search "query" -f yaml

# Instagram — works directly, reuses Chrome session. Search finds users,
# then read their posts.
opencli instagram search "query" -f yaml
opencli instagram user USERNAME --limit 12 -f yaml

# LinkedIn (profile/company/job lookup, not discussion search — useful for
# key-voice and competitor profiling in INTEL, less so for raw VOC quotes)
mcporter call 'linkedin-scraper.search_people(keyword: "keyword", limit: 10)'
```

**Twitter/X needs one extra step the `twitter` CLI doesn't do for itself.** Cookies saved via `agent-reach configure twitter-cookies` live in `~/.agent-reach/config.yaml`, but the `twitter` binary only reads `TWITTER_AUTH_TOKEN` / `TWITTER_CT0` from the environment — it does not read that file. Pull them in before every `twitter` call in a fresh shell (values are extracted, never echoed or logged):

```bash
export TWITTER_AUTH_TOKEN="$(grep '^twitter_auth_token:' ~/.agent-reach/config.yaml | sed 's/^twitter_auth_token:[[:space:]]*//' | tr -d "\"'")"
export TWITTER_CT0="$(grep '^twitter_ct0:' ~/.agent-reach/config.yaml | sed 's/^twitter_ct0:[[:space:]]*//' | tr -d "\"'")"
twitter feed -n 10
twitter search "query" -n 10   # may be less stable; retry once, then fall back to `twitter feed` / `opencli twitter search` per social.md
```
If this returns `not_authenticated`, the cookies have expired — tell Nihar once, don't loop retrying.

**Fallback rule, per platform, not all-or-nothing.** If one platform errors (expired cookies, Chrome not open, rate limit), don't abandon the mining pass — skip that platform, keep mining the ones that work, and note at the end which one was skipped and why. Never silently substitute a worse source without saying so.

**Declare before using it.** Per Agent Reach's own operating rule: say which platform/backend is being used before running the command (e.g. "using Agent Reach's Reddit backend via OpenCLI"), so Nihar can see where a quote actually came from.

**Read-only, always.** Agent Reach is not for posting, commenting, or liking — mining only. The anonymization rule (never identify a real person by username/handle in public-facing content; strip identifying details when a quote enters `voc-messaging.md`) applies to everything pulled from Reddit, Twitter/X, Facebook, Instagram, and LinkedIn exactly as it applies to Fathom calls in DIG.

**Search-then-fetch, always.** Search finds the page; fetching the page gets the words. Search snippets paraphrase, and paraphrased text breaks the Mirror Rule. Never build a quote from a snippet. Use plain natural-language queries the way a person types ("spending on ads but not closing high ticket clients", "coaching program waste of money review", "is [program] a scam reddit", "[CRM/funnel tool] review trustpilot"); no site: or boolean operators. One rich thread often yields 10+ quotes. Skip pages that return empty or a JavaScript shell that Jina Reader also can't crack.

## How generation uses this file

- **Hooks, headlines, subject lines:** check the relevant theme for a COPY line first. Mirrored beats invented.
- **Reel pain beats:** open with a RAW-derived line whenever one fits the angle.
- **VSL:** the failed-solutions, skepticism, and sunk-cost themes ARE the objection-handling sections. Write them from the file, not from imagination.
- **Empathy blocks:** stitch real phrases together; never paraphrase them upward into marketing language.
