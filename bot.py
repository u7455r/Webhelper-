import os
import re
import io
import time
import json
import uuid
import zipfile
import sqlite3
import asyncio
import logging
import threading
from datetime import date, datetime
from pathlib import Path as FilePath

from flask import Flask, jsonify
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, ReplyKeyboardMarkup
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

# ==========================================================
# RAFIM FILE MANAGER PRO
# Safe TXT/ZIP text-file organizer and duplicate-line remover.
# It does NOT validate cookies, sessions, tokens or accounts.
# ==========================================================

BOT_TOKEN = os.getenv("8963227766:AAG2P_175I75QUIb2ZngQ9RRz5ydYU557fQ", "").strip()
ADMIN_IDS = {
    int(v.strip()) for v in os.getenv("8298133943", "").split(",")
    if v.strip().isdigit()
}
BOT_NAME = os.getenv("BOT_NAME", "RAFIM FILE MANAGER PRO")
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "rafimhossen").lstrip("@")
NAGAD_NUMBER = os.getenv("NAGAD_NUMBER", "01726836941")
DB_FILE = os.getenv("DB_FILE", "rafim_file_manager.db")
PORT = int(os.getenv("PORT", "10000"))

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "15"))
MAX_ZIP_FILES = int(os.getenv("MAX_ZIP_FILES", "100"))
MAX_OUTPUT_MB = int(os.getenv("MAX_OUTPUT_MB", "40"))
SESSION_TIMEOUT = int(os.getenv("SESSION_TIMEOUT", "900"))
DEFAULT_PACKAGES = [(1000, 30), (5000, 100), (10000, 180)]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
log = logging.getLogger("rafim-file-manager")

web = Flask(__name__)
START_TIME = time.time()
BOT_APP = None
SESSIONS = {}
PENDING_TEXT = {}
ADMIN_ACTIONS = {}

# --------------------------- Database ---------------------------

