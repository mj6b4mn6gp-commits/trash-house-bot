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

DB_FILE = "db.json"
LOCK = threading.Lock()
WEEK = 7 * 86400
PROOF_VOTE = 86400
PROOF_MIN = 6
MORNING_H = 9
TASK_H = 20
MIMIC_SEC = 600
Q_TASK_SEC = 300
Q_VOTE_SEC = 600
Q_MAX_DAY = 3

PENDING = set()
BOT_ID = None
BOT_USER = None
RECENT = deque(maxlen=400)
R_LOCK = threading.Lock()
GAMES = {}
COPS_WAIT = {}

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
QMAX = sum(p for _, p in QUIZ)
TITLES = [
    (10, "Домашний пирожочек", "Трэш — забыть пакет на кассе."),
    (25, "Юный авантюрист", "Пару раз помотало, но культурно."),
    (45, "Ветеран вписок", "Уважаемый на районе, лор есть."),
    (65, "Мастер ТрЕшХаУса", "Пора заводить канал и донаты."),
    (999, "Легенда, выживший вопреки", "Прошёл ультра-хард."),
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
    "Выпить рюмку водки без запивона (или безалкогольный аналог) и записать кружок",
    "Сделать 3 больших глотка любого напитка и записать кружок",
    "Съесть ложку горчицы и не запивать 30 секунд",
    "Съесть лимон целиком без сахара",
    "Спеть куплет любой песни в кружок",
    "Скороговорка «Карл у Клары украл кораллы» 3 раза быстро",
    "10 приседаний и короткая песня",
    "Намазать лицо едой и показать кружок",
    "Сказать в кружок «Я уебище, блять» 3 раза",
    "Станцевать 10 сек без музыки",
    "Показать язык и изобразить собаку 5 сек",
    "Крикнуть «ААААА» в кружок 3 сек",
    "Селфи с нелепой рожей и кружок",
    "Изобразить пьяного и упасть на 5 сек",
    "Сказать комплимент первому в чате",
    "Частушка про падик",
    "Показать «козу» и сказать «я крутой»",
    "5 отжиманий от пола",
    "Сказать «я гандон» и поклониться",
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
    "сука", "блять", "пиздец", "уебище", "гандон", "мразота", "давалка", "шалава",
    "грязнулька", "шлюха", "пидор", "ебень", "марамойка", "швабра", "пидорок",
    "униженный петух", "долбоёб", "мудак", "гнида подъездная", "чмошник",
    "позор нации", "кусок дерьма", "ебанат", "пиздабол", "сучара",
]
ADVICE = [
    "не усложняй: чем проще относишься, тем меньше роешь себе яму.",
    "главное — не молчать до последнего, если уже подрывает.",
    "сначала разберись, чего хочешь сам, потом слушай чужих.",
    "не лезь на рожон сгоряча, утром покажется проще.",
    "не позволяй тратить своё время безнаказанно.",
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
HUMAN = {
    "thanks": ["пожалуйста, блять", "да не за что, сука", "обращайся, мразота", "не за что, гандон", "пожалуйста, уебище", "да ладно, хули там"],
    "greeting": ["привет, блять", "здарова, сука", "о, явился, мразота", "привет, уебище", "здорово, гандон", "хай, пидор"],
    "how_are": ["нормально, блять, а у тебя?", "как в падике, сука, а ты как?", "живой, мразота, а ты?", "держусь, гандон, а ты?"],
    "bye": ["пока, блять", "давай, сука", "до связи, мразота", "иди, уебище", "вали, гандон"],
    "compliment": ["да я знаю, блять", "спасибо, сука", "ладно, уговорил, мразота", "я и так охуенен, уебище"],
    "insult": ["сам такой, блять", "да пошёл ты, сука", "слышь, мразота, потише", "иди нахуй, гандон"],
    "question": ["хрен знает, блять", "а хуй его знает, сука", "да по-разному, мразота", "ты сам-то как думаешь, уебище?"],
}
H_IN = ["Слышь,", "Ну,", "Бля,", "Короче,", "Эй,", ""]
H_OUT = ["и не спорь.", "факт.", "точка.", "такие дела.", "вот так.", ""]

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
    "обоссышься от смеха/страха на остановке",
    "встретишь бывшую/бывшего с новым",
    "застрянешь в лифте с алкашом, который начнёт философствовать",
    "тебя обосрёт голубь прямо на голову",
    "купишь шаурму, а она вчерашняя",
]
F_MID = [
    "потом зайдёшь в пятёрочку",
    "после этого зайдёшь в магаз за бухлом/пельменями",
    "потом встретишь кота, который посмотрит как на уебище",
    "дальше пойдёшь на работу/учёбу и там начнётся цирк",
    "решишь «а похуй» и пойдёшь гулять",
]
F_END = [
    "вечером будешь бухать на лавке и вспоминать молодость",
    "к ночи накроет философией, будешь смотреть в потолок",
    "вечером обосрёшься от смеха с пацанами в чате",
    "к ночи уснёшь в одежде, не досмотрев сериал",
]
F_TAIL = ["Вот такой расклад, блять.", "Камю бы оценил, сука.", "Запомни этот прогноз, мразота."]

GEN_TOPIC = [
    "Про «{t}» скажу так: не парься, всё решается по шагам, блять.",
    "«{t}» — это как падик без света: страшно, но пройти можно.",
    "По поводу «{t}»: не надейся на лучшее, готовься к веселому, сука.",
    "Про «{t}»: главное — не паниковать раньше времени, мразота.",
]
GEN_NO_TOPIC = [
    "Понял, блять. Только не гоняй мысли по кругу.",
    "Ну ты и выдал, сука. Ладно, подумаю.",
    "Бывает, мразота. Главное — не загоняйся.",
    "Слышу тебя, блять. Давай без лишней драмы.",
    "Ок, принял, мразота. Держимся.",
    "Вот это поворот, сука. Теперь понятно.",
    "Не парься, мразота. Прорвёмся.",
]

