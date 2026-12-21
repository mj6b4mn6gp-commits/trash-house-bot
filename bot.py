import html
import json
import os
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
import telebot
from telebot import types

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set in environment variables")

# Опционально: укажи свой Telegram ID через запятую в ADMIN_IDS на Render,
# например "123456789". Если пусто — управлять раундами сможет любой в чате.
ADMIN_IDS = {
    x.strip()
    for x in os.environ.get("ADMIN_IDS", "").split(",")
    if x.strip()
}

DB_FILE = "db.json"
DB_LOCK = threading.Lock()
WEEK_SECONDS = 7 * 24 * 60 * 60

# Замени на свои вопросы: (вопрос, [вариант1, вариант2, вариант3], индекс_верного, баллы)
ONBOARDING_QUIZ = [
    ("Вопрос 1 (замени на свой): главное правило хаты?", ["Не палиться", "Спать днём", "Забыть пароль"], 0, 5),
    ("Вопрос 2 (замени на свой): что делать при споре?", ["Голосовать", "Ливать", "Молчать"], 0, 5),
    ("Вопрос 3 (замени на свой): за что дают бонус?", ["За актив", "За опоздание", "За тишину"], 0, 5),
]

TASKS = [
    "Видео-допрос: оправдай свой самый кринжовый поступок.",
    "Секретный кадр с хаты без постановки и фильтров.",
    "Голосовой наезд на лидера рейтинга.",
    "Признайся в одном непопулярном мнении про компанию.",
]

DEFAULT_DB = {
    "players": {},       # uid -> {name, username, score, zero, quiz_done, quiz_score}
    "quiz_progress": {}, # uid -> {index, score}
    "chats": {},         # chat_id -> {roster_locked, vote: {active, ends_at, topic, ballots}}
}


def save_db(data: dict) -> None:
    tmp = f"{DB_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DB_FILE)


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


def is_admin(user_id: int) -> bool:
    return not ADMIN_IDS or str(user_id) in ADMIN_IDS


def level_name(p: dict) -> str:
    if p.get("zero"):
        return "Нулевой уровень"
    score = p.get("score", 0)
    if score >= 35:
        return "Бюджет"
    if score >= 25:
        return "Целевик"
    if score >= 15:
        return "Платник"
    return "Отчислен"


def main_menu_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("Вписать/сменить имя", callback_data="menu:name"),
        types.InlineKeyboardButton("Тест новичка", callback_data="menu:quiz"),
        types.InlineKeyboardButton("Рейтинг", callback_data="menu:rating"),
        types.InlineKeyboardButton("Задание", callback_data="menu:task"),
        types.InlineKeyboardButton("Голосование", callback_data="menu:vote_panel"),
        types.InlineKeyboardButton("Старт недели (админ)", callback_data="menu:lock_week"),
    )
    return kb


def format_rating(db: dict) -> str:
    players = db.get("players", {})
    if not players:
        return "<b>ТрЕшХаУс</b>\nПока никого нет. Нажми «Вписать/сменить имя»."
    ordered = sorted(
        players.items(),
        key=lambda kv: (int(bool(kv[1].get("zero"))), -float(kv[1].get("score", 0))),
    )
    lines = ["<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>"]
    for i, (_, p) in enumerate(ordered, start=1):
        status = "тест пройден" if p.get("quiz_done") else "ждёт тест"
        lines.append(
            f"{i}. <b>{html.escape(p.get('name', 'Игрок'))}</b> — "
            f"{p.get('score', 0)} балл. ({level_name(p)}, {status})"
        )
    return "\n".join(lines)


def start_vote_for_chat(db: dict, chat_id: str) -> tuple[bool, str]:
    chat = db["chats"].setdefault(chat_id, {"roster_locked": True, "vote": None})
    players = db.get("players", {})
    if len(players) < 2:
        return False, "Нужно минимум 2 игрока, чтобы запустить голосование."
    now = int(time.time())
    chat["roster_locked"] = True
    chat["vote"] = {
        "active": True,
        "started_at": now,
        "ends_at": now + WEEK_SECONDS,
        "topic": "Еженедельное голосование на вылет",
        "ballots": {},  # voter_uid -> target_uid
    }
    return True, "Еженедельное голосование открыто на 7 дней!"


