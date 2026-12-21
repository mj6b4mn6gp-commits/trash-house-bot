import json
import os
import random
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set in environment variables")

DB_FILE = "db.json"
DB_LOCK = threading.Lock()

TASKS = [
    "Video interrogation: justify your most cringe move.",
    "Secret frame from the flat with zero staging.",
    "Voice argument against the current leaderboard #1.",
    "Confess one unpopular opinion about the house.",
    "Drop a cursed sticker pack reaction to the last chat message.",
]

QUIZ_QUESTIONS = [
    ("How many points do you get for a standard bonus?", ["1", "3", "5"], 0),
    ("What is the safest way to keep JSON saves from corrupting?", ["Atomic temp replace", "Delete before write", "Ignore locks"], 0),
    ("Which command shows the current standings?", ["/rating", "/ban", "/restart"], 0),
]

DEFAULT_DB = {
    "players": {},
    "votes": {},
    "quiz_sessions": {},
}


def save_db(data: dict) -> None:
    tmp_file = f"{DB_FILE}.tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_file, DB_FILE)


def load_db() -> dict:
    if not os.path.exists(DB_FILE):
        data = json.loads(json.dumps(DEFAULT_DB))
        save_db(data)
        return data
    with open(DB_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    for k, v in DEFAULT_DB.items():
        data.setdefault(k, json.loads(json.dumps(v)))
    return data


def level_name(player: dict) -> str:
    if player.get("zero"):
        return "Zero level"
    score = player.get("score", 0)
    if score >= 35:
        return "Grant / Budget"
    if score >= 25:
        return "Target quota"
    if score >= 15:
        return "Paid / Contract"
    return "Expelled"


def rating_text(db: dict) -> str:
    players = db.get("players", {})
    if not players:
        return "<b>TRASH HOUSE RATING</b>\nNo players yet. Use /join"
    ordered = sorted(
        players.items(),
        key=lambda kv: (int(bool(kv[1].get("zero"))), -float(kv[1].get("score", 0))),
    )
    lines = ["<b>TRASH HOUSE RATING</b>"]
    for idx, (_, p) in enumerate(ordered, start=1):
        name = p.get("name", "Player")
        score = p.get("score", 0)
        lines.append(f"{idx}. {name} — <b>{score}</b> pts ({level_name(p)})")
    return "\n".join(lines)


def start_health_server() -> None:
    port = int(os.environ.get("PORT", "10000"))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")

        def log_message(self, format, *args):
            return

    server = HTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()


bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")


@bot.message_handler(commands=["start", "help"])
def cmd_start(message):
    bot.reply_to(
        message,
        "<b>Trash House Bot</b> is online.\n"
        "/join — enter the game\n"
        "/rating — leaderboard\n"
        "/points @user +3 or -2 — adjust score\n"
        "/tasks — random mission\n"
        "/quiz — start mini quiz\n"
        "/vote Topic — open vote\n"
        "/votes_result — show vote results",
    )


@bot.message_handler(commands=["join"])
def cmd_join(message):
    uid = str(message.from_user.id)
    name = message.from_user.first_name or message.from_user.username or "Player"
    with DB_LOCK:
        db = load_db()
        db["players"].setdefault(uid, {"name": name, "score": 0, "zero": False})
        db["players"][uid]["name"] = name
        save_db(db)
    bot.reply_to(message, f"{name} is in the game.")


@bot.message_handler(commands=["rating"])
def cmd_rating(message):
    with DB_LOCK:
        db = load_db()
    bot.reply_to(message, rating_text(db))


@bot.message_handler(commands=["tasks"])
def cmd_tasks(message):
    bot.reply_to(message, f"Mission: <b>{random.choice(TASKS)}</b>")


@bot.message_handler(commands=["points"])
def cmd_points(message):
    parts = message.text.split()
    if len(parts) < 3:
        bot.reply_to(message, "Usage: /points @username +3")
        return
    target = parts[1].lstrip("@").lower()
    try:
        delta = float(parts[2])
    except ValueError:
        bot.reply_to(message, "Delta must be a number, e.g. +3 or -2.")
        return

    with DB_LOCK:
        db = load_db()
        matched_uid = None
        for uid, p in db["players"].items():
            if p.get("name", "").lower() == target or uid == target:
                matched_uid = uid
                break
        if not matched_uid:
            matched_uid = f"name:{target}"
            db["players"][matched_uid] = {"name": target, "score": 0, "zero": False}
        db["players"][matched_uid]["score"] = db["players"][matched_uid].get("score", 0) + delta
        new_score = db["players"][matched_uid]["score"]
        save_db(db)

    bot.reply_to(message, f"{target}: <b>{new_score}</b> pts ({delta:+g})")


@bot.message_handler(commands=["quiz"])
def cmd_quiz(message):
    uid = str(message.from_user.id)
    q_idx = random.randrange(len(QUIZ_QUESTIONS))
    question, options, _ = QUIZ_QUESTIONS[q_idx]
    with DB_LOCK:
        db = load_db()
        db["quiz_sessions"][uid] = {"q_idx": q_idx}
        save_db(db)
    opts_text = "\n".join(f"{i + 1}. {opt}" for i, opt in enumerate(options))
    bot.reply_to(message, f"<b>Quiz:</b> {question}\n{opts_text}\nReply with /answer 1, 2, or 3.")


@bot.message_handler(commands=["answer"])
def cmd_answer(message):
    uid = str(message.from_user.id)
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "Usage: /answer 1")
        return
    choice = int(parts[1]) - 1
    with DB_LOCK:
        db = load_db()
        session = db["quiz_sessions"].pop(uid, None)
        if not session:
            bot.reply_to(message, "No active quiz. Use /quiz first.")
            return
        _, _, correct_idx = QUIZ_QUESTIONS[session["q_idx"]]
        db["players"].setdefault(
            uid,
            {
                "name": message.from_user.first_name or "Player",
                "score": 0,
                "zero": False,
            },
        )
        if choice == correct_idx:
            db["players"][uid]["score"] += 2
            reply = "Correct! +2 pts."
        else:
            reply = f"Wrong. Correct option: {correct_idx + 1}."
        save_db(db)
    bot.reply_to(message, reply)