def connect_db():
    con = sqlite3.connect(DB_FILE, timeout=30)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with connect_db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            plan TEXT DEFAULT 'Free',
            quota INTEGER DEFAULT 0,
            joined_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS usage(
            user_id INTEGER NOT NULL,
            day TEXT NOT NULL,
            used INTEGER DEFAULT 0,
            PRIMARY KEY(user_id, day)
        );
        CREATE TABLE IF NOT EXISTS packages(
            package_id INTEGER PRIMARY KEY AUTOINCREMENT,
            quota INTEGER NOT NULL,
            price INTEGER NOT NULL,
            active INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS payments(
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            package_id INTEGER,
            quota INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            method TEXT DEFAULT 'Nagad',
            txn_id TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT DEFAULT '',
            reviewed_by INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS history(
            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            input_files INTEGER,
            total_lines INTEGER,
            unique_lines INTEGER,
            duplicates INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY,
            value TEXT DEFAULT ''
        );
        """)
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('force_channel','')")
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('force_link','')")
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('maintenance','0')")
        count = con.execute("SELECT COUNT(*) AS n FROM packages").fetchone()["n"]
        if count == 0:
            con.executemany(
                "INSERT INTO packages(quota,price) VALUES(?,?)",
                DEFAULT_PACKAGES
            )

def setting(key):
    with connect_db() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else ""

def set_setting(key, value):
    with connect_db() as con:
        con.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value))
        )

def is_admin(uid):
    return uid in ADMIN_IDS

def user_row(uid):
    with connect_db() as con:
        return con.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()

def register_user(user):
    with connect_db() as con:
        old = con.execute("SELECT user_id FROM users WHERE user_id=?", (user.id,)).fetchone()
        con.execute("""
            INSERT INTO users(user_id,username,first_name)
            VALUES(?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET
            username=excluded.username, first_name=excluded.first_name
        """, (user.id, user.username or "", user.first_name or ""))
        return old is None

def update_phone(uid, phone):
    with connect_db() as con:
        con.execute("UPDATE users SET phone=? WHERE user_id=?", (phone, uid))

def daily_used(uid):
    with connect_db() as con:
        row = con.execute(
            "SELECT used FROM usage WHERE user_id=? AND day=?",
            (uid, date.today().isoformat())
        ).fetchone()
        return int(row["used"]) if row else 0

def add_daily_used(uid, amount):
    with connect_db() as con:
        con.execute("""
            INSERT INTO usage(user_id,day,used) VALUES(?,?,?)
            ON CONFLICT(user_id,day) DO UPDATE SET used=used+excluded.used
        """, (uid, date.today().isoformat(), amount))

def packages():
    with connect_db() as con:
        return con.execute(
            "SELECT * FROM packages WHERE active=1 ORDER BY quota"
        ).fetchall()

def get_package(pid):
    with connect_db() as con:
        return con.execute(
            "SELECT * FROM packages WHERE package_id=? AND active=1", (pid,)
        ).fetchone()

# --------------------------- Keyboards ---------------------------

def home_keyboard(uid):
    rows = [
        [InlineKeyboardButton("📤 Upload TXT / ZIP", callback_data="upload")],
        [InlineKeyboardButton("📦 My Limits", callback_data="limits"),
         InlineKeyboardButton("💳 Buy Limit", callback_data="buy")],
        [InlineKeyboardButton("📂 History", callback_data="history"),
         InlineKeyboardButton("👤 Profile", callback_data="profile")],
        [InlineKeyboardButton("📞 Share Contact (Optional)", callback_data="sharephone")],
        [InlineKeyboardButton("ℹ️ Help", callback_data="help")]
    ]
    if is_admin(uid):
        rows.append([InlineKeyboardButton("🛠 Admin Panel", callback_data="admin")])
    return InlineKeyboardMarkup(rows)

def admin_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 Pending Payments", callback_data="apending")],
        [InlineKeyboardButton("📊 Statistics", callback_data="astats")],
        [InlineKeyboardButton("📢 Broadcast", callback_data="abroadcast")],
        [InlineKeyboardButton("📣 Set Force-Join Channel", callback_data="aforce")],
        [InlineKeyboardButton("🔗 Set Join Link", callback_data="aforcelink")],
        [InlineKeyboardButton("📦 Manage Packages", callback_data="apackages")],
        [InlineKeyboardButton("🔧 Maintenance Toggle", callback_data="amaint")],
        [InlineKeyboardButton("🏠 Main Menu", callback_data="home")]
    ])

def payment_review_keyboard(payment_id):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Approve", callback_data=f"payok:{payment_id}"),
        InlineKeyboardButton("❌ Reject", callback_data=f"payno:{payment_id}")
    ]])

def user_home_text(user):
    row = user_row(user.id)
    used = daily_used(user.id)
    quota = int(row["quota"]) if row else 0
    phone = row["phone"] if row else ""
    return (
        f"🏠 {BOT_NAME}\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👤 Name: {user.first_name or 'Unknown'}\n"
        f"🔗 Username: @{user.username or 'Not set'}\n"
        f"🆔 Telegram ID: {user.id}\n"
        f"📱 Phone: {phone or 'Not shared'}\n"
        f"💎 Plan: {row['plan'] if row else 'Free'}\n"
        f"📦 Remaining limit: {max(0, quota)} lines\n"
        f"📅 Used today: {used} lines\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"💬 Support: @{SUPPORT_USERNAME}"
    )

async def safe_edit(query, text, reply_markup=None):
    try:
        await query.edit_message_text(text, reply_markup=reply_markup)
    except Exception:
        await query.message.reply_text(text, reply_markup=reply_markup)

async def check_force_join(context, uid):
    channel = setting("force_channel").strip()
    if not channel:
        return True
    try:
        member = await context.bot.get_chat_member(chat_id=channel, user_id=uid)
        return member.status in ("member", "administrator", "creator")
    except Exception as exc:
        log.warning("Force join check failed: %s", exc)
        return False

async def join_gate(update, context):
    uid = update.effective_user.id
    if is_admin(uid):
        return True
    channel = setting("force_channel").strip()
    if not channel:
        return True
    if await check_force_join(context, uid):
        return True
    link = setting("force_link").strip() or "https://t.me/"
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Join Channel", url=link)],
        [InlineKeyboardButton("✅ I Joined — Check Again", callback_data="checkjoin")]
    ])
    msg = "🔒 বট ব্যবহার করতে আগে আমাদের নির্ধারিত চ্যানেলে Join করুন।"
    if update.callback_query:
        await safe_edit(update.callback_query, msg, markup)
    elif update.message:
        await update.message.reply_text(msg, reply_markup=markup)
    return False

# --------------------------- File processing ---------------------------

def safe_filename(name):
    name = FilePath(name).name
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return (name[:80] or "document.txt")

def decode_text(raw):
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Text encoding বুঝতে পারিনি। UTF-8 TXT দিন।")

def extract_txt_files(filename, raw):
    ext = FilePath(filename).suffix.lower()
    if ext == ".txt":
        return [(safe_filename(filename), raw)]
    if ext != ".zip":
        raise ValueError("শুধু TXT ও ZIP ফাইল দেওয়া যাবে। RAR সমর্থিত নয়।")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError("ZIP ফাইলটি সঠিক নয়।")
    result = []
    infos = [i for i in archive.infolist() if not i.is_dir()]
    if len(infos) > MAX_ZIP_FILES:
        raise ValueError(f"ZIP-এ সর্বোচ্চ {MAX_ZIP_FILES}টি ফাইল রাখা যাবে।")
    expanded = 0
    for info in infos:
        # Only plain text documents are accepted; credential-like export names rejected.
        base = FilePath(info.filename).name.lower()
        if base.startswith(("cookie", "session", "auth", "token", "credential")):
            raise ValueError("Credential/session export নামে ফাইল গ্রহণ করা হয় না।")
        if FilePath(info.filename).suffix.lower() != ".txt":
            continue
        expanded += info.file_size
        if expanded > MAX_UPLOAD_MB * 1024 * 1024:
            raise ValueError("ZIP extract করলে ফাইলের আকার সীমা ছাড়াবে।")
        result.append((safe_filename(info.filename), archive.read(info)))
    if not result:
        raise ValueError("ZIP-এর মধ্যে কোনো TXT ফাইল পাওয়া যায়নি।")
    return result

def process_texts(files):
    seen = set()
    unique = []
    total = 0
    for filename, raw in files:
        text = decode_text(raw)
        for line in text.splitlines():
            clean = line.strip()
            if not clean:
                continue
            total += 1
            # Do not process common browser cookie/session dump structures.
            if re.search(r"(?i)\b(sessionid|session_token|auth_token|access_token|refresh_token)\b\s*[:=]", clean):
                raise ValueError("ফাইলে সম্ভাব্য login/session token পাওয়া গেছে; নিরাপত্তার জন্য processing বন্ধ।")
            if clean.startswith("# Netscape HTTP Cookie File"):
                raise ValueError("Browser cookie export ফাইল গ্রহণ করা হয় না।")
            key = clean.casefold()
            if key not in seen:
                seen.add(key)
                unique.append(clean)
    return total, unique, total - len(unique)

async def download_telegram_file(context, file_id):
    tg_file = await context.bot.get_file(file_id)
    buf = io.BytesIO()
    await tg_file.download_to_memory(out=buf)
    return buf.getvalue()

async def progress_message(message, total_steps, current, status="Processing"):
    percent = int((current / max(total_steps, 1)) * 100)
    filled = min(20, percent // 5)
    bar = "■" * filled + "░" * (20 - filled)
    text = (
        f"⚙️ {status}\n\n"
        f"[{bar}] {percent}%\n"
        f"📄 Files: {current}/{total_steps}"
    )
    try:
        await message.edit_text(text)
    except Exception:
        pass

# --------------------------- User commands ---------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    is_new = register_user(user)
    if is_new:
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    admin_id,
                    "🆕 New user started the bot\n"
                    f"👤 Name: {user.first_name or 'Unknown'}\n"
                    f"🔗 Username: @{user.username or 'Not set'}\n"
                    f"🆔 ID: {user.id}\n"
                    "📱 Phone: Not shared (user may optionally share it)\n"
                    f"🕒 Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                )
            except Exception:
                log.exception("Could not notify admin %s", admin_id)
    if not await join_gate(update, context):
        return
    await update.message.reply_text(
        user_home_text(user), reply_markup=home_keyboard(user.id)
    )

async def share_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    contact = update.message.contact
    user = update.effective_user
    if contact.user_id != user.id:
        await update.message.reply_text("নিজের Telegram contact share করুন।")
        return
    register_user(user)
    update_phone(user.id, contact.phone_number)
    await update.message.reply_text(
        "✅ Contact সংরক্ষণ হয়েছে। এটি ঐচ্ছিক ছিল।",
        reply_markup=home_keyboard(user.id)
    )
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(
                admin_id,
                f"📱 User shared contact voluntarily\nID: {user.id}\n"
                f"Name: {user.first_name}\nPhone: {contact.phone_number}"
            )
        except Exception:
            pass

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await join_gate(update, context):
        return
    user = update.effective_user
    if setting("maintenance") == "1" and not is_admin(user.id):
        await update.message.reply_text("🛠 Bot maintenance চলছে। পরে চেষ্টা করুন।")
        return
    row = user_row(user.id)
    remaining = int(row["quota"]) if row else 0
    if not is_admin(user.id) and remaining <= 0:
        await update.message.reply_text(
            "⛔ আপনার processing limit শেষ। নতুন limit কিনতে Buy Limit ব্যবহার করুন।",
            reply_markup=home_keyboard(user.id)
        )
        return
    doc = update.message.document
    filename = safe_filename(doc.file_name or "document.txt")
    if FilePath(filename).suffix.lower() not in (".txt", ".zip"):
        await update.message.reply_text("শুধু .txt অথবা .zip ফাইল দিন।")
        return
    if doc.file_size and doc.file_size > MAX_UPLOAD_MB * 1024 * 1024:
        await update.message.reply_text(f"সর্বোচ্চ ফাইল সাইজ {MAX_UPLOAD_MB} MB।")
        return
    status = await update.message.reply_text("⏳ ফাইল গ্রহণ করা হচ্ছে...")
    try:
        raw = await download_telegram_file(context, doc.file_id)
        extracted = extract_txt_files(filename, raw)
        total, unique, duplicates = process_texts(extracted)
        if not is_admin(user.id) and len(unique) > remaining:
            await status.edit_text(
                f"⛔ এই ফাইলে {len(unique)}টি unique line আছে, "
                f"কিন্তু আপনার limit বাকি {remaining}।\n"
                "ছোট ফাইল দিন অথবা Buy Limit থেকে limit নিন।"
            )
            return
        if len(unique) == 0:
            await status.edit_text("⚠️ ফাইলে কোনো ব্যবহারযোগ্য text line পাওয়া যায়নি।")
            return
        add_daily_used(user.id, len(unique))
        if not is_admin(user.id):
            with connect_db() as con:
                con.execute("UPDATE users SET quota=MAX(0,quota-?) WHERE user_id=?",
                            (len(unique), user.id))
        output = ("\n".join(unique) + "\n").encode("utf-8")
        if len(output) > MAX_OUTPUT_MB * 1024 * 1024:
            raise ValueError("Output ফাইল সর্বোচ্চ অনুমোদিত সাইজ ছাড়িয়েছে।")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("rafim_unique_lines.txt", output)
        out.seek(0)
        with connect_db() as con:
            con.execute("""
                INSERT INTO history(user_id,input_files,total_lines,unique_lines,duplicates)
                VALUES(?,?,?,?,?)
            """, (user.id, len(extracted), total, len(unique), duplicates))
        await status.edit_text(
            "✅ Processing completed!\n\n"
            f"📁 Input TXT files: {len(extracted)}\n"
            f"📝 Total lines: {total}\n"
            f"✅ Unique lines: {len(unique)}\n"
            f"♻️ Duplicate lines removed: {duplicates}\n"
            f"📦 Output size: {len(output)} bytes"
        )
        await context.bot.send_document(
            chat_id=update.effective_chat.id,
            document=out,
            filename=f"rafim_result_{user.id}.zip",
            caption="📦 Your processed TXT file is ready."
        )
    except Exception as exc:
        log.exception("File processing error")
        await status.edit_text(f"❌ Processing বন্ধ হয়েছে:\n{str(exc)[:700]}")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = (update.message.text or "").strip()
    pending = PENDING_TEXT.get(user.id)
    if pending == "txn":
        if len(text) < 5 or len(text) > 80 or not re.fullmatch(r"[A-Za-z0-9_-]+", text):
            await update.message.reply_text("সঠিক Transaction ID দিন (৫–৮০ অক্ষর)।")
            return
        PENDING_TEXT.pop(user.id, None)
        package_id = context.user_data.pop("selected_package", None)
        package = get_package(package_id) if package_id else None
        if not package:
            await update.message.reply_text("Package পাওয়া যায়নি। আবার Buy Limit চাপুন।")
            return
        with connect_db() as con:
            existing = con.execute(
                "SELECT payment_id FROM payments WHERE txn_id=? AND status!='Rejected'",
                (text,)
            ).fetchone()
            if existing:
                await update.message.reply_text("এই Transaction ID আগে জমা হয়েছে।")
                return
            cur = con.execute("""
                INSERT INTO payments(user_id,package_id,quota,amount,txn_id)
                VALUES(?,?,?,?,?)
            """, (user.id, package_id, package["quota"], package["price"], text))
            payment_id = cur.lastrowid
        await update.message.reply_text(
            f"🕒 Payment request জমা হয়েছে!\nRequest ID: #{payment_id}\n"
            "Admin যাচাই করে Approve বা Reject করবেন।"
        )
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    admin_id,
                    "💳 New Nagad payment request\n"
                    f"Request: #{payment_id}\nUser: {user.full_name}\n"
                    f"Username: @{user.username or 'None'}\nUser ID: {user.id}\n"
                    f"Package: {package['quota']} lines\n"
                    f"Amount: ৳{package['price']}\n"
                    f"Transaction ID: {text}",
                    reply_markup=payment_review_keyboard(payment_id)
                )
            except Exception:
                log.exception("Payment notify failed")
        return

    if pending == "force_channel":
        if not text.startswith("@") and not text.startswith("-100"):
            await update.message.reply_text("Channel username (@channel) অথবা numeric channel ID দিন।")
            return
        set_setting("force_channel", text)
        PENDING_TEXT.pop(user.id, None)
        await update.message.reply_text(
            f"✅ Force-join channel সেট হয়েছে: {text}\n"
            "এখন /setjoinlink দিয়ে join link সেট করুন।"
        )
        return

    if pending == "force_link":
        if not text.startswith("https://t.me/"):
            await update.message.reply_text("সঠিক public/private Telegram invite link দিন।")
            return
        set_setting("force_link", text)
        PENDING_TEXT.pop(user.id, None)
        await update.message.reply_text("✅ Force-join link আপডেট হয়েছে।")
        return

    if pending == "broadcast":
        PENDING_TEXT.pop(user.id, None)
        with connect_db() as con:
            ids = [r["user_id"] for r in con.execute("SELECT user_id FROM users")]
        sent = 0
        failed = 0
        status = await update.message.reply_text(f"📢 Broadcast শুরু: {len(ids)} users")
        for uid in ids:
            try:
                await context.bot.send_message(uid, text)
                sent += 1
            except Exception:
                failed += 1
            await asyncio.sleep(0.04)
        await status.edit_text(f"✅ Broadcast complete\nSent: {sent}\nFailed: {failed}")
        return

    await update.message.reply_text(
        "Menu থেকে একটি অপশন বেছে নিন অথবা TXT/ZIP ফাইল পাঠান।",
        reply_markup=home_keyboard(user.id)
    )

# --------------------------- Buy limit ---------------------------

async def show_packages(query):
    rows = packages()
    if not rows:
        await safe_edit(query, "এখন কোনো package চালু নেই। Admin-এর সঙ্গে যোগাযোগ করুন।")
        return
    buttons = [
        [InlineKeyboardButton(
            f"📦 {r['quota']} lines — ৳{r['price']}",
            callback_data=f"pkg:{r['package_id']}"
        )] for r in rows
    ]
    buttons.append([InlineKeyboardButton("🏠 Main Menu", callback_data="home")])
    await safe_edit(
        query,
        "💳 LIMIT PURCHASE\n\n"
        f"পেমেন্ট: Nagad — {NAGAD_NUMBER}\n"
        "Package বেছে নিন। টাকা পাঠানোর আগে অভিভাবকের অনুমতি নিন।",
        InlineKeyboardMarkup(buttons)
    )

# --------------------------- Admin actions ---------------------------

async def show_pending(query):
    with connect_db() as con:
        rows = con.execute(
            "SELECT * FROM payments WHERE status='Pending' ORDER BY payment_id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        await safe_edit(query, "✅ কোনো Pending payment নেই।", admin_keyboard())
        return
    for r in rows:
        try:
            await query.message.reply_text(
                f"💳 Request #{r['payment_id']}\nUser ID: {r['user_id']}\n"
                f"Quota: {r['quota']}\nAmount: ৳{r['amount']}\n"
                f"Txn ID: {r['txn_id']}",
                reply_markup=payment_review_keyboard(r["payment_id"])
            )
        except Exception:
            pass
    await safe_edit(query, "উপরের প্রতিটি request Approve বা Reject করুন।", admin_keyboard())

async def review_payment(query, context, payment_id, approve):
    with connect_db() as con:
        p = con.execute("SELECT * FROM payments WHERE payment_id=?", (payment_id,)).fetchone()
        if not p:
            await query.answer("Payment not found", show_alert=True)
            return
        if p["status"] != "Pending":
            await query.answer(f"Already {p['status']}", show_alert=True)
            return
        new_status = "Approved" if approve else "Rejected"
        con.execute("""
            UPDATE payments SET status=?, reviewed_at=?, reviewed_by=?
            WHERE payment_id=?
        """, (new_status, datetime.utcnow().isoformat(), query.from_user.id, payment_id))
        if approve:
            con.execute(
                "UPDATE users SET quota=quota+?, plan='Paid' WHERE user_id=?",
                (p["quota"], p["user_id"])
            )
    try:
        await context.bot.send_message(
            p["user_id"],
            ("✅ আপনার payment APPROVED হয়েছে!\n" if approve else
             "❌ আপনার payment REJECTED হয়েছে। Admin-এর সঙ্গে যোগাযোগ করুন।")
            + (f"📦 Added limit: {p['quota']} lines" if approve else "")
        )
    except Exception:
        pass
    await safe_edit(query, f"Request #{payment_id}: {new_status}")
    await query.answer(new_status)

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    data = q.data

    if data == "checkjoin":
        if await check_force_join(context, uid):
            await safe_edit(q, user_home_text(q.from_user), home_keyboard(uid))
        else:
            await q.answer("আগে Channel Join করুন।", show_alert=True)
        return

    if not await join_gate(update, context):
        return

    if data == "home":
        await safe_edit(q, user_home_text(q.from_user), home_keyboard(uid))
    elif data == "upload":
        await safe_edit(q, "📤 একটি .txt অথবা .zip ফাইল পাঠান।\n"
                            "শুধু সাধারণ text file organize ও duplicate remove করা হয়।")
    elif data == "limits":
        row = user_row(uid)
        quota = int(row["quota"]) if row else 0
        await safe_edit(q, f"📦 Remaining limit: {quota} lines\n"
                            f"📅 Used today: {daily_used(uid)} lines",
                        InlineKeyboardMarkup([[InlineKeyboardButton("💳 Buy Limit", callback_data="buy")],
                                              [InlineKeyboardButton("🏠 Home", callback_data="home")]]))
    elif data == "buy":
        await show_packages(q)
    elif data.startswith("pkg:"):
        package_id = int(data.split(":", 1)[1])
        package = get_package(package_id)
        if not package:
            await safe_edit(q, "Package unavailable.")
            return
        context.user_data["selected_package"] = package_id
        PENDING_TEXT[uid] = "txn"
        await safe_edit(
            q,
            f"💳 Nagad Payment\n\n"
            f"Number: {NAGAD_NUMBER}\n"
            f"Amount: ৳{package['price']}\n"
            f"Limit: {package['quota']} lines\n\n"
            "পেমেন্ট সম্পন্ন হলে Transaction ID এখানে পাঠান। "
            "Admin যাচাই করে Approve/Reject করবেন।"
        )
    elif data == "profile":
        await safe_edit(q, user_home_text(q.from_user), home_keyboard(uid))
    elif data == "history":
        with connect_db() as con:
            rows = con.execute(
                "SELECT * FROM history WHERE user_id=? ORDER BY history_id DESC LIMIT 10",
                (uid,)
            ).fetchall()
        if not rows:
            msg = "📂 এখনো কোনো processing history নেই।"
        else:
            msg = "📂 LAST 10 HISTORY\n\n" + "\n".join(
                f"#{r['history_id']} | Files {r['input_files']} | "
                f"Lines {r['total_lines']} | Unique {r['unique_lines']} | "
                f"Duplicate {r['duplicates']}"
                for r in rows
            )
        await safe_edit(q, msg, home_keyboard(uid))
    elif data == "status":
        await safe_edit(q, f"🟢 Bot online\nUptime: {int(time.time()-START_TIME)} seconds")
    elif data == "settings":
        await safe_edit(q, "⚙️ Settings\nFile type: TXT / ZIP\nDuplicate removal: ON\nCookie/session validation: OFF")
    elif data == "help":
        await safe_edit(q,
            "ℹ️ HELP\n\n1. Upload TXT or ZIP.\n"
            "2. Bot extracts TXT files.\n3. Duplicate text lines are removed.\n"
            "4. A ZIP result is returned.\n\n"
            "This bot does not test logins, cookies, tokens or accounts."
        )
    elif data == "sharephone":
        kb = ReplyKeyboardMarkup(
            [[KeyboardButton("📱 Share my phone number", request_contact=True)]],
            resize_keyboard=True, one_time_keyboard=True
        )
        await q.message.reply_text(
            "Phone number optional. নিজের নম্বর শেয়ার করতে নিচের বাটন চাপুন।",
            reply_markup=kb
        )
    elif data == "admin":
        if not is_admin(uid):
            await q.answer("Admin only", show_alert=True)
            return
        await safe_edit(q, "🛠 ADMIN PANEL", admin_keyboard())
    elif data.startswith("payok:") or data.startswith("payno:"):
        if not is_admin(uid):
            await q.answer("Admin only", show_alert=True)
            return
        approve = data.startswith("payok:")
        payment_id = int(data.split(":", 1)[1])
        await review_payment(q, context, payment_id, approve)
    elif data == "apending":
        if is_admin(uid):
            await show_pending(q)
    elif data == "astats":
        if not is_admin(uid):
            return
        with connect_db() as con:
            users = con.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
            pending = con.execute("SELECT COUNT(*) n FROM payments WHERE status='Pending'").fetchone()["n"]
            approved = con.execute("SELECT COUNT(*) n FROM payments WHERE status='Approved'").fetchone()["n"]
            total_quota = con.execute("SELECT COALESCE(SUM(quota),0) n FROM users").fetchone()["n"]
        await safe_edit(q, f"📊 Statistics\nUsers: {users}\nPending payments: {pending}\n"
                            f"Approved payments: {approved}\nRemaining user quota total: {total_quota}",
                        admin_keyboard())
    elif data == "abroadcast":
        if is_admin(uid):
            PENDING_TEXT[uid] = "broadcast"
            await safe_edit(q, "📢 Broadcast text পাঠান।")
    elif data == "aforce":
        if is_admin(uid):
            PENDING_TEXT[uid] = "force_channel"
            await safe_edit(q, "Force-join channel username দিন, যেমন @yourchannel\n"
                                "Bot-কে channel admin করতে হবে।")
    elif data == "apackages":
        if is_admin(uid):
            rows = packages()
            msg = "📦 ACTIVE PACKAGES\n" + "\n".join(
                f"ID {r['package_id']}: {r['quota']} lines — ৳{r['price']}"
                for r in rows
            )
            msg += "\n\nPackage edit: /setpackage QUOTA PRICE\nExample: /setpackage 2000 60"
            await safe_edit(q, msg, admin_keyboard())
    elif data == "amaint":
        if is_admin(uid):
            new_value = "0" if setting("maintenance") == "1" else "1"
            set_setting("maintenance", new_value)
            await safe_edit(q, f"Maintenance: {'ON' if new_value == '1' else 'OFF'}",
                            admin_keyboard())

# --------------------------- Admin commands ---------------------------

async def admin_only(update):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return False
    return True

async def setpackage_cmd(update, context):
    if not await admin_only(update):
        return
    if len(context.args) != 2 or not all(x.isdigit() for x in context.args):
        await update.message.reply_text("ব্যবহার: /setpackage QUOTA PRICE\nExample: /setpackage 2000 60")
        return
    quota, price = map(int, context.args)
    if quota < 1 or price < 1:
        await update.message.reply_text("Quota ও price 1-এর বেশি হতে হবে।")
        return
    with connect_db() as con:
        con.execute("INSERT INTO packages(quota,price,active) VALUES(?,?,1)", (quota, price))
    await update.message.reply_text(f"✅ Package added: {quota} lines — ৳{price}")

async def setjoinlink_cmd(update, context):
    if not await admin_only(update):
        return
    if not context.args or not context.args[0].startswith("https://t.me/"):
        await update.message.reply_text("ব্যবহার: /setjoinlink https://t.me/yourchannel")
        return
    set_setting("force_link", context.args[0])
    await update.message.reply_text("✅ Join link updated.")

async def setchannel_cmd(update, context):
    if not await admin_only(update):
        return
    if not context.args:
        await update.message.reply_text("ব্যবহার: /setchannel @yourchannel")
        return
    channel = context.args[0]
    set_setting("force_channel", channel)
    await update.message.reply_text(
        f"✅ Force-join channel set: {channel}\n"
        "Ensure bot is admin in that channel. Then set link with /setjoinlink."
    )

async def admin_cmd(update, context):
    if not await admin_only(update):
        return
    await update.message.reply_text("🛠 ADMIN PANEL", reply_markup=admin_keyboard())

async def cancel_cmd(update, context):
    PENDING_TEXT.pop(update.effective_user.id, None)
    context.user_data.pop("selected_package", None)
    await update.message.reply_text("Cancelled.", reply_markup=home_keyboard(update.effective_user.id))

# --------------------------- Health server ---------------------------

@web.get("/")
def index():
    return jsonify({
        "status": "online",
        "bot": BOT_NAME,
        "service": "Telegram file manager",
        "uptime_seconds": int(time.time() - START_TIME)
    })

@web.get("/health")
def health():
    return jsonify({"ok": True, "status": "healthy"})

def run_web():
    web.run(host="0.0.0.0", port=PORT, threaded=True, use_reloader=False)

async def run_bot():
    global BOT_APP
    BOT_APP = Application.builder().token(BOT_TOKEN).build()
    BOT_APP.add_handler(CommandHandler("start", start))
    BOT_APP.add_handler(CommandHandler("admin", admin_cmd))
    BOT_APP.add_handler(CommandHandler("setpackage", setpackage_cmd))
    BOT_APP.add_handler(CommandHandler("setchannel", setchannel_cmd))
    BOT_APP.add_handler(CommandHandler("setjoinlink", setjoinlink_cmd))
    BOT_APP.add_handler(CommandHandler("cancel", cancel_cmd))
    BOT_APP.add_handler(CallbackQueryHandler(callback_handler))
    BOT_APP.add_handler(MessageHandler(filters.CONTACT, share_contact))
    BOT_APP.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    BOT_APP.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    await BOT_APP.initialize()
    await BOT_APP.start()
    await BOT_APP.updater.start_polling(drop_pending_updates=True)
    log.info("%s started", BOT_NAME)
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await BOT_APP.updater.stop()
        await BOT_APP.stop()
        await BOT_APP.shutdown()

def main():
    if not BOT_TOKEN:
        raise SystemExit("ERROR: Set BOT_TOKEN environment variable.")
    if not ADMIN_IDS:
        raise SystemExit("ERROR: Set ADMIN_IDS environment variable (numeric Telegram user ID).")
    init_db()
    threading.Thread(target=run_web, daemon=True).start()
    asyncio.run(run_bot())

if __name__ == "__main__":
    main()