def vote_kb(db: dict, chat_id: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    players = db.get("players", {})
    for uid, p in players.items():
        kb.add(
            types.InlineKeyboardButton(
                f"Голос за: {p.get('name', 'Игрок')}",
                callback_data=f"cast:{chat_id}:{uid}",
            )
        )
    kb.add(
        types.InlineKeyboardButton("Итоги", callback_data=f"vresult:{chat_id}"),
        types.InlineKeyboardButton("Закрыть раунд", callback_data=f"vclose:{chat_id}"),
    )
    return kb


def format_vote_results(db: dict, chat_id: str) -> str:
    chat = db.get("chats", {}).get(chat_id) or {}
    vote = chat.get("vote")
    if not vote:
        return "Голосований пока не было."
    players = db.get("players", {})
    counts = {}
    for target_uid in vote.get("ballots", {}).values():
        counts[target_uid] = counts.get(target_uid, 0) + 1
    lines = [
        f"<b>{html.escape(vote.get('topic', 'Голосование'))}</b>",
        f"Статус: {'идёт' if vote.get('active') else 'завершено'}",
        f"Голосов подано: {len(vote.get('ballots', {}))}",
    ]
    if not counts:
        lines.append("Пока никто не проголосовал.")
    else:
        for uid, cnt in sorted(counts.items(), key=lambda kv: -kv[1]):
            name = players.get(uid, {}).get("name", uid)
            lines.append(f"• {html.escape(name)}: {cnt}")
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


def send_quiz_question(chat_id: int, uid: str, q_idx: int) -> None:
    question, options, _, _ = ONBOARDING_QUIZ[q_idx]
    kb = types.InlineKeyboardMarkup(row_width=1)
    for i, opt in enumerate(options):
        kb.add(types.InlineKeyboardButton(opt, callback_data=f"qans:{uid}:{q_idx}:{i}"))
    bot.send_message(
        chat_id,
        f"<b>Входной тест ({q_idx + 1}/{len(ONBOARDING_QUIZ)})</b>\n{html.escape(question)}",
        reply_markup=kb,
    )


@bot.message_handler(commands=["start", "game", "menu"])
def cmd_start(message):
    bot.send_message(
        message.chat.id,
        "<b>Мини-игра ТрЕшХаУс</b>\n"
        "1. Впиши своё имя.\n"
        "2. Пройди тест (обязательно для новых игроков).\n"
        "3. После сбора состава запускается голосование раз в неделю.",
        reply_markup=main_menu_kb(),
    )


def prompt_for_name(chat_id: int, user_id: int) -> None:
    msg = bot.send_message(
        chat_id,
        "Напиши в ответ своё имя (как показывать тебя в игре и рейтинге):",
    )
    bot.register_next_step_handler(msg, save_player_name, str(user_id))


def save_player_name(message, uid: str) -> None:
    if str(message.from_user.id) != uid:
        return
    name = (message.text or "").strip()[:40]
    if not name or name.startswith("/"):
        bot.reply_to(message, "Имя не должно быть пустым или начинаться с /. Нажми кнопку ещё раз.", reply_markup=main_menu_kb())
        return
    with DB_LOCK:
        db = load_db()
        player = db["players"].setdefault(
            uid,
            {
                "name": name,
                "username": message.from_user.username or "",
                "score": 0,
                "zero": False,
                "quiz_done": False,
                "quiz_score": 0,
            },
        )
        player["name"] = name
        player["username"] = message.from_user.username or ""
        locked = any(c.get("roster_locked") for c in db["chats"].values())
        save_db(db)

    extra = " Состав уже стартовал — пройди тест новичка, чтобы закрепиться." if locked and not player.get("quiz_done") else ""
    bot.reply_to(
        message,
        f"Записал тебя как <b>{html.escape(name)}</b>.{extra}",
        reply_markup=main_menu_kb(),
    )


@bot.callback_query_handler(func=lambda call: True)
def on_callback(call):
    data = call.data or ""
    uid = str(call.from_user.id)
    chat_id = str(call.message.chat.id)

    if data == "menu:name":
        bot.answer_callback_query(call.id)
        prompt_for_name(call.message.chat.id, call.from_user.id)
        return

    if data == "menu:quiz":
        with DB_LOCK:
            db = load_db()
            if uid not in db["players"]:
                bot.answer_callback_query(call.id, "Сначала впиши имя", show_alert=True)
                prompt_for_name(call.message.chat.id, call.from_user.id)
                return
            db["quiz_progress"][uid] = {"index": 0, "score": 0}
            save_db(db)
        bot.answer_callback_query(call.id)
        send_quiz_question(call.message.chat.id, uid, 0)
        return

    if data.startswith("qans:"):
        _, target_uid, q_idx_s, choice_s = data.split(":")
        if uid != target_uid:
            bot.answer_callback_query(call.id, "Это тест другого игрока", show_alert=True)
            return
        q_idx = int(q_idx_s)
        choice = int(choice_s)
        _, _, correct_idx, pts = ONBOARDING_QUIZ[q_idx]

        with DB_LOCK:
            db = load_db()
            prog = db["quiz_progress"].get(uid)
            if not prog or prog["index"] != q_idx:
                bot.answer_callback_query(call.id, "Вопрос уже закрыт")
                return
            if choice == correct_idx:
                prog["score"] += pts
                feedback = f"Верно (+{pts})"
            else:
                feedback = "Мимо"
            prog["index"] += 1
            next_idx = prog["index"]

            if next_idx < len(ONBOARDING_QUIZ):
                save_db(db)
                bot.answer_callback_query(call.id, feedback)
                send_quiz_question(call.message.chat.id, uid, next_idx)
            else:
                total_pts = prog.pop("score")
                db["quiz_progress"].pop(uid, None)
                p = db["players"].setdefault(
                    uid,
                    {"name": call.from_user.first_name or "Игрок", "score": 0, "zero": False},
                )
                p["quiz_done"] = True
                p["quiz_score"] = total_pts
                p["score"] = p.get("score", 0) + total_pts
                save_db(db)
                bot.answer_callback_query(call.id, feedback)
                bot.send_message(
                    call.message.chat.id,
                    f"Тест завершён! Начислено <b>+{total_pts}</b> балл. Итого: <b>{p['score']}</b>.",
                    reply_markup=main_menu_kb(),
                )
        return

    if data == "menu:rating":
        with DB_LOCK:
            db = load_db()
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, format_rating(db), reply_markup=main_menu_kb())
        return

    if data == "menu:task":
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            f"Задание: <b>{html.escape(random.choice(TASKS))}</b>",
            reply_markup=main_menu_kb(),
        )
        return

    if data == "menu:lock_week":
        if not is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Только для админа", show_alert=True)
            return
        with DB_LOCK:
            db = load_db()
            ok, text = start_vote_for_chat(db, chat_id)
            save_db(db)
            kb = vote_kb(db, chat_id) if ok else main_menu_kb()
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, text, reply_markup=kb)
        return

    if data == "menu:vote_panel":
        with DB_LOCK:
            db = load_db()
            chat = db["chats"].get(chat_id) or {}
            vote = chat.get("vote")
            if not vote or not vote.get("active"):
                bot.answer_callback_query(call.id, "Сейчас нет активного голосования", show_alert=True)
                return
            kb = vote_kb(db, chat_id)
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "Выбери участника для голосования:", reply_markup=kb)
        return

    if data.startswith("cast:"):
        _, v_chat_id, target_uid = data.split(":")
        with DB_LOCK:
            db = load_db()
            chat = db["chats"].get(v_chat_id) or {}
            vote = chat.get("vote")
            if not vote or not vote.get("active"):
                bot.answer_callback_query(call.id, "Голосование закрыто", show_alert=True)
                return
            if int(time.time()) >= vote.get("ends_at", 0):
                vote["active"] = False
                save_db(db)
                bot.answer_callback_query(call.id, "Неделя прошла, голосование закрыто", show_alert=True)
                return
            vote["ballots"][uid] = target_uid
            target_name = db["players"].get(target_uid, {}).get("name", "Игрок")
            save_db(db)
        bot.answer_callback_query(call.id, f"Голос за {target_name} учтён")
        return

    if data.startswith("vresult:"):
        _, v_chat_id = data.split(":")
        with DB_LOCK:
            db = load_db()
            text = format_vote_results(db, v_chat_id)
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, text)
        return

    if data.startswith("vclose:"):
        if not is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Только для админа", show_alert=True)
            return
        _, v_chat_id = data.split(":")
        with DB_LOCK:
            db = load_db()
            vote = (db["chats"].get(v_chat_id) or {}).get("vote")
            if vote:
                vote["active"] = False
                save_db(db)
            text = format_vote_results(db, v_chat_id)
        bot.answer_callback_query(call.id, "Раунд закрыт")
        bot.send_message(call.message.chat.id, text, reply_markup=main_menu_kb())
        return


if __name__ == "__main__":
    start_health_server()
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
