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
PROOF_MIN = 6
MORNING_H = 9
TASK_H = 20
Q_MAX_DAY = 3
GAME_MAX_DAY = 3
STEAL_AMOUNT = 100
COPS_BRIBE = 800
QUICK_EXTRA_COST = 200

PENDING = set()          # uid -> mode: "name", "pin", "quick_video"
PIN_WAIT = {}          # uid -> bool
STEAL_ATTEMPTS = {}    # (chat_id, thief_uid, victim_uid) -> {"tries": int, "expires": int}
GAME_SESSIONS = {}     # game_id -> dict
COPS_EVENTS = {}       # eid -> dict
QUICK_TASKS = {}       # tid -> dict

BOT_ID = None
BOT_USER = None
RECENT = deque(maxlen=600)
R_LOCK = threading.Lock()

SHOP_ITEMS = {
    "beer": ("🍺 Пиво", 150),
    "vodka": ("🍾 Водка", 300),
    "dose": ("💉 Доза", 500),
}

# Каркас «Своей игры»: темы и вопросы от 100 до 500 (чем дороже, тем сложнее)
JEOPARDY_PACKS = {
    "Интернет и мемы": {
        100: ("Как называется жёлтая собака из классических мемов «much wow»?", ["Доге", "Шлёпа", "Чимс", "Боб"], 0),
        200: ("Какая платформа прославилась короткими вертикальными видео до появления Reels?", ["Vine", "Periscope", "Coub", "Flickr"], 0),
        300: ("Что в сетевом сленге означает «кринж»?", ["Испанский стыд", "Поздний вечер", "Срочный сбор", "Победа всухую"], 0),
        400: ("Как звали кота-каракала, ставшего мемом с подписью «big floppa»?", ["Гоша", "Барсик", "Персик", "Тимофей"], 2),
        500: ("Какой протокол/формат впервые стандартизировал анимированные картинки в вебе в 1987 году?", ["GIF87a", "APNG", "WebP", "SVG"], 0),
    },
    "Кино и сериалы": {
        100: ("Какой металл используется для создания скелета Т-800 в «Терминаторе 2»?", ["Жидкий полимер", "Эндоскелет из сплава", "Титановый каркас", "Керамика"], 1),
        200: ("Как называется вымышленная страна из «Чёрной пантеры»?", ["Заковия", "Ваканда", "Genosha", "Соковия"], 1),
        300: ("Кто снял фильм «Криминальное чтиво»?", ["Гай Ричи", "Квентин Тарантино", "Дэвид Финчер", "Мартин Скорсезе"], 1),
        400: ("В каком фильме герой просыпается в петле времени одного и того же дня?", ["Исходный код", "День сурка", "Довод", "Матрица"], 1),
        500: ("Какой оператор снял «Барри Линдона» при свечах без искусственного света?", ["Джон Олкотт", "Роджер Дикинс", "Эммануэль Любецки", "Януш Каминский"], 0),
    },
    "Наука и космос": {
        100: ("Какая планета Солнечной системы самая близкая к Солнцу?", ["Венера", "Меркурий", "Марс", "Уран"], 1),
        200: ("Какой газ составляет большую часть атмосферы Земли?", ["Кислород", "Азот", "Углекислый газ", "Аргон"], 1),
        300: ("Как называется граница вокруг чёрной дыры, откуда ничто не возвращается?", ["Фотосфера", "Горизонт событий", "Точка Лагранжа", "Корона"], 1),
        400: ("Какой химический элемент имеет символ W?", ["Вольфрам", "Висмут", "Ванадий", "Водород"], 0),
        500: ("Как называется парадокс, объясняющий, почему мы ещё не видим следов инопланетных цивилизаций?", ["Парадокс близнецов", "Парадокс Ферми", "Парадокс Ольберса", "Бритва Оккама"], 1),
    },
    "География и трэвел": {
        100: ("Столица Канады?", ["Торонто", "Ванкувер", "Оттава", "Монреаль"], 2),
        200: ("Самое глубокое озеро на Земле?", ["Титикака", "Байкал", "Танганьика", "Виктория"], 1),
        300: ("Какой пролив отделяет Евразию от Северной Америки?", ["Босфор", "Берингов", "Гибралтарский", "Магелланов"], 1),
        400: ("В какой стране находится пустыня Атакама?", ["Перу", "Чили", "Намибия", "Аргентина"], 1),
        500: ("Какое государство имеет наибольшее число часовых поясов (с учётом заморских территорий)?", ["Россия", "США", "Франция", "Великобритания"], 2),
    },
}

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
    ("Залезть на крышу и сфоткаться", "roof"),
    ("Прийти на работу/учёбу в тапках и халате", "slippers"),
    ("Позвонить бывшему/бывшей в 3 ночи", "excall"),
    ("Спеть гимн России в полный голос на площади", "anthem"),
    ("«Тату» маркером на лице", "tattoo"),
    ("В кафе только стакан воды и сидеть 2 часа", "cafe"),
    ("В магазин в пижаме и без обуви", "pajama_store"),
    ("Селфи с 5 незнакомцами за 10 мин", "selfie5"),
]