# Мини-игра по присланным биографиям треш-блогеров
BLOGGER_QUIZ = [
    {"q": "Кто основал группу Kunteynir и снялся в «В поисках лёгких денег»?", "opts": ["Паша Техник", "Олег Монгол", "Влад Кадони", "Фрося"], "a": 0},
    {"q": "Кто умер в Таиланде в апреле 2025 после передозировки и сепсиса?", "opts": ["Лапа Хапа", "Паша Техник", "Людмурик", "Сплитика"], "a": 1},
    {"q": "Кого называют «королевой помойки»?", "opts": ["Юля Финесс", "Ксанни Банни", "Иришка Чики-Пики", "Лапа Хапа"], "a": 1},
    {"q": "Кто прославился роликами из Burger King и сожжением Нового Завета?", "opts": ["Фрося", "Сплитика", "Юля Финесс", "Ксанни Банни"], "a": 2},
    {"q": "Кто на Twitch разбивал гитару и носил «джокерский» грим?", "opts": ["Сплитика", "Фрося", "Ксанни Банни", "Людмурик"], "a": 0},
    {"q": "Кто получил 15 суток за перформанс с биотуалетом в фастфуде?", "opts": ["Юля Финесс", "Фрося", "Сплитика", "Иришка Чики-Пики"], "a": 1},
    {"q": "Кто из Хакасии и судим за побои сковородкой в 2009?", "opts": ["Людмурик", "Иришка Чики-Пики", "Ксанни Банни", "Лапа Хапа"], "a": 1},
    {"q": "Кто патриарх хакасской треш-сцены и боец поп-ММА (4 победы из 6)?", "opts": ["Паша Техник", "Олег Монгол", "Влад Кадони", "Паша Безумный"], "a": 1},
    {"q": "Кто скончался в 24 года в 2026 под Гатчиной?", "opts": ["Лапа Хапа", "Ксанни Банни", "Сплитика", "Фрося"], "a": 0},
    {"q": "Кто ведёт стримы с сыном Андреем как «Гобзавр и Людмурик»?", "opts": ["Людмила Яшина", "Ирина Ильина", "Дарья Умнова", "Варвара Макарова"], "a": 0},
    {"q": "Кто «потомственный маг» и ведущий «Дома-2»?", "opts": ["Олег Монгол", "Влад Кадони", "Паша Техник", "Паша Безумный"], "a": 1},
]

def pick_u(items):
    if not items: return ""
    with R_LOCK:
        fr = [x for x in items if x not in RECENT]
        ch = random.choice(fr if fr else items)
        RECENT.append(ch)
    return ch

def mention(p):
    if not p: return "бродяга"
    u = (p.get("username") or "").strip()
    return f"@{u}" if u else (p.get("name") or "бродяга")

def pname(p): return (p or {}).get("name") or "бродяга"

def img_url(seed):
    s = str(seed)
    tag = IMGS.get(s) or DARK[zlib.crc32(s.encode()) % len(DARK)]
    return f"https://loremflickr.com/800/600/{tag}?lock={(zlib.crc32(s.encode()) % 9000) + 1}"

def fb_img(seed):
    return f"https://picsum.photos/seed/{(zlib.crc32(str(seed).encode()) % 9000) + 1}/800/600?grayscale&blur=1"

def philo(rep, name=""):
    l = (rep or "").lower()
    if "камю" in l: pool = PHILO_K
    elif "ницше" in l: pool = PHILO_N
    elif any(w in l for w in ("смерть", "умереть", "бренность", "вечность", "тлен")): pool = PHILO_D
    else: pool = PHILO_K + PHILO_N
    a = pick_u(pool)
    if name and random.random() < 0.4: a = f"{name}, {a}"
    return a

def fortune_text():
    s = f"🔮 {random.choice(F_MORN)}, {random.choice(F_EVENT)}. {random.choice(F_MID)}, {random.choice(F_END)}. {random.choice(F_TAIL)}"
    if random.random() < 0.5: s += f" ({random.choice(TRASH)})"
    return s

def human(cat, name=""):
    base = pick_u(HUMAN.get(cat, []))
    if not base: return None
    r = base
    if name and random.random() < 0.5: r = f"{name}, {r}"
    if random.random() < 0.4: r = f"{pick_u(H_IN)} {r}".strip()
    if random.random() < 0.4: r = f"{r} {pick_u(H_OUT)}".strip()
    return r

def sglypa_q(db, chat_id=None):
    now = int(time.time())
    pool = [
        m for m in db.get("recent_msgs", [])
        if m.get("text") and len(m["text"].strip()) >= 6
        and (chat_id is None or str(m.get("chat_id")) == str(chat_id))
        and now - int(m.get("ts", 0)) <= 7 * 86400 and m.get("uid") != BOT_ID
    ]
    if len(pool) < 3: return None
    m = random.choice(pool)
    q = m["text"].strip().replace("\n", " ")[:160]
    mn = m.get("mention") or "бродяга"
    return html.escape(random.choice([
        f"Слышь, {mn}, ты же писал: «{q}» — это пиздец, блять.",
        f"А помнишь, {mn}, «{q}»? До сих пор ору, сука.",
        f"Цитата дня от {mn}: «{q}». Ну ты и выдал, мразота.",
        f"{mn} когда-то сказал: «{q}». С тех пор всё пошло по пизде.",
    ]))[:3900]

def tresh(rep, name="", db=None, chat_id=None):
    raw = (rep or "").strip(); low = raw.lower()
    q = raw[low.find("трешняк") + 7:].strip(" ,.!?-—:;") if "трешняк" in low else raw
    ql = q.lower()
    if any(k in ql for k in PHILO_KEYS): return philo(ql, name)
    if db is not None and random.random() < 0.4:
        sq = sglypa_q(db, chat_id)
        if sq: return sq
    suf = f", {name}" if name else ""
    c = []
    if any(w in ql for w in ("привет", "здарова", "хай", "ку")):
        c += [f"О, привет{suf}. Чё как сам?", f"Здарова{suf}. Явился — уже хорошо."]
    elif any(w in ql for w in ("как дела", "как ты", "че как")):
        c += [f"Да нормально{suf}, слежу за вами. А у тебя как?", f"Как обычно: то норм, то всех послать хочется."]
    else:
        words = [w for w in re.findall(r"[а-яёa-z0-9]{3,}", ql) if w not in ("трешняк", "это", "как", "что", "мне", "тебя")]
        t = max(words, key=len) if words else ""
        if t: c += [x.format(t=t) for x in GEN_TOPIC]
        c += GEN_NO_TOPIC
    a = pick_u(list(dict.fromkeys(c)))
    if random.random() < 0.5: a += " " + random.choice(TRASH) + "."
    return a

def distort(t):
    raw = (t or "").strip()
    if not raw: return "хуйня какая-то"
    vmap = {"а": "о", "о": "а", "е": "и", "и": "е", "я": "е", "у": "ю"}
    out = []
    for w in raw.split():
        if len(w) <= 2: out.append(w); continue
        ch = list(w)
        if len(ch) >= 4 and random.random() < 0.6:
            i = random.randint(1, len(ch) - 2); ch[i], ch[i - 1] = ch[i - 1], ch[i]
        for i, x in enumerate(ch):
            if x.lower() in vmap and random.random() < 0.4: ch[i] = vmap[x.lower()]
        out.append("".join(ch))
    return f"слышь, «{' '.join(out)[:270]}» — понял, да?"

