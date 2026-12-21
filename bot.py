import asyncio
import json
import os
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import (
Message,
CallbackQuery,
InlineKeyboardMarkup,
InlineKeyboardButton,
)

TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬ_ТОКЕН_ОТ_BOTFATHER")
DB_FILE = "trash_house_db.json"

QUESTIONS = [
("1. Вы юзали?", 3),
("2. Секс на улице?", 1),
("3. Ночевали на улице?", 2),
("4. Наркологичка?", 5),
("5. Реанимация?", 5),
("6. Избивали толпой?", 4),
("7. Лежали в дурке?", 5),
("8. Делали аборт?", 3),
("9. Долги > 200к?", 4),
("10. Административка / уголовка?", 4),
("11. Угоняли машину или байк?", 4),
("12. Убегали от полиции / ППС?", 2),
("13. Пили суррогаты?", 4),
("14. Просыпались в незнакомом городе?", 3),
("15. Выгоняли из дома / жили на хатах?", 3),
("16. Воровали еду из магазинов?", 3),
("17. Ставки / казино / крипта?", 3),
("18. Попадали в отделение / обезьянник?", 3),
("19. Секс за деньги / дозу / еду?", 4),
("20. Разбивали чужое имущество?", 2),
("21. Занимались селфхармом?", 5),
("22. Коллекторы?", 4),
("23. Ломбард / барыги?", 2),
("24. Секс в общественных местах?", 1),
("25. Срывали мероприятие с охраной?", 2),
]

SECRETS = [
"Сделай комплимент тому, кого хочешь отправить в чёрный мешок.",
"Скажи тост без единого слова-паразита.",
"15-секундный монолог про свой «нулевой уровень».",
"Предложи обмен баллами любому игроку в чате.",
"Отвечай в беседе как строгий ревизор до конца раунда.",
]

DEFAULT_DB = {
"players": {
"Никита": {"score": 62, "zero": False},
"Аня": {"score": 41, "zero": False},
"Влад": {"score": 41, "zero": False},
"Вика": {"score": 35, "zero": False},
"Ника": {"score": 30, "zero": False},
"Олег Монгол": {"score": 24, "zero": False},
"Матвей": {"score": 20, "zero": False},
"Денис": {"score": 20, "zero": False},
},
"user_links": {},      # str(user_id) -> имя
"secrets_seen": {},    # имя -> текст секрета
"secrets_done": {},    # имя -> bool
"votes": {},           # str(user_id) -> {"target": ..., "type": "bag"|"env"}
"tasks_done": {},      # имя -> [int]
"tasks": [
"Видео-допрос: оправдай свой самый кринжовый поступок",
"Секретный кадр с хаты без постановки",
"Голосовой аргумент против лидера рейтинга",
],
"quiz_sessions": {},   # str(user_id) -> {"idx": int, "pts": float}
}

def load_db() -> dict:
if not os.path.exists(DB_FILE):
save_db(DEFAULT_DB)
with open(DB_FILE, "r", encoding="utf-8") as f:
data = json.load(f)
for k, v in DEFAULT_DB.items():
data.setdefault(k, json.loads(json.dumps(v)))
return data

def save_db(data: dict) -> None:
tmp = DB_FILE + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
json.dump(data, f, ensure_ascii=False, indent=2)
os.replace(tmp, DB_FILE)

def tier(player: dict) -> str:
if player.get("zero"):
return "Нулевой уровень"
s = player.get("score", 0)
if s >= 35:
return "Грант / Бюджет"
if s >= 25:
return "Целевой набор"
if s >= 15:
return "Платка / Контракт"
return "Отчислен"

def rating_text(db: dict) -> str:
rows = sorted(
db["players"].items(),
key=lambda kv: (int(kv[1].get("zero", False)), -kv[1].get("score", 0)),
)
lines = ["🏆 <b>РЕЙТИНГ ТрЕшХаУсА</b>"]
for i, (name, p) in enumerate(rows, 1):
mark = "🕳 " if p.get("zero") else ""
lines.append(f"{i}. {mark}<b>{name}</b> — {p['score']} балл. <i>({tier(p)})</i>")
return "\n".join(lines)

def rating_keyboard(db: dict) -> InlineKeyboardMarkup:
rows = []
for name in list(db["players"].keys())[:12]:
rows.append([
InlineKeyboardButton(text=f"+1 {name}", callback_data=f"sc:{name}:1"),
InlineKeyboardButton(text="-1", callback_data=f"sc:{name}:-1"),
InlineKeyboardButton(text="0-ур", callback_data=f"zero:{name}"),
])
return InlineKeyboardMarkup(inline_keyboard=rows)

