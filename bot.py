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
from PIL import Image, ImageDraw, ImageFont
from telebot import types

TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is not set")
ADMINS = {x.strip() for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
GROUP_ID = os.environ.get("GROUP_CHAT_ID", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "").strip()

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
ACTIVE_JEOPARDY = {}
BOT_ID = None
BOT_USER = None
RECENT = deque(maxlen=400)
R_LOCK = threading.Lock()
STEAL_ATTEMPTS = {}

SHOP_ITEMS = {
    "beer": ("🍺 Пиво", 150),
    "vodka": ("🍾 Водка", 300),
    "dose": ("💉 Доза", 500),
}


def _build_10y_meme_templates():
    openers = [
        "POV: 2016–2026", "Когда в 3 ночи", "Никто: вообще никто", "Я в понедельник",
        "Мой мозг в 2026", "Админ после деплоя", "Вписка пошла не по плану",
        "План был такой", "Реальность:", "Ожидание:", "Когда сказал «я чуть-чуть»",
        "Собеседник:", "Чат в 4 утра", "Кошелёк после шопа", "Настроение:",
        "Снова «последний кружок»", "Утро после субботы", "Баланс дублей:",
    ]
    middles = [
        "зашёл на 5 минут", "решил проверить логи", "купил откуп от копов",
        "включил свою игру", "забыл пароль от жизни", "перепутал чат с личкой",
        "пошёл за хлебом и пропал", "сделал вид что так и надо", "упал на ровном месте",
        "поверил прогнозу погоды", "запустил /mimic", "спрятал дубли под PIN",
        "начал спорить с ботом", "проспал будильник", "вышел на связь",
    ]
    closers = [
        "и началось", "спойлер: не помогло", "классика жанра", "без комментариев",
        "кринж разблокирован", "осуждаем (нет)", "итог предсказуем", "снова в деле",
        "легенда", "отчислен досрочно", "респект за смелость", "всё по канону",
    ]
    templates = []
    for i in range(1000):
        op = openers[i % len(openers)]
        md = middles[(i * 7 + i // len(openers)) % len(middles)]
        cl = closers[(i * 13 + i // 37) % len(closers)]
        yr = 2016 + (i % 11)
        templates.append((f"{op} [{yr}]", f"{md} — {cl}"))
    return templates


MEME_TEMPLATES_10Y = _build_10y_meme_templates()

JEOPARDY_POOL = {
    "Кино и сериалы": {
        100: ("Какой фильм считается первым в истории кинематографа?", ["прибытие поезда", "братья люмьер", "прибытие поезда на вокзал ла сьота"]),
        200: ("Кто сыграл главную роль в «Форресте Гампе»?", ["том хэнкс", "хэнкс"]),
        300: ("В каком сериале есть фраза «Зима близко»?", ["игра престолов"]),
        400: ("Как зовут главного героя «Матрицы»?", ["нео", "томас андерсон"]),
        500: ("Какой мультфильм студии Pixar вышел первым?", ["история игрушек"]),
        600: ("Кто режиссёр «Побег из Шоушенка»?", ["фрэнк дарабонт", "дарабонт"]),
        700: ("Из какого фильма фраза «Я сделаю ему предложение, от которого он не сможет отказаться»?", ["крестный отец", "крёстный отец"]),
        800: ("Сколько частей в оригинальной трилогии «Звёздных войн»?", ["три", "3"]),
        900: ("Какой актёр сыграл Джеймса Бонда чаще всех?", ["роджер мур", "мур"]),
        1000: ("Какой сериал стал самым просматриваемым на Netflix в 2021 году?", ["игра в кальмара"]),
    },
    "Музыка": {
        100: ("Какая группа выпустила альбом «Dark Side of the Moon»?", ["pink floyd", "пинк флойд"]),
        200: ("Кто спел хит «Smells Like Teen Spirit»?", ["nirvana", "нирвана"]),
        300: ("Какой инструмент чаще всего ассоциируется с джазом?", ["саксофон"]),
        400: ("Кто написал «Лунную сонату»?", ["бетховен", "людвиг ван бетховен"]),
        500: ("Какой жанр музыки возник в Детройте в конце 1980-х и стал основой для техно?", ["детройт техно", "техно"]),
        600: ("Кто считается «королём поп-музыки»?", ["майкл джексон", "джексон"]),
        700: ("Какой трек стал вирусным благодаря TikTok и «танцу с руками»?", ["blinding lights", "the weeknd"]),
        800: ("На каком языке поют K-pop группы?", ["корейский", "на корейском"]),
        900: ("Какой инструмент используют для настройки оркестра?", ["гобой"]),
        1000: ("Кто из российских исполнителей выпустил трек «Плачу на техно»?", ["cream soda", "крим сода"]),
    },
    "История": {
        100: ("В каком году началась Вторая мировая война?", ["1939"]),
        200: ("Кто был первым императором России?", ["петр 1", "петр первый", "петр i"]),
        300: ("Какое событие называют «Бостонским чаепитием»?", ["протест колонистов", "чаепитие", "1773"]),
        400: ("Где зародилась цивилизация Древнего Египта?", ["нил", "долина нила", "в долине реки нил"]),
        500: ("Кто открыл Америку для европейцев?", ["колумб", "христофор колумб"]),
        600: ("Что такое Великая хартия вольностей?", ["документ", "хартия", "1215"]),
        700: ("Когда пала Берлинская стена?", ["1989"]),
        800: ("Кто основал Рим?", ["ромул"]),
        900: ("Какой город был столицей Византии?", ["константинополь"]),
        1000: ("Что означал «железный занавес»?", ["барьер", "холодная война", "политический барьер"]),
    },
    "Наука и техника": {
        100: ("Что измеряет амперметр?", ["сила тока", "силу электрического тока", "ток"]),
        200: ("Какой элемент обозначается символом Fe?", ["железо"]),
        300: ("Кто сформулировал законы движения и всемирного тяготения?", ["ньютон", "исаак ньютон"]),
        400: ("Что такое ДНК?", ["дезоксирибонуклеиновая кислота", "днк"]),
        500: ("Какой газ преобладает в атмосфере Земли?", ["азот"]),
        600: ("Что изучает астрономия?", ["небесные тела", "вселенную", "космос"]),
        700: ("Что означает аббревиатура GPS?", ["global positioning system", "позиционирование"]),
        800: ("Какой металл используют в ядерных реакторах как топливо?", ["уран"]),
        900: ("Что такое квантовая запутанность?", ["запутанность", "связь частиц"]),
        1000: ("Кто изобрёл первый практически применимый телефон?", ["белл", "александр грэм белл"]),
    },
    "География": {
        100: ("Какая река самая длинная в мире?", ["нил", "амазонка"]),
        200: ("Столица Австралии?", ["канберра"]),
        300: ("В какой стране находится пустыня Сахара?", ["северная африка", "африка"]),
        400: ("Самое глубокое озеро в мире?", ["байкал"]),
        500: ("Какой океан самый большой по площади?", ["тихий"]),
        600: ("Какая страна имеет самую длинную береговую линию?", ["канада"]),
        700: ("В каком городе находится Эйфелева башня?", ["париж"]),
        800: ("Какая гора самая высокая над уровнем моря?", ["эверест", "джомолунгма"]),
        900: ("Какой пролив разделяет Европу и Азию?", ["босфор"]),
        1000: ("В какой части света находится Бразилия?", ["южная америка"]),
    },
    "Литература": {
        100: ("Кто написал «Войну и мир»?", ["толстой", "лев толстой"]),
        200: ("Как зовут автора «Гамлета»?", ["шекспир", "уильям шекспир"]),
        300: ("Какой роман начинается фразой «Все счастливые семьи похожи друг на друга…»?", ["анна каренина"]),
        400: ("Кто написал «1984»?", ["оруэлл", "джордж оруэлл"]),
        500: ("Как называется цикл книг о Гарри Поттере?", ["гарри поттер", "роулинг"]),
        600: ("Кто автор «Преступления и наказания»?", ["достоевский", "федор достоевский"]),
        700: ("Какой поэт написал «Я помню чудное мгновенье»?", ["пушкин", "александр пушкин"]),
        800: ("Как звали главного героя «Над пропастью во ржи»?", ["холден колфилд", "колфилд"]),
        900: ("Кто такой Дон Кихот?", ["сервантес", "герой романа"]),
        1000: ("Какой русский поэт был современником Пушкина и известен «Демоном»?", ["лермонтов", "михаил лермонтов"]),
    },
    "Кино и мультфильмы": {
        100: ("Как зовут кота из Простоквашино?", ["матроскин"]),
        200: ("В каком фильме студент Шурик спасает Нину от похитителей?", ["кавказская пленница"]),
        300: ("Что спрятали в гипсе на руке Семёна Семёновича Горбункова?", ["драгоценности", "золото", "бриллианты"]),
        400: ("Кем работал Бунша в фильме «Иван Васильевич меняет профессию»?", ["управдом", "управдомом"]),
        500: ("Кто снял «Иронию судьбы» и «Служебный роман»?", ["рязанов", "эльдар рязанов"]),
    },
    "Угадай по эмодзи": {
        100: ("👧🏻🔴🧢🐺🧺🥧 — что это за сказка?", ["красная шапочка"]),
        200: ("🎃carriage🥿🕛 — что это за сказка?", ["золушка"]),
        300: ("🚢🧊🫶🌊 — какой это фильм?", ["титаник"]),
        400: ("🦁👑🌅🌾 — какой это мультфильм?", ["король лев"]),
        500: ("👓⚡🦉🪄 — кто это?", ["гарри поттер"]),
    },
    "Сказки и книги": {
        100: ("Кто написал «Сказку о рыбаке и рыбке»?", ["пушкин", "александр пушкин"]),
        200: ("Как зовут деревянного мальчика из «Золотого ключика»?", ["буратино"]),
        300: ("С какого раза старик поймал золотую рыбку?", ["с третьего", "третьего", "3", "3-го"]),
        400: ("Кто написал роман «Мастер и Маргарита»?", ["булгаков", "михаил булгаков"]),
        500: ("Как звали коня Дон Кихота?", ["росинант"]),
    },
    "На смекалку": {
        100: ("Что можно приготовить, но нельзя съесть?", ["уроки"]),
        200: ("Что становится мокрее, чем больше сушит?", ["полотенце"]),
        300: ("У отца Мэри пять дочерей: Чача, Чече, Чичи, Чочо. Как зовут пятую?", ["мери", "мэри"]),
        400: ("Под каким кустом сидит заяц во время дождя?", ["под мокрым", "мокрым"]),
        500: ("Электричка идёт на север, ветер дует на юг. Куда летит дым?", ["никуда", "нет дыма"]),
    },
    "Треш-контент": {
        100: ("Главный атрибут вписки в 4 утра?", ["тазик", "пакет", "респектик"]),
        200: ("Что обычно случается после фразы «я больше не пью»?", ["запой", "продолжение"]),
        300: ("Как называется состояние «помогите, я забыл пароль от жизни»?", ["похмелье", "отходняк"]),
        400: ("Самый честный ответ на вопрос «ты где?» в час ночи?", ["дома", "почти дома", "в пути"]),
        500: ("Что всегда пропадает первым на кухне к утру?", ["еда", "соль", "зажигалка"]),
    },
    "Интернет-мемы": {
        100: ("Какой кот стал эталоном осуждения?", ["осуждающий", "кот", "взгляд"]),
        200: ("Что отвечают на «ты в порядке?» в мемах?", ["да", "нормально", "жив"]),
        300: ("Главное правило любого чата перед падением сервера?", ["не трогай", "работает"]),
        400: ("Как называется чувство, когда отправил не туда?", ["кринж", "испанский стыд"]),
        500: ("Что обычно пишет админ в 3 ночи с фразой «ну всё»?", ["деплой", "рестарт", "бэкап"]),
    },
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
]

Q_TASKS = [
    "Выпить рюмку водки без запивона (или аналог) и снять кружок",
    "Сделать 3 больших глотка и снять кружок",
    "Съесть ложку горчицы и не запивать 30 секунд",
    "Спеть куплет любой песни в кружок",
    "10 приседаний и короткая песня в кружок",
    "Сказать в кружок «Я уебище, блять» 3 раза",
    "Станцевать 10 сек без музыки в кружок",
    "Изобразить курицу 5 сек в кружок",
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
    "beggar": "homeless,russia,metro,street",
    "roof": "russia,roof,night,panelka",
    "slippers": "russia,podezd,panelka,old",
    "chug": "alcohol,drunk,party,night",
    "onion": "russia,kitchen,old,panelka",
    "lemon": "russia,kitchen,panelka,dark",
    "excall": "russia,night,phone,dark",
    "beer": "beer,bottle,night,dark",
    "vodka": "vodka,bottle,dark,night",
    "dose": "syringe,dark,neon,night",
}

DARK = [
    "russia,panelka,dark", "russia,podezd,night", "russia,street,winter,dark",
    "russia,dvor,alcohol", "homeless,street,russia", "gopnik,russia,street",
]

DEFAULT_DB = {
    "players": {}, "quiz": {}, "chats": {}, "proofs": {}, "counters": {"proof": 0},
    "last_forecast": None, "last_task": None, "recent_media": {}, "recent_msgs": [],
    "last_mention": 0, "learned": [], "mimic": {}, "quick_tasks": {}, "quick_counts": {},
    "used_memes": [], "cops_events": {}, "last_cops_date": None, "beat_events": {},
    "shop_pics": {"beer": None, "vodka": None, "dose": None},
    "meme_pics": [],
    "custom_pics": {},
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


def _target_chat_id(fallback_cid):
    gid = _group_chat_int()
    return gid if gid is not None else fallback_cid


def today_msk():
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).date().isoformat()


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


def norm_ans(s):
    s = (s or "").lower().replace("ё", "е")
    s = re.sub(r"[«»\"'.,!?…:;()\-–—]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def ensure_p(p):
    p.setdefault("score", 0)
    p.setdefault("dubls", 0)
    p.setdefault("trophies", [])
    p.setdefault("statuses", [])
    p.setdefault("extra_quick", {"date": "", "count": 0})
    p.setdefault("tag", "")
    p.setdefault("pin", "")
    p.setdefault("game_date", "")
    p.setdefault("game_tries", 0)
    p.setdefault("game_blocked", False)
    p.setdefault("game_topics", [])
    p.setdefault("used_q", [])
    p.setdefault("steal_date", "")


def new_player(name, username):
    return {
        "name": name, "username": username, "score": 0, "dubls": 0,
        "quiz_done": False, "quiz_score": 0, "eliminated": False,
        "task": None, "tag": "", "trophies": [], "statuses": [],
        "extra_quick": {"date": "", "count": 0}, "pin": "",
        "game_date": "", "game_tries": 0, "game_blocked": False,
        "game_topics": [], "used_q": [], "steal_date": "",
    }


def _set_status_tag(p, prefix, value):
    st = p.setdefault("statuses", [])
    p["statuses"] = [x for x in st if not x.startswith(prefix)]
    p["statuses"].append(f"{prefix}{value}")
    p["statuses"] = p["statuses"][-12:]


def wallet_txt(p):
    ensure_p(p)
    trophies = ", ".join(
        SHOP_ITEMS[x][0] if x in SHOP_ITEMS else str(x)
        for x in p.get("trophies", [])
    ) or "пусто"
    statuses = ", ".join(p.get("statuses", [])) or "нет"
    pin_st = "установлен 🔒" if p.get("pin") else "не задан (/pin 1234)"
    return (
        f"👛 <b>Кошелёк — {html.escape(pname(p))}</b>\n"
        f"🏆 Баллы: <b>{p.get('score', 0)}</b> ({lvl(p)})\n"
        f"🪙 Дубли: <b>{p.get('dubls', 0)}</b>\n"
        f"🔐 PIN: {pin_st}\n"
        f"🍾 Трофеи: {html.escape(trophies)}\n"
        f"🏷 Статусы: {html.escape(statuses)}"
    )


def rating_txt(db):
    if not db["players"]:
        return "<b>ТрЕшХаУс</b>\nПока никого."
    ordp = sorted(
        db["players"].items(),
        key=lambda kv: (bool(kv[1].get("eliminated")), -float(kv[1].get("score", 0))),
    )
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
        types.InlineKeyboardButton("Своя игра", callback_data="m:game"),
        types.InlineKeyboardButton("Мем", callback_data="m:meme"),
        types.InlineKeyboardButton("Голосование на вылет", callback_data="m:vpanel"),
        types.InlineKeyboardButton("Старт недели (админ)", callback_data="m:lock"),
    )
    return kb


def shop_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🍺 Пиво — 150 дубл", callback_data="buy:beer"),
        types.InlineKeyboardButton("🍾 Водка — 300 дубл", callback_data="buy:vodka"),
        types.InlineKeyboardButton("💉 Доза — 500 дубл", callback_data="buy:dose"),
        types.InlineKeyboardButton("⚡ Доп. быстрое — 200 дубл", callback_data="buy:quick"),
        types.InlineKeyboardButton("🛡 Откуп от копов — 800 дубл", callback_data="buy:cops"),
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


def send_pic(cid, url, cap="", kb=None, seed="dark"):
    with LOCK:
        custom_fid = (load_db().get("custom_pics") or {}).get(str(seed))
    if custom_fid:
        try:
            return bot.send_photo(cid, custom_fid, caption=cap, reply_markup=kb, timeout=15)
        except Exception:
            pass
    try:
        return bot.send_photo(cid, url, caption=cap, reply_markup=kb, timeout=15)
    except Exception:
        try:
            return bot.send_photo(cid, fb_img(seed), caption=cap, reply_markup=kb, timeout=15)
        except Exception:
            return bot.send_message(cid, cap or "Картинка не загрузилась", reply_markup=kb)


def send_shop_pic(cid, item, cap="", kb=None):
    with LOCK:
        fid = (load_db().get("shop_pics") or {}).get(item)
    if fid:
        try:
            return bot.send_photo(cid, fid, caption=cap, reply_markup=kb, timeout=15)
        except Exception:
            pass
    return send_pic(cid, img_url(item), cap=cap, kb=kb, seed=item)


def assign_task(p, day=None):
    day = day or today_msk()
    txt, seed = random.choice(TASKS)
    im = img_url(seed)
    p["task"] = {"date": day, "text": txt, "img": im, "status": "pending", "proof_id": None}
    return txt, im


def dm_task(uid, txt, im):
    try:
        send_pic(
            int(uid), im,
            f"🎯 <b>Треш-задание на сегодня</b>\n\n{html.escape(txt)}\n\n📸 Пришли фото/видео-пруф в этот чат.",
            seed=uid,
        )
        return True
    except Exception as e:
        print("[DM]", uid, e)
        return False


def find_p(db, target):
    t = (target or "").strip().lstrip("@").lower()
    if not t:
        return None, None
    for uid, p in db["players"].items():
        if t in {
            str(uid).lower(),
            (p.get("username") or "").lower(),
            (p.get("name") or "").lower(),
            (p.get("tag") or "").lower(),
        }:
            return uid, p
    return None, None


def _load_font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arial.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _draw_outlined(draw, xy, text, font, fill="white", outline="black", w=3):
    x, y = xy
    for dx in range(-w, w + 1):
        for dy in range(-w, w + 1):
            if dx or dy:
                draw.text((x + dx, y + dy), text, font=font, fill=outline)
    draw.text((x, y), text, font=font, fill=fill)


def _wrap_lines(draw, text, font, max_w):
    words = text.split()
    if not words:
        return []
    lines, cur = [], words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines[:3]


def make_meme_bytes(img_bytes, top_text="", bot_text=""):
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    w, h = im.size
    draw = ImageDraw.Draw(im)
    font = _load_font(max(22, min(52, w // 14)))
    if top_text:
        y = 14
        for line in _wrap_lines(draw, top_text.upper(), font, w - 32):
            _draw_outlined(draw, (18, y), line, font)
            y += font.size + 6
    if bot_text:
        lines = _wrap_lines(draw, bot_text.upper(), font, w - 32)
        y = h - (font.size + 6) * len(lines) - 18
        for line in lines:
            _draw_outlined(draw, (18, y), line, font)
            y += font.size + 6
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=88)
    return out.getvalue()


def build_combined_meme(chat_id, custom_top="", custom_bot=""):
    with LOCK:
        db = load_db()
        meme_pics = list(db.get("meme_pics") or [])
        recent_media = list((db.get("recent_media") or {}).get(str(chat_id)) or [])
        recent_msgs = [
            x.get("text", "") for x in (db.get("recent_msgs") or [])
            if x.get("text") and not str(x.get("text")).startswith("/")
        ]
        used = set(db.get("used_memes") or [])
    pool = [("fid", fid) for fid in recent_media] + [("fid", fid) for fid in meme_pics]
    if os.path.isdir("memes"):
        for fn in os.listdir("memes"):
            if fn.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                pool.append(("file", os.path.join("memes", fn)))
    raw = None
    chosen_key = None
    random.shuffle(pool)
    for kind, src in pool:
        if src in used and len(pool) > 1:
            continue
        raw = _dl(src) if kind == "fid" else None
        if kind == "file" and not raw:
            try:
                with open(src, "rb") as f:
                    raw = f.read()
            except Exception:
                raw = None
        if raw:
            chosen_key = src
            break
    if not raw:
        try:
            raw = urllib.request.urlopen(img_url("meme"), timeout=10).read()
        except Exception:
            return None, None
    tpl_top, tpl_bot = random.choice(MEME_TEMPLATES_10Y)
    chat_quote = random.choice(recent_msgs)[:55] if recent_msgs else ""
    top_t = custom_top or (chat_quote if random.random() < 0.55 and chat_quote else tpl_top)
    bot_t = custom_bot or (tpl_bot if top_t == chat_quote else (chat_quote or tpl_bot))
    rendered = make_meme_bytes(raw, top_t, bot_t)
    if chosen_key:
        with LOCK:
            db = load_db()
            u = db.setdefault("used_memes", [])
            u.append(chosen_key)
            db["used_memes"] = u[-150:]
            save_db(db)
    return rendered, f"🎭 <b>{html.escape(top_t)}</b> / <b>{html.escape(bot_t)}</b>"


def ask_ai(prompt):
    q = (prompt or "").strip()
    if not q:
        return "Напиши вопрос после /ai."
    if GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
            payload = json.dumps({"contents": [{"parts": [{"text": q}]}]}).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = data["candidates"][0]["content"]["parts"]
            txt = "".join(p.get("text", "") for p in parts).strip()
            if txt:
                return txt[:3500]
        except Exception as e:
            print("[AI_GEMINI]", e)
    if OPENAI_API_KEY:
        try:
            url = "https://api.openai.com/v1/responses"
            payload = json.dumps({"model": "gpt-4o-mini", "input": q}).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {OPENAI_API_KEY}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = (data.get("output_text") or "").strip()
            if txt:
                return txt[:3500]
        except Exception as e:
            print("[AI_OPENAI]", e)
    return "Нейросеть не настроена (задай GEMINI_API_KEY или OPENAI_API_KEY в Environment на Render)."


def q_limit_day(db, uid):
    p = db.get("players", {}).get(str(uid)) or {}
    eq = p.get("extra_quick") or {}
    extra = int(eq.get("count", 0)) if eq.get("date") == today_msk() else 0
    return Q_MAX_DAY + extra


def q_count(db, uid):
    r = db.get("quick_counts", {}).get(str(uid))
    return int(r.get("count", 0)) if r and r.get("date") == today_msk() else 0


def q_inc(db, uid):
    t = today_msk()
    r = db.setdefault("quick_counts", {}).get(str(uid))
    if not r or r.get("date") != t:
        r = {"date": t, "count": 0}
        db["quick_counts"][str(uid)] = r
    r["count"] = int(r.get("count", 0)) + 1


def q_active(db, tuid):
    for qt in db.get("quick_tasks", {}).values():
        if str(qt.get("target_uid")) == str(tuid) and qt.get("status") in ("pending", "accepted", "voting"):
            return qt
    return None


def buy_shop_item(buyer_uid, item, chat_id):
    notify = None
    with LOCK:
        db = load_db()
        p = db["players"].get(str(buyer_uid))
        if not p:
            return False, "Сначала впиши имя через /start."
        ensure_p(p)
        dubls = int(p.get("dubls", 0))
        if item in SHOP_ITEMS:
            title, cost = SHOP_ITEMS[item]
            if dubls < cost:
                return False, f"Не хватает дублей: нужно {cost}, у тебя {dubls}."
            p["dubls"] = dubls - cost
            p["trophies"].append(item)
            save_db(db)
            notify = ("pic", item, f"{title} куплено за <b>{cost}</b> дублей! Игрок: <b>{html.escape(mention(p))}</b>")
            res = (True, f"Куплено: {title}.")
        elif item == "quick":
            cost = 200
            if dubls < cost:
                return False, f"Не хватает дублей: нужно {cost}, у тебя {dubls}."
            day = today_msk()
            eq = p["extra_quick"]
            if eq.get("date") != day:
                eq["date"], eq["count"] = day, 0
            eq["count"] = int(eq.get("count", 0)) + 1
            p["dubls"] = dubls - cost
            save_db(db)
            notify = ("msg", f"⚡ <b>{html.escape(mention(p))}</b> купил доп. быстрое задание за <b>{cost}</b> дублей!")
            res = (True, "Куплено доп. быстрое задание.")
        elif item == "cops":
            cost = 800
            if dubls < cost:
                return False, f"Не хватает дублей: нужно {cost}, у тебя {dubls}."
            p["dubls"] = dubls - cost
            p["statuses"].append("Откуп от копов")
            save_db(db)
            notify = ("msg", f"🛡 <b>{html.escape(mention(p))}</b> купил откуп от копов за <b>{cost}</b> дублей!")
            res = (True, "Куплен откуп от копов.")
        else:
            return False, "Неизвестный товар."
    target_cid = _target_chat_id(chat_id)

    def _send_notify():
        try:
            if notify[0] == "pic":
                send_shop_pic(target_cid, notify[1], cap=notify[2])
            else:
                bot.send_message(target_cid, notify[1])
        except Exception as e:
            print("[SHOP_SEND]", e)

    threading.Thread(target=_send_notify, daemon=True).start()
    return res


def offer_quick(cid, tuid, tp, init_uid):
    with LOCK:
        db = load_db()
        if tp.get("eliminated"):
            return "Игрок выгнан."
        if q_active(db, tuid):
            return "Уже есть активное быстрое задание."
        lim = q_limit_day(db, tuid)
        if q_count(db, tuid) >= lim:
            return f"Уже {lim} быстрых заданий сегодня."
        tid = f"q{int(time.time())}{random.randint(100, 999)}"
        task = random.choice(Q_TASKS)
        db.setdefault("quick_tasks", {})[tid] = {
            "id": tid, "chat_id": cid, "target_uid": str(tuid),
            "target_mention": mention(tp), "initiator_uid": str(init_uid),
            "status": "pending", "task": task, "created_at": int(time.time()),
            "accepted_at": 0, "deadline": 0, "vote_ends_at": 0,
            "video_file_id": None, "votes": {}, "yes": 0, "no": 0,
        }
        save_db(db)
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Готов взять", callback_data=f"qk:accept:{tid}"),
        types.InlineKeyboardButton("❌ Отказаться", callback_data=f"qk:decline:{tid}"),
    )
    bot.send_message(
        cid,
        f"🎯 <b>{html.escape(mention(tp))}</b>, предлагают <b>быстрое задание</b>!\n"
        f"Кружок в чат за <b>5 минут</b>. Лимит: <b>{lim}</b>.\n"
        f"Выполнил — +2 балла и +25 дублей, провалил — -2 балла.",
        reply_markup=kb,
    )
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
            text = (
                f"⏰ Время вышло! Голосуем, выполнил ли <b>{html.escape(qt['target_mention'])}</b>:\n"
                f"🎯 {html.escape(qt['task'])}\n\nКружок: <b>{vst}</b>.\nГолосуйте ✅/❌. {Q_VOTE_SEC // 60} минут."
            )
            acts.append((qt["chat_id"], text, kb))
        elif st == "voting" and now >= qt.get("vote_ends_at", 0):
            passed = qt.get("yes", 0) > qt.get("no", 0) and qt.get("yes", 0) >= 1
            qt["status"] = "done" if passed else "failed"
            p = db["players"].get(str(qt["target_uid"]))
            if p:
                ensure_p(p)
                p["score"] = int(p.get("score", 0)) + (2 if passed else -2)
                if passed:
                    p["dubls"] = int(p.get("dubls", 0)) + 25
            res = (
                f"🗳 Голосование по быстрому заданию завершено!\n{html.escape(qt['target_mention'])} — "
                f"{'✅ выполнил' if passed else '❌ не выполнил'}.\n👍 {qt.get('yes',0)} 👎 {qt.get('no',0)}\n"
                f"Итог: {'+2 балла, +25 дубл' if passed else '-2 балла'}."
            )
            acts.append((qt["chat_id"], res, None))
    return acts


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
            p["score"] = int(p.get("score", 0)) + 2
            p["dubls"] = int(p.get("dubls", 0)) + 50
    return (
        f"Подсчёт <b>{html.escape(pname(p))}</b>: 👍{pr['yes']} 👎{pr['no']} (нужно {PROOF_MIN}). "
        + ("✅ +2 очка, +50 дубл." if ok else "❌ 0 очков.")
    )


def fortune_text():
    f_morn = ["Утром встанешь не с той ноги", "Проснёшься с мыслью «нахуя»", "Утром кончатся сиги"]
    f_evt = ["споткнёшься об бордюр", "найдёшь 100 дублей под лавкой", "застрянешь в лифте"]
    f_end = ["вечером будешь бухать на лавке", "к ночи накроет философией"]
    return f"🔮 {random.choice(f_morn)}, {random.choice(f_evt)}, {random.choice(f_end)}."


def bg_loop():
    gid = _group_chat_int()
    while True:
        try:
            now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
            day = now.date().isoformat()
            to_send, pres, fc, el, qacts = [], [], None, [], []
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
                    if pr.get("status") == "voting" and (
                        time.time() >= pr.get("ends_at", 0) or (now.hour >= TASK_H and pr.get("date") != day)
                    ):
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
                save_db(db)
            for cid, t in pres:
                try:
                    bot.send_message(int(cid), t)
                except Exception as e:
                    print("[PR]", e)
            if fc and gid:
                try:
                    bot.send_message(gid, fc)
                except Exception as e:
                    print("[FC]", e)
            for cid, vic, nm in el:
                try:
                    send_pic(cid, img_url("elim"), f"☠️ <b>Выбывание</b>\n<b>{html.escape(nm)}</b> покидает игру.", seed="elim")
                except Exception as e:
                    print("[EL]", e)
            for uid, txt, im in to_send:
                dm_task(uid, txt, im)
            if to_send and gid:
                try:
                    bot.send_message(gid, "уебки, вечернее задание ждёт вас в личке, блять")
                except Exception as e:
                    print("[TG]", e)
            for cid, txt, kb in qacts:
                try:
                    bot.send_message(int(cid), txt, reply_markup=kb)
                except Exception as e:
                    print("[QA]", e)
        except Exception as e:
            print("[BG]", e)
        time.sleep(60)


def _is_valid_db(data):
    return isinstance(data, dict) and isinstance(data.get("players"), dict)


def _restore_bytes(message, raw):
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except Exception:
        return bot.reply_to(message, "Некорректный JSON.")
    if not _is_valid_db(parsed):
        return bot.reply_to(message, "Нет поля <code>players</code>.")
    for k, v in DEFAULT_DB.items():
        parsed.setdefault(k, json.loads(json.dumps(v)))
    with LOCK:
        save_db(parsed)
    bot.reply_to(message, f"✅ База восстановлена. Игроков: <b>{len(parsed['players'])}</b>.")


@bot.message_handler(commands=["backup"])
def cmd_backup(message):
    if not is_adm(message.from_user.id):
        return bot.reply_to(message, "Только для админов.")
    with LOCK:
        db = load_db()
        save_db(db)
    if not os.path.exists(DB_FILE):
        return bot.reply_to(message, "Файл базы ещё не создан.")
    with open(DB_FILE, "rb") as f:
        bot.send_document(message.chat.id, f, visible_file_name=DB_FILE, caption="Бэкап базы ТрЕшХаУса.")


@bot.message_handler(commands=["restore"])
def cmd_restore(message):
    if not is_adm(message.from_user.id):
        return bot.reply_to(message, "Только для админов.")
    doc = message.document or (message.reply_to_message.document if message.reply_to_message else None)
    if not doc:
        return bot.reply_to(message, "Ответь <code>/restore</code> на файл <code>db.json</code> или скинь его в ЛС боту.")
    raw = _dl(doc.file_id)
    if not raw:
        return bot.reply_to(message, "Не удалось скачать файл.")
    _restore_bytes(message, raw)


@bot.message_handler(content_types=["document"])
def on_document(m):
    if m.chat.type == "private" and is_adm(m.from_user.id):
        name = (m.document.file_name or "").lower()
        if name.endswith(".json") or "db" in name:
            raw = _dl(m.document.file_id)
            if raw:
                return _restore_bytes(m, raw)


def _handle_setshop(m):
    if not is_adm(m.from_user.id):
        return bot.reply_to(m, "Только для админов.")
    parts = (m.caption or m.text or "").split()
    item = parts[1].lower() if len(parts) > 1 else ""
    if item not in SHOP_ITEMS:
        return bot.reply_to(m, "Формат: фото с подписью <code>/setshop beer</code>, <code>vodka</code> или <code>dose</code>.")
    photo = m.photo[-1] if m.photo else (
        m.reply_to_message.photo[-1] if m.reply_to_message and m.reply_to_message.photo else None
    )
    if not photo:
        return bot.reply_to(m, "Прикрепи фото или ответь на фото.")
    with LOCK:
        db = load_db()
        db.setdefault("shop_pics", {})[item] = photo.file_id
        save_db(db)
    bot.reply_to(m, f"✅ Картинка для <b>{SHOP_ITEMS[item][0]}</b> сохранена.")


@bot.message_handler(commands=["setshop"])
def cmd_setshop_reply(m):
    _handle_setshop(m)


@bot.message_handler(commands=["setpic"])
def cmd_setpic(m):
    if not is_adm(m.from_user.id):
        return bot.reply_to(m, "Только для админов.")
    parts = (m.caption or m.text or "").split(maxsplit=1)
    key = parts[1].strip().lower() if len(parts) > 1 else ""
    if not key:
        return bot.reply_to(m, "Формат: <code>/setpic start</code> / <code>rating</code> / <code>elim</code> / <code>beat</code> / <code>steal</code>.")
    photo = m.photo[-1] if m.photo else (
        m.reply_to_message.photo[-1] if m.reply_to_message and m.reply_to_message.photo else None
    )
    if not photo:
        return bot.reply_to(m, "Прикрепи фото или ответь на фото.")
    with LOCK:
        db = load_db()
        db.setdefault("custom_pics", {})[key] = photo.file_id
        save_db(db)
    bot.reply_to(m, f"✅ Картинка для ключа <b>{html.escape(key)}</b> сохранена.")


@bot.message_handler(commands=["setmeme"])
def cmd_setmeme(m):
    if not is_adm(m.from_user.id):
        return bot.reply_to(m, "Только для админов.")
    photo = m.photo[-1] if m.photo else (
        m.reply_to_message.photo[-1] if m.reply_to_message and m.reply_to_message.photo else None
    )
    if not photo:
        return bot.reply_to(m, "Прикрепи фото или ответь на фото с <code>/setmeme</code>.")
    with LOCK:
        db = load_db()
        pics = db.setdefault("meme_pics", [])
        if photo.file_id not in pics:
            pics.append(photo.file_id)
        save_db(db)
    bot.reply_to(m, f"🖼 Шаблон мема добавлен. Всего: <b>{len(pics)}</b>.")


@bot.message_handler(commands=["meme", "мем"])
def cmd_meme(m):
    raw_args = (m.text or "").split(maxsplit=1)
    arg_str = raw_args[1].strip() if len(raw_args) > 1 else ""
    top_t, bot_t = ("", "")
    if "|" in arg_str:
        top_t, bot_t = [x.strip() for x in arg_str.split("|", 1)]
    elif arg_str:
        bot_t = arg_str
    rendered, cap = build_combined_meme(m.chat.id, top_t, bot_t)
    if not rendered:
        return bot.reply_to(m, "Не удалось собрать мем. Залей шаблон через <code>/setmeme</code>.")
    bot.send_photo(m.chat.id, rendered, caption=cap)


@bot.message_handler(commands=["mimic", "мимик"])
def cmd_mimic(m):
    parts = (m.text or "").split(maxsplit=1)
    with LOCK:
        db = load_db()
        tu, tp = (None, None)
        if m.reply_to_message and m.reply_to_message.from_user:
            tu = str(m.reply_to_message.from_user.id)
            tp = db["players"].get(tu)
        elif len(parts) > 1:
            tu, tp = find_p(db, parts[1].strip())
        msgs = db.get("recent_msgs") or []
        pool = [x.get("text", "") for x in msgs if tu and str(x.get("uid")) == tu and not str(x.get("text", "")).startswith("/")]
        if not pool:
            pool = [x.get("text", "") for x in msgs if not str(x.get("text", "")).startswith("/")]
        if not pool:
            return bot.reply_to(m, "Мало сообщений в чате для пародии.")
        sample = random.choice(pool).strip()
        words = sample.split()
        if len(words) > 3:
            random.shuffle(words)
            parody = " ".join(words[: max(3, min(10, len(words)))])
        else:
            parody = f"{sample}... ну ты понял"
        mimic_map = db.setdefault("mimic", {})
        key = tu or "chat"
        mimic_map.setdefault(key, []).append(parody)
        mimic_map[key] = mimic_map[key][-20:]
        save_db(db)
    who = html.escape(mention(tp)) if tp else "чата"
    bot.reply_to(m, f"🪞 <b>Мимик ({who}):</b>\n<i>{html.escape(parody)}</i>")


@bot.message_handler(commands=["ai", "нейро"])
def cmd_ai(m):
    parts = (m.text or "").split(maxsplit=1)
    prompt = parts[1].strip() if len(parts) > 1 else ""
    reply = ask_ai(prompt)
    bot.reply_to(m, html.escape(reply))


@bot.message_handler(commands=["shop", "магазин"])
def cmd_shop(m):
    bot.reply_to(m, "🛒 <b>Магазин</b> (всё за <b>дубли</b>):", reply_markup=shop_kb())


@bot.message_handler(commands=["wallet", "кошелек", "кошелёк"])
def cmd_wallet(message):
    uid = str(message.from_user.id)
    with LOCK:
        db = load_db()
        p = db["players"].setdefault(
            uid, new_player(message.from_user.first_name or "Игрок", message.from_user.username or "")
        )
        ensure_p(p)
        save_db(db)
        txt = wallet_txt(p)
    bot.reply_to(message, txt)


@bot.message_handler(commands=["dubls", "дубли"])
def cmd_dubls(m):
    uid = str(m.from_user.id)
    with LOCK:
        db = load_db()
        p = db["players"].setdefault(
            uid, new_player(m.from_user.first_name or "Игрок", m.from_user.username or "")
        )
        ensure_p(p)
        save_db(db)
        d = int(p.get("dubls", 0))
    bot.reply_to(m, f"🪙 У тебя <b>{d}</b> дублей.")


@bot.message_handler(commands=["give_dubls"])
def cmd_give_dubls(m):
    if not is_adm(m.from_user.id):
        return bot.reply_to(m, "Только для админов.")
    parts = (m.text or "").split()
    if len(parts) < 3:
        return bot.reply_to(m, "Формат: <code>/give_dubls @user 200</code>")
    try:
        amount = int(parts[2])
    except ValueError:
        return bot.reply_to(m, "Сумма должна быть целым числом.")
    with LOCK:
        db = load_db()
        _, tp = find_p(db, parts[1])
        if not tp:
            return bot.reply_to(m, "Игрок не найден.")
        ensure_p(tp)
        tp["dubls"] = max(0, int(tp.get("dubls", 0)) + amount)
        save_db(db)
    bot.reply_to(m, f"🪙 {html.escape(mention(tp))}: баланс дублей теперь <b>{tp['dubls']}</b>.")


@bot.message_handler(commands=["pin"])
def cmd_pin(m):
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2 or not re.fullmatch(r"\d{4}", parts[1].strip()):
        return bot.reply_to(m, "Формат: <code>/pin 1234</code> (4 цифры).")
    uid = str(m.from_user.id)
    with LOCK:
        db = load_db()
        p = db["players"].setdefault(
            uid, new_player(m.from_user.first_name or "Игрок", m.from_user.username or "")
        )
        ensure_p(p)
        p["pin"] = parts[1].strip()
        save_db(db)
    bot.reply_to(m, "🔒 PIN установлен!")


@bot.message_handler(commands=["steal", "украсть"])
def cmd_steal(m):
    uid = str(m.from_user.id)
    parts = (m.text or "").split(maxsplit=1)
    with LOCK:
        db = load_db()
        me = db["players"].get(uid)
        if not me:
            return bot.reply_to(m, "Сначала /start.")
        ensure_p(me)
        if me.get("steal_date") == today_msk():
            return bot.reply_to(m, "Сегодня ты уже воровал.")
        if m.reply_to_message and m.reply_to_message.from_user:
            tu = str(m.reply_to_message.from_user.id)
            tp = db["players"].get(tu)
        elif len(parts) > 1:
            tu, tp = find_p(db, parts[1])
        else:
            return bot.reply_to(m, "Формат: <code>украсть @user</code> или ответом.")
        if not tp or tu == uid:
            return bot.reply_to(m, "Цель не найдена.")
        ensure_p(tp)
        if int(tp.get("dubls", 0)) < 100:
            return bot.reply_to(m, "У цели меньше 100 дублей.")
        if not tp.get("pin"):
            me["dubls"] = int(me.get("dubls", 0)) + 100
            tp["dubls"] = max(0, int(tp.get("dubls", 0)) - 100)
            me["steal_date"] = today_msk()
            _set_status_tag(me, "Обокрал: ", f"{pname(tp)} (100 дубл)")
            _set_status_tag(tp, "Обокраден: ", f"{pname(me)} (100 дубл)")
            save_db(db)
            return send_pic(
                m.chat.id, img_url("steal"),
                f"🥷 <b>{html.escape(mention(me))}</b> стащил <b>100 дублей</b> у <b>{html.escape(mention(tp))}</b>!",
                seed="steal",
            )
        STEAL_ATTEMPTS[(uid, tu)] = 3
        me["steal_date"] = today_msk()
        save_db(db)
    msg = bot.reply_to(m, f"🔐 У <b>{html.escape(mention(tp))}</b> стоит PIN! 3 попытки, введи 4 цифры:")
    bot.register_next_step_handler(msg, _check_steal_pin, uid, tu)


def _check_steal_pin(m, uid, tu):
    if str(m.from_user.id) != uid:
        return
    guess = (m.text or "").strip()
    key = (uid, tu)
    left = STEAL_ATTEMPTS.get(key, 0)
    if left <= 0:
        return
    with LOCK:
        db = load_db()
        me = db["players"].get(uid)
        tp = db["players"].get(tu)
        if not me or not tp:
            return
        if guess == tp.get("pin"):
            STEAL_ATTEMPTS.pop(key, None)
            me["dubls"] = int(me.get("dubls", 0)) + 100
            tp["dubls"] = max(0, int(tp.get("dubls", 0)) - 100)
            _set_status_tag(me, "Обокрал: ", f"{pname(tp)} (100 дубл)")
            _set_status_tag(tp, "Обокраден: ", f"{pname(me)} (100 дубл)")
            save_db(db)
            return bot.reply_to(
                m,
                f"💥 Взломал! <b>{html.escape(mention(me))}</b> унёс <b>100 дублей</b> у <b>{html.escape(mention(tp))}</b>.",
            )
        left -= 1
        STEAL_ATTEMPTS[key] = left
        if left <= 0:
            STEAL_ATTEMPTS.pop(key, None)
            return bot.reply_to(m, "❌ Все 3 попытки сгорели.")
    msg = bot.reply_to(m, f"❌ Неверно! Осталось попыток: <b>{left}</b>.")
    bot.register_next_step_handler(msg, _check_steal_pin, uid, tu)


@bot.message_handler(commands=["beat", "избить"])
def cmd_beat(m):
    uid = str(m.from_user.id)
    parts = (m.text or "").split(maxsplit=1)
    with LOCK:
        db = load_db()
        me = db["players"].setdefault(
            uid, new_player(m.from_user.first_name or "Игрок", m.from_user.username or "")
        )
        ensure_p(me)
        if m.reply_to_message and m.reply_to_message.from_user:
            tu = str(m.reply_to_message.from_user.id)
            tp = db["players"].get(tu)
        elif len(parts) > 1:
            tu, tp = find_p(db, parts[1].strip())
        else:
            save_db(db)
            return bot.reply_to(m, "Формат: <code>избить @user</code> или ответом.")
        if not tp or tu == uid:
            save_db(db)
            return bot.reply_to(m, "Цель не найдена.")
        ensure_p(tp)
        eid = f"b{int(time.time())}{random.randint(100, 999)}"
        db.setdefault("beat_events", {})[eid] = {
            "attacker": uid, "victim": tu, "chat_id": m.chat.id, "done": False
        }
        save_db(db)
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("👊 В ответ (20 дубл)", callback_data=f"bt:rev:{eid}"),
        types.InlineKeyboardButton("🏃 Бежать (10 дубл)", callback_data=f"bt:run:{eid}"),
    )
    send_pic(
        m.chat.id, img_url("beat"),
        f"🥊 Вас отпиздили! <b>{html.escape(mention(me))}</b> налетел на <b>{html.escape(mention(tp))}</b>.\n"
        f"<b>{html.escape(mention(tp))}</b>, выбирай: дать пизды в ответ за <b>20 дублей</b> или бежать за <b>10 дублей</b>.",
        kb=kb, seed="beat",
    )


@bot.message_handler(commands=["cops", "мусора"])
def cmd_cops(m):
    parts = (m.text or "").split(maxsplit=1)
    with LOCK:
        db = load_db()
        if m.reply_to_message and m.reply_to_message.from_user:
            tp = db["players"].get(str(m.reply_to_message.from_user.id))
        elif len(parts) > 1:
            _, tp = find_p(db, parts[1].strip())
        else:
            return bot.reply_to(m, "Формат: <code>вызвать мусоров @user</code>")
        if not tp:
            return bot.reply_to(m, "Участник не найден.")
        ensure_p(tp)
        nm = html.escape(mention(tp))
        if "Откуп от копов" in tp["statuses"]:
            tp["statuses"].remove("Откуп от копов")
            save_db(db)
            return bot.send_message(m.chat.id, f"🚔 Копы отпустили <b>{nm}</b> по откупу!")
        if int(tp.get("dubls", 0)) >= 800:
            tp["dubls"] = int(tp.get("dubls", 0)) - 800
            save_db(db)
            return bot.send_message(m.chat.id, f"🚔 <b>{nm}</b> откупился за <b>800 дублей</b>!")
        tp["score"] = int(tp.get("score", 0)) - 2
        if "🐓 унижен мусорами, петух" not in tp["trophies"]:
            tp["trophies"].append("🐓 унижен мусорами, петух")
        save_db(db)
        send_pic(
            m.chat.id, img_url("cops"),
            f"🚔 <b>{nm}</b> не откупился: <b>-2 балла</b> и трофей <b>«🐓 унижен мусорами, петух»</b>.",
            seed="cops",
        )


def _player_topics(db, uid, p):
    day = today_msk()
    ensure_p(p)
    if p.get("game_date") != day or len(p.get("game_topics") or []) != 5:
        all_t = list(JEOPARDY_POOL.keys())
        rng = random.Random(f"{day}:{uid}")
        topics = rng.sample(all_t, k=min(5, len(all_t)))
        p["game_date"] = day
        p["game_tries"] = 0
        p["game_blocked"] = False
        p["game_topics"] = topics
        save_db(db)
    return list(p["game_topics"])


@bot.message_handler(commands=["game", "играть"])
def cmd_game(m):
    uid = str(m.from_user.id)
    with LOCK:
        db = load_db()
        p = db["players"].setdefault(
            uid, new_player(m.from_user.first_name or "Игрок", m.from_user.username or "")
        )
        ensure_p(p)
        topics = _player_topics(db, uid, p)
        tries = int(p.get("game_tries", 0))
        save_db(db)
        if tries >= 3:
            return bot.reply_to(m, "⛔ Все 3 попытки в «Своей игре» на сегодня потрачены.")
    kb = types.InlineKeyboardMarkup(row_width=1)
    for idx, topic in enumerate(topics):
        kb.add(types.InlineKeyboardButton(f"🎯 {topic}", callback_data=f"jg:t:{uid}:{idx}"))
    bot.reply_to(m, f"🎮 <b>Своя игра</b> (попыток осталось: <b>{3 - tries}</b>)\nТвои 5 тем на сегодня:", reply_markup=kb)


def _grade_jeopardy(m, uid, topic, val):
    ans_user = norm_ans(m.text)
    _, variants = JEOPARDY_POOL[topic][val]
    ok = any(norm_ans(v) and (norm_ans(v) == ans_user or norm_ans(v) in ans_user) for v in variants)
    with LOCK:
        db = load_db()
        p = db["players"].get(uid)
        if not p:
            return
        ensure_p(p)
        p["game_tries"] = int(p.get("game_tries", 0)) + 1
        p["game_blocked"] = False
        used = p.setdefault("used_q", [])
        key = f"{topic}:{val}"
        if key not in used:
            used.append(key)
        left = max(0, 3 - int(p["game_tries"]))
        if ok:
            p["dubls"] = int(p.get("dubls", 0)) + val
            save_db(db)
            return bot.reply_to(m, f"✅ Верно! <b>+{val} дублей</b>. Осталось попыток: <b>{left}</b>.")
        save_db(db)
        bot.reply_to(
            m,
            f"❌ Неверно! Вариант ответа: <b>{html.escape(variants[0])}</b>. Осталось попыток: <b>{left}</b>.",
        )


@bot.message_handler(commands=["start", "menu"])
def cmd_start(m):
    send_pic(
        m.chat.id, img_url("start"),
        "<b>ТрЕшХаУс</b>\nКоманды: /shop, /meme, /mimic, /ai, /wallet, /dubls, /game, /pin, /steal, /beat, /cops, /rating, /backup, /restore.",
        menu_kb(), seed="start",
    )


@bot.message_handler(commands=["rating", "top", "рейтинг"])
def cmd_rating(m):
    with LOCK:
        txt = rating_txt(load_db())
    send_pic(m.chat.id, img_url("rating"), txt[:900], seed="rating")


def quiz_q(cid, uid, i):
    q, pts = QUIZ[i]
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Да", callback_data=f"q:{uid}:{i}:1"),
        types.InlineKeyboardButton("❌ Нет", callback_data=f"q:{uid}:{i}:0"),
    )
    bot.send_message(cid, f"<b>Вопрос {i+1}/{len(QUIZ)}</b>\n{q}\n💰 За «Да»: {pts}", reply_markup=kb)


@bot.message_handler(content_types=["photo", "video", "video_note"])
def on_media(m):
    cap_low = (m.caption or "").strip().lower()
    if cap_low.startswith("/setshop"):
        return _handle_setshop(m)
    if cap_low.startswith("/setmeme"):
        return cmd_setmeme(m)
    if cap_low.startswith("/setpic"):
        return cmd_setpic(m)
    uid = str(m.from_user.id)
    if m.video_note:
        with LOCK:
            db = load_db()
            qt = q_active(db, uid)
            if qt and qt.get("status") == "accepted" and str(qt.get("target_uid")) == uid:
                qt["video_file_id"] = m.video_note.file_id
                save_db(db)
                bot.reply_to(m, "🎬 Кружок принят к быстрому заданию!")
                return
    if m.chat.type in ("group", "supergroup") and m.photo:
        with LOCK:
            db = load_db()
            lst = db["recent_media"].setdefault(str(m.chat.id), [])
            lst.append(m.photo[-1].file_id)
            db["recent_media"][str(m.chat.id)] = lst[-80:]
            save_db(db)
        return
    with LOCK:
        db = load_db()
        p = db["players"].get(uid)
        if not p or not p.get("task") or p["task"].get("status") != "pending":
            return
        fid = (
            m.photo[-1].file_id if m.photo
            else (m.video.file_id if m.video else (m.video_note.file_id if m.video_note else None))
        )
        if not fid:
            return
        db["counters"]["proof"] = int(db["counters"].get("proof", 0)) + 1
        pid = f"p{db['counters']['proof']}"
        target = _group_chat_int() or m.chat.id
        db["proofs"][pid] = {
            "uid": uid, "text": p["task"]["text"], "date": p["task"]["date"],
            "status": "voting", "yes": 0, "no": 0, "voters": {},
            "group_chat_id": str(target), "ends_at": int(time.time()) + PROOF_VOTE,
        }
        p["task"]["status"], p["task"]["proof_id"] = "voting", pid
        mn, tt = mention(p), p["task"]["text"]
        save_db(db)
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("👍 Выполнено", callback_data=f"pv:1:{pid}"),
        types.InlineKeyboardButton("👎 Не верю", callback_data=f"pv:0:{pid}"),
    )
    cap = f"📣 <b>{html.escape(mn)}</b> сдаёт задание:\n🎯 {html.escape(tt)}"
    if m.photo:
        bot.send_photo(int(target), fid, caption=cap, reply_markup=kb)
    elif m.video:
        bot.send_video(int(target), fid, caption=cap, reply_markup=kb)
    else:
        bot.send_video_note(int(target), fid)
        bot.send_message(int(target), cap, reply_markup=kb)
    bot.reply_to(m, "✅ Пруф отправлен на голосование.")


@bot.message_handler(content_types=["text"])
def on_text(m):
    if not m.text or (m.from_user and m.from_user.is_bot):
        return
    uid, text = str(m.from_user.id), m.text
    if uid in PENDING:
        return
    active_q = ACTIVE_JEOPARDY.get(uid)
    if active_q and not text.startswith("/"):
        topic, val, cid = active_q
        if m.chat.id == cid:
            ACTIVE_JEOPARDY.pop(uid, None)
            _grade_jeopardy(m, uid, topic, val)
            return
    with R_LOCK:
        RECENT.append((uid, text[:200]))
    with LOCK:
        db = load_db()
        msgs = db.setdefault("recent_msgs", [])
        msgs.append({"uid": uid, "text": text[:200], "ts": int(time.time())})
        db["recent_msgs"] = msgs[-150:]
        save_db(db)
    low = text.lower().strip()
    if low in ("бэкап", "бекап"):
        return cmd_backup(m)
    if low == "рестор":
        return cmd_restore(m)
    if low in ("магазин", "шоп"):
        return cmd_shop(m)
    if low in ("мем", "мемы"):
        return cmd_meme(m)
    if low.startswith("мимик"):
        m.text = "/mimic " + text[len("мимик"):].strip()
        return cmd_mimic(m)
    if low.startswith("нейро "):
        m.text = "/ai " + text[6:].strip()
        return cmd_ai(m)
    if low in ("кошелек", "кошелёк", "баланс"):
        return cmd_wallet(m)
    if low in ("дубли", "дублей"):
        return cmd_dubls(m)
    if low in ("играть", "своя игра"):
        return cmd_game(m)
    if low.startswith("избить"):
        m.text = "/beat " + text[len("избить"):].strip()
        return cmd_beat(m)
    if low.startswith("вызвать мусоров"):
        m.text = "/cops " + text[len("вызвать мусоров"):].strip()
        return cmd_cops(m)
    if low.startswith("украсть"):
        m.text = "/steal " + text[len("украсть"):].strip()
        return cmd_steal(m)
    if low in ("рейтинг", "топ", "rating"):
        return cmd_rating(m)
    if re.search(r"\bбыстрое\s+задание\b", text, re.IGNORECASE):
        with LOCK:
            db = load_db()
            if m.reply_to_message and m.reply_to_message.from_user:
                tu = str(m.reply_to_message.from_user.id)
                tp = db["players"].get(tu)
            else:
                mm = re.search(r"быстрое\s+задание\s+(\S+)", text, re.IGNORECASE)
                tu, tp = find_p(db, mm.group(1)) if mm else (None, None)
        if not tp:
            return bot.reply_to(m, "Не нашёл участника (или ответь на его сообщение).")
        err = offer_quick(m.chat.id, tu, tp, uid)
        if err:
            bot.reply_to(m, err)


@bot.callback_query_handler(func=lambda c: True)
def on_cb(c):
    d, uid = c.data or "", str(c.from_user.id)
    if d == "m:name":
        bot.answer_callback_query(c.id)
        PENDING.add(uid)
        msg = bot.send_message(c.message.chat.id, "Напиши своё имя:")
        return bot.register_next_step_handler(msg, _save_name, uid)
    if d == "m:wallet":
        bot.answer_callback_query(c.id)
        with LOCK:
            p = load_db()["players"].get(uid)
        return bot.send_message(c.message.chat.id, wallet_txt(p) if p else "Сначала /start.")
    if d == "m:shop":
        bot.answer_callback_query(c.id)
        return bot.send_message(c.message.chat.id, "🛒 <b>Магазин</b> (всё за <b>дубли</b>):", reply_markup=shop_kb())
    if d == "m:meme":
        bot.answer_callback_query(c.id, "Собираю мем...")
        c.message.text = "/meme"
        return cmd_meme(c.message)
    if d == "m:game":
        bot.answer_callback_query(c.id)
        c.message.from_user = c.from_user
        return cmd_game(c.message)
    if d == "m:rating":
        bot.answer_callback_query(c.id)
        return cmd_rating(c.message)
    if d == "m:mytask":
        bot.answer_callback_query(c.id)
        with LOCK:
            p = load_db()["players"].get(uid)
        tk = (p or {}).get("task")
        return bot.send_message(c.message.chat.id, tk["text"] if tk else "Задания нет.")
    if d == "m:submit":
        bot.answer_callback_query(c.id)
        return bot.send_message(c.message.chat.id, "Пришли фото или видео-пруф.")
    if d == "m:vpanel":
        with LOCK:
            db = load_db()
            ch = db["chats"].get(str(c.message.chat.id)) or {}
            v = ch.get("vote") or {}
            active = bool(v.get("active"))
            ballots = len(v.get("ballots") or {})
        bot.answer_callback_query(c.id)
        status = f"активно, голосов: <b>{ballots}</b>" if active else "сейчас не запущено"
        return bot.send_message(
            c.message.chat.id,
            f"🗳 <b>Голосование на вылет</b>: {status}.\nЗапуск — кнопка «Старт недели (админ)».",
        )
    if d == "m:quiz":
        with LOCK:
            db = load_db()
            if uid not in db["players"]:
                return bot.answer_callback_query(c.id, "Сначала впиши имя", show_alert=True)
            db["quiz"][uid] = {"i": 0, "s": 0}
            save_db(db)
        bot.answer_callback_query(c.id)
        return quiz_q(c.message.chat.id, uid, 0)
    if d.startswith("q:"):
        _, tu, i_s, ch_s = d.split(":")
        if uid != tu:
            return bot.answer_callback_query(c.id, "Чужой тест", show_alert=True)
        i, ch = int(i_s), int(ch_s)
        with LOCK:
            db = load_db()
            pr = db["quiz"].get(uid)
            if not pr or pr["i"] != i:
                return bot.answer_callback_query(c.id, "Закрыт")
            if ch:
                pr["s"] += QUIZ[i][1]
            pr["i"] += 1
            if pr["i"] < len(QUIZ):
                save_db(db)
                bot.answer_callback_query(c.id)
                return quiz_q(c.message.chat.id, uid, pr["i"])
            tot = pr["s"]
            db["quiz"].pop(uid, None)
            p = db["players"][uid]
            p["quiz_done"], p["quiz_score"] = True, tot
            p["score"] = int(p.get("score", 0)) + tot
            p["dubls"] = int(p.get("dubls", 0)) + 100
            save_db(db)
            title, desc = next(((n, ds) for t, n, ds in TITLES if tot <= t), (TITLES[-1][1], TITLES[-1][2]))
        bot.answer_callback_query(c.id)
        return send_pic(
            c.message.chat.id,
            img_url(f"q{tot}"),
            f"🏁 <b>Тест пройден!</b>\n{tot} балл (макс {QMAX}), +100 дубл\nТитул: <b>{title}</b>\n{desc}",
            menu_kb(), seed=f"q{tot}",
        )
    if d.startswith("buy:"):
        item = d.split(":", 1)[1]
        bot.answer_callback_query(c.id, "Обрабатываю...")
        ok, msg = buy_shop_item(uid, item, c.message.chat.id)
        try:
            bot.send_message(c.message.chat.id, msg if ok else f"⚠️ {msg}")
        except Exception as e:
            print("[BUY_CB]", e)
        return
    if d.startswith("bt:"):
        _, act, eid = d.split(":")
        with LOCK:
            db = load_db()
            ev = (db.get("beat_events") or {}).get(eid)
            if not ev or ev.get("done"):
                return bot.answer_callback_query(c.id, "Уже решено", show_alert=True)
            if uid != str(ev["victim"]):
                return bot.answer_callback_query(c.id, "Не твоя драка", show_alert=True)
            att = db["players"].get(str(ev["attacker"]))
            vic = db["players"].get(str(ev["victim"]))
            if not att or not vic:
                return bot.answer_callback_query(c.id, "Игрок не найден", show_alert=True)
            ensure_p(att)
            ensure_p(vic)
            cost = 20 if act == "rev" else 10
            if int(vic.get("dubls", 0)) >= cost:
                vic["dubls"] = int(vic.get("dubls", 0)) - cost
                att["dubls"] = int(att.get("dubls", 0)) + cost
                ev["done"] = True
                if act == "rev":
                    _set_status_tag(vic, "Дал пизды в ответ: ", pname(att))
                    _set_status_tag(att, "Получил ответку: ", pname(vic))
                    msg = f"👊 <b>{html.escape(mention(vic))}</b> дал пизды в ответ за <b>{cost} дублей</b> (ушли <b>{html.escape(mention(att))}</b>)!"
                else:
                    _set_status_tag(vic, "Сбежал от: ", pname(att))
                    msg = f"🏃 <b>{html.escape(mention(vic))}</b> сбежал за <b>{cost} дублей</b> (ушли <b>{html.escape(mention(att))}</b>)!"
                save_db(db)
                bot.answer_callback_query(c.id, "Готово!")
                return bot.send_message(c.message.chat.id, msg)
            taken = int(vic.get("dubls", 0))
            vic["dubls"] = 0
            att["dubls"] = int(att.get("dubls", 0)) + taken
            vic["score"] = int(vic.get("score", 0)) - 2
            _set_status_tag(vic, "Избит: ", f"{pname(att)} (-{taken} дубл)")
            _set_status_tag(att, "Избил: ", f"{pname(vic)} (+{taken} дубл)")
            ev["done"] = True
            save_db(db)
        bot.answer_callback_query(c.id, "Не хватило дублей!")
        return bot.send_message(
            c.message.chat.id,
            f"💀 У <b>{html.escape(mention(vic))}</b> не хватило дублей! Избит: <b>-2 рейтинга</b>, забрано <b>{taken} дублей</b> в пользу <b>{html.escape(mention(att))}</b>.",
        )
    if d.startswith("jg:t:"):
        _, _, tu, tidx = d.split(":")
        if uid != tu:
            return bot.answer_callback_query(c.id, "Не твоя игра", show_alert=True)
        with LOCK:
            db = load_db()
            p = db["players"].get(uid)
            topics = _player_topics(db, uid, p) if p else list(JEOPARDY_POOL.keys())[:5]
            used = set((p or {}).get("used_q") or [])
        topic = topics[int(tidx)]
        kb = types.InlineKeyboardMarkup(row_width=3)
        for val in sorted(JEOPARDY_POOL[topic].keys()):
            mark = "✓ " if f"{topic}:{val}" in used else ""
            kb.add(types.InlineKeyboardButton(f"{mark}{val} дубл", callback_data=f"jg:q:{uid}:{tidx}:{val}"))
        bot.answer_callback_query(c.id)
        return bot.send_message(c.message.chat.id, f"Тема: <b>{html.escape(topic)}</b>", reply_markup=kb)
    if d.startswith("jg:q:"):
        _, _, tu, tidx, val_s = d.split(":")
        if uid != tu:
            return bot.answer_callback_query(c.id, "Не твоя игра", show_alert=True)
        with LOCK:
            db = load_db()
            p = db["players"].get(uid)
            topics = _player_topics(db, uid, p) if p else list(JEOPARDY_POOL.keys())[:5]
        topic = topics[int(tidx)]
        val = int(val_s)
        q_text, _ = JEOPARDY_POOL[topic][val]
        ACTIVE_JEOPARDY[uid] = (topic, val, c.message.chat.id)
        bot.answer_callback_query(c.id)
        return bot.send_message(
            c.message.chat.id,
            f"🎮 <b>{html.escape(mention(p))}</b> — <b>{html.escape(topic)} ({val} дубл)</b>\n\n{html.escape(q_text)}\n<i>Отвечай следующим сообщением, чужие сообщения в чате не помешают.</i>",
        )
    if d.startswith("pv:"):
        _, vs, pid = d.split(":")
        vote = int(vs)
        with LOCK:
            db = load_db()
            pr = db["proofs"].get(pid)
            if not pr or pr["status"] != "voting" or pr["uid"] == uid or uid in pr["voters"]:
                return bot.answer_callback_query(c.id, "Нельзя", show_alert=True)
            pr["voters"][uid] = vote
            pr["yes" if vote else "no"] += 1
            save_db(db)
        return bot.answer_callback_query(c.id, "Голос учтён.")
    if d.startswith("qk:accept:"):
        tid = d.split(":", 2)[2]
        with LOCK:
            db = load_db()
            qt = db.get("quick_tasks", {}).get(tid)
            if not qt or qt.get("status") != "pending" or str(qt.get("target_uid")) != uid:
                return bot.answer_callback_query(c.id, "Неактивно", show_alert=True)
            now = int(time.time())
            qt.update({"status": "accepted", "accepted_at": now, "deadline": now + Q_TASK_SEC})
            q_inc(db, uid)
            task, mn = qt["task"], qt["target_mention"]
            save_db(db)
        bot.answer_callback_query(c.id, "Принято!")
        return bot.send_message(c.message.chat.id, f"✅ <b>{html.escape(mn)}</b> принял задание: {html.escape(task)}")
    if d.startswith("qk:decline:"):
        tid = d.split(":", 2)[2]
        with LOCK:
            db = load_db()
            qt = db.get("quick_tasks", {}).get(tid)
            if qt and qt.get("status") == "pending" and str(qt.get("target_uid")) == uid:
                qt["status"] = "declined"
                save_db(db)
        return bot.answer_callback_query(c.id, "Отказ.")
    if d.startswith("qv:"):
        _, vs, tid = d.split(":")
        vote = int(vs)
        with LOCK:
            db = load_db()
            qt = db.get("quick_tasks", {}).get(tid)
            if not qt or qt.get("status") != "voting" or str(qt.get("target_uid")) == uid or uid in qt.setdefault("votes", {}):
                return bot.answer_callback_query(c.id, "Нельзя", show_alert=True)
            qt["votes"][uid] = vote
            qt["yes" if vote else "no"] = qt.get("yes" if vote else "no", 0) + 1
            save_db(db)
        return bot.answer_callback_query(c.id, "Голос учтён.")
    if d == "m:lock" and is_adm(uid):
        with LOCK:
            db = load_db()
            al = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
            if len(al) < 2:
                return bot.answer_callback_query(c.id, "Мало игроков", show_alert=True)
            db["chats"][str(c.message.chat.id)] = {
                "vote": {"active": True, "ends_at": int(time.time()) + WEEK, "ballots": {}}
            }
            save_db(db)
        kb = types.InlineKeyboardMarkup(row_width=1)
        for u, p in al:
            kb.add(types.InlineKeyboardButton(f"Голос за: {pname(p)}", callback_data=f"cast:{c.message.chat.id}:{u}"))
        bot.answer_callback_query(c.id)
        return bot.send_message(c.message.chat.id, "Голосование на вылет открыто!", reply_markup=kb)
    if d.startswith("cast:"):
        _, c_id, tu = d.split(":")
        with LOCK:
            db = load_db()
            v = (db["chats"].get(c_id) or {}).get("vote")
            if not v or not v.get("active"):
                return bot.answer_callback_query(c.id, "Закрыто", show_alert=True)
            v["ballots"][uid] = tu
            save_db(db)
        return bot.answer_callback_query(c.id, "Голос принят.")
    bot.answer_callback_query(c.id, "Готово")


def _save_name(m, uid):
    try:
        if str(m.from_user.id) != uid:
            return
        name = (m.text or "").strip()[:40]
        if not name or name.startswith("/"):
            return bot.reply_to(m, "Имя пустое.")
        with LOCK:
            db = load_db()
            p = db["players"].setdefault(uid, new_player(name, m.from_user.username or ""))
            p["name"], p["username"] = name, m.from_user.username or ""
            ensure_p(p)
            txt, im = assign_task(p)
            save_db(db)
        bot.reply_to(m, f"Записал как <b>{html.escape(name)}</b>.", reply_markup=menu_kb())
        dm_task(uid, txt, im)
    finally:
        PENDING.discard(uid)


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
            BOT_ID, BOT_USER = me.id, (me.username or "").lower()
        except Exception as e:
            print("[INFO]", e)


def run_poll():
    try:
        bot.remove_webhook()
    except Exception as e:
        print("[WEBHOOK_DEL]", e)
    while True:
        try:
            print("[POLL_START]", flush=True)
            bot.infinity_polling(
                skip_pending=True,
                timeout=15,
                long_polling_timeout=20,
                logger_level=None,
            )
        except Exception as e:
            print("[POLL_ERR]", repr(e), flush=True)
            time.sleep(5)


if __name__ == "__main__":
    health()
    ensure_bot()
    threading.Thread(target=bg_loop, daemon=True).start()
    run_poll()
