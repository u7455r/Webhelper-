"""RAFIM BIN INFO & DEMO CREATOR PRO
Safe demo utility: public BIN metadata lookup + fictional, non-payment demo IDs.
It does NOT generate payment-card numbers or test live/dead cards.
"""
import logging, sqlite3, secrets, string, re
from datetime import datetime, timedelta
from functools import wraps
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters)

# ===================== EDIT THESE SETTINGS =====================
BOT_TOKEN = "8963227766:AAG2P_175I75QUIb2ZngQ9RRz5ydYU557fQ"
ADMIN_IDS = {8298133943}  # Replace with your numeric Telegram user ID
BOT_NAME = "RAFIM BIN INFO & DEMO CREATOR PRO"
NAGAD_NUMBER = "01726836941"
SUPPORT_USERNAME = "rafimhossen"
DB_FILE = "rafim_bin_demo.db"
FREE_DAILY_LOOKUPS = 5
FREE_DAILY_DEMOS = 10
PREMIUM_DAYS_DEFAULT = 30
# Public group/channel usernames, e.g. ["@mychannel"]. Empty = disabled.
FORCE_JOIN = []
# Add verified public BIN metadata here. Never guess issuer details.
BIN_DATABASE = {
    # "123456": {"network": "Visa", "issuer": "Example Bank", "country": "Example", "type": "Credit"},
}
# ================================================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("rafim-bin-demo")

MENU = InlineKeyboardMarkup([
    [InlineKeyboardButton("🔎 BIN INFO", callback_data="bininfo"), InlineKeyboardButton("💳 DEMO CREATOR", callback_data="demo")],
    [InlineKeyboardButton("📊 My Usage", callback_data="usage"), InlineKeyboardButton("💎 Premium", callback_data="premium")],
    [InlineKeyboardButton("🧾 Payment Status", callback_data="payments"), InlineKeyboardButton("ℹ️ Help", callback_data="help")],
])

def db():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY, name TEXT, joined TEXT, premium_until TEXT, blocked INTEGER DEFAULT 0)")
        c.execute("CREATE TABLE IF NOT EXISTS usage(uid INTEGER, day TEXT, lookups INTEGER DEFAULT 0, demos INTEGER DEFAULT 0, PRIMARY KEY(uid,day))")
        c.execute("CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, amount TEXT, trx TEXT UNIQUE, status TEXT DEFAULT 'PENDING', created TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS redeems(code TEXT PRIMARY KEY, days INTEGER, used_by INTEGER, used_at TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, action TEXT, detail TEXT, created TEXT)")

def is_admin(uid): return uid in ADMIN_IDS

def premium(uid):
    with db() as c:
        r=c.execute("SELECT premium_until FROM users WHERE uid=?",(uid,)).fetchone()
    if not r or not r[0]: return False
    try: return datetime.fromisoformat(r[0]) > datetime.utcnow()
    except Exception: return False

def ensure_user(u):
    with db() as c:
        old=c.execute("SELECT uid FROM users WHERE uid=?",(u.id,)).fetchone()
        c.execute("INSERT OR IGNORE INTO users(uid,name,joined) VALUES(?,?,?)",(u.id,(u.full_name or "User")[:100],datetime.utcnow().isoformat()))
    if not old:
        for aid in ADMIN_IDS:
            try:
                import asyncio
                # Notification is sent from handlers where bot context exists.
            except Exception: pass

def today_usage(uid):
    day=datetime.utcnow().strftime('%Y-%m-%d')
    with db() as c:
        c.execute("INSERT OR IGNORE INTO usage(uid,day) VALUES(?,?)",(uid,day))
        r=c.execute("SELECT lookups,demos FROM usage WHERE uid=? AND day=?",(uid,day)).fetchone()
    return r[0],r[1]

