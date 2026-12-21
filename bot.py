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
    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set")

ADMIN_IDS = {x.strip() for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
GROUP_CHAT_ID = os.environ.get("GROUP_CHAT_ID", "").strip()

DB_FILE = "db.json"
DB_LOCK = threading.Lock()
WEEK_SECONDS = 7 * 24 * 60 * 60
PROOF_VOTE_SECONDS = 24 * 60 * 60
PROOF_MIN_VOTES = 6
MORNING_HOUR = 9
TASK_HOUR = 20
MIMIC_SECONDS = 600

PENDING = set()
BOT_ID = None
BOT_USERNAME = None
RECENT_REPLIES = deque(maxlen=250)
REPLY_LOCK = threading.Lock()

QUIZ = [
    ("Вы юзали?", 3), ("У вас был секс на улице?", 1), ("Ночевали на улице?", 2),
    ("Лежали в наркологичке?", 5), ("Побывали в реанимации?", 5), ("Избивали толпой?", 4),
    ("Лежали в дурке?", 5), ("Делали аборт?", 3), ("Долги банкам больше 200к?", 4),
    ("Административка/уголовка?", 4), ("Угоняли машину/байк?", 4),
    ("Убегали от полиции/ППС?", 2), ("Пили суррогаты (одеколон, боярышник)?", 4),
    ("Просыпались в незнакомом городе?", 3), ("Выгоняли из дома, жили у чужих?", 3),
    ("Воровали еду в магазинах?", 3), ("Спускали всё в ставках/крипте?", 3),
    ("Попадали в обезьянник?", 3), ("Спали за деньги/дозу/ночлег?", 4),
    ("Били/разбивали чужое имущество?", 2), ("Селфхарм/попытки суицида?", 5),
    ("Коллекторы караулили/мазали подъезд?", 4), ("Сдавали вещи в ломбард?", 2),
    ("Секс в общественных местах?", 1), ("Срывали свадьбу/похороны/выпускной?", 2),
]
QUIZ_MAX = sum(p for _, p in QUIZ)
TITLES = [
    (10, "Домашний пирожочек", "Для тебя трэш — забыть пакет на кассе."),
    (25, "Юный авантюрист", "Пару раз жизнь помотала, но в целом культурно."),
    (45, "Ветеран вписок", "Уважаемый человек на районе, лор есть."),
    (65, "Мастер ТрЕшХаУса", "Пора заводить канал и собирать донаты."),
    (999, "Легенда, выживший вопреки", "Ты прошёл игру на ультра-харде."),
]

def get_title(s):
    for t, n, d in TITLES:
        if s <= t:
            return n, d
    return TITLES[-1][1], TITLES[-1][2]

TASKS = [
    ("Набухаться в хлам до состояния «не помню как меня зовут»", "drunk"),
    ("Разуться на проезжей части и пройти 100 метров босиком", "shoes_road"),
    ("Разрисовать лицо маркером в стиле собаки и ходить так весь день", "dogface"),
    ("Стать квадробером: час на четвереньках, лай на прохожих", "quadro"),
    ("Уснуть на улице на лавочке — селфи после пробуждения", "sleep_street"),
    ("Прыгнуть в фонтан или реку одетым", "fountain"),
    ("Намазаться грязью и зайти в магазин", "mud"),
    ("Обриться налысо", "shave"),
    ("Покрасить волосы в ядовитый цвет", "dye"),
    ("Просить милостыню у метро 15 минут", "beggar"),
    ("Залезть на крышу и сфоткаться", "roof"),
    ("Прийти на работу/учёбу в тапках и халате", "slippers"),
    ("Выпить литр пива или бутылку водки залпом", "chug"),
    ("Съесть сырую луковицу целиком без воды", "onion"),
    ("Съесть 5 лимонов подряд без сахара", "lemon"),
    ("Позвонить бывшему/бывшей в 3 ночи с признанием", "excall"),
    ("Разослать всем контактам «я тебя люблю» ночью", "spam"),
    ("Спеть гимн России в полный голос на площади", "anthem"),
    ("Сделать «тату» маркером на лице", "tattoo"),
    ("Устроить бой подушками с незнакомцами на улице", "pillow"),
    ("Притвориться пьяным и упасть на улице", "drunk_act"),
    ("Заказать в кафе стакан воды и сидеть 2 часа", "cafe"),
    ("Спеть «Кукла колдуна» в караоке трезвым в 10 утра", "karaoke"),
    ("Пойти в магазин в пижаме и без обуви", "pajama_store"),
    ("Крикнуть «ААААА» в полный голос в парке 10 секунд", "scream"),
    ("Провести час в образе деда: борода из ваты, клюка", "grandpa"),
    ("Постоять час с табличкой «Обниму бесплатно»", "hug"),
    ("Попросить незнакомца взять тебя на руки", "lift"),
    ("Спеть частушки в полный голос в магазине", "chastushka"),
    ("Сделать селфи с 5 незнакомцами за 10 минут", "selfie5"),
]

TASK_IMG = {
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
DARK_POOL = [
    "russia,panelka,dark", "russia,podezd,night", "russia,street,winter,dark",
    "russia,dvor,alcohol", "homeless,street,russia", "gopnik,russia,street",
    "russia,night,alley", "ussr,building,dark", "russia,smoke,street",
    "russia,metro,night", "alcohol,bottle,street,dark", "russia,village,old,dark",
    "brutalism,building,russia", "russia,rain,street,night", "russia,railway,night",
]
MEME_POOL = [
    "meme,funny,cat", "meme,funny,dog", "meme,russia,gopnik", "meme,funny,face",
    "meme,reaction,cat", "meme,reaction,dog", "meme,funny,people", "meme,dark,humor",
    "meme,russia,panelka", "meme,internet,funny",
]

def task_img(seed):
    s = str(seed)
    tag = TASK_IMG.get(s) or DARK_POOL[zlib.crc32(s.encode()) % len(DARK_POOL)]
    lock = (zlib.crc32(s.encode()) % 9000) + 1
    return f"https://loremflickr.com/800/600/{tag}?lock={lock}"

def fallback_img(seed):
    lock = (zlib.crc32(str(seed).encode()) % 9000) + 1
    return f"https://picsum.photos/seed/{lock}/800/600?grayscale&blur=1"

TRASH = [
    "сука", "блять", "пиздец", "уебище", "гандон", "мразота", "давалка", "шалава",
    "грязнулька", "шлюха", "пидор", "ебень", "марамойка", "швабра", "пидорок",
    "униженный петух", "долбоёб", "мудак", "гнида подъездная", "чмошник",
    "позор нации", "кусок дерьма", "ебанат", "пиздабол", "сучара", "обиженка с раёна",
    "чучело гороховое", "залупа конская", "ебанько", "помойный крыс", "хуета на палке",
]

FORECAST_PHRASES = [
    "утром будет тяжело встать, днём тянуть лямку, вечером лавочка с пивом или телефон.",
    "день пойдёт как по накатанной: суета, обед, к вечеру отпустит.",
    "с утра всё по мелочам, после обеда кто-то покачает права, к ночи уляжется.",
    "погода и настроение серые, но терпимые. Найди повод поржать.",
    "день как лотерея: либо повезёт, либо просто съест время.",
    "утро слишком быстрое, днём захочется всё бросить, но вечером полегчает.",
    "лучше поменьше умничать и побольше слушать, а то унесёт не туда.",
    "финансово нейтрально: не разбогатеешь, но и на дно не упадёшь.",
    "кто-то проверит терпение на прочность. Выдохни и иди дальше.",
    "день для мелких дел, которые ты откладывал. Начни с простого.",
]

ADVICE = [
    "не усложняй: чем проще относишься, тем меньше сам себе роешь яму.",
    "главное — не молчать до последнего, если тебя уже подрывает.",
    "сначала разберись, чего хочешь сам, потом слушай чужие мнения.",
    "не лезь на рожон сгоряча, утром всё может оказаться проще.",
    "лучше маленький шаг, чем полдня думать о большом.",
    "не позволяй людям безнаказанно тратить твоё время.",
    "если тебя разводят — посылай к чёрту без объяснений.",
    "не спасай всех вокруг, разберись сначала со своим багажом.",
    "ты слишком много думаешь, что скажут другие. Им всё равно.",
    "лучше один раз прямо, чем десять раз намёками.",
]

PHILO_KAMYU = [
    "Камю говорил, что жизнь абсурдна, и был прав, блять. Мы катим камень в гору, а он обратно, мразота.",
    "Сизиф каждый день одно и то же, сука, но смысл не в результате, а в самом качении, блять.",
    "Камю сказал: представляй Сизифа счастливым. Попробуй, сука, когда всё по пизде пошло, мразота.",
    "Абсурд — это когда осознаёшь бессмысленность и всё равно встаёшь утром. Вот это и есть бунт, блять.",
    "Человек обречён быть свободным, сука. Свобода — это приговор, с которым надо жить, мразота.",
    "Мир молчит, а ты орёшь в пустоту — вот это и есть человек, блять.",
    "Бунтующий человек не отрицает абсурд, он с ним живёт. Ты каждый день бунтуешь, сука.",
]
PHILO_NIETZSCHE = [
    "Кто сражается с монстрами, сам становится монстром, блять. Не лезь, сука, куда не надо.",
    "Бог умер, сказал Ницше. Теперь ты сам отвечаешь за свои ценности, мразота.",
    "Сверхчеловек — это не супермен, блять, это тот, кто сам создаёт смыслы, сука.",
    "Если долго смотреть в бездну, бездна начнёт смотреть в тебя. Я смотрю и вижу такую же бездну, мразота.",
    "Не будь последним человеком, который только жрёт, спит и жалуется, блять.",
    "Что не убивает — делает сильнее, сука. Если сегодня не убило — значит, окреп, мразота.",
    "У кого есть зачем жить, вынесет почти любое как. Найди своё «зачем», блять.",
    "Воля к власти — это власть над собой, над ленью и страхом, сука.",
]
PHILO_DEATH = [
    "Все там будем, блять, но это не повод лежать на диване. Пока жив — живи, мразота.",
    "Смерть не отменяет жизнь, сука, она её заостряет, блять.",
    "Memento mori, сука, но не ради страха, а чтобы не просирать время.",
    "Мы гости в этом мире, блять, никто живым не выходил. Не заигрывайся в вечность, мразота.",
    "Бренность не про то, что всё кончится, а про то, что сейчас уникально, сука.",
]
PHILO_MEANING = [
    "Смысл жизни? Его нет в готовом виде, блять. Ты сам его создаёшь или нет, мразота.",
    "Смысл — это не то, что находят, а то, что делают каждый день, сука.",
    "Ждёшь, что смысл свалится с неба? Не дождёшься, блять. Сам создавай ценности, сука.",
    "Зачем жить? Хрен знает, блять, но пока дышишь — можно искать ответ, мразота.",
]
PHILO_ABSURD = [
    "Абсурд — это когда ищешь смысл там, где его нет, блять, и это не повод сдаваться, сука.",
    "Абсурд не конец, а начало. Осознал — и живи дальше, блять.",
    "Мир нелеп, люди нелепы, ты нелеп, сука, и в этом вся красота, если умеешь видеть.",
]
PHILO_ENDINGS = [
    "Вот такая философия, блять. Думай, сука.",
    "Пища для ума, мразота. Переваривай.",
    "Камю бы оценил или послал нахуй, блять.",
    "Ницше одобряет или нет, он был сложный, сука.",
]
PHILO_KEYS = [
    "смысл", "зачем жить", "зачем я", "бренность", "смерть", "умереть", "вечность",
    "тлен", "абсурд", "бессмыслен", "пустота", "суета", "камю", "ницше", "сартр",
    "хайдеггер", "кьеркегор", "сизиф", "сверхчеловек", "экзистенц", "философ",
    "бытие", "душа", "сознание", "о жизни",
]

def pick_unique(items):
    if not items:
        return ""
    with REPLY_LOCK:
        fresh = [x for x in items if x not in RECENT_REPLIES]
        ch = random.choice(fresh if fresh else items)
        RECENT_REPLIES.append(ch)
    return ch

def get_mention(p):
    if not p:
        return "бродяга"
    u = (p.get("username") or "").strip()
    return f"@{u}" if u else (p.get("name") or "бродяга")

def get_name(p):
    return (p or {}).get("name") or "бродяга"

def philo_reply(text, name=""):
    low = (text or "").lower()
    if "камю" in low:
        pool = PHILO_KAMYU
    elif "ницше" in low or "сверхчеловек" in low:
        pool = PHILO_NIETZSCHE
    elif any(w in low for w in ("смерть", "умереть", "бренность", "вечность", "тлен", "memento")):
        pool = PHILO_DEATH
    elif any(w in low for w in ("абсурд", "пустота", "бессмыслен", "суета")):
        pool = PHILO_ABSURD
    elif any(w in low for w in ("смысл", "зачем")):
        pool = PHILO_MEANING + PHILO_KAMYU[:3]
    else:
        pool = PHILO_KAMYU[:3] + PHILO_NIETZSCHE[:3] + PHILO_DEATH[:2]
    ans = pick_unique(pool)
    if name and random.random() < 0.4:
        ans = f"{name}, {ans}"
    if random.random() < 0.3:
        ans += " " + pick_unique(PHILO_ENDINGS)
    return ans

def sglypa_quote(db, chat_id=None):
    msgs = db.get("recent_msgs", [])
    now = int(time.time())
    pool = [
        m for m in msgs
        if m.get("text") and len(m["text"].strip()) >= 6
        and (chat_id is None or str(m.get("chat_id")) == str(chat_id))
        and now - int(m.get("ts", 0)) <= 7 * 86400
        and m.get("uid") != BOT_ID
    ]
    if len(pool) < 3:
        return None
    m = random.choice(pool[-100:])
    quote = m["text"].strip().replace("\n", " ")[:160]
    mention = m.get("mention") or "бродяга"
    templates = [
        f"Слышь, {mention}, ты же писал: «{quote}» — это пиздец, блять.",
        f"А помнишь, {mention}, «{quote}»? До сих пор ору, сука.",
        f"Цитата дня от {mention}: «{quote}». Ну ты и выдал, мразота.",
        f"{mention} когда-то сказал: «{quote}». С тех пор всё пошло по пизде.",
        f"«{quote}» — сказал {mention}. Аж передёрнуло, блять.",
        f"Эй, {mention}, «{quote}» — это твой пик, сука?",
        f"Нашёл в архивах: {mention} ляпнул «{quote}». Стыдно, блять.",
        f"Ты, {mention}, в тот день выдал: «{quote}». Я запомнил, сука.",
    ]
    return html.escape(pick_unique(templates))[:3900]

def tresh_reply(text, name="", db=None, chat_id=None):
    raw = (text or "").strip()
    low = raw.lower()
    if "трешняк" in low:
        q = raw[low.find("трешняк") + 7:].strip(" ,.!?-—:;")
    else:
        q = raw
    ql = q.lower()
    if any(k in ql for k in PHILO_KEYS):
        return philo_reply(ql, name)
    if db is not None and random.random() < 0.4:
        quote = sglypa_quote(db, chat_id)
        if quote:
            return quote
    suf = f", {name}" if name else ""
    c = []
    if any(w in ql for w in ("привет", "здарова", "хай", "ку", "доброе утро")):
        c += [f"О, привет{suf}. Чё как сам?", f"Здарова{suf}. Явился — уже хорошо.", f"Привет{suf}. Располагайся, тут почти не кусаются."]
    elif any(w in ql for w in ("как дела", "как ты", "че как", "чё как", "как жизнь")):
        c += [f"Да нормально{suf}, слежу за вами. А у тебя как?", f"Как обычно: то норм, то всех послать хочется. Ты сам как?"]
    elif any(w in ql for w in ("погадай", "прогноз", "как пройдет", "как пройдёт", "что меня ждет")):
        c += [f"Слушай{suf}, расклад такой: {pick_unique(FORECAST_PHRASES)} {random.choice(TRASH)}."]
    elif any(w in ql for w in ("деньги", "бабки", "зарплата", "долг", "кредит", "крипта", "ставки")):
        c += [f"С бабками как всегда{suf}: пришли и ушли, не строй иллюзий.", f"Не лезь в сомнительные схемы{suf}, потом жалеть будешь."]
    elif any(w in ql for w in ("работа", "учеба", "учёба", "сессия", "начальник", "экзамен")):
        c += [f"Главное не тащить всё на себе{suf}, остальное подождёт.", f"Включи режим «слышу, но не вникаю»{suf}, нервы целее."]
    elif any(w in ql for w in ("любовь", "отношения", "бывшая", "бывший", "свидание")):
        c += [f"Не играй в молчанку{suf}, говори прямо.", f"Если человек охладел — не унижайся{suf}."]
    elif any(w in ql for w in ("что делать", "как быть", "помоги", "подскажи", "совет")):
        c += [f"Совет такой{suf}: {pick_unique(ADVICE)}."]
    else:
        words = [w for w in re.findall(r"[а-яёa-z0-9]{3,}", ql) if w not in ("трешняк", "это", "как", "что", "мне", "тебя")]
        topic = max(words, key=len) if words else ""
        if topic:
            c += [f"Про «{topic}» скажу так{suf}: не драматизируй, разбери по шагам.", f"«{topic}» — тема занятная{suf}, но ты сам чего хочешь?"]
        c += [f"Интересно завернул{suf}, но не гоняй мысли по кругу.", f"Понял{suf}, не всё так однозначно.", f"Бывает{suf}, главное не загоняйся."]
    c = list(dict.fromkeys([x.strip() for x in c if x.strip()]))
    ans = pick_unique(c)
    if random.random() < 0.5:
        ans += " " + random.choice(TRASH) + "."
    return ans

WHO_TEMPLATES = [
    "{name} — {w}, без вариантов!", "Да {name}, {w}, кто же ещё.", "По моим данным, {name} — {w}.",
    "Тут даже думать не надо: {name}, {w}.", "{name}, {w}, и не спорьте.",
    "Явно {name} — {w}.", "Ну конечно {name}, {w}!", "Суд присяжных: {name}, {w}.",
]

def is_who(low):
    return "кто" in low and any(x in low for x in ("самый", "самая", "самое", "больше всех", "хуже всех", "лучше всех", "тут", "главный"))

def who_reply(text, db, asker):
    players = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
    if not players:
        return "Тут вообще никого нет, блять!"
    cands = [(u, p) for u, p in players if u != str(asker)] or players
    _, p = random.choice(cands)
    return pick_unique([t.format(name=get_mention(p), w=random.choice(TRASH)) for t in WHO_TEMPLATES])

def distort_text(text):
    raw = (text or "").strip()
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
        nw = "".join(ch)
        if random.random() < 0.2:
            nw = nw.upper()
        out.append(nw)
    s = " ".join(out)[:270]
    return f"{random.choice(['слышь, ', 'бля, ', ''])}«{s}»{random.choice([' — понял, да?', ', ' + random.choice(TRASH) + '.'])}"

DEFAULT_DB = {
    "players": {}, "quiz": {}, "chats": {}, "proofs": {}, "counters": {"proof": 0},
    "last_forecast_date": None, "last_task_date": None,
    "recent_media": {}, "recent_msgs": [], "last_mention": 0, "learned": [], "mimic": {},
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

def is_admin(uid):
    return not ADMIN_IDS or str(uid) in ADMIN_IDS

def level_name(p):
    s = p.get("score", 0)
    return "Бюджет" if s >= 35 else "Целевик" if s >= 25 else "Платник" if s >= 15 else "Отчислен"

def alive_count(db):
    return sum(1 for p in db["players"].values() if not p.get("eliminated"))

def format_rating(db):
    if not db["players"]:
        return "<b>ТрЕшХаУс</b>\nПока никого нет."
    ordered = sorted(db["players"].items(), key=lambda kv: (bool(kv[1].get("eliminated")), -float(kv[1].get("score", 0))))
    lines = ["<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>"]
    for i, (_, p) in enumerate(ordered, 1):
        st = "тест пройден" if p.get("quiz_done") else "ждёт тест"
        el = " ☠️ ВЫГНАН" if p.get("eliminated") else ""
        lines.append(f"{i}. <b>{html.escape(get_name(p))}</b> — {p.get('score', 0)} балл ({level_name(p)}, {st}){el}")
    return "\n".join(lines)

def menu_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("Вписать/сменить имя", callback_data="m:name"),
        types.InlineKeyboardButton("Тест новичка", callback_data="m:quiz"),
        types.InlineKeyboardButton("Рейтинг", callback_data="m:rating"),
        types.InlineKeyboardButton("Моё задание", callback_data="m:mytask"),
        types.InlineKeyboardButton("Все задания", callback_data="m:alltasks"),
        types.InlineKeyboardButton("Сдать пруф", callback_data="m:submit"),
        types.InlineKeyboardButton("Голосование на вылет", callback_data="m:vpanel"),
        types.InlineKeyboardButton("Старт недели (админ)", callback_data="m:lock"),
        types.InlineKeyboardButton("Выдать задания (админ)", callback_data="m:givepanel"),
    )
    return kb

def start_health():
    port = int(os.environ.get("PORT", "10000"))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"OK")
        def log_message(self, *a): return
    server = HTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

def ensure_bot():
    global BOT_ID, BOT_USERNAME
    if BOT_ID is None:
        try:
            me = bot.get_me()
            BOT_ID = me.id
            BOT_USERNAME = (me.username or "").lower()
        except Exception as e:
            print("[BOTINFO]", e)

def send_photo_safe(chat_id, url, caption="", kb=None, seed="dark"):
    try:
        return bot.send_photo(chat_id, url, caption=caption, reply_markup=kb)
    except Exception:
        try:
            return bot.send_photo(chat_id, fallback_img(seed), caption=caption, reply_markup=kb)
        except Exception:
            return bot.send_message(chat_id, caption or "Картинка не загрузилась", reply_markup=kb)

def send_quiz_q(chat_id, uid, idx):
    q, pts = QUIZ[idx]
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton("✅ Да", callback_data=f"q:{uid}:{idx}:1"), types.InlineKeyboardButton("❌ Нет", callback_data=f"q:{uid}:{idx}:0"))
    bot.send_message(chat_id, f"<b>Вопрос {idx+1}/{len(QUIZ)}</b>\n{q}\n💰 За «Да»: {pts}", reply_markup=kb)