Q_TASKS = [
    "Сделать 3 больших глотка напитка и записать кружок",
    "Съесть ложку горчицы и не запивать 30 секунд",
    "Съесть лимон целиком без сахара",
    "Спеть куплет любой песни в кружок",
    "Скороговорка «Карл у Клары украл кораллы» 3 раза быстро",
    "10 приседаний и короткая песня",
    "Станцевать 10 сек без музыки",
    "Крикнуть «ААААА» в кружок 3 сек",
    "Селфи с нелепой рожей и кружок",
    "5 отжиманий от пола",
]

IMGS = {
    "drunk": "alcohol,bottle,street,dark",
    "shoes_road": "russia,road,night,dark",
    "dogface": "russia,podezd,panelka,dark",
    "quadro": "russia,dvor,night,panelka",
    "sleep_street": "homeless,bench,street,russia",
    "fountain": "russia,night,water,dark",
    "mud": "russia,dvor,gryaz,dark",
    "shave": "russia,panelka,bathroom,old",
    "dye": "russia,podezd,graffiti,dark",
    "roof": "russia,roof,night,panelka",
    "slippers": "russia,podezd,panelka,old",
    "excall": "russia,night,phone,dark",
    "anthem": "russia,street,winter,night",
    "tattoo": "russia,podezd,graffiti,wall",
    "cafe": "russia,cafe,night,old",
    "pajama_store": "russia,store,night,panelka",
    "selfie5": "russia,street,group,night",
}

DARK = [
    "russia,panelka,dark", "russia,podezd,night", "russia,street,winter,dark",
    "russia,dvor,alcohol", "homeless,street,russia", "gopnik,russia,street",
    "russia,night,alley", "ussr,building,dark", "russia,smoke,street",
]

TRASH = [
    "сука", "блять", "пиздец", "уебище", "уебище +10000", "гандон", "мразота",
    "шлюха", "пидор", "пидорасня", "ебень", "марамойка", "швабра", "пидорок",
    "долбоёб", "мудак", "гнида подъездная", "чмошник", "позор нации", "ебанат",
    "пиздабол", "сучара", "лох", "подзалупный творог", "овощ с падика",
]

PHILO_KEYS = ["смысл", "зачем жить", "бренность", "смерть", "умереть", "абсурд", "пустота", "камю", "ницше", "сартр", "сизиф", "философ"]
PHILO_POOL = [
    "Камю говорил, что жизнь абсурдна, и был прав, блять.",
    "Сизиф каждый день катит камень — добро пожаловать в ТрЕшХаУс, сука.",
    "Абсурд — осознаёшь бессмысленность и всё равно встаёшь утром. Это бунт.",
    "Кто сражается с монстрами, сам становится монстром, блять.",
    "Смотришь в бездну — а оттуда уже смотрят мусора.",
    "Memento mori, сука, чтобы не просирать дубли зря.",
]

F_MORN = ["Утром встанешь не с той ноги", "Проснёшься с мыслью «нахуя»", "С утра сосед включит перфоратор", "Утром кончится кофе и сиги"]
F_EVENT = ["споткнёшься об бордюр", "найдёшь 100 дублей под лавкой, но они липкие", "встретишь бывших в пятёрочке", "застрянешь в лифте с философом"]
F_END = ["вечером будешь отбиваться от мусоров", "к ночи накроет экзистенциальным кринжем", "к ночи уснёшь в одежде"]

GEN_TOPICS = [
    "Про «{t}» скажу так: без паники, всё решается по шагам, блять.",
    "«{t}» — это как падик без света: страшно, но пройти можно.",
    "По поводу «{t}»: готовься к веселому, сука, не расслабляйся.",
    "«{t}» звучит как повод зайти в Свою игру или сдохнуть в попытке.",
]

DEFAULT_DB = {
    "players": {},
    "chats": {},
    "proofs": {},
    "counters": {"proof": 0},
    "last_forecast": None,
    "recent_media": {},
    "recent_msgs": [],
    "last_mention": 0,
    "quick_counts": {},
    "shop_pics": {"beer": None, "vodka": None, "dose": None},
    "game_usage": {},      # uid -> {"date": "YYYY-MM-DD", "count": int, "locked": bool}
    "steal_usage": {},     # uid -> "YYYY-MM-DD"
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

def today_msk():
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).date().isoformat()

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
    p.setdefault("wallet_pin", None)
    p.setdefault("extra_quick", {"date": "", "count": 0})
    p.setdefault("task", None)
    p.setdefault("eliminated", False)

def new_player(name, username):
    return {
        "name": name, "username": username, "score": 0, "dubls": 0,
        "quiz_done": False, "quiz_score": 0, "eliminated": False,
        "task": None, "tag": "", "trophies": [], "statuses": [],
        "wallet_pin": None, "extra_quick": {"date": "", "count": 0},
    }

def get_or_create_player(db, user):
    uid = str(user.id)
    p = db["players"].get(uid)
    if not p:
        p = new_player(user.first_name or "Игрок", user.username or "")
        db["players"][uid] = p
    else:
        ensure_p(p)
        if user.username:
            p["username"] = user.username
    return uid, p

