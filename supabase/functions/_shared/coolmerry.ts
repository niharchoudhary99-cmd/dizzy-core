// CoolMerry (HighLevel Social Planner) publishing, for client installs with DE_PUBLISHER=coolmerry.
// The client connects Instagram and YouTube inside their own CoolMerry sub-account, so they never build a Meta app.
// Dizzy hands each approved post to the Social Planner a few minutes before its slot, then reads it back after the
// slot to record the live link. What the Social Planner can't do: trial reels (posted as normal reels), Instagram's
// own music, per-reel view counts (so no automatic trial winner), and comment-to-DM (set up as a CoolMerry workflow).
//
// The `ghl` secret holds: token (Private Integration, scopes socialplanner/post.write + post.readonly +
// account.readonly), location_id, user_id, and social: { instagram: <accountId>, youtube: <accountId> }
// (tools/clients/backend.py fills `social` from the Social Planner's connected accounts).
import { log, r2Presign, secret, sql, telegram } from "./lib.ts";

const GHL = "https://services.leadconnectorhq.com";
const HAND_OVER_MIN = 10;     // hand a post to CoolMerry this many minutes before its slot
const LINK_DAYS = 3;          // media links CoolMerry fetches from stay valid this long
const STUCK_MIN = 60;         // a post CoolMerry hasn't published this long after its slot is reported once

async function cfg() {
  const c = JSON.parse(await secret("ghl"));
  if (!c.token || !c.location_id) throw new Error("the ghl secret has no token or location_id");
  return c;
}

