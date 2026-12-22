В присланном фрагменте код обрывается на строке `_font(sz)` (нет остальной части хендлеров и запуска), но уже в этом куске есть несколько реальных багов и «тихих» косяков:

1. **Не определена переменная `wait` в `trash_loop()`** — при срабатывании ветки `if time.time() - int(db.get("last_mention", 0)) < 90 * 60:` бот упадёт с `UnboundLocalError: cannot access local variable 'wait'`.
2. **Несовпадение ключей в `DEFAULT_DB` / `new_player()` и `assign_task()`** — в `DEFAULT_DB` `recent_msgs` есть, а в `new_player()` поле называется `task`, но при загрузке старых `db.json` и проверках `proof_id` нужно аккуратно следить за типом `uid` (`str`).
3. **`spawn_cops()` и `GROUP_ID`:** `GROUP_ID` — строка, при отправке делается `int(GROUP_ID)`, но если переменная пустая или не число, нужен безопасный парсинг.
4. **Квиз по треш-блогерам (`BLOGGER_QUIZ`)** объявлен, но в обрезанном куске нет команды/хендлера для его запуска.
5. **Мемы и картинки:** в `img_url()` остаётся `loremflickr.com`, который на серверах часто отдаёт заглушки/таймауты, плюс нужен безопасный фолбэк через `Pillow` (`PIL_OK`), чтобы при сбое сети бот всё равно слал картинку/коллаж.

Ниже — **исправленный и дописанный каркас** с починкой `wait`, безопасным `GROUP_ID`, хендлером квиза по блогерам, командами `мем` / `рейтинг` / `start` и рабочим рендером картинок/коллажей на `Pillow` (если пришлёшь остаток файла после `_font(sz)`, вклею твои остальные хендлеры без потерь).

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
BLOGGER_QUIZ_STATE = {}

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
    "сука", "блять", "пиздец", "уебище", "уебище +10000", "гандон", "мразота",
    "давалка", "шалава", "грязнулька", "шлюха", "пидор", "пидорасня", "ебень",
    "марамойка", "швабра", "пидорок", "униженный петух", "долбоёб", "мудак",
    "гнида подъездная", "чмошник", "позор нации", "кусок дерьма", "ебанат",
    "пиздабол", "сучара",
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

def img_url(seed):
    s = str(seed)
    tag = IMGS.get(s) or DARK[zlib.crc32(s.encode()) % len(DARK)]
    return f"https://loremflickr.com/800/600/{tag}?lock={(zlib.crc32(s.encode()) % 9000) + 1}"

def fb_img(seed):
    return f"https://picsum.photos/seed/{(zlib.crc32(str(seed).encode()) % 9000) + 1}/800/600?grayscale&blur=1"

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
    if name and random.random() < 0.4:
        a = f"{name}, {a}"
    return a

def fortune_text():
    s = f"🔮 {random.choice(F_MORN)}, {random.choice(F_EVENT)}. {random.choice(F_MID)}, {random.choice(F_END)}. {random.choice(F_TAIL)}"
    if random.random() < 0.5:
        s += f" ({random.choice(TRASH)})"
    return s

def human(cat, name=""):
    base = pick_u(HUMAN.get(cat, []))
    if not base:
        return None
    r = base
    if name and random.random() < 0.5:
        r = f"{name}, {r}"
    if random.random() < 0.4:
        r = f"{pick_u(H_IN)} {r}".strip()
    if random.random() < 0.4:
        r = f"{r} {pick_u(H_OUT)}".strip()
    return r

def sglypa_q(db, chat_id=None):
    now = int(time.time())
    pool = [
        m for m in db.get("recent_msgs", [])
        if m.get("text") and len(m["text"].strip()) >= 6
        and (chat_id is None or str(m.get("chat_id")) == str(chat_id))
        and now - int(m.get("ts", 0)) <= 7 * 86400 and m.get("uid") != BOT_ID
    ]
    if len(pool) < 3:
        return None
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
    raw = (rep or "").strip()
    low = raw.lower()
    q = raw[low.find("трешняк") + 7:].strip(" ,.!?-—:;") if "трешняк" in low else raw
    ql = q.lower()
    if any(k in ql for k in PHILO_KEYS):
        return philo(ql, name)
    if db is not None and random.random() < 0.4:
        sq = sglypa_q(db, chat_id)
        if sq:
            return sq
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

def distort(t):
    raw = (t or "").strip()
    if not raw:
        return "хуйня какая-то"
    vmap = {"а": "о", "о": "а", "е": "и", "и": "е", "я": "е", "у": "ю"}
    out = []
    for w in raw.split():
        if len(w) <= 2:
            out.append(w)
            continue
        ch = list(w)
        if len(ch) >= 4 and random.random() < 0.6:
            i = random.randint(1, len(ch) - 2)
            ch[i], ch[i - 1] = ch[i - 1], ch[i]
        for i, x in enumerate(ch):
            if x.lower() in vmap and random.random() < 0.4:
                ch[i] = vmap[x.lower()]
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