def wallet_txt(p):
    ensure_p(p)
    trophies = ", ".join(p.get("trophies", [])) or "пусто"
    statuses = ", ".join(p.get("statuses", [])) or "нет"
    pin_st = "поставлен (4 цифры)" if p.get("wallet_pin") else "не стоит"
    return (
        f"👛 <b>Кошелёк — {html.escape(pname(p))}</b>\n"
        f"🏆 Баллы: <b>{p.get('score', 0)}</b> ({lvl(p)})\n"
        f"🪙 Дубли: <b>{p.get('dubls', 0)}</b>\n"
        f"🔒 Пароль кошелька: <b>{pin_st}</b>\n"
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
        el = " ☠️ ВЫГНАН" if p.get("eliminated") else ""
        lines.append(
            f"{i}. <b>{html.escape(pname(p))}</b> — {p.get('score', 0)} балл | "
            f"{p.get('dubls', 0)} дубл ({lvl(p)}){el}"
        )
    return "\n".join(lines)

def menu_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("Вписать/сменить имя", callback_data="m:name"),
        types.InlineKeyboardButton("Кошелёк", callback_data="m:wallet"),
        types.InlineKeyboardButton("Поставить пароль (4 цифр)", callback_data="m:pin"),
        types.InlineKeyboardButton("Своя игра", callback_data="m:game"),
        types.InlineKeyboardButton("Магазин", callback_data="m:shop"),
        types.InlineKeyboardButton("Рейтинг", callback_data="m:rating"),
    )
    return kb

