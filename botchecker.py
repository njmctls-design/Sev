import telebot
from telebot import types
import subprocess
import os
import json
import sys
import signal

# ================= CONFIGURATION =================
BOT_TOKEN = "9149800622:AAG1gkt3cAX0KtpWmE_8qBsaqSrB6rpZLvA"
OWNER_ID = 6230675361  # Palitan ng iyong Telegram User ID
REFERRALS_NEEDED = 3  # Ilang invites bago makakuha ng 1 Free Host Slot
HOST_DIR = "hosted_bots"
DB_FILE = "hoster_db.json"
# =================================================

bot = telebot.TeleBot(BOT_TOKEN)
os.makedirs(HOST_DIR, exist_ok=True)

# Dictionary para i-track ang running processes: { "user_id": subprocess.Popen }
running_processes = {}

# ================= DATABASE FUNCTIONS =================
def load_db():
    if not os.path.exists(DB_FILE):
        return {"users": {}}
    with open(DB_FILE, "r") as f:
        return json.load(f)

def save_db(data):
    with open(DB_FILE, "w") as f:
        json.dump(data, f, indent=4)

def get_user(user_id):
    db = load_db()
    uid = str(user_id)
    if uid not in db["users"]:
        db["users"][uid] = {
            "referrals": 0,
            "slots": 1 if int(user_id) == OWNER_ID else 0,
            "invited_by": None,
            "bot_file": None,
            "status": "stopped"
        }
        save_db(db)
    return db["users"][uid]

def update_user(user_id, key, value):
    db = load_db()
    uid = str(user_id)
    if uid in db["users"]:
        db["users"][uid][key] = value
        save_db(db)

# ================= KEYBOARDS =================
def main_menu(user_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("📤 Upload Bot (.py)"),
        types.KeyboardButton("⚙️ Manage My Bot"),
        types.KeyboardButton("🔗 Refer & Get Free Host"),
        types.KeyboardButton("👤 My Account")
    )
    if user_id == OWNER_ID:
        markup.add(types.KeyboardButton("👑 Owner Panel"))
    return markup

def manage_bot_inline(status):
    markup = types.InlineKeyboardMarkup(row_width=2)
    if status == "running":
        markup.add(
            types.InlineKeyboardButton("🛑 Stop Bot", callback_data="bot_stop"),
            types.InlineKeyboardButton("🔄 Restart Bot", callback_data="bot_restart")
        )
    else:
        markup.add(
            types.InlineKeyboardButton("▶️ Start Bot", callback_data="bot_start")
        )
    markup.add(
        types.InlineKeyboardButton("📜 View Logs", callback_data="bot_logs"),
        types.InlineKeyboardButton("🗑 Delete Bot", callback_data="bot_delete")
    )
    return markup

# ================= PROCESS MANAGER =================
def start_user_bot(user_id):
    uid = str(user_id)
    user = get_user(uid)
    file_path = user.get("bot_file")
    
    if not file_path or not os.path.exists(file_path):
        return False, "❌ Walang naka-upload na bot file."

    # Patayin muna kung may tumatakbo na dati
    stop_user_bot(user_id)

    log_path = os.path.join(HOST_DIR, f"{uid}.log")
    log_file = open(log_path, "w")

    try:
        proc = subprocess.Popen(
            [sys.executable, file_path],
            stdout=log_file,
            stderr=subprocess.STDOUT,
            preexec_fn=os.setsid if os.name != 'nt' else None
        )
        running_processes[uid] = proc
        update_user(uid, "status", "running")
        return True, "✅ Matagumpay na na-start ang iyong bot!"
    except Exception as e:
        return False, f"❌ Error sa pag-start: {str(e)}"

def stop_user_bot(user_id):
    uid = str(user_id)
    if uid in running_processes:
        proc = running_processes[uid]
        try:
            if os.name != 'nt':
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            else:
                proc.terminate()
        except Exception:
            pass
        del running_processes[uid]
    update_user(uid, "status", "stopped")
    return True, "🛑 Itinigil na ang iyong bot."