def active_players(db):
    return [p for p in db["players"].values() if not p.get("eliminated")]

def morning_text(db):
    ps = active_players(db) or list(db["players"].values())
    if not ps:
        return None
    lines = ["☀️ <b>Доброе утро, падлы!</b>", ""]
    for p in ps[:20]:
        lines.append(f"• {html.escape(get_mention(p))} — {pick_unique(FORECAST_PHRASES)}")
    lines += ["", f"Кто проебётся — тот {random.choice(TRASH)}!"]
    return "\n".join(lines)

def periodic_msg(db):
    ps = active_players(db) or list(db["players"].values())
    addr = ", ".join(get_mention(p) for p in (ps[:8] if ps and random.random() < 0.4 else random.sample(ps, min(2, len(ps))))) if ps else "эй, падик"
    if random.random() < 0.5:
        quote = sglypa_quote(db)
        if quote:
            return quote
    topic = random.choice(["как дела", "чё молчим", "кто бухает", "как пройдёт день", "чё по планам на вечер", "когда задания делать будете"])
    rep = tresh_reply("трешняк " + topic, db=db)
    return html.escape(f"{addr}, {rep}" if random.random() < 0.5 else f"{rep} {addr}")

def _today_msk():
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).date().isoformat()

def _assign_task(p, today=None):
    today = today or _today_msk()
    text, seed = random.choice(TASKS)
    img = task_img(seed)
    p["task"] = {"date": today, "text": text, "img": img, "status": "pending", "proof_id": None}
    return text, img