def bump(uid, field):
    day=datetime.utcnow().strftime('%Y-%m-%d')
    if field not in ('lookups','demos'): return
    with db() as c:
        c.execute("INSERT OR IGNORE INTO usage(uid,day) VALUES(?,?)",(uid,day))
        c.execute(f"UPDATE usage SET {field}={field}+1 WHERE uid=? AND day=?",(uid,day))

def log_action(uid, action, detail):
    with db() as c: c.execute("INSERT INTO history(uid,action,detail,created) VALUES(?,?,?,?)",(uid,action,detail,datetime.utcnow().isoformat()))

async def joined_ok(update, context):
    if not FORCE_JOIN: return True
    uid=update.effective_user.id
    for ch in FORCE_JOIN:
        try:
            m=await context.bot.get_chat_member(ch,uid)
            if m.status not in ('member','administrator','creator'): return False
        except Exception: return False
    return True

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u=update.effective_user; ensure_user(u)
    for aid in ADMIN_IDS:
        try: await context.bot.send_message(aid, f"🆕 New user: {u.full_name}\nID: {u.id}\nUsername: @{u.username}" if u.username else f"🆕 New user: {u.full_name}\nID: {u.id}")
        except Exception: pass
    if not await joined_ok(update,context):
        links='\n'.join(FORCE_JOIN)
        await update.message.reply_text("আগে নির্ধারিত চ্যানেলে Join করুন:\n"+links+"\nতারপর /start দিন.")
        return
    await update.message.reply_text(f"🔥 Welcome to {BOT_NAME}\n\nশুধু public BIN metadata lookup এবং fictional demo ID তৈরি করা হয়। বাস্তব payment card generate বা live-check করা হয় না।",reply_markup=MENU)

async def help_cmd(update,context):
    await update.message.reply_text("ব্যবহার:\n• BIN Info চাপুন, ৬ সংখ্যার BIN পাঠান।\n• Demo Creator চাপুন, BIN ও পরিমাণ দিন (যেমন: 6 digit BIN, 5)।\n• Demo ID বাস্তব কার্ড নয় এবং পেমেন্টে ব্যবহারযোগ্য নয়।\n• Premium নিতে /buy ব্যবহার করুন।")

async def bininfo(update, context, value=None):
    uid=update.effective_user.id
    if not await joined_ok(update,context):
        await update.effective_message.reply_text("আগে Force Join সম্পন্ন করুন, তারপর /start দিন."); return
    val=value or (context.args[0] if context.args else "")
    if not re.fullmatch(r"\d{6}",val):
        context.user_data['mode']='bin'; await update.effective_message.reply_text("৬ সংখ্যার BIN পাঠান। উদাহরণ: 123456"); return
    l,d=today_usage(uid)
    if not premium(uid) and not is_admin(uid) and l>=FREE_DAILY_LOOKUPS:
        await update.effective_message.reply_text("আজকের Free BIN Lookup limit শেষ। Premium নিতে /buy দিন."); return
    data=BIN_DATABASE.get(val)
    bump(uid,'lookups'); log_action(uid,'BIN_LOOKUP',val)
    if data:
        msg=(f"🔎 BIN INFORMATION\nBIN: `{val}`\nNetwork: {data.get('network','Unknown')}\nIssuer: {data.get('issuer','Unknown')}\nCountry: {data.get('country','Unknown')}\nType: {data.get('type','Unknown')}\n\nSource: Local configured database")
    else:
        msg=(f"🔎 BIN INFORMATION\nBIN: `{val}`\n\nStatus: UNKNOWN\nএই BIN-এর verified metadata local database-এ নেই। Admin BIN_DATABASE-এ নির্ভরযোগ্য public metadata যোগ করলে ফল দেখাবে।")
    await update.effective_message.reply_text(msg,parse_mode='Markdown')

