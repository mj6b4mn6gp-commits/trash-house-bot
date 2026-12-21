import datetime
import html
import json
import os
import random
import re
import threading
import time
import zlib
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
TASK_HOUR = 9  # 09:00 МСК

PENDING_ACTIONS = set()
BOT_ID = None
BOT_USERNAME = None

# ============ ТЕСТ ============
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
QUIZ_MAX = sum(p for _, p in QUIZ_QUESTIONS)

QUIZ_TITLES = [
    (10, "🐣 Домашний пирожочек", "Ты вообще случайно сюда зашёл. Для тебя трэш — забыть пакет на кассе или лечь спать после двух ночи."),
    (25, "🎒 Юный авантюрист", "Пару раз жизнь помотала, есть что вспомнить на вписке, но в целом всё культурно и без криминала."),
    (45, "🍺 Ветеран вписок", "Уважаемый человек на районе. Местами было страшно, местами стыдно, но зато какой лор!"),
    (65, "👑 Мастер ТрЕшХаУсА", "Тебе давно пора заводить свой канал и собирать донаты. Удивительно, что ты до сих пор на свободе и в здравом уме."),
    (999, "🔥 Легенда, выживший вопреки", "Ты прошёл эту игру на ультра-харде. Срочно надиктовывай биографию, пока не забыл."),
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

TASK_IMG_TAGS = {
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
DARK_TAG_POOL = [
    "russia,panelka,dark", "russia,podezd,night", "russia,street,winter,dark",
    "russia,dvor,alcohol", "homeless,street,russia", "gopnik,russia,street",
    "russia,night,alley", "ussr,building,dark", "russia,smoke,street",
    "russia,metro,night", "alcohol,bottle,street,dark", "russia,village,old,dark",
    "brutalism,building,russia", "russia,rain,street,night", "russia,railway,night",
]

def task_image(seed):
    seed_s = str(seed)
    tag = TASK_IMG_TAGS.get(seed_s) or DARK_TAG_POOL[zlib.crc32(seed_s.encode()) % len(DARK_TAG_POOL)]
    lock = (zlib.crc32(seed_s.encode()) % 9000) + 1
    return f"https://loremflickr.com/800/600/{tag}?lock={lock}"

def fallback_image(seed):
    lock = (zlib.crc32(str(seed).encode()) % 9000) + 1
    return f"https://picsum.photos/seed/{lock}/800/600?grayscale&blur=1"

# ============ МАТЕРШИННИК ============
TRASH_WORDS = [
    "сука", "блять", "пиздец", "уебище", "гандон", "мразота",
    "давалка", "шалава", "грязнулька", "шлюха", "пидор",
    "ебень", "марамойка", "швабра", "пидорок", "униженный петух",
]

FORECAST_PHRASES = [
    "день пройдёт как в падике без света — {w}",
    "утром проспишь, днём охуеешь, вечером бухать — {w}",
    "ждёшь день как зарплату — {w}",
    "соседи сверху решат, что ты им должен — {w}",
    "начальник или препод включит режим суки — {w}",
    "кошелёк опустеет быстрее, чем унитаз смывает — {w}",
    "на улице будет мрачно, как в подъезде — {w}",
    "вечером лавочка и пиво, если не {w}",
    "бывшая или бывший всплывёт — {w}",
    "интернет отвалится в самый момент — {w}",
    "деньги уйдут как вода в унитаз — {w}",
    "будет весело, как на пожаре в дурдоме — {w}",
    "сон будет странный, как программа по НТВ — {w}",
    "кто-то из чата опять {w}",
    "сегодня ты главный {w}",
]

def _fmt(template, name=""):
    if name:
        return template.replace("{name}", name)
    return template.replace("{name}, ", "").replace("{name}", "")

def generate_treshnyak_reply(text, addressed_name=""):
    raw = (text or "").strip()
    low = raw.lower()
    idx = low.find("трешняк")
    query = raw[idx + len("трешняк"):].strip(" ,.!?-—:;") if idx != -1 else raw
    q = query.lower()
    name = addressed_name or ""

    k = random.choice([1, 2])
    chosen = random.sample(TRASH_WORDS, k)
    w1 = chosen[0]
    w2 = chosen[1] if len(chosen) > 1 else ""

    greetings = ["привет", "здарова", "хай", "ку", "доброе утро", "добрый день", "добрый вечер"]
    how_are = ["как дела", "как ты", "че как", "чё как", "как жизнь", "как настроение", "как сам", "как сама"]
    fortune = ["день", "пройдет", "пройдёт", "гадание", "погадай", "судьба", "будущее",
               "что меня ждет", "что будет", "прогноз", "удача"]
    money = ["деньги", "бабки", "зарплата", "долг", "кредит", "ставки", "крипта", "бабло"]
    work = ["работа", "учеба", "учёба", "сессия", "начальник", "шеф", "экзамен", "пара", "универ"]
    love = ["любовь", "отношения", "бывшая", "бывший", "девушка", "парень", "свидание", "секс"]
    weather = ["погода", "холодно", "дождь", "зима", "лето", "завтра", "снег"]
    food = ["еда", "жрать", "голод", "пиво", "водка", "бухать", "алкоголь", "пожрать", "столовая"]
    games = ["игра", "дота", "кс", "комп", "телефон", "инет", "интернет", "тикток", "ютуб"]
    sleep = ["спать", "сон", "выспаться", "будильник", "утро"]
    party = ["тусовка", "вписка", "движ", "клуб", "вечеринка", "гулять"]
    insult = ["ты ", "сам ", "дурак", "лох", "чмо", "пидор", "сука", "блять", "нахуй", "уебок", "мразь"]
    about_bot = ["кто ты", "как тебя зовут", "что ты умеешь", "ты бот", "твое имя", "твоё имя"]
    thanks = ["спасибо", "благодарю", "спс"]
    bye = ["пока", "до связи", "увидимся", "давай"]
    compliment = ["крутой", "молодец", "красава", "умница", "хорош"]

    context = None

    if any(w in q for w in greetings):
        context = random.choice([
            "привет-привет, {name}, чё припёрся в наш падик",
            "здарова, {name}, чё как сам, чё молчишь как в кредитном отделении",
            "привет, {name}, давно тебя тут не было, уже думали ты в дурку загремел",
            "о, {name}, явился, не запылился",
        ])
    elif any(w in q for w in how_are):
        context = random.choice([
            "дела как в падике в три ночи — свет мигает, соседи орут, но жить можно, {name}",
            "дела нормально, только настроение как у бомжа на морозе, {name}",
            "дела пиздато, но лучше не спрашивай, а то расскажу всю биографию, {name}",
            "как дела? Как в коммуналке после отключения горячей воды, {name}",
        ])
    elif any(w in q for w in fortune):
        morning = random.choice([
            "автобус уйдёт прямо перед носом", "сосед сверху включит перфоратор в 7 утра",
            "в падике опять кто-то разобьёт лампочку", "кошелёк окажется пустым, как холодильник у студента",
            "будильник ты проспишь, как последняя шалава",
        ])
        afternoon = random.choice([
            "начальник или препод вынесет весь мозг", "в магазине опять всё подорожает",
            "друг попросит в долг до получки", "интернет отвалится в самый нужный момент",
            "в столовке кончится еда",
        ])
        evening = random.choice([
            "ждёт лавочка с пивом и философские разговоры про смысл жизни",
            "бывшая/бывший напомнит о себе", "придётся тащиться через весь город в час пик",
            "соседи устроят гулянку без тебя", "кредитка напомнит о своём существовании",
        ])
        night = random.choice([
            "сон будет странный, как программа по НТВ", "приснится работа или учёба",
            "телефон сядет в самый неподходящий момент", "будешь втыкать в потолок до трёх ночи",
        ])
        context = f"Насчёт твоего дня гадание такое, {name}: утром — {morning}; днём — {afternoon}; вечером — {evening}; а ночью — {night}."
    elif any(w in q for w in money):
        context = random.choice([
            "с бабками беда, {name} — уйдут как вода в унитаз, ещё и должен останешься",
            "деньги придут и тут же уйдут на долги, кредиты и прочую хуйню, {name}",
            "про финансы лучше не начинай, {name}, а то инфаркт схватишь",
        ])
    elif any(w in q for w in work):
        context = random.choice([
            "на работе/учёбе будет весело, как на пожаре в дурдоме, {name}",
            "начальник будет докапываться до всего, даже до твоей рожи, {name}",
            "учёба/работа — сплошная нервотрёпка, готовься, {name}",
        ])
    elif any(w in q for w in love):
        context = random.choice([
            "в любви будет полный бардак, как в общаге после пьянки, {name}",
            "бывшая/бывший всплывёт как говно в проруби, {name}",
            "свидание пройдёт странно, но запомнится, {name}",
        ])
    elif any(w in q for w in weather):
        context = random.choice([
            "погода будет мрачная, как стены в панельке, {name}",
            "будет холодно и сыро, как в подъезде без окон, {name}",
            "на улице опять серо и тоскливо, {name}",
        ])
    elif any(w in q for w in food):
        context = random.choice([
            "жрать будет нечего, кроме макарон по-флотски, {name}",
            "бухать сегодня — святое дело, {name}",
            "пиво будет тёплым, как в ларьке у вокзала, {name}",
            "с голоду не сдохнешь, но придётся потерпеть, {name}",
        ])
    elif any(w in q for w in games):
        context = random.choice([
            "в играх тебя опять будут выносить как последнего, {name}",
            "телефон сядет в самый неподходящий момент, {name}",
            "инет будет тормозить как в общаге, {name}",
        ])
    elif any(w in q for w in sleep):
        context = random.choice([
            "поспать сегодня не получится, {name}",
            "будильник прозвенит как сука, {name}",
            "сон будет чуткий, как у бомжа на вокзале, {name}",
        ])
    elif any(w in q for w in party):
        context = random.choice([
            "тусовка будет дикая, {name}, но утром будет больно",
            "на вписке опять кто-то разобьёт что-то, {name}",
            "движ будет как в падике при пожаре, {name}",
        ])
    elif any(w in q for w in about_bot):
        context = random.choice([
            "я местный бот-матершинник, зови меня Трешняк, {name}",
            "я тут за главного матершинника, {name}",
            "я бот, который говорит то, что другие стесняются, {name}",
        ])
    elif any(w in q for w in thanks):
        context = random.choice([
            "не за что, {name}, обращайся",
            "да ладно, {name}, не благодари",
            "спасибо в карман не положишь, {name}",
        ])
    elif any(w in q for w in bye):
        context = random.choice([
            "давай, {name}, не забудь помыться",
            "пока, {name}, не отсвечивай в падике",
            "до связи, {name}, удачи там",
        ])
    elif any(w in q for w in compliment):
        context = random.choice([
            "да я знаю, {name}, что я хорош",
            "спасибо, {name}, но ты тоже не подарок",
            "ладно, {name}, уговорил",
        ])
    elif any(w in q for w in insult):
        context = random.choice([
            "сам такой, {name}",
            "да пошёл ты, {name}",
            "чё ты мне тыкаешь, {name}",
            "слышь, {name}, потише",
            "да я тебя сейчас в падике закопаю, {name}",
        ])
    else:
        words = [w for w in re.findall(r"[а-яёa-z0-9]{3,}", q)
                 if w not in ("трешняк", "это", "как", "что", "мне", "тебя", "твой", "твоя", "твое", "твоё")]
        topic = max(words, key=len) if words else "твоя тема"
        context = random.choice([
            f"Насчёт «{topic}» — будет полный бардак, но потом разгребёшься, {name}",
            f"«{topic}» — это как падик без света: страшно, но пройти можно, {name}",
            f"По поводу «{topic}» — не надейся на лучшее, готовься к веселому, {name}",
            f"Тут про «{topic}» можно сказать одно — будет очень бурно, {name}",
            f"«{topic}»? Ну ты и выбрал тему, {name}",
        ])

    context = _fmt(context, name).strip()

    if w2:
        tail = f"{w1}, {w2}"
    else:
        tail = w1

    variants = [
        f"{context}, {tail}!",
        f"{tail.capitalize()}, {context}!",
        f"Слушай, {context}, {tail}.",
        f"Бля, {context}, {tail}!",
        f"Ну ты и {tail}, {context}.",
    ]
    return random.choice(variants)

def generate_short_forecast():
    phrase = random.choice(FORECAST_PHRASES)
    w = random.choice(TRASH_WORDS)
    return phrase.format(w=w)

def generate_morning_forecast(db):
    players = [p for p in db.get("players", {}).values() if not p.get("eliminated")]
    if not players:
        players = list(db.get("players", {}).values())
    if not players:
        return None

    lines = ["☀️ <b>Доброе утро, падлы!</b>", ""]
    shown = players[:20]
    for p in shown:
        if p.get("username"):
            mention = "@" + p["username"]
        else:
            mention = html.escape(p.get("name", "бродяга"))
        phrase = generate_short_forecast()
        lines.append(f"• {mention} — {html.escape(phrase)}")

    if len(players) > 20:
        lines.append(f"…и остальные тоже {random.choice(TRASH_WORDS)}!")

    lines.append("")
    lines.append(f"Кто первый проебётся — тот {random.choice(TRASH_WORDS)}!")
    return "\n".join(lines)

def generate_periodic_trash_message(db):
    players = [p for p in db.get("players", {}).values() if not p.get("eliminated")]
    if not players:
        players = list(db.get("players", {}).values())

    if players:
        if random.random() < 0.35:
            picks = players[:10]
        else:
            picks = random.sample(players, min(2, len(players)))
        parts = []
        for p in picks:
            if p.get("username"):
                parts.append("@" + p["username"])
            else:
                parts.append(p.get("name", "бродяга"))
        addr = ", ".join(parts)
    else:
        addr = random.choice(["эй, падик", "народ в хате", "вы там чё притихли"])

    topic = random.choice([
        "как дела", "чё молчим в чате", "кто сегодня бухает",
        "как пройдет сегодняшний день", "чё по планам на вечер",
        "когда задания выполнять будете", "кто из вас сегодня самый конченый",
        "чё за тишина как в морге", "как жизнь в общаге",
        "кто пойдёт за добавкой", "чё там с бабками у кого",
    ])
    reply = generate_treshnyak_reply("трешняк " + topic)
    if random.random() < 0.5:
        msg = f"{addr}, {reply}"
    else:
        msg = f"{reply} {addr}"
    return html.escape(msg)

# ============ БАЗА ============
DEFAULT_DB = {
    "players": {},
    "quiz_progress": {},
    "chats": {},
    "proofs": {},
    "counters": {"proof": 0},
    "last_forecast_date": None,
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

# ============ ГОЛОСОВАНИЕ НА ВЫЛЕТ ============
def start_vote_for_chat(db, chat_id):
    chat = db["chats"].setdefault(chat_id, {"roster_locked": True, "vote": None})
    alive = {u: p for u, p in db.get("players", {}).items() if not p.get("eliminated")}
    if len(alive) < 2:
        return False, "Нужно минимум 2 живых игрока."
    now = int(time.time())
    chat["roster_locked"] = True
    chat["vote"] = {
        "active": True, "started_at": now, "ends_at": now + WEEK_SECONDS,
        "topic": "Еженедельное голосование на вылет", "ballots": {},
    }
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

# ============ HEALTH ============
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

def ensure_bot_info():
    global BOT_ID, BOT_USERNAME
    if BOT_ID is None:
        try:
            me = bot.get_me()
            BOT_ID = me.id
            BOT_USERNAME = (me.username or "").lower()
        except Exception as e:
            print(f"[BOT INFO] {e}")

def send_photo_safe(chat_id, image_url, caption="", reply_markup=None, seed="dark"):
    try:
        return bot.send_photo(chat_id, image_url, caption=caption, reply_markup=reply_markup)
    except Exception as e:
        print(f"[IMG FALLBACK] {e}")
        try:
            return bot.send_photo(chat_id, fallback_image(seed), caption=caption, reply_markup=reply_markup)
        except Exception as e2:
            print(f"[IMG FAIL] {e2}")
            return bot.send_message(chat_id, caption or "Картинка не загрузилась", reply_markup=reply_markup)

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

# ============ ФОНОВЫЙ ЦИКЛ ============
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
            forecast_text = None

            with DB_LOCK:
                db = load_db()
                eliminations = process_expired_votes(db)

                if GROUP_CHAT_ID and now.hour >= TASK_HOUR and db.get("last_forecast_date") != today:
                    forecast_text = generate_morning_forecast(db)
                    if forecast_text:
                        db["last_forecast_date"] = today

                if now.hour >= TASK_HOUR:
                    for uid, p in db["players"].items():
                        if p.get("eliminated"):
                            continue
                        if p.get("last_task_date") == today:
                            continue
                        task_text, seed = random.choice(TASKS)
                        image = task_image(seed)
                        p["current_task"] = {
                            "date": today, "task": task_text, "image": image,
                            "status": "pending", "proof_id": None,
                        }
                        p["last_task_date"] = today
                        to_send.append((uid, task_text, image))
                save_db(db)

            if forecast_text:
                try:
                    bot.send_message(int(GROUP_CHAT_ID), forecast_text)
                except Exception as e:
                    print(f"[FORECAST] {e}")

            for chat_id, victim_uid, name in eliminations:
                try:
                    send_photo_safe(
                        chat_id, task_image("elim_podezd"),
                        caption=f"☠️ <b>Еженедельное выбывание</b>\n\nИгрок <b>{html.escape(name)}</b> покидает игру.",
                        seed=f"elim_{victim_uid}",
                    )
                except Exception as e:
                    print(f"[ELIM] {e}")

            for uid, task_text, image in to_send:
                try:
                    send_photo_safe(
                        int(uid), image,
                        caption=(f"🎯 <b>Треш-задание на сегодня</b>\n\n"
                                 f"{html.escape(task_text)}\n\n"
                                 f"📸 Когда выполнишь — пришли фото/видео-пруф <b>в этот чат</b>.\n"
                                 f"Пруф попадёт в беседу, все проголосуют 👍/👎."),
                        seed=uid,
                    )
                except Exception as e:
                    print(f"[TASK] {uid}: {e}")
        except Exception as e:
            print(f"[LOOP] {e}")
        time.sleep(300)

# ============ АВТО-ТРЕШНЯК ============
def periodic_trash_loop():
    time.sleep(random.randint(10 * 60, 20 * 60))
    while True:
        try:
            if GROUP_CHAT_ID:
                with DB_LOCK:
                    db = load_db()
                    msg = generate_periodic_trash_message(db)
                if msg:
                    bot.send_message(int(GROUP_CHAT_ID), msg)
        except Exception as e:
            print(f"[PERIODIC TRASH] {e}")
        time.sleep(random.randint(15 * 60, 35 * 60))

# ============ ПРУФЫ ============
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

# ============ ИМЯ ============
def prompt_for_name(chat_id, user_id):
    uid = str(user_id)
    PENDING_ACTIONS.add(uid)
    msg = bot.send_message(chat_id, "Напиши в ответ своё имя:")
    bot.register_next_step_handler(msg, save_player_name, uid)

def save_player_name(message, uid):
    PENDING_ACTIONS.discard(str(uid))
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
    send_photo_safe(
        message.chat.id, task_image("panelka_trash"),
        caption=("<b>Мини-игра ТрЕшХаУс</b>\n\n"
                 "1. Впиши своё имя.\n"
                 "2. Пройди тест новичка (25 вопросов, баллы за «да»).\n"
                 "3. Каждый день в 09:00 приходит треш-задание с мрачной картинкой.\n"
                 "4. Выполнил → шли фото/видео-пруф боту в личку → беседа голосует 👍/👎.\n"
                 "5. Раз в неделю — голосование на вылет.\n\n"
                 "Рейтинг в беседе: <code>/rating</code>\n"
                 "Бот-матершинник сам пишет в беседу и отвечает на вопросы."),
        reply_markup=main_menu_kb(), seed="start_trash",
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
    send_photo_safe(message.chat.id, ct["image"], caption=caption, seed=uid)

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
            send_photo_safe(message.chat.id, ct["image"], caption=caption, seed=uid)
        else:
            bot.send_message(message.chat.id, f"👤 <b>{name}</b> · очки: <b>{score}</b> · задания нет")

@bot.message_handler(commands=["rating", "top", "рейтинг"])
def cmd_rating(message):
    with DB_LOCK:
        db = load_db()
        text = format_rating(db)
    if len(text) <= 900:
        send_photo_safe(message.chat.id, task_image("rating_panelka"), caption=text, seed="rating")
    else:
        send_photo_safe(message.chat.id, task_image("rating_panelka"), caption="<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>", seed="rating")
        bot.send_message(message.chat.id, text)

# ============ БЭКАП ============
@bot.message_handler(commands=["backup"])
def cmd_backup(message):
    if not is_admin(message.from_user.id):
        return
    with DB_LOCK:
        load_db()
    with open(DB_FILE, "rb") as f:
        bot.send_document(message.chat.id, f, caption="💾 Бэкап базы. Сохрани файл.")

@bot.message_handler(commands=["restore"])
def cmd_restore(message):
    if not is_admin(message.from_user.id):
        return
    uid = str(message.from_user.id)
    PENDING_ACTIONS.add(uid)
    msg = bot.send_message(message.chat.id, "Пришли файл db.json (именно документом) для восстановления.")
    bot.register_next_step_handler(msg, do_restore)

def do_restore(message):
    PENDING_ACTIONS.discard(str(message.from_user.id))
    if not is_admin(message.from_user.id):
        return
    if not message.document:
        bot.reply_to(message, "Нужно прислать файл db.json документом.")
        return
    try:
        file_info = bot.get_file(message.document.file_id)
        downloaded = bot.download_file(file_info.file_path)
        data = json.loads(downloaded.decode("utf-8"))
        for k, v in DEFAULT_DB.items():
            data.setdefault(k, json.loads(json.dumps(v)))
        with DB_LOCK:
            save_db(data)
        bot.reply_to(message, "✅ База восстановлена!")
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")

# ============ ТРЕШНЯК В ЧАТЕ ============
@bot.message_handler(content_types=["text"])
def chat_text_handler(message):
    text = message.text or ""
    if not text:
        return
    if message.from_user and message.from_user.is_bot:
        return
    uid = str(message.from_user.id)
    if uid in PENDING_ACTIONS:
        return
    if text.startswith("/"):
        return

    low = text.lower()
    is_group = message.chat.type in ("group", "supergroup")

    ensure_bot_info()
    reply_to_me = bool(
        message.reply_to_message
        and BOT_ID
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.id == BOT_ID
    )
    mention_me = bool(BOT_USERNAME and ("@" + BOT_USERNAME) in low)

    trigger = False
    if "трешняк" in low:
        trigger = True
    elif is_group:
        if reply_to_me or mention_me:
            trigger = True
        else:
            is_question = (
                "?" in text
                or any(w in low for w in [
                    "как дела", "привет", "здарова", "хай", "ку",
                    "че как", "чё как", "как ты", "что думаешь",
                    "погадай", "как пройдет", "как пройдёт",
                    "че будет", "чё будет", "как жизнь",
                ])
            )
            if is_question and random.random() < 0.65:
                trigger = True
            elif random.random() < 0.15:
                trigger = True

    if not trigger:
        return

    if is_group and message.from_user.username:
        addr_name = "@" + message.from_user.username
    else:
        addr_name = message.from_user.first_name or message.from_user.username or "бродяга"

    reply = generate_treshnyak_reply(text, addressed_name=addr_name)
    bot.reply_to(message, html.escape(reply))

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
        send_photo_safe(call.message.chat.id, task_image("quiz_podezd"),
                        caption="📋 <b>Тест новичка</b>\n\nОтвечай честно. За «Да» — баллы.", seed="quiz")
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
                send_photo_safe(
                    call.message.chat.id, task_image(f"quiz_result_{total_pts}"),
                    caption=(f"🏁 <b>Тест пройден!</b>\n\n"
                             f"Результат: <b>{total_pts}</b> баллов (макс {QUIZ_MAX})\n"
                             f"Титул: <b>{title}</b>\n\n{desc}\n\n"
                             f"🔥 Задания приходят каждый день в 09:00."),
                    reply_markup=main_menu_kb(), seed=f"qres{total_pts}",
                )
        return

    if data == "menu:rating":
        bot.answer_callback_query(call.id)
        with DB_LOCK:
            db = load_db()
            text = format_rating(db)
        if len(text) <= 900:
            send_photo_safe(call.message.chat.id, task_image("rating_panelka"), caption=text, seed="rating")
        else:
            send_photo_safe(call.message.chat.id, task_image("rating_panelka"), caption="<b>РЕЙТИНГ ТРЭШ-ХАУСА</b>", seed="rating")
            bot.send_message(call.message.chat.id, text)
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
        send_photo_safe(call.message.chat.id, ct["image"], caption=caption, seed=uid)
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
        passed = False
        threshold = 1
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
                bot.send_message(
                    proof["group_chat_id"],
                    f"<b>Итог голосования:</b> ✅ Выполнено\n"
                    f"👍 {proof['yes']}  |  👎 {proof['no']}  (порог {threshold})\n+2 очка",
                )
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
    ensure_bot_info()
    threading.Thread(target=assign_daily_tasks_loop, daemon=True).start()
    threading.Thread(target=periodic_trash_loop, daemon=True).start()
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