def shop_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🍺 Пиво — 150 дубл", callback_data="buy:beer"),
        types.InlineKeyboardButton("🍾 Водка — 300 дубл", callback_data="buy:vodka"),
        types.InlineKeyboardButton("💉 Доза — 500 дубл", callback_data="buy:dose"),
        types.InlineKeyboardButton("⚡ Доп. быстрое — 200 дубл", callback_data="buy:quick"),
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
    h = 600
    w1 = max(1, int(im1.width * h / max(1, im1.height)))
    w2 = max(1, int(im2.width * h / max(1, im2.height)))
    im1, im2 = im1.resize((w1, h)), im2.resize((w2, h))
    canvas = Image.new("RGB", (w1 + w2 + pad * 3, h + pad * 2), (0, 0, 0))
    canvas.paste(im1, (pad, pad))
    canvas.paste(im2, (pad * 2 + w1, pad))
    if caption:
        font = _font(30)
        draw_tmp = ImageDraw.Draw(canvas)
        bbox = draw_tmp.textbbox((0, 0), caption.upper(), font=font)
        bar = (bbox[3] - bbox[1]) + 28
        out_c = Image.new("RGB", (canvas.width, canvas.height + bar), (0, 0, 0))
        out_c.paste(canvas, (0, 0))
        draw = ImageDraw.Draw(out_c)
        draw.text(((out_c.width - (bbox[2] - bbox[0])) // 2, canvas.height + 10), caption.upper(), font=font, fill=(255, 255, 255))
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

def tresh(rep, name=""):
    raw = (rep or "").strip()
    low = raw.lower()
    if any(k in low for k in PHILO_KEYS):
        line = pick_u(PHILO_POOL)
        return f"{name}, {line}" if name and random.random() < 0.4 else line
    words = [w for w in re.findall(r"[а-яёa-z0-9]{3,}", low) if w not in ("трешняк", "это", "как", "что", "мне", "тебя")]
    topic = max(words, key=len) if words else ""
    if topic:
        ans = pick_u([x.format(t=topic) for x in GEN_TOPICS])
    else:
        ans = pick_u([
            "Понял, блять. Только не гоняй мысли по кругу.",
            "Ну ты и выдал, сука. Ладно, подумаю.",
            "Бывает, мразота. Не парься раньше времени.",
        ])
    if name and random.random() < 0.35:
        ans = f"{name}, {ans}"
    if random.random() < 0.55:
        ans += f" {random.choice(TRASH)}."
    return ans

def distort(t):
    vmap = {"а": "о", "о": "а", "е": "и", "и": "е", "я": "е", "у": "ю"}
    out = []
    for w in (t or "").split():
        if len(w) <= 2:
            out.append(w)
            continue
        ch = list(w)
        if len(ch) >= 4 and random.random() < 0.6:
            i = random.randint(1, len(ch) - 2)
            ch[i], ch[i - 1] = ch[i - 1], ch[i]
        for i, x in enumerate(ch):
            if x.lower() in vmap and random.random() < 0.45:
                ch[i] = vmap[x.lower()]
        out.append("".join(ch))
    return f"слышь, «{' '.join(out)[:270]}» — понял, да?"

def quick_limit(p):
    ensure_p(p)
    ex = p.get("extra_quick") or {}
    extra = int(ex.get("count", 0)) if ex.get("date") == today_msk() else 0
    return Q_MAX_DAY + extra

def quick_used_today(db, uid):
    r = db.get("quick_counts", {}).get(str(uid))
    return int(r.get("count", 0)) if r and r.get("date") == today_msk() else 0

def quick_inc_today(db, uid):
    day = today_msk()
    r = db.setdefault("quick_counts", {}).get(str(uid))
    if not r or r.get("date") != day:
        r = {"date": day, "count": 0}
        db["quick_counts"][str(uid)] = r
    r["count"] = int(r.get("count", 0)) + 1

def send_jeopardy_themes(chat_id, uid):
    day = today_msk()
    with LOCK:
        db = load_db()
        usage = db.setdefault("game_usage", {}).get(str(uid)) or {"date": day, "count": 0, "locked": False}
        if usage.get("date") != day:
            usage = {"date": day, "count": 0, "locked": False}
        if usage.get("locked"):
            bot.send_message(chat_id, "Сегодня ты уже ошибся в Своей игре — приходи завтра.")
            return
        if int(usage.get("count", 0)) >= GAME_MAX_DAY:
            bot.send_message(chat_id, f"Лимит Своей игры на сегодня исчерпан ({GAME_MAX_DAY}/{GAME_MAX_DAY}).")
            return
        rem = GAME_MAX_DAY - int(usage.get("count", 0))

    gid = f"g{int(time.time())}{random.randint(100, 999)}"
    GAME_SESSIONS[gid] = {"uid": str(uid), "chat_id": chat_id, "stage": "theme", "theme": None, "val": None, "ans": None}
    kb = types.InlineKeyboardMarkup(row_width=2)
    for theme in JEOPARDY_PACKS:
        kb.add(types.InlineKeyboardButton(theme, callback_data=f"jg:t:{gid}:{theme[:18]}"))
    bot.send_message(
        chat_id,
        f"🎮 <b>Своя игра</b> (осталось попыток сегодня: <b>{rem}</b>)\nВыбирай тему:",
        reply_markup=kb,
    )

def spawn_cops_event(chat_id, caller_user):
    with LOCK:
        db = load_db()
        pool = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
        if not pool:
            bot.send_message(chat_id, "В базе нет активных участников для вызова мусоров.")
            return
        uid, target = random.choice(pool)
        ensure_p(target)
        eid = f"cops{int(time.time())}{random.randint(100, 999)}"
        COPS_EVENTS[eid] = {"uid": str(uid), "chat_id": chat_id, "done": False}
        mn = mention(target)
        dubls = int(target.get("dubls", 0))

    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton(f"💸 Откупиться ({COPS_BRIBE} дублей)", callback_data=f"cops:pay:{eid}"),
        types.InlineKeyboardButton("🐓 Сдаться без откупа", callback_data=f"cops:surr:{eid}"),
    )
    bot.send_message(
        chat_id,
        f"🚨 <b>{html.escape(mn)}</b>, алло, блять, за тобой мусора гоняются!\n"
        f"У тебя сейчас <b>{dubls}</b> дублей. Откупишься за <b>{COPS_BRIBE}</b> или поймают?",
        reply_markup=kb,
    )

def extract_target_uid(db, message):
    if message.reply_to_message and message.reply_to_message.from_user:
        return str(message.reply_to_message.from_user.id)
    if message.entities:
        for ent in message.entities:
            if ent.type == "text_mention" and ent.user:
                return str(ent.user.id)
            if ent.type == "mention":
                uname = (message.text or "")[ent.offset + 1:ent.offset + ent.length].lower()
                for uid, p in db["players"].items():
                    if (p.get("username") or "").lower() == uname:
                        return str(uid)
    parts = (message.text or "").split()
    if len(parts) >= 2:
        t = parts[1].lstrip("@").lower()
        for uid, p in db["players"].items():
            if t in {str(uid).lower(), (p.get("username") or "").lower(), (p.get("name") or "").lower()}:
                return str(uid)
    return None

def handle_steal(message):
    thief_uid = str(message.from_user.id)
    day = today_msk()
    with LOCK:
        db = load_db()
        if db.get("steal_usage", {}).get(thief_uid) == day:
            bot.reply_to(message, "Ты уже воровал сегодня. Раз в день, не жадничай.")
            return
        victim_uid = extract_target_uid(db, message)
        if not victim_uid or victim_uid not in db["players"]:
            bot.reply_to(message, "Отметь участника (@username) или ответь на его сообщение: <code>украсть @user</code>.")
            return
        if victim_uid == thief_uid:
            bot.reply_to(message, "Сам у себя воровать собрался? Лох.")
            return
        thief = db["players"].get(thief_uid)
        victim = db["players"].get(victim_uid)
        if not thief or not victim:
            bot.reply_to(message, "Оба участника должны быть в игре (/start).")
            return
        ensure_p(thief)
        ensure_p(victim)
        pin = (victim.get("wallet_pin") or "").strip()
        if pin:
            key = (str(message.chat.id), thief_uid, victim_uid)
            st = STEAL_ATTEMPTS.get(key)
            if not st or st["expires"] < int(time.time()):
                st = {"tries": 3, "expires": int(time.time()) + 300}
                STEAL_ATTEMPTS[key] = st
            bot.reply_to(
                message,
                f"🔒 У <b>{html.escape(mention(victim))}</b> стоит пароль на кошельке! "
                f"Напиши 4 цифры в ответ на это сообщение (попыток: <b>{st['tries']}</b>).",
            )
            return

        # Кража без пароля
        if int(victim.get("dubls", 0)) < STEAL_AMOUNT:
            db["steal_usage"][thief_uid] = day
            save_db(db)
            bot.reply_to(message, f"У {html.escape(mention(victim))} нет {STEAL_AMOUNT} дублей. Ты лох.")
            return

        victim["dubls"] = int(victim.get("dubls", 0)) - STEAL_AMOUNT
        thief["dubls"] = int(thief.get("dubls", 0)) + STEAL_AMOUNT
        db["steal_usage"][thief_uid] = day
        save_db(db)
        v_mn, t_mn = mention(victim), mention(thief)

    bot.reply_to(message, f"🕵️‍♂️ {html.escape(t_mn)} украл <b>{STEAL_AMOUNT}</b> дублей у {html.escape(v_mn)}!")
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🔒 Поставить пароль (4 цифры)", callback_data="m:pin"))
    try:
        bot.send_message(
            int(victim_uid),
            f"🚨 У тебя украли <b>{STEAL_AMOUNT}</b> дублей! Поставь пароль из 4 цифр, чтобы в следующий раз не вынесли.",
            reply_markup=kb,
        )
    except Exception:
        pass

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
        bot.reply_to(message, "База ещё не создана.")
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
        bot.reply_to(message, "Ответь <code>рестор</code> или <code>/restore</code> на файл <code>db.json</code>.")
        return
    raw = _dl(doc.file_id)
    if not raw:
        bot.reply_to(message, "Не удалось скачать файл.")
        return
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except Exception:
        bot.reply_to(message, "Некорректный JSON.")
        return
    if not _is_valid_db(parsed):
        bot.reply_to(message, "В файле нет поля <code>players</code>.")
        return
    for k, v in DEFAULT_DB.items():
        parsed.setdefault(k, json.loads(json.dumps(v)))
    with LOCK:
        if os.path.exists(DB_FILE):
            try:
                with open(DB_FILE, "rb") as s, open(DB_FILE + ".bak", "wb") as d:
                    d.write(s.read())
            except Exception:
                pass
        save_db(parsed)
    bot.reply_to(message, f"База восстановлена. Игроков: <b>{len(parsed['players'])}</b>.")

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
        bot.reply_to(message, "Прикрепи фото или ответь на фото.")
        return
    with LOCK:
        db = load_db()
        db.setdefault("shop_pics", {})[item] = photo.file_id
        save_db(db)
    bot.reply_to(message, f"Картинка для <b>{SHOP_ITEMS[item][0]}</b> сохранена.")

@bot.message_handler(commands=["start", "menu"])
def cmd_start(message):
    uid = str(message.from_user.id)
    with LOCK:
        db = load_db()
        get_or_create_player(db, message.from_user)
        save_db(db)
    send_pic(message.chat.id, img_url("panelka_trash"), "<b>ТрЕшХаУс</b>\nВыбирай действие:", menu_kb(), "start")

@bot.message_handler(commands=["wallet", "кошелек", "кошелёк"])
def cmd_wallet(message):
    uid = str(message.from_user.id)
    with LOCK:
        db = load_db()
        _, p = get_or_create_player(db, message.from_user)
        save_db(db)
        txt = wallet_txt(p)
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🔒 Поставить/сменить пароль (4 цифры)", callback_data="m:pin"))
    bot.reply_to(message, txt, reply_markup=kb)

@bot.message_handler(commands=["rating", "рейтинг"])
def cmd_rating(message):
    with LOCK:
        db = load_db()
        txt = rating_txt(db)
    bot.reply_to(message, txt)

@bot.message_handler(commands=["game", "играть"])
def cmd_game(message):
    uid = str(message.from_user.id)
    with LOCK:
        db = load_db()
        get_or_create_player(db, message.from_user)
        save_db(db)
    send_jeopardy_themes(message.chat.id, uid)

@bot.message_handler(commands=["cops"])
def cmd_cops(message):
    spawn_cops_event(message.chat.id, message.from_user)

@bot.message_handler(commands=["quick"])
def cmd_quick(message):
    uid = str(message.from_user.id)
    with LOCK:
        db = load_db()
        _, p = get_or_create_player(db, message.from_user)
        if p.get("eliminated"):
            bot.reply_to(message, "Выгнанным задания недоступны.")
            return
        used = quick_used_today(db, uid)
        lim = quick_limit(p)
        if used >= lim:
            bot.reply_to(message, f"Лимит быстрых заданий исчерпан ({used}/{lim}). Купи доп. в магазине за {QUICK_EXTRA_COST} дублей.")
            return
        quick_inc_today(db, uid)
        save_db(db)
    tid = f"qt{int(time.time())}{random.randint(100, 999)}"
    task_txt = random.choice(Q_TASKS)
    QUICK_TASKS[tid] = {"uid": uid, "chat_id": message.chat.id, "task": task_txt, "done": False}
    PENDING.add(uid)
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✅ Сдал кружок (+2 балла)", callback_data=f"qt:ok:{tid}"))
    bot.reply_to(message, f"⚡ <b>Быстрое задание ({used + 1}/{lim})</b>:\n{html.escape(task_txt)}", reply_markup=kb)

@bot.message_handler(content_types=["photo", "video", "video_note"])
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
    low = text.lower()
    is_grp = message.chat.type in ("group", "supergroup")

    # Установка 4-значного PIN в ЛС
    if PIN_WAIT.get(uid):
        if re.fullmatch(r"\d{4}", text):
            with LOCK:
                db = load_db()
                _, p = get_or_create_player(db, message.from_user)
                p["wallet_pin"] = text
                save_db(db)
            PIN_WAIT.pop(uid, None)
            bot.reply_to(message, "🔒 Пароль кошелька сохранён. Теперь ворам придётся угадывать его.")
        else:
            bot.reply_to(message, "Нужно ровно 4 цифры, например: <code>1337</code>.")
        return

    # Проверка PIN при попытке кражи (reply на запрос пароля)
    if message.reply_to_message and re.fullmatch(r"\d{4}", text):
        day = today_msk()
        matched_key = None
        for key, st in list(STEAL_ATTEMPTS.items()):
            cid_k, th_k, vic_k = key
            if cid_k == str(message.chat.id) and th_k == uid and st["expires"] >= int(time.time()):
                matched_key = key
                break
        if matched_key:
            _, thief_uid, victim_uid = matched_key
            st = STEAL_ATTEMPTS[matched_key]
            with LOCK:
                db = load_db()
                victim = db["players"].get(victim_uid)
                thief = db["players"].get(thief_uid)
                if not victim or not thief:
                    STEAL_ATTEMPTS.pop(matched_key, None)
                    return
                ensure_p(victim)
                ensure_p(thief)
                if text == (victim.get("wallet_pin") or ""):
                    STEAL_ATTEMPTS.pop(matched_key, None)
                    db["steal_usage"][thief_uid] = day
                    if int(victim.get("dubls", 0)) < STEAL_AMOUNT:
                        save_db(db)
                        bot.reply_to(message, f"Пароль угадал, но у {html.escape(mention(victim))} пусто. Лох.")
                        return
                    victim["dubls"] = int(victim.get("dubls", 0)) - STEAL_AMOUNT
                    thief["dubls"] = int(thief.get("dubls", 0)) + STEAL_AMOUNT
                    save_db(db)
                    bot.reply_to(message, f"🔓 Пароль взломан! {html.escape(mention(thief))} забрал <b>{STEAL_AMOUNT}</b> дублей у {html.escape(mention(victim))}.")
                    return
                st["tries"] -= 1
                if st["tries"] <= 0:
                    STEAL_ATTEMPTS.pop(matched_key, None)
                    db["steal_usage"][thief_uid] = day
                    save_db(db)
                    bot.reply_to(message, "❌ Все 3 попытки мимо! Ты лох, кража сорвалась.")
                else:
                    bot.reply_to(message, f"❌ Неверный пароль. Осталось попыток: <b>{st['tries']}</b>.")
            return

    if is_grp:
        mn = f"@{message.from_user.username}" if message.from_user.username else (message.from_user.first_name or "бродяга")
        with LOCK:
            db = load_db()
            db["recent_msgs"].append({
                "chat_id": str(message.chat.id), "msg_id": message.message_id,
                "uid": message.from_user.id, "mention": mn, "text": text, "ts": int(time.time()),
            })
            db["recent_msgs"] = db["recent_msgs"][-500:]
            save_db(db)

    if low in ("бэкап", "бекап"):
        cmd_backup(message)
        return
    if low == "рестор":
        cmd_restore(message)
        return
    if low in ("кошелек", "кошелёк", "баланс", "дубли"):
        cmd_wallet(message)
        return
    if low in ("играть", "своя игра"):
        cmd_game(message)
        return
    if low in ("вызвать мусоров", "мусора", "копы"):
        cmd_cops(message)
        return
    if low == "украсть" or low.startswith("украсть "):
        handle_steal(message)
        return

    m = re.match(r"^(?:/mem|/meme|мем)(?:\s+(.*))?$", text, flags=re.IGNORECASE | re.DOTALL)
    if m:
        cap = (m.group(1) or "").strip() or pick_u(["УЕБИЩЕ +10000", "ПИДОРАСНЯ В СБОРЕ", "АБСУРД, БЛЯТЬ"])
        cid = str(message.chat.id)
        with LOCK:
            db = load_db()
            pool = list(db.get("recent_media", {}).get(cid, []))
        chat_raw = None
        for fid in reversed(pool[-15:]):
            chat_raw = _dl(fid)
            if _open_rgb(chat_raw):
                break
            chat_raw = None
        meme_raw = _dl_url(f"https://api.memegen.link/images/doge/ТРЭШХАУС/{urllib.request.quote(cap[:40])}.png?width=800")
        if not _open_rgb(meme_raw):
            meme_raw = _dl_url(fb_img(random.randint(1, 99999)))
        col = _make_collage(chat_raw, meme_raw, cap) if (chat_raw and meme_raw) else None
        if col:
            bot.send_photo(message.chat.id, col, caption=html.escape(cap))
        else:
            card = _make_card(cap, message.message_id)
            if card:
                bot.send_photo(message.chat.id, card, caption=html.escape(cap))
            else:
                bot.send_message(message.chat.id, html.escape(cap))
        return

    if low.startswith("исказить"):
        src = text[len("исказить"):].strip()
        if not src and message.reply_to_message:
            src = message.reply_to_message.text or ""
        bot.reply_to(message, html.escape(distort(src or "ничего не сказал")))
        return

    if is_grp and low in ("рейтинг", "топ", "rating"):
        cmd_rating(message)
        return

    ensure_bot()
    if "трешняк" in low or (BOT_USER and f"@{BOT_USER}" in low) or "?" in text:
        with LOCK:
            db = load_db()
            p = db["players"].get(uid)
        bot.reply_to(message, html.escape(tresh(text, mention(p) if p else (message.from_user.first_name or ""))))

@bot.callback_query_handler(func=lambda call: True)
def on_cb(call):
    data = call.data or ""
    uid = str(call.from_user.id)
    cid = call.message.chat.id

    if data == "m:wallet":
        bot.answer_callback_query(call.id)
        with LOCK:
            db = load_db()
            _, p = get_or_create_player(db, call.from_user)
            save_db(db)
            txt = wallet_txt(p)
        bot.send_message(cid, txt)
        return

    if data == "m:pin":
        bot.answer_callback_query(call.id)
        PIN_WAIT[uid] = True
        bot.send_message(cid, "🔒 Напиши пароль из 4 цифр для защиты кошелька (например, <code>4821</code>).")
        return

    if data == "m:game":
        bot.answer_callback_query(call.id)
        send_jeopardy_themes(cid, uid)
        return

    if data == "m:rating":
        bot.answer_callback_query(call.id)
        with LOCK:
            db = load_db()
            txt = rating_txt(db)
        bot.send_message(cid, txt)
        return

    if data == "m:shop":
        bot.answer_callback_query(call.id)
        bot.send_message(cid, "🛒 <b>Магазин</b>\nПокупки списывают <b>дубли</b>.", reply_markup=shop_kb())
        return

    if data.startswith("buy:"):
        item = data.split(":", 1)[1]
        if item in SHOP_ITEMS:
            title, cost = SHOP_ITEMS[item]
            with LOCK:
                db = load_db()
                _, p = get_or_create_player(db, call.from_user)
                if int(p.get("dubls", 0)) < cost:
                    bot.answer_callback_query(call.id, f"Не хватает дублей ({p.get('dubls', 0)}/{cost}).", show_alert=True)
                    return
                p["dubls"] = int(p.get("dubls", 0)) - cost
                p["trophies"].append(item)
                save_db(db)
                mn = mention(p)
            bot.answer_callback_query(call.id, f"Куплено: {title}")
            send_shop_pic(cid, item, cap=f"{title} куплено за <b>{cost}</b> дублей! {html.escape(mn)}")
            return

        if item == "quick":
            with LOCK:
                db = load_db()
                _, p = get_or_create_player(db, call.from_user)
                if int(p.get("dubls", 0)) < QUICK_EXTRA_COST:
                    bot.answer_callback_query(call.id, f"Нужно {QUICK_EXTRA_COST} дублей.", show_alert=True)
                    return
                p["dubls"] = int(p.get("dubls", 0)) - QUICK_EXTRA_COST
                ex = p.get("extra_quick") or {"date": "", "count": 0}
                if ex.get("date") != today_msk():
                    ex = {"date": today_msk(), "count": 0}
                ex["count"] = int(ex.get("count", 0)) + 1
                p["extra_quick"] = ex
                save_db(db)
                lim = quick_limit(p)
            bot.answer_callback_query(call.id, "Доп. быстрое задание куплено!")
            bot.send_message(cid, f"⚡ {html.escape(mention(p))} купил доп. быстрое задание! Лимит сегодня: <b>{lim}</b>.")
            return

    # Своя игра: выбор темы -> номинала -> ответ
    if data.startswith("jg:t:"):
        _, _, gid, t_pref = data.split(":", 3)
        sess = GAME_SESSIONS.get(gid)
        if not sess or sess["uid"] != uid:
            bot.answer_callback_query(call.id, "Не твоя игра.", show_alert=True)
            return
        theme = next((k for k in JEOPARDY_PACKS if k.startswith(t_pref)), None)
        if not theme:
            return
        sess["theme"] = theme
        kb = types.InlineKeyboardMarkup(row_width=5)
        kb.add(*[types.InlineKeyboardButton(str(v), callback_data=f"jg:v:{gid}:{v}") for v in (100, 200, 300, 400, 500)])
        bot.answer_callback_query(call.id)
        bot.edit_message_text(f"🎮 <b>{html.escape(theme)}</b>\nВыбирай стоимость вопроса:", cid, call.message.message_id, reply_markup=kb)
        return

    if data.startswith("jg:v:"):
        _, _, gid, val_s = data.split(":", 3)
        sess = GAME_SESSIONS.get(gid)
        if not sess or sess["uid"] != uid:
            bot.answer_callback_query(call.id, "Не твоя игра.", show_alert=True)
            return
        val = int(val_s)
        q_text, opts, ans_idx = JEOPARDY_PACKS[sess["theme"]][val]
        sess["val"] = val
        sess["ans"] = ans_idx
        kb = types.InlineKeyboardMarkup(row_width=2)
        for i, opt in enumerate(opts):
            kb.add(types.InlineKeyboardButton(opt, callback_data=f"jg:a:{gid}:{i}"))
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            f"❓ <b>{html.escape(sess['theme'])} — {val} дублей</b>\n\n{html.escape(q_text)}",
            cid, call.message.message_id, reply_markup=kb,
        )
        return

    if data.startswith("jg:a:"):
        _, _, gid, idx_s = data.split(":", 3)
        sess = GAME_SESSIONS.pop(gid, None)
        if not sess or sess["uid"] != uid:
            bot.answer_callback_query(call.id, "Не твоя игра.", show_alert=True)
            return
        idx = int(idx_s)
        ok = idx == sess["ans"]
        day = today_msk()
        with LOCK:
            db = load_db()
            _, p = get_or_create_player(db, call.from_user)
            usage = db.setdefault("game_usage", {}).get(uid) or {"date": day, "count": 0, "locked": False}
            if usage.get("date") != day:
                usage = {"date": day, "count": 0, "locked": False}
            usage["count"] = int(usage.get("count", 0)) + 1
            if ok:
                p["dubls"] = int(p.get("dubls", 0)) + int(sess["val"])
            else:
                usage["locked"] = True
            db["game_usage"][uid] = usage
            save_db(db)
        bot.answer_callback_query(call.id, f"+{sess['val']} дублей!" if ok else "Ошибка!")
        if ok:
            bot.edit_message_text(f"✅ Верно! <b>{html.escape(mention(p))}</b> получает <b>+{sess['val']}</b> дублей.", cid, call.message.message_id)
        else:
            bot.edit_message_text(f"❌ Мимо! <b>{html.escape(mention(p))}</b> сегодня больше не играет в Свою игру.", cid, call.message.message_id)
        return

    # Откуп от мусоров
    if data.startswith("cops:"):
        _, act, eid = data.split(":", 2)
        ev = COPS_EVENTS.get(eid)
        if not ev or ev.get("done"):
            bot.answer_callback_query(call.id, "Уже закрыто.")
            return
        if uid != ev["uid"]:
            bot.answer_callback_query(call.id, "Не тебя прессуют!", show_alert=True)
            return
        ev["done"] = True
        with LOCK:
            db = load_db()
            p = db["players"].get(uid)
            if not p:
                return
            ensure_p(p)
            mn = mention(p)
            if act == "pay" and int(p.get("dubls", 0)) >= COPS_BRIBE:
                p["dubls"] = int(p.get("dubls", 0)) - COPS_BRIBE
                save_db(db)
                bot.answer_callback_query(call.id, "Откупился!")
                bot.edit_message_text(f"💸 {html.escape(mn)} откупился от мусоров за <b>{COPS_BRIBE}</b> дублей.", cid, call.message.message_id)
                return
            p["score"] = int(p.get("score", 0)) - 2
            trophy = "🐓 унижен мусорами, петух"
            if trophy not in p["trophies"]:
                p["trophies"].append(trophy)
            save_db(db)
        bot.answer_callback_query(call.id, "Приняли!")
        bot.edit_message_text(f"🚨 {html.escape(mn)} не откупился: <b>-2 балла</b> и трофей <b>{trophy}</b>.", cid, call.message.message_id)
        return

    if data.startswith("qt:ok:"):
        tid = data.split(":", 2)[2]
        qt = QUICK_TASKS.get(tid)
        if not qt or qt["done"] or qt["uid"] != uid:
            bot.answer_callback_query(call.id, "Не твоё задание.", show_alert=True)
            return
        qt["done"] = True
        PENDING.discard(uid)
        with LOCK:
            db = load_db()
            p = db["players"].get(uid)
            if p:
                ensure_p(p)
                p["score"] = int(p.get("score", 0)) + 2
                save_db(db)
        bot.answer_callback_query(call.id, "+2 балла!")
        bot.edit_message_text(f"✅ Быстрое задание засчитано: <b>+2 балла</b>.", cid, call.message.message_id)
        return

    bot.answer_callback_query(call.id, "Ок")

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

