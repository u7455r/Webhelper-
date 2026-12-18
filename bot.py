import os
import re
import io
import html
import time
import socket
import ipaddress
import logging
import asyncio
import sqlite3
from urllib.parse import urlparse, urlunparse
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor

import requests
from flask import Flask, jsonify
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

# ============================================================
# RAFIM SOURCE DOWNLOADER PRO
# Configure secrets in Render Environment (never publish them).
# ============================================================
# ============================================================
# MANUAL CONFIGURATION — edit these values directly in this file
# IMPORTANT: Revoke the bot token previously shared in chat.
# Create a NEW token with BotFather and paste it below.
# Never share the new token publicly.
# ============================================================
BOT_TOKEN = "8963227766:AAFjjLg9c4pUZWuqngY_7exYYVV_EmVKhXg"
ADMIN_ID = 8298133943
FORCE_JOIN_CHANNEL = "@hdjdjjdnc"

# Optional: report channel numeric ID, e.g. -1001234567890.
# Leave as "" to send download reports to the admin's private chat.
REPORT_CHANNEL_ID = "-1003905204244"

# Put your public Nagad receiving number here (never put PIN/OTP).
NAGAD_NUMBER = "01726836941"
SUPPORT_USERNAME = "@rafimhossen"

# Render supplies PORT automatically; keep this line as-is.
DATABASE = "rafim_source_downloader.db"
PORT = int(os.getenv("PORT", "10000"))

START_CREDITS = 10
DOWNLOAD_COST = 2
MAX_HTML_BYTES = 40 * 1024 * 1024  # 40 MB; leave room under Telegram Bot API upload limits
REQUEST_TIMEOUT = 12
MAX_REDIRECTS = 4
ALLOWED_PORTS = {80, 443}

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO
)
log = logging.getLogger("rafim-source-downloader")
app = Flask(__name__)
executor = ThreadPoolExecutor(max_workers=4)

# ----------------------------- Database -----------------------------
def db():
    con = sqlite3.connect(DATABASE, timeout=20)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            credits INTEGER NOT NULL DEFAULT 10,
            joined_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS requests(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            url TEXT NOT NULL,
            host TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            reviewed_at TEXT,
            reviewed_by INTEGER,
            result_file TEXT
        );
        CREATE TABLE IF NOT EXISTS downloads(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            url TEXT NOT NULL,
            host TEXT NOT NULL,
            file_name TEXT NOT NULL,
            credits_used INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS payments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            package_credits INTEGER NOT NULL,
            amount TEXT NOT NULL,
            trx_id TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            reviewed_at TEXT,
            reviewed_by INTEGER
        );
        CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)
        con.execute(
            "INSERT OR IGNORE INTO settings(key,value) VALUES('maintenance','0')"
        )

def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def get_user(user_id):
    with db() as con:
        return con.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

def ensure_user(tg_user):
    full_name = " ".join(x for x in [tg_user.first_name, tg_user.last_name] if x)
    with db() as con:
        old = con.execute("SELECT user_id FROM users WHERE user_id=?", (tg_user.id,)).fetchone()
        if old:
            con.execute(
                "UPDATE users SET username=?, full_name=? WHERE user_id=?",
                (tg_user.username or "", full_name, tg_user.id)
            )
            return False
        con.execute(
            "INSERT INTO users(user_id,username,full_name,credits,joined_at) VALUES(?,?,?,?,?)",
            (tg_user.id, tg_user.username or "", full_name, START_CREDITS, now())
        )
        return True

def is_maintenance():
    with db() as con:
        row = con.execute("SELECT value FROM settings WHERE key='maintenance'").fetchone()
        return bool(row and row["value"] == "1")

def set_maintenance(value):
    with db() as con:
        con.execute(
            "INSERT INTO settings(key,value) VALUES('maintenance',?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            ("1" if value else "0",)
        )