async def demo(update, context, bin_value=None, amount=None):
    uid=update.effective_user.id
    if not await joined_ok(update,context):
        await update.effective_message.reply_text("আগে Force Join সম্পন্ন করুন."); return
    if bin_value is None and context.args:
        bin_value = context.args[0]
        amount = context.args[1] if len(context.args) > 1 else None
    if bin_value is None:
        context.user_data['mode']='demo'; await update.effective_message.reply_text("৬ সংখ্যার BIN এবং quantity দিন। উদাহরণ: 123456 5\nসর্বোচ্চ ২০টি fictional demo ID."); return
    if not re.fullmatch(r"\d{6}",bin_value or ''):
        await update.effective_message.reply_text("সঠিক ৬ সংখ্যার BIN দিন।"); return
    try: n=int(amount)
    except Exception: n=0
    if not 1<=n<=20:
        await update.effective_message.reply_text("Quantity 1 থেকে 20-এর মধ্যে দিন।"); return
    l,d=today_usage(uid)
    if not premium(uid) and not is_admin(uid) and d+n>FREE_DAILY_DEMOS:
        await update.effective_message.reply_text(f"আজকের Free demo limit: {FREE_DAILY_DEMOS}. Premium নিতে /buy দিন."); return
    out=[f"DEMO-{bin_value}-{''.join(secrets.choice(string.ascii_uppercase+string.digits) for _ in range(8))}" for _ in range(n)]
    bump(uid,'demos'); log_action(uid,'DEMO_CREATE',f"{bin_value}:{n}")
    await update.effective_message.reply_text("💳 FICTIONAL DEMO IDS\n\n"+'\n'.join(out)+"\n\n⚠️ এগুলো কেবল demo reference ID; card number নয়, payment-এ ব্যবহারযোগ্য নয়।",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📋 Copy text",callback_data="copyhint")]]))

async def text_handler(update, context):
    mode=context.user_data.get('mode')
    if mode=='bin':
        context.user_data.pop('mode',None); await bininfo(update,context,update.message.text.strip()); return
    if mode=='demo':
        context.user_data.pop('mode',None); p=update.message.text.strip().split()
        await demo(update,context,p[0] if p else '',p[1] if len(p)>1 else ''); return
    await update.message.reply_text("Menu থেকে একটি option নির্বাচন করুন।",reply_markup=MENU)

async def buy(update,context):
    await update.effective_message.reply_text(f"💎 PREMIUM\nNagad: {NAGAD_NUMBER}\nPayment করার পর /pay AMOUNT TRANSACTION_ID দিন।\nAdmin approval না হওয়া পর্যন্ত Premium চালু হবে না।")

async def pay(update,context):
    if len(context.args)<2:
        await update.message.reply_text("Format: /pay 100 TRXID"); return
    amount,trx=context.args[0],context.args[1].strip().upper()
    if not amount.isdigit() or len(trx)<5 or len(trx)>40:
        await update.message.reply_text("Amount বা Transaction ID সঠিক নয়।"); return
    try:
        with db() as c: c.execute("INSERT INTO payments(uid,amount,trx,created) VALUES(?,?,?,?)",(update.effective_user.id,amount,trx,datetime.utcnow().isoformat()))
    except sqlite3.IntegrityError:
        await update.message.reply_text("এই Transaction ID আগে জমা হয়েছে।"); return
    await update.message.reply_text("✅ Payment request জমা হয়েছে। Admin review করবেন।")
    for aid in ADMIN_IDS:
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("Approve",callback_data=f"payok:{trx}"),InlineKeyboardButton("Reject",callback_data=f"payno:{trx}")]])
        try: await context.bot.send_message(aid,f"💰 Payment Request\nUser: {update.effective_user.id}\nAmount: {amount}\nTRX: {trx}",reply_markup=kb)
        except Exception: pass