def bg_loop():
    gid = _group_chat_int()
    while True:
        try:
            now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
            day = now.date().isoformat()
            fc, to_send = None, []
            with LOCK:
                db = load_db()
                if gid and now.hour == MORNING_H and db.get("last_forecast") != day:
                    ps = [p for p in db["players"].values() if not p.get("eliminated")] or list(db["players"].values())
                    if ps:
                        lines = ["☀️ <b>Доброе утро, падлы!</b>", ""]
                        for p in ps[:20]:
                            lines.append(f"• {html.escape(mention(p))} — {random.choice(F_MORN)}, {random.choice(F_EVENT)}, {random.choice(F_END)}.")
                        fc = "\n".join(lines)
                        db["last_forecast"] = day
                if now.hour >= TASK_H:
                    for uid, p in db["players"].items():
                        ensure_p(p)
                        if p.get("eliminated") or (p.get("task") or {}).get("date") == day:
                            continue
                        txt, seed = random.choice(TASKS)
                        im = img_url(seed)
                        p["task"] = {"date": day, "text": txt, "img": im}
                        to_send.append((uid, txt, im))
                save_db(db)
            if fc and gid:
                bot.send_message(gid, fc)
            for uid, txt, im in to_send:
                try:
                    send_pic(int(uid), im, f"🎯 <b>Задание дня</b>\n{html.escape(txt)}", seed=uid)
                except Exception:
                    pass
        except Exception as e:
            print("[BG]", e)
        time.sleep(60)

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
    run_polling()