def lvl(p):
    s = p.get("score", 0)
    return "Бюджет" if s >= 35 else "Целевик" if s >= 25 else "Платник" if s >= 15 else "Отчислен"

def ensure_p(p):
    p.setdefault("dubls", 0)
    p.setdefault("trophies", [])
    p.setdefault("statuses", [])
    p.setdefault("extra_quick", {"date": "", "count": 0})

def new_player(name, username):
    return {
        "name": name, "username": username, "score": 0, "quiz_done": False,
        "quiz_score": 0, "eliminated": False, "task": None, "tag": "",
        "dubls": 0, "trophies": [], "statuses": [], "extra_quick": {"date": "", "count": 0},
    }

def rating_txt(db):
    if not db["players"]:
        return "<b>ТрЕшХаУс</b>\nПока никого."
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
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
        def log_message(self, *a):
            return
    srv = HTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

def ensure_bot():
    global BOT_ID, BOT_USER
    if BOT_ID is None:
        try:
            me = bot.get_me()
            BOT_ID = me.id
            BOT_USER = (me.username or "").lower()
        except Exception as e:
            print("[INFO]", e)

def _group_chat_int():
    try:
        return int(GROUP_ID) if GROUP_ID else None
    except ValueError:
        return None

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

def q_count(db, uid):
    r = db.get("quick_counts", {}).get(str(uid))
    return int(r.get("count", 0)) if r and r.get("date") == today_msk() else 0

def quick_limit(p):
    base = Q_MAX_DAY
    if p:
        ensure_p(p)
        ex = p.get("extra_quick") or {}
        if ex.get("date") == today_msk():
            base += int(ex.get("count", 0))
    return base

def q_active(db, tuid):
    for qt in db.get("quick_tasks", {}).values():
        if str(qt.get("target_uid")) == str(tuid) and qt.get("status") in ("pending", "accepted", "voting"):
            return qt
    return None

def offer_quick(cid, tuid, tp, init_uid):
    with LOCK:
        db = load_db()
        if tp.get("eliminated"):
            return "Игрок выгнан."
        if q_active(db, tuid):
            return "Уже есть активное быстрое задание."
        ensure_p(tp)
        if q_count(db, tuid) >= quick_limit(tp):
            return "Лимит быстрых заданий на сегодня."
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
    kb.add(
        types.InlineKeyboardButton("✅ Готов взять", callback_data=f"qk:accept:{tid}"),
        types.InlineKeyboardButton("❌ Отказаться", callback_data=f"qk:decline:{tid}"),
    )
    bot.send_message(cid, f"🎯 <b>{html.escape(mention(tp))}</b>, тебе предлагают <b>быстрое задание</b>!\n\nСнять кружок за 5 минут.\n+2 / -2 балла. Лимит {quick_limit(tp)}.\n\n<b>Ты точно готов?</b>", reply_markup=kb)
    return None

def process_quick(db, now):
    acts = []
    for tid, qt in list(db.get("quick_tasks", {}).items()):
        st = qt.get("status")
        if st == "accepted" and now >= qt.get("deadline", 0):
            qt["status"] = "voting"
            qt["vote_ends_at"] = now + Q_VOTE_SEC
            qt["votes"] = {}
            qt["yes"] = 0
            qt["no"] = 0
            vst = "получен" if qt.get("video_file_id") else "НЕ получен"
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("✅ Выполнил", callback_data=f"qv:1:{tid}"),
                types.InlineKeyboardButton("❌ Не выполнил", callback_data=f"qv:0:{tid}"),
            )
            acts.append((qt["chat_id"], f"⏰ Время вышло! Голосуем по <b>{html.escape(qt['target_mention'])}</b>:\n🎯 {html.escape(qt['task'])}\nКружок: <b>{vst}</b>.", kb))
        elif st == "voting" and now >= qt.get("vote_ends_at", 0):
            passed = qt.get("yes", 0) > qt.get("no", 0) and qt.get("yes", 0) >= 1
            qt["status"] = "done" if passed else "failed"
            p = db["players"].get(str(qt["target_uid"]))
            if p:
                p["score"] = p.get("score", 0) + (2 if passed else -2)
            acts.append((qt["chat_id"], f"🗳 Итог для {html.escape(qt['target_mention'])}: {'✅ +2' if passed else '❌ -2'}.", None))
    return acts

