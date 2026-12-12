import os
import json
import random
from threading import Thread
from flask import Flask
import telebot
from telebot import types

# ================= CONFIGURATION =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "8963227766:AAG2P_175I75QUIb2ZngQ9RRz5ydYU557fQ")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8298133943"))
DATA_FILE = "rafim_bot_data.json"

DEFAULT_DATA = {
    "site_url": "https://u7455r.github.io/Buy-anyone/",
    "nagad_number": "01726836941",
    "inside_charge": 60,
    "outside_charge": 120,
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
            "details": "একসাথে কাস্টম বট ও ২৪/৭ হোস্টিং নিলে বিশেষ ডিসকাউন্ট ও দ্রুত ডেলিভারি সুবিধা!"
        },
        {
            "title": "⚡ নতুন ক্লায়েন্ট স্পেশাল",
            "details": "প্রথম অর্ডারে ফ্রি বেসিক সেটআপ গাইড ও প্রায়োরিটি সাপোর্ট।"
        }
    ]
}

def load_data():
    if not os.path.exists(DATA_FILE):
        save_data(DEFAULT_DATA)
        return json.loads(json.dumps(DEFAULT_DATA))
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            for k, v in DEFAULT_DATA.items():
                if k not in loaded:
                    loaded[k] = v
            return loaded
    except Exception:
        return json.loads(json.dumps(DEFAULT_DATA))

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

db = load_data()
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ইউজার স্টেট: {"mode": "order" | "chat", "step": ..., ...}
user_states = {}
# অ্যাডমিনের ইন্টারেক্টিভ স্টেট
admin_states = {}

# ================= KEEP-ALIVE WEB SERVER =================
app = Flask(__name__)

@app.route("/")
def home():
    return "Rafim Ultimate Guard Bot is Live & Healthy!"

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
        types.KeyboardButton("💳 নগদ পেমেন্ট নম্বর"),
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

def delivery_inline_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton(
            text=f"🏙️ ঢাকার ভিতরে (Inside Dhaka) — +৳{db['inside_charge']}",
            callback_data="zone_inside",
        ),
        types.InlineKeyboardButton(
            text=f"🇧🇩 ঢাকার বাহিরে (Outside Dhaka) — +৳{db['outside_charge']}",
            callback_data="zone_outside",
        ),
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
        types.InlineKeyboardButton("💰 সার্ভিসের দাম পরিবর্তন করুন", callback_data="adm_edit_price"),
        types.InlineKeyboardButton("➕ নতুন সার্ভিস যোগ করুন", callback_data="adm_add_srv"),
        types.InlineKeyboardButton("🎁 নতুন অফার যোগ করুন", callback_data="adm_add_offer"),
        types.InlineKeyboardButton("🗑️ অফার ডিলিট করুন", callback_data="adm_del_offer"),
        types.InlineKeyboardButton("🌐 ওয়েবসাইট লিংক পরিবর্তন করুন", callback_data="adm_set_site"),
        types.InlineKeyboardButton("💳 নগদ নম্বর ও চার্জ আপডেট করুন", callback_data="adm_set_pay"),
    )
    return kb

# ================= START & MENU HANDLERS =================
@bot.message_handler(commands=["start"])
def handle_start(message):
    user_id = message.from_user.id
    user_states.pop(user_id, None)
    args = message.text.split()
    payload = args[1] if len(args) > 1 else ""

    text = (
        "✨ <b>আসসালামু আলাইকুম! স্বাগতম Rafim Ultimate Guard-এ</b> ✨\n\n"
        "পরিচালনায়: <b>MD Rafim Hossen</b> (@rafimhossen)\n"
        "🌐 ওয়েবসাইট: <a href='" + db["site_url"] + "'>আমাদের ওয়েবসাইট ভিজিট করুন</a>\n\n"
        "নিচের বাটনগুলো থেকে সহজেই সার্ভিস অর্ডার করতে পারেন, অফার দেখতে পারেন অথবা সরাসরি কথা বলতে পারেন। 😊"
    )
    bot.send_message(user_id, text, reply_markup=main_menu_keyboard(user_id), disable_web_page_preview=True)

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
    lines.append("🛒 অফার নিতে নিচের <b>«সার্ভিস ও অর্ডার করুন»</b> বাটনে চাপ দিন!")
    bot.send_message(message.from_user.id, "\n".join(lines))