async def redeem(update,context):
    if not context.args:
        await update.message.reply_text("ব্যবহার: /redeem CODE"); return
    code=context.args[0].upper()
    with db() as c:
        r=c.execute("SELECT days,used_by FROM redeems WHERE code=?",(code,)).fetchone()
        if not r or r['used_by'] is not None:
            await update.message.reply_text("Code invalid অথবা already used."); return
        days=int(r['days']); now=datetime.utcnow()
        old=c.execute("SELECT premium_until FROM users WHERE uid=?",(update.effective_user.id,)).fetchone()[0]
        try:
            base=datetime.fromisoformat(old) if old and datetime.fromisoformat(old)>now else now
        except Exception: base=now
        until=(base+timedelta(days=days)).isoformat()
        c.execute("UPDATE users SET premium_until=? WHERE uid=?",(until,update.effective_user.id))
        c.execute("UPDATE redeems SET used_by=?,used_at=? WHERE code=?",(update.effective_user.id,now.isoformat(),code))
    await update.message.reply_text(f"🎉 Premium activated for {days} days.")

async def admin_cmd(update,context):
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text("👑 ADMIN PANEL\n/addbin 123456 Visa ExampleBank Bangladesh Credit\n/addredeem CODE DAYS\n/setjoin @channel\n/clearjoin\n/stats\n/broadcast message")

async def addbin(update,context):
    if not is_admin(update.effective_user.id): return
    if len(context.args)<5 or not re.fullmatch(r'\d{6}',context.args[0]):
        await update.message.reply_text("/addbin 123456 Visa ExampleBank Bangladesh Credit"); return
    b,net,issuer,country,typ=context.args[:5]
    BIN_DATABASE[b]={"network":net,"issuer":issuer,"country":country,"type":typ}
    await update.message.reply_text(f"✅ BIN {b} added to runtime database. Add it to BIN_DATABASE in code to persist after restart.")

async def addredeem(update,context):
    if not is_admin(update.effective_user.id): return
    if len(context.args)!=2 or not context.args[1].isdigit():
        await update.message.reply_text("/addredeem CODE DAYS"); return
    with db() as c: c.execute("INSERT OR REPLACE INTO redeems(code,days,used_by,used_at) VALUES(?,?,NULL,NULL)",(context.args[0].upper(),int(context.args[1])))
    await update.message.reply_text("✅ Redeem code created.")

async def stats(update,context):
    if not is_admin(update.effective_user.id): return
    with db() as c:
        users=c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        pays=c.execute("SELECT COUNT(*) FROM payments WHERE status='PENDING'").fetchone()[0]
        demos=c.execute("SELECT COALESCE(SUM(demos),0) FROM usage").fetchone()[0]
    await update.message.reply_text(f"📊 Stats\nUsers: {users}\nPending payments: {pays}\nDemo IDs generated: {demos}")

async def broadcast(update,context):
    if not is_admin(update.effective_user.id): return
    msg=' '.join(context.args)
    if not msg: await update.message.reply_text("/broadcast Your message"); return
    with db() as c: ids=[r[0] for r in c.execute("SELECT uid FROM users WHERE blocked=0")]
    ok=0
    for uid in ids:
        try: await context.bot.send_message(uid,msg); ok+=1
        except Exception: pass
    await update.message.reply_text(f"Broadcast completed: {ok}/{len(ids)}")

async def setjoin(update,context):
    if not is_admin(update.effective_user.id): return
    if not context.args: await update.message.reply_text("/setjoin @channel"); return
    FORCE_JOIN.clear(); FORCE_JOIN.extend(context.args)
    await update.message.reply_text("Force Join set for this runtime. For persistence, edit FORCE_JOIN in code.")

async def clearjoin(update,context):
    if not is_admin(update.effective_user.id): return
    FORCE_JOIN.clear(); await update.message.reply_text("Force Join disabled.")

