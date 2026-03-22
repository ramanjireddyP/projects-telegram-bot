import os
import csv
import time
import logging
import asyncio
from datetime import datetime
import httpx

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes
)
TOKEN = "8720765734:AAFdYDCXas9WCQxqF4S69GE8_zF8wUl885o"
ADMIN_ID = 8322105635

ROOT_FOLDER = "C:/Users/Ram/Desktop/bot/files"
USER_FOLDER = "C:/Users/Ram/Desktop/bot/users"

OPENROUTER_API_KEY = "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"
CHATBOT_MODEL = "openai/gpt-4o-mini"

USERS_FILE = "users.csv"
LOG_FILE = "activity_log.csv"
REPLY_FILE = "replies.csv"

logging.basicConfig(filename="bot_errors.log", level=logging.ERROR)


# ---------- SAVE USER ----------

def save_user(user):

    user_id = str(user.id)

    existing_users = set()

    # read existing users
    if os.path.exists(USERS_FILE):

        with open(USERS_FILE, "r", encoding="utf-8") as f:

            reader = csv.reader(f)

            for row in reader:
                if row and row[0] != "user_id":
                    existing_users.add(row[0])

    # if already exists, do nothing
    if user_id in existing_users:
        return

    # otherwise save new user
    exists = os.path.isfile(USERS_FILE)

    with open(USERS_FILE, "a", newline="", encoding="utf-8") as f:

        writer = csv.writer(f)

        if not exists:
            writer.writerow(["user_id","username","name","date"])

        writer.writerow([
            user.id,
            user.username,
            user.first_name,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ])


# ---------- AI CHAT FUNCTION ----------

async def ask_ai(message):

    url = "https://openrouter.ai/api/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": CHATBOT_MODEL,
        "messages": [
            {"role": "user", "content": message}
        ]
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        if response.is_error:
            detail = response.text
            try:
                err_data = response.json()
                detail = err_data.get("error", {}).get("message", detail)
            except Exception:
                pass
            raise RuntimeError(
                f"OpenRouter error {response.status_code}: {detail}"
            )
        data = response.json()

    choices = data.get("choices") or []
    if not choices:
        raise ValueError("No response choices returned from AI API")

    return choices[0]["message"]["content"]
# ---------- ENABLE CHATBOT ----------

async def chatbot(update: Update, context: ContextTypes.DEFAULT_TYPE):

    context.user_data["chatbot"] = True

    await update.message.reply_text(
        "🤖 Chatbot mode enabled.\nSend any message to chat with AI."
    )
# ---------- LOG ACTION ----------

def log_action(user, action, details=""):

    exists = os.path.isfile(LOG_FILE)

    with open(LOG_FILE,"a",newline="",encoding="utf-8") as f:

        writer = csv.writer(f)

        if not exists:
            writer.writerow(["user_id","username","action","details","time"])

        writer.writerow([
            user.id,
            user.username,
            action,
            details,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ])


# ---------- GET CUSTOM REPLY ----------

def get_reply(user_id):

    if not os.path.exists(REPLY_FILE):
        return None

    with open(REPLY_FILE,"r",encoding="utf-8") as f:

        reader = csv.reader(f)

        for row in reader:
            if row[0] == str(user_id):
                return row[1]

    return None


# ---------- SET REPLY ----------