def quiz_keyboard(idx: int) -> InlineKeyboardMarkup:
return InlineKeyboardMarkup(inline_keyboard=[[
InlineKeyboardButton(text="Нет (0)", callback_data=f"qz:{idx}:0"),
InlineKeyboardButton(text="50/50", callback_data=f"qz:{idx}:0.5"),
InlineKeyboardButton(text="Да", callback_data=f"qz:{idx}:1"),
]])

dp = Dispatcher()

@dp.message(Command("start"))async def cmd_start(msg: Message):
await msg.answer(
"Привет! Это <b>ТрЕшХаУс 2.0</b>.\n\n"
"1. Войди: <code>/join ТвоёИмя</code>\n"
"2. Команды:\n"
"• /rating — общий рейтинг и кнопки +/-/0\n"
"• /quiz — анкета из 25 вопросов\n"
"• /kiss — бонус за гейский поцелуй (+2)\n"
"• /tasks — задания на неделю\n"
"• /secret — секретное задание (в личке)\n"
"• /vote — голосование Мешок / Конверт\n"
"• /votes_result — итоги и перевод в 0-й уровень"
)

@dp.message(Command("join"))
async def cmd_join(msg: Message):
parts = msg.text.split(maxsplit=1)
if len(parts) < 2 or not parts[1].strip():
return await msg.answer("Напиши так: <code>/join Ника</code>")
name = parts[1].strip()[:32]
db = load_db()
db["user_links"][str(msg.from_user.id)] = name
db["players"].setdefault(name, {"score": 0, "zero": False})
save_db(db)
await msg.answer(f"Ты в игре как <b>{name}</b>.")

@dp.message(Command("rating"))
async def cmd_rating(msg: Message):
db = load_db()
await msg.answer(rating_text(db), reply_markup=rating_keyboard(db))

@dp.callback_query(F.data.startswith("sc:"))
async def cb_score(cb: CallbackQuery):
_, name, delta = cb.data.split(":", 2)
db = load_db()
if name in db["players"]:
db["players"][name]["score"] += int(delta)
save_db(db)
await cb.message.edit_text(rating_text(db), reply_markup=rating_keyboard(db))
await cb.answer("Баллы обновлены")

@dp.callback_query(F.data.startswith("zero:"))
async def cb_zero(cb: CallbackQuery):
_, name = cb.data.split(":", 1)
db = load_db()
if name in db["players"]:
db["players"][name]["zero"] = not db["players"][name].get("zero", False)
save_db(db)
await cb.message.edit_text(rating_text(db), reply_markup=rating_keyboard(db))
await cb.answer("Статус 0-го уровня изменён")

@dp.message(Command("kiss"))
async def cmd_kiss(msg: Message):
db = load_db()
name = db["user_links"].get(str(msg.from_user.id))
if not name:
return await msg.answer("Сначала войди: <code>/join ТвоёИмя</code>")
db["players"].setdefault(name, {"score": 0, "zero": False})
db["players"][name]["score"] += 2
save_db(db)
await msg.answer(f"💋 <b>{name}</b> получает +2 за гейский поцелуй!")

@dp.message(Command("quiz"))
async def cmd_quiz(msg: Message):
uid = str(msg.from_user.id)
db = load_db()
if uid not in db["user_links"]:
return await msg.answer("Сначала войди: <code>/join ТвоёИмя</code>")
db["quiz_sessions"][uid] = {"idx": 0, "pts": 0.0}
save_db(db)
q_text, q_pts = QUESTIONS[0]
await msg.answer(
f"📝 Анкета для <b>{db['user_links'][uid]}</b>\n{q_text} <i>(+{q_pts})</i>",
reply_markup=quiz_keyboard(0),
)

@dp.callback_query(F.data.startswith("qz:"))
async def cb_quiz(cb: CallbackQuery):
_, idx_s, mode_s = cb.data.split(":", 2)
idx = int(idx_s)
mode = float(mode_s)
uid = str(cb.from_user.id)
db = load_db()
sess = db["quiz_sessions"].get(uid)
name = db["user_links"].get(uid)
if not sess or not name or sess["idx"] != idx:
return await cb.answer("Анкета устарела, нажми /quiz", show_alert=True)

_, q_pts = QUESTIONS[idx]
sess["pts"] += q_pts * mode
idx += 1

if idx < len(QUESTIONS):
    sess["idx"] = idx
    save_db(db)
    q_text, next_pts = QUESTIONS[idx]
    await cb.message.edit_text(
        f"📝 Анкета для <b>{name}</b> (текущие: {sess['pts']:.1f})\n{q_text} <i>(+{next_pts})</i>",
        reply_markup=quiz_keyboard(idx),
    )
else:
    total = round(sess["pts"])
    db["players"].setdefault(name, {"score": 0, "zero": False})
    db["players"][name]["score"] = total
    db["quiz_sessions"].pop(uid, None)
    save_db(db)
    await cb.message.edit_text(
        f"✅ Анкета завершена! <b>{name}</b> записано <b>{total}</b> балл."
    )
