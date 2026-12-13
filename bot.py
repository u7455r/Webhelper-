import os
import json
import random
from datetime import datetime, timezone, timedelta
from threading import Thread
from flask import Flask
import telebot
from telebot import types

# ================= CONFIGURATION =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "8963227766:AAG2P_175I75QUIb2ZngQ9RRz5ydYU557fQ")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8298133943"))
OWNER_USERNAME = "rafimhossen"
DATA_FILE = "rafim_final_bot_data.json"
BD_TZ = timezone(timedelta(hours=6))

DEFAULT_DATA = {
    "site_url": "https://maximum-earwig.10web.cloud/",
    "nagad_number": "01726836941",
    "whatsapp_number": "01310153278",
    "channels": ["@bdgiveaways24", "@Pythonchecker1", "@bdgivewaychat"],
    "users": {},
    "orders": [],
    "services": {
        "bot": {"name": "🤖 কাস্টম টেলিগ্রাম বট", "price": 350},
        "web": {"name": "🌐 কাস্টম ওয়েবসাইট / ল্যান্ডিং পেজ", "price": 500},
        "app": {"name": "📱 অ্যান্ড্রয়েড ওয়েবভিউ অ্যাপ", "price": 400},
        "host": {"name": "☁️ ২৪/৭ বট হোস্টিং সেটআপ", "price": 200},
        "edit": {"name": "🎨 পোস্টার, ব্যানার ও রিলস এডিট", "price": 150},
    },
    "offers": [
        {
            "title": "🔥 কম্বো অফার: বট + হোস্টিং",
            "details": "একসাথে কাস্টম বট ও ২৪/৭ হোস্টিং নিলে বিশেষ ডিসকাউন্ট ও দ্রুত অনলাইন ডেলিভারি!"
        },
        {
            "title": "⚡ ১০০% অনলাইন ডিজিটাল সার্ভিস",
            "details": "কোনো ডেলিভারি চার্জ ছাড়াই সারা বাংলাদেশ থেকে সরাসরি অনলাইনে অর্ডার ও সাপোর্ট।"
        }
    ]
}

def now_bd():
    return datetime.now(BD_TZ).strftime("%d %b %Y, %I:%M:%S %p")

def load_data():
    if not os.path.exists(DATA_FILE):
        save_data(DEFAULT_DATA)
        return json.loads(json.dumps(DEFAULT_DATA))
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            for k, v in DEFAULT_DATA.items():
                if k not in loaded:
                    loaded[k] = json.loads(json.dumps(v))
            return loaded
    except Exception:
        return json.loads(json.dumps(DEFAULT_DATA))

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

db = load_data()
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

user_states = {}
admin_states = {}

# ================= KEEP-ALIVE WEB SERVER =================
app = Flask(__name__)

@app.route("/")
def home():
    return "Rafim SmartGuard Bot — 100% Online Service Live!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

# ================= KEYBOARDS =================
def main_menu_keyboard(user_id):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("🛒 সার্ভিস ও অর্ডার করুন"),
        types.KeyboardButton("💬 অ্যাডমিনের সাথে কথা বলুন"),
    )
    kb.add(
        types.KeyboardButton("🎁 অফারসমূহ"),
        types.KeyboardButton("🌐 আমাদের সাইট"),
    )
    kb.add(
        types.KeyboardButton("💳 নগদ ও WhatsApp"),
        types.KeyboardButton("👨‍💻 ডেভেলপার তথ্য"),
    )
    if user_id == ADMIN_ID:
        kb.add(types.KeyboardButton("⚙️ Admin Panel"))
    return kb

def services_inline_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, item in db["services"].items():
        kb.add(
            types.InlineKeyboardButton(
                text=f"{item['name']} — ৳{item['price']}",
                callback_data=f"srv_{key}",
            )
        )
    return kb

def admin_order_actions(target_user_id, order_code):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(
            text="✅ Confirm", callback_data=f"act_confirm_{target_user_id}_{order_code}"
        ),
        types.InlineKeyboardButton(
            text="📦 Delivered", callback_data=f"act_deliver_{target_user_id}_{order_code}"
        ),
    )
    kb.add(
        types.InlineKeyboardButton(
            text="💬 ইউজারকে রিপ্লাই দিন", callback_data=f"act_replyhint_{target_user_id}"
        )
    )
    return kb

