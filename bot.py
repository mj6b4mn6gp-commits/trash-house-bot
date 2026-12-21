import datetime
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

ADMIN_IDS = {x.strip() for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
GROUP_CHAT_ID = os.environ.get("GROUP_CHAT_ID", "").strip()

DB_FILE = "db.json"
DB_LOCK = threading.Lock()
WEEK_SECONDS = 7 * 24 * 60 * 60
TASK_HOUR = 9  # 09:00 — время раздачи заданий

# ============ ТЕСТ (25 вопросов, self-report) ============
QUIZ_QUESTIONS = [
    ("Вы юзали?", 3),
    ("У вас был секс на улице?", 1),
    ("Ночевали на улице?", 2),
    ("Лежали в наркологичке?", 5),
    ("Побывали в реанимации?", 5),
    ("Избивали толпой?", 4),
    ("Лежали в дурке?", 5),
    ("Делали аборт?", 3),
    ("Задолженности банкам больше 200к?", 4),
    ("Административка/уголовка?", 4),
    ("Угоняли чужую машину или байк (даже «просто покататься»)?", 4),
    ("Приходилось убегать от полиции / ППС или прятаться в кустах/подъездах, чтобы не приняли?", 2),
    ("Пили непитьевой алкоголь или суррогаты (одеколон, боярышник, незамерзайку, антисептик)?", 4),
    ("Просыпались в незнакомом городе или на другом конце страны, вообще не понимая, как там оказались?", 3),
    ("Бывало, что вас выгоняли из дома и приходилось жить у случайных людей или на хатах?", 3),
    ("Приходилось воровать еду из магазинов, чтобы не умереть с голоду?", 3),
    ("Спускали все деньги (или последние накопления) в ставках, казино или на крипте за одну ночь?", 3),
    ("Попадали в отделение полиции в наручниках (или в обезьянник)?", 3),
    ("Спали с человеком за деньги, дозу, еду или ради того, чтобы было где переночевать?", 4),
    ("Разбивали чужое имущество (витрины, машины, двери в подъезде) по приколу или в порыве злости?", 2),
    ("Занимались селфхармом (резали, жгли себя) или пытались свести счеты с жизнью?", 5),
    ("Были у вас серьезные приводы к коллекторам — караулили у двери или разрисовывали подъезд?", 4),
    ("Приходилось продавать свои вещи (технику, одежду, подарки близких) в ломбард или барыгам за бесценок?", 2),
    ("Занимались сексом в общественных местах (туалет в клубе, подъезд, кинотеатр, транспорт)?", 1),
    ("Срывали чье-то мероприятие (свадьбу, похороны, выпускной) так, что выводили с охраной?", 2),
]
QUIZ_MAX = sum(p for _, p in QUIZ_QUESTIONS)  # 81

QUIZ_TITLES = [
    (10,  "🐣 Домашний пирожочек",
          "Ты вообще случайно сюда зашёл. Для тебя трэш — забыть пакет на кассе или лечь спать после двух ночи."),
    (25,  "🎒 Юный авантюрист",
          "Пару раз жизнь помотала, есть что вспомнить на вписке, но в целом всё культурно и без криминала."),
    (45,  "🍺 Ветеран вписок",
          "Уважаемый человек на районе. Местами было страшно, местами стыдно, но зато какой лор!"),
    (65,  "👑 Мастер ТрЕшХаУсА",
          "Тебе давно пора заводить свой канал и собирать донаты. Удивительно, что ты до сих пор на свободе и в здравом уме."),
    (999, "🔥 Легенда, выживший вопреки",
          "Ты прошёл эту игру на ультра-харде. Срочно надиктовывай биографию, пока не забыл."),
]

def get_title(score):
    for threshold, name, desc in QUIZ_TITLES:
        if score <= threshold:
            return name, desc
    return QUIZ_TITLES[-1][1], QUIZ_TITLES[-1][2]

# ============ ТРЕШ-ЗАДАНИЯ ============
TASKS = [
    ("Набухаться в хлам до состояния «не помню как меня зовут»", "drunk"),
    ("Разуться на проезжей части и пройти 100 метров босиком по дороге", "shoes_road"),
    ("Разрисовать лицо маркером в стиле собаки и ходить так весь день", "dogface"),
    ("Стать квадробером: час на четвереньках, лай на прохожих", "quadro"),
    ("Уснуть на улице на лавочке — селфи после пробуждения", "sleep_street"),
    ("Прыгнуть в фонтан или реку одетым", "fountain"),
    ("Намазаться грязью и зайти в магазин", "mud"),
    ("Обриться налысо", "shave"),
    ("Покрасить волосы в ядовитый цвет", "dye"),
    ("Просить милостыню у метро 15 минут в образе бомжа", "beggar"),
    ("Залезть на крышу и сфоткаться оттуда", "roof"),
    ("Прийти на работу/учёбу в домашних тапках и халате", "slippers"),
    ("Выпить литр пива или бутылку водки залпом за 60 секунд", "chug"),
    ("Съесть сырую луковицу целиком без воды", "onion"),
    ("Съесть 5 лимонов подряд без сахара", "lemon"),
    ("Позвонить бывшему/бывшей в 3 часа ночи и признаться в любви", "excall"),
    ("Разослать всем контактам «я тебя люблю» ночью", "spam"),
    ("Спеть гимн России в полный голос на площади/в метро", "anthem"),
    ("Сделать «тату» маркером на лице", "tattoo"),
    ("Устроить бой подушками с незнакомцами на улице", "pillow"),
    ("Притвориться пьяным и упасть на улице", "drunk_act"),
    ("Заказать в кафе только стакан воды и сидеть 2 часа", "cafe"),
    ("Спеть «Кукла колдуна» в караоке трезвым в 10 утра", "karaoke"),
    ("Пойти в магазин в пижаме и без обуви", "pajama_store"),
    ("Крикнуть «ААААА» в полный голос в лесу/парке 10 секунд", "scream"),
    ("Провести час в образе деда: борода из ваты, клюка", "grandpa"),
    ("Провести час с табличкой «Обниму бесплатно» на улице", "hug"),
    ("Попросить незнакомца взять тебя на руки", "lift"),
    ("Спеть частушки в полный голос в магазине", "chastushka"),
    ("Сделать селфи с 5 незнакомцами за 10 минут", "selfie5"),
]

def task_image(seed):
    return f"https://picsum.photos/seed/{seed}/800/600"

# ============ БАЗА ============
DEFAULT_DB = {
    "players": {},       # uid -> {name, username, score, zero, quiz_done, quiz_score, eliminated, last_task_date, current_task}
    "quiz_progress": {}, # uid -> {index, score}
    "chats": {},         # chat_id -> {roster_locked, vote: {active, ends_at, topic, ballots}}
    "proofs": {},        # proof_id -> {uid, task, date, status, yes, no, voters, group_chat_id, group_message_id}
    "counters": {"proof": 0},
}

def save_db(data):
    tmp = f"{DB_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DB_FILE)

def load_db():
    if not os.path.exists(DB_FILE):
        data = json.loads(json.dumps(DEFAULT_DB))
        save_db(data)
        return data
    with open(DB_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    for k, v in DEFAULT_DB.items():
        data.setdefault(k, json.loads(json.dumps(v)))
    return data

def is_admin(user_id):
    return not ADMIN_IDS or str(user_id) in ADMIN_IDS

def level_name(p):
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

def alive_count(db):
    return sum(1 for p in db.get("players", {}).values() if not p.get("eliminated"))

def vote_threshold(db):
    return max(1, alive_count(db) // 2 + 1)

def main_menu_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("Вписать/сменить имя", callback_data="menu:name"),
        types.InlineKeyboardButton("Тест новичка", callback_data="menu:quiz"),
        types.InlineKeyboardButton("Рейтинг", callback_data="menu:rating"),
        types.InlineKeyboardButton("Моё задание", callback_data="menu:mytask"),
        types.InlineKeyboardButton("Все задания", callback_data="menu:alltasks"),
        types.InlineKeyboardButton("Сдать пруф", callback_data="menu:submit"),
        types.InlineKeyboardButton("Голосование на вылет", callback_data="menu:vote_panel"),
        types.InlineKeyboardButton("Старт недели (админ)", callback_data="menu:lock_week"),
    )
    return kb

def format_rating(db):
    players = db.get("players", {})
    if not players:
        return "<b>ТрЕшХаУс</b>\nПока никого нет."
    ordered = sorted(players.items(),
                     key=lambda kv: (bool(kv[1].get("eliminated")), -float(kv[1].get("score", 0))))
    lines = ["<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>"]
    for i, (_, p) in enumerate(ordered, start=1):
        status = "тест пройден" if p.get("quiz_done") else "ждёт тест"
        elim = " ☠️ ВЫГНАН" if p.get("eliminated") else ""
        lines.append(f"{i}. <b>{html.escape(p.get('name', 'Игрок'))}</b> — "
                     f"{p.get('score', 0)} балл. ({level_name(p)}, {status}){elim}")
    return "\n".join(lines)

# ============ Еженедельное голосование на вылет ============
def start_vote_for_chat(db, chat_id):
    chat = db["chats"].setdefault(chat_id, {"roster_locked": True, "vote": None})
    alive = {u: p for u, p in db.get("players", {}).items() if not p.get("eliminated")}
    if len(alive) < 2:
        return False, "Нужно минимум 2 живых игрока."
    now = int(time.time())
    chat["roster_locked"] = True
    chat["vote"] = {"active": True, "started_at": now, "ends_at": now + WEEK_SECONDS,
                    "topic": "Еженедельное голосование на вылет", "ballots": {}}
    return True, "Еженедельное голосование открыто на 7 дней!"

def vote_kb(db, chat_id):
    kb = types.InlineKeyboardMarkup(row_width=1)
    for uid, p in db.get("players", {}).items():
        if p.get("eliminated"):
            continue
        kb.add(types.InlineKeyboardButton(
            f"Голос за: {p.get('name', 'Игрок')}",
            callback_data=f"cast:{chat_id}:{uid}",
        ))
    kb.add(types.InlineKeyboardButton("Итоги", callback_data=f"vresult:{chat_id}"),
           types.InlineKeyboardButton("Закрыть раунд", callback_data=f"vclose:{chat_id}"))
    return kb

def format_vote_results(db, chat_id):
    vote = (db.get("chats", {}).get(chat_id) or {}).get("vote")
    if not vote:
        return "Голосований пока не было."
    players = db.get("players", {})
    counts = {}
    for target in vote.get("ballots", {}).values():
        counts[target] = counts.get(target, 0) + 1
    lines = [f"<b>{html.escape(vote.get('topic', 'Голосование'))}</b>",
             f"Статус: {'идёт' if vote.get('active') else 'завершено'}",
             f"Голосов: {len(vote.get('ballots', {}))}"]
    if not counts:
        lines.append("Пока никто не проголосовал.")
    else:
        for uid, cnt in sorted(counts.items(), key=lambda kv: -kv[1]):
            name = players.get(uid, {}).get("name", uid)
            lines.append(f"• {html.escape(name)}: {cnt}")
    return "\n".join(lines)

# ============ HTTP health ============
def start_health_server():
    port = int(os.environ.get("PORT", "10000"))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
        def log_message(self, *a):
            return
    server = HTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ============ ТЕСТ ============
def send_quiz_question(chat_id, uid, q_idx):
    q_text, pts = QUIZ_QUESTIONS[q_idx]
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Да", callback_data=f"qans:{uid}:{q_idx}:1"),
        types.InlineKeyboardButton("❌ Нет", callback_data=f"qans:{uid}:{q_idx}:0"),
    )
    bot.send_message(
        chat_id,
        f"<b>Вопрос {q_idx + 1}/{len(QUIZ_QUESTIONS)}</b>\n\n"
        f"{html.escape(q_text)}\n\n💰 За «Да»: <b>{pts}</b>",
        reply_markup=kb,
    )

# ============ Ежедневная раздача + авто-выгон ============
def process_expired_votes(db):
    now = int(time.time())
    out = []
    for chat_id, chat in db["chats"].items():
        vote = chat.get("vote")
        if not vote or not vote.get("active"):
            continue
        if now < vote.get("ends_at", 0):
            continue
        vote["active"] = False
        ballots = vote.get("ballots", {})
        if ballots:
            counts = {}
            for t in ballots.values():
                counts[t] = counts.get(t, 0) + 1
            victim = max(counts, key=counts.get)
            if victim in db["players"] and not db["players"][victim].get("eliminated"):
                db["players"][victim]["eliminated"] = True
                out.append((chat_id, victim, db["players"][victim].get("name", victim)))
    return out

def assign_daily_tasks_loop():
    while True:
        try:
            now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
            today = now.date().isoformat()
            eliminations = []
            to_send = []

            with DB_LOCK:
                db = load_db()
                eliminations = process_expired_votes(db)
                if now.hour >= TASK_HOUR:
                    for uid, p in db["players"].items():
                        if p.get("eliminated"):
                            continue
                        if p.get("last_task_date") == today:
                            continue
                        task_text, seed = random.choice(TASKS)
                        image = task_image(seed)
                        p["current_task"] = {"date": today, "task": task_text,
                                             "image": image, "status": "pending", "proof_id": None}
                        p["last_task_date"] = today
                        to_send.append((uid, task_text, image))
                save_db(db)

            for chat_id, victim_uid, name in eliminations:
                try:
                    bot.send_photo(chat_id, task_image(f"elim_{victim_uid}"),
                                   caption=f"☠️ <b>Еженедельное выбывание</b>\n\nИгрок <b>{html.escape(name)}</b> покидает игру.")
                except Exception as e:
                    print(f"[ELIM] {e}")

            for uid, task_text, image in to_send:
                try:
                    bot.send_photo(
                        chat_id=int(uid), photo=image,
                        caption=(f"🎯 <b>Треш-задание на сегодня</b>\n\n"
                                 f"{html.escape(task_text)}\n\n"
                                 f"📸 Когда выполнишь — пришли фото/видео-пруф <b>в этот чат</b>.\n"
                                 f"Пруф попадёт в беседу, все проголосуют 👍/👎."),
                    )
                except Exception as e:
                    print(f"[TASK] {uid}: {e}")
        except Exception as e:
            print(f"[LOOP] {e}")
        time.sleep(300)

# ============ Пруф ============
def proof_target_chat(fallback_chat):
    if GROUP_CHAT_ID:
        return GROUP_CHAT_ID
    if ADMIN_IDS:
        return next(iter(ADMIN_IDS))
    return fallback_chat

@bot.message_handler(content_types=["photo", "video"])
def handle_media(message):
    if message.chat.type != "private":
        return
    uid = str(message.from_user.id)

    with DB_LOCK:
        db = load_db()
        p = db["players"].get(uid)
        if not p or not p.get("current_task"):
            bot.reply_to(message, "У тебя нет задания на сегодня.")
            return
        ct = p["current_task"]
        if ct.get("status") != "pending":
            bot.reply_to(message, f"Задание уже в статусе «{ct['status']}».")
            return

        if message.photo:
            file_id = message.photo[-1].file_id
            ptype = "photo"
        else:
            file_id = message.video.file_id
            ptype = "video"

        db["counters"]["proof"] += 1
        proof_id = f"p{db['counters']['proof']}"
        db["proofs"][proof_id] = {
            "uid": uid, "task": ct["task"], "date": ct["date"],
            "status": "voting", "yes": 0, "no": 0, "voters": {},
            "group_chat_id": str(proof_target_chat(message.chat.id)),
            "group_message_id": None,
        }
        ct["status"] = "voting"
        ct["proof_id"] = proof_id
        save_db(db)

    target_chat = proof_target_chat(message.chat.id)
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("👍 Выполнено", callback_data=f"pv:1:{proof_id}"),
        types.InlineKeyboardButton("👎 Не верю", callback_data=f"pv:0:{proof_id}"),
    )
    caption = (f"📣 <b>{html.escape(p.get('name', 'Игрок'))}</b> сдаёт задание:\n\n"
               f"🎯 {html.escape(ct['task'])}\n\nГолосуем 👍 / 👎")
    try:
        if ptype == "photo":
            sent = bot.send_photo(target_chat, file_id, caption=caption, reply_markup=kb)
        else:
            sent = bot.send_video(target_chat, file_id, caption=caption, reply_markup=kb)
        with DB_LOCK:
            db2 = load_db()
            if proof_id in db2["proofs"]:
                db2["proofs"][proof_id]["group_message_id"] = sent.message_id
                save_db(db2)
        bot.reply_to(message, "✅ Пруф отправлен в беседу на голосование!")
    except Exception as e:
        print(f"[PROOF] {e}")
        bot.reply_to(message, f"⚠️ Не смог отправить в беседу: {e}")