@bot.message_handler(func=lambda m: m.text == "🌐 আমাদের সাইট")
def on_btn_site(message):
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🌐 ওয়েবসাইট ওপেন করুন", url=db["site_url"]))
    bot.send_message(
        message.from_user.id,
        f"🌐 <b>আমাদের অফিশিয়াল ওয়েবসাইট:</b>\n{db['site_url']}\n\n"
        "সাইট থেকেও সার্ভিস ও তথ্য দেখতে পারবেন, অথবা সরাসরি বট থেকেই অর্ডার করতে পারেন! 🚀",
        reply_markup=kb,
    )

@bot.message_handler(func=lambda m: m.text == "💳 নগদ পেমেন্ট নম্বর")
def on_btn_payment(message):
    bot.send_message(
        message.from_user.id,
        f"💳 <b>পেমেন্ট ও চার্জ তথ্য</b> 💳\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🟠 <b>Nagad Personal (Only):</b> <code>{db['nagad_number']}</code>\n"
        f"🏙️ <b>ঢাকার ভিতরে চার্জ:</b> ৳{db['inside_charge']}\n"
        f"🇧🇩 <b>ঢাকার বাহিরে চার্জ:</b> ৳{db['outside_charge']}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Send Money করার পর TrxID সংরক্ষণ করুন। ধন্যবাদ! 🙏",
    )

@bot.message_handler(func=lambda m: m.text == "👨‍💻 ডেভেলপার তথ্য")
def on_btn_info(message):
    bot.send_message(
        message.from_user.id,
        f"👨‍💻 <b>ডেভেলপার ও সাপোর্ট তথ্য</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>নাম:</b> MD Rafim Hossen\n"
        f"📍 <b>ঠিকানা:</b> কসবা, ব্রাহ্মণবাড়িয়া, বাংলাদেশ\n"
        f"✈️ <b>টেলিগ্রাম:</b> @rafimhossen\n"
        f"🌐 <b>ওয়েবসাইট:</b> {db['site_url']}\n"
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
        f"⚙️ <b>Rafim Ultimate Guard — Admin Panel</b> ⚙️\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🌐 বর্তমান সাইট: <code>{db['site_url']}</code>\n"
        f"🟠 বর্তমান নগদ: <code>{db['nagad_number']}</code>\n"
        f"🏙️ ঢাকা ভিতরে: ৳{db['inside_charge']} | 🇧🇩 বাহিরে: ৳{db['outside_charge']}\n"
        f"🎁 মোট অফার: {len(db['offers'])}টি\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"নিচের বাটন থেকে যেকোনো কিছু পরিবর্তন করুন:",
        reply_markup=admin_panel_keyboard(),
    )

# ================= ORDER & CHAT STARTERS =================
def start_order(user_id):
    user_states[user_id] = {"mode": "order", "step": "service"}
    bot.send_message(
        user_id,
        "🛒 <b>নতুন সার্ভিস অর্ডার শুরু হয়েছে!</b>\n\n"
        "<b>১. কোন সার্ভিসটি নিতে চান তা নিচের বাটন থেকে সিলেক্ট করুন:</b> 👇",
        reply_markup=services_inline_keyboard(),
    )