def admin_panel_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("📊 বট স্ট্যাটাস ও সামারি", callback_data="adm_stats"),
        types.InlineKeyboardButton("💰 সার্ভিসের দাম পরিবর্তন করুন", callback_data="adm_edit_price"),
        types.InlineKeyboardButton("➕ নতুন সার্ভিস যোগ করুন", callback_data="adm_add_srv"),
        types.InlineKeyboardButton("🗑️ সার্ভিস ডিলিট করুন", callback_data="adm_del_srv"),
        types.InlineKeyboardButton("🎁 নতুন অফার যোগ করুন", callback_data="adm_add_offer"),
        types.InlineKeyboardButton("🗑️ অফার ডিলিট করুন", callback_data="adm_del_offer"),
        types.InlineKeyboardButton("🌐 ওয়েবসাইট লিংক পরিবর্তন করুন", callback_data="adm_set_site"),
        types.InlineKeyboardButton("💳 নগদ ও WhatsApp আপডেট করুন", callback_data="adm_set_pay"),
        types.InlineKeyboardButton("📢 সব ইউজারকে ব্রডকাস্ট দিন", callback_data="adm_broadcast_hint"),
    )
    return kb

# ================= START & MENU HANDLERS =================
@bot.message_handler(commands=["start"])
def handle_start(message):
    u = message.from_user
    user_id = u.id
    uid_str = str(user_id)
    is_new_user = uid_str not in db["users"]

    full_name = f"{u.first_name or ''} {u.last_name or ''}".strip() or "নাম নেই"
    username = f"@{u.username}" if u.username else "নেই"
    profile_link = f'<a href="tg://user?id={user_id}">প্রোফাইল দেখুন</a>'
    joined_at = now_bd()

    if is_new_user:
        db["users"][uid_str] = {
            "id": user_id,
            "name": full_name,
            "username": username,
            "first_seen": joined_at,
            "last_seen": joined_at,
        }
        save_data(db)

        if user_id != ADMIN_ID:
            new_user_alert = (
                "🆕 <b>নতুন ইউজার বট স্টার্ট করেছে!</b> 🔔\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"👤 <b>পূর্ণ নাম:</b> {full_name}\n"
                f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
                f"✈️ <b>Username:</b> {username}\n"
                f"🔗 <b>Profile:</b> {profile_link}\n"
                f"🌐 <b>Language:</b> <code>{u.language_code or 'unknown'}</code>\n"
                f"🕒 <b>সময়:</b> {joined_at}\n"
                f"👥 <b>মোট ইউজার:</b> {len(db['users'])} জন\n"
                "━━━━━━━━━━━━━━━━━━━━"
            )
            try:
                bot.send_message(ADMIN_ID, new_user_alert)
            except Exception as e:
                print("New user alert error:", e)
    else:
        db["users"][uid_str]["name"] = full_name
        db["users"][uid_str]["username"] = username
        db["users"][uid_str]["last_seen"] = joined_at
        save_data(db)

    user_states.pop(user_id, None)
    args = message.text.split()
    payload = args[1] if len(args) > 1 else ""

    ch_text = " | ".join(db.get("channels", []))
    welcome_text = (
        "✨ <b>আসসালামু আলাইকুম! স্বাগতম Rafim SmartGuard-এ</b> ✨\n\n"
        "পরিচালনায়: <b>MD Rafim Hossen</b> (@rafimhossen)\n"
        "📍 লোকেশন: <b>বাংলাদেশ</b> (১০০% অনলাইন ডিজিটাল সার্ভিস)\n"
        f"🌐 ওয়েবসাইট: <a href='{db['site_url']}'>ভিজিট করুন</a>\n"
        f"📢 চ্যানেল ও গ্রুপ: {ch_text}\n\n"
        "নিচের বাটন থেকে সহজেই সার্ভিস অর্ডার করুন, অফার দেখুন অথবা সরাসরি কথা বলুন! 😊🚀"
    )
    bot.send_message(user_id, welcome_text, reply_markup=main_menu_keyboard(user_id), disable_web_page_preview=True)

    if payload == "order":
        start_order(user_id)
    elif payload == "chat":
        start_chat(user_id)