# ----------------------------- Safety checks -----------------------------
def validate_public_url(url):
    """Only public HTTP(S) websites; block local/private/reserved destinations."""
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError("URL is invalid or too long.")
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("শুধু http:// অথবা https:// URL দিন।")
    if parsed.username or parsed.password:
        raise ValueError("Login credentials-সহ URL গ্রহণ করা হয় না।")
    if parsed.port and parsed.port not in ALLOWED_PORTS:
        raise ValueError("শুধু সাধারণ ওয়েব পোর্ট 80/443 অনুমোদিত।")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("Local/private website অনুমোদিত নয়.")
    try:
        ip_obj = ipaddress.ip_address(host)
        if not ip_obj.is_global:
            raise ValueError("Private বা reserved IP অনুমোদিত নয়.")
    except ValueError as e:
        # A ValueError from our own check must not be mistaken for a DNS name.
        if "Private" in str(e) or "reserved" in str(e):
            raise
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror:
            raise ValueError("ডোমেইন resolve করা যায়নি.")
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if not ip.is_global:
                raise ValueError("Private বা reserved IP-তে যাওয়া যাবে না.")
    clean = parsed._replace(fragment="")
    return urlunparse(clean), host

def safe_fetch_html(url):
    """Fetch one public HTML page, respecting rate limits and validating redirects."""
    from urllib.parse import urljoin
    from email.utils import parsedate_to_datetime
    from datetime import datetime, timezone

    current = url
    session = requests.Session()
    session.headers.update({
        "User-Agent": "RafimSourceDownloader/1.0 (+authorized-public-page-fetcher)",
        "Accept": "text/html,application/xhtml+xml;q=0.9",
        "Accept-Encoding": "identity"
    })

    for redirect_count in range(MAX_REDIRECTS + 1):
        current, host = validate_public_url(current)

        response = None
        for attempt in range(3):  # bounded retries; never evade a site's rate limit
            response = session.get(
                current, timeout=REQUEST_TIMEOUT, allow_redirects=False, stream=True
            )

            if response.status_code != 429:
                break

            retry_after = response.headers.get("Retry-After", "").strip()
            response.close()

            wait_seconds = None
            if retry_after:
                try:
                    wait_seconds = max(0, int(retry_after))
                except ValueError:
                    try:
                        retry_date = parsedate_to_datetime(retry_after)
                        if retry_date.tzinfo is None:
                            retry_date = retry_date.replace(tzinfo=timezone.utc)
                        wait_seconds = max(
                            0, int((retry_date - datetime.now(timezone.utc)).total_seconds())
                        )
                    except Exception:
                        wait_seconds = None

            if wait_seconds is None:
                wait_seconds = 5 * (attempt + 1)

            # Do not hold a worker for a long server cooldown. Tell the user to retry later.
            if attempt == 2 or wait_seconds > 30:
                raise ValueError(
                    f"ওয়েবসাইট HTTP 429 দিয়ে Request সীমিত করেছে। "
                    f"Retry-After অনুযায়ী প্রায় {wait_seconds} সেকেন্ড অপেক্ষা করে পরে চেষ্টা করুন।"
                )
            time.sleep(wait_seconds)

        if response is None:
            raise ValueError("ওয়েবসাইট থেকে response পাওয়া যায়নি।")

        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("Location")
            response.close()
            if not location:
                raise ValueError("Redirect location পাওয়া যায়নি.")
            current = urljoin(current, location)
            continue

        if response.status_code == 429:
            response.close()
            raise ValueError("ওয়েবসাইট HTTP 429 দিয়ে Request সীমিত করেছে। পরে আবার চেষ্টা করুন।")

        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").lower()
        if "html" not in content_type and "xhtml" not in content_type:
            response.close()
            raise ValueError("এই URL-এ HTML page পাওয়া যায়নি.")

        length = response.headers.get("Content-Length")
        if length:
            try:
                if int(length) > MAX_HTML_BYTES:
                    response.close()
                    raise ValueError("HTML ফাইল 40 MB সীমার বেশি.")
            except ValueError as exc:
                if "40 MB" in str(exc):
                    raise

        chunks, total = [], 0
        for chunk in response.iter_content(65536):
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_HTML_BYTES:
                response.close()
                raise ValueError("HTML ফাইল 40 MB সীমার বেশি.")
            chunks.append(chunk)

        encoding = response.encoding or "utf-8"
        final_url = response.url
        response.close()
        raw = b"".join(chunks)
        try:
            text = raw.decode(encoding, errors="replace")
        except LookupError:
            text = raw.decode("utf-8", errors="replace")
        return text, host, final_url

    raise ValueError("অনেকগুলো redirect পাওয়া গেছে; URL গ্রহণ করা হয়নি.")

