// Comment -> DM and DM/story-reply keyword automations for @theniharchoudhari (official Instagram API, no webhooks).
// Cron calls this every minute. It reads new comments on the posts that have a rule,
// sends ONE private reply per matching comment (Meta's rule), optionally replies publicly,
// and for follow-gated rules checks the DM threads for answers and sends the link only to followers.
// Auth: x-de-key (cron or Mac).
import { checkKey, graph, IG_USER, IG_USERNAME, log, sql, telegram } from "../_shared/lib.ts";

const json = (o: unknown, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json" } });
const WINDOW_MS = 7 * 24 * 3600e3; // private replies allowed for 7 days after the comment
const HOURLY_CAP = 150;           // Meta allows ~200 automated DMs/hour; stay under it
const DEFAULT_PUBLIC = ["Sent! Check your DMs 📩", "Just sent it to your DMs 🙌", "Check your inbox 👀", "Done, it's in your DMs ✅"];

const norm = (s: string) => s.normalize("NFKD").toUpperCase();
function matches(rule: any, text: string) {
  const kws: string[] = rule.keywords ?? [];
  if (!kws.length) return true;
  const t = norm(text ?? "");
  return kws.some((k) => new RegExp(`(^|[^\\p{L}\\p{N}])${norm(k).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}([^\\p{L}\\p{N}]|$)`, "u").test(t));
}

function linkMessage(rule: any, text: string) {
  if (!rule.link_url) return { text };
  return {
    attachment: {
      type: "template",
      payload: { template_type: "button", text: text.slice(0, 640),
        buttons: [{ type: "web_url", url: rule.link_url, title: (rule.link_title || "Open it here").slice(0, 20) }] },
    },
  };
}

async function send(recipient: Record<string, string>, message: any) {
  const body = { recipient: JSON.stringify(recipient), message: JSON.stringify(message) };
  let r = await graph("POST", `${IG_USER}/messages`, body);
  if (!r.ok && message.attachment) { // template not accepted here -> plain text with the link
    const p = message.attachment.payload;
    r = await graph("POST", `${IG_USER}/messages`, { recipient: body.recipient,
      message: JSON.stringify({ text: `${p.text}\n\n${p.buttons[0].url}` }) });
  }
  return r;
}

async function alertOnce(key: string, text: string) {
  const [r] = await sql`select at from de.bot_state where k = ${key}`;
  if (r && Date.now() - new Date(r.at).getTime() < 12 * 3600e3) return;
  await sql`insert into de.bot_state (k, v) values (${key}, '{}'::jsonb) on conflict (k) do update set at = now()`;
  await telegram(text);
}

async function recentMedia() {
  const r = await graph("GET", `${IG_USER}/media`, { fields: "id,timestamp", limit: "12" });
  return (r.data?.data ?? []).filter((m: any) => Date.now() - new Date(m.timestamp).getTime() < WINDOW_MS).map((m: any) => m.id);
}

async function comments(mediaId: string) {
  const out: any[] = [];
  let params: Record<string, string> = { fields: "id,text,timestamp,username,from{id,username}", limit: "50" };
  for (let page = 0; page < 4; page++) {
    const r = await graph("GET", `${mediaId}/comments`, params);
    if (!r.ok) throw new Error(`comments ${mediaId}: ${r.data?.error?.message ?? r.status}`);
    out.push(...(r.data?.data ?? []));
    const after = r.data?.paging?.cursors?.after;
    if (!r.data?.paging?.next || !after) break;
    params = { ...params, after };
  }
  return out;
}

async function handleComment(rule: any, mediaId: string, c: any) {
  const fromId = c.from?.id ?? null;
  if (fromId === IG_USER || c.username === IG_USERNAME) return;
  const at = new Date(c.timestamp).getTime();
  if (at < new Date(rule.starts_at).getTime() || Date.now() - at > WINDOW_MS) return;
  if (!matches(rule, c.text)) return;
  // claim it (one DM per comment, ever)
  const claimed = await sql`insert into de.dm_log (comment_id, rule_id, media_id, from_id, username, comment)
    values (${c.id}, ${rule.id}, ${mediaId}, ${fromId}, ${c.username ?? c.from?.username ?? null}, ${(c.text ?? "").slice(0, 500)})
    on conflict (comment_id) do nothing returning comment_id`;
  if (!claimed.length) return;

  const gated = rule.follow_gate;
  const message = gated
    ? { text: rule.dm_text, quick_replies: [{ content_type: "text", title: "Send it 👉", payload: `gate:${rule.id}` }] }
    : linkMessage(rule, rule.dm_text);
  let r = await send({ comment_id: c.id }, message);
  if (!r.ok && gated) r = await send({ comment_id: c.id }, { text: `${rule.dm_text}\n\nReply "send" and I'll drop it here.` });
  if (!r.ok) {
    const err = r.data?.error?.message ?? r.text.slice(0, 200);
    await sql`update de.dm_log set status = 'failed', error = ${err}, updated_at = now() where comment_id = ${c.id}`;
    await log(null, "error", `dm rule ${rule.id}: comment ${c.id} failed: ${err}`);
    await alertOnce(`dm_alert_${rule.id}`, `⚠️ Comment-to-DM rule #${rule.id} couldn't send a DM: ${err}`);
    return;
  }
  await sql`update de.dm_log set status = ${gated ? "gated" : "sent"}, message_id = ${r.data.message_id ?? null},
    from_id = coalesce(${r.data.recipient_id ?? null}, from_id), updated_at = now() where comment_id = ${c.id}`;
  await sql`update de.dm_rules set sent_count = sent_count + 1 where id = ${rule.id}`;

  const replies: string[] = rule.public_replies?.length ? rule.public_replies : DEFAULT_PUBLIC;
  if (replies[0] !== "-") {
    const pr = await graph("POST", `${c.id}/replies`, { message: replies[Math.floor(Math.random() * replies.length)] });
    if (pr.ok) await sql`update de.dm_log set replied_publicly = true where comment_id = ${c.id}`;
  }
}

// DM threads (story replies arrive here too). Read once per tick, only when something needs them.
// Meta sometimes refuses a big read ("Please reduce the amount of data…", code 1): step down and retry.
// 15 newest threads x 3 messages covers a minute of activity with plenty of margin (the check runs every minute).
async function conversations() {
  let last: any = null;
  for (const [threads, msgs] of [[15, 3], [8, 2], [4, 2]]) {
    const r = await graph("GET", `${IG_USER}/conversations`, { platform: "instagram",
      fields: `updated_time,messages.limit(${msgs}){id,message,from,created_time}`, limit: String(threads) });
    if (r.ok) return r.data?.data ?? [];
    last = r;
    const msg = String(r.data?.error?.message ?? "");
    if (!/reduce the amount of data/i.test(msg) && r.data?.error?.code !== 1) break; // a real error: don't retry
  }
  const err = String(last?.data?.error?.message ?? last?.status);
  if (/reduce the amount of data/i.test(err)) {
    await log(null, "warn", `conversations read refused as too big even at 4 threads; skipped this minute`);
    return null; // transient on Meta's side; next minute retries, no need to alarm Nihar
  }
  await alertOnce("dm_alert_conversations", `⚠️ DM automations can't read your DMs: ${err}`);
  return null;
}

async function isFollower(igsid: string) {
  const prof = await graph("GET", igsid, { fields: "is_user_follow_business" });
  return prof.data?.is_user_follow_business === true;
}

// Keyword in a DM or a story reply -> send the rule's DM (once per person per rule per 24 h).
async function dmKeywordSweep(convs: any[], rules: any[]) {
  let sent = 0;
  for (const conv of convs) {
    for (const m of conv.messages?.data ?? []) {
      const from = String(m.from?.id ?? "");
      if (!from || from === IG_USER || m.from?.username === IG_USERNAME) continue;
      const at = new Date(m.created_time).getTime();
      if (Date.now() - at > 24 * 3600e3) continue; // outside Meta's 24 h reply window
      const rule = rules.find((r: any) => at >= new Date(r.starts_at).getTime() && r.keywords?.length && matches(r, m.message ?? ""));
      if (!rule) continue;
      const [recent] = await sql`select 1 from de.dm_log where rule_id = ${rule.id} and from_id = ${from}
        and status in ('sent','unlocked') and at > now() - interval '24 hours' limit 1`;
      if (recent) continue;
      const claimed = await sql`insert into de.dm_log (comment_id, rule_id, from_id, username, comment)
        values (${"msg:" + m.id}, ${rule.id}, ${from}, ${m.from?.username ?? null}, ${(m.message ?? "").slice(0, 500)})
        on conflict (comment_id) do nothing returning comment_id`;
      if (!claimed.length) continue;
      if (rule.follow_gate && !(await isFollower(from))) {
        const kw = rule.keywords[0];
        await send({ id: from }, { text: rule.gate_text || `Follow me first 🙂 then send ${kw} again and I'll drop it here.` });
        await sql`update de.dm_log set status = 'asked_to_follow', updated_at = now() where comment_id = ${"msg:" + m.id}`;
        continue;
      }
      const r = await send({ id: from }, linkMessage(rule, rule.dm_text));
      await sql`update de.dm_log set status = ${r.ok ? "sent" : "failed"}, error = ${r.ok ? null : r.data?.error?.message ?? r.text.slice(0, 200)},
        message_id = ${r.data?.message_id ?? null}, updated_at = now() where comment_id = ${"msg:" + m.id}`;
      if (r.ok) { sent++; await sql`update de.dm_rules set sent_count = sent_count + 1 where id = ${rule.id}`; }
      else await alertOnce(`dm_alert_${rule.id}`, `⚠️ DM keyword rule #${rule.id} couldn't reply: ${r.data?.error?.message ?? r.status}`);
    }
  }
  return sent;
}

// Follow gate: people who got the gated DM and answered -> follower? send the link : ask them to follow.
async function gateSweep(convs: any[] | null) {
  const waiting = await sql`select l.*, r.dm_text, r.link_url, r.link_title, r.gate_text from de.dm_log l
    join de.dm_rules r on r.id = l.rule_id where l.status = 'gated' and l.updated_at > now() - interval '24 hours'`;
  if (!waiting.length || !convs) return 0;
  const byUser = new Map(waiting.map((w: any) => [String(w.from_id), w]));
  let done = 0;
  for (const conv of convs) {
    for (const m of conv.messages?.data ?? []) {
      const w: any = byUser.get(String(m.from?.id));
      if (!w || new Date(m.created_time) <= new Date(w.updated_at)) continue;
      const follows = await isFollower(String(w.from_id));
      if (follows) {
        const s = await send({ id: String(w.from_id) }, linkMessage(w, w.link_url ? "Here it is 👇" : w.dm_text));
        await sql`update de.dm_log set status = ${s.ok ? "unlocked" : "failed"}, error = ${s.ok ? null : s.data?.error?.message ?? null},
          updated_at = now() where comment_id = ${w.comment_id}`;
      } else {
        await send({ id: String(w.from_id) }, { text: w.gate_text || "Looks like you're not following yet 🙂 Hit follow on my profile, then reply here and I'll send it." });
        await sql`update de.dm_log set updated_at = now() where comment_id = ${w.comment_id}`;
      }
      done++;
      byUser.delete(String(m.from?.id));
      break;
    }
  }
  return done;
}

async function tick() {
  const all = await sql`select * from de.dm_rules where active and (expires_at is null or expires_at > now())
    and (media_id is not null or post_id is null) order by id`;
  await sql`update de.dm_rules set active = false where active and expires_at < now()`;
  const rules = all.filter((r: any) => r.trigger !== "dm");
  const dmRules = all.filter((r: any) => r.trigger === "dm");
  if (!all.length) return { rules: 0 };
  const [{ n }] = await sql`select count(*)::int n from de.dm_log where status <> 'failed' and at > now() - interval '1 hour'`;
  if (n >= HOURLY_CAP) return { capped: n };
  const globalRules = rules.filter((r: any) => !r.media_id);
  // (rules = comment rules only; DM-keyword rules are handled from the DM threads below)
  const media = new Map<string, any[]>();
  for (const r of rules.filter((r: any) => r.media_id)) media.set(r.media_id, [...(media.get(r.media_id) ?? []), r]);
  if (globalRules.length) for (const id of await recentMedia()) media.set(id, [...(media.get(id) ?? []), ...globalRules]);
  let seen = 0;
  for (const [mediaId, rs] of media) {
    let list: any[] = [];
    try { list = await comments(mediaId); } catch (e) {
      await alertOnce(`dm_alert_media_${mediaId}`, `⚠️ Comment-to-DM can't read comments: ${String(e).slice(0, 200)}`);
      continue;
    }
    seen += list.length;
    for (const c of list) {
      const rule = rs.find((r: any) => matches(r, c.text)); // post-specific rules first (they come first in rs)
      if (rule) await handleComment(rule, mediaId, c);
    }
  }
  const [{ g }] = await sql`select count(*)::int g from de.dm_log where status = 'gated' and updated_at > now() - interval '24 hours'`;
  const convs = dmRules.length || g ? await conversations() : null;
  const gated = await gateSweep(convs);
  const dmSent = convs && dmRules.length ? await dmKeywordSweep(convs, dmRules) : 0;
  return { rules: rules.length, dmRules: dmRules.length, media: media.size, comments: seen, gated, dmSent };
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return json({ error: "POST only" }, 405);
  if (!(await checkKey(req))) return json({ error: "unauthorized" }, 401);
  try {
    return json(await tick());
  } catch (e) {
    await log(null, "error", `de-dm: ${e}`);
    return json({ error: String(e) }, 500);
  }
});