# ================= START & REFERRAL HANDLER =================
@bot.message_handler(commands=['start'])
def handle_start(message):
    user_id = message.from_user.id
    uid = str(user_id)
    db = load_db()
    
    is_new = uid not in db["users"]
    user = get_user(user_id)

    # Check referral parameter (/start 123456789)
    args = message.text.split()
    if is_new and len(args) > 1:
        referrer_id = args[1]
        if referrer_id.isdigit() and referrer_id != uid and referrer_id in db["users"]:
            update_user(uid, "invited_by", referrer_id)
            
            # Dagdagan ang referral count ng nag-invite
            ref_user = db["users"][referrer_id]
            new_ref_count = ref_user["referrals"] + 1
            update_user(referrer_id, "referrals", new_ref_count)
            
            # Check kung naabot na ang required invites para sa 1 free slot
            if new_ref_count % REFERRALS_NEEDED == 0:
                new_slots = ref_user["slots"] + 1
                update_user(referrer_id, "slots", new_slots)
                try:
                    bot.send_message(
                        int(referrer_id),
                        f"🎉 **CONGRATULATIONS!**\nNaabot mo ang {REFERRALS_NEEDED} invites at nakakuha ka ng **+1 Free Host Slot**!"
                    )
                except Exception:
                    pass
            else:
                remaining = REFERRALS_NEEDED - (new_ref_count % REFERRALS_NEEDED)
                try:
                    bot.send_message(
                        int(referrer_id),
                        f"➕ May bagong sumali gamit ang link mo! Kailangan na lang ng **{remaining}** invite(s) para sa free host slot."
                    )
                except Exception:
                    pass

    welcome_text = (
        f"👋 **Welcome sa Python Telegram Bot Hoster!**\n\n"
        f"I-host ang iyong `.py` Telegram bot nang libre 24/7.\n"
        f"• Mag-invite ng **{REFERRALS_NEEDED} users** para makakuha ng **1 Free Host Slot**.\n"
        f"• I-upload ang iyong Python script at i-manage gamit ang buttons sa ibaba."
    )
    bot.send_message(message.chat.id, welcome_text, parse_mode="Markdown", reply_markup=main_menu(user_id))

