// Telegram webhook for @DistributionAgentBot (always on, Mac not needed).
// - Anything Nihar sends -> inbox (files up to 20 MB copied into R2).
// - Approve / Edit / Kill buttons on previews.
// Auth: Telegram's X-Telegram-Bot-Api-Secret-Token header must match the Vault secret,
// and only Nihar's chat id is served.
import { baseLabel, chatLog, family, graph, IG_USER, keyInUse, log, PUBLISHER, r2Delete, r2Presign, secret, showNextCard, sql } from "../_shared/lib.ts";

const TG_MAX = 20 * 1024 * 1024; // Telegram cloud bot API download limit
const ok = () => new Response("ok");
const ist = (d: Date) =>
  d.toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });

async function tg(method: string, body: Record<string, unknown>) {
  const tok = await secret("telegram_token");
  const r = await fetch(`https://api.telegram.org/bot${tok}/${method}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const j = await r.json().catch(() => ({}));
  if (method === "sendMessage" && j?.ok) await chatLog("out", String(body.text ?? ""), j.result?.message_id ?? null);
  return j;
}
const say = async (text: string, extra: Record<string, unknown> = {}) =>
  tg("sendMessage", { chat_id: await secret("telegram_chat_id"), text, disable_web_page_preview: true, ...extra });

async function macAsleepNote() {
  const [rn] = await sql`select v from de.bot_state where k = 'runner'`;
  if (rn?.v?.mode === "cloud") return " Dizzy picks it up in the cloud within 5 min.";
  const [r] = await sql`select at from de.bot_state where k = 'mac_seen'`;
  if (!r || Date.now() - new Date(r.at).getTime() > 15 * 60e3) return " Your Mac looks asleep, so it'll be processed when it wakes.";
  return "";
}

async function saveFile(msg: any) {
  const f = msg.video ?? msg.voice ?? msg.audio ?? msg.document ?? msg.video_note ??
    (msg.photo ? msg.photo[msg.photo.length - 1] : null);
  if (!f) {
    await say("I can take text, voice notes, videos, photos and files.");
    return null;
  }
  const type = msg.video || msg.video_note ? "video" : msg.voice ? "voice" : msg.audio ? "audio" : msg.photo ? "photo" : "document";
  const name = f?.file_name ?? `${type}-${msg.message_id}${type === "photo" ? ".jpg" : type === "voice" ? ".ogg" : type === "video" ? ".mp4" : ""}`;
  if ((f?.file_size ?? 0) > TG_MAX) {
    const [row] = await sql`insert into de.inbox (tg_message_id, type, text, file_name, file_size)
      values (${msg.message_id}, 'too_big', ${msg.caption ?? null}, ${name}, ${f.file_size}) returning id`;
    await say(`That file is ${(f.file_size / 1048576).toFixed(0)} MB. Telegram only lets bots download up to 20 MB, so put it in Google Drive › Dizzy › 00 Drop Here instead (the Drive app on your phone works). Dizzy picks it up from there within 5 min. (Inbox #${row.id} noted.)`);
    return;
  }
  const tok = await secret("telegram_token");
  const info = await tg("getFile", { file_id: f.file_id });
  const fileResp = await fetch(`https://api.telegram.org/file/bot${tok}/${info.result.file_path}`);
  const bytes = new Uint8Array(await fileResp.arrayBuffer());
  const d = new Date().toISOString().slice(0, 10).replace(/-/g, "");
  const key = `inbox/${d}/${msg.message_id}-${name.replace(/[^\w.\-]+/g, "_")}`;
  const put = await fetch(await r2Presign("PUT", key, 600), { method: "PUT", body: bytes });
  if (!put.ok) throw new Error(`R2 put ${put.status}`);
  return { type, name, size: bytes.length, key };
}


// ---------- Comment -> DM setup (/dm, /dms) ----------
const setState = (v: unknown) => sql`insert into de.bot_state (k, v) values ('awaiting_dm', ${sql.json(v as any)})
  on conflict (k) do update set v = excluded.v, at = now()`;
const clearState = () => sql`delete from de.bot_state where k = 'awaiting_dm'`;

async function dmStart() {
  const r = await graph("GET", `${IG_USER}/media`, { fields: "id,caption,timestamp,media_product_type,is_shared_to_feed", limit: "8" });
  const rows = (r.data?.data ?? []).map((m: any) => {
    const d = new Date(m.timestamp).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short" });
    const cap = (m.caption ?? "").replace(/\s+/g, " ").slice(0, 34);
    const kind = m.media_product_type !== "REELS" ? "Post" : m.is_shared_to_feed === false ? "Trial reel" : "Reel";
    return [{ text: `${d} · ${kind} · ${cap || "(no caption)"}`, callback_data: `dp:${m.id}` }];
  });
  rows.push([{ text: "📌 Every post (last 7 days + new ones)", callback_data: "dp:all" }]);
  rows.push([{ text: "💬 Story replies & DMs (keyword in a DM)", callback_data: "dp:dms" }]);
  await clearState();
  return say("Comment-to-DM: which post?", { reply_markup: { inline_keyboard: rows } });
}

async function dmList() {
  const rules = await sql`select id, label, keywords, follow_gate, sent_count, media_id, post_id, trigger, expires_at from de.dm_rules
    where active and (expires_at is null or expires_at > now()) order by id`;
  if (!rules.length) return say("No comment-to-DM rules running. Send /dm to set one up.");
  for (const r of rules) {
    const kw = r.keywords?.length ? r.keywords.join(", ") : "any comment";
    await say(`#${r.id} · ${r.label ?? (r.media_id ? "one post" : r.post_id ? `post #${r.post_id} (once it's live)` : "every post")}\n${r.trigger === "dm" ? "DM / story reply" : "Comment"}: ${kw}${r.expires_at ? ` · until ${ist(new Date(r.expires_at))}` : ""}${r.follow_gate ? " · followers only" : ""}\nDMs sent: ${r.sent_count}`,
      { reply_markup: { inline_keyboard: [[{ text: "Stop", callback_data: `dx:${r.id}` }]] } });
  }
}

async function dmStep(st: any, text: string) {
  if (st.step === "keyword") {
    if (st.trigger === "dm" && /^any$/i.test(text.trim())) return say("For DMs I need a keyword (otherwise every DM would get it). Which word?");
    const kws = /^any$/i.test(text.trim()) ? [] : text.split(/[,\n]/).map((k) => k.trim().replace(/^["']|["']$/g, "")).filter(Boolean).slice(0, 10);
    await setState({ ...st, step: "message", keywords: kws });
    return say(`Got it: ${kws.length ? kws.join(", ") : "any comment"}.\n\nNow send the DM they should get. Put the link in it if there is one (it becomes a button).`);
  }
  if (st.step === "message") {
    const url = text.match(/https?:\/\/\S+/)?.[0] ?? null;
    const body = (url ? text.replace(url, "") : text).trim() || "Here you go 👇";
    await setState({ ...st, step: "gate", dm_text: body.slice(0, 900), link_url: url });
    return say(`Send it to everyone who ${st.trigger === "dm" ? "messages the keyword" : "comments"}, or only to people who follow you?`, { reply_markup: { inline_keyboard: [[
      { text: "Everyone", callback_data: "dg:0" }, { text: "Followers only", callback_data: "dg:1" }]] } });
  }
  return say("Tap one of the buttons above, or /cancel.");
}

async function dmCallback(cb: any, action: string, arg: string) {
  const answer = (t: string) => tg("answerCallbackQuery", { callback_query_id: cb.id, text: t });
  const clearButtons = () => tg("editMessageReplyMarkup", { chat_id: cb.message.chat.id, message_id: cb.message.message_id, reply_markup: { inline_keyboard: [] } });
  if (action === "dx") {
    await sql`update de.dm_rules set active = false where id = ${Number(arg)}`;
    await clearButtons();
    await answer("Stopped");
    return say(`⏹ Comment-to-DM #${arg} stopped.`);
  }
  if (action === "dp") {
    const label = arg === "all" ? "every post" : arg === "dms" ? "story replies & DMs" : (cb.message.reply_markup?.inline_keyboard ?? []).flat().find((b: any) => b.callback_data === cb.data)?.text ?? "one post";
    await setState({ step: "keyword", media_id: arg === "all" || arg === "dms" ? null : arg, label, trigger: arg === "dms" ? "dm" : "comment" });
    await clearButtons();
    await answer("OK");
    return say(arg === "dms" ? "Story replies & DMs\n\nWhich word should people send you? (e.g. GUIDE — several are fine, separated by commas.) Put \"Reply GUIDE\" on the story frame."
      : `Post: ${label}\n\nWhich word should people comment? (e.g. GUIDE — several are fine, separated by commas. Send ANY to answer every comment.)`);
  }
  if (action === "dg") {
    const [st] = await sql`select v from de.bot_state where k = 'awaiting_dm'`;
    const v = st?.v;
    if (!v?.dm_text) return answer("Start again with /dm");
    const gate = arg === "1";
    const [rule] = await sql`insert into de.dm_rules (media_id, label, keywords, dm_text, link_url, follow_gate, trigger)
      values (${v.media_id}, ${v.label}, ${v.keywords ?? []}, ${v.dm_text}, ${v.link_url}, ${gate}, ${v.trigger === "dm" ? "dm" : "comment"}) returning id`;
    await clearState();
    await clearButtons();
    await answer("Live");
    await log(null, "info", `dm rule ${rule.id} created from Telegram`);
    return say(`✅ Comment-to-DM #${rule.id} is live on ${v.label}.\n${v.trigger === "dm" ? "Keyword in a DM or story reply" : "Comment"}: ${v.keywords?.length ? v.keywords.join(", ") : "anything"} → DM: "${v.dm_text.slice(0, 120)}"${v.link_url ? " + link button" : ""}${gate ? "\nFollowers only: non-followers are asked to follow first." : ""}\n\nIt checks every minute. /dms shows what's running.`,
      { reply_markup: { inline_keyboard: [[{ text: "Stop", callback_data: `dx:${rule.id}` }]] } });
  }
  return answer("Unknown button");
}

async function onMessage(msg: any) {
  const text: string | undefined = msg.text;
  // remember what he said and which message he swiped to reply to
  const file = msg.voice ? "voice note" : msg.audio ? "audio" : msg.video || msg.video_note ? "video" : msg.photo ? "photo" : msg.document ? `file ${msg.document.file_name ?? ""}` : null;
  await chatLog("in", text ?? [file ? `[${file}]` : null, msg.caption].filter(Boolean).join(" "),
    msg.message_id, msg.reply_to_message?.message_id ?? null, file ? (msg.voice ? "voice" : "file") : "text");
  // commands
  if (text?.startsWith("/start") || text?.startsWith("/help")) {
    if (PUBLISHER === "coolmerry") return say("Send me anything: thoughts, voice notes, briefs, short clips (up to 20 MB). Anything bigger (raw footage, B-roll, screenshots, photos, or a whole folder for one video with its assets): drop it in Google Drive › Dizzy › 00 Drop Here and I sort it into the right folder.\n\nDrafts come back ONE card at a time: Approve / Edit / Kill. Approved posts go out through your CoolMerry Social Planner in their slots.\n/review — show the card waiting for you\n/queue — what's scheduled\n/inbox — what's waiting to be processed");
    return say("Send me anything: thoughts, voice notes, briefs, short clips (up to 20 MB). Anything bigger (raw footage, B-roll, screenshots, photos, or a whole folder for one video with its assets): drop it in Google Drive › Dizzy › 00 Drop Here and Dizzy sorts it into the right folder.\n\nDrafts come back ONE card at a time: Approve / Edit / Kill. Each reel runs as one trial reel and goes to your feed by itself if it beats your usual views.\n/review — show the card waiting for you\n/queue — what's scheduled\n/inbox — what's waiting to be processed\n/dm — set up comment-to-DM on a post\n/dms — see or stop comment-to-DM rules");
  }
  if (text?.startsWith("/review")) {
    const r: any = await showNextCard({ resend: true });
    return r.empty ? say("Nothing waiting for review. 🎉") : undefined;
  }
  if (text?.startsWith("/dms")) return dmList();
  if (text?.startsWith("/dm")) return dmStart();
  if (text?.startsWith("/cancel")) {
    await sql`delete from de.bot_state where k = 'awaiting_dm'`;
    const wasEdit = await cancelEdit();
    return say(wasEdit ? "Cancelled. The card is back above." : "Cancelled.");
  }
  if (text && !text.startsWith("/")) {
    const [dm] = await sql`select v from de.bot_state where k = 'awaiting_dm' and at > now() - interval '30 minutes'`;
    if (dm?.v?.step) return dmStep(dm.v, text);
  }
  if (text?.startsWith("/queue")) {
    const rows = await sql`select id, platform, kind, status, scheduled_at, label from de.posts
      where status in ('approved','processing','scheduled_native','draft','changes_requested') order by scheduled_at limit 25`;
    if (!rows.length) return say("Queue is empty.");
    return say(rows.map((r: any) => `#${r.id} ${ist(new Date(r.scheduled_at))} · ${r.kind.replace("_", " ")} · ${r.status}${r.label ? ` · ${r.label}` : ""}`).join("\n"));
  }
  if (text?.startsWith("/inbox")) {
    const rows = await sql`select id, type, coalesce(left(text, 60), file_name) t, status from de.inbox where status in ('new','pulled') order by id limit 20`;
    return say(rows.length ? rows.map((r: any) => `#${r.id} ${r.type} · ${r.t ?? ""} · ${r.status}`).join("\n") : "Inbox is empty.");
  }

  // waiting for an edit note?
  const [st] = await sql`select v from de.bot_state where k = 'awaiting_edit'`;
  let saved: any = null;
  if (!text) saved = await saveFile(msg);
  if (msg.text === undefined && !saved) return; // too big, already answered
  const [row] = await sql`insert into de.inbox (tg_message_id, type, text, file_name, file_size, r2_key)
    values (${msg.message_id}, ${saved?.type ?? "text"}, ${text ?? msg.caption ?? null}, ${saved?.name ?? null},
            ${saved?.size ?? null}, ${saved?.key ?? null}) returning id`;

  if (st?.v?.post_id && (text || saved?.type === "voice" || saved?.type === "audio")) {
    const pid = Number(st.v.post_id);
    await sql`insert into de.edit_requests (post_id, note, inbox_id) values (${pid}, ${text ?? null}, ${row.id})`;
    await sql`update de.posts set status = 'changes_requested' where (id = ${pid} or options->>'family' = ${String(pid)})
      and status in ('draft', 'changes_requested')`;
    await sql`delete from de.bot_state where k = 'awaiting_edit'`;
    await clearMarkup(st.v.prompt_id);
    await log(pid, "info", `edit requested (inbox #${row.id})`);
    await say(`Got your changes for #${pid}. The revised version will come back in the review queue.${await macAsleepNote()}`);
    return showNextCard();
  }
  return say(`Saved to inbox (#${row.id}).${await macAsleepNote()}`);
}

async function onIdeaCallback(cb: any, action: string, batchId: number, n: number) {
  const answer = (text: string) => tg("answerCallbackQuery", { callback_query_id: cb.id, text });
  const [b] = await sql`select * from de.idea_batches where id = ${batchId}`;
  if (!b) return answer("That idea list is gone.");
  if (["done", "banked"].includes(b.status)) return answer(`Already ${b.status}.`);
  if (action === "bk") {
    await sql`update de.idea_batches set status = 'banked' where id = ${batchId}`;
    await tg("editMessageReplyMarkup", { chat_id: cb.message.chat.id, message_id: cb.message.message_id, reply_markup: { inline_keyboard: [] } });
    await answer("Banked");
    return say(`🏦 Ideas from list #${batchId} go to the Idea Bank.${await macAsleepNote()}`);
  }
  const picks = Array.from(new Set([...(b.picks ?? []), n]));
  await sql`update de.idea_batches set picks = ${picks}, status = 'picked' where id = ${batchId}`;
  const idea = (b.ideas ?? []).find((i: any) => Number(i.n) === n);
  await answer(`Picked ${n}`);
  return say(`🎯 Picked idea ${n}${idea?.title ? `: ${idea.title}` : ""}. Fanning it out into every format — drafts will arrive here for approval.${await macAsleepNote()}`);
}

const TAPS: Record<string, string> = { ap: "Approve", ki: "Kill", ed: "Edit", pk: "pick idea", bk: "Bank all", dp: "comment-to-DM post",
  dg: "DM audience", dx: "Stop DM rule", fv: "Other versions", fc: "Full text", sb: "Storyboard", aa: "Approve all waiting",
  ay: "Yes, approve all", wh: "Hold winner", en: "Never mind (edit)" };

// Approve one card: a single draft takes the next free slot of its kind; an idea's versions (a reel family) each get
// their own trial-reel slot, about a day apart (2026-12-04), so each is read at the same age and Instagram sees them
// on different days. One tap covers all of them; de-publisher's "trials" job promotes the best one to the feed.
async function approveCard(head: any): Promise<string> {
  const rows = (await family(head)).filter((r: any) => ["draft", "changes_requested"].includes(r.status));
  const times: string[] = [];
  let prev: Date | null = null;
  for (const p of rows) {
    let at: Date = new Date(p.scheduled_at);
    if (rows.length > 1 || p.options?.auto_slot !== false || at.getTime() < Date.now() + 10 * 60e3) {
      const [s] = prev
        ? await sql`select de.next_slot(${p.platform}, ${p.kind}, ${new Date(prev.getTime() + 20 * 3600e3)}) t`
        : await sql`select de.next_slot(${p.platform}, ${p.kind}) t`;
      if (!s.t) throw new Error(`no free ${p.kind.replace("_", " ")} slot in the next 30 days`);
      at = new Date(s.t);
    }
    prev = at;
    await sql`update de.posts set status = 'approved', approved_at = now(), scheduled_at = ${at} where id = ${p.id}`;
    await log(p.id, "info", `approved for ${at.toISOString()}${rows.length > 1 ? ` (family ${head.id})` : ""}`);
    times.push(`${rows.length > 1 ? `${p.options?.variant ?? "?"} ` : ""}${ist(at)}`);
  }
  return times.join(", ");
}

async function clearMarkup(messageId: number | null | undefined) {
  if (messageId) await tg("editMessageReplyMarkup", { chat_id: await secret("telegram_chat_id"), message_id: messageId, reply_markup: { inline_keyboard: [] } });
}

async function onCallback(cb: any) {
  const [action, idStr, nStr] = String(cb.data ?? "").split(":");
  await chatLog("in", `[tapped ${TAPS[action] ?? action} on ${action === "pk" ? `list #${idStr} idea ${nStr}` : `#${idStr}`}]`,
    null, cb.message?.message_id ?? null, "tap");
  if (action === "pk" || action === "bk") return onIdeaCallback(cb, action, Number(idStr), Number(nStr ?? 0));
  if (action === "dp" || action === "dg" || action === "dx") return dmCallback(cb, action, idStr);
  const answer = (text: string) => tg("answerCallbackQuery", { callback_query_id: cb.id, text });
  const clearButtons = () => clearMarkup(cb.message?.message_id);

  if (action === "aa") { // approve everything waiting: ask once more first
    const heads = await sql`select id from de.posts where status = 'draft' and options ? 'card'
      and (not options ? 'family' or options->>'family' = id::text)`;
    await answer("Confirm below");
    return say(`Approve all ${heads.length} waiting cards without looking at each? Reels run as trial reels; the ones that beat your usual views go to the feed by themselves.`,
      { reply_markup: { inline_keyboard: [[{ text: `✅ Yes, approve all ${heads.length}`, callback_data: "ay:0" }]] } });
  }
  if (action === "ay") {
    const heads = await sql`select * from de.posts where status = 'draft' and options ? 'card'
      and (not options ? 'family' or options->>'family' = id::text) order by coalesce((options->>'q')::bigint, id)`;
    let n = 0;
    const [ed] = await sql`select v from de.bot_state where k = 'awaiting_edit'`;
    for (const h of heads) {
      if (Number(ed?.v?.post_id) === Number(h.id)) continue; // waiting for his changes: not approved around the edit
      try { await approveCard(h); n++; await clearMarkup(h.tg_preview_message_id); } catch (e) { await log(h.id, "warn", `approve-all: ${e}`); break; }
    }
    await clearButtons();
    await answer(`Approved ${n}`);
    const [q] = await sql`select max(scheduled_at) t from de.posts where status = 'approved'`;
    await say(`✅ Approved ${n} card${n === 1 ? "" : "s"}. Queue now runs to ${q?.t ? ist(new Date(q.t)) : "—"} IST. /queue shows every slot.`);
    return showNextCard();
  }
  if (action === "wh") { // hold a promoted winner: don't put it on the feed / Shorts
    const rows = await sql`update de.posts set status = 'cancelled' where (id = ${Number(idStr)} or options->>'promoted_with' = ${idStr})
      and status in ('approved','draft') returning id, kind`;
    await clearButtons();
    await answer(rows.length ? "Held" : "Already out");
    return say(rows.length ? `⏸ Held: it stays a trial reel only (${rows.map((r: any) => `#${r.id} ${r.kind}`).join(", ")} cancelled).` : "Too late: it has already gone out.");
  }

  if (action === "en") { // "Never mind" under an edit prompt: card comes back with its buttons
    const was = await cancelEdit(cb.message?.message_id);
    return answer(was ? "Back to the card" : "Nothing to cancel");
  }

  let id = Number(idStr);
  let [p] = await sql`select * from de.posts where id = ${id}`;
  if (p?.options?.family && Number(p.options.family) !== id) { // an old per-variant button: act on its family
    id = Number(p.options.family);
    [p] = await sql`select * from de.posts where id = ${id}`;
  }
  if (!p) return answer("That post no longer exists.");

  if (action === "fv") { // the idea's other versions, on demand
    await answer("Sending the other versions");
    for (const r of (await family(p)).filter((r: any) => r.id !== p.id && r.status === "draft")) {
      const cap = `Version ${r.options?.variant ?? "?"}${r.options?.hook ? `: "${r.options.hook}"` : ""}${r.options?.look ? ` · ${r.options.look}` : ""} (#${r.id}). Approve/Edit/Kill on the card above covers all versions.`;
      const c = r.options?.card ?? {};
      if (c.copy_of) await tg("copyMessage", { chat_id: await secret("telegram_chat_id"), from_chat_id: await secret("telegram_chat_id"), message_id: c.copy_of, caption: cap });
      else if (c.video) await tg("sendVideo", { chat_id: await secret("telegram_chat_id"), video: await r2Presign("GET", c.video, 3600), caption: cap, supports_streaming: true });
    }
    return;
  }
  if (action === "fc") { await answer("Full text"); return say((p.options?.card?.text && !p.options?.family ? p.options.card.text : p.caption ?? "").slice(0, 4000) || "(no text)"); }
  if (action === "sb") {
    await answer("Storyboard");
    if (p.options?.card?.storyboard) await tg("sendPhoto", { chat_id: await secret("telegram_chat_id"), photo: await r2Presign("GET", p.options.card.storyboard, 3600),
      caption: `#${p.id} storyboard: each number is a cutaway. Wrong shot? Tap ✏️ Edit and say e.g. "swap 3: something calmer".` });
    return;
  }

  if (!["draft", "changes_requested"].includes(p.status)) {
    await clearButtons();
    await answer(`#${id} is already ${p.status}.`);
    return showNextCard();
  }
  const fam = await family(p);
  const isFam = fam.length > 1 || !!p.options?.family;
  const name = baseLabel(p.label) || `#${id}`;

  if (action === "ap") {
    let when: string;
    try { when = await approveCard(p); } catch (e) { return answer(String(e).slice(0, 190)); }
    await clearButtons();
    await dropEditFor(id);
    await answer("Approved");
    await say(isFam
      ? (fam.length > 1
        ? `✅ ${name}: ${fam.filter((r: any) => r.status !== "cancelled").length} versions as trial reels, a day apart: ${when} IST. The best one goes to your feed about a day after the last one.`
        : `✅ ${name}: trial reel at ${when} IST. It goes to your feed about a day later if it beats your usual views.`)
      : `✅ #${id} approved · goes out ${when} IST`);
    return showNextCard();
  }
  if (action === "ki") {
    for (const r of fam.filter((r: any) => ["draft", "changes_requested"].includes(r.status))) {
      await sql`update de.posts set status = 'cancelled' where id = ${r.id}`;
      for (const m of r.media ?? []) { try { if (!(await keyInUse(m.key, r.id))) await r2Delete(m.key); } catch { /* lifecycle rule backs this up */ } }
      await log(r.id, "info", "killed from Telegram");
    }
    await clearButtons();
    await dropEditFor(id);
    await answer("Killed");
    await say(`🗑 ${name} killed. If something was off, swipe-reply to this with why and Dizzy will learn from it.`);
    return showNextCard();
  }
  if (action === "ed") {
    // the card's buttons go away so it can't be approved around the edit; "Never mind" brings them back
    await clearButtons();
    await answer("Send your changes");
    const sent: any = await say(`What should change in ${name}? Reply with text or a voice note, e.g. "use hook 2", "cut 0:12–0:15", "swap 3: something calmer", "shorter caption".${fam.length > 1 ? " Say which version if it's only one (e.g. \"B: shorter middle\"), otherwise it applies to all of them." : ""}`,
      { reply_markup: { inline_keyboard: [[{ text: "↩️ Never mind, back to the card", callback_data: `en:${id}` }]] } });
    await sql`insert into de.bot_state (k, v) values ('awaiting_edit', ${sql.json({ post_id: id, prompt_id: sent?.result?.message_id ?? null })})
      on conflict (k) do update set v = excluded.v, at = now()`;
    return;
  }
  return answer("Unknown button");
}

// a decision on the card ends any edit that was waiting for it
async function dropEditFor(postId: number) {
  const [st] = await sql`delete from de.bot_state where k = 'awaiting_edit' and (v->>'post_id')::bigint = ${postId} returning v`;
  if (st) await clearMarkup(st.v?.prompt_id);
}

// cancel a pending edit: drop the edit state and show the card again with its buttons
async function cancelEdit(promptId?: number | null) {
  const [st] = await sql`delete from de.bot_state where k = 'awaiting_edit' returning v`;
  await clearMarkup(promptId ?? st?.v?.prompt_id);
  if (!st) return false;
  await showNextCard({ resend: true });
  return true;
}


Deno.serve(async (req) => {
  if (req.method !== "POST") return ok();
  const expected = await secret("telegram_webhook_secret").catch(() => "");
  if (!expected || req.headers.get("x-telegram-bot-api-secret-token") !== expected) return new Response("forbidden", { status: 403 });
  const update = await req.json().catch(() => ({}));
  const me = String(await secret("telegram_chat_id"));
  try {
    if (update.callback_query) {
      if (String(update.callback_query.message?.chat?.id) !== me) return ok();
      await onCallback(update.callback_query);
    } else if (update.message) {
      if (String(update.message.chat?.id) !== me) return ok(); // ignore everyone else
      await onMessage(update.message);
    }
  } catch (e) {
    await log(null, "error", `telegram webhook: ${e}`);
    await say(`Something went wrong saving that: ${String(e).slice(0, 200)}`).catch(() => {});
  }
  return ok(); // always 200 so Telegram doesn't retry-loop
});
