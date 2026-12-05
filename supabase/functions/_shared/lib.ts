// Shared helpers for the Distribution Engine edge functions.
// DB access goes straight to Postgres (schema `de` is not exposed through the REST API).
import postgres from "npm:postgres@3.4.4";

export const sql = postgres(Deno.env.get("SUPABASE_DB_URL")!, { prepare: false, max: 3 });

// The Instagram account this install posts for. Nihar's values are the defaults; a client install sets
// DE_IG_USER / DE_IG_USERNAME as function secrets (tools/clients/backend.py).
export const IG_USER = Deno.env.get("DE_IG_USER") || "17841402016475080"; // @theniharchoudhari
export const IG_USERNAME = Deno.env.get("DE_IG_USERNAME") || "theniharchoudhari";
// "meta" = Dizzy posts through its own Meta app (Nihar). "coolmerry" = posts go out through the client's CoolMerry
// Social Planner (no Meta app needed; no trial reels, so the winner job is off).
export const PUBLISHER = Deno.env.get("DE_PUBLISHER") || "meta";
export const GRAPH = "https://graph.facebook.com/v24.0";

const enc = new TextEncoder();
const hex = (b: ArrayBuffer | Uint8Array) =>
  [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");

export async function sha256hex(s: string) {
  return hex(await crypto.subtle.digest("SHA-256", enc.encode(s)));
}

export async function checkKey(req: Request): Promise<boolean> {
  const key = req.headers.get("x-de-key") ?? "";
  if (!key) return false;
  const h = await sha256hex(key);
  const rows = await sql`select 1 from de_private.fn_keys where sha256 = ${h} limit 1`;
  return rows.length > 0;
}

const secretCache = new Map<string, string>();
export async function secret(name: string): Promise<string> {
  if (secretCache.has(name)) return secretCache.get(name)!;
  const rows = await sql`select decrypted_secret from vault.decrypted_secrets where name = ${"de_" + name} limit 1`;
  if (!rows.length) throw new Error(`missing secret ${name}`);
  secretCache.set(name, rows[0].decrypted_secret);
  return rows[0].decrypted_secret;
}

export async function log(postId: number | null, level: string, message: string) {
  console.log(`[${level}] post ${postId ?? "-"}: ${message}`);
  await sql`insert into de.events (post_id, level, message) values (${postId}, ${level}, ${message.slice(0, 2000)})`;
}

// Dizzy's conversation memory: every message in and out of the Telegram chat, so each fresh cloud run can read
// the conversation it is part of (2026-11-28: runs answered "2. …" / "yes" with no idea what they had asked).
export async function chatLog(dir: "in" | "out", text: string | null, msgId: number | null = null,
                              replyTo: number | null = null, kind = "text") {
  try {
    await sql`insert into de.chat (dir, tg_message_id, reply_to, kind, text)
      values (${dir}, ${msgId}, ${replyTo}, ${kind}, ${text ? text.slice(0, 4000) : null})`;
  } catch (e) {
    console.error("chat log failed", e);
  }
}

export async function telegram(text: string) {
  try {
    const tok = await secret("telegram_token");
    const chat = await secret("telegram_chat_id");
    const r = await fetch(`https://api.telegram.org/bot${tok}/sendMessage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chat, text: text.slice(0, 4000), disable_web_page_preview: true }),
    });
    const j = await r.json().catch(() => ({}));
    await chatLog("out", text, j?.result?.message_id ?? null);
  } catch (e) {
    console.error("telegram failed", e);
  }
}

// ---------- Cloudflare R2 (S3 SigV4 presigned URLs) ----------
const uri = (s: string) =>
  encodeURIComponent(s).replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());

async function hmac(key: Uint8Array, msg: string) {
  const k = await crypto.subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(msg)));
}

export async function r2Presign(method: "GET" | "PUT" | "DELETE", key: string, expires = 7200) {
  const cfg = JSON.parse(await secret("r2"));
  const host = `${cfg.account_id}.r2.cloudflarestorage.com`;
  const now = new Date();
  const amz = now.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, ""); // YYYYMMDDTHHMMSSZ
  const date = amz.slice(0, 8);
  const scope = `${date}/auto/s3/aws4_request`;
  const path = "/" + cfg.bucket + "/" + key.split("/").map(uri).join("/");
  const q: Record<string, string> = {
    "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
    "X-Amz-Credential": `${cfg.access_key_id}/${scope}`,
    "X-Amz-Date": amz,
    "X-Amz-Expires": String(expires),
    "X-Amz-SignedHeaders": "host",
  };
  const cq = Object.keys(q).sort().map((k) => `${uri(k)}=${uri(q[k])}`).join("&");
  const creq = `${method}\n${path}\n${cq}\nhost:${host}\n\nhost\nUNSIGNED-PAYLOAD`;
  const sts = `AWS4-HMAC-SHA256\n${amz}\n${scope}\n${await sha256hex(creq)}`;
  let k = await hmac(enc.encode("AWS4" + cfg.secret_access_key), date);
  for (const part of ["auto", "s3", "aws4_request"]) k = await hmac(k, part);
  const sig = hex(await hmac(k, sts));
  return `https://${host}${path}?${cq}&X-Amz-Signature=${sig}`;
}

// Header-signed R2 request (SigV4), for calls a presigned URL can't make: HEAD with metadata, CopyObject.
async function r2Signed(method: "HEAD" | "PUT" | "GET", key: string, extra: Record<string, string> = {}, query: Record<string, string> = {}) {
  const cfg = JSON.parse(await secret("r2"));
  const host = `${cfg.account_id}.r2.cloudflarestorage.com`;
  const amz = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
  const date = amz.slice(0, 8);
  const scope = `${date}/auto/s3/aws4_request`;
  const path = "/" + cfg.bucket + (key ? "/" + key.split("/").map(uri).join("/") : "");
  const cq = Object.keys(query).sort().map((k) => `${uri(k)}=${uri(query[k])}`).join("&");
  const empty = await sha256hex("");
  const h: Record<string, string> = { host, "x-amz-content-sha256": empty, "x-amz-date": amz, ...extra };
  const names = Object.keys(h).sort();
  const creq = `${method}\n${path}\n${cq}\n${names.map((n) => `${n}:${h[n]}\n`).join("")}\n${names.join(";")}\n${empty}`;
  const sts = `AWS4-HMAC-SHA256\n${amz}\n${scope}\n${await sha256hex(creq)}`;
  let k = await hmac(enc.encode("AWS4" + cfg.secret_access_key), date);
  for (const part of ["auto", "s3", "aws4_request"]) k = await hmac(k, part);
  const sig = hex(await hmac(k, sts));
  const headers: Record<string, string> = { ...h, Authorization:
    `AWS4-HMAC-SHA256 Credential=${cfg.access_key_id}/${scope}, SignedHeaders=${names.join(";")}, Signature=${sig}` };
  delete headers.host;
  return await fetch(`https://${host}${path}${cq ? "?" + cq : ""}`, { method, headers, body: method === "PUT" ? "" : undefined });
}

// Every object under a prefix (key + last-modified). ListObjectsV2, up to 10 pages of 1,000.
export async function r2List(prefix: string): Promise<{ key: string; modified: number }[]> {
  const out: { key: string; modified: number }[] = [];
  let token = "";
  for (let page = 0; page < 10; page++) {
    const r = await r2Signed("GET", "", {}, { "list-type": "2", prefix, ...(token ? { "continuation-token": token } : {}) });
    const xml = await r.text();
    if (!r.ok) throw new Error(`R2 list ${r.status}: ${xml.slice(0, 200)}`);
    for (const m of xml.matchAll(/<Contents>([\s\S]*?)<\/Contents>/g)) {
      const key = m[1].match(/<Key>([\s\S]*?)<\/Key>/)?.[1] ?? "";
      const lm = m[1].match(/<LastModified>([\s\S]*?)<\/LastModified>/)?.[1] ?? "";
      if (key) out.push({ key: key.replace(/&amp;/g, "&"), modified: new Date(lm).getTime() });
    }
    token = xml.match(/<NextContinuationToken>([\s\S]*?)<\/NextContinuationToken>/)?.[1] ?? "";
    if (!token) break;
  }
  return out;
}

// The bucket's auto-delete rule removes uploads after ~2-3 days, even ones still waiting to post (2026-12-01: 35 files of
// approved reels vanished; Instagram answered 2207076). Copying an object onto itself resets its age, so anything still
// in use is refreshed once it is older than `maxAgeH`. Returns "fresh" | "refreshed" | "missing" | "error".
// `keepDays` (optional): stop refreshing once the object is that old, counted from its first upload ("born", kept in
// x-amz-meta-born across refreshes), so a cache can expire on its own after a set time ("expired").
export async function r2KeepAlive(key: string, maxAgeH = 20, keepDays = 0) {
  try {
    const head = await r2Signed("HEAD", key);
    if (head.status === 404) return "missing";
    if (!head.ok) return "error";
    const modified = new Date(head.headers.get("last-modified") ?? 0).getTime();
    const age = Date.now() - modified;
    if (age < maxAgeH * 3600e3) return "fresh";
    const born = Number(head.headers.get("x-amz-meta-born") ?? 0) || modified;
    if (keepDays && Date.now() - born > keepDays * 86400e3) return "expired";
    const cfg = JSON.parse(await secret("r2"));
    const ctype = head.headers.get("content-type") ?? (key.endsWith(".mp4") ? "video/mp4" : "image/jpeg");
    const r = await r2Signed("PUT", key, { "x-amz-copy-source": "/" + cfg.bucket + "/" + key.split("/").map(uri).join("/"),
      "x-amz-metadata-directive": "REPLACE", "content-type": ctype, "x-amz-meta-born": String(born) });
    await r.body?.cancel();
    return r.ok ? "refreshed" : "error";
  } catch { return "error"; }
}

export async function r2Delete(key: string) {
  const r = await fetch(await r2Presign("DELETE", key, 600), { method: "DELETE" });
  return r.status;
}

// ---------- Meta Graph ----------
export async function graph(method: "GET" | "POST", path: string, params: Record<string, string> = {}) {
  const token = await secret("meta_page_token");
  const p = new URLSearchParams({ ...params, access_token: token });
  const url = method === "GET" ? `${GRAPH}/${path}?${p}` : `${GRAPH}/${path}`;
  const r = await fetch(url, method === "GET" ? {} : { method: "POST", body: p });
  const text = await r.text();
  let data: any = {};
  try { data = JSON.parse(text); } catch { /* keep raw */ }
  return { ok: r.ok && !data.error, status: r.status, data, text };
}

// ---------- Telegram (any method; logs what Nihar sees) ----------
export async function tgCall(method: string, body: Record<string, unknown>) {
  const tok = await secret("telegram_token");
  const chat = await secret("telegram_chat_id");
  const r = await fetch(`https://api.telegram.org/bot${tok}/${method}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: chat, ...body }),
  });
  const j = await r.json().catch(() => ({}));
  if (j?.ok && ["sendMessage", "sendVideo", "sendPhoto", "copyMessage"].includes(method)) {
    const t = String(body.text ?? body.caption ?? "");
    await chatLog("out", method === "sendMessage" ? t : `[${method.replace("send", "").replace("copyMessage", "video")}] ${t}`,
      j.result?.message_id ?? null, null, method === "sendMessage" ? "text" : "card");
  }
  return j;
}

// ---------- R2 media still needed? ----------
// A key can be shared: a trial-reel winner's file is reused by its feed reel and its YouTube Short.
export async function keyInUse(key: string, exceptId: number) {
  const rows = await sql`select 1 from de.posts where id <> ${exceptId} and media @> ${sql.json([{ key }])}
    and (status in ('draft','changes_requested','approved','processing')
         or (kind = 'trial_reel' and status = 'published' and options ? 'family' and not options ? 'resolved'))
    limit 1`;
  return rows.length > 0;
}

export async function mediaExists(key: string) {
  try {
    const r = await fetch(await r2Presign("GET", key, 300), { headers: { Range: "bytes=0-0" } });
    await r.body?.cancel();
    return r.status === 200 || r.status === 206;
  } catch { return true; } // network hiccup: don't throw a draft away over it
}

// ---------- Review queue: ONE card on screen at a time (Nihar, 2026-11-28: "I get lost in the chats") ----------
// A card = one draft, or one reel "family" (an idea's 2-3 versions A/B/C, each an entirely different video, posted as
// trial reels a day apart; one Approve covers them all and the best one goes to the feed by itself). Drafts wait in de.posts (status draft, options.card) until their turn.
export async function family(p: any, db: any = sql) {
  const f = p.options?.family;
  if (!f) return [p];
  return await db`select * from de.posts where options->>'family' = ${String(f)} order by options->>'variant', id`;
}

const waitingHeads = (db: any = sql) => db`select * from de.posts where status = 'draft' and options ? 'card'
    and (not options ? 'family' or options->>'family' = id::text)
  order by coalesce((options->>'q')::bigint, id)`;

export function baseLabel(label: string | null) {
  return (label ?? "").replace(/\s*·\s*(hook|version)\s+[A-Z]\b.*$/i, "").replace(/\s*·\s*(motion|B-roll)\s*$/i, "").trim();
}

async function renderCard(head: any, waiting: number) {
  const fam = (await family(head)).filter((r: any) => r.status === "draft");
  const card = head.options.card ?? {};
  const isFam = !!head.options?.family;
  let text: string;
  if (isFam) {
    const lines = fam.map((r: any) => `${r.options?.variant ?? "?"}${r.id === head.id ? " ▶️" : ""}: ${r.options?.hook ? `"${r.options.hook}"` : (r.label ?? "").split("·").slice(1).join("·").trim()}${r.options?.look ? ` · ${r.options.look}` : ""}`);
    text = `🎬 ${baseLabel(head.label) || `Reel #${head.id}`}${head.dry_run ? " · DRY RUN" : ""}\n` +
      (PUBLISHER === "coolmerry"  // no trial reels through CoolMerry: every version is a normal reel
        ? (fam.length > 1 ? `Approve once: these ${fam.length} versions post as reels, a day apart.\n` : `Approve once: it posts as a reel in its slot.\n`)
        : fam.length > 1
        ? `Approve once: these ${fam.length} versions go out as trial reels a day apart, and the one with the most views at 24 h goes to your feed + YouTube Shorts by itself.\n`
        : `Approve once: it runs as a trial reel and goes to your feed + YouTube Shorts if it beats your usual trial views.\n`) +
      lines.join("\n") + `\n\n${(head.caption ?? "").slice(0, 380)}${(head.caption ?? "").length > 380 ? "…" : ""}`;
  } else {
    text = `#${head.id} · ${card.text ?? head.caption ?? ""}`;
  }
  const more = waiting - 1;
  if (more > 0) text += `\n\n📥 ${more} more after this`;
  const kb: any[][] = [[{ text: isFam && fam.length > 1 ? `✅ Approve (${fam.length} versions)` : "✅ Approve", callback_data: `ap:${head.id}` }]];
  const extra: any[] = [];
  if (isFam && fam.length > 1) extra.push({ text: "▶️ Other versions", callback_data: `fv:${head.id}` });
  if ((head.caption ?? "").length > 380 || (card.text ?? "").length > 1000) extra.push({ text: "📝 Full text", callback_data: `fc:${head.id}` });
  if (card.storyboard) extra.push({ text: "🧩 Storyboard", callback_data: `sb:${head.id}` });
  if (extra.length) kb.push(extra);
  kb.push([{ text: "✏️ Edit", callback_data: `ed:${head.id}` }, { text: "🗑 Kill", callback_data: `ki:${head.id}` }]);
  if (waiting >= 3) kb.push([{ text: `✅✅ Approve all ${waiting} waiting`, callback_data: "aa:0" }]);
  return { text, kb };
}

async function sendCard(head: any, waiting: number) {
  const { text, kb } = await renderCard(head, waiting);
  const card = head.options.card ?? {};
  const markup = { inline_keyboard: kb };
  const cap = text.slice(0, 1024);
  let j: any = null;
  if (card.copy_of) {
    j = await tgCall("copyMessage", { from_chat_id: await secret("telegram_chat_id"), message_id: card.copy_of, caption: cap, reply_markup: markup });
  } else if (card.video) {
    j = await tgCall("sendVideo", { video: await r2Presign("GET", card.video, 3600), caption: cap, reply_markup: markup,
      supports_streaming: true, ...(card.width ? { width: card.width, height: card.height, duration: card.duration } : {}) });
  } else if (card.photo) {
    j = await tgCall("sendPhoto", { photo: await r2Presign("GET", card.photo, 3600), caption: cap, reply_markup: markup });
  } else if (card.album?.length) {
    const media = await Promise.all(card.album.slice(0, 10).map(async (a: any) =>
      ({ type: a.type === "video" ? "video" : "photo", media: await r2Presign("GET", a.key, 3600) })));
    await tgCall("sendMediaGroup", { media });
  }
  if (!j?.ok) j = await tgCall("sendMessage", { text: text.slice(0, 4000), reply_markup: markup, disable_web_page_preview: true });
  if (!j?.ok) throw new Error(`card send failed: ${JSON.stringify(j).slice(0, 200)}`);
  const mid = j.result.message_id;
  await sql`update de.posts set tg_preview_message_id = ${mid} where id = ${head.id}`;
  await sql`insert into de.bot_state (k, v) values ('card', ${sql.json({ post_id: head.id, message_id: mid })})
    on conflict (k) do update set v = excluded.v, at = now()`;
  return mid;
}

// Show the next card if none is on screen (or `resend`: show the current one again at the bottom of the chat).
export async function showNextCard(opts: { resend?: boolean } = {}) {
  return await sql.begin(async (tx: any) => {
    await tx`select pg_advisory_xact_lock(4242)`;
    const [cur] = await tx`select v from de.bot_state where k = 'card'`;
    let curPost: any = null;
    if (cur?.v?.post_id) [curPost] = await tx`select * from de.posts where id = ${cur.v.post_id}`;
    const curLive = curPost && curPost.status === "draft";
    if (curLive && !opts.resend) return { showing: curPost.id };
    if (curLive && opts.resend && cur.v.message_id) {
      await tgCall("editMessageReplyMarkup", { message_id: cur.v.message_id, reply_markup: { inline_keyboard: [] } });
    }
    let pick = curLive && opts.resend ? curPost : null;
    for (let guard = 0; guard < 30; guard++) {
      const heads = await waitingHeads(tx);
      if (!heads.length) {
        await tx`delete from de.bot_state where k = 'card'`;
        return { empty: true };
      }
      const head = pick ?? heads[0];
      pick = null;
      // R2 auto-deletes old uploads: a draft whose file is gone can't publish, so drop it instead of showing it
      const keys = (await family(head, tx)).flatMap((r: any) => (r.media ?? []).map((m: any) => m.key));
      if (keys.length && !(await mediaExists(keys[0]))) {
        for (const r of await family(head, tx)) await tx`update de.posts set status = 'cancelled' where id = ${r.id} and status = 'draft'`;
        await log(head.id, "warn", "draft dropped from review: its media expired in R2");
        continue;
      }
      const mid = await sendCard(head, heads.length);
      return { shown: head.id, message_id: mid, waiting: heads.length };
    }
    return { error: "too many expired drafts" };
  });
}