DEFAULT_DB = {
    "players": {}, "quiz": {}, "chats": {}, "proofs": {}, "counters": {"proof": 0},
    "last_forecast": None, "last_task": None, "recent_media": {}, "recent_msgs": [],
    "last_mention": 0, "learned": [], "mimic": {}, "quick_tasks": {}, "quick_counts": {},
    "used_memes": [], "packs": {}, "cops_events": {}, "last_cops_date": None,
    "shop_pics": {"beer": None, "vodka": None, "dose": None},
}

def save_db(d):
    tmp = DB_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DB_FILE)

def load_db():
    if not os.path.exists(DB_FILE):
        d = json.loads(json.dumps(DEFAULT_DB)); save_db(d); return d
    with open(DB_FILE, "r", encoding="utf-8") as f:
        d = json.load(f)
    for k, v in DEFAULT_DB.items(): d.setdefault(k, json.loads(json.dumps(v)))
    return d

def is_adm(uid): return not ADMINS or str(uid) in ADMINS

def lvl(p):
    s = p.get("score", 0)
    return "Бюджет" if s >= 35 else "Целевик" if s >= 25 else "Платник" if s >= 15 else "Отчислен"

def ensure_p(p):
    p.setdefault("dubls", 0); p.setdefault("trophies", []); p.setdefault("statuses", [])
    p.setdefault("extra_quick", {"date": "", "count": 0})

def new_player(name, username):
    return {
        "name": name, "username": username, "score": 0, "quiz_done": False,
        "quiz_score": 0, "eliminated": False, "task": None, "tag": "",
        "dubls": 0, "trophies": [], "statuses": [], "extra_quick": {"date": "", "count": 0},
    }

def rating_txt(db):
    if not db["players"]: return "<b>ТрЕшХаУс</b>\nПока никого."
    ordp = sorted(db["players"].items(), key=lambda kv: (bool(kv[1].get("eliminated")), -float(kv[1].get("score", 0))))
    lines = ["<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>"]
    for i, (_, p) in enumerate(ordp, 1):
        st = "тест пройден" if p.get("quiz_done") else "ждёт тест"
        el = " ☠️ ВЫГНАН" if p.get("eliminated") else ""
        lines.append(f"{i}. <b>{html.escape(pname(p))}</b> — {p.get('score', 0)} балл ({lvl(p)}, {st}){el}")
    return "\n".join(lines)

def menu_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("Вписать/сменить имя", callback_data="m:name"),
        types.InlineKeyboardButton("Тест новичка", callback_data="m:quiz"),
        types.InlineKeyboardButton("Рейтинг", callback_data="m:rating"),
        types.InlineKeyboardButton("Моё задание", callback_data="m:mytask"),
        types.InlineKeyboardButton("Сдать пруф", callback_data="m:submit"),
        types.InlineKeyboardButton("Карточка", callback_data="m:card"),
        types.InlineKeyboardButton("Магазин", callback_data="m:shop"),
        types.InlineKeyboardButton("Голосование на вылет", callback_data="m:vpanel"),
    )
    return kb

def shop_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🍺 Пиво — 150", callback_data="buy:beer"),
        types.InlineKeyboardButton("🍾 Водка — 300", callback_data="buy:vodka"),
        types.InlineKeyboardButton("💉 Доза — 500", callback_data="buy:dose"),
        types.InlineKeyboardButton("⚡ Доп. быстрое — 200", callback_data="buy:quick"),
        types.InlineKeyboardButton("🛡 Откуп от копов — 800", callback_data="buy:cops"),
    )
    return kb

def health():
    port = int(os.environ.get("PORT", "10000"))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"OK")
        def log_message(self, *a): return
    srv = HTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

def ensure_bot():
    global BOT_ID, BOT_USER
    if BOT_ID is None:
        try:
            me = bot.get_me(); BOT_ID = me.id; BOT_USER = (me.username or "").lower()
        except Exception as e: print("[INFO]", e)

def send_pic(cid, url, cap="", kb=None, seed="dark"):
    try: return bot.send_photo(cid, url, caption=cap, reply_markup=kb)
    except Exception:
        try: return bot.send_photo(cid, fb_img(seed), caption=cap, reply_markup=kb)
        except Exception: return bot.send_message(cid, cap or "Картинка не загрузилась", reply_markup=kb)

def today_msk():
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).date().isoformat()

def assign_task(p, day=None):
    day = day or today_msk()
    txt, seed = random.choice(TASKS); im = img_url(seed)
    p["task"] = {"date": day, "text": txt, "img": im, "status": "pending", "proof_id": None}
    return txt, im

def dm_task(uid, txt, im):
    try:
        send_pic(int(uid), im, f"🎯 <b>Треш-задание на сегодня</b>\n\n{html.escape(txt)}\n\n📸 Пришли фото/видео-пруф в этот чат.", seed=uid)
        return True
    except Exception: return False

def find_p(db, target):
    t = (target or "").strip().lstrip("@").lower()
    if not t: return None, None
    for uid, p in db["players"].items():
        if t in {str(uid).lower(), (p.get("username") or "").lower(), (p.get("name") or "").lower(), (p.get("tag") or "").lower()}:
            return uid, p
    return None, None

def q_count(db, uid):
    r = db.get("quick_counts", {}).get(str(uid))
    return int(r.get("count", 0)) if r and r.get("date") == today_msk() else 0

def q_inc(db, uid):
    t = today_msk()
    r = db.setdefault("quick_counts", {}).get(str(uid))
    if not r or r.get("date") != t:
        r = {"date": t, "count": 0}; db["quick_counts"][str(uid)] = r
    r["count"] = int(r.get("count", 0)) + 1

def quick_limit(p):
    base = Q_MAX_DAY
    if p:
        ensure_p(p)
        ex = p.get("extra_quick") or {}
        if ex.get("date") == today_msk(): base += int(ex.get("count", 0))
    return base

def q_active(db, tuid):
    for qt in db.get("quick_tasks", {}).values():
        if str(qt.get("target_uid")) == str(tuid) and qt.get("status") in ("pending", "accepted", "voting"):
            return qt
    return None