def _send_task_dm(uid, p, text, img):
    try:
        send_photo_safe(int(uid), img, f"🎯 <b>Треш-задание на сегодня</b>\n\n{html.escape(text)}\n\n📸 Когда выполнишь — пришли фото/видео-пруф в этот чат.", seed=uid)
        return True
    except Exception as e:
        print("[GIVE TASK DM]", uid, e)
        return False

def _find_player(db, target):
    target = (target or "").strip().lstrip("@").lower()
    if not target:
        return None, None
    for uid, p in db["players"].items():
        names = {str(uid).lower(), (p.get("username") or "").lower(), (p.get("name") or "").lower(), (p.get("tag") or "").lower()}
        if target in names:
            return uid, p
    return None, None

def _find_in_history(db, chat_id, target):
    target = (target or "").strip().lower().lstrip("@")
    if not target:
        return None, None
    for m in reversed(db.get("recent_msgs", [])):
        if str(m.get("chat_id")) != str(chat_id):
            continue
        mn = (m.get("mention") or "").lower()
        if mn == target or mn.lstrip("@") == target or mn == ("@" + target):
            uid = m.get("uid")
            if uid:
                return uid, {"name": m.get("mention") or "бродяга", "username": m.get("mention", "").lstrip("@") if m.get("mention", "").startswith("@") else ""}
    return None, None

