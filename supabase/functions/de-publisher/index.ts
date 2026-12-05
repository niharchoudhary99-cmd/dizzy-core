// Distribution Engine publisher. Called by pg_cron every 2 minutes ({"mode":"tick"})
// and once a day for the digest ({"mode":"digest"}). Auth: x-de-key (cron key in Vault).
//
// Instagram flow per post: create container(s) up to 5 min before the slot -> wait until
// FINISHED -> publish at the slot -> read back -> delete media from R2 -> Telegram.
import { baseLabel, checkKey, graph, IG_USER, keyInUse, log, mediaExists, PUBLISHER, r2Delete, r2KeepAlive, r2List, r2Presign, secret, sql, telegram, tgCall } from "../_shared/lib.ts";
import * as coolmerry from "../_shared/coolmerry.ts";

const MAX_ATTEMPTS = 5;
const json = (o: unknown, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json" } });
const ist = (d: Date) =>
  d.toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
const name = (p: any) => `#${p.id} ${p.kind.replace("_", " ")}${p.label ? ` "${p.label}"` : ""}${p.dry_run ? " (DRY RUN)" : ""}`;

// Known Instagram error codes (learned from Postiz's provider + Meta docs).
function classify(text: string): { kind: "trial_unsupported" | "trial_limit" | "token" | "transient" | "fatal"; msg: string } {
  if (text.includes("2207081")) return { kind: "trial_unsupported", msg: "This account can't use trial reels (2207081)" };
  if (text.includes("2207078")) return { kind: "trial_limit", msg: "Trial reel limit reached (2207078)" };
  if (text.includes("REVOKED_ACCESS_TOKEN") || text.includes('"code":190')) return { kind: "token", msg: "Meta token rejected — needs reconnecting" };
  if (text.includes("An unknown error occurred") || text.includes('"is_transient":true') || text.includes("Please retry")) return { kind: "transient", msg: "Temporary Instagram error" };
  return { kind: "fatal", msg: text.slice(0, 300) };
}

async function fail(p: any, msg: string) {
  await sql`update de.posts set status = 'failed', last_error = ${msg}, alerted_at = now() where id = ${p.id}`;
  await log(p.id, "error", msg);
  await telegram(`❌ Failed: ${name(p)}\n${msg}`);
}

async function handleError(p: any, text: string, stage: string) {
  const c = classify(text);
  if (c.kind === "trial_limit") {
    const next = new Date(new Date(p.scheduled_at).getTime() + 24 * 3600e3);
    await sql`update de.posts set status = 'approved', scheduled_at = ${next}, container_id = null,
      child_container_ids = null, last_error = ${c.msg} where id = ${p.id}`;
    await log(p.id, "warn", `${stage}: ${c.msg}; moved to ${next.toISOString()}`);
    await telegram(`⚠️ ${name(p)}: Instagram's trial-reel limit is reached. Moved to ${ist(next)} IST. Reply here if you'd rather post it as a normal reel.`);
    return;
  }
  if (c.kind === "transient" && p.attempts < MAX_ATTEMPTS) {
    await sql`update de.posts set status = 'approved', container_id = null, child_container_ids = null,
      last_error = ${c.msg} where id = ${p.id}`;
    await log(p.id, "warn", `${stage}: ${c.msg}, will retry (attempt ${p.attempts})`);
    return;
  }
  await fail(p, `${stage}: ${c.msg}`);
}

async function mediaUrl(m: { key: string }) {
  return await r2Presign("GET", m.key, 7200);
}

// A published trial reel's own copy on Instagram (media_url): the way back when our file is gone (2026-12-01).
async function recoverFromInstagram(mediaId: string, tag: string): Promise<string | null> {
  try {
    const g = await graph("GET", mediaId, { fields: "media_url" });
    const url = g.data?.media_url;
    if (!url) return null;
    const v = await fetch(url);
    if (!v.ok) return null;
    const bytes = new Uint8Array(await v.arrayBuffer());
    const key = `de/recovered/${new Date().toISOString().slice(0, 10).replace(/-/g, "")}/${tag}.mp4`;
    const put = await fetch(await r2Presign("PUT", key, 3600), { method: "PUT", body: bytes, headers: { "Content-Type": "video/mp4" } });
    await put.body?.cancel();
    return put.ok ? key : null;
  } catch { return null; }
}

// The file of a post that never went live is gone: flag it so the next cloud run re-edits it from the raw take
// (de.py set-media puts it back in its slot without a new approval).
async function flagLost(p: any) {
  await sql`update de.posts set status = 'failed', last_error = 'file expired before posting; Dizzy is re-editing it',
    options = options || ${sql.json({ needs_rerender: true })} where id = ${p.id}`;
  await log(p.id, "warn", "media file gone before posting: flagged for re-edit");
  await telegram(`♻️ ${name(p)}: its video file was lost before it could post (a storage cleanup problem, now fixed). Dizzy is re-editing it from your raw take and will put it back in its slot. No need to approve it again.`);
}

// Hourly: refresh every file that is still needed so the bucket's auto-delete never reaches it.
// "needed" = a post that hasn't gone out yet (its file going missing is a real problem, so it's a warning). A published
// trial reel still in its 24 h test only needs its file if it wins, and the winner job can recover it from Instagram,
// so a missing one is marked media_gone once and not checked again (2026-12-02 audit: the same ~18 dead files were
// logged as warnings every hour).
const AUDIO_KEEP_DAYS = 14; // cleaned voice (audio-clean/, auphonic.py): a re-edit within 14 days never pays Auphonic twice
async function keepAlive() {
  const rows = await sql`select k, bool_or(needed) needed, array_agg(distinct pid) filter (where not needed) trial_ids from (
      select m->>'key' k, p.status in ('draft','changes_requested','approved','processing') needed, p.id pid
        from de.posts p, jsonb_array_elements(p.media) m
       where p.status in ('draft','changes_requested','approved','processing')
          or (p.kind = 'trial_reel' and p.status = 'published' and p.options ? 'family' and not p.options ? 'resolved'
              and not p.options ? 'media_gone')
      union all select options->>'cover_key', true, id from de.posts where status in ('draft','changes_requested','approved','processing')
      union all select options->'card'->>'video', true, id from de.posts where status in ('draft','changes_requested')
      union all select options->'card'->>'photo', true, id from de.posts where status in ('draft','changes_requested')
      union all select options->'card'->>'storyboard', true, id from de.posts where status in ('draft','changes_requested')
      union all select a->>'key', true, p.id from de.posts p, jsonb_array_elements(coalesce(p.options->'card'->'album', '[]'::jsonb)) a
       where p.status in ('draft','changes_requested')
    ) t where k is not null and k <> '' group by k`;
  const tally: Record<string, number> = {};
  for (const { k, needed, trial_ids } of rows) {
    const r = await r2KeepAlive(k);
    if (r === "missing" && !needed) {
      for (const id of trial_ids ?? []) await sql`update de.posts set options = options || ${sql.json({ media_gone: true })} where id = ${id}`;
      tally.trial_gone = (tally.trial_gone ?? 0) + 1;
    } else tally[r] = (tally[r] ?? 0) + 1;
  }
  try {
    for (const { key } of await r2List("audio-clean/")) {
      const r = await r2KeepAlive(key, 20, AUDIO_KEEP_DAYS);
      if (r === "refreshed" || r === "expired") tally[`audio_${r}`] = (tally[`audio_${r}`] ?? 0) + 1;
    }
  } catch (e) { tally.audio_list_error = 1; console.error("audio-clean keep-alive", e); }
  if (tally.missing || tally.error) await log(null, "warn", `storage keep-alive: ${JSON.stringify(tally)}`);
  else if (tally.refreshed || tally.trial_gone || tally.audio_refreshed || tally.audio_list_error) await log(null, "info", `storage keep-alive: ${JSON.stringify(tally)}`);
  return tally;
}

// ---------- step A: create containers for posts due within 5 minutes ----------
async function createContainers(p: any) {
  const media: { key: string; type: string }[] = p.media;
  const o = p.options ?? {};
  if (!media.length) return fail(p, "no media attached");

  if ((p.kind === "carousel" || p.kind === "story") && !(await mediaExists(media[0].key))) return flagLost(p);
  if (p.kind === "carousel") {
    const ids: string[] = [];
    for (const m of media) {
      const params: Record<string, string> = { is_carousel_item: "true" };
      if (m.type === "video") { params.media_type = "VIDEO"; params.video_url = await mediaUrl(m); }
      else params.image_url = await mediaUrl(m);
      const r = await graph("POST", `${IG_USER}/media`, params);
      if (!r.ok) return handleError(p, r.text, "carousel item");
      ids.push(r.data.id);
    }
    await sql`update de.posts set child_container_ids = ${sql.json(ids)}, next_check_at = now() + interval '15 seconds' where id = ${p.id}`;
    await log(p.id, "info", `carousel items created: ${ids.length}`);
    return;
  }

  if (p.kind === "story") { // a story sequence: one container per frame, published in order at the slot
    const ids: string[] = [];
    for (const f of media) {
      const params: Record<string, string> = { media_type: "STORIES" };
      if (f.type === "video") params.video_url = await mediaUrl(f); else params.image_url = await mediaUrl(f);
      const r = await graph("POST", `${IG_USER}/media`, params);
      if (!r.ok) return handleError(p, r.text, `story frame ${ids.length + 1}`);
      ids.push(r.data.id);
    }
    await sql`update de.posts set child_container_ids = ${sql.json(ids)}, next_check_at = now() + interval '15 seconds' where id = ${p.id}`;
    await log(p.id, "info", `story frames created: ${ids.length}`);
    return;
  }
  let m = media[0];
  if (!(await mediaExists(m.key))) { // the file is gone: a promoted winner comes back from Instagram, anything else is re-edited
    const src = o.promoted_from ? (await sql`select platform_media_id from de.posts where id = ${Number(o.promoted_from)}`)[0] : null;
    const key = src?.platform_media_id ? await recoverFromInstagram(src.platform_media_id, `post${p.id}`) : null;
    if (!key) return flagLost(p);
    m = { key, type: "video" };
    await sql`update de.posts set media = ${sql.json([m])} where id = ${p.id}`;
    await log(p.id, "info", "file was gone: recovered the trial reel's copy from Instagram");
  }
  const params: Record<string, string> = {};
  {
    params.media_type = "REELS";
    params.video_url = await mediaUrl(m);
    if (p.caption) params.caption = p.caption;
    if (p.kind === "trial_reel") params.trial_params = JSON.stringify({ graduation_strategy: o.graduation ?? "MANUAL" });
    if (o.cover_key) params.cover_url = await mediaUrl({ key: o.cover_key });
    if (o.thumb_offset_ms) params.thumb_offset = String(o.thumb_offset_ms);
    if (o.collaborators?.length) params.collaborators = JSON.stringify(o.collaborators.map((h: string) => h.replace(/^@+/, "")));
    if (o.share_to_feed === false) params.share_to_feed = "false";
    // Instagram's own licensed music (Audio API), mixed by Instagram under his voice (2026-11-30)
    if (o.ig_audio?.audio_id) params.audio_configuration = JSON.stringify({ audio_id: String(o.ig_audio.audio_id),
      audio_volume: Number(o.ig_audio.audio_volume ?? 25), video_volume: Number(o.ig_audio.video_volume ?? 100) });
  }
  let r = await graph("POST", `${IG_USER}/media`, params);
  if (!r.ok && params.audio_configuration) { // the music was refused (unavailable, not allowed on trials...): post without it
    await log(p.id, "warn", `Instagram refused the music (${r.text.slice(0, 160)}); posting without it`);
    delete params.audio_configuration;
    await sql`update de.posts set options = options || ${sql.json({ ig_audio_refused: r.text.slice(0, 200) })} where id = ${p.id}`;
    r = await graph("POST", `${IG_USER}/media`, params);
  }
  if (!r.ok) return handleError(p, r.text, "create container");
  await sql`update de.posts set container_id = ${r.data.id}, next_check_at = now() + interval '20 seconds' where id = ${p.id}`;
  await log(p.id, "info", `container ${r.data.id} created`);
}

async function containerStatus(id: string) {
  const r = await graph("GET", id, { fields: "status_code,status" });
  return { code: r.data?.status_code as string | undefined, text: r.text };
}

// ---------- step B: wait for processing, then publish at the slot ----------
async function advance(p: any) {
  const started = new Date(p.processing_started_at ?? p.updated_at).getTime();
  // carousel: wait for children, then create the parent
  if (p.kind === "carousel" && !p.container_id) {
    const ids: string[] = p.child_container_ids ?? [];
    for (const id of ids) {
      const s = await containerStatus(id);
      if (s.code === "ERROR" || s.code === "EXPIRED") return handleError(p, s.text, "carousel item processing");
      if (s.code !== "FINISHED") {
        await sql`update de.posts set next_check_at = now() + interval '20 seconds' where id = ${p.id}`;
        return;
      }
    }
    const params: Record<string, string> = { media_type: "CAROUSEL", children: ids.join(",") };
    if (p.caption) params.caption = p.caption;
    const o = p.options ?? {};
    if (o.collaborators?.length) params.collaborators = JSON.stringify(o.collaborators.map((h: string) => h.replace(/^@+/, "")));
    const r = await graph("POST", `${IG_USER}/media`, params);
    if (!r.ok) return handleError(p, r.text, "carousel container");
    await sql`update de.posts set container_id = ${r.data.id}, next_check_at = now() + interval '15 seconds' where id = ${p.id}`;
    return;
  }

  if (p.kind === "story") return advanceStory(p, started);

  const s = await containerStatus(p.container_id);
  if (s.code === "ERROR" || s.code === "EXPIRED") return handleError(p, s.text, "processing");
  if (s.code === "PUBLISHED") return markPublished(p, await latestMediaId(), "already published (guard)");
  if (s.code !== "FINISHED") {
    if (Date.now() - started > 45 * 60e3) return fail(p, "still processing after 45 minutes");
    await sql`update de.posts set next_check_at = now() + interval '20 seconds' where id = ${p.id}`;
    return;
  }
  // FINISHED
  if (new Date(p.scheduled_at).getTime() > Date.now()) {
    await sql`update de.posts set next_check_at = ${new Date(p.scheduled_at)} where id = ${p.id}`;
    return;
  }
  if (p.dry_run) {
    await sql`update de.posts set status = 'dry_run_ok', published_at = now() where id = ${p.id}`;
    await log(p.id, "info", "dry run: processed fine, NOT published");
    await cleanup(p);
    await telegram(`🧪 Dry run OK: ${name(p)}\nInstagram processed it; nothing was published.`);
    return;
  }
  const r = await graph("POST", `${IG_USER}/media_publish`, { creation_id: p.container_id });
  if (r.ok) return markPublished(p, r.data.id, "published");
  // double-post guard: did it go live despite the error?
  const again = await containerStatus(p.container_id);
  if (again.code === "PUBLISHED") return markPublished(p, await latestMediaId(), "published (confirmed after an error reply)");
  return handleError(p, r.text, "publish");
}

async function advanceStory(p: any, started: number) {
  const ids: string[] = p.child_container_ids ?? [];
  const done = p.frames_published ?? 0;
  if (done === 0) { // nothing live yet: wait until every frame is processed
    for (const id of ids) {
      const s = await containerStatus(id);
      if (s.code === "ERROR" || s.code === "EXPIRED") return handleError(p, s.text, "story frame processing");
      if (s.code !== "FINISHED" && s.code !== "PUBLISHED") {
        if (Date.now() - started > 45 * 60e3) return fail(p, "story frames still processing after 45 minutes");
        await sql`update de.posts set next_check_at = now() + interval '20 seconds' where id = ${p.id}`;
        return;
      }
    }
    if (new Date(p.scheduled_at).getTime() > Date.now()) {
      await sql`update de.posts set next_check_at = ${new Date(p.scheduled_at)} where id = ${p.id}`;
      return;
    }
    if (p.dry_run) {
      await sql`update de.posts set status = 'dry_run_ok', published_at = now() where id = ${p.id}`;
      await log(p.id, "info", `dry run: ${ids.length} story frames processed fine, NOT published`);
      await cleanup(p);
      await telegram(`🧪 Dry run OK: ${name(p)}\nInstagram processed all ${ids.length} frames; nothing was published.`);
      return;
    }
  }
  // publish frames in order; frames_published survives errors so a retry never re-posts a frame
  let first: string | null = p.platform_media_id ?? null;
  for (let i = done; i < ids.length; i++) {
    const r = await graph("POST", `${IG_USER}/media_publish`, { creation_id: ids[i] });
    let ok = r.ok;
    if (!ok && (await containerStatus(ids[i])).code === "PUBLISHED") ok = true; // went live despite the error
    if (!ok) {
      await log(p.id, "warn", `story frame ${i + 1}/${ids.length} failed: ${r.text.slice(0, 200)}`);
      if (p.attempts >= MAX_ATTEMPTS) return fail(p, `story stopped after ${i} of ${ids.length} frames: ${classify(r.text).msg}`);
      await sql`update de.posts set attempts = attempts + 1, next_check_at = now() + interval '1 minute' where id = ${p.id}`;
      return;
    }
    if (!first && r.data?.id) {
      first = r.data.id;
      await sql`update de.posts set platform_media_id = ${first} where id = ${p.id}`;
    }
    await sql`update de.posts set frames_published = ${i + 1} where id = ${p.id}`;
  }
  return markPublished(p, first, `story sequence published (${ids.length} frames)`);
}

async function latestMediaId() {
  const r = await graph("GET", `${IG_USER}/media`, { fields: "id", limit: "1" });
  return r.data?.data?.[0]?.id ?? null;
}

async function markPublished(p: any, mediaId: string | null, note: string) {
  let permalink: string | null = null;
  if (mediaId) {
    try { // cosmetic: never fail (and risk re-posting) a live post over this
      const r = await graph("GET", mediaId, { fields: "permalink" });
      permalink = r.data?.permalink ?? null;
    } catch { /* ignore */ }
  }
  await sql`update de.posts set status = 'published', platform_media_id = ${mediaId}, permalink = ${permalink},
    published_at = now(), last_error = null where id = ${p.id}`;
  await log(p.id, "info", `${note}: ${mediaId} ${permalink ?? ""}`);
  if (mediaId) { // comment-to-DM rules attached to this draft go live now
    const live = await sql`update de.dm_rules set media_id = ${mediaId}, starts_at = now(),
        expires_at = case when trigger = 'dm' then now() + interval '48 hours' else expires_at end
      where post_id = ${p.id} and media_id is null and active returning id`;
    if (live.length) await log(p.id, "info", `comment-to-DM live: rule ${live.map((r: any) => r.id).join(", ")}`);
  }
  // a trial reel in a hook family keeps its file until the family's winner is picked (it may go to the feed next)
  if (!(p.kind === "trial_reel" && p.options?.family)) await cleanup(p);
  // 9 trial reels a day would flood the chat: they post quietly, and the day's 🏆 winner message reports on them
  if (p.kind !== "trial_reel") await telegram(`✅ Posted: ${name(p)}\n${permalink ?? "(link not available yet)"}`);
}

async function cleanup(p: any) {
  const keys = [...(p.media ?? []).map((m: any) => m.key), p.options?.cover_key].filter(Boolean);
  for (const k of keys) {
    try { if (!(await keyInUse(k, p.id))) await r2Delete(k); } catch (e) { await log(p.id, "warn", `R2 delete failed for ${k}: ${e}`); }
  }
  await sql`update de.posts set r2_cleaned = true where id = ${p.id}`;
}

// ---------- newsletters (GoHighLevel email campaigns) ----------
const GHL = "https://services.leadconnectorhq.com";
async function ghl(cfg: any, method: string, path: string, version: string, body?: unknown) {
  const r = await fetch(GHL + path, { method, headers: { Authorization: `Bearer ${cfg.token}`, Version: version,
    Accept: "application/json", "User-Agent": "distribution-engine/1.0", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined });
  const text = await r.text();
  let data: any = {};
  try { data = JSON.parse(text); } catch { /* raw */ }
  return { ok: r.ok, status: r.status, data, text: text.slice(0, 400) };
}

async function recipientsFor(cfg: any, audience: string, dry: boolean) {
  if (dry) { // dry run: only the owner's own contact
    if (!cfg.own_contact_id) throw new Error("own_contact_id missing in the ghl secret (run ghl.py setup + push)");
    return { type: "contact", contactIds: [cfg.own_contact_id] };
  }
  if (audience === "all") return { type: "all" };
  if (audience?.startsWith("tag:")) {
    const r = await ghl(cfg, "GET", `/locations/${cfg.location_id}/tags`, "2021-07-28");
    const t = (r.data?.tags ?? []).find((t: any) => t.name.toLowerCase() === audience.slice(4).trim().toLowerCase());
    if (!t) throw new Error(`no GHL tag named "${audience.slice(4)}"`);
    return { type: "tag", tagIds: [t.id] };
  }
  return { type: "segment", segment: "engaged_last_30_days" };
}

const audLabel = (a: string) => a === "all" ? "whole list" : a?.startsWith("tag:") ? `tag "${a.slice(4)}"` : "engaged last 30 days";

async function sendNewsletter(p: any) {
  const cfg = JSON.parse(await secret("ghl"));
  const e = p.options?.email ?? {};
  if (!e.subject || !e.html) return fail(p, "newsletter has no subject or HTML");
  let id = p.platform_media_id;
  if (!id) { // guard: never create a second campaign for the same post
    const c = await ghl(cfg, "POST", `/emails/locations/${cfg.location_id}/campaigns/emails`, "v3", {
      name: `${p.dry_run ? "TEST · " : ""}${e.subject}`, editorType: "html", editorContent: e.html,
      timeZone: "Asia/Kolkata", userId: cfg.user_id, userName: cfg.user_name ?? "" });
    id = c.data?.id;
    if (!id) return fail(p, `GHL create failed (${c.status}): ${c.text}`);
    await sql`update de.posts set platform_media_id = ${id} where id = ${p.id}`;
  } else {
    const g = await ghl(cfg, "GET", `/emails/locations/${cfg.location_id}/campaigns/emails/${id}`, "v3");
    if (g.data?.status && !["draft", "paused", "cancelled"].includes(g.data.status)) {
      await sql`update de.posts set status = 'published', published_at = coalesce(published_at, now()) where id = ${p.id}`;
      return log(p.id, "info", `GHL campaign ${id} already ${g.data.status}; not sending again`);
    }
  }
  const meta: Record<string, string> = { subject: e.subject, fromName: cfg.from_name, fromEmail: cfg.from_email };
  if (e.preview) meta.previewText = e.preview;
  const s = await ghl(cfg, "POST", `/emails/locations/${cfg.location_id}/campaigns/emails/${id}/schedule`, "v3", {
    scheduleType: "immediate", timeZone: "Asia/Kolkata", userId: cfg.user_id, userName: cfg.user_name ?? "",
    emailMeta: meta, recipients: await recipientsFor(cfg, e.audience ?? "engaged30", p.dry_run),
    scheduleConfig: { tracking: { clickTracking: true, utmTracking: false } } });
  if (!s.ok) return handleError(p, `GHL schedule ${s.status}: ${s.text}`, "newsletter");
  await sql`update de.posts set status = ${p.dry_run ? "dry_run_ok" : "published"}, published_at = now(), last_error = null where id = ${p.id}`;
  await log(p.id, "info", `newsletter sent via GHL campaign ${id} to ${p.dry_run ? "the owner only (dry run)" : audLabel(e.audience)}`);
  await telegram(`📧 ${p.dry_run ? "Test newsletter sent to you only" : "Newsletter sent"}: "${e.subject}"${p.dry_run ? "" : ` → ${audLabel(e.audience)}`}`);
}

// ---------- step C: sweeps ----------
async function sweep() {
  // a run that died between claiming a post and creating its container: put it back in the queue
  await sql`update de.posts set status = 'approved'
    where status = 'processing' and platform = 'instagram' and container_id is null and child_container_ids is null
      and processing_started_at < now() - interval '10 minutes'`;
  const missed = await sql`update de.posts set alerted_at = now()
    where status = 'approved' and platform = 'instagram' and scheduled_at < now() - interval '15 minutes'
      and alerted_at is null returning *`;
  for (const p of missed) {
    await log(p.id, "warn", "missed its slot by 15+ minutes");
    await telegram(`⏰ Missed slot: ${name(p)} was due ${ist(new Date(p.scheduled_at))} IST and hasn't posted. Last error: ${p.last_error ?? "none"}. I'll keep retrying.`);
  }
}

async function tick() {
  if (PUBLISHER === "coolmerry") return coolmerryTick();
  const due = await sql`update de.posts set status = 'processing', attempts = attempts + 1, next_check_at = now(),
      processing_started_at = now()
    where id in (select id from de.posts where platform = 'instagram' and status = 'approved'
                 and scheduled_at <= now() + interval '5 minutes' order by scheduled_at limit 5
                 for update skip locked)
    returning *`;
  for (const p of due) {
    try { await createContainers(p); } catch (e) { await handleError(p, String(e), "create"); }
  }
  const working = await sql`select * from de.posts where status = 'processing' and platform = 'instagram'
    and next_check_at <= now() order by scheduled_at limit 10`;
  for (const p of working) {
    if (!p.container_id && !((p.kind === "carousel" || p.kind === "story") && p.child_container_ids)) continue;
    try { await advance(p); } catch (e) { await handleError(p, String(e), "advance"); }
  }
  const mails = await sql`update de.posts set status = 'processing', attempts = attempts + 1, processing_started_at = now()
    where id in (select id from de.posts where platform = 'email' and status = 'approved' and scheduled_at <= now()
                 order by scheduled_at limit 3 for update skip locked) returning *`;
  for (const p of mails) {
    try { await sendNewsletter(p); } catch (e) { await fail(p, `newsletter: ${e}`); }
  }
  await sweep();
  return { created: due.length, advanced: working.length, newsletters: mails.length };
}

// Client installs that post through CoolMerry's Social Planner (no Meta app): Instagram AND YouTube go through it,
// newsletters still go through the GHL email API exactly as above.
async function coolmerryTick() {
  // a run that died between claiming a post and handing it over: put it back in the queue
  await sql`update de.posts set status = 'approved' where status = 'processing' and platform in ('instagram','youtube')
    and not options ? 'ghl_post_id' and processing_started_at < now() - interval '10 minutes'`;
  const handed = await coolmerry.handOver(fail);
  const checked = await coolmerry.readBack(fail, cleanup);
  const mails = await sql`update de.posts set status = 'processing', attempts = attempts + 1, processing_started_at = now()
    where id in (select id from de.posts where platform = 'email' and status = 'approved' and scheduled_at <= now()
                 order by scheduled_at limit 3 for update skip locked) returning *`;
  for (const p of mails) {
    try { await sendNewsletter(p); } catch (e) { await fail(p, `newsletter: ${e}`); }
  }
  await sweep();
  return { handed, checked, newsletters: mails.length };
}

async function digest() {
  const today = await sql`select status, count(*)::int n from de.posts
    where (published_at at time zone 'Asia/Kolkata')::date = (now() at time zone 'Asia/Kolkata')::date
       or (status = 'failed' and (updated_at at time zone 'Asia/Kolkata')::date = (now() at time zone 'Asia/Kolkata')::date)
    group by status`;
  const ahead = await sql`select kind, count(*)::int n, max(scheduled_at) last from de.posts
    where status in ('approved','processing','scheduled_native') and scheduled_at > now() group by kind order by kind`;
  const [dm] = await sql`select count(*) filter (where status in ('sent','gated','unlocked'))::int sent,
      count(*) filter (where status = 'failed')::int failed from de.dm_log where at > now() - interval '24 hours'`;
  const last = ahead.reduce((m: number, r: any) => Math.max(m, new Date(r.last).getTime()), 0);
  const days = last ? (last - Date.now()) / 86400e3 : 0;
  const lines = [
    "📊 Daily digest",
    `Today: ${today.map((r: any) => `${r.n} ${r.status}`).join(", ") || "nothing posted"}`,
    `Queued ahead: ${ahead.map((r: any) => `${r.n} ${r.kind.replace("_", " ")}`).join(", ") || "nothing"}`,
    `Queue covers ${days.toFixed(1)} days.${days < 2 ? " ⚠️ Under the 2-day buffer — drop something in." : ""}`,
  ];
  if (dm.sent || dm.failed) lines.push(`Comment-to-DM: ${dm.sent} sent${dm.failed ? `, ${dm.failed} failed` : ""} in the last 24 h`);
  await telegram(lines.join("\n"));
  return { days };
}

// ---------- trial-reel winners (hourly) ----------
// Each hook variant is measured at ~24 h after it posted (same age for every variant, so posting time matters less).
// When every live variant of a family has its 24 h numbers, the one with the most views wins (within 10%: longer
// average watch time wins). The winner is queued as a normal feed reel + a YouTube Short in the next free slots;
// Nihar approved this when he approved the family. A one-variant family is promoted only if it beat his median.
const METRICS = "views,reach,ig_reels_avg_watch_time,shares,saved,likes,comments";
async function trials() {
  const kept = await keepAlive();
  if (PUBLISHER === "coolmerry") return { kept, trials: "off (CoolMerry has no trial reels or per-reel views)" };
  const due = await sql`select * from de.posts where kind = 'trial_reel' and status = 'published' and platform_media_id is not null
    and published_at < now() - interval '24 hours' and published_at > now() - interval '10 days' and not options ? 'm24' limit 20`;
  for (const p of due) {
    const r = await graph("GET", `${p.platform_media_id}/insights`, { metric: METRICS });
    if (!r.ok) {
      await log(p.id, "warn", `trial insights failed: ${(r.data?.error?.message ?? r.text).slice(0, 200)}`);
      // the reel is gone from Instagram (deleted, or the id never resolved): retrying hourly for 3 days only made noise
      // (2026-12-02 audit: 49 identical warnings for one post), so give up on it at once
      const gone = r.data?.error?.error_subcode === 33 || /does not exist/i.test(String(r.data?.error?.message ?? ""));
      if (gone || Date.now() - new Date(p.published_at).getTime() > 3 * 86400e3)
        await sql`update de.posts set options = options || ${sql.json({ m24: { error: true } })} where id = ${p.id}`;
      continue;
    }
    const m: Record<string, number> = {};
    for (const x of r.data?.data ?? []) m[x.name] = Number(x.values?.[0]?.value ?? x.total_value?.value ?? 0);
    await sql`update de.posts set options = options || ${sql.json({ m24: m })} where id = ${p.id}`;
  }

  const fams = await sql`select distinct options->>'family' f from de.posts where kind = 'trial_reel' and options ? 'family'
    and options ? 'm24' and not options ? 'resolved'`;
  const out: any[] = [];
  for (const { f } of fams) {
    const rows = await sql`select * from de.posts where options->>'family' = ${f} order by options->>'variant', id`;
    const live = rows.filter((r: any) => !["cancelled", "failed"].includes(r.status));
    if (!live.length || live.some((r: any) => r.status !== "published" || !r.options?.m24)) continue; // still testing
    const scored = live.filter((r: any) => !r.options.m24.error)
      .sort((a: any, b: any) => (b.options.m24.views ?? 0) - (a.options.m24.views ?? 0));
    const mark = (res: any) => sql`update de.posts set options = options || ${sql.json({ resolved: res } as any)} where options->>'family' = ${f}`;
    if (!scored.length || live.some((r: any) => r.dry_run)) { await mark({ at: new Date().toISOString(), winner: null }); continue; }
    let win = scored[0];
    const second = scored[1];
    if (second && (second.options.m24.views ?? 0) >= 0.9 * (win.options.m24.views ?? 0) &&
        (second.options.m24.ig_reels_avg_watch_time ?? 0) > (win.options.m24.ig_reels_avg_watch_time ?? 0)) win = second;
    const fmt = (r: any) => `${r.options?.variant ?? "?"} ${r.options.m24.views ?? 0} views · ${((r.options.m24.ig_reels_avg_watch_time ?? 0) / 1000).toFixed(1)} s avg watch · ${r.options.m24.shares ?? 0} shares`;
    const title = baseLabel(win.label) || `#${win.id}`;
    const board = scored.map((r: any) => `${r.id === win.id ? "🏆" : "▫️"} ${fmt(r)}`).join("\n");

    if (scored.length === 1) { // nothing to compare against: promote only if it beat his usual trial reel
      const [med] = await sql`select percentile_cont(0.5) within group (order by (options->'m24'->>'views')::numeric) m, count(*)::int n
        from (select options from de.posts where kind = 'trial_reel' and options ? 'm24' and not (options->'m24' ? 'error')
              order by published_at desc limit 20) t`;
      if (med.n >= 5 && (win.options.m24.views ?? 0) < Number(med.m)) {
        await mark({ at: new Date().toISOString(), winner: null, below_median: Number(med.m) });
        for (const r of live) await cleanupKeys(r);
        await telegram(`📉 ${title}: ${fmt(win)} after 24 h, under your usual ${Math.round(Number(med.m))}. Kept as a trial only, not posted to the feed.`);
        continue;
      }
    }
    let key = win.media?.[0]?.key;
    if ((!key || !(await mediaExists(key))) && win.platform_media_id) { // our file is gone: use Instagram's copy of the trial
      const rec = await recoverFromInstagram(win.platform_media_id, `post${win.id}`);
      if (rec) {
        key = rec;
        win.media = [{ key: rec, type: "video" }];
        await sql`update de.posts set media = ${sql.json(win.media)} where id = ${win.id}`;
        await log(win.id, "info", "winner's file was gone: recovered from Instagram");
      }
    }
    if (!key || !(await mediaExists(key))) {
      await mark({ at: new Date().toISOString(), winner: win.id, expired: true });
      await telegram(`🏆 ${title}: hook ${win.options?.variant} won (${fmt(win)}), but its file has expired from storage, so it can't go to the feed by itself. Reply "repost ${title}" and Dizzy re-renders it from the raw take.`);
      continue;
    }
    const [rs] = await sql`select de.next_slot('instagram', 'reel') t`;
    if (!rs.t) { await log(win.id, "warn", "no free feed-reel slot for the winner"); continue; }
    const [reel] = await sql`insert into de.posts (platform, kind, status, scheduled_at, caption, media, options, idea_slug, label, approved_at)
      values ('instagram', 'reel', 'approved', ${rs.t}, ${win.caption}, ${sql.json(win.media)},
              ${sql.json({ auto_slot: true, promoted_from: win.id, winner_of: Number(f),
                           ...(win.options?.ig_audio && !win.options?.ig_audio_refused ? { ig_audio: win.options.ig_audio } : {}) })}, ${win.idea_slug},
              ${`${title} · winner ${win.options?.variant ?? ""}`.trim()}, now()) returning id, scheduled_at`;
    await sql`insert into de.dm_rules (post_id, label, keywords, dm_text, link_url, follow_gate, trigger)
      select ${reel.id}, label, keywords, dm_text, link_url, follow_gate, trigger from de.dm_rules where post_id = ${win.id} and active`;
    let shortLine = "";
    if (!win.options?.no_short) {
      const [ss] = await sql`select de.next_slot('youtube', 'short') t`;
      if (ss.t) {
        const cap = String(win.caption ?? "");
        const yt = String(win.options?.yt_title ?? cap.split("\n").find((l: string) => l.trim()) ?? title).replace(/#\S+/g, "").trim().slice(0, 95);
        // an Instagram-music variant's file is voice only (Instagram adds the music): YouTube gets its twin with Drive BGM
        let shortMedia = win.media;
        const twinOf = win.options?.ig_audio?.short_from;
        if (twinOf) {
          const twin = rows.find((r: any) => r.options?.variant === twinOf && r.media?.[0]?.key);
          if (twin && (await mediaExists(twin.media[0].key))) shortMedia = twin.media;
        }
        const [sh] = await sql`insert into de.posts (platform, kind, status, scheduled_at, caption, media, options, idea_slug, label, approved_at)
          values ('youtube', 'short', 'approved', ${ss.t}, ${yt}, ${sql.json(shortMedia)},
                  ${sql.json({ auto_slot: true, promoted_from: win.id, promoted_with: String(reel.id), title: yt, description: cap, tags: "" })},
                  ${win.idea_slug}, ${`${title} · Short`}, now()) returning id, scheduled_at`;
        shortLine = `\nYouTube Short: ${istD(new Date(sh.scheduled_at))} IST`;
      }
    }
    await mark({ at: new Date().toISOString(), winner: win.id, reel: reel.id });
    for (const r of live) if (r.id !== win.id) await cleanupKeys(r);
    await log(reel.id, "info", `winner of family ${f}: #${win.id} (${fmt(win)})`);
    await tgCall("sendMessage", { text: `🏆 ${title}: hook ${win.options?.variant} won after 24 h.\n${board}\n\nFeed: ${istD(new Date(reel.scheduled_at))} IST${shortLine}`,
      reply_markup: { inline_keyboard: [[{ text: "⏸ Hold (keep it trial-only)", callback_data: `wh:${reel.id}` }]] } });
    out.push({ family: f, winner: win.id, reel: reel.id });
  }
  return { measured: due.length, promoted: out, kept };
}
const istD = (d: Date) =>
  d.toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
async function cleanupKeys(p: any) {
  for (const m of p.media ?? []) {
    try { if (!(await keyInUse(m.key, p.id))) await r2Delete(m.key); } catch { /* lifecycle backstop */ }
  }
  await sql`update de.posts set r2_cleaned = true where id = ${p.id}`;
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return json({ error: "POST only" }, 405);
  if (!(await checkKey(req))) return json({ error: "unauthorized" }, 401);
  const body = await req.json().catch(() => ({}));
  try {
    if (body.mode === "digest") return json(await digest());
    if (body.mode === "trials") return json(await trials());
    return json(await tick());
  } catch (e) {
    await log(null, "error", `publisher crashed: ${e}`);
    return json({ error: String(e) }, 500);
  }
});