@bot.message_handler(commands=["vote"])
def cmd_vote(message):
    chat_id = str(message.chat.id)
    topic = message.text.partition(" ")[2].strip() or "Elimination vote"
    with DB_LOCK:
        db = load_db()
        db["votes"][chat_id] = {"topic": topic, "ballots": {}}
        save_db(db)
    bot.reply_to(message, f"Vote started: <b>{topic}</b>\nUse /cast &lt;option&gt; to vote.")


@bot.message_handler(commands=["cast"])
def cmd_cast(message):
    chat_id = str(message.chat.id)
    uid = str(message.from_user.id)
    option = message.text.partition(" ")[2].strip()
    if not option:
        bot.reply_to(message, "Usage: /cast OptionName")
        return
    with DB_LOCK:
        db = load_db()
        vote = db["votes"].get(chat_id)
        if not vote:
            bot.reply_to(message, "No active vote here. Use /vote first.")
            return
        vote["ballots"][uid] = option
        save_db(db)
    bot.reply_to(message, f"Vote recorded for <b>{option}</b>.")


@bot.message_handler(commands=["votes_result"])
def cmd_votes_result(message):
    chat_id = str(message.chat.id)
    with DB_LOCK:
        db = load_db()
        vote = db["votes"].get(chat_id)
    if not vote:
        bot.reply_to(message, "No vote data for this chat.")
        return
    counts = {}
    for opt in vote["ballots"].values():
        counts[opt] = counts.get(opt, 0) + 1
    if not counts:
        bot.reply_to(message, f"<b>{vote['topic']}</b>: no ballots yet.")
        return
    lines = [f"<b>Results: {vote['topic']}</b>"]
    for opt, cnt in sorted(counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"• {opt}: {cnt}")
    bot.reply_to(message, "\n".join(lines))


if __name__ == "__main__":
    start_health_server()
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