# ----------------------------- Telegram helpers -----------------------------
def main_keyboard():
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("🌐 Download HTML"), KeyboardButton("💎 Buy Credits")],
            [KeyboardButton("👤 My Account"), KeyboardButton("📜 History")],
            [KeyboardButton("🆘 Support")]
        ],
        resize_keyboard=True
    )

def admin_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Statistics", callback_data="admin:stats"),
         InlineKeyboardButton("👥 Users", callback_data="admin:users")],
        [InlineKeyboardButton("💳 Payments", callback_data="admin:payments"),
         InlineKeyboardButton("📥 Pending URLs", callback_data="admin:pending")],
        [InlineKeyboardButton("➕ Add Credits", callback_data="admin:add"),
         InlineKeyboardButton("📢 Broadcast", callback_data="admin:broadcast")],
        [InlineKeyboardButton("🛠 Maintenance", callback_data="admin:maintenance")]
    ])

async def force_join_ok(context, user_id):
    try:
        member = await context.bot.get_chat_member(FORCE_JOIN_CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except TelegramError as e:
        log.warning("Force-join check failed: %s", e)
        return False

async def require_join(update, context):
    if update.effective_user and update.effective_user.id == ADMIN_ID:
        return True
    if await force_join_ok(context, update.effective_user.id):
        return True
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Join Channel", url="https://t.me/" + FORCE_JOIN_CHANNEL.lstrip("@"))],
        [InlineKeyboardButton("✅ I Joined - Check", callback_data="check_join")]
    ])
    msg = "🔒 বট ব্যবহার করতে আগে আমাদের চ্যানেলে জয়েন করুন।\n\nJoin করার পর নিচের Check বাটনে চাপ দিন।"
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(msg, reply_markup=keyboard)
    else:
        await update.effective_message.reply_text(msg, reply_markup=keyboard)
    return False

async def notify_admin(context, text, reply_markup=None):
    try:
        await context.bot.send_message(
            chat_id=ADMIN_ID, text=text, reply_markup=reply_markup,
            disable_web_page_preview=True
        )
    except TelegramError:
        log.exception("Could not notify admin")

async def report_download(context, user, url, filename, request_id):
    username = ("@" + user.username) if user.username else "No username"
    report = (
        "📥 <b>NEW HTML DOWNLOAD</b>\n\n"
        f"👤 User: {html.escape(user.full_name or user.first_name or 'Unknown')}\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"🔗 Username: {html.escape(username)}\n"
        f"🌐 Website: {html.escape(url)}\n"
        f"📄 File: <code>{html.escape(filename)}</code>\n"
        f"💎 Credits Used: {DOWNLOAD_COST}\n"
        f"🧾 Request ID: #{request_id}\n"
        f"🕒 {now()}"
    )
    await notify_admin(context, report, None)
    if REPORT_CHANNEL_ID.strip():
        try:
            await context.bot.send_message(
                chat_id=int(REPORT_CHANNEL_ID), text=report,
                parse_mode=ParseMode.HTML, disable_web_page_preview=True
            )
        except Exception:
            log.exception("Report channel send failed")

# ----------------------------- User commands -----------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    is_new = ensure_user(update.effective_user)
    u = update.effective_user
    if is_new:
        username = "@" + u.username if u.username else "No username"
        await notify_admin(
            context,
            "🆕 <b>NEW USER STARTED</b>\n\n"
            f"👤 Name: {html.escape(u.full_name)}\n"
            f"🆔 ID: <code>{u.id}</code>\n"
            f"🔗 Username: {html.escape(username)}\n"
            f"🌐 Language: {html.escape(u.language_code or 'Unknown')}\n"
            f"💎 Initial Credits: {START_CREDITS}\n"
            f"🕒 {now()}"
        )
    if not await require_join(update, context):
        return
    user = get_user(u.id)
    await update.message.reply_text(
        "🌐 <b>RAFIM SOURCE DOWNLOADER PRO</b>\n\n"
        "নিজের বা অনুমতিপ্রাপ্ত ওয়েবসাইটের URL পাঠান। Admin approval-এর পর "
        "প্রকাশ্য HTML ফাইল তৈরি হবে।\n\n"
        f"💎 আপনার ক্রেডিট: <b>{user['credits']}</b>\n"
        f"📥 প্রতি সফল ডাউনলোড: <b>{DOWNLOAD_COST} ক্রেডিট</b>",
        parse_mode=ParseMode.HTML, reply_markup=main_keyboard()
    )