def start_chat(user_id):
    user_states[user_id] = {"mode": "chat"}
    bot.send_message(
        user_id,
        "💬 <b>লাইভ চ্যাট চালু হয়েছে!</b> 😊\n\n"
        "আপনি এখন যা লিখবেন তা সরাসরি <b>MD Rafim Hossen</b>-এর কাছে পৌঁছে যাবে এবং তিনি এখান থেকেই আপনাকে রিপ্লাই দেবেন।\n"
        "<i>(অর্ডার করতে চাইলে «🛒 সার্ভিস ও অর্ডার করুন» বাটনে চাপ দিন।)</i>",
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
        "step": "zone",
        "service_name": srv["name"],
        "service_price": int(srv["price"]),
    }

    bot.edit_message_text(
        chat_id=user_id,
        message_id=call.message.message_id,
        text=f"✅ সিলেক্টেড সার্ভিস: <b>{srv['name']}</b> (৳{srv['price']})\n\n"
             f"<b>২. এবার আপনার ডেলিভারি/সাপোর্ট এরিয়া সিলেক্ট করুন:</b> 📍",
        reply_markup=delivery_inline_keyboard(),
    )
    bot.answer_callback_query(call.id, "সার্ভিস সিলেক্ট হয়েছে!")

@bot.callback_query_handler(func=lambda call: call.data.startswith("zone_"))
def cb_zone_selected(call):
    user_id = call.from_user.id
    state = user_states.get(user_id)
    if not state or state.get("mode") != "order":
        bot.answer_callback_query(call.id, "আবার অর্ডার শুরু করুন!")
        return

    zone = call.data.replace("zone_", "", 1)
    if zone == "inside":
        zone_label = f"ঢাকার ভিতরে (৳{db['inside_charge']})"
        charge = int(db["inside_charge"])
    else:
        zone_label = f"ঢাকার বাহিরে (৳{db['outside_charge']})"
        charge = int(db["outside_charge"])

    total = int(state["service_price"]) + charge
    state.update({
        "step": "name",
        "zone_label": zone_label,
        "charge": charge,
        "total": total,
    })

    bot.edit_message_text(
        chat_id=user_id,
        message_id=call.message.message_id,
        text=f"📍 এরিয়া: <b>{zone_label}</b>\n"
             f"💵 মোট বিল: <b>৳{total}</b>\n\n"
             f"<b>৩. অনুগ্রহ করে আপনার পূর্ণ নাম লিখুন:</b> ✍️",
    )
    bot.answer_callback_query(call.id, "এরিয়া সিলেক্ট হয়েছে!")

