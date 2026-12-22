```python
import datetime
import html
import io
import json
import os
import random
import re
import threading
import time
import urllib.request
import zlib
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer
import telebot
from telebot import types

try:
    from PIL import Image, ImageDraw, ImageFont
    PIL_OK = True
except Exception:
    PIL_OK = False

TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is not set")
ADMINS = {x.strip() for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
GROUP_ID = os.environ.get("GROUP_CHAT_ID", "").strip()

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

DB_FILE = "db.json"
LOCK = threading.Lock()
WEEK = 7 * 86400
PROOF_VOTE = 86400
PROOF_MIN = 6
MORNING_H = 9
TASK_H = 20
Q_TASK_SEC = 300
Q_VOTE_SEC = 600
Q_MAX_DAY = 3

PENDING = set()
BOT_ID = None
BOT_USER = None
RECENT = deque(maxlen=400)
R_LOCK = threading.Lock()
BLOGGER_QUIZ_STATE = {}

SHOP_ITEMS = {
    "beer": ("🍺 Пиво", 150),
    "vodka": ("🍾 Водка", 300),
    "dose": ("💉 Доза", 500),
}

QUIZ = [
    ("Вы юзали?", 3), ("Секс на улице?", 1), ("Ночевали на улице?", 2),
    ("Наркологичка?", 5), ("Реанимация?", 5), ("Избивали толпой?", 4),
    ("Дурка?", 5), ("Аборт?", 3), ("Долги >200к?", 4),
    ("Административка/уголовка?", 4), ("Угон тачки/байка?", 4),
    ("Убегали от ППС?", 2), ("Пили суррогаты?", 4),
    ("Просыпались в чужом городе?", 3), ("Жили у чужих после выгона?", 3),
    ("Воровали еду?", 3), ("Слили всё в ставках/крипте?", 3),
    ("Обезьянник/наручники?", 3), ("Спали за бабки/дозу/ночлег?", 4),
    ("Ломали чужое имущество?", 2), ("Селфхарм/суицид?", 5),
    ("Коллекторы/подъезд?", 4), ("Сдавали вещи в ломбард?", 2),
    ("Секс в публичном месте?", 1), ("Сорвали свадьбу/похороны?", 2),
]

TASKS = [
    ("Набухаться в хлам до «не помню как зовут»", "drunk"),
    ("Разуться на проезжей части и пройти 100 м босиком", "shoes_road"),
    ("Разрисовать лицо в стиле собаки и ходить так день", "dogface"),
    ("Стать квадробером: час на четвереньках, лай", "quadro"),
    ("Уснуть на улице на лавке — селфи после", "sleep_street"),
    ("Прыгнуть в фонтан/реку одетым", "fountain"),
    ("Намазаться грязью и зайти в магаз", "mud"),
    ("Обриться налысо", "shave"),
    ("Покрасить волосы в ядовитый цвет", "dye"),
    ("Просить милостыню у метро 15 мин", "beggar"),
    ("Залезть на крышу и сфоткаться", "roof"),
    ("Прийти на работу/учёбу в тапках и халате", "slippers"),
    ("Литр пива или бутылку водки залпом", "chug"),
    ("Сырую луковицу целиком без воды", "onion"),
    ("5 лимонов подряд без сахара", "lemon"),
    ("Позвонить бывшему/бывшей в 3 ночи", "excall"),
    ("Разослать всем «я тебя люблю» ночью", "spam"),
    ("Спеть гимн России в полный голос на площади", "anthem"),
    ("«Тату» маркером на лице", "tattoo"),
    ("Бой подушками с незнакомцами на улице", "pillow"),
    ("Притвориться пьяным и упасть на улице", "drunk_act"),
    ("В кафе только стакан воды и сидеть 2 часа", "cafe"),
    ("«Кукла колдуна» в караоке трезвым в 10 утра", "karaoke"),
    ("В магазин в пижаме и без обуви", "pajama_store"),
    ("Крикнуть «ААААА» в парке 10 сек", "scream"),
    ("Час в образе деда: борода из ваты, клюка", "grandpa"),
    ("Час с табличкой «Обниму бесплатно»", "hug"),
    ("Попросить незнакомца взять на руки", "lift"),
    ("Частушки в полный голос в магазине", "chastushka"),
    ("Селфи с 5 незнакомцами за 10 мин", "selfie5"),
]

Q_TASKS = [
    "Выпить рюмку водки без запивона и записать кружок",
    "Сделать 3 больших глотка любого напитка и записать кружок",
    "Съесть ложку горчицы и не запивать 30 секунд",
    "Съесть лимон целиком без сахара",
    "Спеть куплет любой песни в кружок",
    "Скороговорка «Карл у Клары украл кораллы» 3 раза быстро",
    "10 приседаний и короткая песня",
    "Намазать лицо едой и показать кружок",
    "Станцевать 10 сек без музыки",
    "Показать язык и изобразить собаку 5 сек",
    "Крикнуть «ААААА» в кружок 3 сек",
    "Селфи с нелепой рожей и кружок",
    "Изобразить пьяного и упасть на 5 сек",
    "Сказать комплимент первому в чате",
    "Частушка про падик",
    "5 отжиманий от пола",
    "Изобразить курицу 5 сек",
]

IMGS = {
    "drunk": "alcohol,bottle,street,dark", "shoes_road": "russia,road,night,dark",
    "dogface": "russia,podezd,panelka,dark", "quadro": "russia,dvor,night,panelka",
    "sleep_street": "homeless,bench,street,russia", "fountain": "russia,night,water,dark",
    "mud": "russia,dvor,gryaz,dark", "shave": "russia,panelka,bathroom,old",
    "dye": "russia,podezd,graffiti,dark", "beggar": "homeless,russia,metro,street",
    "roof": "russia,roof,night,panelka", "slippers": "russia,podezd,panelka,old",
    "chug": "alcohol,drunk,party,night", "onion": "russia,kitchen,old,panelka",
    "lemon": "russia,kitchen,panelka,dark", "excall": "russia,night,phone,dark",
    "spam": "russia,night,phone,street", "anthem": "russia,street,winter,night",
    "tattoo": "russia,podezd,graffiti,wall", "pillow": "russia,dvor,night,panelka",
    "drunk_act": "drunk,street,night,russia", "cafe": "russia,cafe,night,old",
    "karaoke": "russia,karaoke,night,dark", "pajama_store": "russia,store,night,panelka",
    "scream": "russia,forest,night,dark", "grandpa": "russia,old,man,street",
    "hug": "russia,street,homeless,night", "lift": "russia,street,people,night",
    "chastushka": "russia,store,panelka,old", "selfie5": "russia,street,group,night",
}

DARK = [
    "russia,panelka,dark", "russia,podezd,night", "russia,street,winter,dark",
    "russia,dvor,alcohol", "homeless,street,russia", "gopnik,russia,street",
    "russia,night,alley", "ussr,building,dark", "russia,smoke,street",
    "russia,metro,night", "alcohol,bottle,street,dark", "russia,village,old,dark",
]

TRASH = [
    "сука", "блять", "пиздец", "уебище", "уебище +10000", "гандон", "мразота",
    "давалка", "шалава", "грязнулька", "шлюха", "пидор", "пидорасня", "ебень",
    "марамойка", "швабра", "пидорок", "униженный петух", "долбоёб", "мудак",
    "гнида подъездная", "чмошник", "позор нации", "кусок дерьма", "ебанат",
    "пиздабол", "сучара",
]

PHILO_KEYS = ["смысл", "зачем жить", "бренность", "смерть", "умереть", "абсурд", "пустота", "камю", "ницше", "сартр", "сизиф", "философ"]
PHILO_K = [
    "Камю говорил, что жизнь абсурдна, и был прав, блять.",
    "Сизиф каждый день одно и то же, сука, но смысл в самом качении.",
    "Абсурд — осознаёшь бессмысленность и всё равно встаёшь утром. Это бунт, блять.",
]
PHILO_N = [
    "Кто сражается с монстрами, сам становится монстром, блять.",
    "Бог умер, сказал Ницше. Теперь ты сам отвечаешь за ценности.",
    "Смотришь в бездну — бездна смотрит в тебя.",
]
PHILO_D = [
    "Все там будем, блять, но это не повод лежать на диване.",
    "Memento mori, сука, чтобы не просирать время.",
]

F_MORN = [
    "Утром встанешь не с той ноги, выйдешь в падик",
    "Проснёшься с мыслью «нахуя», пойдёшь умываться",
    "Утром автобус уедет прямо перед носом, пойдёшь пешком",
    "С утра сосед сверху включит перфоратор",
    "Утром кончится кофе/сиги, придётся тащиться в магаз",
]
F_EVENT = [
    "споткнёшься об бордюр и чуть не наебнёшься",
    "найдёшь 100 рублей под лавкой, но они липкие",
    "встретишь бывшую/бывшего с новым",
    "застрянешь в лифте с алкашом, который начнёт философствовать",
    "купишь шаурму, а она вчерашняя",
]
F_MID = [
    "потом зайдёшь в пятёрочку",
    "после этого зайдёшь в магаз за бухлом/пельменями",
    "потом встретишь кота, который посмотрит как на уебище",
    "дальше пойдёшь на работу/учёбу и там начнётся цирк",
]
F_END = [
    "вечером будешь бухать на лавке и вспоминать молодость",
    "к ночи накроет философией, будешь смотреть в потолок",
    "к ночи уснёшь в одежде, не досмотрев сериал",
]
F_TAIL = ["Вот такой расклад, блять.", "Камю бы оценил, сука.", "Запомни этот прогноз, мразота."]

GEN_TOPIC = [
    "Про «{t}» скажу так: не парься, всё решается по шагам, блять.",
    "«{t}» — это как падик без света: страшно, но пройти можно.",
    "По поводу «{t}»: не надейся на лучшее, готовься к веселому, сука.",
]
GEN_NO_TOPIC = [
    "Понял, блять. Только не гоняй мысли по кругу.",
    "Ну ты и выдал, сука. Ладно, подумаю.",
    "Бывает, мразота. Главное — не загоняйся.",
    "Слышу тебя, блять. Давай без лишней драмы.",
]

BLOGGER_QUIZ = [
    {"q": "Кто основал группу Kunteynir?", "opts": ["Паша Техник", "Олег Монгол", "Влад Кадони", "Фрося"], "a": 0},
    {"q": "Кого называют «королевой помойки»?", "opts": ["Юля Финесс", "Ксанни Банни", "Иришка Чики-Пики", "Лапа Хапа"], "a": 1},
    {"q": "Кто патриарх хакасской треш-сцены?", "opts": ["Паша Техник", "Олег Монгол", "Влад Кадони", "Паша Безумный"], "a": 1},
]

DEFAULT_DB = {
    "players": {}, "quiz": {}, "chats": {}, "proofs": {}, "counters": {"proof": 0},
    "last_forecast": None, "recent_media": {}, "recent_msgs": [],
    "last_mention": 0, "quick_tasks": {}, "quick_counts": {},
    "cops_events": {}, "last_cops_date": None,
    "shop_pics": {"beer": None, "vodka": None, "dose": None},
}

def save_db(d):
    tmp = DB_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DB_FILE)

def load_db():
    if not os.path.exists(DB_FILE):
        d = json.loads(json.dumps(DEFAULT_DB))
        save_db(d)
        return d
    with open(DB_FILE, "r", encoding="utf-8") as f:
        d = json.load(f)
    for k, v in DEFAULT_DB.items():
        d.setdefault(k, json.loads(json.dumps(v)))
    return d

def is_adm(uid):
    return not ADMINS or str(uid) in ADMINS

def _group_chat_int():
    try:
        return int(GROUP_ID) if GROUP_ID else None
    except ValueError:
        return None

def pick_u(items):
    if not items:
        return ""
    with R_LOCK:
        fr = [x for x in items if x not in RECENT]
        ch = random.choice(fr if fr else items)
        RECENT.append(ch)
    return ch

def mention(p):
    if not p:
        return "бродяга"
    u = (p.get("username") or "").strip()
    return f"@{u}" if u else (p.get("name") or "бродяга")

def pname(p):
    return (p or {}).get("name") or "бродяга"

def lvl(p):
    s = p.get("score", 0)
    return "Бюджет" if s >= 35 else "Целевик" if s >= 25 else "Платник" if s >= 15 else "Отчислен"

def ensure_p(p):
    p.setdefault("score", 0)
    p.setdefault("dubls", 0)
    p.setdefault("trophies", [])
    p.setdefault("statuses", [])
    p.setdefault("extra_quick", {"date": "", "count": 0})

def new_player(name, username):
    return {
        "name": name, "username": username, "score": 0, "dubls": 0,
        "quiz_done": False, "quiz_score": 0, "eliminated": False,
        "task": None, "tag": "", "trophies": [], "statuses": [],
        "extra_quick": {"date": "", "count": 0},
    }

def wallet_txt(p):
    ensure_p(p)
    trophies = ", ".join(SHOP_ITEMS[x][0] for x in p.get("trophies", []) if x in SHOP_ITEMS) or "пусто"
    statuses = ", ".join(p.get("statuses", [])) or "нет"
    return (
        f"👛 <b>Кошелёк — {html.escape(pname(p))}</b>\n"
        f"🏆 Баллы: <b>{p.get('score', 0)}</b> ({lvl(p)})\n"
        f"🪙 Дубли: <b>{p.get('dubls', 0)}</b>\n"
        f"🍾 Трофеи: {html.escape(trophies)}\n"
        f"🏷 Статусы: {html.escape(statuses)}"
    )

def rating_txt(db):
    if not db["players"]:
        return "<b>ТрЕшХаУс</b>\nПока никого."
    ordp = sorted(db["players"].items(), key=lambda kv: (bool(kv[1].get("eliminated")), -float(kv[1].get("score", 0))))
    lines = ["<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>"]
    for i, (_, p) in enumerate(ordp, 1):
        ensure_p(p)
        st = "тест пройден" if p.get("quiz_done") else "ждёт тест"
        el = " ☠️ ВЫГНАН" if p.get("eliminated") else ""
        lines.append(
            f"{i}. <b>{html.escape(pname(p))}</b> — {p.get('score', 0)} балл | "
            f"{p.get('dubls', 0)} дубл ({lvl(p)}, {st}){el}"
        )
    return "\n".join(lines)

def menu_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("Вписать/сменить имя", callback_data="m:name"),
        types.InlineKeyboardButton("Кошелёк", callback_data="m:wallet"),
        types.InlineKeyboardButton("Тест новичка", callback_data="m:quiz"),
        types.InlineKeyboardButton("Рейтинг", callback_data="m:rating"),
        types.InlineKeyboardButton("Моё задание", callback_data="m:mytask"),
        types.InlineKeyboardButton("Сдать пруф", callback_data="m:submit"),
        types.InlineKeyboardButton("Магазин", callback_data="m:shop"),
        types.InlineKeyboardButton("Голосование на вылет", callback_data="m:vpanel"),
    )
    return kb

def shop_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🍺 Пиво — 150 дубл", callback_data="buy:beer"),
        types.InlineKeyboardButton("🍾 Водка — 300 дубл", callback_data="buy:vodka"),
        types.InlineKeyboardButton("💉 Доза — 500 дубл", callback_data="buy:dose"),
        types.InlineKeyboardButton("⚡ Доп. быстрое — 200 балл", callback_data="buy:quick"),
        types.InlineKeyboardButton("🛡 Откуп от копов — 800 балл", callback_data="buy:cops"),
    )
    return kb

def img_url(seed):
    s = str(seed)
    tag = IMGS.get(s) or DARK[zlib.crc32(s.encode()) % len(DARK)]
    return f"https://loremflickr.com/800/600/{tag}?lock={(zlib.crc32(s.encode()) % 9000) + 1}"

def fb_img(seed):
    return f"https://picsum.photos/seed/{(zlib.crc32(str(seed).encode()) % 9000) + 1}/800/600?grayscale&blur=1"

def _dl(fid):
    try:
        return bot.download_file(bot.get_file(fid).file_path)
    except Exception:
        return None

def _dl_url(url, timeout=10):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            return data if len(data) > 512 else None
    except Exception:
        return None

def _font(sz):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()

def _open_rgb(raw):
    if not PIL_OK or not raw:
        return None
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
        if im.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", im.size, (15, 15, 15))
            rgba = im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[-1])
            return bg
        return im.convert("RGB")
    except Exception:
        return None

def _make_card(text, seed=0):
    if not PIL_OK:
        return None
    rng = random.Random(zlib.crc32(str(seed).encode()) + int(time.time()))
    im = Image.new("RGB", (800, 800), (rng.randint(15, 50), rng.randint(15, 50), rng.randint(20, 60)))
    draw = ImageDraw.Draw(im)
    draw.rectangle([32, 32, 768, 768], outline=(240, 240, 240), width=4)
    font = _font(40)
    words = (text or "ТРЭШХАУС").upper().split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textbbox((0, 0), t, font=font)[2] <= 680 or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    y = max(70, (800 - len(lines) * 52) // 2)
    for line in lines[:11]:
        bbox = draw.textbbox((0, 0), line, font=font)
        draw.text(((800 - (bbox[2] - bbox[0])) // 2, y), line, font=font, fill=(255, 255, 255))
        y += 52
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=88)
    out.seek(0)
    return out

def _make_collage(raw1, raw2, caption=""):
    im1 = _open_rgb(raw1)
    im2 = _open_rgb(raw2)
    if not im1 or not im2:
        return None
    pad = 12
    if random.choice([True, False]):
        h = 600
        w1 = max(1, int(im1.width * h / max(1, im1.height)))
        w2 = max(1, int(im2.width * h / max(1, im2.height)))
        im1, im2 = im1.resize((w1, h)), im2.resize((w2, h))
        canvas = Image.new("RGB", (w1 + w2 + pad * 3, h + pad * 2), (0, 0, 0))
        canvas.paste(im1, (pad, pad))
        canvas.paste(im2, (pad * 2 + w1, pad))
    else:
        w = 800
        h1 = max(1, int(im1.height * w / max(1, im1.width)))
        h2 = max(1, int(im2.height * w / max(1, im2.width)))
        im1, im2 = im1.resize((w, h1)), im2.resize((w, h2))
        canvas = Image.new("RGB", (w + pad * 2, h1 + h2 + pad * 3), (0, 0, 0))
        canvas.paste(im1, (pad, pad))
        canvas.paste(im2, (pad, pad * 2 + h1))
    if caption:
        font = _font(30)
        draw_tmp = ImageDraw.Draw(canvas)
        bbox = draw_tmp.textbbox((0, 0), caption.upper(), font=font)
        bar = (bbox[3] - bbox[1]) + 28
        out_c = Image.new("RGB", (canvas.width, canvas.height + bar), (0, 0, 0))
        out_c.paste(canvas, (0, 0))
        draw = ImageDraw.Draw(out_c)
        tw = bbox[2] - bbox[0]
        draw.text(((out_c.width - tw) // 2, canvas.height + 10), caption.upper(), font=font, fill=(255, 255, 255))
        canvas = out_c
    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=88)
    buf.seek(0)
    return buf

def send_pic(cid, url, cap="", kb=None, seed="dark"):
    try:
        return bot.send_photo(cid, url, caption=cap, reply_markup=kb)
    except Exception:
        try:
            return bot.send_photo(cid, fb_img(seed), caption=cap, reply_markup=kb)
        except Exception:
            card = _make_card(cap or "ТРЭШХАУС", seed)
            if card:
                return bot.send_photo(cid, card, caption=cap, reply_markup=kb)
            return bot.send_message(cid, cap or "Картинка не загрузилась", reply_markup=kb)

def send_shop_pic(cid, item, cap="", kb=None):
    with LOCK:
        db = load_db()
        fid = (db.get("shop_pics") or {}).get(item)
    if fid:
        try:
            return bot.send_photo(cid, fid, caption=cap, reply_markup=kb)
        except Exception:
            pass
    return send_pic(cid, img_url(item), cap=cap, kb=kb, seed=item)

def buy_dubl_item(buyer_uid, item, chat_id):
    title, cost = SHOP_ITEMS[item]
    with LOCK:
        db = load_db()
        p = db["players"].get(str(buyer_uid))
        if not p:
            return False, "Сначала впиши имя через /start."
        ensure_p(p)
        dubls = int(p.get("dubls", 0))
        if dubls < cost:
            return False, f"Не хватает дублей: нужно {cost}, у тебя {dubls}."
        p["dubls"] = dubls - cost
        p["trophies"].append(item)
        save_db(db)
        mn = mention(p)
    cap = f"{title} куплено за <b>{cost}</b> дублей! Участник: <b>{html.escape(mn)}</b>"
    send_shop_pic(chat_id, item, cap=cap)
    return True, f"Куплено: {title}."

def today_msk():
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).date().isoformat()

def assign_task(p, day=None):
    day = day or today_msk()
    txt, seed = random.choice(TASKS)
    im = img_url(seed)
    p["task"] = {"date": day, "text": txt, "img": im, "status": "pending", "proof_id": None}
    return txt, im

def dm_task(uid, txt, im):
    try:
        send_pic(int(uid), im, f"🎯 <b>Треш-задание на сегодня</b>\n\n{html.escape(txt)}\n\n📸 Пришли фото/видео-пруф в этот чат.", seed=uid)
        return True
    except Exception:
        return False

def fortune_text():
    s = f"🔮 {random.choice(F_MORN)}, {random.choice(F_EVENT)}. {random.choice(F_MID)}, {random.choice(F_END)}. {random.choice(F_TAIL)}"
    if random.random() < 0.5:
        s += f" ({random.choice(TRASH)})"
    return s

def philo(rep, name=""):
    l = (rep or "").lower()
    if "камю" in l:
        pool = PHILO_K
    elif "ницше" in l:
        pool = PHILO_N
    elif any(w in l for w in ("смерть", "умереть", "бренность", "вечность", "тлен")):
        pool = PHILO_D
    else:
        pool = PHILO_K + PHILO_N
    a = pick_u(pool)
    return f"{name}, {a}" if name and random.random() < 0.4 else a

def tresh(rep, name=""):
    raw = (rep or "").strip()
    low = raw.lower()
    q = raw[low.find("трешняк") + 7:].strip(" ,.!?-—:;") if "трешняк" in low else raw
    ql = q.lower()
    if any(k in ql for k in PHILO_KEYS):
        return philo(ql, name)
    suf = f", {name}" if name else ""
    c = []
    if any(w in ql for w in ("привет", "здарова", "хай", "ку")):
        c += [f"О, привет{suf}. Чё как сам?", f"Здарова{suf}. Явился — уже хорошо."]
    elif any(w in ql for w in ("как дела", "как ты", "че как")):
        c += [f"Да нормально{suf}, слежу за вами. А у тебя как?", f"Как обычно: то норм, то всех послать хочется."]
    else:
        words = [w for w in re.findall(r"[а-яёa-z0-9]{3,}", ql) if w not in ("трешняк", "это", "как", "что", "мне", "тебя")]
        t = max(words, key=len) if words else ""
        if t:
            c += [x.format(t=t) for x in GEN_TOPIC]
        c += GEN_NO_TOPIC
    a = pick_u(list(dict.fromkeys(c)))
    if random.random() < 0.5:
        a += " " + random.choice(TRASH) + "."
    return a

def fin_proof(db, pid, force=False):
    pr = db["proofs"].get(pid)
    if not pr or pr.get("status") != "voting":
        return None
    if not force and time.time() < pr.get("ends_at", 0):
        return None
    tot = pr.get("yes", 0) + pr.get("no", 0)
    ok = tot >= PROOF_MIN and pr.get("yes", 0) > pr.get("no", 0)
    pr["status"] = "passed" if ok else "failed"
    p = db["players"].get(pr["uid"])
    if p:
        ensure_p(p)
        if p.get("task") and p["task"].get("proof_id") == pid:
            p["task"]["status"] = "done" if ok else "failed"
        if ok:
            p["score"] = p.get("score", 0) + 2
            p["dubls"] = p.get("dubls", 0) + 50
    return f"Подсчёт <b>{html.escape(pname(p))}</b>: 👍{pr['yes']} 👎{pr['no']} → {'✅ +2 балл, +50 дубл' if ok else '❌ 0'}."

def bg_loop():
    gid = _group_chat_int()
    while True:
        try:
            now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
            day = now.date().isoformat()
            to_send, pres, fc, el = [], [], None, []
            with LOCK:
                db = load_db()
                for cid, ch in db["chats"].items():
                    v = ch.get("vote")
                    if v and v.get("active") and time.time() >= v.get("ends_at", 0):
                        v["active"] = False
                        if v.get("ballots"):
                            cnt = {}
                            for t in v["ballots"].values():
                                cnt[t] = cnt.get(t, 0) + 1
                            vic = max(cnt, key=cnt.get)
                            if vic in db["players"] and not db["players"][vic].get("eliminated"):
                                db["players"][vic]["eliminated"] = True
                                el.append((cid, vic, pname(db["players"][vic])))
                for pid, pr in list(db["proofs"].items()):
                    if pr.get("status") == "voting" and (time.time() >= pr.get("ends_at", 0) or (now.hour >= TASK_H and pr.get("date") != day)):
                        t = fin_proof(db, pid, True)
                        if t:
                            pres.append((pr["group_chat_id"], t))
                if gid and now.hour == MORNING_H and db.get("last_forecast") != day:
                    ps = [p for p in db["players"].values() if not p.get("eliminated")] or list(db["players"].values())
                    if ps:
                        lines = ["☀️ <b>Доброе утро, падлы!</b>", ""]
                        for p in ps[:20]:
                            lines.append(f"• {html.escape(mention(p))} — {fortune_text().replace('🔮 ', '')}")
                        fc = "\n".join(lines)
                        db["last_forecast"] = day
                if now.hour >= TASK_H:
                    for uid, p in db["players"].items():
                        if p.get("eliminated") or (p.get("task") or {}).get("date") == day:
                            continue
                        txt, im = assign_task(p, day)
                        to_send.append((uid, txt, im))
                save_db(db)
            for cid, t in pres:
                bot.send_message(int(cid), t)
            if fc and gid:
                bot.send_message(gid, fc)
            for cid, vic, nm in el:
                send_pic(cid, img_url("elim"), f"☠️ <b>Выбывание</b>\n<b>{html.escape(nm)}</b> покидает игру.")
            for uid, txt, im in to_send:
                dm_task(uid, txt, im)
            if to_send and gid:
                bot.send_message(gid, "уебки, вечернее задание ждёт вас в личке, блять")
        except Exception as e:
            print("[BG]", e)
        time.sleep(60)

def trash_loop():
    gid = _group_chat_int()
    time.sleep(random.randint(90 * 60, 120 * 60))
    while True:
        wait = random.randint(210 * 60, 240 * 60)
        try:
            if gid:
                msg = None
                with LOCK:
                    db = load_db()
                    if time.time() - int(db.get("last_mention", 0)) < 90 * 60:
                        wait = 30 * 60
                    else:
                        ps = [p for p in db["players"].values() if not p.get("eliminated")] or list(db["players"].values())
                        addr = ", ".join(mention(p) for p in random.sample(ps, min(2, len(ps)))) if ps else "эй, падик"
                        msg = html.escape(f"{addr}, {tresh('трешняк как дела')}")
                if msg:
                    bot.send_message(gid, msg)
            else:
                wait = 1800
        except Exception:
            wait = 1800
        time.sleep(wait)

def send_meme_collage(message, caption=""):
    cid = str(message.chat.id)
    with LOCK:
        db = load_db()
        pool = list(db.get("recent_media", {}).get(cid, []))
    cap = caption.strip() or pick_u([
        "УЕБИЩЕ +10000", "ПИДОРАСНЯ В СБОРЕ", "КОГДА ДУМАЛ, ЧТО ВСЁ ПОД КОНТРОЛЕМ",
        "Я В ПОНЕДЕЛЬНИК УТРОМ", "АБСУРД, БЛЯТЬ",
    ])
    chat_raw = None
    for fid in reversed(pool[-15:]):
        chat_raw = _dl(fid)
        if _open_rgb(chat_raw):
            break
        chat_raw = None
    meme_raw = _dl_url(f"https://api.memegen.link/images/doge/ТРЭШХАУС/{urllib.request.quote(cap[:40])}.png?width=800")
    if not _open_rgb(meme_raw):
        meme_raw = _dl_url(fb_img(random.randint(1, 99999)))
    if chat_raw and meme_raw:
        col = _make_collage(chat_raw, meme_raw, cap)
        if col:
            bot.send_photo(message.chat.id, col, caption=html.escape(cap))
            return
    card = _make_card(cap, message.message_id)
    if card:
        bot.send_photo(message.chat.id, card, caption=html.escape(cap))
    else:
        bot.send_message(message.chat.id, html.escape(cap))

def _is_valid_db(data):
    return isinstance(data, dict) and isinstance(data.get("players"), dict)

@bot.message_handler(commands=["backup"])
def cmd_backup(message):
    if not is_adm(message.from_user.id):
        bot.reply_to(message, "Только для админов.")
        return
    with LOCK:
        db = load_db()
        save_db(db)
    if not os.path.exists(DB_FILE):
        bot.reply_to(message, "Файл базы ещё не создан.")
        return
    with open(DB_FILE, "rb") as f:
        bot.send_document(message.chat.id, f, visible_file_name=DB_FILE, caption="Бэкап базы ТрЕшХаУса.")

@bot.message_handler(commands=["restore"])
def cmd_restore(message):
    if not is_adm(message.from_user.id):
        bot.reply_to(message, "Только для админов.")
        return

    doc = message.document or (message.reply_to_message.document if message.reply_to_message else None)
    if not doc:
        bot.reply_to(message, "Ответь командой <code>рестор</code> (или <code>/restore</code>) на файл <code>db.json</code>, чтобы вернуть прогресс.")
        return

    raw = _dl(doc.file_id)
    if not raw:
        bot.reply_to(message, "Не удалось скачать файл.")
        return

    try:
        parsed = json.loads(raw.decode("utf-8"))
    except Exception:
        bot.reply_to(message, "Файл не является корректным JSON.")
        return

    if not _is_valid_db(parsed):
        bot.reply_to(message, "В файле нет структуры базы (нужен объект с <code>players</code>).")
        return

    for k, v in DEFAULT_DB.items():
        parsed.setdefault(k, json.loads(json.dumps(v)))

    with LOCK:
        if os.path.exists(DB_FILE):
            try:
                with open(DB_FILE, "rb") as src, open(DB_FILE + ".bak", "wb") as dst:
                    dst.write(src.read())
            except Exception:
                pass
        save_db(parsed)

    bot.reply_to(message, f"База восстановлена. Игроков в файле: <b>{len(parsed['players'])}</b>.")

@bot.message_handler(commands=["setshop"], content_types=["photo", "text"])
def cmd_setshop(message):
    if not is_adm(message.from_user.id):
        bot.reply_to(message, "Только для админов.")
        return
    parts = (message.caption or message.text or "").split()
    item = parts[1].lower() if len(parts) > 1 else ""
    if item not in SHOP_ITEMS:
        bot.reply_to(message, "Формат: фото с подписью <code>/setshop beer</code>, <code>vodka</code> или <code>dose</code>.")
        return
    photo = message.photo[-1] if message.photo else (
        message.reply_to_message.photo[-1]
        if message.reply_to_message and message.reply_to_message.photo else None
    )
    if not photo:
        bot.reply_to(message, "Прикрепи фото или ответь командой на фото.")
        return
    with LOCK:
        db = load_db()
        db.setdefault("shop_pics", {})[item] = photo.file_id
        save_db(db)
    bot.reply_to(message, f"Сохранил картинку для <b>{SHOP_ITEMS[item][0]}</b>.")

@bot.message_handler(commands=["wallet", "кошелек", "кошелёк"])
def cmd_wallet(message):
    uid = str(message.from_user.id)
    with LOCK:
        db = load_db()
        p = db["players"].get(uid)
        if not p:
            p = new_player(message.from_user.first_name or "Игрок", message.from_user.username or "")
            db["players"][uid] = p
            save_db(db)
        txt = wallet_txt(p)
    bot.reply_to(message, txt)

@bot.message_handler(commands=["start", "menu"])
def cmd_start(message):
    send_pic(message.chat.id, img_url("panelka_trash"), "<b>ТрЕшХаУс</b>\nВыбирай действие:", menu_kb(), "start")

@bot.message_handler(commands=["rating", "рейтинг"])
def cmd_rating(message):
    with LOCK:
        db = load_db()
        txt = rating_txt(db)
    send_pic(message.chat.id, img_url("rating"), txt, seed="rating")

@bot.message_handler(commands=["bquiz"])
def cmd_bquiz(message):
    item = random.choice(BLOGGER_QUIZ)
    BLOGGER_QUIZ_STATE[str(message.chat.id)] = item["a"]
    kb = types.InlineKeyboardMarkup(row_width=2)
    for i, opt in enumerate(item["opts"]):
        kb.add(types.InlineKeyboardButton(opt, callback_data=f"bq:{i}"))
    bot.send_message(message.chat.id, f"🧠 <b>Викторина по треш-блогерам</b>\n\n{html.escape(item['q'])}", reply_markup=kb)

@bot.message_handler(content_types=["photo", "video"])
def handle_media(message):
    if message.chat.type in ("group", "supergroup") and message.photo:
        cid = str(message.chat.id)
        with LOCK:
            db = load_db()
            lst = db["recent_media"].setdefault(cid, [])
            lst.append(message.photo[-1].file_id)
            if len(lst) > 80:
                del lst[:-80]
            save_db(db)

@bot.message_handler(content_types=["text"])
def handle_text(message):
    text = (message.text or "").strip()
    if not text or (message.from_user and message.from_user.is_bot):
        return
    uid = str(message.from_user.id)
    if uid in PENDING:
        return
    low = text.lower()
    is_grp = message.chat.type in ("group", "supergroup")

    if low in ("бэкап", "бекап"):
        cmd_backup(message)
        return
    if low == "рестор":
        cmd_restore(message)
        return

    if low in ("кошелек", "кошелёк", "баланс", "дубли"):
        cmd_wallet(message)
        return
    m = re.match(r"^(?:/mem|/meme|мем)(?:\s+(.*))?$", text, flags=re.IGNORECASE | re.DOTALL)
    if m:
        send_meme_collage(message, m.group(1) or "")
        return
    if is_grp and low in ("рейтинг", "топ", "rating"):
        cmd_rating(message)
        return
    if is_grp and "кто" in low and any(k in low for k in ("самый", "самая", "самое", "тупой", "тупая", "тут", "больше всех")):
        with LOCK:
            db = load_db()
            pool = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
        if pool:
            _, p = random.choice(pool)
            bot.reply_to(message, html.escape(f"{mention(p)} — {random.choice(TRASH)}, без вариантов."))
        return
    ensure_bot()
    if "трешняк" in low or (BOT_USER and f"@{BOT_USER}" in low) or "?" in text:
        with LOCK:
            db = load_db()
            p = db["players"].get(uid)
        rep = tresh(text, mention(p) if p else (message.from_user.first_name or ""))
        bot.reply_to(message, html.escape(rep))

@bot.callback_query_handler(func=lambda call: True)
def on_cb(call):
    data = call.data or ""
    uid = str(call.from_user.id)
    cid = call.message.chat.id
    if data == "m:wallet":
        bot.answer_callback_query(call.id)
        with LOCK:
            db = load_db()
            p = db["players"].get(uid)
        bot.send_message(cid, wallet_txt(p) if p else "Сначала впиши имя через /start.")
        return
    if data == "m:shop":
        bot.answer_callback_query(call.id)
        bot.send_message(cid, "🛒 <b>Магазин</b>\nАлкоголь и доза — за <b>дубли</b>.", reply_markup=shop_kb())
        return
    if data.startswith("buy:"):
        item = data.split(":", 1)[1]
        if item in SHOP_ITEMS:
            ok, msg = buy_dubl_item(uid, item, cid)
            bot.answer_callback_query(call.id, msg, show_alert=not ok)
            return
        bot.answer_callback_query(call.id, "Раздел в разработке")
        return
    if data == "m:rating":
        bot.answer_callback_query(call.id)
        cmd_rating(call.message)
        return
    if data.startswith("bq:"):
        idx = int(data.split(":")[1])
        ans = BLOGGER_QUIZ_STATE.get(str(cid))
        bot.answer_callback_query(call.id, "✅ Верно!" if idx == ans else "❌ Мимо!")
        return
    bot.answer_callback_query(call.id, "Готово")

def health():
    port = int(os.environ.get("PORT", "10000"))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
        def log_message(self, *a):
            return
    srv = HTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

def ensure_bot():
    global BOT_ID, BOT_USER
    if BOT_ID is None:
        try:
            me = bot.get_me()
            BOT_ID = me.id
            BOT_USER = (me.username or "").lower()
        except Exception as e:
            print("[INFO]", e)

def run_polling():
    try:
        bot.remove_webhook()
    except Exception:
        pass
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
        except Exception as e:
            print("[POLL]", e)
            time.sleep(5)

if __name__ == "__main__":
    health()
    ensure_bot()
    threading.Thread(target=bg_loop, daemon=True).start()
    threading.Thread(target=trash_loop, daemon=True).start()
    run_polling()
```[cite: 1]

```