@bot.message_handler(func=lambda m: m.text == "🛒 সার্ভিস ও অর্ডার করুন")
def on_btn_order(message):
    start_order(message.from_user.id)

@bot.message_handler(func=lambda m: m.text == "💬 অ্যাডমিনের সাথে কথা বলুন")
def on_btn_chat(message):
    start_chat(message.from_user.id)

@bot.message_handler(func=lambda m: m.text == "🎁 অফারসমূহ")
def on_btn_offers(message):
    offers = db.get("offers", [])
    if not offers:
        bot.send_message(message.from_user.id, "🎁 বর্তমানে কোনো বিশেষ অফার নেই। খুব শীঘ্রই নতুন অফার আসছে! ✨")
        return

    lines = ["🎁 <b>আমাদের চলমান বিশেষ অফারসমূহ</b> 🎁\n━━━━━━━━━━━━━━━━━━━━"]
    for idx, off in enumerate(offers, start=1):
        lines.append(f"<b>{idx}. {off['title']}</b>\n📌 {off['details']}\n")
    lines.append("🛒 অফার নিতে নিচের <b>«🛒 সার্ভিস ও অর্ডার করুন»</b> বাটনে চাপ দিন! 😊")
    bot.send_message(message.from_user.id, "\n".join(lines))

@bot.message_handler(func=lambda m: m.text == "🌐 আমাদের সাইট")
def on_btn_site(message):
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🌐 ওয়েবসাইট ওপেন করুন", url=db["site_url"]))
    bot.send_message(
        message.from_user.id,
        f"🌐 <b>আমাদের অফিশিয়াল ওয়েবসাইট:</b>\n{db['site_url']}\n\n"
        "সাইট ভিজিট করুন অথবা সরাসরি বট থেকে অর্ডার দিন! 🚀",
        reply_markup=kb,
    )

@bot.message_handler(func=lambda m: m.text == "💳 নগদ ও WhatsApp")
def on_btn_payment(message):
    bot.send_message(
        message.from_user.id,
        f"💳 <b>পেমেন্ট ও সরাসরি যোগাযোগ</b> 💳\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🟠 <b>Nagad Personal (Only):</b> <code>{db['nagad_number']}</code>\n"
        f"💬 <b>WhatsApp:</b> <code>{db['whatsapp_number']}</code>\n"
        f"🌍 <b>সার্ভিস পদ্ধতি:</b> ১০০% অনলাইন (কোনো ডেলিভারি চার্জ নেই)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"নগদে Send Money করার পর TrxID সংরক্ষণ করুন। ধন্যবাদ! 🙏",
    )

@bot.message_handler(func=lambda m: m.text == "👨‍💻 ডেভেলপার তথ্য")
def on_btn_info(message):
    ch_text = "\n".join([f"• {c}" for c in db.get("channels", [])])
    bot.send_message(
        message.from_user.id,
        f"👨‍💻 <b>ডেভেলপার ও সাপোর্ট তথ্য</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>নাম:</b> MD Rafim Hossen\n"
        f"📍 <b>ঠিকানা:</b> বাংলাদেশ\n"
        f"✈️ <b>টেলিগ্রাম:</b> @{OWNER_USERNAME}\n"
        f"💬 <b>WhatsApp:</b> <code>{db['whatsapp_number']}</code>\n"
        f"🌐 <b>ওয়েবসাইট:</b> {db['site_url']}\n"
        f"📢 <b>চ্যানেল ও গ্রুপ:</b>\n{ch_text}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"যেকোনো প্রয়োজনে নির্দ্বিধায় মেসেজ করুন! 😊",
        disable_web_page_preview=True,
    )

@bot.message_handler(func=lambda m: m.text == "⚙️ Admin Panel")
def on_btn_admin(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.from_user.id, "⛔ এই প্যানেলটি শুধুমাত্র অ্যাডমিনের জন্য।")
        return
    admin_states.pop(ADMIN_ID, None)
    bot.send_message(
        ADMIN_ID,
        f"⚙️ <b>Rafim SmartGuard — Final Admin Panel</b> ⚙️\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 মোট ইউজার: <b>{len(db['users'])}</b> | 📦 মোট অর্ডার: <b>{len(db['orders'])}</b>\n"
        f"🌐 সাইট: <code>{db['site_url']}</code>\n"
        f"🟠 নগদ: <code>{db['nagad_number']}</code> | 💬 WA: <code>{db['whatsapp_number']}</code>\n"
        f"🎁 মোট অফার: <b>{len(db['offers'])}</b>টি\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"নিচের বাটন থেকে যেকোনো কিছু পরিচালনা করুন:",
        reply_markup=admin_panel_keyboard(),
    )