async def account(update, context):
    if not await require_join(update, context):
        return
    user = get_user(update.effective_user.id)
    with db() as con:
        count = con.execute("SELECT COUNT(*) n FROM downloads WHERE user_id=?", (update.effective_user.id,)).fetchone()["n"]
    await update.message.reply_text(
        f"👤 My Account\n\n🆔 ID: {update.effective_user.id}\n"
        f"💎 Credits: {user['credits']}\n📥 Successful downloads: {count}"
    )

async def history(update, context):
    if not await require_join(update, context):
        return
    with db() as con:
        rows = con.execute(
            "SELECT url,created_at,file_name FROM downloads WHERE user_id=? ORDER BY id DESC LIMIT 10",
            (update.effective_user.id,)
        ).fetchall()
    if not rows:
        await update.message.reply_text("📜 এখনো কোনো সফল ডাউনলোড নেই।")
        return
    lines = ["📜 আপনার সর্বশেষ ডাউনলোড:"]
    for r in rows:
        lines.append(f"\n• {r['file_name']}\n{r['url']}\n{r['created_at']}")
    await update.message.reply_text("\n".join(lines), disable_web_page_preview=True)

async def buy(update, context):
    if not await require_join(update, context):
        return
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("10 Credits", callback_data="pkg:10"),
         InlineKeyboardButton("50 Credits", callback_data="pkg:50")],
        [InlineKeyboardButton("100 Credits", callback_data="pkg:100"),
         InlineKeyboardButton("300 Credits", callback_data="pkg:300")]
    ])
    await update.message.reply_text(
        f"💎 Credit Package নির্বাচন করুন।\n\nNagad: {NAGAD_NUMBER}\n"
        "পেমেন্ট করার পর Transaction ID পাঠান। অ্যাডমিন যাচাই করবেন।",
        reply_markup=keyboard
    )

async def download_prompt(update, context):
    if not await require_join(update, context):
        return
    context.user_data["awaiting_url"] = True
    await update.message.reply_text(
        "🌐 নিজের/অনুমতিপ্রাপ্ত ওয়েবসাইটের সম্পূর্ণ URL পাঠান।\n"
        "উদাহরণ: https://example.com\n\n"
        "প্রতি সফল HTML ডাউনলোডে 2 ক্রেডিট কাটবে। URL আগে Admin approval-এর জন্য যাবে।"
    )

async def support(update, context):
    await update.message.reply_text(f"🆘 Support: {SUPPORT_USERNAME}")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user)
    if not await require_join(update, context):
        return
    text = (update.message.text or "").strip()
    if text == "🌐 Download HTML":
        await download_prompt(update, context); return
    if text == "💎 Buy Credits":
        await buy(update, context); return
    if text == "👤 My Account":
        await account(update, context); return
    if text == "📜 History":
        await history(update, context); return
    if text == "🆘 Support":
        await support(update, context); return

    if context.user_data.get("awaiting_trx"):
        credits = context.user_data.pop("awaiting_trx")
        trx = text.upper()
        if not re.fullmatch(r"[A-Z0-9-]{6,40}", trx):
            await update.message.reply_text("Transaction ID সঠিক নয়। আবার পাঠান।")
            context.user_data["awaiting_trx"] = credits
            return
        try:
            with db() as con:
                cur = con.execute(
                    "INSERT INTO payments(user_id,package_credits,amount,trx_id,created_at) VALUES(?,?,?,?,?)",
                    (update.effective_user.id, credits, "Admin review", trx, now())
                )
                pid = cur.lastrowid
        except sqlite3.IntegrityError:
            await update.message.reply_text("এই Transaction ID আগে জমা হয়েছে।")
            return
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Approve", callback_data=f"pay:ok:{pid}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"pay:no:{pid}")
        ]])
        await notify_admin(
            context,
            f"💳 <b>NEW PAYMENT REQUEST #{pid}</b>\n"
            f"User ID: <code>{update.effective_user.id}</code>\n"
            f"Credits: {credits}\nTransaction ID: <code>{html.escape(trx)}</code>",
            keyboard
        )
        await update.message.reply_text("✅ Payment request জমা হয়েছে। যাচাই শেষে ক্রেডিট যোগ হবে।")
        return

    if context.user_data.get("awaiting_url"):
        context.user_data["awaiting_url"] = False
        try:
            url, host = validate_public_url(text)
        except ValueError as e:
            await update.message.reply_text(f"❌ {e}")
            return
        user = get_user(update.effective_user.id)
        if user["credits"] < DOWNLOAD_COST:
            await update.message.reply_text("❌ পর্যাপ্ত ক্রেডিট নেই। Buy Credits থেকে ক্রেডিট কিনুন।")
            return
        with db() as con:
            cur = con.execute(
                "INSERT INTO requests(user_id,url,host,status,created_at) VALUES(?,?,?,'pending',?)",
                (update.effective_user.id, url, host, now())
            )
            rid = cur.lastrowid
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Approve & Download", callback_data=f"url:ok:{rid}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"url:no:{rid}")
        ]])
        await notify_admin(
            context,
            f"🌐 <b>NEW WEBSITE APPROVAL #{rid}</b>\n\n"
            f"👤 User ID: <code>{update.effective_user.id}</code>\n"
            f"🌍 Domain: <code>{html.escape(host)}</code>\n"
            f"🔗 URL: {html.escape(url)}\n"
            f"🕒 {now()}",
            keyboard
        )
        await update.message.reply_text(
            f"⏳ URL Admin approval-এর জন্য পাঠানো হয়েছে।\nRequest ID: #{rid}\n"
            "অনুমোদন হলে HTML ফাইল পাঠানো হবে।"
        )
        return

    await update.message.reply_text("মেনু থেকে একটি অপশন নির্বাচন করুন অথবা /start লিখুন।")