def offer_quick(cid, tuid, tp, init_uid):
    with LOCK:
        db = load_db()
        if tp.get("eliminated"): return "Игрок выгнан."
        if q_active(db, tuid): return "Уже есть активное быстрое задание."
        ensure_p(tp)
        if q_count(db, tuid) >= quick_limit(tp): return "Лимит быстрых заданий на сегодня."
        tid = f"q{int(time.time())}{random.randint(100,999)}"
        db.setdefault("quick_tasks", {})[tid] = {
            "id": tid, "chat_id": cid, "target_uid": str(tuid),
            "target_mention": mention(tp), "initiator_uid": str(init_uid),
            "status": "pending", "task": random.choice(Q_TASKS), "created_at": int(time.time()),
            "accepted_at": 0, "deadline": 0, "vote_ends_at": 0, "video_file_id": None,
            "votes": {}, "yes": 0, "no": 0,
        }
        save_db(db)
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton("✅ Готов взять", callback_data=f"qk:accept:{tid}"),
           types.InlineKeyboardButton("❌ Отказаться", callback_data=f"qk:decline:{tid}"))
    bot.send_message(cid, f"🎯 <b>{html.escape(mention(tp))}</b>, тебе предлагают <b>быстрое задание</b>!\n\nСнять кружок за 5 минут.\n+2 / -2 балла. Лимит {quick_limit(tp)}.\n\n<b>Ты точно готов?</b>", reply_markup=kb)
    return None

def gen_math():
    out = []
    for _ in range(3):
        a, b = random.randint(2, 12), random.randint(2, 9)
        op = random.choice(["+", "-", "*"])
        if op == "+": out.append({"q": f"{a} + {b}", "a": a + b})
        elif op == "-": out.append({"q": f"{max(a,b)} - {min(a,b)}", "a": abs(a - b)})
        else: out.append({"q": f"{a} * {b}", "a": a * b})
    return out

def process_quick(db, now):
    acts = []
    for tid, qt in list(db.get("quick_tasks", {}).items()):
        st = qt.get("status")
        if st == "accepted" and now >= qt.get("deadline", 0):
            qt["status"] = "voting"; qt["vote_ends_at"] = now + Q_VOTE_SEC
            qt["votes"] = {}; qt["yes"] = 0; qt["no"] = 0
            vst = "получен" if qt.get("video_file_id") else "НЕ получен"
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(types.InlineKeyboardButton("✅ Выполнил", callback_data=f"qv:1:{tid}"),
                   types.InlineKeyboardButton("❌ Не выполнил", callback_data=f"qv:0:{tid}"))
            acts.append((qt["chat_id"], f"⏰ Время вышло! Голосуем по <b>{html.escape(qt['target_mention'])}</b>:\n🎯 {html.escape(qt['task'])}\nКружок: <b>{vst}</b>.", kb))
        elif st == "voting" and now >= qt.get("vote_ends_at", 0):
            passed = qt.get("yes", 0) > qt.get("no", 0) and qt.get("yes", 0) >= 1
            qt["status"] = "done" if passed else "failed"
            p = db["players"].get(str(qt["target_uid"]))
            if p: p["score"] = p.get("score", 0) + (2 if passed else -2)
            acts.append((qt["chat_id"], f"🗳 Итог для {html.escape(qt['target_mention'])}: {'✅ +2' if passed else '❌ -2'}.", None))
    return acts

def spawn_cops(db, day):
    if not GROUP_ID or db.get("last_cops_date") == day: return None
    ps = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
    if not ps: return None
    uid, p = random.choice(ps)
    eid = f"c{int(time.time())}{random.randint(100,999)}"
    db.setdefault("cops_events", {})[eid] = {"eid": eid, "uid": str(uid), "chat_id": GROUP_ID, "status": "pending"}
    db["last_cops_date"] = day
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("💸 Заплатить 800", callback_data=f"cops:pay:{eid}"),
           types.InlineKeyboardButton("🥾 Унизиться", callback_data=f"cops:hum:{eid}"),
           types.InlineKeyboardButton("👊 Побить (решить примеры)", callback_data=f"cops:fight:{eid}"))
    return (int(GROUP_ID), f"🚨 <b>Копы напали на {html.escape(mention(p))}!</b>\nВыбирай:", kb)

def fin_proof(db, pid, force=False):
    pr = db["proofs"].get(pid)
    if not pr or pr.get("status") != "voting": return None
    if not force and time.time() < pr.get("ends_at", 0): return None
    tot = pr.get("yes", 0) + pr.get("no", 0)
    ok = tot >= PROOF_MIN and pr.get("yes", 0) > pr.get("no", 0)
    pr["status"] = "passed" if ok else "failed"
    p = db["players"].get(pr["uid"])
    if p and p.get("task") and p["task"].get("proof_id") == pid:
        p["task"]["status"] = "done" if ok else "failed"
    if ok and p: p["score"] = p.get("score", 0) + 2
    return f"Подсчёт <b>{html.escape(pname(p))}</b>: 👍{pr['yes']} 👎{pr['no']} → {'✅ +2' if ok else '❌ 0'}."

def bg_loop():
    while True:
        try:
            now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
            day = now.date().isoformat()
            to_send, pres, fc, el, qacts, cops_act = [], [], None, [], [], None
            with LOCK:
                db = load_db()
                for cid, ch in db["chats"].items():
                    v = ch.get("vote")
                    if v and v.get("active") and time.time() >= v.get("ends_at", 0):
                        v["active"] = False
                        if v.get("ballots"):
                            cnt = {}
                            for t in v["ballots"].values(): cnt[t] = cnt.get(t, 0) + 1
                            vic = max(cnt, key=cnt.get)
                            if vic in db["players"] and not db["players"][vic].get("eliminated"):
                                db["players"][vic]["eliminated"] = True
                                el.append((cid, vic, pname(db["players"][vic])))
                for pid, pr in list(db["proofs"].items()):
                    if pr.get("status") == "voting" and (time.time() >= pr.get("ends_at", 0) or (now.hour >= TASK_H and pr.get("date") != day)):
                        t = fin_proof(db, pid, True)
                        if t: pres.append((pr["group_chat_id"], t))
                if GROUP_ID and now.hour == MORNING_H and db.get("last_forecast") != day:
                    ps = [p for p in db["players"].values() if not p.get("eliminated")] or list(db["players"].values())
                    if ps:
                        lines = ["☀️ <b>Доброе утро, падлы!</b>", ""]
                        for p in ps[:20]: lines.append(f"• {html.escape(mention(p))} — {fortune_text().replace('🔮 ', '')}")
                        fc = "\n".join(lines); db["last_forecast"] = day
                if now.hour >= TASK_H:
                    for uid, p in db["players"].items():
                        if p.get("eliminated") or (p.get("task") or {}).get("date") == day: continue
                        txt, im = assign_task(p, day); to_send.append((uid, txt, im))
                qacts = process_quick(db, int(time.time()))
                if now.hour >= 13: cops_act = spawn_cops(db, day)
                save_db(db)
            for cid, t in pres: bot.send_message(int(cid), t)
            if fc and GROUP_ID: bot.send_message(int(GROUP_ID), fc)
            for cid, vic, nm in el: send_pic(cid, img_url("elim"), f"☠️ <b>Выбывание</b>\n<b>{html.escape(nm)}</b> покидает игру.")
            for uid, txt, im in to_send: dm_task(uid, txt, im)
            if to_send and GROUP_ID: bot.send_message(int(GROUP_ID), "уебки, вечернее задание ждёт вас в личке, блять")
            for cid, txt, kb in qacts:
                if kb: bot.send_message(int(cid), txt, reply_markup=kb)
                else: bot.send_message(int(cid), txt)
            if cops_act: bot.send_message(cops_act[0], cops_act[1], reply_markup=cops_act[2])
        except Exception as e: print("[BG]", e)
        time.sleep(60)