# ================= ORDER & CHAT STARTERS =================
def start_order(user_id):
    user_states[user_id] = {"mode": "order", "step": "service"}
    bot.send_message(
        user_id,
        "🛒 <b>নতুন অনলাইন সার্ভিস অর্ডার শুরু হয়েছে!</b>\n"
        "<i>(১০০% অনলাইন সার্ভিস — কোনো ডেলিভারি চার্জ নেই)</i>\n\n"
        "<b>১. কোন সার্ভিসটি নিতে চান তা নিচের বাটন থেকে সিলেক্ট করুন:</b> 👇",
        reply_markup=services_inline_keyboard(),
    )

def start_chat(user_id):
    user_states[user_id] = {"mode": "chat"}
    bot.send_message(
        user_id,
        "💬 <b>লাইভ চ্যাট চালু হয়েছে!</b> 😊\n\n"
        "আপনি এখন যা লিখবেন তা সরাসরি <b>MD Rafim Hossen</b>-এর কাছে পৌঁছে যাবে এবং তিনি এখান থেকেই আপনাকে রিপ্লাই দেবেন।",
        reply_markup=main_menu_keyboard(user_id),
    )

# ================= INLINE CALLBACKS (ORDER) =================
@bot.callback_query_handler(func=lambda call: call.data.startswith("srv_"))
def cb_service_selected(call):
    user_id = call.from_user.id
    key = call.data.replace("srv_", "", 1)
    if key not in db["services"]:
        bot.answer_callback_query(call.id, "সার্ভিসটি পাওয়া যায়নি!")
        return

    srv = db["services"][key]
    user_states[user_id] = {
        "mode": "order",
        "step": "name",
        "service_name": srv["name"],
        "service_price": int(srv["price"]),
        "total": int(srv["price"]),
    }

    bot.edit_message_text(
        chat_id=user_id,
        message_id=call.message.message_id,
        text=f"✅ সিলেক্টেড সার্ভিস: <b>{srv['name']}</b>\n"
             f"💵 মোট বিল: <b>৳{srv['price']}</b> <i>(অনলাইন সার্ভিস)</i>\n\n"
             f"<b>২. অনুগ্রহ করে আপনার পূর্ণ নাম লিখুন:</b> ✍️",
    )
    bot.answer_callback_query(call.id, "সার্ভিস সিলেক্ট হয়েছে!")