# ----------------------------- Admin callbacks -----------------------------
async def callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data or ""
    uid = q.from_user.id

    if data == "check_join":
        if await force_join_ok(context, uid):
            await q.answer("Join verified!", show_alert=True)
            await q.message.reply_text("✅ Join verified. /start লিখুন।", reply_markup=main_keyboard())
        else:
            await q.answer("আগে চ্যানেলে জয়েন করুন।", show_alert=True)
        return

    if data.startswith("pkg:"):
        if not await require_join(update, context):
            return
        credits = int(data.split(":")[1])
        context.user_data["awaiting_trx"] = credits
        await q.answer()
        await q.message.reply_text(
            f"💎 {credits} Credits প্যাকেজ নির্বাচন করেছেন।\n"
            f"Nagad: {NAGAD_NUMBER}\nপেমেন্টের Transaction ID পাঠান।"
        )
        return

    if uid != ADMIN_ID:
        await q.answer("শুধু Admin ব্যবহার করতে পারবেন।", show_alert=True)
        return

    if data.startswith("url:"):
        _, action, rid = data.split(":")
        rid = int(rid)
        with db() as con:
            req = con.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
            if not req or req["status"] != "pending":
                await q.answer("Request আর pending নেই।", show_alert=True); return
            if action == "no":
                con.execute(
                    "UPDATE requests SET status='rejected',reviewed_at=?,reviewed_by=? WHERE id=?",
                    (now(), ADMIN_ID, rid)
                )
                await q.answer("Rejected")
                await q.edit_message_reply_markup(reply_markup=None)
                await context.bot.send_message(req["user_id"], f"❌ আপনার URL request #{rid} reject হয়েছে। কোনো ক্রেডিট কাটা হয়নি।")
                return
        await q.answer("HTML সংগ্রহ করা হচ্ছে...")
        await q.edit_message_reply_markup(reply_markup=None)
        try:
            # Re-check balance immediately before network fetch.
            user = get_user(req["user_id"])
            if not user or user["credits"] < DOWNLOAD_COST:
                raise ValueError("ইউজারের পর্যাপ্ত ক্রেডিট নেই।")
            html_text, host, final_url = await asyncio.get_running_loop().run_in_executor(
                executor, safe_fetch_html, req["url"]
            )
            filename = re.sub(r"[^a-zA-Z0-9._-]+", "_", host)[:55] + "_index.html"
            payload = html_text.encode("utf-8")
            if len(payload) > MAX_HTML_BYTES:
                raise ValueError("HTML ফাইল নির্ধারিত সীমা ছাড়িয়েছে।")
            # Deduct only after a successful fetch and before sending.
            with db() as con:
                latest = con.execute("SELECT credits FROM users WHERE user_id=?", (req["user_id"],)).fetchone()
                if not latest or latest["credits"] < DOWNLOAD_COST:
                    raise ValueError("ইউজারের পর্যাপ্ত ক্রেডিট নেই।")
                con.execute("UPDATE users SET credits=credits-? WHERE user_id=?", (DOWNLOAD_COST, req["user_id"]))
                con.execute(
                    "UPDATE requests SET status='approved',reviewed_at=?,reviewed_by=?,result_file=? WHERE id=?",
                    (now(), ADMIN_ID, filename, rid)
                )
                con.execute(
                    "INSERT INTO downloads(user_id,url,host,file_name,credits_used,created_at) VALUES(?,?,?,?,?,?)",
                    (req["user_id"], final_url, host, filename, DOWNLOAD_COST, now())
                )
            await context.bot.send_document(
                chat_id=req["user_id"],
                document=io.BytesIO(payload),
                filename=filename,
                caption=f"✅ HTML Source ready\n🌐 {final_url}\n💎 Used: {DOWNLOAD_COST} credits"
            )
            await report_download(context, type("U", (), {
                "id": req["user_id"],
                "username": (get_user(req["user_id"])["username"] or "").lstrip("@"),
                "full_name": get_user(req["user_id"])["full_name"],
                "first_name": get_user(req["user_id"])["full_name"]
            })(), final_url, filename, rid)
            await q.message.reply_text(f"✅ Request #{rid} completed. {DOWNLOAD_COST} credits deducted.")
        except Exception as e:
            log.exception("Download failed")
            with db() as con:
                con.execute(
                    "UPDATE requests SET status='failed',reviewed_at=?,reviewed_by=? WHERE id=?",
                    (now(), ADMIN_ID, rid)
                )
            await context.bot.send_message(req["user_id"], f"❌ HTML download failed: {str(e)[:250]}\nকোনো ডাউনলোড ক্রেডিট কাটা হয়নি।")
            await q.message.reply_text(f"❌ Request #{rid} failed: {str(e)[:250]}")
        return

    if data.startswith("pay:"):
        _, action, pid = data.split(":")
        pid = int(pid)
        with db() as con:
            payment = con.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone()
            if not payment or payment["status"] != "pending":
                await q.answer("Payment আর pending নেই।", show_alert=True); return
            if action == "ok":
                con.execute("UPDATE users SET credits=credits+? WHERE user_id=?", (payment["package_credits"], payment["user_id"]))
                con.execute("UPDATE payments SET status='approved',reviewed_at=?,reviewed_by=? WHERE id=?", (now(), ADMIN_ID, pid))
            else:
                con.execute("UPDATE payments SET status='rejected',reviewed_at=?,reviewed_by=? WHERE id=?", (now(), ADMIN_ID, pid))
        await q.answer("Payment " + ("approved" if action == "ok" else "rejected"))
        await q.edit_message_reply_markup(reply_markup=None)
        await context.bot.send_message(
            payment["user_id"],
            ("✅ Payment approved. Credits added: " + str(payment["package_credits"])) if action == "ok"
            else "❌ Payment request rejected. Support-এ যোগাযোগ করুন।"
        )
        return

    if data == "admin:stats":
        with db() as con:
            users = con.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
            downloads = con.execute("SELECT COUNT(*) n FROM downloads").fetchone()["n"]
            today = con.execute("SELECT COUNT(*) n FROM downloads WHERE substr(created_at,1,10)=?", (now()[:10],)).fetchone()["n"]
            pending = con.execute("SELECT COUNT(*) n FROM requests WHERE status='pending'").fetchone()["n"]
            payments = con.execute("SELECT COUNT(*) n FROM payments WHERE status='pending'").fetchone()["n"]
        await q.answer()
        await q.message.reply_text(
            f"📊 Statistics\n\n👥 Users: {users}\n📥 Total downloads: {downloads}\n"
            f"📅 Today's downloads: {today}\n⏳ Pending URL requests: {pending}\n💳 Pending payments: {payments}"
        )
    elif data == "admin:users":
        with db() as con:
            count = con.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
            sample = con.execute("SELECT user_id,username,credits FROM users ORDER BY joined_at DESC LIMIT 15").fetchall()
        lines = [f"👥 Total users: {count}"]
        lines += [f"{r['user_id']} | @{r['username']} | {r['credits']} credits" for r in sample]
        await q.answer(); await q.message.reply_text("\n".join(lines))
    elif data == "admin:pending":
        with db() as con:
            rows = con.execute("SELECT id,user_id,host,status FROM requests WHERE status='pending' ORDER BY id DESC LIMIT 15").fetchall()
        lines = ["📥 Pending URL requests:"]
        lines += [f"#{r['id']} | User {r['user_id']} | {r['host']}" for r in rows]
        await q.answer(); await q.message.reply_text("\n".join(lines))
    elif data == "admin:payments":
        with db() as con:
            rows = con.execute("SELECT id,user_id,package_credits,trx_id FROM payments WHERE status='pending' ORDER BY id DESC LIMIT 15").fetchall()
        lines = ["💳 Pending payments:"]
        lines += [f"#{r['id']} | User {r['user_id']} | {r['package_credits']} credits | {r['trx_id']}" for r in rows]
        await q.answer(); await q.message.reply_text("\n".join(lines))
    elif data == "admin:add":
        context.user_data["admin_add_credits"] = True
        await q.answer(); await q.message.reply_text("এই ফরম্যাটে পাঠান: USER_ID CREDITS\nউদাহরণ: 123456789 50")
    elif data == "admin:broadcast":
        context.user_data["admin_broadcast"] = True
        await q.answer(); await q.message.reply_text("Broadcast message পাঠান।")
    elif data == "admin:maintenance":
        set_maintenance(not is_maintenance())
        await q.answer("Maintenance updated")
        await q.message.reply_text("Maintenance: " + ("ON" if is_maintenance() else "OFF"))