def trash_loop():
    time.sleep(random.randint(90 * 60, 120 * 60))
    while True:
        try:
            if GROUP_ID:
                with LOCK:
                    db = load_db()
                    if time.time() - int(db.get("last_mention", 0)) < 90 * 60: wait, msg = 30 * 60, None
                    else:
                        ps = [p for p in db["players"].values() if not p.get("eliminated")] or list(db["players"].values())
                        addr = ", ".join(mention(p) for p in random.sample(ps, min(2, len(ps)))) if ps else "эй, падик"
                        msg = html.escape(f"{addr}, {tresh('трешняк как дела', db=db)}")
                if msg: bot.send_message(int(GROUP_ID), msg)
                time.sleep(wait if not msg else random.randint(210 * 60, 240 * 60))
            else: time.sleep(1800)
        except Exception: time.sleep(1800)

def distort_loop():
    time.sleep(random.randint(90 * 60, 120 * 60))
    while True:
        try:
            if GROUP_ID:
                chosen = None
                with LOCK:
                    db = load_db(); now = int(time.time())
                    fr = [m for m in db["recent_msgs"] if m.get("text") and len(m["text"]) >= 4 and now - m["ts"] <= 86400 and m["uid"] != BOT_ID]
                    if fr:
                        chosen = random.choice(fr)
                        db["recent_msgs"] = [m for m in db["recent_msgs"] if now - m["ts"] <= 172800][-300:]
                        save_db(db)
                if chosen:
                    txt = distort(chosen["text"])
                    try: bot.send_message(int(GROUP_ID), html.escape(f"Слышь, {chosen.get('mention','бродяга')}, {txt}")[:3900], reply_to_message_id=chosen.get("msg_id"))
                    except Exception: bot.send_message(int(GROUP_ID), html.escape(txt)[:3900])
            time.sleep(random.randint(210 * 60, 240 * 60))
        except Exception: time.sleep(1800)

def _dl(fid):
    try: return bot.download_file(bot.get_file(fid).file_path)
    except Exception: return None

def _font(sz):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, sz)
            except Exception: pass
    return ImageFont.load_default()

def _wrap(dr, txt, ft, w):
    out, cur = [], ""
    for x in txt.split():
        t = (cur + " " + x).strip()
        if dr.textbbox((0, 0), t, font=ft)[2] <= w or not cur: cur = t
        else: out.append(cur); cur = x
    if cur: out.append(cur)
    return out

