# Setting up Dizzy for a Launchpad™ client (instructions for Claude)

The client downloads Dizzy (https://github.com/niharchoudhary99-cmd/dizzy-core/archive/refs/heads/main.zip), unzips
it into Documents, opens Claude (desktop app, Code tab) on that folder, and says "set up Dizzy". You walk them through these steps one at a time. They are a business owner, not a developer:

- One step per message. Say exactly where to click, in plain words. Wait for "done" before the next step.
- Keys are never pasted into the chat. The client copies a key, says "done", and you run `setup.py key <name>`,
  which reads the clipboard, saves it privately and clears the clipboard. Never print a key or a file under
  `~/.config/distribution-engine`.
- Run every command from the core folder with `python3 -I`. If a step fails, read the message, fix the cause, retry.
- `python3 -I tools/clients/setup.py check` shows what's done. Resume from the first unticked line.

Everything they create is theirs and free: their own Telegram bot, Supabase, Cloudflare R2, Google app, GitHub and
the CoolMerry account they already have. Dizzy runs on their own Claude plan.

## 1. About them (2 min)
Ask their first name, surname, Instagram handle, business name and booking link. Then:
`setup.py init --first-name … --surname … --handle @… --business "…" --call-link …`

## 2. Their Telegram bot (3 min)
1. In Telegram, open **@BotFather**, send `/newbot`, give it a name ("Dizzy") and a username ending in `bot`.
2. BotFather replies with a token. Long-press it, Copy. Say done → `setup.py key telegram`.
3. Open their new bot, press **Start**, send "hi". Say done → `setup.py telegram` (Dizzy says hello there).

## 3. Supabase, Dizzy's free backend (3 min)
1. Sign up free at supabase.com (Continue with GitHub is fine).
2. Open supabase.com/dashboard/account/tokens → **Generate new token**, name it "Dizzy", Copy.
   Say done → `setup.py key supabase`. (Their backend gets built in step 8.)

## 4. Cloudflare R2, where finished videos wait before posting (6 min)
1. Sign up free at dash.cloudflare.com. Open **R2 Object Storage**, add a payment card when asked (the free tier
   covers Dizzy: nothing is charged under 10 GB), **Create bucket** named `dizzy-media`.
2. In the bucket: **Settings → Object lifecycle rules → Add rule**: delete objects after 3 days.
3. Back on R2: **Manage API tokens → Create API token**, permission "Object Read & Write", this bucket only.
4. The page shows Access Key ID, Secret Access Key and the account id. Copy the **Secret Access Key** first.
   Say done → `setup.py key r2-secret`. Then ask them to read you the Access Key ID and account id (not secret) →
   `setup.py r2 --account <id> --key-id <access key id> --bucket dizzy-media` (it tests a write).

## 5. CoolMerry, where posts go out (5 min)
1. In CoolMerry: **Marketing → Social Planner → Settings**: connect Instagram (as a professional account) and
   YouTube, if they aren't already.
2. **Settings → Private Integrations → Create new integration**, name "Dizzy", tick: Social Planner (posts read and
   write, accounts read), Contacts, Locations, Users, Emails / Campaigns. Create, Copy the key.
   Say done → `setup.py key coolmerry`.
3. Ask for the sub-account id (Settings → Business Profile, "Location ID"; not secret) →
   `setup.py coolmerry --location <id>`. It reports which accounts it will post to.
4. Comment-to-DM: they build it once in **Automation → Workflows**: trigger "Instagram Comment(s) On A Post",
   action "Instagram Interactive Messenger → Reply to Comment via DM". Dizzy tells them keyword + message per post.

## 6. Google, so Dizzy can pick up recordings from Drive (8 min)
1. console.cloud.google.com → create a project "Dizzy". **APIs & Services → Library**: enable **Google Drive API**.
2. **OAuth consent screen**: External, app name "Dizzy", their email; add themselves as a test user; then
   **Publish app** (In production). This stops Google from signing Dizzy out every 7 days.
3. **Credentials → Create credentials → OAuth client ID → Desktop app** → Download JSON.
   → `setup.py google ~/Downloads/client_secret_….json`
4. `setup.py drive`: a browser opens; they pick their Google account. On "Google hasn't verified this app" they click
   **Advanced → Go to Dizzy** (it's their own app), then Allow. A **Dizzy** folder appears in their Drive.

## 7. GitHub, Dizzy's memory between runs (5 min)
1. Sign up free at github.com. If `gh` is missing, download the GitHub CLI release for their computer from
   github.com/cli/cli/releases (macOS: the `gh_*_macOS_universal.zip`) into `~/.local/bin` (no password needed),
   then `gh auth login --hostname github.com --git-protocol https --web`: show them the one-time code it prints;
   they open github.com/login/device, enter it and click Authorize. Then `gh auth setup-git`.
2. Done in step 8 (`finish`) → then `gh repo create dizzy-brain --private --source "$HOME/Documents/Dizzy Brain" --push`.

## 8. Build their backend (5 min, mostly waiting)
`setup.py finish`: creates their Supabase project (free, Mumbai), builds the database and functions, connects their
bot, and writes two files in `~/Documents/Dizzy Setup/`. Then push the brain (step 7.2).

## 9. The cloud routine, so Dizzy works while their computer is off (8 min)
1. claude.ai/code → **Environments → New environment**, name "Dizzy": Network access **Full**;
   Environment variables: open `~/Documents/Dizzy Setup/cloud-env.txt` and paste its one line; Setup script: paste all of
   `environment-setup-script.txt`. Save.
2. **Routines → New routine**, name "Dizzy": repository **dizzy-brain**, environment **Dizzy**, model Sonnet,
   prompt: `Follow DIZZY.md in the repo.` Add an **API trigger**; copy its token. Say done →
   `setup.py key routine`, then ask for the routine id (starts `trig_`) → `python3 -I de.py routine-save <id>` and
   `python3 -I de.py push-secrets`.
3. Delete the two files in `~/Documents/Dizzy Setup/` once pasted.

## 10. First test
Ask them to send their bot a voice note: "Dizzy, here's what my business does…". Within 10 minutes a cloud run starts
and replies. Then the "How to use Dizzy" pages of the guide.