# ============ Имя ============
def prompt_for_name(chat_id, user_id):
    msg = bot.send_message(chat_id, "Напиши в ответ своё имя:")
    bot.register_next_step_handler(msg, save_player_name, str(user_id))

def save_player_name(message, uid):
    if str(message.from_user.id) != uid:
        return
    name = (message.text or "").strip()[:40]
    if not name or name.startswith("/"):
        bot.reply_to(message, "Имя не должно быть пустым.", reply_markup=main_menu_kb())
        return
    with DB_LOCK:
        db = load_db()
        player = db["players"].setdefault(uid, {
            "name": name, "username": message.from_user.username or "",
            "score": 0, "zero": False, "quiz_done": False, "quiz_score": 0,
            "eliminated": False, "last_task_date": None, "current_task": None,
        })
        player["name"] = name
        player["username"] = message.from_user.username or ""
        save_db(db)
    bot.reply_to(message, f"Записал тебя как <b>{html.escape(name)}</b>.", reply_markup=main_menu_kb())

# ============ КОМАНДЫ ============
@bot.message_handler(commands=["start", "game", "menu"])
def cmd_start(message):
    bot.send_photo(
        message.chat.id, task_image("trashhouse"),
        caption=("<b>Мини-игра ТрЕшХаУс</b>\n\n"
                 "1. Впиши своё имя.\n"
                 "2. Пройди тест новичка (25 вопросов, баллы за «да»).\n"
                 "3. Каждый день в 09:00 приходит треш-задание с картинкой.\n"
                 "4. Выполнил → шли фото/видео-пруф боту в личку → беседа голосует 👍/👎.\n"
                 "5. Раз в неделю — голосование на вылет."),
        reply_markup=main_menu_kb(),
    )

