import os
import json
import random
from flask import Flask
from threading import Thread
import telebot
from telebot import types

# ================= CONFIGURATION =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "8963227766:AAG2P_175I75QUIb2ZngQ9RRz5ydYU557fQ")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8298133943"))  # এখানে তোমার নিজের Telegram User ID বসাও
DATA_FILE = "bot_store_data.json"

DEFAULT_DATA = {
    "nagad_number": "01726836941",
    "inside_charge": 60,
    "outside_charge": 120,
    "services": {
        "bot": {"name": "Custom Telegram Bot", "price": 350},
        "web": {"name": "Custom Website / Landing Page", "price": 500},
        "app": {"name": "Android WebView App", "price": 400},
        "host": {"name": "Bot Hosting & 24/7 Setup", "price": 200},
        "edit": {"name": "Logo, Poster & Reel Edit", "price": 150},
    },
}

def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if "services" in loaded and loaded["services"]:
                    return loaded
        except Exception:
            pass
    return json.loads(json.dumps(DEFAULT_DATA))

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

store_data = load_data()
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

user_orders = {}
admin_states = {}

# ================= KEEP-ALIVE SERVER =================
app = Flask(__name__)

@app.route("/")
def home():
    return "Rafim Dev & Bot Hub Order, Chat & Admin Bot is Running!"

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
        types.KeyboardButton("💳 পেমেন্ট নম্বর (নগদ)"),
        types.KeyboardButton("ℹ️ ডেভেলপার তথ্য"),
    )
    if user_id == ADMIN_ID:
        kb.add(types.KeyboardButton("⚙️ Admin Panel"))
    return kb

def services_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, item in store_data["services"].items():
        kb.add(
            types.InlineKeyboardButton(
                text=f"{item['name']} — ৳{item['price']}",
                callback_data=f"srv_{key}",
            )
        )
    return kb

def delivery_keyboard():
    inside = store_data["inside_charge"]
    outside = store_data["outside_charge"]
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton(
            text=f"ঢাকার ভিতরে (Inside Dhaka) — +৳{inside}",
            callback_data="zone_inside",
        ),
        types.InlineKeyboardButton(
            text=f"ঢাকার বাহিরে (Outside Dhaka) — +৳{outside}",
            callback_data="zone_outside",
        ),
    )
    return kb

def admin_panel_keyboard():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("💰 সার্ভিসের দাম কমানো/বাড়ানো", callback_data="adm_editprice"),
        types.InlineKeyboardButton("➕ নতুন সার্ভিস অ্যাড করুন", callback_data="adm_addsrv"),
        types.InlineKeyboardButton("🗑 সার্ভিস ডিলিট করুন", callback_data="adm_delsrv"),
        types.InlineKeyboardButton("🚚 ডেলিভারি চার্জ ও নগদ নম্বর সেট করুন", callback_data="adm_charges"),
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

def open_admin_panel(chat_id):
    if chat_id != ADMIN_ID:
        bot.send_message(chat_id, "⛔ এই প্যানেল শুধুমাত্র অ্যাডমিনের জন্য।")
        return

    srv_lines = "\n".join(
        [f"• <code>{k}</code>: <b>{v['name']}</b> — ৳{v['price']}" for k, v in store_data["services"].items()]
    )
    text = (
        "⚙️ <b>ADMIN PANEL — MD Rafim Hossen</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🟠 Nagad: <code>{store_data['nagad_number']}</code>\n"
        f"📍 ঢাকার ভিতরে: <b>৳{store_data['inside_charge']}</b> | বাহিরে: <b>৳{store_data['outside_charge']}</b>\n\n"
        f"<b>বর্তমান সার্ভিস লিস্ট:</b>\n{srv_lines}\n\n"
        "নিচের বাটন থেকে যেকোনো অপশন সিলেক্ট করুন:"
    )
    bot.send_message(chat_id, text, reply_markup=admin_panel_keyboard())

# ================= START & ADMIN COMMANDS =================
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
    bot.send_message(user_id, welcome_text, reply_markup=main_menu_keyboard(user_id))

    if payload == "order":
        start_order_flow(user_id)
    elif payload == "chat":
        enable_chat_mode(user_id)

@bot.message_handler(commands=["admin"])
def handle_admin_cmd(message):
    open_admin_panel(message.from_user.id)

@bot.message_handler(func=lambda m: m.text == "⚙️ Admin Panel")
def handle_admin_btn(message):
    open_admin_panel(message.from_user.id)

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
        f"🟠 <b>Nagad Personal (Only):</b> <code>{store_data['nagad_number']}</code>\n\n"
        f"🚚 ডেলিভারি/সাপোর্ট চার্জ:\n"
        f"• ঢাকার ভিতরে: <b>৳{store_data['inside_charge']}</b>\n"
        f"• ঢাকার বাহিরে: <b>৳{store_data['outside_charge']}</b>",
    )