# ================= ADMIN CALLBACKS =================
@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_"))
def cb_admin_panel(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "শুধুমাত্র অ্যাডমিনের জন্য!")
        return

    action = call.data.replace("adm_", "", 1)

    if action == "stats":
        srv_list = "\n".join([f"• <code>{k}</code>: {v['name']} — <b>৳{v['price']}</b>" for k, v in db["services"].items()])
        bot.send_message(
            ADMIN_ID,
            f"📊 <b>বট স্ট্যাটাস ও রিপোর্ট</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👥 মোট ইউজার: <b>{len(db['users'])}</b> জন\n"
            f"📦 মোট অর্ডার: <b>{len(db['orders'])}</b> টি\n"
            f"🎁 চলমান অফার: <b>{len(db['offers'])}</b> টি\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>সার্ভিসসমূহ:</b>\n{srv_list}",
        )

    elif action == "edit_price":
        srv_lines = "\n".join([f"• <code>{k}</code> — {v['name']}: <b>৳{v['price']}</b>" for k, v in db["services"].items()])
        admin_states[ADMIN_ID] = "set_price"
        bot.send_message(
            ADMIN_ID,
            f"💰 <b>সার্ভিসের দাম পরিবর্তন করুন</b>\n\nবর্তমান সার্ভিসসমূহ:\n{srv_lines}\n\n"
            f"লিখুন: <code>সার্ভিস_কোড নতুন_দাম</code>\nযেমন: <code>bot 400</code>",
        )

    elif action == "add_srv":
        admin_states[ADMIN_ID] = "add_service"
        bot.send_message(
            ADMIN_ID,
            "➕ <b>নতুন সার্ভিস যোগ করুন</b>\n\n"
            "ফরম্যাট: <code>কোড|দাম|সার্ভিসের নাম</code>\n"
            "যেমন: <code>vote|250|🗳️ ভোট মেকার বট</code>",
        )

    elif action == "del_srv":
        srv_lines = "\n".join([f"• <code>{k}</code> — {v['name']} (৳{v['price']})" for k, v in db["services"].items()])
        admin_states[ADMIN_ID] = "del_service"
        bot.send_message(
            ADMIN_ID,
            f"🗑️ <b>যে সার্ভিসটি ডিলিট করতে চান তার কোড লিখুন:</b>\n\n{srv_lines}\n\nযেমন: <code>edit</code>",
        )

    elif action == "add_offer":
        admin_states[ADMIN_ID] = "add_offer"
        bot.send_message(
            ADMIN_ID,
            "🎁 <b>নতুন অফার যোগ করুন</b>\n\n"
            "ফরম্যাট: <code>অফারের শিরোনাম | অফারের বিস্তারিত</code>\n"
            "যেমন: <code>🔥 ফ্ল্যাশ অফার | আজ সব বটে বিশেষ ছাড়!</code>",
        )

    elif action == "del_offer":
        offers = db.get("offers", [])
        if not offers:
            bot.send_message(ADMIN_ID, "ℹ️ ডিলিট করার মতো কোনো অফার নেই।")
        else:
            lines = "\n".join([f"<b>{i+1}.</b> {o['title']}" for i, o in enumerate(offers)])
            admin_states[ADMIN_ID] = "del_offer"
            bot.send_message(
                ADMIN_ID,
                f"🗑️ <b>কোন অফারটি ডিলিট করতে চান তার নম্বর লিখুন:</b>\n\n{lines}\n\nযেমন: <code>1</code>",
            )

    elif action == "set_site":
        admin_states[ADMIN_ID] = "set_site"
        bot.send_message(
            ADMIN_ID,
            f"🌐 <b>নতুন ওয়েবসাইট লিংক দিন</b>\nবর্তমান লিংক: <code>{db['site_url']}</code>\n\n"
            f"নতুন লিংকটি পেস্ট করুন:",
        )

    elif action == "set_pay":
        admin_states[ADMIN_ID] = "set_pay"
        bot.send_message(
            ADMIN_ID,
            f"💳 <b>নগদ নম্বর ও WhatsApp নম্বর আপডেট করুন</b>\n\n"
            f"ফরম্যাট: <code>নগদ_নম্বর WhatsApp_নম্বর</code>\n"
            f"যেমন: <code>01726836941 01310153278</code>",
        )

    elif action == "broadcast_hint":
        bot.send_message(
            ADMIN_ID,
            "📢 সব পরিচিত ইউজারকে মেসেজ পাঠাতে লিখুন:\n<code>/broadcast আপনার ঘোষণা মেসেজ</code>",
        )

    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("act_"))
def cb_order_status(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "শুধুমাত্র অ্যাডমিনের জন্য!")
        return

    parts = call.data.split("_")
    action = parts[1]
    target_user_id = int(parts[2])
    order_code = parts[3] if len(parts) > 3 else ""

    if action == "confirm":
        bot.send_message(
            target_user_id,
            f"✅ <b>অর্ডার কনফার্মড!</b> 🎉\n\n"
            f"🆔 Order ID: <code>{order_code}</code>\n"
            f"আপনার অনলাইন অর্ডারটি কনফার্ম করা হয়েছে এবং কাজ শুরু হচ্ছে। ধন্যবাদ! 😊",
        )
        bot.answer_callback_query(call.id, "কনফার্ম মেসেজ পাঠানো হয়েছে!")

    elif action == "deliver":
        bot.send_message(
            target_user_id,
            f"📦 <b>অর্ডার ডেলিভারি সম্পন্ন!</b> ✨\n\n"
            f"🆔 Order ID: <code>{order_code}</code>\n"
            f"আপনার অর্ডারটি ডেলিভারি করা হয়েছে। আমাদের সাথে থাকার জন্য অসংখ্য ধন্যবাদ! 🙏",
        )
        bot.answer_callback_query(call.id, "ডেলিভারি মেসেজ পাঠানো হয়েছে!")

    elif action == "replyhint":
        bot.send_message(
            ADMIN_ID,
            f"💬 ইউজারকে রিপ্লাই দিতে লিখুন:\n<code>/reply {target_user_id} আপনার মেসেজ</code>",
        )
        bot.answer_callback_query(call.id)