def finalize_proof(db, pid, force=False):
    pr = db["proofs"].get(pid)
    if not pr or pr.get("status") != "voting":
        return None
    if not force and time.time() < pr.get("ends_at", 0):
        return None
    total = pr.get("yes", 0) + pr.get("no", 0)
    passed = total >= PROOF_MIN_VOTES and pr.get("yes", 0) > pr.get("no", 0)
    pr["status"] = "passed" if passed else "failed"
    p = db["players"].get(pr["uid"])
    if p and p.get("task") and p["task"].get("proof_id") == pid:
        p["task"]["status"] = "done" if passed else "failed"
    if passed and p:
        p["score"] = p.get("score", 0) + 2
    name = get_name(p)
    if passed:
        return f"Подсчёт по <b>{html.escape(name)}</b>: 👍{pr['yes']} 👎{pr['no']} (нужно {PROOF_MIN_VOTES}). ✅ Засчитано, +2 очка, блять."
    return f"Подсчёт по <b>{html.escape(name)}</b>: 👍{pr['yes']} 👎{pr['no']} (нужно {PROOF_MIN_VOTES}). ❌ Не засчитано, 0 очков, бывает."

def background_loop():
    while True:
        try:
            now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
            today = now.date().isoformat()
            to_send, proof_res, forecast, elims = [], [], None, []
            with DB_LOCK:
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
                                elims.append((cid, vic, get_name(db["players"][vic])))
                for pid, pr in list(db["proofs"].items()):
                    if pr.get("status") == "voting":
                        expired = time.time() >= pr.get("ends_at", 0)
                        before_task = (now.hour >= TASK_HOUR and pr.get("date") != today)
                        if expired or before_task:
                            txt = finalize_proof(db, pid, True)
                            if txt:
                                proof_res.append((pr["group_chat_id"], txt))
                if GROUP_CHAT_ID and now.hour == MORNING_HOUR and db.get("last_forecast_date") != today:
                    forecast = morning_text(db)
                    db["last_forecast_date"] = today
                if now.hour >= TASK_HOUR:
                    for uid, p in db["players"].items():
                        if p.get("eliminated"):
                            continue
                        cur = p.get("task") or {}
                        if cur.get("date") == today:
                            continue
                        text, img = _assign_task(p, today)
                        to_send.append((uid, text, img))
                save_db(db)
            for cid, txt in proof_res:
                try: bot.send_message(int(cid), txt)
                except Exception as e: print("[PROOF RESULT]", e)
            if forecast and GROUP_CHAT_ID:
                try: bot.send_message(int(GROUP_CHAT_ID), forecast)
                except Exception as e: print("[FORECAST]", e)
            for cid, vic, name in elims:
                try: send_photo_safe(cid, task_img("elim"), f"☠️ <b>Выбывание</b>\nИгрок <b>{html.escape(name)}</b> покидает игру. Абсурд торжествует, блять.")
                except Exception as e: print("[ELIM]", e)
            for uid, text, img in to_send:
                try: send_photo_safe(int(uid), img, f"🎯 <b>Треш-задание на сегодня</b>\n\n{html.escape(text)}\n\n📸 Пришли фото/видео-пруф в этот чат.")
                except Exception as e: print("[TASK]", e)
            if to_send and GROUP_CHAT_ID:
                try: bot.send_message(int(GROUP_CHAT_ID), "уебки, вечернее задание ждёт вас в личке, блять")
                except Exception as e: print("[TASK GROUP]", e)
        except Exception as e:
            print("[BG]", e)
        time.sleep(60)

def periodic_trash_loop():
    time.sleep(random.randint(90 * 60, 120 * 60))
    while True:
        try:
            if GROUP_CHAT_ID:
                with DB_LOCK:
                    db = load_db()
                    if time.time() - int(db.get("last_mention", 0)) < 90 * 60:
                        wait = 30 * 60
                        msg = None
                    else:
                        msg = periodic_msg(db)
                if msg:
                    bot.send_message(int(GROUP_CHAT_ID), msg)
                    wait = random.randint(210 * 60, 240 * 60)
                time.sleep(wait)
            else:
                time.sleep(30 * 60)
        except Exception as e:
            print("[TRASH]", e)
            time.sleep(30 * 60)

def periodic_distort_loop():
    time.sleep(random.randint(90 * 60, 120 * 60))
    while True:
        try:
            if GROUP_CHAT_ID:
                chosen = None
                with DB_LOCK:
                    db = load_db()
                    now = int(time.time())
                    fresh = [m for m in db["recent_msgs"] if m.get("text") and len(m["text"]) >= 4 and now - m["ts"] <= 86400 and m["uid"] != BOT_ID]
                    if fresh:
                        chosen = random.choice(fresh[-25:])
                        db["recent_msgs"] = [m for m in db["recent_msgs"] if now - m["ts"] <= 172800][-300:]
                        save_db(db)
                if chosen:
                    txt = distort_text(chosen["text"])
                    try:
                        bot.send_message(int(chosen.get("chat_id") or GROUP_CHAT_ID), html.escape(f"Слышь, {chosen.get('mention','бродяга')}, {txt}")[:3900], reply_to_message_id=chosen.get("msg_id"))
                    except Exception:
                        try: bot.send_message(int(GROUP_CHAT_ID), html.escape(f"{chosen.get('mention','бродяга')}: {txt}")[:3900])
                        except Exception as e: print("[DISTORT]", e)
            time.sleep(random.randint(210 * 60, 240 * 60))
        except Exception as e:
            print("[DISTORT LOOP]", e)
            time.sleep(30 * 60)

@bot.message_handler(content_types=["photo", "video"])
def on_media(message):
    if message.chat.type in ("group", "supergroup"):
        if message.photo:
            try:
                with DB_LOCK:
                    db = load_db()
                    lst = db["recent_media"].setdefault(str(message.chat.id), [])
                    lst.append(message.photo[-1].file_id)
                    if len(lst) > 50: del lst[:-50]
                    save_db(db)
            except Exception as e:
                print("[CACHE]", e)
        return
    uid = str(message.from_user.id)
    with DB_LOCK:
        db = load_db()
        p = db["players"].get(uid)
        if not p or not p.get("task"):
            bot.reply_to(message, "У тебя нет задания.")
            return
        if p["task"].get("status") != "pending":
            bot.reply_to(message, f"Уже в статусе «{p['task']['status']}».")
            return
        file_id = message.photo[-1].file_id if message.photo else message.video.file_id
        ptype = "photo" if message.photo else "video"
        db["counters"]["proof"] += 1
        pid = f"p{db['counters']['proof']}"
        target = GROUP_CHAT_ID or (next(iter(ADMIN_IDS)) if ADMIN_IDS else message.chat.id)
        now_ts = int(time.time())
        db["proofs"][pid] = {
            "uid": uid, "text": p["task"]["text"], "date": p["task"]["date"], "status": "voting",
            "yes": 0, "no": 0, "voters": {}, "group_chat_id": str(target), "ends_at": now_ts + PROOF_VOTE_SECONDS,
        }
        p["task"]["status"] = "voting"
        p["task"]["proof_id"] = pid
        mention = get_mention(p)
        task_text = p["task"]["text"]
        save_db(db)
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton("👍 Выполнено", callback_data=f"pv:1:{pid}"), types.InlineKeyboardButton("👎 Не верю", callback_data=f"pv:0:{pid}"))
    cap = f"📣 <b>{html.escape(mention)}</b> сдаёт задание:\n\n🎯 {html.escape(task_text)}\n\nГолосуем 👍/👎. Минимум {PROOF_MIN_VOTES} голосов, итоги через сутки."
    try:
        bot.send_photo(int(target), file_id, caption=cap, reply_markup=kb) if ptype == "photo" else bot.send_video(int(target), file_id, caption=cap, reply_markup=kb)
        bot.reply_to(message, "✅ Пруф отправлен в беседу!")
    except Exception as e:
        print("[PROOF SEND]", e)
        bot.reply_to(message, f"⚠️ Не смог отправить в беседу: {e}")

