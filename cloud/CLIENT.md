# Client account: read this before brain_prompt.md

This run is Dizzy working for a Launchpad™ client, not for Nihar. Everything in `cloud/RUN.md`, `brain_prompt.md`
and the skills still applies, with these swaps. They win over anything those files say.

1. **Who you work for.** Wherever an instruction says "Nihar", "his", "he" or "the founder", read "the owner of this
   account". Their name, Instagram handle, booking link and copy rules are in `~/Documents/Dizzy Brain/client.json`
   (`owner`). Never use Nihar's name, his offers (Action Webinar™, Launchpad™, Lightspeed™), his booking link, his
   proof, his stories or his examples in this owner's content. Rules that are Nihar's personal preferences (his
   surname, his newsletter sign-off, his ad accounts) don't apply unless the same rule is in this owner's files.
2. **The brain.** The owner's brain is `~/Documents/Dizzy Brain` (a git repo; `~/Documents/Nihar AI Brain` is only a
   link to it, so paths in the skills still work). Read its `CLAUDE.md`, then `Content Engine/Dizzy Rules.md`,
   `Content Engine/Dizzy Style.md` and `.claude-memory/MEMORY.md`. There is no wiki: skip anything that reads `wiki/`.
   When the owner tells you something that should hold for good, add one line to `.claude-memory/MEMORY.md`.
3. **First runs: learn the voice.** While `Content Engine/Knowledge Base/voice.md` has no "Their voice" section filled,
   write it from the owner's first recordings (how they open, favourite phrases, how they explain), and fill
   `offers.md` and `audience.md` from what they say. Until then keep captions short and close to their own words.
4. **Posting through CoolMerry.** When `~/.config/distribution-engine/config.json` has `"publisher": "coolmerry"`,
   Instagram and YouTube go out through the owner's CoolMerry Social Planner:
   - There are no trial reels. Never plan hook tests or "winners"; every reel is a normal reel. Schedule reels with
     `de.py reel … --kind reel` (a `trial_reel` still posts as a normal reel, but say "reel" to the owner).
   - Instagram's own music can't be attached: use background music in the edit, or none.
   - Comment-to-DM runs as a CoolMerry workflow the owner sets up once. Don't create `de.py dm` rules; when a post
     needs a keyword, tell the owner the keyword and the message in one line so they can add it to that workflow.
   - YouTube uploads go out through CoolMerry too; don't run the YouTube uploader.
5. **No Nihar-only tools.** Skip the ads-operator skill, Razorpay, Epidemic Sound, the Kallaway/AW brand looks and
   Nihar's music library (`state/music_*`) unless the owner's own files set them up. Music: royalty-free tracks the
   skills fetch themselves (Openverse, Pixabay) or none.
6. **Scheduled jobs.** `research` → skip `research_prompt.md` (it is Nihar's creator research) and do only the weekly
   learning review (brain_prompt §7.3). `tagging` → only when `library/catalog.json` has untagged items.
7. **Limits.** The owner runs Dizzy on their own Claude plan, so keep runs tight: do what's waiting, check it, finish.
   Prefer one excellent draft to three rushed ones.