await cb.answer()
@dp.message(Command("tasks"))
async def cmd_tasks(msg: Message):
db = load_db()
name = db["user_links"].get(str(msg.from_user.id))
done_list = db["tasks_done"].get(name, []) if name else []
lines = ["🎬 <b>ЗАДАНИЯ НЕДЕЛИ</b>"]
kb_rows = []
for i, t in enumerate(db["tasks"]):
mark = "✅" if i in done_list else "⬜️"
lines.append(f"{mark} {i + 1}. {t}")
kb_rows.append([InlineKeyboardButton(text=f"Сдал №{i + 1}", callback_data=f"tdone:{i}")])
await msg.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))

@dp.callback_query(F.data.startswith("tdone:"))
async def cb_task_done(cb: CallbackQuery):
idx = int(cb.data.split(":", 1)[1])
db = load_db()
name = db["user_links"].get(str(cb.from_user.id))
if not name:
return await cb.answer("Сначала /join", show_alert=True)
done = db["tasks_done"].setdefault(name, [])
if idx not in done:
done.append(idx)
db["players"][name]["score"] += 2
save_db(db)
await cb.answer("Засчитано (+2 балла)")
else:
await cb.answer("Уже отмечено")

@dp.message(Command("secret"))
async def cmd_secret(msg: Message):
if msg.chat.type != "private":
return await msg.answer("Секретное задание выдаю только в личке с ботом 🤫")
db = load_db()
name = db["user_links"].get(str(msg.from_user.id))
if not name:
return await msg.answer("Сначала войди: <code>/join ТвоёИмя</code>")
if name not in db["secrets_seen"]:
idx = sum(ord(c) for c in name) % len(SECRETS)
db["secrets_seen"][name] = SECRETS[idx]
save_db(db)
done = db["secrets_done"].get(name, False)
status = "✅ бонус +3 уже забран" if done else "Нажми кнопку после выполнения"
kb = InlineKeyboardMarkup(inline_keyboard=[[
InlineKeyboardButton(text="Забрать +3 за секрет", callback_data="sec_done")
]])
await msg.answer(
f"🕵️ <b>Твой секрет ({name}):</b>\n{db['secrets_seen'][name]}\n\n{status}",
reply_markup=kb,
)

@dp.callback_query(F.data == "sec_done")
async def cb_sec_done(cb: CallbackQuery):
db = load_db()
name = db["user_links"].get(str(cb.from_user.id))
if not name:
return await cb.answer("Сначала /join", show_alert=True)
if db["secrets_done"].get(name):
return await cb.answer("Уже получено", show_alert=True)
db["players"][name]["score"] += 3
db["secrets_done"][name] = True
save_db(db)
await cb.message.answer(f"🔥 <b>{name}</b> получил(а) +3 за секретное задание!")
await cb.answer("Готово")

@dp.message(Command("vote"))
async def cmd_vote(msg: Message):
db = load_db()
rows = []
for name in db["players"]:
rows.append([
InlineKeyboardButton(text=f"🖤 {name}", callback_data=f"vote:{name}:bag"),
InlineKeyboardButton(text=f"🤍 {name}", callback_data=f"vote:{name}:env"),
])
await msg.answer(
"Голосование: 🖤 Чёрный мешок / 🤍 Белый конверт",
reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
)

@dp.callback_query(F.data.startswith("vote:"))
async def cb_vote(cb: CallbackQuery):
_, target, vtype = cb.data.split(":", 2)
db = load_db()
db["votes"][str(cb.from_user.id)] = {"target": target, "type": vtype}
save_db(db)
label = "Чёрный мешок" if vtype == "bag" else "Белый конверт"
await cb.answer(f"Голос за {target}: {label}")

@dp.message(Command("votes_result"))
async def cmd_votes_result(msg: Message):
db = load_db()
bags, envs = {}, {}
for v in db["votes"].values():
t = v["target"]
if v["type"] == "bag":
bags[t] = bags.get(t, 0) + 1
else:
envs[t] = envs.get(t, 0) + 1

eliminated = None
if bags:
    eliminated = max(bags.items(), key=lambda kv: kv[1])[0]
    if eliminated in db["players"]:
        db["players"][eliminated]["zero"] = True
db["votes"] = {}
save_db(db)

lines = ["🗳 <b>ИТОГИ ГОЛОСОВАНИЯ</b>"]
lines.append("🖤 Мешки: " + (", ".join(f"{k} ({v})" for k, v in bags.items()) or "нет"))
lines.append("🤍 Конверты: " + (", ".join(f"{k} ({v})" for k, v in envs.items()) or "нет"))
if eliminated:
    lines.append(f"\n🕳 В <b>Нулевой уровень</b> отправлен: <b>{eliminated}</b>.")
await msg.answer("\n".join(lines))
async def main():
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
await dp.start_polling(bot)

if name == "main":
asyncio.run(main())