def ask_name(chat_id, uid):
    PENDING.add(str(uid))
    msg = bot.send_message(chat_id, "Напиши своё имя:")
    bot.register_next_step_handler(msg, save_name, str(uid))

def save_name(message, uid):
    try:
        if str(message.from_user.id) != uid:
            return
        name = (message.text or "").strip()[:40]
        if not name or name.startswith("/"):
            bot.reply_to(message, "Имя пустое.")
            return
        today = _today_msk()
        with DB_LOCK:
            db = load_db()
            p = db["players"].setdefault(uid, {
                "name": name, "username": message.from_user.username or "", "score": 0,
                "quiz_done": False, "quiz_score": 0, "eliminated": False, "task": None, "tag": "",
            })
            p["name"] = name
            p["username"] = message.from_user.username or ""
            text, img = _assign_task(p, today)
            save_db(db)
        bot.reply_to(message, f"Записал как <b>{html.escape(name)}</b>.", reply_markup=menu_kb())
        _send_task_dm(uid, p, text, img)
    finally:
        PENDING.discard(str(uid))

@bot.message_handler(commands=["start", "menu", "game"])
def cmd_start(message):
    send_photo_safe(
        message.chat.id,
        task_img("start"),
        "<b>ТрЕшХаУс</b>\n1. Впиши имя.\n2. Тест новичка.\n3. В 20:00 МСК — треш-задание.\n4. Пруф в личку → голосование в беседе.\n5. В 09:00 МСК — доброе утро.\n\nВ беседе: «задание» — твоё задание, «сглыпа» — цитата из прошлых сообщений.\n/teach триггер = ответ — научить бота.\n/mimic @username — бот 10 минут будет отвечать как этот участник.\n«рейтинг» — рейтинг, «мем» — мем.",
        menu_kb(),
    )

@bot.message_handler(commands=["sglypa", "цитата", "вспомни"])
def cmd_sglypa(message):
    with DB_LOCK:
        db = load_db()
        quote = sglypa_quote(db, str(message.chat.id))
    if quote:
        bot.reply_to(message, quote)
    else:
        bot.reply_to(message, "Пока нечего вспомнить, блять. Напишите ещё сообщений.")