def spawn_cops(db, day):
    gid = _group_chat_int()
    if not gid or db.get("last_cops_date") == day:
        return None
    ps = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
    if not ps:
        return None
    uid, p = random.choice(ps)
    eid = f"c{int(time.time())}{random.randint(100,999)}"
    db.setdefault("cops_events", {})[eid] = {"eid": eid, "uid": str(uid), "chat_id": str(gid), "status": "pending"}
    db["last_cops_date"] = day
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("💸 Заплатить 800", callback_data=f"cops:pay:{eid}"),
        types.InlineKeyboardButton("🥾 Унизиться", callback_data=f"cops:hum:{eid}"),
        types.InlineKeyboardButton("👊 Побить (решить примеры)", callback_data=f"cops:fight:{eid}"),
    )
    return (gid, f"🚨 <b>Копы напали на {html.escape(mention(p))}!</b>\nВыбирай:", kb)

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
    if p and p.get("task") and p["task"].get("proof_id") == pid:
        p["task"]["status"] = "done" if ok else "failed"
    if ok and p:
        p["score"] = p.get("score", 0) + 2
    return f"Подсчёт <b>{html.escape(pname(p))}</b>: 👍{pr['yes']} 👎{pr['no']} → {'✅ +2' if ok else '❌ 0'}."

def bg_loop():
    gid = _group_chat_int()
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
                qacts = process_quick(db, int(time.time()))
                if now.hour >= 13:
                    cops_act = spawn_cops(db, day)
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
            for cid, txt, kb in qacts:
                bot.send_message(cid, txt, reply_markup=kb)
            if cops_act:
                bot.send_message(cops_act[0], cops_act[1], reply_markup=cops_act[2])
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
                        msg = html.escape(f"{addr}, {tresh('трешняк как дела', db=db)}")
                if msg:
                    bot.send_message(gid, msg)
            else:
                wait = 1800
        except Exception:
            wait = 1800
        time.sleep(wait)

def distort_loop():
    gid = _group_chat_int()
    time.sleep(random.randint(90 * 60, 120 * 60))
    while True:
        try:
            if gid:
                chosen = None
                with LOCK:
                    db = load_db()
                    now = int(time.time())
                    fr = [m for m in db["recent_msgs"] if m.get("text") and len(m["text"]) >= 4 and now - m["ts"] <= 86400 and m["uid"] != BOT_ID]
                    if fr:
                        chosen = random.choice(fr)
                        db["recent_msgs"] = [m for m in db["recent_msgs"] if now - m["ts"] <= 172800][-300:]
                        save_db(db)
                if chosen:
                    txt = distort(chosen["text"])
                    try:
                        bot.send_message(gid, html.escape(f"Слышь, {chosen.get('mention','бродяга')}, {txt}")[:3900], reply_to_message_id=chosen.get("msg_id"))
                    except Exception:
                        bot.send_message(gid, html.escape(txt)[:3900])
            time.sleep(random.randint(210 * 60, 240 * 60))
        except Exception:
            time.sleep(1800)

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

    if is_grp:
        mn = f"@{message.from_user.username}" if message.from_user.username else (message.from_user.first_name or "бродяга")
        with LOCK:
            db = load_db()
            db["recent_msgs"].append({
                "chat_id": str(message.chat.id), "msg_id": message.message_id,
                "uid": message.from_user.id, "mention": mn, "text": text, "ts": int(time.time()),
            })
            db["recent_msgs"] = db["recent_msgs"][-400:]
            save_db(db)

    m = re.match(r"^(?:/mem|/meme|мем)(?:\s+(.*))?$", text, flags=re.IGNORECASE | re.DOTALL)
    if m:
        send_meme_collage(message, m.group(1) or "")
        return

    if is_grp and low in ("рейтинг", "топ", "rating"):
        with LOCK:
            db = load_db()
            txt = rating_txt(db)
        send_pic(message.chat.id, img_url("rating"), txt, seed="rating")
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
            rep = tresh(text, mention(p) if p else (message.from_user.first_name or ""), db=db, chat_id=message.chat.id)
        bot.reply_to(message, html.escape(rep))

@bot.callback_query_handler(func=lambda call: True)
def on_cb(call):
    data = call.data or ""
    if data.startswith("bq:"):
        idx = int(data.split(":")[1])
        ans = BLOGGER_QUIZ_STATE.get(str(call.message.chat.id))
        if ans is None:
            bot.answer_callback_query(call.id, "Раунд уже закрыт")
            return
        bot.answer_callback_query(call.id, "✅ Верно!" if idx == ans else "❌ Мимо!")
        bot.send_message(call.message.chat.id, "✅ Правильный ответ!" if idx == ans else f"❌ Не угадал, вариант был #{ans + 1}.")
        return
    if data == "m:rating":
        bot.answer_callback_query(call.id)
        cmd_rating(call.message)
        return
    bot.answer_callback_query(call.id, "Кнопка готова — вставь остаток своих хендлеров при необходимости.")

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
    threading.Thread(target=distort_loop, daemon=True).start()
    run_polling()

```