@bot.message_handler(commands=["mytask"])
def cmd_mytask(message):
    uid = str(message.from_user.id)
    with DB_LOCK:
        db = load_db()
        p = db["players"].get(uid)
        if not p or not p.get("current_task"):
            bot.send_message(message.chat.id, "Задания пока нет.")
            return
        ct = p["current_task"]
    status_map = {"pending": "⏳ ожидает", "voting": "🗳 на голосовании",
                  "done": "✅ засчитано", "failed": "❌ провалено"}
    caption = (f"📅 <b>Задание на {ct['date']}</b>\n\n{html.escape(ct['task'])}\n\n"
               f"Статус: {status_map.get(ct['status'], ct['status'])}")
    bot.send_photo(message.chat.id, ct["image"], caption=caption)

@bot.message_handler(commands=["alltasks"])
def cmd_alltasks(message):
    with DB_LOCK:
        db = load_db()
        players = db.get("players", {})
    if not players:
        bot.send_message(message.chat.id, "Участников нет.")
        return
    ordered = sorted(players.items(), key=lambda kv: -float(kv[1].get("score", 0)))
    for uid, p in ordered:
        if p.get("eliminated"):
            continue
        name = html.escape(p.get("name", f"id{uid}"))
        score = p.get("score", 0)
        ct = p.get("current_task")
        if ct:
            s = {"pending": "⏳", "voting": "🗳", "done": "✅", "failed": "❌"}.get(ct["status"], ct["status"])
            caption = (f"👤 <b>{name}</b>  ·  очки: <b>{score}</b>\n"
                       f"📅 {ct['date']}\n🎯 {html.escape(ct['task'])}\nСтатус: {s}")
            try:
                bot.send_photo(message.chat.id, ct["image"], caption=caption)
            except Exception:
                bot.send_message(message.chat.id, caption)
        else:
            bot.send_message(message.chat.id, f"👤 <b>{name}</b> · очки: <b>{score}</b> · задания нет")

