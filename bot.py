import html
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
    "Видео-допрос: оправдай свой самый кринжовый поступок.",
    "Секретный кадр с хаты без постановки и фильтров.",
    "Голосовой наезд на лидера рейтинга.",
    "Признайся в одном непопулярном мнении про компанию.",
    "Кинь самый проклятый стикер в ответ на прошлое сообщение.",
]

QUIZ_QUESTIONS = [
    ("Сколько баллов дают за стандартный бонус?", ["1", "3", "5"], 0),
    ("Как безопаснее всего сохранять JSON, чтобы не побился?", ["Через временный файл", "Сначала удалить старый", "Без блокировок"], 0),
    ("Какая команда показывает таблицу лидеров?", ["/rating", "/ban", "/restart"], 0),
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
        return "Нулевой уровень"
    score = player.get("score", 0)
    if score >= 35:
        return "Бюджет"
    if score >= 25:
        return "Целевик"
    if score >= 15:
        return "Платник"
    return "Отчислен"


def rating_text(db: dict) -> str:
    players = db.get("players", {})
    if not players:
        return "<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>\nПока никого нет. Жми /join"
    ordered = sorted(
        players.items(),
        key=lambda kv: (int(bool(kv[1].get("zero"))), -float(kv[1].get("score", 0))),
    )
    lines = ["<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>"]
    for idx, (_, p) in enumerate(ordered, start=1):
        name = html.escape(str(p.get("name", "Игрок")))
        score = p.get("score", 0)
        lines.append(f"{idx}. {name} — <b>{score}</b> балл. ({level_name(p)})")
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
        "<b>Бот ТрЕшХаУс на связи.</b>\n"
        "/join — войти в игру\n"
        "/rating — рейтинг\n"
        "/points имя +3 — начислить или снять баллы\n"
        "/tasks — случайное задание\n"
        "/quiz — мини-квиз\n"
        "/vote Тема — запустить голосование\n"
        "/votes_result — итоги голосования",
    )


@bot.message_handler(commands=["join"])
def cmd_join(message):
    uid = str(message.from_user.id)
    raw_name = message.from_user.first_name or message.from_user.username or "Игрок"
    with DB_LOCK:
        db = load_db()
        db["players"].setdefault(uid, {"name": raw_name, "score": 0, "zero": False})
        db["players"][uid]["name"] = raw_name
        save_db(db)
    bot.reply_to(message, f"{html.escape(raw_name)} в игре.")


@bot.message_handler(commands=["rating"])
def cmd_rating(message):
    with DB_LOCK:
        db = load_db()
    bot.reply_to(message, rating_text(db))


@bot.message_handler(commands=["tasks"])
def cmd_tasks(message):
    bot.reply_to(message, f"Задание: <b>{html.escape(random.choice(TASKS))}</b>")


@bot.message_handler(commands=["points"])
def cmd_points(message):
    parts = message.text.split()
    if len(parts) < 3:
        bot.reply_to(message, "Формат: /points имя +3 (или -2)")
        return
    target = parts[1].lstrip("@").lower()
    try:
        delta = float(parts[2].replace(",", "."))
    except ValueError:
        bot.reply_to(message, "Баллы должны быть числом, например +3 или -2.")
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

    bot.reply_to(message, f"{html.escape(target)}: <b>{new_score}</b> балл. ({delta:+g})")


@bot.message_handler(commands=["quiz"])
def cmd_quiz(message):
    uid = str(message.from_user.id)
    q_idx = random.randrange(len(QUIZ_QUESTIONS))
    question, options, _ = QUIZ_QUESTIONS[q_idx]
    with DB_LOCK:
        db = load_db()
        db["quiz_sessions"][uid] = {"q_idx": q_idx}
        save_db(db)
    opts_text = "\n".join(f"{i + 1}. {html.escape(opt)}" for i, opt in enumerate(options))
    bot.reply_to(message, f"<b>Квиз:</b> {html.escape(question)}\n{opts_text}\nОтветь: /answer 1, 2 или 3.")


@bot.message_handler(commands=["answer"])
def cmd_answer(message):
    uid = str(message.from_user.id)
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "Формат: /answer 1")
        return
    choice = int(parts[1]) - 1
    with DB_LOCK:
        db = load_db()
        session = db["quiz_sessions"].pop(uid, None)
        if not session:
            bot.reply_to(message, "Нет активного квиза. Сначала напиши /quiz.")
            return
        _, _, correct_idx = QUIZ_QUESTIONS[session["q_idx"]]
        db["players"].setdefault(
            uid,
            {
                "name": message.from_user.first_name or "Игрок",
                "score": 0,
                "zero": False,
            },
        )
        if choice == correct_idx:
            db["players"][uid]["score"] += 2
            reply = "Верно! +2 балла."
        else:
            reply = f"Мимо. Правильный вариант: {correct_idx + 1}."
        save_db(db)
    bot.reply_to(message, reply)


@bot.message_handler(commands=["vote"])
def cmd_vote(message):
    chat_id = str(message.chat.id)
    topic = message.text.partition(" ")[2].strip() or "Голосование на вылет"
    with DB_LOCK:
        db = load_db()
        db["votes"][chat_id] = {"topic": topic, "ballots": {}}
        save_db(db)
    bot.reply_to(message, f"Голосование открыто: <b>{html.escape(topic)}</b>\nГолосуй: /cast Вариант")


@bot.message_handler(commands=["cast"])
def cmd_cast(message):
    chat_id = str(message.chat.id)
    uid = str(message.from_user.id)
    option = message.text.partition(" ")[2].strip()
    if not option:
        bot.reply_to(message, "Формат: /cast Вариант")
        return
    with DB_LOCK:
        db = load_db()
        vote = db["votes"].get(chat_id)
        if not vote:
            bot.reply_to(message, "Здесь нет активного голосования. Сначала /vote.")
            return
        vote["ballots"][uid] = option
        save_db(db)
    bot.reply_to(message, f"Голос засчитан за <b>{html.escape(option)}</b>.")


@bot.message_handler(commands=["votes_result"])
def cmd_votes_result(message):
    chat_id = str(message.chat.id)
    with DB_LOCK:
        db = load_db()
        vote = db["votes"].get(chat_id)
    if not vote:
        bot.reply_to(message, "Для этого чата пока нет голосований.")
        return
    counts = {}
    for opt in vote["ballots"].values():
        counts[opt] = counts.get(opt, 0) + 1
    if not counts:
        bot.reply_to(message, f"<b>{html.escape(vote['topic'])}</b>: голосов пока нет.")
        return
    lines = [f"<b>Итоги: {html.escape(vote['topic'])}</b>"]
    for opt, cnt in sorted(counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"• {html.escape(opt)}: {cnt}")
    bot.reply_to(message, "\n".join(lines))


if __name__ == "__main__":
    start_health_server()
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