async def admin_text(update, context):
    if update.effective_user.id != ADMIN_ID:
        return False
    text = (update.message.text or "").strip()
    if context.user_data.get("admin_add_credits"):
        context.user_data["admin_add_credits"] = False
        try:
            user_id, amount = map(int, text.split())
            if amount <= 0 or amount > 100000:
                raise ValueError()
            with db() as con:
                cur = con.execute("UPDATE users SET credits=credits+? WHERE user_id=?", (amount, user_id))
                if cur.rowcount == 0:
                    raise ValueError()
            await update.message.reply_text("✅ Credits added.")
            await context.bot.send_message(user_id, f"💎 Admin added {amount} credits to your account.")
        except Exception:
            await update.message.reply_text("❌ Format ভুল অথবা User ID পাওয়া যায়নি।")
        return True
    if context.user_data.get("admin_broadcast"):
        context.user_data["admin_broadcast"] = False
        with db() as con:
            ids = [r["user_id"] for r in con.execute("SELECT user_id FROM users").fetchall()]
        ok = fail = 0
        for user_id in ids:
            try:
                await context.bot.send_message(user_id, text)
                ok += 1
            except TelegramError:
                fail += 1
        await update.message.reply_text(f"📢 Broadcast finished.\n✅ Sent: {ok}\n❌ Failed: {fail}")
        return True
    return False