# ================= ADMIN COMMANDS =================
@bot.message_handler(commands=["reply"])
def cmd_reply(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        bot.reply_to(message, "ব্যবহার: <code>/reply User_ID আপনার মেসেজ</code>")
        return
    try:
        uid = int(parts[1])
        msg_txt = parts[2]
        bot.send_message(uid, f"💬 <b>MD Rafim Hossen (অ্যাডমিন):</b>\n\n{msg_txt} 😊")
        bot.reply_to(message, f"✅ ইউজার <code>{uid}</code>-এর কাছে রিপ্লাই পাঠানো হয়েছে!")
    except Exception as e:
        bot.reply_to(message, f"❌ সমস্যা হয়েছে: {e}")

@bot.message_handler(commands=["broadcast"])
def cmd_broadcast(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, "ব্যবহার: <code>/broadcast আপনার ঘোষণা</code>")
        return
    msg_body = parts[1]
    target_ids = set(int(k) for k in db.get("users", {}).keys()) | set(user_states.keys())
    sent = 0
    for uid in target_ids:
        if uid != ADMIN_ID:
            try:
                bot.send_message(uid, f"📢 <b>নতুন ঘোষণা — Rafim SmartGuard:</b>\n\n{msg_body}")
                sent += 1
            except Exception:
                pass
    bot.reply_to(message, f"📢 {sent} জন ইউজারের কাছে ব্রডকাস্ট মেসেজ পাঠানো হয়েছে।")

# ================= TEXT & FLOW HANDLER =================
@bot.message_handler(func=lambda m: True)
def handle_text(message):
    user_id = message.from_user.id
    text = (message.text or "").strip()

    # ১. অ্যাডমিন ইনপুট স্টেট
    if user_id == ADMIN_ID and ADMIN_ID in admin_states:
        mode = admin_states.pop(ADMIN_ID)

        if mode == "set_price":
            parts = text.split()
            if len(parts) == 2 and parts[0] in db["services"] and parts[1].isdigit():
                db["services"][parts[0]]["price"] = int(parts[1])
                save_data(db)
                bot.send_message(ADMIN_ID, f"✅ <b>{db['services'][parts[0]]['name']}</b>-এর নতুন দাম <b>৳{parts[1]}</b> সেট করা হয়েছে!")
            else:
                bot.send_message(ADMIN_ID, "❌ সঠিক ফরম্যাট দিন, যেমন: <code>bot 400</code>")
            return

        elif mode == "add_service":
            parts = text.split("|", 2)
            if len(parts) == 3 and parts[1].strip().isdigit():
                key = parts[0].strip().lower().replace(" ", "_")
                price = int(parts[1].strip())
                name = parts[2].strip()
                db["services"][key] = {"name": name, "price": price}
                save_data(db)
                bot.send_message(ADMIN_ID, f"✅ নতুন সার্ভিস যোগ হয়েছে: <b>{name}</b> — <b>৳{price}</b> (কোড: <code>{key}</code>)")
            else:
                bot.send_message(ADMIN_ID, "❌ সঠিক ফরম্যাট দিন: <code>কোড|দাম|সার্ভিসের নাম</code>")
            return

        elif mode == "del_service":
            if text in db["services"] and len(db["services"]) > 1:
                removed = db["services"].pop(text)
                save_data(db)
                bot.send_message(ADMIN_ID, f"🗑️ সার্ভিস ডিলিট হয়েছে: <b>{removed['name']}</b>")
            else:
                bot.send_message(ADMIN_ID, "❌ সঠিক সার্ভিস কোড দিন (কমপক্ষে ১টি সার্ভিস থাকতে হবে)।")
            return

        elif mode == "add_offer":
            if "|" in text:
                title, details = [x.strip() for x in text.split("|", 1)]
                if title and details:
                    db["offers"].append({"title": title, "details": details})
                    save_data(db)
                    bot.send_message(ADMIN_ID, f"🎁 নতুন অফার যোগ হয়েছে: <b>{title}</b> ✅")
                    return
            bot.send_message(ADMIN_ID, "❌ সঠিক ফরম্যাট দিন: <code>শিরোনাম | বিস্তারিত</code>")
            return

        elif mode == "del_offer":
            if text.isdigit():
                idx = int(text) - 1
                if 0 <= idx < len(db["offers"]):
                    removed = db["offers"].pop(idx)
                    save_data(db)
                    bot.send_message(ADMIN_ID, f"🗑️ অফার ডিলিট হয়েছে: <b>{removed['title']}</b>")
                    return
            bot.send_message(ADMIN_ID, "❌ সঠিক অফার নম্বর দিন।")
            return

        elif mode == "set_site":
            if text.startswith("http://") or text.startswith("https://"):
                db["site_url"] = text
                save_data(db)
                bot.send_message(ADMIN_ID, f"🌐 ওয়েবসাইট লিংক আপডেট হয়েছে:\n<code>{text}</code> ✅")
            else:
                bot.send_message(ADMIN_ID, "❌ লিংকটি <code>https://</code> দিয়ে শুরু হতে হবে।")
            return

        elif mode == "set_pay":
            parts = text.split()
            if len(parts) == 2:
                db["nagad_number"] = parts[0]
                db["whatsapp_number"] = parts[1]
                save_data(db)
                bot.send_message(
                    ADMIN_ID,
                    f"💳 পেমেন্ট ও WhatsApp আপডেট হয়েছে!\n"
                    f"🟠 নগদ: <code>{parts[0]}</code>\n"
                    f"💬 WhatsApp: <code>{parts[1]}</code>",
                )
            else:
                bot.send_message(ADMIN_ID, "❌ ফরম্যাট দিন: <code>নগদ_নম্বর WhatsApp_নম্বর</code>")
            return

    # ২. ইউজার অর্ডার ফ্লো
    state = user_states.get(user_id)
    if state and state.get("mode") == "order":
        step = state.get("step")

        if step == "service":
            bot.send_message(user_id, "👆 অনুগ্রহ করে উপরের বাটন থেকে একটি সার্ভিস সিলেক্ট করুন। 😊", reply_markup=services_inline_keyboard())
            return

        elif step == "name":
            if len(text) < 2:
                bot.send_message(user_id, "✍️ অনুগ্রহ করে আপনার সঠিক পূর্ণ নাম লিখুন।")
                return
            state["name"] = text
            state["step"] = "phone"
            bot.send_message(user_id, "📞 <b>৩. এবার আপনার ১১ সংখ্যার মোবাইল নম্বর লিখুন:</b>\n<i>(যেমন: 017XXXXXXXX)</i>")
            return

        elif step == "phone":
            digits_only = "".join(ch for ch in text if ch.isdigit())
            if len(digits_only) != 11:
                bot.send_message(user_id, "⚠️ অনুগ্রহ করে সঠিক ১১ সংখ্যার মোবাইল নম্বর লিখুন (যেমন: 01712345678)।")
                return
            state["phone"] = digits_only
            state["step"] = "details"
            bot.send_message(user_id, "📝 <b>৪. আপনার প্রজেক্ট বা প্রয়োজনের সংক্ষিপ্ত বিবরণ লিখুন:</b> ✍️")
            return

        elif step == "details":
            if len(text) < 2:
                bot.send_message(user_id, "✍️ অনুগ্রহ করে আপনার প্রয়োজনের বিস্তারিত লিখুন।")
                return
            state["details"] = text
            state["step"] = "trx"
            bot.send_message(
                user_id,
                f"💳 <b>৫. নগদ পেমেন্ট সম্পন্ন করুন</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"🟠 <b>Nagad Personal (Only):</b> <code>{db['nagad_number']}</code>\n"
                f"💵 <b>সর্বমোট বিল:</b> <b>৳{state['total']}</b> <i>(১০০% অনলাইন সার্ভিস)</i>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"টাকা পাঠানোর পর <b>TrxID</b> অথবা <b>যে নম্বর থেকে টাকা পাঠিয়েছেন</b> তা লিখে পাঠান: ✍️",
            )
            return

        elif step == "trx":
            state["trx"] = text
            order_code = f"RFM{random.randint(100000, 999999)}"
            username = f"@{message.from_user.username}" if message.from_user.username else "নেই"
            created_at = now_bd()

            order_record = {
                "order_id": order_code,
                "user_id": user_id,
                "username": username,
                "name": state["name"],
                "phone": state["phone"],
                "details": state["details"],
                "service": state["service_name"],
                "total": state["total"],
                "trx": state["trx"],
                "time": created_at,
            }
            db["orders"].append(order_record)
            save_data(db)

            admin_alert = (
                f"🔥 <b>নতুন অনলাইন অর্ডার এসেছে!</b> 🔥\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"🆔 <b>Order ID:</b> <code>{order_code}</code>\n"
                f"👤 <b>নাম:</b> {state['name']}\n"
                f"📞 <b>ফোন:</b> <code>{state['phone']}</code>\n"
                f"✈️ <b>Telegram:</b> {username} (ID: <code>{user_id}</code>)\n"
                f"📝 <b>বিবরণ:</b> {state['details']}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"🛠 <b>সার্ভিস:</b> {state['service_name']}\n"
                f"💵 <b>মোট বিল:</b> <b>৳{state['total']}</b> (অনলাইন)\n"
                f"🟠 <b>Nagad ({db['nagad_number']}):</b> <code>{state['trx']}</code>\n"
                f"🕒 <b>সময়:</b> {created_at}\n"
                f"━━━━━━━━━━━━━━━━━━━━"
            )

            try:
                bot.send_message(
                    ADMIN_ID,
                    admin_alert,
                    reply_markup=admin_order_actions(user_id, order_code),
                )
            except Exception as e:
                print("Admin order notify error:", e)

            bot.send_message(
                user_id,
                f"🎉 <b>অসংখ্য ধন্যবাদ! আপনার অনলাইন অর্ডারটি সফলভাবে রিসিভ করা হয়েছে!</b> ✅\n\n"
                f"🆔 <b>Order ID:</b> <code>{order_code}</code>\n"
                f"🛠 <b>সার্ভিস:</b> {state['service_name']}\n"
                f"💵 <b>মোট বিল:</b> <b>৳{state['total']}</b>\n"
                f"💬 <b>WhatsApp সাপোর্ট:</b> <code>{db['whatsapp_number']}</code>\n\n"
                f"অ্যাডমিন শীঘ্রই আপনার পেমেন্ট ও অর্ডার যাচাই করে আপডেট জানাবেন। কিছু বলার থাকলে এখানেই মেসেজ লিখুন! 😊",
                reply_markup=main_menu_keyboard(user_id),
            )
            user_states[user_id] = {"mode": "chat"}
            return

    # ৩. সাধারণ মেসেজ / লাইভ চ্যাট
    if user_id != ADMIN_ID:
        username = f"@{message.from_user.username}" if message.from_user.username else "নেই"
        full_name = f"{message.from_user.first_name or ''} {message.from_user.last_name or ''}".strip() or "ইউজার"
        try:
            bot.send_message(
                ADMIN_ID,
                f"📩 <b>নতুন মেসেজ এসেছে!</b> 💬\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"👤 <b>নাম:</b> {full_name} ({username})\n"
                f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
                f"💬 <b>মেসেজ:</b> {text}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"রিপ্লাই দিতে লিখুন:\n<code>/reply {user_id} আপনার উত্তর</code>",
            )
            bot.send_message(
                user_id,
                "✅ আপনার মেসেজটি অ্যাডমিনের কাছে পৌঁছে গেছে! শীঘ্রই রিপ্লাই পাবেন। 😊",
                reply_markup=main_menu_keyboard(user_id),
            )
        except Exception as e:
            print("Forward error:", e)

if __name__ == "__main__":
    Thread(target=run_web, daemon=True).start()
    print("Rafim SmartGuard Final Bot is starting...")
    bot.infinity_polling(none_stop=True, skip_pending=True)
