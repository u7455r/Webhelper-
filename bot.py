import os
from flask import Flask
from threading import Thread
import telebot
from telebot import types

# ================= CONFIGURATION =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "8963227766:AAG2P_175I75QUIb2ZngQ9RRz5ydYU557fQ")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8298133943"))  # এখানে তোমার নিজের Telegram User ID বসাও
NAGAD_NUMBER = "01726836941"
INSIDE_DHAKA_CHARGE = 60
OUTSIDE_DHAKA_CHARGE = 120

SERVICES = {
    "bot": {"name": "Custom Telegram Bot", "price": 350},
    "web": {"name": "Custom Website / Landing Page", "price": 500},
    "app": {"name": "Android WebView App", "price": 400},
    "host": {"name": "Bot Hosting & 24/7 Setup", "price": 200},
    "edit": {"name": "Logo, Poster & Reel Edit", "price": 150},
}

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ইউজারদের সাময়িক অর্ডার ও চ্যাট স্টেট
user_orders = {}
chat_active_users = set()

# ================= KEEP-ALIVE SERVER =================
app = Flask(__name__)

@app.route("/")
def home():
    return "Rafim Dev & Bot Hub Order & Chat Bot is Running!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

# ================= KEYBOARDS =================
def main_menu_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("🛒 সার্ভিস ও অর্ডার করুন"),
        types.KeyboardButton("💬 অ্যাডমিনের সাথে কথা বলুন"),
    )
    kb.add(
        types.KeyboardButton("💳 পেমেন্ট নম্বর (নগদ)"),
        types.KeyboardButton("ℹ️ ডেভেলপার তথ্য"),
    )
    return kb

def services_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, item in SERVICES.items():
        kb.add(
            types.InlineKeyboardButton(
                text=f"{item['name']} — ৳{item['price']}",
                callback_data=f"srv_{key}",
            )
        )
    return kb