async def admin_command(update, context):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Admin only.")
        return
    await update.message.reply_text("🛠 Admin Panel", reply_markup=admin_keyboard())

async def text_router(update, context):
    if await admin_text(update, context):
        return
    await handle_text(update, context)

async def post_init(application):
    me = await application.bot.get_me()
    log.info("Bot started: @%s", me.username)

# ----------------------------- Web health endpoint -----------------------------
@app.get("/")
def home():
    return jsonify({"status": "running", "bot": "RAFIM SOURCE DOWNLOADER PRO"})

@app.get("/health")
def health():
    return jsonify({"ok": True})

def run_flask():
    app.run(host="0.0.0.0", port=PORT, use_reloader=False)

def main():
    if not BOT_TOKEN or BOT_TOKEN == "PASTE_YOUR_NEW_BOT_TOKEN_HERE":
        raise RuntimeError("Open bot.py and paste your NEW BotFather token into BOT_TOKEN.")
    init_db()
    import threading
    threading.Thread(target=run_flask, daemon=True).start()
    application = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin_command))
    application.add_handler(CallbackQueryHandler(callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    log.info("Starting polling...")

    # Python 3.14 no longer creates a default event loop automatically.
    # python-telegram-bot's run_polling() expects one to exist.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        application.run_polling(drop_pending_updates=True)
    finally:
        try:
            if not loop.is_closed():
                loop.close()
        finally:
            asyncio.set_event_loop(None)

if __name__ == "__main__":
    main()