async def set_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if update.effective_user.id != ADMIN_ID:
        return

    args = context.args

    if len(args) < 2:
        await update.message.reply_text("Usage: /setreply user_id message")
        return

    user_id = args[0]
    message = " ".join(args[1:])

    with open(REPLY_FILE,"a",newline="",encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([user_id,message])

    await update.message.reply_text("Reply saved.")


# ---------- START ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

    save_user(user)
    log_action(user,"start","opened bot")

    keyboard = [
        [InlineKeyboardButton("📂 Browse Files",callback_data="browse")],
        [InlineKeyboardButton("ℹ About",callback_data="about")]
    ]

    await update.message.reply_text(
        "Welcome to Ram's File Bot.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# ---------- BUILD KEYBOARD ----------

def build_keyboard(path):

    buttons = []

    try:
        items = os.listdir(path)
    except:
        items = []

    for item in items:

        full = os.path.join(path,item)

        if os.path.isdir(full):

            buttons.append([
                InlineKeyboardButton(f"📁 {item}",callback_data=f"dir:{item}")
            ])

        else:

            buttons.append([
                InlineKeyboardButton(f"📄 {item}",callback_data=f"file:{item}")
            ])

    buttons.append([InlineKeyboardButton("⬅ Back",callback_data="back")])

    return InlineKeyboardMarkup(buttons)


# ---------- BUTTON HANDLER ----------

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query
    await query.answer()

    data = query.data

    if "current_path" not in context.user_data:
        context.user_data["current_path"] = ROOT_FOLDER

    current = context.user_data["current_path"]


    # OPEN ROOT
    if data == "browse":

        context.user_data["current_path"] = ROOT_FOLDER

        await query.message.reply_text(
            "Select a folder:",
            reply_markup=build_keyboard(ROOT_FOLDER)
        )


    # OPEN DIRECTORY
    elif data.startswith("dir:"):

        folder = data.split(":")[1]

        new_path = os.path.join(current,folder)

        if os.path.isdir(new_path):

            context.user_data["current_path"] = new_path

            await query.message.reply_text(
                folder,
                reply_markup=build_keyboard(new_path)
            )

        else:
            await query.message.reply_text("Folder not found")


    # SEND FILE
    elif data.startswith("file:"):

        file_name = data.split(":")[1]

        path = os.path.join(current,file_name)

        if not os.path.exists(path):

            await query.message.reply_text("File not found")
            return

        size = os.path.getsize(path)/(1024*1024)

        if size > 50:

            await query.message.reply_text(
                f"File is {size:.1f} MB\nTelegram bots cannot send files larger than 50MB."
            )
            return

        with open(path,"rb") as f:
            await query.message.reply_document(f)


    # BACK BUTTON (SECURE)
    elif data == "back":

        parent = os.path.dirname(current)

        if parent.startswith(ROOT_FOLDER):
            context.user_data["current_path"] = parent
        else:
            parent = ROOT_FOLDER
            context.user_data["current_path"] = ROOT_FOLDER

        await query.message.reply_text(
            "Back",
            reply_markup=build_keyboard(parent)
        )


    # ABOUT
    elif data == "about":

        await query.message.reply_text(
            "File sharing bot with storage and logging."
        )


# ---------- SAVE USER FILE ----------

async def save_user_file(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

    user_id = str(user.id)
    username = user.username if user.username else user.first_name

    folder = f"{username}_{user_id}"

    user_folder = os.path.join(USER_FOLDER,folder)

    os.makedirs(user_folder,exist_ok=True)

    # message
    
    if update.message.document:

        if update.message.document.file_size > 20*1024*1024:
            await update.message.reply_text("File too large (max 20MB)")
            return

        file = await update.message.document.get_file()

        name = update.message.document.file_name

        path = os.path.join(user_folder,name)

        await file.download_to_drive(path)
        log_action(user, "uploaded_document", name)


        await update.message.reply_text("Document saved.")


    # PHOTO
    elif update.message.photo:

        file = await update.message.photo[-1].get_file()

        name = f"photo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"

        path = os.path.join(user_folder,name)
        

        await file.download_to_drive(path)
        log_action(user, "uploaded_photo", name)

        await update.message.reply_text("Photo saved.")


    # VIDEO
    elif update.message.video:

        file = await update.message.video.get_file()

        name = f"video_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"

        path = os.path.join(user_folder,name)

        await file.download_to_drive(path)
        log_action(user, "uploaded_video", name)

        await update.message.reply_text("Video saved.")

# ---------- DISABLE CHATBOT ----------

async def closechat(update: Update, context: ContextTypes.DEFAULT_TYPE):

    context.user_data["chatbot"] = False

    await update.message.reply_text(
        "❌ Chatbot mode disabled.\nBot returned to normal mode."
    )
async def admin_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id != ADMIN_ID: return   
    
    help_text= """
Admin Commands

/setreply user_id message
/users to show users list
/send id to send messages personally 
/broadcast to all users 
/log id to show log history of user
/messages id to show message history
/stats id to show user stats
/chatbot to use bot 
/closechat to close bot 


"""
    await update.message.reply_text(help_text) 
    

#---------- to show stats of a user 

async def user_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):

    admin = update.effective_user

    if admin.id != ADMIN_ID:
        return

    if not context.args:
        await update.message.reply_text("Usage: /userstats user_id")
        return

    user_id = context.args[0]

    if not os.path.exists(USERS_FILE):
        await update.message.reply_text("Users file not found.")
        return

    name = "Unknown"
    join_date = "Unknown"

    # find user info
    with open(USERS_FILE, "r", encoding="utf-8") as f:

        reader = csv.reader(f)
        next(reader, None)

        for row in reader:
            if row[0] == user_id:
                name = row[2]
                join_date = row[3].split(" ")[0]
                break

    messages = 0
    downloads = 0
    uploads = 0

    if os.path.exists(LOG_FILE):

        with open(LOG_FILE, "r", encoding="utf-8") as f:

            reader = csv.reader(f)
            next(reader, None)

            for row in reader:

                if row[0] == user_id:

                    action = row[2]

                    if action == "messaged":
                        messages += 1

                    elif action == "downloaded_file":
                        downloads += 1

                    elif action.startswith("uploaded"):
                        uploads += 1

    text = (
        f"User: {name}\n"
        f"Messages: {messages}\n"
        f"Files downloaded: {downloads}\n"
        f"Uploads: {uploads}\n"
        f"First joined: {join_date}"
    )

    await update.message.reply_text(text)
# --- to show message history ----
async def show_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):

    admin = update.effective_user

    if admin.id != ADMIN_ID:
        return

    if not context.args:
        await update.message.reply_text("Usage: /messages user_id")
        return

    user_id = context.args[0]

    if not os.path.exists(USERS_FILE):
        await update.message.reply_text("Users file not found.")
        return

    username = None

    # find username
    with open(USERS_FILE, "r", encoding="utf-8") as f:

        reader = csv.reader(f)
        next(reader, None)

        for row in reader:
            if row[0] == user_id:
                username = row[1] if row[1] else row[2]
                break

    if not username:
        await update.message.reply_text("User not found.")
        return

    user_folder = os.path.join(USER_FOLDER, f"{username}_{user_id}")
    msg_file = os.path.join(user_folder, "messages.txt")

    if not os.path.exists(msg_file):
        await update.message.reply_text("No messages found.")
        return

    with open(msg_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    last_messages = lines[-30:]

    text = "".join(last_messages)

    if len(text) > 4000:
        text = text[-4000:]

    await update.message.reply_text(text)
# to show log activity of user 
async def show_user_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):

    admin = update.effective_user

    if admin.id != ADMIN_ID:
        return

    if not context.args:
        await update.message.reply_text("Usage: /log user_id")
        return

    user_id = context.args[0]

    if not os.path.exists(LOG_FILE):
        await update.message.reply_text("No logs found.")
        return

    results = []

    with open(LOG_FILE, "r", encoding="utf-8") as f:

        reader = csv.reader(f)
        next(reader, None)

        for row in reader:

            if row[0] == user_id:
                action = row[2]
                details = row[3]
                time = row[4]

                results.append(f"{time} | {action} | {details}")

    if not results:
        await update.message.reply_text("No activity for this user.")
        return

    text = "User Activity Log\n\n" + "\n".join(results[-10:])

    await update.message.reply_text(text)
# to add users to display users 
async def list_users(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

    if user.id != ADMIN_ID:
        return

    if not os.path.exists(USERS_FILE):
        await update.message.reply_text("No users found.")
        return

    users = []

    with open(USERS_FILE, "r", encoding="utf-8") as f:

        reader = csv.reader(f)
        next(reader, None)  # skip header

        for row in reader:

            user_id = row[0]
            username = row[1] if row[1] else "NoUsername"
            name = row[2]

            users.append(f"{name} | @{username} | {user_id}")

    if not users:
        await update.message.reply_text("No users stored.")
        return

    message = "Users:\n\n" + "\n".join(users[:50])

    await update.message.reply_text(message)

# send messages personally using id 

async def send_to_user(update: Update, context: ContextTypes.DEFAULT_TYPE):

    admin = update.effective_user

    if admin.id != ADMIN_ID:
        return

    args = context.args

    if len(args) < 2:
        await update.message.reply_text("Usage: /send user_id message")
        return

    user_id = args[0]
    message = " ".join(args[1:])

    name = "Unknown"
    username = "user"

    # find user info from users.csv
    if os.path.exists(USERS_FILE):

        with open(USERS_FILE, "r", encoding="utf-8") as f:

            reader = csv.reader(f)
            next(reader, None)

            for row in reader:
                if row[0] == user_id:
                    username = row[1] if row[1] else row[2]
                    name = row[2]
                    break

    try:

        # send message to user
        await context.bot.send_message(
            chat_id=int(user_id),
            text=message
        )

        # save admin reply into user's message log
        folder = f"{username}_{user_id}"
        user_folder = os.path.join(USER_FOLDER, folder)

        os.makedirs(user_folder, exist_ok=True)

        msg_file = os.path.join(user_folder, "messages.txt")

        with open(msg_file, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now()} : ADMIN REPLY : {message}\n")

        await update.message.reply_text(
            f"Message sent to {name} ({user_id})"
        )

    except Exception as e:

        await update.message.reply_text(
            f"Failed to send message.\n{str(e)}"
        )


# ------ broadcast to all ------

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):

    admin = update.effective_user

    if admin.id != ADMIN_ID:
        return

    if not context.args:
        await update.message.reply_text("Usage: /broadcast message")
        return

    message = " ".join(context.args)

    if not os.path.exists(USERS_FILE):
        await update.message.reply_text("No users found.")
        return

    success = 0
    failed = 0

    with open(USERS_FILE, "r", encoding="utf-8") as f:

        reader = csv.reader(f)
        next(reader, None)

        for row in reader:

            user_id = row[0]
            username = row[1] if row[1] else row[2]
            name = row[2]

            try:

                # send broadcast
                await context.bot.send_message(
                    chat_id=int(user_id),
                    text=message
                )

                success += 1

                # store broadcast in user message log
                folder = f"{username}_{user_id}"
                user_folder = os.path.join(USER_FOLDER, folder)

                os.makedirs(user_folder, exist_ok=True)

                msg_file = os.path.join(user_folder, "messages.txt")

                with open(msg_file, "a", encoding="utf-8") as log:
                    log.write(
                        f"{datetime.now()} : ADMIN BROADCAST : {message}\n"
                    )

                await asyncio.sleep(0.05)

            except:
                failed += 1

    await update.message.reply_text(
        f"Broadcast completed\n\nSuccess: {success}\nFailed: {failed}"
    )
# ---use message save ----
async def save_user_text(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

    user_id = str(user.id)
    username = user.username if user.username else user.first_name

    folder = f"{username}_{user_id}"
    user_folder = os.path.join(USER_FOLDER, folder)

    os.makedirs(user_folder, exist_ok=True)

    msg_file = os.path.join(user_folder,"messages.txt")

    text = update.message.text

    # save message to file
    with open(msg_file,"a",encoding="utf-8") as f:
        f.write(f"{datetime.now()} : USER MESSAGE : {text}\n")

    # log activity
    log_action(user, "messaged", text)

    # notify admin
    admin_text = (
        f"New message from {user.first_name} ({user_id})\n\n"
        f"{text}"
    )

    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=admin_text
    )

    # chatbot mode takes priority over static replies
    if context.user_data.get("chatbot"):
        try:
            reply = await ask_ai(text)
        except Exception as e:
            logging.error(f"AI reply failed for user {user_id}: {e}")
            err = str(e).lower()
            if "403" in err and "limit exceeded" in err:
                reply = "AI limit exceeded. Admin needs to increase OpenRouter key limit/credits."
            elif "401" in err or "unauthorized" in err:
                reply = "AI key is invalid. Admin needs to update the OpenRouter API key."
            else:
                reply = "AI is unavailable right now. Please try again in a minute."

        await update.message.reply_text(reply)
        return

    reply = get_reply(user.id)

    if reply:
        await update.message.reply_text(reply)

# ---------- RUN BOT ----------

def run_bot():

    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start",start))
    app.add_handler(CommandHandler("setreply",set_reply))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(CommandHandler("help", admin_help))
    app.add_handler(CommandHandler("users", list_users))
    app.add_handler(CommandHandler("send", send_to_user))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("log", show_user_logs))
    app.add_handler(CommandHandler("messages", show_messages))
    app.add_handler(CommandHandler("userstats", user_stats))
    app.add_handler(CommandHandler("messages_save", save_user_text))
    app.add_handler(CommandHandler("chatbot", chatbot))
    app.add_handler(CommandHandler("closechat", closechat))

    app.add_handler(MessageHandler(
        filters.Document.ALL | filters.PHOTO | filters.VIDEO,
        save_user_file
    ))

    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        save_user_text
    ))

    print("Bot running...")

    app.run_polling()


# ---------- AUTO RESTART ----------

if __name__ == "__main__":

    while True:

        try:

            print("Starting bot...")

            run_bot()

        except Exception as e:

            logging.error(str(e))

            print("Bot crashed. Restarting in 5 seconds...")

            time.sleep(5)