async def callbacks(update,context):
    q=update.callback_query; await q.answer()
    key=q.data
    if key=='bininfo': context.user_data['mode']='bin'; await q.message.reply_text("৬ সংখ্যার BIN পাঠান:")
    elif key=='demo': context.user_data['mode']='demo'; await q.message.reply_text("BIN ও quantity দিন, যেমন: 123456 5")
    elif key=='usage':
        l,d=today_usage(q.from_user.id); await q.message.reply_text(f"আজকের ব্যবহার\nBIN lookups: {l}\nDemo IDs: {d}\nPremium: {'ACTIVE' if premium(q.from_user.id) else 'FREE'}")
    elif key=='premium': await q.message.reply_text(f"Nagad: {NAGAD_NUMBER}\nPayment-এর পর /pay AMOUNT TRXID")
    elif key=='payments':
        with db() as c: rows=c.execute("SELECT amount,trx,status,created FROM payments WHERE uid=? ORDER BY id DESC LIMIT 5",(q.from_user.id,)).fetchall()
        await q.message.reply_text("\n".join([f"{r['amount']} | {r['trx']} | {r['status']}" for r in rows]) or "No payment records.")
    elif key=='help': await q.message.reply_text("BIN Info: ৬ digit BIN দিন। Demo Creator: BIN + quantity দিন। বাস্তব কার্ড তৈরি/পরীক্ষা হয় না।")
    elif key=='copyhint': await q.message.reply_text("Message-এর demo IDs long-press করে Copy করুন।")
    elif key.startswith('payok:') or key.startswith('payno:'):
        if not is_admin(q.from_user.id): return
        approve=key.startswith('payok:'); trx=key.split(':',1)[1]
        with db() as c:
            r=c.execute("SELECT uid FROM payments WHERE trx=? AND status='PENDING'",(trx,)).fetchone()
            if not r: await q.message.reply_text("Payment not pending / already handled."); return
            uid=r['uid']; status='APPROVED' if approve else 'REJECTED'
            c.execute("UPDATE payments SET status=? WHERE trx=?",(status,trx))
            if approve:
                row=c.execute("SELECT premium_until FROM users WHERE uid=?",(uid,)).fetchone(); now=datetime.utcnow()
                try: base=datetime.fromisoformat(row[0]) if row[0] and datetime.fromisoformat(row[0])>now else now
                except Exception: base=now
                c.execute("UPDATE users SET premium_until=? WHERE uid=?",((base+timedelta(days=PREMIUM_DAYS_DEFAULT)).isoformat(),uid))
        await q.message.reply_text(f"{status}: {trx}")
        try: await context.bot.send_message(uid,"✅ Premium activated." if approve else "❌ Payment request rejected. Contact support if you think this is an error.")
        except Exception: pass

async def main():
    if BOT_TOKEN=="PASTE_YOUR_BOT_TOKEN_HERE" or not BOT_TOKEN.strip():
        raise SystemExit("Set BOT_TOKEN in bot.py before starting.")
    if 123456789 in ADMIN_IDS: log.warning("Replace the sample ADMIN_IDS value with your own Telegram numeric ID.")
    init_db()
    app=Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler('start',start)); app.add_handler(CommandHandler('help',help_cmd))
    app.add_handler(CommandHandler('bin',bininfo)); app.add_handler(CommandHandler('demo',demo))
    app.add_handler(CommandHandler('buy',buy)); app.add_handler(CommandHandler('pay',pay)); app.add_handler(CommandHandler('redeem',redeem))
    app.add_handler(CommandHandler('admin',admin_cmd)); app.add_handler(CommandHandler('addbin',addbin)); app.add_handler(CommandHandler('addredeem',addredeem))
    app.add_handler(CommandHandler('stats',stats)); app.add_handler(CommandHandler('broadcast',broadcast)); app.add_handler(CommandHandler('setjoin',setjoin)); app.add_handler(CommandHandler('clearjoin',clearjoin))
    app.add_handler(CallbackQueryHandler(callbacks)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,text_handler))
    log.info('%s starting...',BOT_NAME)
    await app.initialize(); await app.start(); await app.updater.start_polling(drop_pending_updates=True)
    import asyncio
    await asyncio.Event().wait()

if __name__=='__main__':
    import asyncio
    asyncio.run(main())
