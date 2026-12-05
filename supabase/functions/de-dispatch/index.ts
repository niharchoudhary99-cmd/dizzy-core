// Cloud dispatcher (pg_cron every 5 min). When Dizzy runs in the cloud (bot_state runner = cloud):
// if work is waiting and no cloud run is going, start one Claude Code cloud session through the routine
// "fire" API. One run at a time; the same unchanged work is retried at most once an hour.
// Auth: x-de-key (cron key).
import { checkKey, log, secret, sql, telegram } from "../_shared/lib.ts";

const json = (o: unknown, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json" } });
// Liveness (2026-12-01): runs can honestly take 2 h (a 33-min call to transcribe, renders), so a fixed 75-min cut-off
// started duplicate runs next to live ones and burned through his Claude usage limit. Now each run proves it is working
// (cloud/heartbeat.sh -> de-api cloud beat every 4 min while its log or a render is active).
const QUIET_MS = 25 * 60e3;       // no sign of work for this long = the run stopped (usage limit, crash, ended early)
const START_MS = 12 * 60e3;       // fired but never reported "start" = it couldn't start (usually the usage limit)
const BACKOFF_MS = 30 * 60e3;     // after a run that couldn't start, wait this long before firing again
const MAX_MS = 6 * 3600e3;        // hard cap for one run
const RETRY_MS = 60 * 60e3;       // same work, same signature: first retry after an hour...
const RETRY_CAP_MS = 12 * 3600e3; // ...then 2 h, 4 h, 8 h, 12 h (2026-12-02 audit: stuck work fired a run every hour forever)

async function state(k: string) {
  const [r] = await sql`select v, at from de.bot_state where k = ${k}`;
  return r ?? null;
}
const setState = (k: string, v: unknown) =>
  sql`insert into de.bot_state (k, v) values (${k}, ${sql.json(v as any)}) on conflict (k) do update set v = excluded.v, at = now()`;

async function driveInbox(): Promise<string[]> {
  try {
    const g = JSON.parse(await secret("google"));
    if (!g.inbox) return [];
    const t = await fetch("https://oauth2.googleapis.com/token", { method: "POST", body: new URLSearchParams({
      client_id: g.client_id, client_secret: g.client_secret, refresh_token: g.refresh_token, grant_type: "refresh_token" }) });
    const tok = (await t.json()).access_token;
    // anything dropped counts: files of any type and whole folders (a folder = one video + its assets)
    const q = new URLSearchParams({ q: `'${g.inbox}' in parents and trashed=false`,
      fields: "files(id,name)", pageSize: "50" });
    const r = await fetch(`https://www.googleapis.com/drive/v3/files?${q}`, { headers: { Authorization: `Bearer ${tok}` } });
    return ((await r.json()).files ?? []).map((f: any) => f.name).filter((n: string) => !n.startsWith("_")); // "_Waiting for Nihar" = parked
  } catch (e) {
    console.error("drive check failed", e);
    return [];
  }
}

function weeklyJobDue(last: any) {
  const now = new Date();
  const ist = new Date(now.getTime() + 5.5 * 3600e3);
  const sundayMorning = ist.getUTCDay() === 0 && ist.getUTCHours() >= 8;
  return sundayMorning && (!last || now.getTime() - new Date(last.at).getTime() > 6 * 86400e3);
}

// Daily volume (Nihar, 2026-11-28): once a day, if the next 3 days have empty slots that waiting drafts don't cover,
// start a "fill" run that turns his unused inputs (and the vault) into drafts for them.
async function fillNeed() {
  const gaps = await sql`select kind, count(*) filter (where not filled)::int empty from de.slot_gaps(3)
    where kind in ('trial_reel','carousel','story','newsletter') group by kind`;
  // a piece stuck in "changes requested" for over a day isn't covering its slot (2026-12-02: story #57 sat there 4 days
  // and blocked every story fill), so only fresh ones count as waiting
  const wait = await sql`select kind, count(*)::int n from de.posts where status = 'draft'
    or (status = 'changes_requested' and updated_at > now() - interval '24 hours') group by kind`;
  const w = Object.fromEntries(wait.map((r: any) => [r.kind, r.n]));
  return gaps.map((g: any) => ({ kind: g.kind, n: Math.max(0, g.empty - (w[g.kind] ?? 0)) })).filter((g: any) => g.n > 0);
}
function fillDue(last: any) {
  const ist = new Date(Date.now() + 5.5 * 3600e3);
  return ist.getUTCHours() >= 7 && (!last || Date.now() - new Date(last.at).getTime() > 20 * 3600e3);
}

// The daily ads read is NOT dispatched from here: the lighter routine "Dizzy ads daily" (cloud/ADS.md, 09:00 IST) does
// it. Until 2026-12-02 both ran, so Nihar got two ads reads a day and a full bootstrap ran just for the second one.

async function tick() {
  const runner = await state("runner");
  if (runner?.v?.mode !== "cloud") return { skip: "runner is mac" };

  const run = await state("cloud_run");
  let prevFails = 0;
  if (run?.v?.status === "running") {
    const now = Date.now();
    const fired = new Date(run.at).getTime();   // set when fired; start/beat/done merge into v without moving it
    // a run on older code (or started by hand) has no started_at: fall back to its "cloud run running" event
    const [ev] = await sql`select max(at) t from de.events where message like 'cloud run running%' and at >= ${new Date(fired - 60e3)}`;
    const started = run.v.started_at ? new Date(run.v.started_at).getTime() : ev?.t ? new Date(ev.t).getTime() : 0;
    const beat = run.v.beat_at ? new Date(run.v.beat_at).getTime() : started;
    if (!started) {
      if (now - fired < START_MS) return { busy: "starting" };
      const fails = Number(run.v.start_fails ?? 0) + 1;
      await setState("cloud_run", { status: "start_failed", start_fails: fails, work: run.v.work ?? [] });
      await log(null, "warn", `cloud run never started (${fails} in a row); next try in 30 min`);
      if (fails === 1) await telegram("⏸ Dizzy's cloud run couldn't start, most likely because your Claude usage limit is used up for now. Nothing is lost: I try again every 30 min and pick up everything that's waiting.");
      return { start_failed: fails };
    }
    if (now - beat < QUIET_MS && now - started < MAX_MS) return { busy: true };
    await telegram(now - started >= MAX_MS
      ? "⚠️ The last cloud run has been going for 6 hours, so I'm starting a fresh one for whatever is still waiting."
      : "⚠️ The last cloud run stopped mid-way (no sign of work for 25 min, usually the Claude usage limit). Starting a fresh one for whatever is still waiting.");
    await log(null, "warn", `cloud run quiet since ${new Date(beat).toISOString()}; re-dispatching`);
  } else if (run?.v?.status === "start_failed") {
    if (Date.now() - new Date(run.at).getTime() < BACKOFF_MS) return { backoff: true };
    prevFails = Number(run.v.start_fails ?? 0);
  }

  // pulled videos are raw takes (tracked in the repo's state/takes.json), so they don't count as waiting inbox work
  // "deferred" (2026-12-02) = a run started it but couldn't finish: it is waiting work like a new item
  // an edit note's own inbox row is counted once, as its edit request (2026-12-02 audit)
  const inbox = await sql`select id, type, status, closed_at from de.inbox i where (status in ('new', 'deferred') or (status = 'pulled' and type <> 'video'))
    and not exists (select 1 from de.edit_requests e where e.inbox_id = i.id) order by id`;
  const deferred = inbox.filter((r: any) => r.status === "deferred");
  const picked = await sql`select id from de.idea_batches where status in ('picked','banked') order by id`;
  const edits = await sql`select id from de.edit_requests where status = 'open' order by id`;
  const yt = await sql`select id from de.posts where platform = 'youtube' and status = 'approved' order by id`;
  const lost = await sql`select id from de.posts where status = 'failed' and options->>'needs_rerender' = 'true' order by id`;
  const footage = await driveInbox();
  const research = weeklyJobDue(await state("last_research"));
  const fill = fillDue(await state("last_fill")) ? await fillNeed() : [];
  const work = { inbox: inbox.map((r: any) => r.id), ideas: picked.map((r: any) => r.id), edits: edits.map((r: any) => r.id),
    youtube: yt.map((r: any) => r.id), footage, research, fill: fill.length > 0, lost: lost.map((r: any) => r.id) };
  const any = work.inbox.length || work.ideas.length || work.edits.length || work.youtube.length || footage.length || research || work.fill || work.lost.length;
  if (!any) return { idle: true };

  const sig = JSON.stringify(work);
  const last = await state("dispatch_sig");
  // a run that finished with "partial: N raw takes left" (4 takes per run) gets the next batch straight away
  // a run that deferred work gets the next run straight away (once: items deferred since the last fire; otherwise hourly)
  const freshDefer = deferred.some((r: any) => r.closed_at && (!last || new Date(r.closed_at) > new Date(last.at)));
  const partial = (run?.v?.status === "done" && String(run?.v?.note ?? "").startsWith("partial")) || freshDefer;
  // the same unchanged work again: a run already tried it and it is still there (a file it can't read, a lost post with
  // no raw take...). Back off 1 h, 2 h, 4 h, 8 h, then every 12 h, and tell Nihar once on the 3rd try.
  const same = last?.v?.sig === sig;
  const tries = same ? Number(last?.v?.n ?? 1) : 0;
  const wait = Math.min(RETRY_MS * 2 ** Math.max(0, tries - 1), RETRY_CAP_MS);
  if (!partial && !prevFails && same && Date.now() - new Date(last.at).getTime() < wait && run?.v?.status !== "running") {
    return { waiting: `same work already attempted ${tries}x; next try in ${Math.round((wait - (Date.now() - new Date(last.at).getTime())) / 60e3)} min` };
  }

  const { id, token } = JSON.parse(await secret("routine"));
  const bits: string[] = [];
  if (work.inbox.length) bits.push(`inbox ${work.inbox.map((i: any) => "#" + i).join(", ")}`);
  if (work.ideas.length) bits.push(`${work.ideas.length} idea list(s)`);
  if (work.edits.length) bits.push(`${work.edits.length} edit request(s)`);
  if (work.youtube.length) bits.push(`${work.youtube.length} YouTube upload(s)`);
  if (footage.length) bits.push(`${footage.length} item(s) in Drive › Dizzy › 00 Drop Here`);
  if (work.lost.length) bits.push(`re-edit ${work.lost.length} approved post(s) whose files were lost (${work.lost.map((i: any) => "#" + i).join(", ")})`);
  if (research) bits.push("weekly research + library tagging");
  if (work.fill) bits.push(`fill empty slots (next 3 days: ${fill.map((g: any) => `${g.n} ${g.kind.replace("_", " ")}`).join(", ")})`);
  const jobs = [research ? "research, tagging" : "", work.fill ? "fill" : ""].filter(Boolean).join(", ");
  const text = `Waiting work: ${bits.join("; ")}.${jobs ? ` Scheduled jobs: ${jobs}.` : ""}\nFollow cloud/RUN.md.`;
  const r = await fetch(`https://api.anthropic.com/v1/claude_code/routines/${id}/fire`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "anthropic-version": "2026-10-21", "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    await log(null, "error", `routine fire failed ${r.status}: ${JSON.stringify(body).slice(0, 300)}`);
    if (r.status !== 429) await telegram(`⚠️ Couldn't start a cloud run (${r.status}). I'll retry in 5 min.`);
    return { fire_failed: r.status };
  }
  await setState("cloud_run", { status: "running", session: body.claude_code_session_url ?? null, work: bits,
                                ...(prevFails ? { start_fails: prevFails } : {}) });
  const n = same && !partial ? tries + 1 : 1;
  await setState("dispatch_sig", { sig, n });
  if (n === 3) await telegram(`🔁 Dizzy has tried the same waiting work 3 times and it's still there: ${bits.join("; ")}. I'll keep retrying less often (up to every 12 h). If something here needs you (a file I can't open, a take I can't find), tell me or remove it from 00 Drop Here.`);
  if (research) await setState("last_research", { fired: true });
  if (work.fill) await setState("last_fill", { fill });
  const heavy = work.ideas.length || footage.length || work.edits.length || inbox.some((i: any) => ["voice", "audio", "video"].includes(i.type));
  // only ping him for work he started; background jobs (uploads, research, filling slots) report when they produce something
  const his = !partial && !prevFails && (work.inbox.length || work.ideas.length || work.edits.length || footage.length);
  if (freshDefer) await telegram(`🔁 Picking up where the last run stopped: ${deferred.map((r: any) => "#" + r.id).join(", ")}.`);
  if (his) await telegram(`🧠 On it: ${bits.filter((b) => !b.startsWith("fill") && !b.includes("YouTube") && !b.startsWith("weekly") && !b.startsWith("re-edit")).join(", ")}. Results land in your review queue in about ${heavy ? "15–30" : "3–8"} min.`);
  await log(null, "info", `cloud run fired: ${bits.join("; ")}`);
  return { fired: true, session: body.claude_code_session_url };
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return json({ error: "POST only" }, 405);
  if (!(await checkKey(req))) return json({ error: "unauthorized" }, 401);
  try {
    return json(await tick());
  } catch (e) {
    await log(null, "error", `dispatcher: ${e}`);
    return json({ error: String(e) }, 500);
  }
});