def delivery_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton(
            text=f"ঢাকার ভিতরে (Inside Dhaka) — +৳{INSIDE_DHAKA_CHARGE}",
            callback_data="zone_inside",
        ),
        types.InlineKeyboardButton(
            text=f"ঢাকার বাহিরে (Outside Dhaka) — +৳{OUTSIDE_DHAKA_CHARGE}",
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

# ================= START & MENU =================
@bot.message_handler(commands=["start"])
def handle_start(message):
    user_id = message.from_user.id
    args = message.text.split()
    payload = args[1] if len(args) > 1 else ""

    welcome_text = (
        "<b>স্বাগতম Rafim Dev & Bot Hub-এ!</b>\n"
        "পরিচালনায়: <b>MD Rafim Hossen</b> (@rafimhossen)\n\n"
        "নিচের বাটন থেকে সার্ভিস সিলেক্ট করে অর্ডার করতে পারেন অথবা সরাসরি কথা বলতে পারেন।"
    )
    bot.send_message(user_id, welcome_text, reply_markup=main_menu_keyboard())

    if payload == "order":
        start_order_flow(user_id)
    elif payload == "chat":
        enable_chat_mode(user_id)

@bot.message_handler(func=lambda m: m.text == "🛒 সার্ভিস ও অর্ডার করুন")
def btn_order(message):
    start_order_flow(message.from_user.id)

@bot.message_handler(func=lambda m: m.text == "💬 অ্যাডমিনের সাথে কথা বলুন")
def btn_chat(message):
    enable_chat_mode(message.from_user.id)

@bot.message_handler(func=lambda m: m.text == "💳 পেমেন্ট নম্বর (নগদ)")
def btn_payment(message):
    bot.send_message(
        message.from_user.id,
        f"🟠 <b>Nagad Personal (Only):</b> <code>{NAGAD_NUMBER}</code>\n\n"
        f"🚚 ডেলিভারি/সাপোর্ট চার্জ:\n"
        f"• ঢাকার ভিতরে: <b>৳{INSIDE_DHAKA_CHARGE}</b>\n"
        f"• ঢাকার বাহিরে: <b>৳{OUTSIDE_DHAKA_CHARGE}</b>",
    )

@bot.message_handler(func=lambda m: m.text == "ℹ️ ডেভেলপার তথ্য")
def btn_info(message):
    bot.send_message(
        message.from_user.id,
        "👨‍💻 <b>Developer:</b> MD Rafim Hossen\n"
        "📍 <b>Location:</b> কসবা, ব্রাহ্মণবাড়িয়া, বাংলাদেশ\n"
        "✈️ <b>Telegram:</b> @rafimhossen",
    )

# ================= ORDER FLOW =================
def start_order_flow(user_id):
    user_orders[user_id] = {"step": "service"}
    bot.send_message(
        user_id,
        "<b>১. কোন সার্ভিসটি অর্ডার করতে চান তা সিলেক্ট করুন:</b>",
        reply_markup=services_keyboard(),
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("srv_"))
def cb_select_service(call):
    user_id = call.from_user.id
    srv_key = call.data.replace("srv_", "")
    if srv_key not in SERVICES:
        return

    srv = SERVICES[srv_key]
    user_orders[user_id] = {
        "step": "zone",
        "service_name": srv["name"],
        "service_price": srv["price"],
    }
    bot.edit_message_text(
        chat_id=user_id,
        message_id=call.message.message_id,
        text=f"✅ সিলেক্টেড সার্ভিস: <b>{srv['name']}</b> (৳{srv['price']})\n\n"
             f"<b>২. এবার ডেলিভারি/সাপোর্ট এরিয়া সিলেক্ট করুন:</b>",
        reply_markup=delivery_keyboard(),
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("zone_"))
def cb_select_zone(call):
    user_id = call.from_user.id
    if user_id not in user_orders:
        return

    zone = call.data.replace("zone_", "")
    if zone == "inside":
        zone_label = f"ঢাকার ভিতরে (৳{INSIDE_DHAKA_CHARGE})"
        charge = INSIDE_DHAKA_CHARGE
    else:
        zone_label = f"ঢাকার বাহিরে (৳{OUTSIDE_DHAKA_CHARGE})"
        charge = OUTSIDE_DHAKA_CHARGE

    total = user_orders[user_id]["service_price"] + charge
    user_orders[user_id].update({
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
             f"<b>৩. আপনার পূর্ণ নাম লিখুন:</b>",
    )

# ================= ADMIN REPLY COMMAND =================
@bot.message_handler(commands=["reply"])
def admin_reply_command(message):
    if message.from_user.id != ADMIN_ID:
        return

    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        bot.reply_to(message, "ব্যবহার: <code>/reply User_ID আপনার মেসেজ</code>")
        return

    try:
        target_id = int(parts[1])
        reply_text = parts[2]
        bot.send_message(
            target_id,
            f"💬 <b>অ্যাডমিনের মেসেজ (MD Rafim Hossen):</b>\n\n{reply_text}",
        )
        bot.reply_to(message, f"✅ মেসেজ পাঠানো হয়েছে ইউজার <code>{target_id}</code>-এর কাছে।")
    except Exception as e:
        bot.reply_to(message, f"❌ পাঠানো যায়নি: {e}")

# ================= ADMIN ORDER ACTION CALLBACKS =================
@bot.callback_query_handler(func=lambda call: call.data.startswith("act_"))
def cb_admin_actions(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "শুধুমাত্র অ্যাডমিনের জন্য!")
        return

    parts = call.data.split("_")
    action = parts[1]
    target_user_id = int(parts[2])

    if action == "confirm":
        order_code = parts[3]
        bot.send_message(
            target_user_id,
            f"✅ <b>আপনার অর্ডার (<code>{order_code}</code>) কনফার্ম করা হয়েছে!</b>\nকাজ শুরু হচ্ছে।",
        )
        bot.answer_callback_query(call.id, "অর্ডার কনফার্ম করা হয়েছে!")
    elif action == "deliver":
        order_code = parts[3]
        bot.send_message(
            target_user_id,
            f"📦 <b>আপনার অর্ডার (<code>{order_code}</code>) সম্পন্ন/ডেলিভারি করা হয়েছে!</b>\nধন্যবাদ আমাদের সাথে থাকার জন্য।",
        )
        bot.answer_callback_query(call.id, "ডেলিভারি মেসেজ পাঠানো হয়েছে!")
    elif action == "replyhint":
        bot.send_message(
            ADMIN_ID,
            f"✍️ এই ইউজারকে রিপ্লাই দিতে লিখুন:\n<code>/reply {target_user_id} আপনার মেসেজ</code>",
        )
        bot.answer_callback_query(call.id, "রিপ্লাই কমান্ড পাঠানো হয়েছে!")

# ================= CHAT MODE & TEXT INPUTS =================
def enable_chat_mode(user_id):
    chat_active_users.add(user_id)
    bot.send_message(
        user_id,
        "💬 <b>লাইভ চ্যাট চালু হয়েছে!</b>\n"
        "আপনি যা লিখবেন তা সরাসরি অ্যাডমিনের কাছে যাবে এবং অ্যাডমিন এখান থেকেই আপনাকে রিপ্লাই দেবেন।",
    )

@bot.message_handler(func=lambda m: True)
def handle_all_text(message):
    user_id = message.from_user.id
    text = (message.text or "").strip()

    # অর্ডার ফর্মের ধাপগুলো হ্যান্ডেল করা
    if user_id in user_orders:
        state = user_orders[user_id]
        step = state.get("step")

        if step == "name":
            state["name"] = text
            state["step"] = "phone"
            bot.send_message(user_id, "<b>৪. আপনার ১১ সংখ্যার মোবাইল নম্বর লিখুন:</b>")
            return

        elif step == "phone":
            state["phone"] = text
            state["step"] = "address"
            bot.send_message(user_id, "<b>৫. আপনার ঠিকানা বা প্রজেক্টের বিস্তারিত লিখুন:</b>")
            return

        elif step == "address":
            state["address"] = text
            state["step"] = "trx"
            bot.send_message(
                user_id,
                f"<b>৬. নগদ পেমেন্ট সম্পন্ন করুন:</b>\n"
                f"🟠 Nagad Number: <code>{NAGAD_NUMBER}</code>\n"
                f"💵 মোট বিল: <b>৳{state['total']}</b>\n\n"
                f"টাকা পাঠানোর পর <b>TrxID বা সেন্ডার নম্বর</b> লিখুন:",
            )
            return

        elif step == "trx":
            state["trx"] = text
            import random
            order_code = f"RFM{random.randint(100000, 999999)}"
            username = f"@{message.from_user.username}" if message.from_user.username else "নেই"

            admin_msg = (
                f"🔥 <b>নতুন অর্ডার এসেছে!</b>\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"🆔 Order: <code>{order_code}</code>\n"
                f"👤 নাম: <b>{state['name']}</b>\n"
                f"📞 ফোন: <code>{state['phone']}</code>\n"
                f"✈️ Telegram: {username} (ID: <code>{user_id}</code>)\n"
                f"📍 এরিয়া: <b>{state['zone_label']}</b>\n"
                f"📝 ঠিকানা/বিবরণ: {state['address']}\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"🛠 সার্ভিস: <b>{state['service_name']}</b>\n"
                f"💵 মোট বিল: <b>৳{state['total']}</b>\n"
                f"🟠 Nagad TrxID: <code>{state['trx']}</code>"
            )

            bot.send_message(
                ADMIN_ID,
                admin_msg,
                reply_markup=admin_order_actions(user_id, order_code),
            )

            bot.send_message(
                user_id,
                f"✅ <b>আপনার অর্ডারটি রিসিভ করা হয়েছে!</b>\n"
                f"Order ID: <code>{order_code}</code>\n"
                f"মোট বিল: <b>৳{state['total']}</b>\n\n"
                f"কিছু জানতে চাইলে এখানেই মেসেজ লিখুন, অ্যাডমিন রিপ্লাই দেবেন।",
                reply_markup=main_menu_keyboard(),
            )
            del user_orders[user_id]
            return

    # ইউজার থেকে অ্যাডমিনের কাছে সরাসরি মেসেজ পাঠানো
    if user_id != ADMIN_ID:
        username = f"@{message.from_user.username}" if message.from_user.username else "নেই"
        bot.send_message(
            ADMIN_ID,
            f"📩 <b>নতুন ইউজার মেসেজ:</b>\n"
            f"👤 নাম: {message.from_user.first_name} ({username})\n"
            f"🆔 User ID: <code>{user_id}</code>\n"
            f"💬 মেসেজ: {text}\n\n"
            f"রিপ্লাই দিতে লিখুন:\n<code>/reply {user_id} আপনার উত্তর</code>",
        )
        bot.send_message(user_id, "✅ আপনার মেসেজটি অ্যাডমিনের কাছে পাঠানো হয়েছে।")

if __name__ == "__main__":
    Thread(target=run_web, daemon=True).start()
    print("Bot is running...")
    bot.infinity_polling(none_stop=True)
