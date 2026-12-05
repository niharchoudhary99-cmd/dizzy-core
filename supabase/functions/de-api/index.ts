// Distribution Engine API for the Mac (auth: x-de-key).
// actions: set-secret, enqueue, list, cancel, events, dm-* (comment-to-DM)
import { checkKey, keyInUse, log, r2Delete, secret, showNextCard, sql } from "../_shared/lib.ts";

// A cancelled draft's Telegram preview: strip its buttons and label it, so a replaced draft can't be mistaken for the live one.
async function markPreviewCancelled(id: number, messageId: number) {
  try {
    const tok = await secret("telegram_token");
    const chat = await secret("telegram_chat_id");
    const call = (m: string, body: unknown) => fetch(`https://api.telegram.org/bot${tok}/${m}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((r) => r.json());
    const note = `❌ #${id} cancelled (replaced or withdrawn). Ignore this one.`;
    const base = { chat_id: chat, message_id: messageId, reply_markup: { inline_keyboard: [] } };
    const r = await call("editMessageCaption", { ...base, caption: note });
    if (!r.ok) {
      const t = await call("editMessageText", { ...base, text: note });
      if (!t.ok) await call("editMessageReplyMarkup", base);
    }
  } catch (e) {
    console.error("preview mark failed", e);
  }
}

const json = (o: unknown, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json" } });
const KINDS: Record<string, string[]> = {
  instagram: ["reel", "trial_reel", "carousel", "story"],
  youtube: ["short", "long"],
  email: ["newsletter"],
};

Deno.serve(async (req) => {
  if (req.method !== "POST") return json({ error: "POST only" }, 405);
  if (!(await checkKey(req))) return json({ error: "unauthorized" }, 401);
  const b = await req.json().catch(() => ({}));
  try {
    switch (b.action) {
      case "set-secret": {
        await sql`select public.de_set_secret(${String(b.name)}, ${String(b.value)})`;
        return json({ saved: b.name });
      }
      case "enqueue": {
        if (!KINDS[b.platform]?.includes(b.kind)) return json({ error: "bad platform/kind" }, 400);
        const at = new Date(b.scheduled_at);
        if (isNaN(at.getTime())) return json({ error: "bad scheduled_at" }, 400);
        const media = Array.isArray(b.media) ? b.media : [];
        if (b.platform === "instagram" && !media.length) return json({ error: "media required" }, 400);
        if (b.kind === "carousel" && (media.length < 2 || media.length > 10)) return json({ error: "carousel needs 2-10 items" }, 400);
        const status = b.status === "draft" ? "draft" : b.platform === "youtube" && b.platform_media_id ? "scheduled_native" : "approved";
        const [row] = await sql`insert into de.posts
          (platform, kind, status, scheduled_at, caption, media, options, dry_run, idea_slug, label, platform_media_id, permalink)
          values (${b.platform}, ${b.kind}, ${status}, ${at}, ${b.caption ?? null}, ${sql.json(media)},
                  ${sql.json(b.options ?? {})}, ${!!b.dry_run}, ${b.idea_slug ?? null}, ${b.label ?? null},
                  ${b.platform_media_id ?? null}, ${b.permalink ?? null})
          returning id, status, scheduled_at`;
        await log(row.id, "info", `queued ${b.platform} ${b.kind} for ${at.toISOString()}${b.dry_run ? " (dry run)" : ""}`);
        const dm = b.options?.dm;
        if (dm?.dm_text && b.platform === "instagram") { // comment-to-DM goes live when this post is published
          await sql`insert into de.dm_rules (post_id, label, keywords, dm_text, link_url, follow_gate, trigger)
            values (${row.id}, ${b.label ?? `post #${row.id}`}, ${dm.keywords ?? []}, ${dm.dm_text}, ${dm.link_url ?? null}, ${!!dm.follow_gate},
                    ${b.kind === "story" || dm.trigger === "dm" ? "dm" : "comment"})`;
        }
        return json(row);
      }
      case "list": {
        const rows = await sql`select id, platform, kind, status, scheduled_at, label, dry_run, permalink, last_error
          from de.posts where scheduled_at > now() - interval '3 days' or status in ('approved','processing')
          order by scheduled_at limit ${Number(b.limit ?? 50)}`;
        return json(rows);
      }
      case "cancel": {
        let rows = await sql`update de.posts set status = 'cancelled'
          where id = ${Number(b.id)} and status in ('approved','draft','changes_requested') returning id, media, tg_preview_message_id`;
        const fresh = rows.length > 0;
        if (!fresh) rows = await sql`select id, media, tg_preview_message_id from de.posts where id = ${Number(b.id)} and status = 'cancelled'`;
        if (rows.length) {
          if (fresh) await log(rows[0].id, "info", "cancelled");
          if (rows[0].tg_preview_message_id) await markPreviewCancelled(rows[0].id, Number(rows[0].tg_preview_message_id));
        }
        if (rows.length) {
          const [cur] = await sql`select v from de.bot_state where k = 'card'`;
          if (cur?.v?.post_id && Number(cur.v.post_id) === rows[0].id) await showNextCard();
        }
        return json(rows.length ? { cancelled: rows[0].id, media: rows[0].media } : { error: "not cancellable (already processing or done)" });
      }
      case "card-ready": { // a draft (or a whole reel family) was queued for review: show it if nothing else is on screen
        return json(await showNextCard());
      }
      case "family-set": { // group drafts into one reel family: ids in order A, B, C…; hooks = spoken hook lines
        const ids = (b.ids ?? []).map(Number);
        const letters = "ABCDEFGH";
        for (const [i, pid] of ids.entries()) {
          await sql`update de.posts set options = options || ${sql.json({ family: ids[0], variant: letters[i],
            ...(b.hooks?.[i] ? { hook: String(b.hooks[i]).slice(0, 200) } : {}) })} where id = ${pid}`;
        }
        return json({ family: ids[0], n: ids.length });
      }
      case "key-in-use": {
        return json({ in_use: await keyInUse(String(b.key), Number(b.id ?? 0)) });
      }
      case "secret-get": { // cloud runs: keys added after DE_SECRETS_B64 was pasted (allowlist only)
        if (!["gemini", "youtube", "google", "epidemic", "meta_ads", "razorpay"].includes(String(b.name))) return json({ error: "not allowed" }, 403);
        return json({ value: await secret(String(b.name)) });
      }
      case "state-get": { // small shared state for tools (allowlisted keys): music rotation
        if (!["music_uses", "orion_jobs"].includes(String(b.k))) return json({ error: "not allowed" }, 403);
        const [r] = await sql`select v from de.bot_state where k = ${String(b.k)}`;
        return json({ v: r?.v ?? null });
      }
      case "state-set": {
        if (!["music_uses", "orion_jobs"].includes(String(b.k))) return json({ error: "not allowed" }, 403);
        await sql`insert into de.bot_state (k, v) values (${String(b.k)}, ${sql.json(b.v ?? null)})
          on conflict (k) do update set v = excluded.v, at = now()`;
        return json({ ok: true });
      }
      case "lost-list": { // posts whose file was lost before posting (needs_rerender): what Dizzy must re-edit
        return json(await sql`select id, kind, status, label, caption, options->>'hook' hook, options->>'family' family,
            options->>'variant' variant, options->'source_files' source_files, options->>'text_hook' text_hook
          from de.posts where options->>'needs_rerender' = 'true' and status = 'failed' order by id`);
      }
      case "set-media": { // a re-edited file for a post whose file was lost: back in its slot, still approved (no new tap)
        const media = Array.isArray(b.media) ? b.media : [];
        if (!media.length) return json({ error: "media required" }, 400);
        const [r] = await sql`update de.posts set media = ${sql.json(media)}, options = options - 'needs_rerender',
            status = case when status in ('failed','approved') then 'approved' else status end,
            attempts = 0, container_id = null, child_container_ids = null, last_error = null, alerted_at = null,
            scheduled_at = case when status in ('failed','approved') and scheduled_at < now() + interval '15 minutes'
                                then coalesce(de.next_slot(platform, kind), now() + interval '1 hour') else scheduled_at end
          where id = ${Number(b.id)} returning id, status, scheduled_at`;
        if (r) await log(r.id, "info", `media replaced (re-edit); ${r.status} for ${new Date(r.scheduled_at).toISOString()}`);
        return json(r ?? { error: "no such post" });
      }
      case "family-status": { // the OrionEdits premium lane: is this reel family still waiting for review?
        const rows = await sql`select id, status, options->>'variant' variant, options->>'hook' hook, media, label, caption
          from de.posts where options->>'family' = ${String(b.family)} order by options->>'variant', id`;
        return json(rows);
      }
      case "learn-stats": { // Dizzy's weekly learning review (SQL in de.learn_stats)
        const [r] = await sql`select de.learn_stats(${Math.min(Number(b.days ?? 7), 60)}::int) s`;
        return json(r.s);
      }
      case "gaps": { // the next N days of slots: which are empty, plus what is waiting for review / being made
        const days = Math.min(Number(b.days ?? 3), 14);
        const slots = await sql`select * from de.slot_gaps(${days})`;
        const waiting = await sql`select kind, count(*)::int n from de.posts where status in ('draft','changes_requested') group by kind`;
        return json({ slots, waiting });
      }
      case "set-preview": {
        await sql`update de.posts set tg_preview_message_id = ${Number(b.message_id)} where id = ${Number(b.id)}`;
        return json({ ok: true });
      }
      case "heartbeat": {
        await sql`insert into de.bot_state (k, v) values ('mac_seen', ${sql.json({ host: b.host ?? "mac" })})
          on conflict (k) do update set v = excluded.v, at = now()`;
        return json({ ok: true });
      }
      case "inbox-new": {
        const rows = await sql`select * from de.inbox where status = 'new' order by id limit 50`;
        return json(rows);
      }
      case "inbox-mark": {
        // 2026-12-02: a run closed #48 ("re-edit an AW ad") after only PROMISING the draft, and nothing ever came back to it.
        // Closing now needs an outcome (answered / delivered #ids / filed / ignored); unfinished work is "deferred",
        // which the dispatcher treats as waiting work.
        const st = String(b.status);
        const ids = (b.ids ?? []).map(Number);
        if (st === "processed" && !b.outcome) {
          return json({ error: "closing needs an outcome: de.py done inbox N --answered | --delivered <post ids> | --filed. Not finished? de.py defer inbox N --plan \"<plan>\"" }, 400);
        }
        if (st === "deferred") {
          const [r] = await sql`select max(defers) d from de.inbox where id = any(${ids})`;
          if (Number(r?.d ?? 0) >= 2) return json({ error: "already deferred twice: do the work in this run, or tell Nihar in one line what blocks it (de.py say) and close it --answered" }, 400);
        }
        await sql`update de.inbox set status = ${st}, pulled_at = coalesce(pulled_at, now()),
          outcome = coalesce(${b.outcome ?? null}, outcome),
          closed_at = case when ${st} in ('processed', 'ignored', 'deferred') then now() else closed_at end,
          defers = defers + case when ${st} = 'deferred' then 1 else 0 end
          where id = any(${ids})`;
        return json({ ok: true });
      }
      case "promise-check": {
        // finish.sh backstop: items closed as "answered" in the last 6 h whose reply (sent up to 5 min after closing)
        // promises a draft. Promising is not delivering: reopen them as deferred so the dispatcher starts a run.
        const rows = await sql`select i.id from de.inbox i where i.status = 'processed' and i.outcome = 'answered'
          and i.closed_at > now() - interval '6 hours' and exists (select 1 from de.chat c where c.dir = 'out'
            and c.at > i.at and c.at < i.closed_at + interval '5 minutes'
            and c.text ~* '(will land|will be (in|on) your|i''m starting|i am starting|i''ll (send|make|redo|re-?edit|start|build|cut|render|have it)|coming (up|shortly)|next run|working on (it|this))')`;
        const ids = rows.map((r: any) => Number(r.id));
        if (ids.length) {
          await sql`update de.inbox set status = 'deferred', outcome = 'reopened: reply promised a draft that was not delivered', defers = defers + 1 where id = any(${ids})`;
          await log(null, "warn", `promise-check reopened inbox ${ids.map((i) => "#" + i).join(", ")}`);
        }
        return json({ reopened: ids });
      }
      case "edits-open": {
        const rows = await sql`select e.*, i.r2_key, i.type as inbox_type from de.edit_requests e
          left join de.inbox i on i.id = e.inbox_id where e.status = 'open' order by e.id`;
        return json(rows);
      }
      case "edit-done": {
        // 2026-12-02 audit: edit #12 (story #57) was marked done with no redo ever sent, and #92 stayed
        // "changes_requested" after its redo #96 was approved. An edit closes only when a redo exists (de.py draft/reel
        // --replaces <post>) or with no_redo "<why>". Closing retires the old post and the note's inbox row.
        const [e] = await sql`select * from de.edit_requests where id = ${Number(b.id)}`;
        if (!e) return json({ error: "no such edit request" }, 404);
        const [p] = await sql`select id, options from de.posts where id = ${e.post_id}`;
        const heads = [String(e.post_id), String(p?.options?.family ?? e.post_id)];
        const [redo] = await sql`select id from de.posts where options->>'replaces' = any(${heads}) and id > ${e.post_id}
          and status not in ('cancelled', 'failed') order by id desc limit 1`;
        const why = String(b.no_redo ?? "").trim();
        if (!redo && !why) return json({ error: `no redo found for post #${e.post_id}: send the new draft with --replaces ${e.post_id} first, or close it with --no-redo "<why no new draft>"` }, 400);
        await sql`update de.edit_requests set status = 'done' where id = ${e.id}`;
        const old = await sql`update de.posts set status = 'cancelled' where (id = ${e.post_id} or options->>'family' = ${String(e.post_id)})
          and status = 'changes_requested' returning id, media`;
        for (const r of old) for (const m of r.media ?? []) { try { if (!(await keyInUse(m.key, r.id))) await r2Delete(m.key); } catch { /* lifecycle */ } }
        if (e.inbox_id) await sql`update de.inbox set status = 'processed', closed_at = now(),
            outcome = ${redo ? `edit #${e.id} delivered as #${redo.id}` : `edit #${e.id} closed: ${why}`.slice(0, 500)}
          where id = ${e.inbox_id} and status in ('new', 'pulled', 'deferred')`;
        await log(e.post_id, "info", redo ? `edit #${e.id} done: redo #${redo.id}` : `edit #${e.id} closed without a redo: ${why}`);
        return json({ ok: true, redo: redo?.id ?? null, retired: old.map((r: any) => r.id) });
      }
      case "youtube-due": {
        const rows = await sql`select * from de.posts where platform = 'youtube' and status = 'approved' order by scheduled_at`;
        return json(rows);
      }
      case "mark": {
        const allowed = ["scheduled_native", "failed", "cancelled"];
        if (!allowed.includes(b.status)) return json({ error: "status not allowed" }, 400);
        await sql`update de.posts set status = ${b.status}, platform_media_id = coalesce(${b.platform_media_id ?? null}, platform_media_id),
          permalink = coalesce(${b.permalink ?? null}, permalink), scheduled_at = coalesce(${b.scheduled_at ? new Date(b.scheduled_at) : null}, scheduled_at),
          last_error = ${b.error ?? null} where id = ${Number(b.id)}`;
        await log(Number(b.id), b.status === "failed" ? "error" : "info", `${b.status}${b.error ? ": " + b.error : ""}`);
        return json({ ok: true });
      }
      case "nl-callbacks": { // every newsletter sign-off callback used so far (Nihar "<callback>" Choudhari): never reuse one
        const rows = await sql`select distinct (regexp_match(caption, 'Nihar\\s+["“''‘]([^"”''’]+)["”''’]\\s+Choudhar[iy]'))[1] cb
          from de.posts where kind = 'newsletter' and status not in ('cancelled', 'failed')`;
        return json({ callbacks: rows.map((r: any) => r.cb).filter(Boolean) });
      }
      case "schedule": {
        // Nihar decides the schedule (2026-12-04: "the founder decides what the schedule is"). Dizzy changes it when he
        // says so. Posts already approved for a removed or moved time move to the next free slot, so nothing is lost.
        const op = String(b.op ?? "list");
        const okKind = (p: string, k: string) => p === "email" ? k === "newsletter" : (KINDS[p] ?? []).includes(k);
        const days = (d: unknown) => Array.isArray(d) && d.length ? d.map(Number).filter((x) => x >= 0 && x <= 6) : null;
        const time = (t: unknown) => { const m = String(t ?? "").match(/^(\d{1,2}):(\d{2})$/);
          return m && +m[1] < 24 && +m[2] < 60 ? `${m[1].padStart(2, "0")}:${m[2]}:00` : null; };
        const list = () => sql`select id, platform, kind, to_char(at_ist, 'HH24:MI') at_ist, dow from de.slots where active
          order by platform, kind, at_ist`;
        // approved posts sitting on times that no active slot covers any more -> the next free slot
        const reslot = async (platform: string, kind: string) => {
          const stray = await sql`select p.id, p.scheduled_at from de.posts p where p.platform = ${platform} and p.kind = ${kind}
            and p.status = 'approved' and p.scheduled_at > now() + interval '15 minutes' and not exists (
              select 1 from de.slots s where s.active and s.platform = p.platform and s.kind = p.kind
                and s.at_ist = (p.scheduled_at at time zone 'Asia/Kolkata')::time
                and (s.dow is null or extract(dow from (p.scheduled_at at time zone 'Asia/Kolkata'))::int = any(s.dow)))
            order by p.scheduled_at`;
          const moved: any[] = [];
          for (const p of stray) {
            const [s] = await sql`select de.next_slot(${platform}, ${kind}) t`;
            if (!s?.t) continue;
            await sql`update de.posts set scheduled_at = ${s.t} where id = ${p.id}`;
            await log(p.id, "info", `schedule change: moved from ${new Date(p.scheduled_at).toISOString()} to ${new Date(s.t).toISOString()}`);
            moved.push({ id: p.id, from: p.scheduled_at, to: s.t });
          }
          return moved;
        };
        if (op === "list") return json({ slots: await list() });
        if (op === "add") {
          const p = String(b.platform), k = String(b.kind), t = time(b.at_ist);
          if (!okKind(p, k) || !t) return json({ error: "need platform, kind and at_ist HH:MM (IST)" }, 400);
          const [r] = await sql`insert into de.slots (platform, kind, dow, at_ist, active) values (${p}, ${k}, ${days(b.dow)}, ${t}, true) returning id`;
          await log(null, "info", `schedule: added ${p} ${k} ${t} ${days(b.dow) ? "dow " + days(b.dow) : "daily"} (slot ${r.id})`);
          return json({ added: r.id, slots: await list() });
        }
        if (op === "remove" || op === "move") {
          const [cur] = await sql`select * from de.slots where id = ${Number(b.id)} and active`;
          if (!cur) return json({ error: "no active slot with that id (see op list)" }, 404);
          if (op === "remove") await sql`update de.slots set active = false where id = ${cur.id}`;
          else {
            const t = time(b.at_ist) ?? cur.at_ist;
            const d = b.dow === undefined ? cur.dow : days(b.dow);
            await sql`update de.slots set at_ist = ${t}, dow = ${d} where id = ${cur.id}`;
          }
          const moved = await reslot(cur.platform, cur.kind);
          await log(null, "info", `schedule: ${op} slot ${cur.id} (${cur.platform} ${cur.kind} ${cur.at_ist}); ${moved.length} approved post(s) moved`);
          return json({ [op === "remove" ? "removed" : "moved_slot"]: cur.id, moved_posts: moved, slots: await list() });
        }
        return json({ error: "op must be list | add | remove | move" }, 400);
      }
      case "next-slot": {
        const [s] = await sql`select de.next_slot(${b.platform}, ${b.kind}) t`;
        return json({ t: s.t });
      }
      case "pending": {
        // deferred = unfinished from an earlier run. An edit note's own inbox row is NOT listed: it is the `edits` item
        // below, and listing it twice made runs treat a "cut 0:12" note as a new instruction (2026-12-02 audit).
        const inbox = await sql`select * from de.inbox i where status in ('pulled', 'deferred')
          and not exists (select 1 from de.edit_requests e where e.inbox_id = i.id) order by id`;
        const picked = await sql`select * from de.idea_batches where status = 'picked' order by id`;
        const banked = await sql`select * from de.idea_batches where status = 'banked' order by id`;
        const edits = await sql`select e.*, i.r2_key, i.file_name, i.type as inbox_type, p.kind, p.platform, p.caption, p.label, p.media, p.options
          from de.edit_requests e join de.posts p on p.id = e.post_id left join de.inbox i on i.id = e.inbox_id
          where e.status = 'open' order by e.id`;
        return json({ inbox, picked, banked, edits });
      }
      case "ideas-create": {
        const [row] = await sql`insert into de.idea_batches (inbox_ids, ideas) values (${(b.inbox_ids ?? []).map(Number)}, ${sql.json(b.ideas ?? [])}) returning id`;
        return json(row);
      }
      case "ideas-set-msg": {
        await sql`update de.idea_batches set tg_message_id = ${Number(b.message_id)} where id = ${Number(b.id)}`;
        return json({ ok: true });
      }
      case "batch-done": {
        await sql`update de.idea_batches set status = 'done' where id = ${Number(b.id)}`;
        return json({ ok: true });
      }
      case "source-status": {
        // for the 14-day raw cleanup: is any piece made from this raw file still open, and when did the last one finish?
        const rows = await sql`select src,
            bool_or(p.status in ('draft','changes_requested','approved','processing')) as open,
            max(coalesce(p.published_at, p.updated_at)) as last
          from de.posts p, jsonb_array_elements_text(coalesce(p.options->'source_files', '[]'::jsonb)) as src
          where src = any(${(b.paths ?? []).map(String)}) group by src`;
        return json(rows);
      }
      case "set-audience": {
        const rows = await sql`update de.posts set options = jsonb_set(options, '{email,audience}', ${sql.json(String(b.audience))})
          where id = ${Number(b.id)} and platform = 'email' and status in ('draft','approved','changes_requested') returning id`;
        if (rows.length) await log(rows[0].id, "info", `audience -> ${b.audience}`);
        return json(rows.length ? { ok: true, id: rows[0].id, audience: b.audience } : { error: "not a queued newsletter" });
      }
      case "dm-list": {
        return json(await sql`select id, media_id, post_id, label, keywords, follow_gate, sent_count, active, trigger, expires_at from de.dm_rules where active order by id`);
      }
      case "dm-create": {
        if (!b.dm_text) return json({ error: "dm_text required" }, 400);
        const trig = b.trigger === "dm" ? "dm" : "comment";
        if (trig === "dm" && !(b.keywords ?? []).length) return json({ error: "DM rules need a keyword" }, 400);
        const [r] = await sql`insert into de.dm_rules (media_id, label, keywords, dm_text, link_url, follow_gate, trigger, expires_at)
          values (${trig === "dm" ? null : b.media_id ?? null}, ${b.label ?? (trig === "dm" ? "story replies & DMs" : b.media_id ? "one post" : "every post")},
                  ${b.keywords ?? []}, ${b.dm_text}, ${b.link_url ?? null}, ${!!b.follow_gate}, ${trig},
                  ${b.hours ? new Date(Date.now() + Number(b.hours) * 3600e3) : null}) returning id`;
        return json(r);
      }
      case "dm-stop": {
        await sql`update de.dm_rules set active = false where id = ${Number(b.id)}`;
        return json({ stopped: Number(b.id) });
      }
      case "dm-tick": {
        const r = await fetch(`${Deno.env.get("SUPABASE_URL")}/functions/v1/de-dm`,
          { method: "POST", headers: { "Content-Type": "application/json", "x-de-key": req.headers.get("x-de-key") ?? "" }, body: "{}" });
        return json(await r.json().catch(() => ({ status: r.status })));
      }
      case "cloud": { // runner switch + cloud run bookkeeping (start/done/fail)
        if (b.op === "runner") {
          await sql`insert into de.bot_state (k, v) values ('runner', ${sql.json({ mode: b.mode === "cloud" ? "cloud" : "mac" })})
            on conflict (k) do update set v = excluded.v, at = now()`;
          return json({ runner: b.mode });
        }
        if (b.op === "beat") { // proof of life from cloud/heartbeat.sh while a run is really working (no event log spam)
          await sql`update de.bot_state set v = v || ${sql.json({ beat_at: new Date().toISOString(), beat: String(b.note ?? "") })}
            where k = 'cloud_run' and v->>'status' = 'running'`;
          return json({ ok: true });
        }
        const status = b.op === "start" ? "running" : b.op === "fail" ? "failed" : "done";
        const now = new Date().toISOString();
        await sql`insert into de.bot_state (k, v) values ('cloud_run', ${sql.json({ status, note: String(b.note ?? "").slice(0, 300),
          ...(b.op === "start" ? { started_at: now, beat_at: now } : { ended_at: now }) })})
          on conflict (k) do update set v = de.bot_state.v || excluded.v, at = case when ${status} = 'running' then de.bot_state.at else now() end`;
        await log(null, status === "failed" ? "error" : "info", `cloud run ${status}${b.note ? ": " + b.note : ""}`);
        return json({ cloud_run: status });
      }
      // ---- Dizzy's memory (each cloud run is a fresh session: this is how it knows the conversation it's in) ----
      case "chat-log": { // something the Mac/cloud side sent through Telegram
        await sql`insert into de.chat (dir, tg_message_id, reply_to, kind, text)
          values ('out', ${b.message_id ?? null}, null, ${String(b.kind ?? "text")}, ${String(b.text ?? "").slice(0, 4000)})`;
        return json({ ok: true });
      }
      case "chat-heard": { // a voice note's transcript, so later runs can read what he said
        await sql`update de.chat set text = coalesce(text, '') || ' — heard: ' || ${String(b.text ?? "").slice(0, 3000)}
          where dir = 'in' and tg_message_id = ${Number(b.message_id)}`;
        return json({ ok: true });
      }
      case "chat-recent": {
        const rows = await sql`select c.id, c.at, c.dir, c.kind, c.tg_message_id, c.reply_to, c.text, left(r.text, 160) reply_text
          from de.chat c left join lateral (select text from de.chat x where x.tg_message_id = c.reply_to order by x.id desc limit 1) r on true
          where c.at > now() - make_interval(hours => ${Number(b.hours ?? 48)}::int) order by c.id desc limit ${Number(b.limit ?? 80)}`;
        return json(rows.reverse());
      }
      case "notes-get": {
        const [r] = await sql`select v, at from de.bot_state where k = 'dizzy_notes'`;
        return json({ text: r?.v?.text ?? "", at: r?.at ?? null });
      }
      case "notes-set": {
        await sql`insert into de.bot_state (k, v) values ('dizzy_notes', ${sql.json({ text: String(b.text ?? "").slice(0, 6000) })})
          on conflict (k) do update set v = excluded.v, at = now()`;
        return json({ ok: true });
      }
      case "events": {
        const rows = await sql`select at, post_id, level, message from de.events
          where ${b.post_id ? sql`post_id = ${Number(b.post_id)}` : sql`true`} order by at desc limit ${Number(b.limit ?? 20)}`;
        return json(rows);
      }
      default:
        return json({ error: "unknown action" }, 400);
    }
  } catch (e) {
    return json({ error: String(e) }, 500);
  }
});
