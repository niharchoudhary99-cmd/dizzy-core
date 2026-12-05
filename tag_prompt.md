# Distribution Engine — library tagging run (headless)

Nobody is watching this session. Tag Nihar's media so the editor picks B-roll that FITS the line it covers (2026-11-28: random cutaways were his #1 complaint; one-thumbnail tags had marked a 28-minute talking-head take as "empty cafe corner").

1. `cd ~/Documents/distribution-engine`. Make a list of untagged catalog items (`library/catalog.json`, no `mood` field yet or `tags` empty) as JSON `[{"id","name","type","seconds"}]`, then `python3 -I frames.py strips <list.json> work/tagging --jobs 8`. Each video gets ONE strip of 6 frames spread evenly across the clip (left → right = start → end; the frame times are in `work/tagging/manifest.json` as `times`). Images get the image itself.
2. Read every strip and write one entry per item:
   ```json
   {"id": "...",
    "kind": "broll | talking_head | screen_recording | testimonial_video | proof_screenshot | ad_creative | portrait | other",
    "category": "Work & Laptop | Cafe & Lifestyle | Travel & Outdoors | City & Night | Calls & Team | Events & Stage | Gym & Health | Home | Screen Recordings | Other",
    "usable_as_broll": true,
    "description": "what happens across the whole clip, one or two plain sentences",
    "tags": ["laptop", "typing", "cafe", "window", "close-up", "white-tee", "vertical"],
    "mood": ["focused", "calm"],
    "ideas": ["hard-work", "focus", "content-creation"],
    "segments": [{"start": 0, "end": 14, "shows": "typing close-up", "usable": true},
                 {"start": 14, "end": 27, "shows": "he turns and talks to camera", "usable": false}],
    "avoid": ["shaky"],
    "quality": 4,
    "name": "Cafe · typing on laptop, white tee · vertical 27s.MP4"}
   ```
   - `kind`: talking_head = he (or anyone) talks to camera for most of it, even if one frame looks empty. Those are NEVER `usable_as_broll`.
   - `mood` (1-3): calm, focused, energetic, hustle, stressed, frustrated, tired, happy, excited, celebrating, confident, reflective, relaxed, playful.
   - `ideas` (2-6): what a script line could be about for this shot to fit: hard-work, focus, discipline, night-grind, morning-routine, overwhelm, waiting, dependence, manual-work, freedom, travel-lifestyle, success, money, growth, sales-call, team, coaching, learning, content-creation, scrolling-phone, decision, thinking, celebration, health, family, city-life.
   - `segments`: from the 6 frames, which stretches are clean cutaway and what each shows (use the frame times; a segment runs between frame midpoints). `usable: false` for talking to camera, other people's faces in focus, text on screen, black/blurry parts.
   - `avoid`: shaky, blurry, dark, talking-to-camera, others-faces, text-on-screen, logo-or-brand.
   - `quality` 1-5 (sharp, well lit, steady, flattering = 5).
   - `name`: `<Category short> · <what it shows> · <orientation> <seconds>s<ext>` (keep the original extension).
   - Proof screenshots: also `result` (the headline number), `strength` 1-5, `proof_category`; never a client's personal details.
   - Unreadable/empty strip → `"tags": ["untaggable"]`.
3. Save all entries to `work/tagging/tags.json` and run `python3 -I drive.py set-tags work/tagging/tags.json` (it merges every field into the catalog).
4. Delete `work/tagging/` afterwards. Don't message Nihar on Telegram for tagging runs.