# ============ CALLBACKS ============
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
        bot.send_photo(call.message.chat.id, task_image("quiz"),
                       caption="📋 <b>Тест новичка</b>\n\nОтвечай честно. За «Да» — баллы.")
        send_quiz_question(call.message.chat.id, uid, 0)
        return

    if data.startswith("qans:"):
        _, target_uid, q_idx_s, choice_s = data.split(":")
        if uid != target_uid:
            bot.answer_callback_query(call.id, "Это тест другого игрока", show_alert=True)
            return
        q_idx, choice = int(q_idx_s), int(choice_s)
        _, pts = QUIZ_QUESTIONS[q_idx]
        with DB_LOCK:
            db = load_db()
            prog = db["quiz_progress"].get(uid)
            if not prog or prog["index"] != q_idx:
                bot.answer_callback_query(call.id, "Вопрос уже закрыт")
                return
            if choice == 1:
                prog["score"] += pts
                feedback = f"Да (+{pts})"
            else:
                feedback = "Нет (0)"
            prog["index"] += 1
            next_idx = prog["index"]
            if next_idx < len(QUIZ_QUESTIONS):
                save_db(db)
                bot.answer_callback_query(call.id, feedback)
                send_quiz_question(call.message.chat.id, uid, next_idx)
            else:
                total_pts = prog.pop("score")
                db["quiz_progress"].pop(uid, None)
                p = db["players"].setdefault(uid, {
                    "name": call.from_user.first_name or "Игрок", "score": 0, "zero": False,
                    "quiz_done": False, "quiz_score": 0, "eliminated": False,
                    "last_task_date": None, "current_task": None,
                })
                p["quiz_done"] = True
                p["quiz_score"] = total_pts
                p["score"] = p.get("score", 0) + total_pts
                save_db(db)
                title, desc = get_title(total_pts)
                bot.answer_callback_query(call.id, feedback)
                bot.send_photo(call.message.chat.id, task_image(f"quiz_{total_pts}"),
                               caption=(f"🏁 <b>Тест пройден!</b>\n\n"
                                        f"Результат: <b>{total_pts}</b> баллов (макс {QUIZ_MAX})\n"
                                        f"Титул: <b>{title}</b>\n\n{desc}\n\n"
                                        f"🔥 Задания приходят каждый день в 09:00."),
                               reply_markup=main_menu_kb())
        return

    if data == "menu:rating":
        with DB_LOCK:
            db = load_db()
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, format_rating(db), reply_markup=main_menu_kb())
        return

    if data == "menu:mytask":
        bot.answer_callback_query(call.id)
        with DB_LOCK:
            db = load_db()
            p = db["players"].get(uid)
            if not p or not p.get("current_task"):
                bot.send_message(call.message.chat.id, "Задания пока нет.")
                return
            ct = p["current_task"]
        status_map = {"pending": "⏳ ожидает", "voting": "🗳 на голосовании",
                      "done": "✅ засчитано", "failed": "❌ провалено"}
        caption = (f"📅 <b>Задание на {ct['date']}</b>\n\n{html.escape(ct['task'])}\n\n"
                   f"Статус: {status_map.get(ct['status'], ct['status'])}")
        bot.send_photo(call.message.chat.id, ct["image"], caption=caption)
        return

    if data == "menu:alltasks":
        bot.answer_callback_query(call.id)
        cmd_alltasks(call.message)
        return

    if data == "menu:submit":
        bot.answer_callback_query(call.id)
        with DB_LOCK:
            db = load_db()
            p = db["players"].get(uid)
            if not p or not p.get("current_task"):
                bot.send_message(call.message.chat.id, "У тебя нет задания.")
                return
            if p["current_task"]["status"] != "pending":
                bot.send_message(call.message.chat.id, f"Уже в статусе «{p['current_task']['status']}».")
                return
        try:
            bot.send_message(int(uid), "📤 Отправь фото или видео-пруф одним сообщением в этот чат.")
            if str(call.message.chat.id) != str(uid):
                bot.send_message(call.message.chat.id, "📩 Написал тебе в личку.")
        except Exception:
            bot.send_message(call.message.chat.id, "⚠️ Не могу написать в личку. Открой бота и нажми /start.")
        return

    if data.startswith("pv:"):
        _, vote_s, proof_id = data.split(":")
        vote = int(vote_s)
        with DB_LOCK:
            db = load_db()
            proof = db["proofs"].get(proof_id)
            if not proof:
                bot.answer_callback_query(call.id, "Пруф не найден", show_alert=True)
                return
            if proof["status"] != "voting":
                bot.answer_callback_query(call.id, "Голосование уже закрыто", show_alert=True)
                return
            if proof["uid"] == uid:
                bot.answer_callback_query(call.id, "Нельзя голосовать за себя 🙂", show_alert=True)
                return
            if uid in proof["voters"]:
                bot.answer_callback_query(call.id, "Уже голосовал(а)", show_alert=True)
                return
            proof["voters"][uid] = vote
            if vote == 1:
                proof["yes"] += 1
            else:
                proof["no"] += 1
            threshold = vote_threshold(db)
            total = proof["yes"] + proof["no"]
            passed = False
            if total >= threshold:
                passed = proof["yes"] > proof["no"]
                proof["status"] = "passed" if passed else "failed"
                p = db["players"].get(proof["uid"])
                if p and p.get("current_task") and p["current_task"].get("proof_id") == proof_id:
                    p["current_task"]["status"] = "done" if passed else "failed"
                if passed and p:
                    p["score"] = p.get("score", 0) + 2
            save_db(db)
        if passed:
            bot.answer_callback_query(call.id, "✅ Засчитано! +2 очка")
            try:
                bot.send_message(proof["group_chat_id"],
                                 f"<b>Итог голосования:</b> ✅ Выполнено\n"
                                 f"👍 {proof['yes']}  |  👎 {proof['no']}  (порог {threshold})\n+2 очка")
            except Exception as e:
                print(f"[VOTE RESULT] {e}")
        else:
            bot.answer_callback_query(call.id, f"Голос учтён (👍{proof['yes']} 👎{proof['no']})")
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
            vote = (db["chats"].get(chat_id) or {}).get("vote")
            if not vote or not vote.get("active"):
                bot.answer_callback_query(call.id, "Сейчас нет активного голосования", show_alert=True)
                return
            kb = vote_kb(db, chat_id)
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "Выбери участника:", reply_markup=kb)
        return

    if data.startswith("cast:"):
        _, v_chat_id, target_uid = data.split(":")
        with DB_LOCK:
            db = load_db()
            vote = (db["chats"].get(v_chat_id) or {}).get("vote")
            if not vote or not vote.get("active"):
                bot.answer_callback_query(call.id, "Голосование закрыто", show_alert=True)
                return
            if int(time.time()) >= vote.get("ends_at", 0):
                vote["active"] = False
                save_db(db)
                bot.answer_callback_query(call.id, "Неделя прошла", show_alert=True)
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
                ballots = vote.get("ballots", {})
                if ballots:
                    counts = {}
                    for t in ballots.values():
                        counts[t] = counts.get(t, 0) + 1
                    victim = max(counts, key=counts.get)
                    if victim in db["players"] and not db["players"][victim].get("eliminated"):
                        db["players"][victim]["eliminated"] = True
                save_db(db)
            text = format_vote_results(db, v_chat_id)
        bot.answer_callback_query(call.id, "Раунд закрыт")
        bot.send_message(call.message.chat.id, text, reply_markup=main_menu_kb())
        return

# ============ СТАРТ ============
if __name__ == "__main__":
    start_health_server()
    threading.Thread(target=assign_daily_tasks_loop, daemon=True).start()
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