# ================= ADMIN CALLBACKS =================
@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_"))
def cb_admin_panel(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "শুধুমাত্র অ্যাডমিনের জন্য!")
        return

    action = call.data.replace("adm_", "", 1)

    if action == "edit_price":
        srv_lines = "\n".join([f"• <code>{k}</code> — {v['name']}: <b>৳{v['price']}</b>" for k, v in db["services"].items()])
        admin_states[ADMIN_ID] = "set_price"
        bot.send_message(
            ADMIN_ID,
            f"💰 <b>সার্ভিসের দাম পরিবর্তন করুন</b>\n\nবর্তমান সার্ভিসসমূহ:\n{srv_lines}\n\n"
            f"নতুন দাম দিতে লিখুন: <code>সার্ভিস_কোড নতুন_দাম</code>\nযেমন: <code>bot 400</code>",
        )

    elif action == "add_srv":
        admin_states[ADMIN_ID] = "add_service"
        bot.send_message(
            ADMIN_ID,
            "➕ <b>নতুন সার্ভিস যোগ করুন</b>\n\n"
            "নিচের ফরম্যাটে লিখুন:\n<code>কোড|দাম|সার্ভিসের নাম</code>\n"
            "যেমন: <code>vote|250|🗳️ ভোট মেকার বট</code>",
        )

    elif action == "add_offer":
        admin_states[ADMIN_ID] = "add_offer"
        bot.send_message(
            ADMIN_ID,
            "🎁 <b>নতুন অফার যোগ করুন</b>\n\n"
            "নিচের ফরম্যাটে লিখুন:\n<code>অফারের শিরোনাম | অফারের বিস্তারিত</code>\n"
            "যেমন: <code>🔥 ফ্ল্যাশ অফার | আজ সব বটে ১০% ছাড়!</code>",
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
            f"নতুন লিংকটি পেস্ট করুন (যেমন: <code>https://example.com</code>):",
        )

    elif action == "set_pay":
        admin_states[ADMIN_ID] = "set_pay"
        bot.send_message(
            ADMIN_ID,
            f"💳 <b>নগদ নম্বর ও ডেলিভারি চার্জ আপডেট করুন</b>\n\n"
            f"ফরম্যাট: <code>নগদ_নম্বর ঢাকা_ভিতরে ঢাকা_বাহিরে</code>\n"
            f"যেমন: <code>01726836941 60 120</code>",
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
            f"আপনার অর্ডারটি কনফার্ম করা হয়েছে এবং কাজ শুরু হচ্ছে। ধন্যবাদ! 😊",
        )
        bot.answer_callback_query(call.id, "কনফার্ম মেসেজ পাঠানো হয়েছে!")

    elif action == "deliver":
        bot.send_message(
            target_user_id,
            f"📦 <b>অর্ডার সম্পন্ন হয়েছে!</b> ✨\n\n"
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
    # সাম্প্রতিক পরিচিত ইউজারদের কাছে পাঠাবে
    known_users = set(user_states.keys())
    sent = 0
    for uid in known_users:
        if uid != ADMIN_ID:
            try:
                bot.send_message(uid, f"📢 <b>নতুন ঘোষণা:</b>\n\n{parts[1]}")
                sent += 1
            except Exception:
                pass
    bot.reply_to(message, f"📢 {sent} জন একটিভ ইউজারের কাছে মেসেজ পাঠানো হয়েছে।")

# ================= TEXT & FLOW HANDLER =================
@bot.message_handler(func=lambda m: True)
def handle_text(message):
    user_id = message.from_user.id
    text = (message.text or "").strip()

    # ১. অ্যাডমিন কোনো ইনপুট স্টেটে থাকলে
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
            if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
                db["nagad_number"] = parts[0]
                db["inside_charge"] = int(parts[1])
                db["outside_charge"] = int(parts[2])
                save_data(db)
                bot.send_message(
                    ADMIN_ID,
                    f"💳 পেমেন্ট ও চার্জ আপডেট হয়েছে!\n"
                    f"🟠 নগদ: <code>{parts[0]}</code>\n"
                    f"🏙️ ঢাকা ভিতরে: ৳{parts[1]} | 🇧🇩 বাহিরে: ৳{parts[2]}",
                )
            else:
                bot.send_message(ADMIN_ID, "❌ ফরম্যাট দিন: <code>নগদ_নম্বর ঢাকা_ভিতরে ঢাকা_বাহিরে</code>")
            return

    # ২. ইউজার অর্ডার ফ্লোতে থাকলে
    state = user_states.get(user_id)
    if state and state.get("mode") == "order":
        step = state.get("step")

        if step == "service":
            bot.send_message(user_id, "👆 অনুগ্রহ করে উপরের বাটন থেকে একটি সার্ভিস সিলেক্ট করুন। 😊", reply_markup=services_inline_keyboard())
            return

        elif step == "zone":
            bot.send_message(user_id, "👆 অনুগ্রহ করে উপরের বাটন থেকে ডেলিভারি এরিয়া সিলেক্ট করুন। 📍", reply_markup=delivery_inline_keyboard())
            return

        elif step == "name":
            if len(text) < 2:
                bot.send_message(user_id, "✍️ অনুগ্রহ করে আপনার সঠিক পূর্ণ নাম লিখুন।")
                return
            state["name"] = text
            state["step"] = "phone"
            bot.send_message(user_id, "📞 <b>৪. এবার আপনার ১১ সংখ্যার মোবাইল নম্বর লিখুন:</b>\n<i>(যেমন: 017XXXXXXXX)</i>")
            return

        elif step == "phone":
            digits_only = "".join(ch for ch in text if ch.isdigit())
            if len(digits_only) != 11:
                bot.send_message(user_id, "⚠️ অনুগ্রহ করে সঠিক ১১ সংখ্যার মোবাইল নম্বর লিখুন (যেমন: 01712345678)।")
                return
            state["phone"] = digits_only
            state["step"] = "address"
            bot.send_message(user_id, "🏠 <b>৫. আপনার সম্পূর্ণ ঠিকানা বা প্রজেক্টের বিস্তারিত লিখুন:</b> ✍️")
            return

        elif step == "address":
            if len(text) < 3:
                bot.send_message(user_id, "✍️ অনুগ্রহ করে বিস্তারিত ঠিকানা বা তথ্য লিখুন।")
                return
            state["address"] = text
            state["step"] = "trx"
            bot.send_message(
                user_id,
                f"💳 <b>৬. নগদ পেমেন্ট সম্পন্ন করুন</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"🟠 <b>Nagad Personal (Only):</b> <code>{db['nagad_number']}</code>\n"
                f"💵 <b>সর্বমোট বিল:</b> <b>৳{state['total']}</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"টাকা পাঠানোর পর <b>TrxID</b> অথবা <b>যে নম্বর থেকে টাকা পাঠিয়েছেন</b> তা লিখে পাঠান: ✍️",
            )
            return

        elif step == "trx":
            state["trx"] = text
            order_code = f"RFM{random.randint(100000, 999999)}"
            username = f"@{message.from_user.username}" if message.from_user.username else "নেই"

            admin_alert = (
                f"🔥 <b>নতুন অর্ডার এসেছে!</b> 🔥\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"🆔 <b>Order ID:</b> <code>{order_code}</code>\n"
                f"👤 <b>নাম:</b> {state['name']}\n"
                f"📞 <b>ফোন:</b> <code>{state['phone']}</code>\n"
                f"✈️ <b>Telegram:</b> {username} (ID: <code>{user_id}</code>)\n"
                f"📍 <b>এরিয়া:</b> {state['zone_label']}\n"
                f"🏠 <b>ঠিকানা/বিবরণ:</b> {state['address']}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"🛠 <b>সার্ভিস:</b> {state['service_name']}\n"
                f"💵 <b>মোট বিল:</b> <b>৳{state['total']}</b>\n"
                f"🟠 <b>Nagad TrxID/Info:</b> <code>{state['trx']}</code>\n"
                f"━━━━━━━━━━━━━━━━━━━━"
            )

            try:
                bot.send_message(
                    ADMIN_ID,
                    admin_alert,
                    reply_markup=admin_order_actions(user_id, order_code),
                )
            except Exception as e:
                print("Admin notify error:", e)

            bot.send_message(
                user_id,
                f"🎉 <b>অসংখ্য ধন্যবাদ! আপনার অর্ডারটি সফলভাবে রিসিভ করা হয়েছে!</b> ✅\n\n"
                f"🆔 <b>Order ID:</b> <code>{order_code}</code>\n"
                f"🛠 <b>সার্ভিস:</b> {state['service_name']}\n"
                f"📍 <b>এরিয়া:</b> {state['zone_label']}\n"
                f"💵 <b>মোট বিল:</b> <b>৳{state['total']}</b>\n\n"
                f"অ্যাডমিন শীঘ্রই আপনার পেমেন্ট ও অর্ডার যাচাই করে আপডেট জানাবেন। কিছু বলার থাকলে এখানেই মেসেজ লিখুন! 😊",
                reply_markup=main_menu_keyboard(user_id),
            )
            user_states[user_id] = {"mode": "chat"}
            return

    # ৩. সাধারণ মেসেজ বা লাইভ চ্যাট (অ্যাডমিনের কাছে ফরওয়ার্ড হবে)
    if user_id != ADMIN_ID:
        username = f"@{message.from_user.username}" if message.from_user.username else "নেই"
        full_name = message.from_user.first_name or "ইউজার"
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
    print("Rafim Ultimate Guard Bot is starting...")
    bot.infinity_polling(none_stop=True, skip_pending=True)