# ================= MENU BUTTONS HANDLER =================
@bot.message_handler(func=lambda m: m.text == "🔗 Refer & Get Free Host")
def refer_menu(message):
    user_id = message.from_user.id
    user = get_user(user_id)
    bot_username = bot.get_me().username
    ref_link = f"https://t.me/{bot_username}?start={user_id}"
    
    progress = user["referrals"] % REFERRALS_NEEDED
    text = (
        f"🎁 **LIBRENG BOT HOSTING VIA REFERRAL**\n\n"
        f"I-share ang iyong referral link sa ibaba. Sa bawat **{REFERRALS_NEEDED} invites**, makakakuha ka ng **+1 Host Slot**!\n\n"
        f"🔗 **Iyong Link:**\n`{ref_link}`\n\n"
        f"📊 **Total Invites:** {user['referrals']}\n"
        f"⏳ **Progress sa susunod na slot:** {progress}/{REFERRALS_NEEDED}\n"
        f"🖥 **Available Host Slots:** {user['slots']}"
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown")

@bot.message_handler(func=lambda m: m.text == "👤 My Account")
def account_menu(message):
    user_id = message.from_user.id
    user = get_user(user_id)
    bot_status = "🟢 Running" if str(user_id) in running_processes else "🔴 Stopped"
    file_name = os.path.basename(user["bot_file"]) if user["bot_file"] else "Wala pa"
    
    text = (
        f"👤 **ACCOUNT DETAILS**\n\n"
        f"🆔 **User ID:** `{user_id}`\n"
        f"🖥 **Host Slots:** {user['slots']}\n"
        f"👥 **Total Referrals:** {user['referrals']}\n"
        f"📄 **Uploaded File:** `{file_name}`\n"
        f"⚡ **Bot Status:** {bot_status}"
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown")

@bot.message_handler(func=lambda m: m.text == "📤 Upload Bot (.py)")
def upload_prompt(message):
    user_id = message.from_user.id
    user = get_user(user_id)
    
    if user["slots"] < 1 and user_id != OWNER_ID:
        bot.send_message(
            message.chat.id,
            f"❌ **Wala kang Host Slot!**\nMag-invite muna ng **{REFERRALS_NEEDED} users** gamit ang *Refer & Get Free Host* button para makakuha ng libreng slot.",
            parse_mode="Markdown"
        )
        return

    msg = bot.send_message(
        message.chat.id,
        "📤 **I-send na ang iyong `.py` file ngayon.**\n\n⚠️ *Paalala: Siguraduhing walang malicious code (`os.system`, `rm -rf`, etc.) ang script mo.*",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(msg, process_uploaded_file)

def process_uploaded_file(message):
    user_id = message.from_user.id
    uid = str(user_id)
    
    if not message.document:
        bot.send_message(message.chat.id, "❌ Hindi file ang isinend mo. Pindutin ulit ang Upload button.")
        return

    file_name = message.document.file_name
    if not file_name.endswith(".py"):
        bot.send_message(message.chat.id, "❌ `.py` file lamang ang tinatanggap!")
        return

    # Download file
    file_info = bot.get_file(message.document.file_id)
    downloaded_file = bot.download_file(file_info.file_path)
    
    # Basic security check laban sa system commands
    code_content = downloaded_file.decode("utf-8", errors="ignore")
    blocked_keywords = ["rm -rf", "shutil.rmtree", "os.remove", "subprocess", "eval(", "exec("]
    for word in blocked_keywords:
        if word in code_content and user_id != OWNER_ID:
            bot.send_message(message.chat.id, f"🚫 **Security Alert:** Bawal gamitin ang `{word}` sa hosted scripts.")
            return

    save_path = os.path.join(HOST_DIR, f"bot_{uid}.py")
    with open(save_path, "wb") as new_file:
        new_file.write(downloaded_file)

    update_user(uid, "bot_file", save_path)
    
    # Auto start pagka-upload
    success, status_msg = start_user_bot(user_id)
    bot.send_message(
        message.chat.id,
        f"✅ **File Uploaded:** `{file_name}`\n{status_msg}",
        parse_mode="Markdown"
    )

@bot.message_handler(func=lambda m: m.text == "⚙️ Manage My Bot")
def manage_bot_menu(message):
    user_id = message.from_user.id
    user = get_user(user_id)
    
    if not user["bot_file"] or not os.path.exists(user["bot_file"]):
        bot.send_message(message.chat.id, "❌ Wala ka pang naka-upload na bot. Gamitin ang **📤 Upload Bot (.py)**.")
        return

    is_running = str(user_id) in running_processes and running_processes[str(user_id)].poll() is None
    status = "running" if is_running else "stopped"
    update_user(user_id, "status", status)

    text = (
        f"⚙️ **BOT CONTROL PANEL**\n\n"
        f"📄 **File:** `{os.path.basename(user['bot_file'])}`\n"
        f"📡 **Status:** {'🟢 Running' if is_running else '🔴 Stopped'}"
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=manage_bot_inline(status))

# ================= INLINE CALLBACKS =================
@bot.callback_query_handler(func=lambda call: call.data.startswith("bot_"))
def handle_bot_controls(call):
    user_id = call.from_user.id
    uid = str(user_id)
    action = call.data

    if action == "bot_start":
        ok, msg = start_user_bot(user_id)
        bot.answer_callback_query(call.id, msg, show_alert=True)
    elif action == "bot_stop":
        ok, msg = stop_user_bot(user_id)
        bot.answer_callback_query(call.id, msg, show_alert=True)
    elif action == "bot_restart":
        stop_user_bot(user_id)
        ok, msg = start_user_bot(user_id)
        bot.answer_callback_query(call.id, "🔄 Bot Restarted!", show_alert=True)
    elif action == "bot_logs":
        log_path = os.path.join(HOST_DIR, f"{uid}.log")
        if os.path.exists(log_path):
            with open(log_path, "r") as f:
                logs = f.read()[-1500:] or "Walang laman ang logs."
            bot.send_message(call.message.chat.id, f"📜 **Recent Logs:**\n```\n{logs}\n```", parse_mode="Markdown")
        else:
            bot.answer_callback_query(call.id, "Walang logs na nakita.", show_alert=True)
        return
    elif action == "bot_delete":
        stop_user_bot(user_id)
        user = get_user(uid)
        if user["bot_file"] and os.path.exists(user["bot_file"]):
            os.remove(user["bot_file"])
        update_user(uid, "bot_file", None)
        bot.edit_message_text("🗑 **Binura na ang iyong bot file.**", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
        return

    # Refresh inline keyboard
    is_running = uid in running_processes and running_processes[uid].poll() is None
    status = "running" if is_running else "stopped"
    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=manage_bot_inline(status))

# ================= OWNER PANEL COMMANDS =================
@bot.message_handler(func=lambda m: m.text == "👑 Owner Panel" and m.from_user.id == OWNER_ID)
def owner_panel(message):
    db = load_db()
    total_users = len(db["users"])
    active_bots = sum(1 for p in running_processes.values() if p.poll() is None)
    
    text = (
        f"👑 **OWNER ADMIN PANEL**\n\n"
        f"👥 **Total Users:** {total_users}\n"
        f"🟢 **Running Bots:** {active_bots}\n\n"
        f"**Admin Commands:**\n"
        f"• `/addslot <user_id> <bilang>` - Magbigay ng host slot\n"
        f"• `/stopall` - Patayin lahat ng hosted bots\n"
        f"• `/broadcast <mensahe>` - Mag-send sa lahat ng users"
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown")

@bot.message_handler(commands=['addslot'])
def cmd_addslot(message):
    if message.from_user.id != OWNER_ID:
        return
    try:
        _, target_id, count = message.text.split()
        user = get_user(target_id)
        new_slots = user["slots"] + int(count)
        update_user(target_id, "slots", new_slots)
        bot.reply_to(message, f"✅ Nadagdagan ng **{count}** slot(s) si `{target_id}`. Total: **{new_slots}**", parse_mode="Markdown")
        bot.send_message(int(target_id), f"🎁 Binigyan ka ng Owner ng **+{count} Free Host Slot(s)**!", parse_mode="Markdown")
    except Exception:
        bot.reply_to(message, "❌ Tamang format: `/addslot 123456789 1`", parse_mode="Markdown")

@bot.message_handler(commands=['stopall'])
def cmd_stopall(message):
    if message.from_user.id != OWNER_ID:
        return
    for uid in list(running_processes.keys()):
        stop_user_bot(uid)
    bot.reply_to(message, "🛑 Lahat ng hosted bots ay itinigil na.")

@bot.message_handler(commands=['broadcast'])
def cmd_broadcast(message):
    if message.from_user.id != OWNER_ID:
        return
    text = message.text.replace("/broadcast", "").strip()
    if not text:
        bot.reply_to(message, "❌ Maglagay ng mensahe: `/broadcast Hello everyone!`", parse_mode="Markdown")
        return
    
    db = load_db()
    sent = 0
    for uid in db["users"]:
        try:
            bot.send_message(int(uid), f"📢 **ANNOUNCEMENT**\n\n{text}", parse_mode="Markdown")
            sent += 1
        except Exception:
            pass
    bot.reply_to(message, f"✅ Naipadala sa **{sent}** users.")

# ================= RUN HOSTER BOT =================
print("🚀 Telegram Bot Hoster is running...")
bot.infinity_polling()