@bot.message_handler(func=lambda m: m.text == "ℹ️ ডেভেলপার তথ্য")
def btn_info(message):
    bot.send_message(
        message.from_user.id,
        "👨‍💻 <b>Developer:</b> MD Rafim Hossen\n"
        "📍 <b>Location:</b> কসবা, ব্রাহ্মণবাড়িয়া, বাংলাদেশ\n"
        "✈️ <b>Telegram:</b> @rafimhossen",
    )

# ================= ADMIN PANEL CALLBACKS =================
@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_"))
def cb_admin_panel(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "শুধুমাত্র অ্যাডমিনের জন্য!")
        return

    action = call.data.replace("adm_", "")

    if action == "editprice":
        kb = types.InlineKeyboardMarkup(row_width=1)
        for k, v in store_data["services"].items():
            kb.add(types.InlineKeyboardButton(f"{v['name']} (৳{v['price']})", callback_data=f"setp_{k}"))
        bot.send_message(call.message.chat.id, "<b>কোন সার্ভিসের দাম কমাতে বা বাড়াতে চান?</b>", reply_markup=kb)

    elif action == "addsrv":
        admin_states[ADMIN_ID] = {"step": "add_name"}
        bot.send_message(call.message.chat.id, "<b>নতুন সার্ভিসের নাম লিখুন:</b>")

    elif action == "delsrv":
        kb = types.InlineKeyboardMarkup(row_width=1)
        for k, v in store_data["services"].items():
            kb.add(types.InlineKeyboardButton(f"❌ {v['name']} (৳{v['price']})", callback_data=f"delk_{k}"))
        bot.send_message(call.message.chat.id, "<b>কোন সার্ভিসটি ডিলিট করতে চান?</b>", reply_markup=kb)

    elif action == "charges":
        admin_states[ADMIN_ID] = {"step": "set_inside"}
        bot.send_message(call.message.chat.id, "<b>ঢাকার ভিতরের নতুন চার্জ লিখুন (সংখ্যায়, যেমন 60):</b>")

    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("setp_"))