def make_meme(raw, cap):
    if not PIL_OK or not raw: return None
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        if im.width > 1080: im = im.resize((1080, int(im.height * 1080 / im.width)))
        dr = ImageDraw.Draw(im); fs = max(28, im.width // 14); ft = _font(fs)
        ls = _wrap(dr, cap.upper(), ft, im.width - 40); lh = fs + 8; th = len(ls) * lh + 30
        dr.rectangle([0, im.height - th, im.width, im.height], fill=(0, 0, 0))
        y = im.height - th + 15
        for ln in ls:
            w = dr.textbbox((0, 0), ln, font=ft)[2]
            dr.text(((im.width - w) // 2, y), ln, font=ft, fill=(255, 255, 255)); y += lh
        out = io.BytesIO(); im.save(out, "JPEG", quality=88); out.seek(0); return out
    except Exception: return None

def make_item_card(base_raw, label, nick):
    if not PIL_OK: return None
    try:
        im = Image.open(io.BytesIO(base_raw)).convert("RGB") if base_raw else Image.new("RGB", (800, 900), (25, 25, 25))
        if im.width > 900: im = im.resize((900, int(im.height * 900 / im.width)))
        dr = ImageDraw.Draw(im); fs = max(36, im.width // 12); ft = _font(fs)
        ls = _wrap(dr, f"{label} {nick}".upper(), ft, im.width - 40); lh = fs + 10; th = len(ls) * lh + 40
        dr.rectangle([0, im.height - th, im.width, im.height], fill=(0, 0, 0))
        y = im.height - th + 20
        for ln in ls:
            w = dr.textbbox((0, 0), ln, font=ft)[2]
            dr.text(((im.width - w) // 2, y), ln, font=ft, fill=(255, 255, 255)); y += lh
        out = io.BytesIO(); im.save(out, "JPEG", quality=88); out.seek(0); return out
    except Exception: return None

def send_item_pic(cid, kind, p):
    label = {"beer": "ПИВО", "vodka": "ВОДКА", "dose": "ДОЗА"}.get(kind, kind.upper())
    nick = mention(p)
    with LOCK: fid = (load_db().get("shop_pics") or {}).get(kind)
    raw = _dl(fid) if fid else None
    img = make_item_card(raw, label, nick)
    if img:
        try: bot.send_photo(cid, img, caption=f"🥃 {label} для {html.escape(nick)}!"); return
        except Exception: pass
    send_pic(cid, img_url(kind), f"🥃 {label} для {html.escape(nick)}!")

def send_blogger_q(cid):
    g = GAMES.get(cid)
    if not g or g["idx"] >= len(g["qs"]): GAMES.pop(cid, None); return
    q = g["qs"][g["idx"]]
    kb = types.InlineKeyboardMarkup(row_width=2)
    for i, o in enumerate(q["opts"]): kb.add(types.InlineKeyboardButton(o, callback_data=f"bg:{i}"))
    bot.send_message(cid, f"🎮 <b>Вопрос {g['idx']+1}/5:</b>\n{html.escape(q['q'])}", reply_markup=kb)

def start_blogger_game(cid, uid):
    GAMES[cid] = {"uid": uid, "qs": random.sample(BLOGGER_QUIZ, 5), "idx": 0, "score": 0}
    send_blogger_q(cid)

@bot.message_handler(commands=["setitempic"])
@bot.message_handler(commands=["setitempic"])
def cmd_setitempic(m):
    if not is_adm(m.from_user.id):
        return bot.reply_to(m, "Только админ.")
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2 or parts[1].strip() not in ("beer", "vodka", "dose"):
        return bot.reply_to(m, "Формат: /setitempic beer | vodka | dose")
    kind = parts[1].strip()
    fid = None
    if m.reply_to_message and m.reply_to_message.photo:
        fid = m.reply_to_message.photo[-1].file_id
    else:
        with LOCK:
            db = load_db()
            lst = db["recent_media"].get(str(m.chat.id), [])
            if lst:
                fid = lst[-1]
    if not fid:
        return bot.reply_to(m, "Нет фото. Сначала пришли картинку в этот чат, потом напиши /setitempic beer")
    with LOCK:
        db = load_db()
        db.setdefault("shop_pics", {})[kind] = fid
        save_db(db)
   
    if not is_adm(m.from_user.id): return bot.reply_to(m, "Только админ.")
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2 or parts[1].strip() not in ("beer", "vodka", "dose"):
        return bot.reply_to(m, "Ответь на фото: /setitempic beer|vodka|dose")
    src = m.reply_to_message
    if not src or not src.photo: return bot.reply_to(m, "Ответь этой командой на фото.")
    with LOCK:
        db = load_db(); db.setdefault("shop_pics", {})[parts[1].strip()] = src.photo[-1].file_id; save_db(db)
    bot.reply_to(m, f"✅ Картинка «{parts[1].strip()}» сохранена.")

@bot.message_handler(commands=["addpack"])
def cmd_addpack(m):
    parts = (m.text or "").split(maxsplit=1)
    pmap = {"мемы": "meme", "задания": "task", "быстрые": "quick", "утро": "morning", "философия": "philo"}
    if len(parts) < 2 or parts[1].strip().lower() not in pmap:
        return bot.reply_to(m, "Формат: /addpack мемы|задания|быстрые|утро|философия")
    cat = pmap[parts[1].strip().lower()]; cid = str(m.chat.id)
    with LOCK:
        db = load_db(); pool = list(db["recent_media"].get(cid, []))
        if not pool: return bot.reply_to(m, "Нет фото в чате.")
        cur = db.setdefault("packs", {}).setdefault(cat, []); added = 0
        for fid in pool[-60:]:
            if fid not in cur: cur.append(fid); added += 1
        db["packs"][cat] = cur[-500:]; save_db(db)
    bot.reply_to(m, f"✅ Пак «{cat}» +{added}, всего {len(db['packs'][cat])}.")

@bot.message_handler(commands=["shop"])
def cmd_shop(m):
    bot.send_message(m.chat.id, "🛒 Магазин:\n🍺 Пиво — 150\n🍾 Водка — 300\n💉 Доза — 500\n⚡ Доп. быстрое — 200\n🛡 Откуп — 800", reply_markup=shop_kb())

@bot.message_handler(commands=["card"])
def cmd_card(m):
    uid = str(m.from_user.id)
    with LOCK: db = load_db(); p = db["players"].get(uid)
    if not p: return bot.reply_to(m, "Сначала впиши имя.")
    ensure_p(p)
    bot.send_message(m.chat.id, f"🪪 <b>{html.escape(pname(p))}</b>\n🏆 Баллы: {p.get('score',0)} ({lvl(p)})\n💰 Дубли: {p.get('dubls',0)}\n🎖 Трофеи: {', '.join(p.get('trophies') or ['нет'])}\n🚩 Статусы: {', '.join(p.get('statuses') or ['нет'])}\n⚡ Быстрых: {q_count(db, uid)} / {quick_limit(p)}")

@bot.message_handler(commands=["mimic"])
def cmd_mimic(m):
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2: return bot.reply_to(m, "/mimic @username или имя")
    t = parts[1].strip(); cid = str(m.chat.id)
    with LOCK:
        db = load_db(); uid_f, p = find_p(db, t)
        if not p: return bot.reply_to(m, "Не нашёл.")
        db.setdefault("mimic", {})[cid] = {"uid": uid_f, "mention": mention(p), "until": int(time.time()) + MIMIC_SEC}; save_db(db)
    bot.reply_to(m, f"Ок, я <b>{html.escape(mention(p))}</b> на 10 минут.")

@bot.message_handler(commands=["game", "игра"])
def cmd_game(m): start_blogger_game(m.chat.id, str(m.from_user.id))

@bot.message_handler(commands=["backup"])
def cmd_backup(m):
    if not is_adm(m.from_user.id): return
    with open(DB_FILE, "rb") as f: bot.send_document(m.chat.id, f, caption="💾 Бэкап.")

@bot.message_handler(commands=["restore"])
def cmd_restore(m):
    if not is_adm(m.from_user.id): return
    PENDING.add(str(m.from_user.id))
    msg = bot.send_message(m.chat.id, "Пришли db.json документом:")
    bot.register_next_step_handler(msg, do_restore)

def do_restore(m):
    try:
        if not is_adm(m.from_user.id) or not m.document: return
        data = json.loads(bot.download_file(bot.get_file(m.document.file_id).file_path).decode("utf-8"))
        for k, v in DEFAULT_DB.items(): data.setdefault(k, json.loads(json.dumps(v)))
        with LOCK: save_db(data)
        bot.reply_to(m, "✅ Восстановлено!")
    except Exception as e: bot.reply_to(m, f"Ошибка: {e}")
    finally: PENDING.discard(str(m.from_user.id))

@bot.message_handler(commands=["unban"])
def cmd_unban(m):
    if not is_adm(m.from_user.id): return
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2: return
    with LOCK:
        db = load_db(); _, fp = find_p(db, parts[1].strip())
        if fp: fp["eliminated"] = False; save_db(db); bot.reply_to(m, f"✅ {html.escape(pname(fp))} разбанен.")
@bot.message_handler(commands=["setitempic"])
def cmd_setitempic(m):
    if not is_adm(m.from_user.id):
        return bot.reply_to(m, "Только админ.")
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2 or parts[1].strip() not in ("beer", "vodka", "dose"):
        return bot.reply_to(m, "Формат: /setitempic beer | vodka | dose")
    kind = parts[1].strip()
    fid = None
    if m.reply_to_message and m.reply_to_message.photo:
        fid = m.reply_to_message.photo[-1].file_id
    else:
        with LOCK:
            db = load_db()
            lst = db["recent_media"].get(str(m.chat.id), [])
            if lst:
                fid = lst[-1]
    if not fid:
        return bot.reply_to(m, "Нет фото. Сначала пришли картинку в этот чат, потом напиши /setitempic beer")
    with LOCK:
        db = load_db()
        db.setdefault("shop_pics", {})[kind] = fid
        save_db(db)
    bot.reply_to(m, f"✅ Картинка «{kind}» сохранена.")
                    return
            bot.reply_to(m, "📥 Фото сохранено! Теперь напиши отдельным сообщением:\n/setitempic beer (или vodka / dose) — для магазина\n/addpack мемы — для мемов")
            return
    if m.chat.type in ("group", "supergroup"):
        if m.video_note:
            uid = str(m.from_user.id)
            with LOCK:
                db = load_db()
                for qt in db.get("quick_tasks", {}).values():
                    if qt.get("chat_id") == m.chat.id and str(qt.get("target_uid")) == uid and qt.get("status") == "accepted" and time.time() <= qt.get("deadline", 0):
                        qt["video_file_id"] = m.video_note.file_id; save_db(db)
                        bot.reply_to(m, "🎥 Кружок получен!")
                        return
        return

def save_name(m, uid):
    try:
        if str(m.from_user.id) != uid: return
        name = (m.text or "").strip()[:40]
        if not name or name.startswith("/"): return
        with LOCK:
            db = load_db(); p = db["players"].setdefault(uid, new_player(name, m.from_user.username or ""))
            p["name"] = name; ensure_p(p); txt, im = assign_task(p); save_db(db)
        bot.reply_to(m, f"Записал как <b>{html.escape(name)}</b>.", reply_markup=menu_kb())
        dm_task(uid, txt, im)
    finally: PENDING.discard(str(uid))

@bot.message_handler(commands=["start", "menu"])
def cmd_start(m):
    send_pic(m.chat.id, img_url("start"), "<b>ТрЕшХаУс</b>\nИмя → Тест → Задания в 20:00.\nВ беседе: «задание», «погадай», «мем», «хочу играть», «быстрое задание @ник».\n/card, /shop", menu_kb())

@bot.message_handler(content_types=["text"])
def on_text(m):
    if not m.text or (m.from_user and m.from_user.is_bot): return
    uid, text = str(m.from_user.id), m.text
    if uid in PENDING: return
    low = text.lower().strip(); is_g = m.chat.type in ("group", "supergroup")

    if uid in COPS_WAIT:
        st = COPS_WAIT[uid]; prob = st["problems"][st["idx"]]
        try: ans = int(re.sub(r"[^\d-]", "", text))
        except Exception: return bot.reply_to(m, "Напиши число.")
        if ans != prob["a"]:
            COPS_WAIT.pop(uid, None)
            with LOCK:
                db = load_db(); p = db["players"].get(uid)
                if p: p.setdefault("statuses", []).append("унижен мусорами"); save_db(db)
            return bot.reply_to(m, "❌ Неверно! Статус «унижен мусорами».")
        st["idx"] += 1
        if st["idx"] >= len(st["problems"]):
            COPS_WAIT.pop(uid, None)
            with LOCK:
                db = load_db(); p = db["players"].get(uid)
                if p: p.setdefault("trophies", []).append("побил мусоров"); save_db(db)
            return bot.reply_to(m, "👊 Ты побил мусоров! Трофей получен.")
        return bot.reply_to(m, f"✅ Верно! Следующий: {st['problems'][st['idx']]['q']} = ?")

    if is_g and len(text) >= 4 and not text.startswith("/"):
        with LOCK:
            db = load_db()
            db["recent_msgs"].append({"chat_id": m.chat.id, "msg_id": m.message_id, "uid": m.from_user.id,
                                      "mention": f"@{m.from_user.username}" if m.from_user.username else (m.from_user.first_name or "бродяга"),
                                      "text": text[:300], "ts": int(time.time())})
            db["recent_msgs"] = db["recent_msgs"][-300:]; save_db(db)

    if is_g and "хочу играть" in low: return start_blogger_game(m.chat.id, uid)
    if is_g and "быстрое задание" in low:
        mm = re.search(r"быстрое\s+задание\s+(.+)", text, re.IGNORECASE)
        if not mm: return
        t = mm.group(1).strip().split()[0]
        with LOCK: db = load_db(); tu, tp = find_p(db, t)
        if not tp: return bot.reply_to(m, "Не нашёл.")
        err = offer_quick(m.chat.id, tu, tp, uid)
        if err: bot.reply_to(m, err)
        return
    if is_g and any(k in low for k in ("погадай", "что меня ждет", "как пройдет мой день")):
        return bot.reply_to(m, html.escape(fortune_text()))
    if is_g and low in ("сглыпа", "цитата"):
        with LOCK: q = sglypa_q(load_db(), str(m.chat.id))
        return bot.reply_to(m, q if q else "Пока нечего.")
    mm = re.match(r"^(?:/mem|/meme|мем)(?:\s+(.*))?$", text.strip(), re.IGNORECASE | re.DOTALL)
    if mm:
        cap = (mm.group(1) or "").strip() or pick_u(["КОГДА ДУМАЛ, ЧТО ВСЁ ПОД КОНТРОЛЕМ", "Я В ПОНЕДЕЛЬНИК УТРОМ"])
        with LOCK: db = load_db(); packs = db.get("packs", {}); rec = list(db["recent_media"].get(str(m.chat.id), []))
        mp = list(packs.get("meme", []))
        b1 = _dl(random.choice(mp)) if mp else (_dl(random.choice(rec)) if rec else None)
        b2 = _dl(random.choice(rec)) if rec else (_dl(random.choice(mp)) if mp else None)
        if b1 and b2 and PIL_OK:
            try:
                im1 = Image.open(io.BytesIO(b1)).convert("RGB"); im2 = Image.open(io.BytesIO(b2)).convert("RGB")
                h = 500; im1 = im1.resize((int(im1.width * h / im1.height), h)); im2 = im2.resize((int(im2.width * h / im2.height), h))
                can = Image.new("RGB", (im1.width + im2.width + 20, h + 20), (0, 0, 0)); can.paste(im1, (5, 5)); can.paste(im2, (im1.width + 10, 5))
                out = io.BytesIO(); can.save(out, "JPEG"); out.seek(0)
                bot.send_photo(m.chat.id, out, caption=html.escape(cap)); return
            except Exception: pass
        im = make_meme(b1, cap) if b1 else None
        if im: bot.send_photo(m.chat.id, im, caption=html.escape(cap)); return
        return send_pic(m.chat.id, img_url(random.randint(1, 9999)), html.escape(cap))
    if text.startswith("/"): return

    if is_g:
        with LOCK:
            db_m = load_db(); mim = db_m.get("mimic", {}).get(str(m.chat.id))
            if mim and time.time() < mim.get("until", 0):
                pool = [x["text"] for x in db_m.get("recent_msgs", []) if str(x.get("uid")) == str(mim.get("uid")) and x.get("text")]
                if pool and random.random() < 0.5:
                    return bot.reply_to(m, html.escape(f"{random.choice(pool)}, {random.choice(TRASH)}"))
    rules = {
        "thanks": ("спасибо", "благодар", "спс"), "greeting": ("привет", "хай", "здарова"),
        "how_are": ("как дела", "как ты"), "bye": ("пока", "до связи"),
        "compliment": ("молодец", "красава"), "insult": ("дурак", "лох", "чмо"), "question": ("?",),
    }
    for k, words in rules.items():
        if any(w in low for w in words):
            hr = human(k, m.from_user.first_name)
            if hr: return bot.reply_to(m, html.escape(hr))
    if "трешняк" in low or (is_g and m.reply_to_message and m.reply_to_message.from_user and m.reply_to_message.from_user.id == BOT_ID):
        with LOCK: db = load_db(); p = db["players"].get(uid)
        return bot.reply_to(m, html.escape(tresh(text, mention(p) if p else m.from_user.first_name, db=db, chat_id=str(m.chat.id))))

@bot.callback_query_handler(func=lambda c: True)
def on_cb(c):
    d, uid, cid = c.data or "", str(c.from_user.id), str(c.message.chat.id)
    if d == "m:name": bot.answer_callback_query(c.id); return ask_name(c.message.chat.id, c.from_user.id)
    if d == "m:card": bot.answer_callback_query(c.id); return cmd_card(c.message)
    if d == "m:shop": bot.answer_callback_query(c.id); return cmd_shop(c.message)
    if d.startswith("buy:"):
        item = d.split(":")[1]; cost = {"beer": 150, "vodka": 300, "dose": 500, "quick": 200, "cops": 800}[item]
        with LOCK:
            db = load_db(); p = db["players"].get(uid)
            if not p: return bot.answer_callback_query(c.id, "Сначала имя", show_alert=True)
            ensure_p(p)
            if p["dubls"] < cost: return bot.answer_callback_query(c.id, "Не хватает дублей", show_alert=True)
            p["dubls"] -= cost
            if item in ("beer", "vodka", "dose"): p["trophies"].append({"beer": "пиво", "vodka": "водка", "dose": "доза"}[item])
            elif item == "quick":
                ex = p.get("extra_quick") or {}
                if ex.get("date") != today_msk(): ex = {"date": today_msk(), "count": 0}
                ex["count"] = int(ex.get("count", 0)) + 1; p["extra_quick"] = ex
            save_db(db)
        bot.answer_callback_query(c.id, "Куплено!")
        if item in ("beer", "vodka", "dose"): return send_item_pic(c.message.chat.id, item, p)
        return bot.send_message(c.message.chat.id, "✅ Куплено.")
    if d.startswith("bg:"):
        idx = int(d.split(":")[1]); g = GAMES.get(cid)
        if not g or str(c.from_user.id) != str(g["uid"]): return bot.answer_callback_query(c.id, "Не твоя игра", show_alert=True)
        q = g["qs"][g["idx"]]; ok = idx == q["a"]
        if ok:
            g["score"] += 1
            with LOCK:
                db = load_db(); p = db["players"].get(uid)
                if p: ensure_p(p); p["dubls"] += 100; save_db(db)
        bot.answer_callback_query(c.id, "✅ +100 дублей!" if ok else "❌ Неверно")
        g["idx"] += 1
        if g["idx"] >= len(g["qs"]):
            bot.send_message(cid, f"🏁 Игра окончена! {g['score']}/5, дублей: {g['score']*100}."); GAMES.pop(cid, None)
        else: send_blogger_q(cid)
        return
    if d.startswith("cops:"):
        _, act, eid = d.split(":")
        with LOCK: db = load_db(); ev = db.get("cops_events", {}).get(eid); p = db["players"].get(uid)
        if not ev or str(ev.get("uid")) != uid: return bot.answer_callback_query(c.id, "Не твоё", show_alert=True)
        ensure_p(p)
        if act == "pay":
            if p["dubls"] < 800: return bot.answer_callback_query(c.id, "Нужно 800", show_alert=True)
            p["dubls"] -= 800; ev["status"] = "paid"
        elif act == "hum": p["statuses"].append("унижен мусорами"); ev["status"] = "hum"
        elif act == "fight":
            COPS_WAIT[uid] = {"eid": eid, "problems": gen_math(), "idx": 0}
            save_db(db); bot.answer_callback_query(c.id)
            return bot.send_message(c.message.chat.id, f"🧮 Первый пример: {COPS_WAIT[uid]['problems'][0]['q']} = ?")
        save_db(db); bot.answer_callback_query(c.id, "Готово")
        return
    if d.startswith("pv:"):
        _, vs, pid = d.split(":"); vote = int(vs)
        with LOCK:
            db = load_db(); pr = db["proofs"].get(pid)
            if not pr or pr["status"] != "voting": return bot.answer_callback_query(c.id, "Закрыто", show_alert=True)
            if pr["uid"] == uid: return bot.answer_callback_query(c.id, "За себя нельзя", show_alert=True)
            if uid in pr["voters"]: return bot.answer_callback_query(c.id, "Уже", show_alert=True)
            pr["voters"][uid] = vote; pr["yes" if vote else "no"] += 1; save_db(db)
        bot.answer_callback_query(c.id, "Учтён")
        return

def run_poll():
    try: bot.remove_webhook()
    except Exception: pass
    while True:
        try: bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
        except Exception as e: print("[POLL]", e); time.sleep(10)

if __name__ == "__main__":
    health(); ensure_bot()
    threading.Thread(target=bg_loop, daemon=True).start()
    threading.Thread(target=trash_loop, daemon=True).start()
    threading.Thread(target=distort_loop, daemon=True).start()
    run_poll()