async function call(c: any, method: string, path: string, body?: unknown) {
  const r = await fetch(GHL + path, { method, headers: { Authorization: `Bearer ${c.token}`, Version: "v3",
    Accept: "application/json", "User-Agent": "dizzy/1.0", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined });
  const text = await r.text();
  let data: any = {};
  try { data = JSON.parse(text); } catch { /* raw */ }
  return { ok: r.ok, status: r.status, data, text: text.slice(0, 400) };
}

const label = (p: any) => `#${p.id} ${p.kind.replace("_", " ")}${p.label ? ` "${p.label}"` : ""}`;
const mime = (m: any) => m.type === "video" ? "video/mp4" : /\.png$/i.test(m.key) ? "image/png" : "image/jpeg";

// The Social Planner's connected accounts (used once at setup to fill `social` in the ghl secret).
export async function accounts() {
  const c = await cfg();
  const r = await call(c, "GET", `/social-media-posting/${c.location_id}/accounts`);
  if (!r.ok) throw new Error(`CoolMerry accounts ${r.status}: ${r.text}`);
  const list = r.data?.results?.accounts ?? r.data?.accounts ?? [];
  return list.map((a: any) => ({ id: a.id, platform: a.platform, name: a.name, type: a.type, expired: a.isExpired }));
}

function body(c: any, p: any, media: any[], at: Date | null) {
  const o = p.options ?? {};
  const ig = p.platform === "instagram";
  const account = ig ? c.social?.instagram : c.social?.youtube;
  if (!account) throw new Error(`no ${p.platform} account connected in CoolMerry (ghl secret → social.${p.platform})`);
  const b: Record<string, unknown> = {
    accountIds: [account], userId: c.user_id, media,
    summary: p.kind === "story" ? undefined : (p.caption ?? ""),
    status: at ? "scheduled" : "draft",
    ...(at ? { scheduleDate: at.toISOString() } : {}),
  };
  if (ig) {
    const type = p.kind === "carousel" ? "post" : p.kind === "story" ? "story" : "reel";
    b.type = type;
    const d: Record<string, unknown> = { type };
    if (type === "reel") d.showOnFeed = o.share_to_feed !== false;
    if (type !== "story" && o.collaborators?.length)
      d.collaborators = { [account]: o.collaborators.map((h: string) => h.replace(/^@+/, "")).slice(0, 5) };
    b.instagramPostDetails = d;
  } else {
    b.type = "post";
    b.summary = o.description ?? p.caption ?? "";
    b.youtubePostDetails = { title: String(o.title || p.caption || p.label || "Untitled").slice(0, 100),
      type: p.kind === "short" ? "short" : "video", privacyLevel: "public" };
  }
  return b;
}

// Step 1 (every tick): approved Instagram/YouTube posts due within HAND_OVER_MIN go to the Social Planner.
export async function handOver(fail: (p: any, msg: string) => Promise<void>) {
  const due = await sql`update de.posts set status = 'processing', attempts = attempts + 1, processing_started_at = now()
    where id in (select id from de.posts where platform in ('instagram','youtube') and status = 'approved'
                 and scheduled_at <= now() + ${HAND_OVER_MIN + " minutes"}::interval order by scheduled_at limit 5
                 for update skip locked) returning *`;
  if (!due.length) return 0;
  const c = await cfg();
  for (const p of due) {
    try {
      const o = p.options ?? {};
      const media = [];
      for (const m of p.media ?? []) media.push({ url: await r2Presign("GET", m.key, LINK_DAYS * 86400), type: mime(m) });
      if (!media.length) { await fail(p, "no media attached"); continue; }
      if (o.cover_key && media[0].type === "video") (media[0] as any).thumbnail = await r2Presign("GET", o.cover_key, LINK_DAYS * 86400);
      const at = p.dry_run ? null : new Date(Math.max(new Date(p.scheduled_at).getTime(), Date.now() + 2 * 60e3));
      const r = await call(c, "POST", `/social-media-posting/${c.location_id}/posts`, body(c, p, media, at));
      const id = r.data?.results?.post?._id ?? r.data?.post?._id ?? r.data?.results?._id ?? r.data?._id ?? r.data?.id;
      if (!r.ok || !id) {
        if (p.attempts < 3) {
          await sql`update de.posts set status = 'approved', last_error = ${`CoolMerry ${r.status}: ${r.text}`} where id = ${p.id}`;
          await log(p.id, "warn", `CoolMerry refused (${r.status}), will retry: ${r.text}`);
        } else await fail(p, `CoolMerry refused the post (${r.status}): ${r.text}`);
        continue;
      }
      const note = p.kind === "trial_reel" ? " (as a normal reel: CoolMerry has no trial reels)" : "";
      if (p.dry_run) {
        await sql`update de.posts set status = 'dry_run_ok', published_at = now(),
          options = options || ${sql.json({ ghl_post_id: id })} where id = ${p.id}`;
        await log(p.id, "info", `dry run: saved as a CoolMerry draft ${id}`);
        await telegram(`🧪 Dry run OK: ${label(p)} is saved as a draft in CoolMerry's Social Planner. Nothing was posted.`);
        continue;
      }
      await sql`update de.posts set status = 'scheduled_native', last_error = null,
        options = options || ${sql.json({ ghl_post_id: id })} where id = ${p.id}`;
      await log(p.id, "info", `handed to CoolMerry Social Planner: ${id}, goes live ${at!.toISOString()}${note}`);
    } catch (e) {
      await fail(p, `CoolMerry hand-over: ${e}`);
    }
  }
  return due.length;
}

// Step 2 (every tick): after the slot, read each handed-over post back; record its live link or report a failure.
export async function readBack(fail: (p: any, msg: string) => Promise<void>, cleanup: (p: any) => Promise<void>) {
  const rows = await sql`select * from de.posts where status = 'scheduled_native' and options ? 'ghl_post_id'
    and scheduled_at < now() - interval '3 minutes' and (next_check_at is null or next_check_at <= now())
    order by scheduled_at limit 10`;
  if (!rows.length) return 0;
  const c = await cfg();
  for (const p of rows) {
    const r = await call(c, "GET", `/social-media-posting/${c.location_id}/posts/${p.options.ghl_post_id}`);
    const post = r.data?.results?.post ?? r.data?.post ?? r.data?.results ?? r.data;
    const st = String(post?.status ?? "");
    if (r.ok && st === "published") {
      const link = post.previewLink ?? post.permalink ?? null;
      await sql`update de.posts set status = 'published', published_at = now(), permalink = ${link},
        platform_media_id = coalesce(${post.postId ?? null}, platform_media_id), last_error = null where id = ${p.id}`;
      await log(p.id, "info", `live via CoolMerry: ${link ?? "(no link yet)"}`);
      await cleanup(p);
      await telegram(`✅ Posted: ${label(p)}\n${link ?? "(link not available yet)"}`);
    } else if (r.ok && (st === "failed" || st === "deleted")) {
      const why = post?.error ?? post?.errorMessage ?? post?.failureReason ?? st;
      await fail(p, `CoolMerry couldn't post it: ${typeof why === "string" ? why : JSON.stringify(why).slice(0, 300)}`);
    } else if (Date.now() - new Date(p.scheduled_at).getTime() > STUCK_MIN * 60e3 && !p.alerted_at) {
      await sql`update de.posts set alerted_at = now(), next_check_at = now() + interval '30 minutes' where id = ${p.id}`;
      await telegram(`⏰ ${label(p)} was due an hour ago and CoolMerry hasn't posted it yet (status: ${st || r.status}). Check the Social Planner.`);
    } else {
      await sql`update de.posts set next_check_at = now() + interval '5 minutes' where id = ${p.id}`;
    }
  }
  return rows.length;
}