def cb_choose_price_key(call):
    if call.from_user.id != ADMIN_ID:
        return
    key = call.data.replace("setp_", "")
    if key in store_data["services"]:
        admin_states[ADMIN_ID] = {"step": "new_price", "key": key}
        srv = store_data["services"][key]
        bot.send_message(call.message.chat.id, f"<b>{srv['name']}</b>-এর বর্তমান দাম <b>৳{srv['price']}</b>।\nনতুন দাম কত করতে চান তা লিখুন:")
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("delk_"))
def cb_delete_key(call):
    if call.from_user.id != ADMIN_ID:
        return
    key = call.data.replace("delk_", "")
    if len(store_data["services"]) <= 1:
        bot.send_message(call.message.chat.id, "⚠️ কমপক্ষে ১টি সার্ভিস থাকতে হবে।")
    elif key in store_data["services"]:
        removed = store_data["services"].pop(key)
        save_data(store_data)
        bot.send_message(call.message.chat.id, f"🗑 ডিলিট করা হয়েছে: <b>{removed['name']}</b>")
    bot.answer_callback_query(call.id)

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
    if srv_key not in store_data["services"]:
        return

    srv = store_data["services"][srv_key]
    user_orders[user_id] = {
        "step": "zone",
        "service_name": srv["name"],
        "service_price": int(srv["price"]),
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
        charge = int(store_data["inside_charge"])
        zone_label = f"ঢাকার ভিতরে (৳{charge})"
    else:
        charge = int(store_data["outside_charge"])
        zone_label = f"ঢাকার বাহিরে (৳{charge})"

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

# ================= ADMIN REPLY & ORDER ACTIONS =================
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
        bot.send_message(target_id, f"💬 <b>অ্যাডমিনের মেসেজ (MD Rafim Hossen):</b>\n\n{reply_text}")
        bot.reply_to(message, f"✅ মেসেজ পাঠানো হয়েছে ইউজার <code>{target_id}</code>-এর কাছে।")
    except Exception as e:
        bot.reply_to(message, f"❌ পাঠানো যায়নি: {e}")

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
        bot.send_message(target_user_id, f"✅ <b>আপনার অর্ডার (<code>{order_code}</code>) কনফার্ম করা হয়েছে!</b>\nকাজ শুরু হচ্ছে।")
        bot.answer_callback_query(call.id, "অর্ডার কনফার্ম করা হয়েছে!")
    elif action == "deliver":
        order_code = parts[3]
        bot.send_message(target_user_id, f"📦 <b>আপনার অর্ডার (<code>{order_code}</code>) সম্পন্ন/ডেলিভারি করা হয়েছে!</b>\nধন্যবাদ আমাদের সাথে থাকার জন্য।")
        bot.answer_callback_query(call.id, "ডেলিভারি মেসেজ পাঠানো হয়েছে!")
    elif action == "replyhint":
        bot.send_message(ADMIN_ID, f"✍️ এই ইউজারকে রিপ্লাই দিতে লিখুন:\n<code>/reply {target_user_id} আপনার মেসেজ</code>")
        bot.answer_callback_query(call.id, "রিপ্লাই কমান্ড পাঠানো হয়েছে!")

# ================= CHAT MODE & TEXT INPUTS =================
def enable_chat_mode(user_id):
    bot.send_message(
        user_id,
        "💬 <b>লাইভ চ্যাট চালু হয়েছে!</b>\n"
        "আপনি যা লিখবেন তা সরাসরি অ্যাডমিনের কাছে যাবে এবং অ্যাডমিন এখান থেকেই আপনাকে রিপ্লাই দেবেন।",
    )

@bot.message_handler(func=lambda m: True)
def handle_all_text(message):
    user_id = message.from_user.id
    text = (message.text or "").strip()

    # Admin স্টেট হ্যান্ডলিং (দাম বদলানো, নতুন সার্ভিস যুক্ত করা, চার্জ/নগদ সেট করা)
    if user_id == ADMIN_ID and ADMIN_ID in admin_states:
        st = admin_states[ADMIN_ID]
        step = st.get("step")

        if step == "new_price":
            try:
                val = int(text)
                if val < 0:
                    raise ValueError()
                key = st["key"]
                store_data["services"][key]["price"] = val
                save_data(store_data)
                del admin_states[ADMIN_ID]
                bot.send_message(ADMIN_ID, f"✅ <b>{store_data['services'][key]['name']}</b>-এর নতুন দাম <b>৳{val}</b> সেভ হয়েছে!")
                open_admin_panel(ADMIN_ID)
            except Exception:
                bot.send_message(ADMIN_ID, "❌ সঠিক সংখ্যা লিখুন (যেমন: 450)")
            return

        elif step == "add_name":
            st["temp_name"] = text
            st["step"] = "add_price"
            bot.send_message(ADMIN_ID, "<b>নতুন সার্ভিসের দাম লিখুন (সংখ্যায়):</b>")
            return

        elif step == "add_price":
            try:
                price_val = int(text)
                if price_val <= 0:
                    raise ValueError()
                base_slug = "".join(ch.lower() for ch in st["temp_name"] if ch.isalnum())[:8] or "srv"
                new_key = f"{base_slug}_{random.randint(10, 99)}"
                store_data["services"][new_key] = {"name": st["temp_name"], "price": price_val}
                save_data(store_data)
                del admin_states[ADMIN_ID]
                bot.send_message(ADMIN_ID, f"✅ নতুন সার্ভিস যুক্ত হয়েছে: <b>{st['temp_name']}</b> — <b>৳{price_val}</b>")
                open_admin_panel(ADMIN_ID)
            except Exception:
                bot.send_message(ADMIN_ID, "❌ সঠিক দাম লিখুন (যেমন: 300)")
            return

        elif step == "set_inside":
            try:
                st["inside"] = int(text)
                st["step"] = "set_outside"
                bot.send_message(ADMIN_ID, "<b>ঢাকার বাহিরের নতুন চার্জ লিখুন (যেমন 120):</b>")
            except Exception:
                bot.send_message(ADMIN_ID, "❌ সঠিক সংখ্যা লিখুন।")
            return

        elif step == "set_outside":
            try:
                st["outside"] = int(text)
                st["step"] = "set_nagad"
                bot.send_message(ADMIN_ID, "<b>নগদ নম্বর লিখুন (যেমন 01726836941):</b>")
            except Exception:
                bot.send_message(ADMIN_ID, "❌ সঠিক সংখ্যা লিখুন।")
            return

        elif step == "set_nagad":
            store_data["inside_charge"] = st["inside"]
            store_data["outside_charge"] = st["outside"]
            store_data["nagad_number"] = text
            save_data(store_data)
            del admin_states[ADMIN_ID]
            bot.send_message(ADMIN_ID, "✅ ডেলিভারি চার্জ ও নগদ নম্বর আপডেট হয়েছে!")
            open_admin_panel(ADMIN_ID)
            return

    # ইউজার অর্ডার ফ্লো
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
                f"🟠 Nagad Number: <code>{store_data['nagad_number']}</code>\n"
                f"💵 মোট বিল: <b>৳{state['total']}</b>\n\n"
                f"টাকা পাঠানোর পর <b>TrxID বা সেন্ডার নম্বর</b> লিখুন:",
            )
            return

        elif step == "trx":
            state["trx"] = text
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
                reply_markup=main_menu_keyboard(user_id),
            )
            del user_orders[user_id]
            return

    # সাধারণ ইউজার থেকে অ্যাডমিনের কাছে লাইভ চ্যাট মেসেজ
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