@bot.message_handler(commands=["mimic", "стань", "мимик", "прикинься"])
def cmd_mimic(message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        return bot.reply_to(message, "Формат: /mimic @username  или  /mimic имя")
    target = parts[1].strip()
    chat_id = str(message.chat.id)
    with DB_LOCK:
        db = load_db()
        uid_f, p = _find_player(db, target)
        if not p:
            uid_f, p = _find_in_history(db, chat_id, target)
        if not p or not uid_f:
            return bot.reply_to(message, "Не нашёл такого участника.")
        db.setdefault("mimic", {})[chat_id] = {
            "uid": uid_f,
            "mention": get_mention(p),
            "until": int(time.time()) + MIMIC_SECONDS,
        }
        save_db(db)
    bot.reply_to(message, f"Ок, теперь я <b>{html.escape(get_mention(p))}</b> на 10 минут, блять. Напиши что-нибудь.")

@bot.message_handler(commands=["stopmimic", "хватит"])
def cmd_stopmimic(message):
    with DB_LOCK:
        db = load_db()
        if str(message.chat.id) in db.get("mimic", {}):
            db["mimic"].pop(str(message.chat.id), None)
            save_db(db)
    bot.reply_to(message, "Всё, я снова бот, блять.")

@bot.message_handler(commands=["mytask", "задание", "zadanie"])
def cmd_mytask(message):
    text = message.text or ""
    parts = text.split(maxsplit=1)
    uid_sender = str(message.from_user.id)
    target_arg = parts[1].strip() if len(parts) > 1 else ""
    low_first = text.lower().strip()
    if low_first.startswith("моё задание") or low_first.startswith("мое задание"):
        target_arg = ""
    with DB_LOCK:
        db = load_db()
        if target_arg:
            t_uid, p = _find_player(db, target_arg)
            if not p:
                return bot.reply_to(message, "Игрок не найден.")
        else:
            t_uid = uid_sender
            p = db["players"].get(uid_sender)
            if not p:
                return bot.reply_to(message, "Сначала впиши имя через /start → «Вписать имя».")
        t = p.get("task")
        name = get_mention(p)
        if not t:
            return bot.reply_to(message, f"У <b>{html.escape(name)}</b> пока нет задания. Дождись 20:00 МСК или пусть админ выдаст.")
        status_map = {"pending": "⏳ ожидает", "voting": "🗳 на голосовании", "done": "✅ засчитано", "failed": "❌ провалено"}
        st = status_map.get(t.get("status"), t.get("status"))
        cap = f"📅 <b>Задание для {html.escape(name)}</b> на {t.get('date')}\n\n🎯 {html.escape(t.get('text',''))}\n\nСтатус: {st}"
        send_photo_safe(message.chat.id, t["img"], cap, seed=t_uid)

@bot.message_handler(commands=["alltasks"])
def cmd_alltasks(message):
    with DB_LOCK:
        db = load_db()
        ps = sorted(db["players"].items(), key=lambda kv: -float(kv[1].get("score", 0)))
        out = []
        for uid, p in ps:
            if p.get("eliminated"): continue
            t = p.get("task")
            if t:
                out.append((uid, t["img"], f"👤 <b>{html.escape(get_mention(p))}</b> · {p.get('score',0)} очк.\n🎯 {html.escape(t['text'])}\nСтатус: {t['status']}"))
            else:
                out.append((uid, None, f"👤 <b>{html.escape(get_mention(p))}</b> · {p.get('score',0)} очк. · задания нет"))
    for uid, img, cap in out:
        if img: send_photo_safe(message.chat.id, img, cap, seed=uid)
        else: bot.send_message(message.chat.id, cap)

@bot.message_handler(commands=["rating", "top", "рейтинг"])
def cmd_rating(message):
    with DB_LOCK:
        db = load_db()
        txt = format_rating(db)
    if len(txt) <= 900:
        send_photo_safe(message.chat.id, task_img("rating"), txt, seed="rating")
    else:
        send_photo_safe(message.chat.id, task_img("rating"), "<b>РЕЙТИНГ</b>", seed="rating")
        bot.send_message(message.chat.id, txt)

@bot.message_handler(commands=["tasksall"])
def cmd_tasksall(message):
    if not is_admin(message.from_user.id):
        return
    today = _today_msk()
    sent, failed = 0, 0
    with DB_LOCK:
        db = load_db()
        for uid, p in db["players"].items():
            if p.get("eliminated"):
                continue
            text, img = _assign_task(p, today)
            if _send_task_dm(uid, p, text, img):
                sent += 1
            else:
                failed += 1
        save_db(db)
    bot.reply_to(message, f"✅ Задания выданы всем: {sent}. Не доставлено: {failed}.\nНапишите в чат «задание», чтобы увидеть своё.")
    if message.chat.type in ("group", "supergroup"):
        bot.send_message(message.chat.id, "уебки, задания выданы! Напишите «задание» в чат, чтобы посмотреть своё.")

@bot.message_handler(commands=["taskself"])
def cmd_taskself(message):
    if not is_admin(message.from_user.id):
        return
    uid = str(message.from_user.id)
    with DB_LOCK:
        db = load_db()
        p = db["players"].get(uid)
        if not p:
            return bot.reply_to(message, "Сначала впиши имя через /start → «Вписать имя».")
        text, img = _assign_task(p)
        save_db(db)
    _send_task_dm(uid, p, text, img)
    bot.reply_to(message, "✅ Задание отправлено тебе в личку. Напиши «задание» в чат, чтобы увидеть.")

@bot.message_handler(commands=["task"])
def cmd_task_one(message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        return bot.reply_to(message, "Формат: /task имя  или  /task @username  или  /task uid")
    target = parts[1].strip()
    with DB_LOCK:
        db = load_db()
        found_uid, found_p = _find_player(db, target)
        if not found_p:
            return bot.reply_to(message, "Игрок не найден.")
        if found_p.get("eliminated"):
            return bot.reply_to(message, "Игрок выгнан. Сначала /unban.")
        text, img = _assign_task(found_p)
        save_db(db)
    ok = _send_task_dm(found_uid, found_p, text, img)
    bot.reply_to(message, "✅ Задание отправлено." if ok else "⚠️ Не смог написать игроку в личку.")
    if message.chat.type in ("group", "supergroup"):
        bot.send_message(message.chat.id, f"🎯 <b>{html.escape(get_mention(found_p))}</b> получил задание! Напиши «задание» в чат, чтобы посмотреть.")

@bot.message_handler(commands=["teach", "учи", "научи"])
def cmd_teach(message):
    if message.reply_to_message and (message.reply_to_message.text or "").strip():
        trig = message.reply_to_message.text.strip()
        parts = (message.text or "").split(maxsplit=1)
        resp = parts[1].strip() if len(parts) > 1 else ""
        if not resp:
            return bot.reply_to(message, "Ответь на сообщение и напиши: /teach как отвечать")
    else:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or ("=" not in parts[1] and "|" not in parts[1]):
            return bot.reply_to(message, "Формат: /teach триггер = ответ")
        body = parts[1]
        sep = "=" if "=" in body else "|"
        trig, resp = [x.strip() for x in body.split(sep, 1)]
    trig, resp = trig.strip()[:120], resp.strip()[:400]
    if len(trig) < 3 or not resp or "трешняк" in trig.lower():
        return bot.reply_to(message, "Некорректный триггер/ответ.")
    with DB_LOCK:
        db = load_db()
        learned = [x for x in db["learned"] if (x.get("trigger") or "").lower() != trig.lower()]
        if len(learned) >= 200:
            return bot.reply_to(message, "Лимит 200 обучений.")
        learned.append({"trigger": trig, "response": resp, "by_id": message.from_user.id, "by": message.from_user.username or ""})
        db["learned"] = learned
        save_db(db)
    bot.reply_to(message, f"✅ Выучил: <b>{html.escape(trig)}</b> → <i>{html.escape(resp)}</i>")

@bot.message_handler(commands=["learned"])
def cmd_learned(message):
    with DB_LOCK:
        db = load_db()
        ls = db["learned"]
    if not ls:
        return bot.reply_to(message, "Меня ещё не учили.")
    lines = [f"<b>Выучено ({len(ls)}):</b>"] + [f"• <b>{html.escape(x['trigger'])}</b> → <i>{html.escape(x['response'][:70])}</i>" for x in ls[-30:]]
    bot.reply_to(message, "\n".join(lines)[:3900])

@bot.message_handler(commands=["forget", "забудь"])
def cmd_forget(message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        return bot.reply_to(message, "Формат: /forget триггер")
    trig = parts[1].strip().lower()
    with DB_LOCK:
        db = load_db()
        new, removed, denied = [], False, False
        for x in db["learned"]:
            if x["trigger"].lower() == trig:
                if is_admin(message.from_user.id) or x.get("by_id") == message.from_user.id:
                    removed = True; continue
                denied = True
            new.append(x)
        if denied: return bot.reply_to(message, "Учил другой человек — удалить может он или админ.")
        if not removed: return bot.reply_to(message, "Не нашёл.")
        db["learned"] = new
        save_db(db)
    bot.reply_to(message, f"✅ Забыл «{html.escape(trig)}».")

@bot.message_handler(commands=["unban", "разбан"])
def cmd_unban(message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        return bot.reply_to(message, "Использование: /unban имя | @username | uid")
    target = parts[1].strip()
    with DB_LOCK:
        db = load_db()
        uid_f, p = _find_player(db, target)
        if not p:
            return bot.reply_to(message, "Игрок не найден.")
        p["eliminated"] = False
        save_db(db)
    bot.reply_to(message, f"✅ Игрок <b>{html.escape(get_name(p))}</b> разбанен.")

@bot.message_handler(commands=["banned"])
def cmd_banned(message):
    with DB_LOCK:
        db = load_db()
        banned = [p for p in db["players"].values() if p.get("eliminated")]
    if not banned:
        return bot.reply_to(message, "Выгнанных нет.")
    bot.reply_to(message, "\n".join(["<b>Выгнанные:</b>"] + [f"• {html.escape(get_name(p))}" for p in banned])[:3900])

@bot.message_handler(commands=["backup"])
def cmd_backup(message):
    if not is_admin(message.from_user.id): return
    with DB_LOCK: load_db()
    with open(DB_FILE, "rb") as f:
        bot.send_document(message.chat.id, f, caption="💾 Бэкап базы. Сохрани файл.")

@bot.message_handler(commands=["restore"])
def cmd_restore(message):
    if not is_admin(message.from_user.id): return
    PENDING.add(str(message.from_user.id))
    msg = bot.send_message(message.chat.id, "Пришли файл db.json документом:")
    bot.register_next_step_handler(msg, do_restore)

def do_restore(message):
    try:
        if not is_admin(message.from_user.id): return
        if not message.document:
            return bot.reply_to(message, "Нужен именно документ db.json.")
        data = json.loads(bot.download_file(bot.get_file(message.document.file_id).file_path).decode("utf-8"))
        for k, v in DEFAULT_DB.items():
            data.setdefault(k, json.loads(json.dumps(v)))
        with DB_LOCK: save_db(data)
        bot.reply_to(message, "✅ База восстановлена!")
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")
    finally:
        PENDING.discard(str(message.from_user.id))

def do_give_one(message, admin_uid):
    try:
        if str(message.from_user.id) != admin_uid:
            return
        target = (message.text or "").strip()
        with DB_LOCK:
            db = load_db()
            found_uid, found_p = _find_player(db, target)
            if not found_p:
                return bot.reply_to(message, "Игрок не найден.")
            if found_p.get("eliminated"):
                return bot.reply_to(message, "Игрок выгнан. Сначала /unban.")
            text, img = _assign_task(found_p)
            save_db(db)
        ok = _send_task_dm(found_uid, found_p, text, img)
        bot.reply_to(message, "✅ Задание отправлено." if ok else "⚠️ Не смог написать в личку.")
    finally:
        PENDING.discard(str(admin_uid))

def _load_font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except Exception: pass
    return ImageFont.load_default()

def _wrap(draw, text, font, w):
    words, lines, cur = text.split(), [], ""
    for x in words:
        t = (cur + " " + x).strip()
        if draw.textbbox((0, 0), t, font=font)[2] <= w or not cur: cur = t
        else: lines.append(cur); cur = x
    if cur: lines.append(cur)
    return lines

def make_meme(raw_bytes, caption):
    if not PIL_AVAILABLE or not raw_bytes: return None
    try:
        im = Image.open(io.BytesIO(raw_bytes))
        im.load()
        im = im.convert("RGB")
        if im.width > 1080:
            im = im.resize((1080, int(im.height * 1080 / im.width)))
        draw = ImageDraw.Draw(im)
        fs = max(28, im.width // 14)
        font = _load_font(fs)
        lines = _wrap(draw, caption.upper(), font, im.width - 40)
        lh = fs + 8
        th = len(lines) * lh + 30
        draw.rectangle([0, im.height - th, im.width, im.height], fill=(0, 0, 0))
        y = im.height - th + 15
        for ln in lines:
            w = draw.textbbox((0, 0), ln, font=font)[2]
            draw.text(((im.width - w) // 2, y), ln, font=font, fill=(255, 255, 255))
            y += lh
        out = io.BytesIO(); im.save(out, "JPEG", quality=88); out.seek(0)
        return out
    except Exception:
        return None

def send_meme(message, custom=""):
    cap = custom.strip() if custom else random.choice([
        "КОГДА ДУМАЛ, ЧТО ВСЁ ПОД КОНТРОЛЕМ", "Я В ПОНЕДЕЛЬНИК УТРОМ",
        "МОЁ ЛИЦО ПОСЛЕ ТРЕШ-ЗАДАНИЯ", "КОГДА ВСЕ ДЕЛАЮТ ВИД, ЧТО СТАБИЛЬНО",
    ])
    cid = str(message.chat.id)
    raw = None
    with DB_LOCK:
        db = load_db()
        pool = list(db["recent_media"].get(cid, []))
    for fid in reversed(pool[-10:]):
        try:
            raw = bot.download_file(bot.get_file(fid).file_path)
            if raw: break
        except Exception:
            pass
    if not raw:
        try:
            url = f"https://loremflickr.com/800/800/{MEME_POOL[random.randint(0, len(MEME_POOL)-1)]}?lock={random.randint(1,9999)}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=12).read()
        except Exception:
            raw = None
    img = make_meme(raw, cap) if raw else None
    if img:
        bot.send_photo(message.chat.id, img, caption=html.escape(cap))
    else:
        bot.send_message(message.chat.id, html.escape(cap))

@bot.message_handler(commands=["mem", "meme", "мем"])
def cmd_mem(message):
    send_meme(message)

@bot.message_handler(content_types=["text"])
def on_text(message):
    if not message.text or (message.from_user and message.from_user.is_bot): return
    uid, text = str(message.from_user.id), message.text
    if uid in PENDING: return
    low = text.lower().strip()
    is_group = message.chat.type in ("group", "supergroup")

    if is_group and len(text.strip()) >= 4 and not text.startswith("/"):
        try:
            with DB_LOCK:
                db = load_db()
                db["recent_msgs"].append({
                    "chat_id": message.chat.id,
                    "msg_id": message.message_id,
                    "uid": message.from_user.id,
                    "mention": f"@{message.from_user.username}" if message.from_user.username else (message.from_user.first_name or "бродяга"),
                    "text": text[:300],
                    "ts": int(time.time()),
                })
                now = int(time.time())
                db["recent_msgs"] = [m for m in db["recent_msgs"] if now - int(m.get("ts", 0)) <= 7 * 86400][-300:]
                save_db(db)
        except Exception:
            pass

    # --- МИМИКРИЯ ---
    if is_group:
        mimic_reply = None
        with DB_LOCK:
            db_m = load_db()
            mim = db_m.get("mimic", {}).get(str(message.chat.id))
            if mim:
                if time.time() < mim.get("until", 0):
                    t_uid = mim.get("uid")
                    pool = [
                        m["text"] for m in db_m.get("recent_msgs", [])
                        if str(m.get("uid")) == str(t_uid) and m.get("text") and len(m["text"].strip()) >= 5
                    ]
                    if pool and random.random() < 0.6:
                        q = random.choice(pool[-40:])
                        sw = random.choice(TRASH)
                        variants = [
                            f"{q}, {sw}",
                            f"{q}. {sw}, блять",
                            f"Я тебе говорю: {q}, {sw}",
                            f"{q} — вот так, {sw}",
                            f"{q}, сука, запомни",
                        ]
                        mimic_reply = random.choice(variants)
                else:
                    db_m["mimic"].pop(str(message.chat.id), None)
                    save_db(db_m)
        if mimic_reply:
            bot.reply_to(message, html.escape(mimic_reply)[:3900])
            return

    if is_group and low in ("рейтинг", "топ", "rating"):
        return cmd_rating(message)
    if is_group and (low == "задание" or low.startswith("задание ") or low in ("моё задание", "мое задание")):
        return cmd_mytask(message)
    if is_group and (low in ("сглыпа", "цитата", "вспомни") or low.startswith(("сглыпа ", "цитата ", "вспомни "))):
        with DB_LOCK:
            db = load_db()
            q = sglypa_quote(db, str(message.chat.id))
        if q:
            return bot.reply_to(message, q)
        return bot.reply_to(message, "Пока нечего вспомнить, блять.")
    if is_group and (low.startswith("стань ") or low.startswith("мимик ") or low.startswith("прикинься ")):
        parts = text.split(maxsplit=1)
        if len(parts) > 1:
            fake = message
            fake.text = "/mimic " + parts[1]
            return cmd_mimic(fake)
    m = re.match(r"^(?:/mem|/meme|мем)(?:\s+.*)?$", text.strip(), re.IGNORECASE | re.DOTALL)
    if m:
        m2 = re.match(r"^(?:/mem|/meme|мем)(?:\s+(.*))?$", text.strip(), re.IGNORECASE | re.DOTALL)
        return send_meme(message, (m2.group(1) or "") if m2 else "")
    if text.startswith("/"):
        return

    ensure_bot()
    reply_me = bool(message.reply_to_message and BOT_ID and message.reply_to_message.from_user and message.reply_to_message.from_user.id == BOT_ID)
    mention_me = bool(BOT_USERNAME and ("@" + BOT_USERNAME) in low)
    if is_group and (reply_me or mention_me or "трешняк" in low):
        try:
            with DB_LOCK:
                db = load_db(); db["last_mention"] = int(time.time()); save_db(db)
        except Exception: pass

    with DB_LOCK:
        db = load_db()
        lrn = None
        for x in db["learned"]:
            tr = x["trigger"].lower()
            if low == tr:
                lrn = (x["response"], 0.95); break
            if len(tr) >= 4 and tr in low and lrn is None:
                lrn = (x["response"], 0.55)
        if lrn and random.random() < lrn[1]:
            r = lrn[0].replace("{user}", get_mention(db["players"].get(uid)))
            while "{rnd}" in r: r = r.replace("{rnd}", random.choice(TRASH), 1)
            return bot.reply_to(message, html.escape(r)[:3900])
        if is_group and is_who(low):
            return bot.reply_to(message, html.escape(who_reply(text, db, uid)))
        if is_group and any(k in low for k in PHILO_KEYS):
            return bot.reply_to(message, html.escape(philo_reply(text, get_mention(db["players"].get(uid)))))
        p = db["players"].get(uid)
        db_snapshot = db

    trigger = ("трешняк" in low) or (is_group and (reply_me or mention_me))
    if is_group and not trigger:
        is_q = ("?" in text) or any(w in low for w in ("как дела", "привет", "здарова", "как ты", "что думаешь", "как жизнь"))
        if (is_q and random.random() < 0.05) or random.random() < 0.01:
            trigger = True
    if trigger:
        bot.reply_to(message, html.escape(tresh_reply(text, get_mention(p) if p else (message.from_user.first_name or "бродяга"), db=db_snapshot, chat_id=str(message.chat.id))))

@bot.callback_query_handler(func=lambda c: True)
def on_cb(call):
    data, uid, chat_id = call.data or "", str(call.from_user.id), str(call.message.chat.id)
    if data == "m:name":
        bot.answer_callback_query(call.id); return ask_name(call.message.chat.id, call.from_user.id)
    if data == "m:quiz":
        with DB_LOCK:
            db = load_db()
            if uid not in db["players"]:
                bot.answer_callback_query(call.id, "Сначала впиши имя", show_alert=True); return ask_name(call.message.chat.id, call.from_user.id)
            db["quiz"][uid] = {"i": 0, "s": 0}; save_db(db)
        bot.answer_callback_query(call.id); send_quiz_q(call.message.chat.id, uid, 0); return
    if data.startswith("q:"):
        _, tu, idxs, chs = data.split(":")
        if uid != tu: return bot.answer_callback_query(call.id, "Это чужой тест", show_alert=True)
        idx, ch = int(idxs), int(chs)
        with DB_LOCK:
            db = load_db(); prog = db["quiz"].get(uid)
            if not prog or prog["i"] != idx: return bot.answer_callback_query(call.id, "Вопрос закрыт")
            if ch: prog["s"] += QUIZ[idx][1]
            prog["i"] += 1
            if prog["i"] < len(QUIZ):
                save_db(db); bot.answer_callback_query(call.id); send_quiz_q(call.message.chat.id, uid, prog["i"])
            else:
                total = prog["s"]; db["quiz"].pop(uid, None)
                p = db["players"][uid]; p["quiz_done"] = True; p["quiz_score"] = total; p["score"] = p.get("score", 0) + total
                save_db(db); title, desc = get_title(total)
                bot.answer_callback_query(call.id)
                send_photo_safe(call.message.chat.id, task_img(f"q{total}"), f"🏁 <b>Тест пройден!</b>\n{total} баллов (макс {QUIZ_MAX})\nТитул: <b>{title}</b>\n{desc}", menu_kb())
        return
    if data == "m:rating": bot.answer_callback_query(call.id); return cmd_rating(call.message)
    if data == "m:mytask": bot.answer_callback_query(call.id); return cmd_mytask(call.message)
    if data == "m:alltasks": bot.answer_callback_query(call.id); return cmd_alltasks(call.message)
    if data == "m:submit":
        bot.answer_callback_query(call.id)
        with DB_LOCK: p = load_db()["players"].get(uid)
        if not p or not p.get("task"): return bot.send_message(call.message.chat.id, "Нет задания.")
        try:
            bot.send_message(int(uid), "📤 Пришли фото/видео-пруф в этот чат.")
            if str(call.message.chat.id) != str(uid): bot.send_message(call.message.chat.id, "📩 Написал в личку.")
        except Exception: bot.send_message(call.message.chat.id, "Открой бота и нажми /start.")
        return
    if data.startswith("pv:"):
        _, vs, pid = data.split(":"); vote = int(vs)
        with DB_LOCK:
            db = load_db(); pr = db["proofs"].get(pid)
            if not pr or pr["status"] != "voting": return bot.answer_callback_query(call.id, "Голосование закрыто", show_alert=True)
            if pr["uid"] == uid: return bot.answer_callback_query(call.id, "За себя нельзя 🙂", show_alert=True)
            if uid in pr["voters"]: return bot.answer_callback_query(call.id, "Уже голосовал", show_alert=True)
            pr["voters"][uid] = vote
            pr["yes" if vote else "no"] += 1
            y, n = pr["yes"], pr["no"]; save_db(db)
        bot.answer_callback_query(call.id, f"Голос учтён (👍{y} 👎{n}). Нужно минимум {PROOF_MIN_VOTES}, итоги через сутки.")
        return
    if data == "m:givepanel":
        if not is_admin(call.from_user.id):
            return bot.answer_callback_query(call.id, "Только для админа", show_alert=True)
        kb2 = types.InlineKeyboardMarkup(row_width=1)
        kb2.add(
            types.InlineKeyboardButton("📢 Всем игрокам", callback_data="m:giveall"),
            types.InlineKeyboardButton("👤 Себе", callback_data="m:giveself"),
            types.InlineKeyboardButton("🎯 Конкретному игроку", callback_data="m:giveone"),
        )
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "Кому выдать задания?", reply_markup=kb2)
        return
    if data == "m:giveall":
        if not is_admin(call.from_user.id):
            return bot.answer_callback_query(call.id, "Только для админа", show_alert=True)
        bot.answer_callback_query(call.id)
        today = _today_msk()
        sent, failed = 0, 0
        with DB_LOCK:
            db = load_db()
            for u, p in db["players"].items():
                if p.get("eliminated"): continue
                text, img = _assign_task(p, today)
                if _send_task_dm(u, p, text, img): sent += 1
                else: failed += 1
            save_db(db)
        bot.send_message(call.message.chat.id, f"✅ Выдано всем: {sent}. Не доставлено: {failed}.\nНапишите «задание» в чат, чтобы посмотреть своё.")
        return
    if data == "m:giveself":
        if not is_admin(call.from_user.id):
            return bot.answer_callback_query(call.id, "Только для админа", show_alert=True)
        bot.answer_callback_query(call.id)
        u = str(call.from_user.id)
        with DB_LOCK:
            db = load_db()
            p = db["players"].get(u)
            if not p: return bot.send_message(call.message.chat.id, "Сначала впиши имя.")
            text, img = _assign_task(p)
            save_db(db)
        _send_task_dm(u, p, text, img)
        bot.send_message(call.message.chat.id, "✅ Задание отправлено тебе в личку. Напиши «задание» в чат, чтобы увидеть.")
        return
    if data == "m:giveone":
        if not is_admin(call.from_user.id):
            return bot.answer_callback_query(call.id, "Только для админа", show_alert=True)
        bot.answer_callback_query(call.id)
        admin_uid = str(call.from_user.id)
        PENDING.add(admin_uid)
        msg = bot.send_message(call.message.chat.id, "Напиши имя, @username или uid игрока:")
        bot.register_next_step_handler(msg, do_give_one, admin_uid)
        return
    if data == "m:lock":
        if not is_admin(call.from_user.id): return bot.answer_callback_query(call.id, "Только админ", show_alert=True)
        with DB_LOCK:
            db = load_db(); ch = db["chats"].setdefault(chat_id, {})
            alive = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
            if len(alive) < 2: bot.answer_callback_query(call.id, "Нужно минимум 2", show_alert=True); return
            now = int(time.time())
            ch["vote"] = {"active": True, "ends_at": now + WEEK_SECONDS, "ballots": {}}
            save_db(db)
            kb = types.InlineKeyboardMarkup(row_width=1)
            for u, p in alive: kb.add(types.InlineKeyboardButton(f"Голос за: {get_name(p)}", callback_data=f"cast:{chat_id}:{u}"))
            kb.add(types.InlineKeyboardButton("Итоги", callback_data=f"vres:{chat_id}"), types.InlineKeyboardButton("Закрыть раунд", callback_data=f"vclose:{chat_id}"))
        bot.answer_callback_query(call.id); bot.send_message(call.message.chat.id, "Голосование на вылет открыто на 7 дней, выбирайте, блять.", reply_markup=kb); return
    if data == "m:vpanel":
        with DB_LOCK:
            db = load_db(); ch = db["chats"].get(chat_id) or {}; v = ch.get("vote")
            if not v or not v.get("active"): return bot.answer_callback_query(call.id, "Нет голосования", show_alert=True)
            kb = types.InlineKeyboardMarkup(row_width=1)
            for u, p in db["players"].items():
                if not p.get("eliminated"): kb.add(types.InlineKeyboardButton(f"Голос за: {get_name(p)}", callback_data=f"cast:{chat_id}:{u}"))
            kb.add(types.InlineKeyboardButton("Итоги", callback_data=f"vres:{chat_id}"), types.InlineKeyboardButton("Закрыть раунд", callback_data=f"vclose:{chat_id}"))
        bot.answer_callback_query(call.id); bot.send_message(call.message.chat.id, "Выбери участника:", reply_markup=kb); return
    if data.startswith("cast:"):
        _, cid, tu = data.split(":")
        with DB_LOCK:
            db = load_db(); v = (db["chats"].get(cid) or {}).get("vote")
            if not v or not v.get("active"): return bot.answer_callback_query(call.id, "Голосование закрыто", show_alert=True)
            v["ballots"][uid] = tu; save_db(db); nm = get_name(db["players"].get(tu))
        bot.answer_callback_query(call.id, f"Голос за {nm} учтён")
        return
    if data.startswith("vres:"):
        _, cid = data.split(":")
        with DB_LOCK:
            db = load_db(); v = (db["chats"].get(cid) or {}).get("vote")
            if not v: return bot.answer_callback_query(call.id, "Нет голосования", show_alert=True)
            cnt = {}
            for t in v.get("ballots", {}).values(): cnt[t] = cnt.get(t, 0) + 1
            lines = [f"<b>Голосование:</b> {'идёт' if v.get('active') else 'завершено'}", f"Голосов: {len(v.get('ballots', {}))}"]
            for u, c in sorted(cnt.items(), key=lambda kv: -kv[1]): lines.append(f"• {html.escape(get_name(db['players'].get(u)))}: {c}")
        bot.answer_callback_query(call.id); bot.send_message(call.message.chat.id, "\n".join(lines)); return
    if data.startswith("vclose:"):
        if not is_admin(call.from_user.id): return bot.answer_callback_query(call.id, "Только админ", show_alert=True)
        _, cid = data.split(":")
        with DB_LOCK:
            db = load_db(); v = (db["chats"].get(cid) or {}).get("vote")
            if v:
                v["active"] = False
                if v.get("ballots"):
                    cnt = {}
                    for t in v["ballots"].values(): cnt[t] = cnt.get(t, 0) + 1
                    vic = max(cnt, key=cnt.get)
                    if vic in db["players"]: db["players"][vic]["eliminated"] = True
                save_db(db)
        bot.answer_callback_query(call.id); bot.send_message(call.message.chat.id, "Раунд закрыт, блять."); return

def run_polling():
    try: bot.remove_webhook()
    except Exception: pass
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
        except Exception as e:
            print("[POLL]", e)
            time.sleep(10)

if __name__ == "__main__":
    start_health()
    ensure_bot()
    threading.Thread(target=background_loop, daemon=True).start()
    threading.Thread(target=periodic_trash_loop, daemon=True).start()
    threading.Thread(target=periodic_distort_loop, daemon=True).start()
    run_polling()
