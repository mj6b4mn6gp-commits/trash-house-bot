import datetime
import html
import io
import json
import os
import random
import re
import threading
import time
import urllib.parse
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
    "brutalism,building,russia", "russia,rain,street,night", "russia,railway,night",
]
MEME_TAGS = [
    "meme,funny,cat", "meme,funny,dog", "meme,russia,gopnik", "meme,funny,face",
    "meme,reaction,cat", "meme,reaction,dog", "meme,funny,people", "meme,dark,humor",
    "meme,russia,panelka", "meme,internet,funny", "meme,funny,anime", "meme,funny,car",
    "meme,funny,drunk", "meme,funny,sleep", "meme,funny,work", "meme,funny,student",
    "meme,funny,angry", "meme,funny,sad", "meme,funny,shock", "meme,funny,laugh",
]
TRASH = [
    "сука", "блять", "пиздец", "уебище", "гандон", "мразота", "давалка", "шалава",
    "грязнулька", "шлюха", "пидор", "ебень", "марамойка", "швабра", "пидорок",
    "униженный петух", "долбоёб", "мудак", "гнида подъездная", "чмошник",
    "позор нации", "кусок дерьма", "ебанат", "пиздабол", "сучара", "обиженка с раёна",
    "чучело гороховое", "залупа конская", "ебанько", "помойный крыс", "хуета на палке",
]
ADVICE = [
    "не усложняй: чем проще относишься, тем меньше роешь себе яму.",
    "главное — не молчать до последнего, если уже подрывает.",
    "сначала разберись, чего хочешь сам, потом слушай чужих.",
    "не лезь на рожон сгоряча, утром покажется проще.",
    "лучше маленький шаг, чем полдня думать о большом.",
    "не позволяй тратить своё время безнаказанно.",
    "если разводят — посылай к чёрту без объяснений.",
    "не спасай всех, разберись со своим багажом.",
    "ты слишком много думаешь, что скажут другие. Им всё равно.",
    "лучше один раз прямо, чем десять раз намёками.",
]
PHILO_K = [
    "Камю говорил, что жизнь абсурдна, и был прав, блять. Мы катим камень в гору, а он обратно, мразота.",
    "Сизиф каждый день одно и то же, сука, но смысл в самом качении, блять.",
    "Камю: представляй Сизифа счастливым. Попробуй, сука, когда всё по пизде, мразота.",
    "Абсурд — осознаёшь бессмысленность и всё равно встаёшь утром. Это бунт, блять.",
    "Человек обречён быть свободным, сука. Свобода — приговор, мразота.",
    "Мир молчит, а ты орёшь в пустоту — вот это человек, блять.",
    "Бунтующий человек не отрицает абсурд, он с ним живёт. Ты бунтуешь каждый день, сука.",
]
PHILO_N = [
    "Кто сражается с монстрами, сам становится монстром, блять. Не лезь, сука.",
    "Бог умер, сказал Ницше. Теперь ты сам отвечаешь за ценности, мразота.",
    "Сверхчеловек — не супермен, блять, а тот, кто сам создаёт смыслы, сука.",
    "Смотришь в бездну — бездна смотрит в тебя. Вижу такую же бездну, мразота.",
    "Не будь последним человеком, который только жрёт, спит и жалуется, блять.",
    "Что не убивает — делает сильнее, сука. Не убило — окреп, мразота.",
    "У кого есть зачем жить, вынесет почти любое как. Найди «зачем», блять.",
    "Воля к власти — власть над собой, над ленью и страхом, сука.",
]
PHILO_D = [
    "Все там будем, блять, но это не повод лежать на диване. Пока жив — живи, мразота.",
    "Смерть не отменяет жизнь, сука, она её заостряет, блять.",
    "Memento mori, сука, не ради страха, а чтобы не просирать время.",
    "Мы гости в этом мире, блять, никто живым не выходил. Не заигрывайся, мразота.",
    "Бренность не про то, что всё кончится, а про то, что сейчас уникально, сука.",
]
PHILO_M = [
    "Смысл жизни? Его нет в готовом виде, блять. Ты сам его создаёшь или нет, мразота.",
    "Смысл — не то, что находят, а то, что делают каждый день, сука.",
    "Ждёшь, что смысл свалится с неба? Не дождёшься, блять. Создавай ценности, сука.",
    "Зачем жить? Хрен знает, блять, но пока дышишь — можно искать, мразота.",
]
PHILO_A = [
    "Абсурд — когда ищешь смысл там, где его нет, блять, и это не повод сдаваться, сука.",
    "Абсурд не конец, а начало. Осознал — и живи дальше, блять.",
    "Мир нелеп, люди нелепы, ты нелеп, сука, и в этом красота, если умеешь видеть.",
]
PHILO_E = [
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
HUMAN = {
    "thanks": [
        "пожалуйста, блять", "да не за что, сука", "обращайся, мразота",
        "не за что, гандон", "пожалуйста, уебище", "да ладно, хули там",
        "не благодари, сука", "пожалуйста, блядина", "да чего там, мразота",
        "обращайся, пидор", "не за что, чмо", "пожалуйста, ебанько",
    ],
    "greeting": [
        "привет, блять", "здарова, сука", "о, явился, мразота",
        "привет, уебище", "здорово, гандон", "хай, пидор", "ку, чмо",
        "приветствую, ебанько", "здарова, хули", "о, припёрся, сука",
    ],
    "how_are": [
        "нормально, блять, а у тебя?", "как в падике, сука, а ты как?",
        "живой, мразота, а ты?", "по-разному, уебище, а у тебя?",
        "держусь, гандон, а ты?", "хуёво, но не сдаюсь, пидор, а ты?",
        "как обычно, сука, всё по пизде, а у тебя?",
    ],
    "bye": [
        "пока, блять", "давай, сука", "до связи, мразота", "иди, уебище",
        "вали, гандон", "пока, пидор", "до встречи, чмо", "не пропадай, ебанько",
    ],
    "compliment": [
        "да я знаю, блять", "спасибо, сука", "ладно, уговорил, мразота",
        "я и так охуенен, уебище", "да, я лучший, гандон", "не подлизывайся, пидор",
        "приятно, сука", "иди ты, блять, но приятно",
    ],
    "insult": [
        "сам такой, блять", "да пошёл ты, сука", "слышь, мразота, потише",
        "ты чё, уебище, порвался?", "иди нахуй, гандон", "сам ты пидор, блять",
        "да я тебя в падике закопаю, сука", "чмо, не быкуй",
    ],
    "question": [
        "хрен знает, блять", "а хуй его знает, сука", "да по-разному, мразота",
        "ты сам-то как думаешь, уебище?", "не ебу, гандон", "сложно сказать, пидор",
        "а тебе зачем, сука?", "ну ты и спросил, блять",
    ],
}
H_IN = ["Слышь,", "Ну,", "Бля,", "Короче,", "Эй,", "Смотри,", ""]
H_OUT = ["и не спорь.", "факт.", "точка.", "такие дела.", "вот так.", "запомни.", ""]

# Конкретное абсурдное гадание (150 000+ комбинаций)
F_MORN = [
    "Утром встанешь не с той ноги, выйдешь в падик",
    "Проснёшься с мыслью «нахуя», пойдёшь умываться",
    "Утром автобус уедет прямо перед носом, пойдёшь пешком",
    "С утра сосед сверху включит перфоратор, выйдешь на балкон",
    "Утром кончится кофе/сиги, придётся тащиться в магаз",
    "Проспишь будильник, натянешь первые штаны и выскочишь",
    "Кошелёк окажется пустым, но ты всё равно пойдёшь гулять",
    "На остановке странный тип спросит закурить",
    "Телефон покажет 3% зарядки, а зарядки нет",
    "Выйдешь в тапках и только на улице поймёшь",
]
F_EVENT = [
    "споткнёшься об бордюр и чуть не наебнёшься",
    "найдёшь 100 рублей под лавкой, но они липкие",
    "обоссышься от смеха/страха на остановке",
    "встретишь бывшую/бывшего с новым и сделаешь вид, что не заметил",
    "застрянешь в лифте с алкашом, который начнёт философствовать",
    "тебя обосрёт голубь прямо на голову",
    "купишь шаурму, а она вчерашняя и с сюрпризом",
    "потеряешь ключи и полезешь через балкон/подъезд",
    "наступишь в лужу по щиколотку в новых кроссах",
    "встретишь друга, который предложит «по чуть-чуть», и всё пойдёт по пизде",
    "сосед попросит помочь, и ты вляпаешься по полной",
    "на кассе не хватит 10 рублей, оставишь что-то из корзины",
    "увидишь «сдам хату» и тебя переклинит",
    "ППС остановит просто спросить документы, а ты обосрёшься",
    "найдёшь заначку в куртке и потратишь на хуйню",
    "упадёшь на скользком полу в магазине, все будут ржать",
    "перепутаешь автобус и уедешь не в тот район",
    "позвонит старый знакомый с тупой просьбой в долг",
    "в туалете кончится бумага в самый неподходящий момент",
    "какой-то мудак в очереди выбесит, но ты сдержишься (или нет)",
]
F_MID = [
    "потом зайдёшь в пятёрочку",
    "после этого зайдёшь в магаз за бухлом/пельменями",
    "потом встретишь кота, который посмотрит как на уебище",
    "дальше пойдёшь на работу/учёбу и там начнётся цирк",
    "потом тебя потянет на приключения",
    "после заляжешь на диван на пару часов",
    "потом наткнёшься на пост в телеге и зависнешь на час",
    "дальше кто-то из чата опять напишет хуйню",
    "потом захочешь есть, а готовить влом",
    "решишь «а похуй» и пойдёшь гулять",
]
F_END = [
    "вечером будешь бухать на лавке и вспоминать молодость",
    "к ночи накроет философией, будешь смотреть в потолок",
    "вечером обосрёшься от смеха с пацанами в чате",
    "к ночи уснёшь в одежде, не досмотрев сериал",
    "вечером залипнешь в телефоне до трёх ночи",
    "в итоге день закончится словом «пиздец» и всё будет норм",
    "вечером найдёшь ещё 50 рублей и обрадуешься как дурак",
    "к ночи придут мысли «зачем я это делаю», но ты вырубишься",
    "вечером кто-то позовёт на движ, и ты поедешь",
    "день закончится тем, что будешь валяться и ржать с себя",
]
F_TAIL = [
    "Вот такой расклад, блять.", "Камю бы оценил, сука.",
    "Ницше бы сказал «воля к жизни», мразота.", "В общем, готовься.",
    "Так что не ной, блять.", "Судьба, сука, штука такая.",
    "Главное — не обосраться окончательно.", "Запомни этот прогноз, мразота.",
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
    if "камю" in l: pool = PHILO_K
    elif "ницше" in l or "сверхчеловек" in l: pool = PHILO_N
    elif any(w in l for w in ("смерть", "умереть", "бренность", "вечность", "тлен", "memento")): pool = PHILO_D
    elif any(w in l for w in ("абсурд", "пустота", "бессмыслен", "суета")): pool = PHILO_A
    elif any(w in l for w in ("смысл", "зачем")): pool = PHILO_M + PHILO_K[:3]
    else: pool = PHILO_K[:3] + PHILO_N[:3] + PHILO_D[:2]
    a = pick_u(pool)
    if name and random.random() < 0.4: a = f"{name}, {a}"
    if random.random() < 0.3: a += " " + pick_u(PHILO_E)
    return a

def fortune_text():
    parts = [
        random.choice(F_MORN),
        random.choice(F_EVENT),
        random.choice(F_MID),
        random.choice(F_END),
        random.choice(F_TAIL),
    ]
    s = f"🔮 {parts[0]}, {parts[1]}. {parts[2]}, {parts[3]}. {parts[4]}"
    if random.random() < 0.5:
        s += f" ({random.choice(TRASH)})"
    return s

def human(cat, name=""):
    base = pick_u(HUMAN.get(cat, []))
    if not base: return None
    r = base
    if name and random.random() < 0.5: r = f"{name}, {r}"
    if random.random() < 0.4: r = f"{pick_u(H_IN)} {r}".strip()
    if random.random() < 0.4: r = f"{r} {pick_u(H_OUT)}".strip()
    if random.random() < 0.5: r = f"{r}, {random.choice(TRASH)}"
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
    m = random.choice(pool[-100:])
    q = m["text"].strip().replace("\n", " ")[:160]
    mn = m.get("mention") or "бродяга"
    tpl = [
        f"Слышь, {mn}, ты же писал: «{q}» — это пиздец, блять.",
        f"А помнишь, {mn}, «{q}»? До сих пор ору, сука.",
        f"Цитата дня от {mn}: «{q}». Ну ты и выдал, мразота.",
        f"{mn} когда-то сказал: «{q}». С тех пор всё пошло по пизде.",
        f"«{q}» — сказал {mn}. Аж передёрнуло, блять.",
        f"Эй, {mn}, «{q}» — это твой пик, сука?",
        f"Нашёл в архивах: {mn} ляпнул «{q}». Стыдно, блять.",
        f"Ты, {mn}, в тот день выдал: «{q}». Я запомнил, сука.",
    ]
    return html.escape(pick_u(tpl))[:3900]

def tresh(rep, name="", db=None, chat_id=None):
    raw = (rep or "").strip()
    low = raw.lower()
    q = raw[low.find("трешняк") + 7:].strip(" ,.!?-—:;") if "трешняк" in low else raw
    ql = q.lower()
    if any(k in ql for k in PHILO_KEYS): return philo(ql, name)
    if db is not None and random.random() < 0.4:
        sq = sglypa_q(db, chat_id)
        if sq: return sq
    suf = f", {name}" if name else ""
    c = []
    if any(w in ql for w in ("привет", "здарова", "хай", "ку", "доброе утро")):
        c += [f"О, привет{suf}. Чё как сам?", f"Здарова{suf}. Явился — уже хорошо.", f"Привет{suf}. Располагайся, почти не кусаются."]
    elif any(w in ql for w in ("как дела", "как ты", "че как", "чё как", "как жизнь")):
        c += [f"Да нормально{suf}, слежу за вами. А у тебя как?", f"Как обычно: то норм, то всех послать хочется. Ты сам как?"]
    elif any(w in ql for w in ("деньги", "бабки", "зарплата", "долг", "кредит", "крипта", "ставки")):
        c += [f"С бабками как всегда{suf}: пришли и ушли, не строй иллюзий.", f"Не лезь в сомнительные схемы{suf}, потом жалеть будешь."]
    elif any(w in ql for w in ("работа", "учеба", "учёба", "сессия", "начальник", "экзамен")):
        c += [f"Главное не тащить всё на себе{suf}, остальное подождёт.", f"Включи режим «слышу, но не вникаю»{suf}, нервы целее."]
    elif any(w in ql for w in ("любовь", "отношения", "бывшая", "бывший", "свидание")):
        c += [f"Не играй в молчанку{suf}, говори прямо.", f"Если человек охладел — не унижайся{suf}."]
    elif any(w in ql for w in ("что делать", "как быть", "помоги", "подскажи", "совет")):
        c += [f"Совет такой{suf}: {pick_u(ADVICE)}."]
    else:
        words = [w for w in re.findall(r"[а-яёa-z0-9]{3,}", ql) if w not in ("трешняк", "это", "как", "что", "мне", "тебя")]
        t = max(words, key=len) if words else ""
        if t: c += [f"Про «{t}» скажу так{suf}: не драматизируй, разбери по шагам.", f"«{t}» — тема занятная{suf}, но ты сам чего хочешь?"]
        c += [f"Интересно завернул{suf}, но не гоняй мысли по кругу.", f"Понял{suf}, не всё так однозначно.", f"Бывает{suf}, главное не загоняйся."]
    c = list(dict.fromkeys([x.strip() for x in c if x.strip()]))
    a = pick_u(c)
    if random.random() < 0.5: a += " " + random.choice(TRASH) + "."
    return a

WHO_TPL = [
    "{n} — {w}, без вариантов!", "Да {n}, {w}, кто же ещё.", "По моим данным, {n} — {w}.",
    "Тут даже думать не надо: {n}, {w}.", "{n}, {w}, и не спорьте.",
    "Явно {n} — {w}.", "Ну конечно {n}, {w}!", "Суд присяжных: {n}, {w}.",
]

def who(rep, db, asker):
    ps = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
    if not ps: return "Тут никого нет, блять!"
    cd = [(u, p) for u, p in ps if u != str(asker)] or ps
    _, p = random.choice(cd)
    return pick_u([t.format(n=mention(p), w=random.choice(TRASH)) for t in WHO_TPL])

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
        nw = "".join(ch)
        if random.random() < 0.2: nw = nw.upper()
        out.append(nw)
    s = " ".join(out)[:270]
    return f"{random.choice(['слышь, ', 'бля, ', ''])}«{s}»{random.choice([' — понял, да?', ', ' + random.choice(TRASH) + '.'])}"

DEFAULT_DB = {
    "players": {}, "quiz": {}, "chats": {}, "proofs": {}, "counters": {"proof": 0},
    "last_forecast": None, "last_task": None, "recent_media": {}, "recent_msgs": [],
    "last_mention": 0, "learned": [], "mimic": {}, "quick_tasks": {}, "quick_counts": {},
    "used_memes": [],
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
        types.InlineKeyboardButton("Все задания", callback_data="m:alltasks"),
        types.InlineKeyboardButton("Сдать пруф", callback_data="m:submit"),
        types.InlineKeyboardButton("Голосование на вылет", callback_data="m:vpanel"),
        types.InlineKeyboardButton("Старт недели (админ)", callback_data="m:lock"),
        types.InlineKeyboardButton("Выдать задания (админ)", callback_data="m:givepanel"),
        types.InlineKeyboardButton("Быстрое задание (админ)", callback_data="m:quickpanel"),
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

def quiz_q(cid, uid, i):
    q, pts = QUIZ[i]
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton("✅ Да", callback_data=f"q:{uid}:{i}:1"),
           types.InlineKeyboardButton("❌ Нет", callback_data=f"q:{uid}:{i}:0"))
    bot.send_message(cid, f"<b>Вопрос {i+1}/{len(QUIZ)}</b>\n{q}\n💰 За «Да»: {pts}", reply_markup=kb)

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
    except Exception as e:
        print("[DM]", uid, e); return False

def find_p(db, target):
    t = (target or "").strip().lstrip("@").lower()
    if not t: return None, None
    for uid, p in db["players"].items():
        if t in {str(uid).lower(), (p.get("username") or "").lower(), (p.get("name") or "").lower(), (p.get("tag") or "").lower()}:
            return uid, p
    return None, None

def find_hist(db, cid, target):
    t = (target or "").strip().lower().lstrip("@")
    for m in reversed(db.get("recent_msgs", [])):
        if str(m.get("chat_id")) != str(cid): continue
        mn = (m.get("mention") or "").lower()
        if mn == t or mn.lstrip("@") == t or mn == "@" + t:
            if m.get("uid"): return m["uid"], {"name": m.get("mention") or "бродяга", "username": t}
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
        if q_count(db, tuid) >= Q_MAX_DAY: return "Уже 3 быстрых задания сегодня."
        tid = f"q{int(time.time())}{random.randint(100,999)}"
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
    kb.add(types.InlineKeyboardButton("✅ Готов взять", callback_data=f"qk:accept:{tid}"),
           types.InlineKeyboardButton("❌ Отказаться", callback_data=f"qk:decline:{tid}"))
    text = (
        f"🎯 <b>{html.escape(mention(tp))}</b>, тебе предлагают <b>быстрое задание</b>!\n\n"
        f"Условия:\n• Снять <b>кружок (видео-сообщение)</b> в чат за <b>5 минут</b> после принятия.\n"
        f"• Принял и выполнил — <b>+2 балла</b>.\n• Принял и не выполнил — <b>-2 балла</b>.\n"
        f"• Максимум <b>3 быстрых задания в день</b>.\n• Через 5 минут — голосование участников ✅/❌.\n\n"
        f"<b>Ты точно готов взять задание?</b>"
    )
    bot.send_message(cid, text, reply_markup=kb)
    return None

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
            text = (f"⏰ Время вышло! Голосуем, выполнил ли <b>{html.escape(qt['target_mention'])}</b>:\n"
                    f"🎯 {html.escape(qt['task'])}\n\nКружок: <b>{vst}</b>.\nГолосуйте ✅/❌. {Q_VOTE_SEC // 60} минут.")
            acts.append((qt["chat_id"], text, kb))
        elif st == "voting" and now >= qt.get("vote_ends_at", 0):
            passed = qt.get("yes", 0) > qt.get("no", 0) and qt.get("yes", 0) >= 1
            qt["status"] = "done" if passed else "failed"
            p = db["players"].get(str(qt["target_uid"]))
            if p: p["score"] = p.get("score", 0) + (2 if passed else -2)
            res = (f"🗳 Голосование по быстрому заданию завершено!\n{html.escape(qt['target_mention'])} — "
                   f"{'✅ выполнил' if passed else '❌ не выполнил'}.\n👍 {qt.get('yes',0)} 👎 {qt.get('no',0)}\n"
                   f"Итог: {'+2 балла' if passed else '-2 балла'}.")
            acts.append((qt["chat_id"], res, None))
    return acts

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
    nm = pname(p)
    return (f"Подсчёт <b>{html.escape(nm)}</b>: 👍{pr['yes']} 👎{pr['no']} (нужно {PROOF_MIN}). "
            + ("✅ +2 очка, блять." if ok else "❌ 0 очков, бывает."))

def bg_loop():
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
                            for t in v["ballots"].values(): cnt[t] = cnt.get(t, 0) + 1
                            vic = max(cnt, key=cnt.get)
                            if vic in db["players"] and not db["players"][vic].get("eliminated"):
                                db["players"][vic]["eliminated"] = True
                                el.append((cid, vic, pname(db["players"][vic])))
                for pid, pr in list(db["proofs"].items()):
                    if pr.get("status") == "voting":
                        if time.time() >= pr.get("ends_at", 0) or (now.hour >= TASK_H and pr.get("date") != day):
                            t = fin_proof(db, pid, True)
                            if t: pres.append((pr["group_chat_id"], t))
                if GROUP_ID and now.hour == MORNING_H and db.get("last_forecast") != day:
                    ps = [p for p in db["players"].values() if not p.get("eliminated")] or list(db["players"].values())
                    if ps:
                        lines = ["☀️ <b>Доброе утро, падлы!</b>", ""]
                        for p in ps[:20]:
                            lines.append(f"• {html.escape(mention(p))} — {pick_u([fortune_text().replace('🔮 ', '')])}")
                        lines += ["", f"Кто проебётся — тот {random.choice(TRASH)}!"]
                        fc = "\n".join(lines)
                        db["last_forecast"] = day
                if now.hour >= TASK_H:
                    for uid, p in db["players"].items():
                        if p.get("eliminated"): continue
                        if (p.get("task") or {}).get("date") == day: continue
                        txt, im = assign_task(p, day)
                        to_send.append((uid, txt, im))
                qacts = process_quick(db, int(time.time()))
                save_db(db)
            for cid, t in pres:
                try: bot.send_message(int(cid), t)
                except Exception as e: print("[PR]", e)
            if fc and GROUP_ID:
                try: bot.send_message(int(GROUP_ID), fc)
                except Exception as e: print("[FC]", e)
            for cid, vic, nm in el:
                try: send_pic(cid, img_url("elim"), f"☠️ <b>Выбывание</b>\n<b>{html.escape(nm)}</b> покидает игру. Абсурд торжествует, блять.")
                except Exception as e: print("[EL]", e)
            for uid, txt, im in to_send:
                dm_task(uid, txt, im)
            if to_send and GROUP_ID:
                try: bot.send_message(int(GROUP_ID), "уебки, вечернее задание ждёт вас в личке, блять")
                except Exception as e: print("[TG]", e)
            for cid, txt, kb in qacts:
                try:
                    if kb: bot.send_message(int(cid), txt, reply_markup=kb)
                    else: bot.send_message(int(cid), txt)
                except Exception as e: print("[QA]", e)
        except Exception as e: print("[BG]", e)
        time.sleep(60)

def trash_loop():
    time.sleep(random.randint(90 * 60, 120 * 60))
    while True:
        try:
            if GROUP_ID:
                with LOCK:
                    db = load_db()
                    if time.time() - int(db.get("last_mention", 0)) < 90 * 60:
                        wait, msg = 30 * 60, None
                    else:
                        ps = [p for p in db["players"].values() if not p.get("eliminated")] or list(db["players"].values())
                        addr = ", ".join(mention(p) for p in (ps[:8] if ps and random.random() < 0.4 else random.sample(ps, min(2, len(ps))))) if ps else "эй, падик"
                        topic = random.choice(["как дела", "чё молчим", "кто бухает", "как пройдёт день", "когда задания делать будете"])
                        rep = tresh("трешняк " + topic, db=db)
                        msg = html.escape(f"{addr}, {rep}" if random.random() < 0.5 else f"{rep} {addr}")
                if msg: bot.send_message(int(GROUP_ID), msg)
                time.sleep(wait if not msg else random.randint(210 * 60, 240 * 60))
            else: time.sleep(1800)
        except Exception as e:
            print("[TR]", e); time.sleep(1800)

def distort_loop():
    time.sleep(random.randint(90 * 60, 120 * 60))
    while True:
        try:
            if GROUP_ID:
                chosen = None
                with LOCK:
                    db = load_db()
                    now = int(time.time())
                    fr = [m for m in db["recent_msgs"] if m.get("text") and len(m["text"]) >= 4 and now - m["ts"] <= 86400 and m["uid"] != BOT_ID]
                    if fr:
                        chosen = random.choice(fr[-25:])
                        db["recent_msgs"] = [m for m in db["recent_msgs"] if now - m["ts"] <= 172800][-300:]
                        save_db(db)
                if chosen:
                    txt = distort(chosen["text"])
                    try: bot.send_message(int(chosen.get("chat_id") or GROUP_ID), html.escape(f"Слышь, {chosen.get('mention','бродяга')}, {txt}")[:3900], reply_to_message_id=chosen.get("msg_id"))
                    except Exception: bot.send_message(int(GROUP_ID), html.escape(f"{chosen.get('mention','бродяга')}: {txt}")[:3900])
            time.sleep(random.randint(210 * 60, 240 * 60))
        except Exception as e:
            print("[DS]", e); time.sleep(1800)

@bot.message_handler(content_types=["photo", "video", "video_note"])
def on_media(m):
    is_g = m.chat.type in ("group", "supergroup")
    if is_g:
        if m.video_note:
            uid = str(m.from_user.id)
            with LOCK:
                db = load_db()
                for qt in db.get("quick_tasks", {}).values():
                    if qt.get("chat_id") == m.chat.id and str(qt.get("target_uid")) == uid and qt.get("status") == "accepted":
                        if time.time() <= qt.get("deadline", 0):
                            qt["video_file_id"] = m.video_note.file_id; qt["submitted_at"] = int(time.time()); save_db(db)
                            bot.reply_to(m, "🎥 Кружок получен! Ждём окончания 5 минут, потом голосование.")
                        else:
                            bot.reply_to(m, "Время вышло, кружок уже не принимается.")
                        return
        if m.photo:
            with LOCK:
                db = load_db(); lst = db["recent_media"].setdefault(str(m.chat.id), []); lst.append(m.photo[-1].file_id)
                if len(lst) > 50: del lst[:-50]
                save_db(db)
        return
    uid = str(m.from_user.id)
    with LOCK:
        db = load_db(); p = db["players"].get(uid)
        if not p or not p.get("task"): return bot.reply_to(m, "У тебя нет задания.")
        if p["task"].get("status") != "pending": return bot.reply_to(m, f"Уже в статусе «{p['task']['status']}».")
        if m.photo: fid, pt = m.photo[-1].file_id, "photo"
        elif m.video: fid, pt = m.video.file_id, "video"
        else: return bot.reply_to(m, "Нужно фото или видео.")
        db["counters"]["proof"] += 1; pid = f"p{db['counters']['proof']}"
        target = GROUP_ID or (next(iter(ADMINS)) if ADMINS else m.chat.id)
        now = int(time.time())
        db["proofs"][pid] = {"uid": uid, "text": p["task"]["text"], "date": p["task"]["date"], "status": "voting",
                             "yes": 0, "no": 0, "voters": {}, "group_chat_id": str(target), "ends_at": now + PROOF_VOTE}
        p["task"]["status"] = "voting"; p["task"]["proof_id"] = pid
        mn, tt = mention(p), p["task"]["text"]; save_db(db)
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton("👍 Выполнено", callback_data=f"pv:1:{pid}"),
           types.InlineKeyboardButton("👎 Не верю", callback_data=f"pv:0:{pid}"))
    cap = f"📣 <b>{html.escape(mn)}</b> сдаёт задание:\n\n🎯 {html.escape(tt)}\n\nГолосуем 👍/👎. Минимум {PROOF_MIN}, итоги через сутки."
    try:
        bot.send_photo(int(target), fid, caption=cap, reply_markup=kb) if pt == "photo" else bot.send_video(int(target), fid, caption=cap, reply_markup=kb)
        bot.reply_to(m, "✅ Пруф отправлен в беседу!")
    except Exception as e: bot.reply_to(m, f"⚠️ Не смог отправить: {e}")

def ask_name(cid, uid):
    PENDING.add(str(uid)); msg = bot.send_message(cid, "Напиши своё имя:")
    bot.register_next_step_handler(msg, save_name, str(uid))

def save_name(m, uid):
    try:
        if str(m.from_user.id) != uid: return
        name = (m.text or "").strip()[:40]
        if not name or name.startswith("/"): return bot.reply_to(m, "Имя пустое.")
        day = today_msk()
        with LOCK:
            db = load_db()
            p = db["players"].setdefault(uid, {"name": name, "username": m.from_user.username or "", "score": 0,
                                               "quiz_done": False, "quiz_score": 0, "eliminated": False, "task": None, "tag": ""})
            p["name"] = name; p["username"] = m.from_user.username or ""
            txt, im = assign_task(p, day); save_db(db)
        bot.reply_to(m, f"Записал как <b>{html.escape(name)}</b>.", reply_markup=menu_kb())
        dm_task(uid, txt, im)
    finally: PENDING.discard(str(uid))

@bot.message_handler(commands=["start", "menu", "game"])
def cmd_start(m):
    send_pic(m.chat.id, img_url("start"),
             "<b>ТрЕшХаУс</b>\n1. Впиши имя.\n2. Тест.\n3. В 20:00 МСК — задание.\n4. Пруф в личку → голосование.\n5. В 09:00 МСК — доброе утро.\n\n"
             "В беседе: «задание», «погадай», «сглыпа», «мем», «быстрое задание @username».\n/teach триггер = ответ\n/mimic @username — 10 мин мимикрии.",
             menu_kb())

@bot.message_handler(commands=["sglypa", "цитата", "вспомни"])
def cmd_sglypa(m):
    with LOCK: db = load_db(); q = sglypa_q(db, str(m.chat.id))
    bot.reply_to(m, q if q else "Пока нечего вспомнить, блять.")

@bot.message_handler(commands=["mimic", "стань", "мимик", "прикинься"])
def cmd_mimic(m):
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2: return bot.reply_to(m, "Формат: /mimic @username или имя")
    t = parts[1].strip(); cid = str(m.chat.id)
    with LOCK:
        db = load_db(); uid_f, p = find_p(db, t)
        if not p: uid_f, p = find_hist(db, cid, t)
        if not p or not uid_f: return bot.reply_to(m, "Не нашёл участника.")
        db.setdefault("mimic", {})[cid] = {"uid": uid_f, "mention": mention(p), "until": int(time.time()) + MIMIC_SEC}
        save_db(db)
    bot.reply_to(m, f"Ок, теперь я <b>{html.escape(mention(p))}</b> на 10 минут, блять.")

@bot.message_handler(commands=["stopmimic", "хватит"])
def cmd_stop_mimic(m):
    with LOCK:
        db = load_db()
        if str(m.chat.id) in db.get("mimic", {}): db["mimic"].pop(str(m.chat.id), None); save_db(db)
    bot.reply_to(m, "Всё, я снова бот, блять.")

@bot.message_handler(commands=["mytask", "задание", "zadanie"])
def cmd_mytask(m):
    t = m.text or ""; parts = t.split(maxsplit=1)
    uid_s = str(m.from_user.id); arg = parts[1].strip() if len(parts) > 1 else ""
    if t.lower().strip().startswith(("моё задание", "мое задание")): arg = ""
    with LOCK:
        db = load_db()
        if arg:
            tu, p = find_p(db, arg)
            if not p: return bot.reply_to(m, "Игрок не найден.")
        else:
            tu = uid_s; p = db["players"].get(uid_s)
            if not p: return bot.reply_to(m, "Сначала впиши имя.")
        tk = p.get("task"); nm = mention(p)
    if not tk: return bot.reply_to(m, f"У <b>{html.escape(nm)}</b> нет задания. Жди 20:00 МСК.")
    st = {"pending": "⏳ ожидает", "voting": "🗳 на голосовании", "done": "✅ засчитано", "failed": "❌ провалено"}.get(tk.get("status"), tk.get("status"))
    send_pic(m.chat.id, tk["img"], f"📅 <b>Задание для {html.escape(nm)}</b> на {tk.get('date')}\n\n🎯 {html.escape(tk.get('text',''))}\n\nСтатус: {st}", seed=tu)

@bot.message_handler(commands=["alltasks"])
def cmd_alltasks(m):
    with LOCK: db = load_db(); ps = sorted(db["players"].items(), key=lambda kv: -float(kv[1].get("score", 0))); out = []
    for uid, p in ps:
        if p.get("eliminated"): continue
        tk = p.get("task")
        if tk: out.append((uid, tk["img"], f"👤 <b>{html.escape(mention(p))}</b> · {p.get('score',0)}\n🎯 {html.escape(tk['text'])}\nСтатус: {tk['status']}"))
        else: out.append((uid, None, f"👤 <b>{html.escape(mention(p))}</b> · {p.get('score',0)} · задания нет"))
    for uid, im, cap in out:
        if im: send_pic(m.chat.id, im, cap, seed=uid)
        else: bot.send_message(m.chat.id, cap)

@bot.message_handler(commands=["rating", "top", "рейтинг"])
def cmd_rating(m):
    with LOCK: db = load_db(); txt = rating_txt(db)
    if len(txt) <= 900: send_pic(m.chat.id, img_url("rating"), txt, seed="rating")
    else:
        send_pic(m.chat.id, img_url("rating"), "<b>РЕЙТИНГ</b>", seed="rating")
        bot.send_message(m.chat.id, txt)

@bot.message_handler(commands=["tasksall"])
def cmd_tasksall(m):
    if not is_adm(m.from_user.id): return
    day, sent, fail = today_msk(), 0, 0
    with LOCK:
        db = load_db()
        for uid, p in db["players"].items():
            if p.get("eliminated"): continue
            txt, im = assign_task(p, day)
            if dm_task(uid, txt, im): sent += 1
            else: fail += 1
        save_db(db)
    bot.reply_to(m, f"✅ Выдано: {sent}, не доставлено: {fail}.\nНапишите «задание» в чат.")
    if m.chat.type in ("group", "supergroup"):
        bot.send_message(m.chat.id, "уебки, задания выданы! Напишите «задание» в чат.")

@bot.message_handler(commands=["taskself"])
def cmd_taskself(m):
    if not is_adm(m.from_user.id): return
    uid = str(m.from_user.id)
    with LOCK:
        db = load_db(); p = db["players"].get(uid)
        if not p: return bot.reply_to(m, "Сначала впиши имя.")
        txt, im = assign_task(p); save_db(db)
    dm_task(uid, txt, im); bot.reply_to(m, "✅ Отправил тебе в личку.")

@bot.message_handler(commands=["task"])
def cmd_task_one(m):
    if not is_adm(m.from_user.id): return
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2: return bot.reply_to(m, "Формат: /task имя|@username|uid")
    with LOCK:
        db = load_db(); fu, fp = find_p(db, parts[1].strip())
        if not fp: return bot.reply_to(m, "Не найден.")
        if fp.get("eliminated"): return bot.reply_to(m, "Выгнан. /unban.")
        txt, im = assign_task(fp); save_db(db)
    ok = dm_task(fu, txt, im)
    bot.reply_to(m, "✅ Отправлено." if ok else "⚠️ Не смог в личку.")
    if m.chat.type in ("group", "supergroup"):
        bot.send_message(m.chat.id, f"🎯 <b>{html.escape(mention(fp))}</b> получил задание!")

@bot.message_handler(commands=["teach", "учи", "научи"])
def cmd_teach(m):
    if m.reply_to_message and (m.reply_to_message.text or "").strip():
        trig = m.reply_to_message.text.strip(); parts = (m.text or "").split(maxsplit=1)
        resp = parts[1].strip() if len(parts) > 1 else ""
        if not resp: return bot.reply_to(m, "Ответь и напиши: /teach как отвечать")
    else:
        parts = (m.text or "").split(maxsplit=1)
        if len(parts) < 2 or ("=" not in parts[1] and "|" not in parts[1]):
            return bot.reply_to(m, "Формат: /teach триггер = ответ")
        sep = "=" if "=" in parts[1] else "|"
        trig, resp = [x.strip() for x in parts[1].split(sep, 1)]
    trig, resp = trig[:120], resp[:400]
    if len(trig) < 3 or not resp or "трешняк" in trig.lower(): return bot.reply_to(m, "Некорректно.")
    with LOCK:
        db = load_db(); lr = [x for x in db["learned"] if x["trigger"].lower() != trig.lower()]
        if len(lr) >= 200: return bot.reply_to(m, "Лимит 200.")
        lr.append({"trigger": trig, "response": resp, "by_id": m.from_user.id, "by": m.from_user.username or ""})
        db["learned"] = lr; save_db(db)
    bot.reply_to(m, f"✅ Выучил: <b>{html.escape(trig)}</b> → <i>{html.escape(resp)}</i>")

@bot.message_handler(commands=["learned"])
def cmd_learned(m):
    with LOCK: ls = load_db()["learned"]
    if not ls: return bot.reply_to(m, "Ещё не учили.")
    bot.reply_to(m, "\n".join([f"<b>Выучено ({len(ls)}):</b>"] + [f"• <b>{html.escape(x['trigger'])}</b> → <i>{html.escape(x['response'][:70])}</i>" for x in ls[-30:]])[:3900])

@bot.message_handler(commands=["forget", "забудь"])
def cmd_forget(m):
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2: return bot.reply_to(m, "Формат: /forget триггер")
    trig = parts[1].strip().lower()
    with LOCK:
        db = load_db(); new, rem, den = [], False, False
        for x in db["learned"]:
            if x["trigger"].lower() == trig:
                if is_adm(m.from_user.id) or x.get("by_id") == m.from_user.id: rem = True; continue
                den = True
            new.append(x)
        if den: return bot.reply_to(m, "Учил другой — только он или админ.")
        if not rem: return bot.reply_to(m, "Не нашёл.")
        db["learned"] = new; save_db(db)
    bot.reply_to(m, f"✅ Забыл «{html.escape(trig)}».")

@bot.message_handler(commands=["unban", "разбан"])
def cmd_unban(m):
    if not is_adm(m.from_user.id): return
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2: return bot.reply_to(m, "Использование: /unban имя|@username|uid")
    with LOCK:
        db = load_db(); fu, fp = find_p(db, parts[1].strip())
        if not fp: return bot.reply_to(m, "Не найден.")
        fp["eliminated"] = False; save_db(db)
    bot.reply_to(m, f"✅ <b>{html.escape(pname(fp))}</b> разбанен.")

@bot.message_handler(commands=["banned"])
def cmd_banned(m):
    with LOCK: b = [p for p in load_db()["players"].values() if p.get("eliminated")]
    if not b: return bot.reply_to(m, "Выгнанных нет.")
    bot.reply_to(m, "\n".join(["<b>Выгнанные:</b>"] + [f"• {html.escape(pname(p))}" for p in b])[:3900])

@bot.message_handler(commands=["backup"])
def cmd_backup(m):
    if not is_adm(m.from_user.id): return
    with LOCK: load_db()
    with open(DB_FILE, "rb") as f: bot.send_document(m.chat.id, f, caption="💾 Бэкап. Сохрани файл.")

@bot.message_handler(commands=["restore"])
def cmd_restore(m):
    if not is_adm(m.from_user.id): return
    PENDING.add(str(m.from_user.id)); msg = bot.send_message(m.chat.id, "Пришли db.json документом:")
    bot.register_next_step_handler(msg, do_restore)

def do_restore(m):
    try:
        if not is_adm(m.from_user.id): return
        if not m.document: return bot.reply_to(m, "Нужен документ db.json.")
        data = json.loads(bot.download_file(bot.get_file(m.document.file_id).file_path).decode("utf-8"))
        for k, v in DEFAULT_DB.items(): data.setdefault(k, json.loads(json.dumps(v)))
        with LOCK: save_db(data)
        bot.reply_to(m, "✅ База восстановлена!")
    except Exception as e: bot.reply_to(m, f"Ошибка: {e}")
    finally: PENDING.discard(str(m.from_user.id))

def do_give_one(m, adm):
    try:
        if str(m.from_user.id) != adm: return
        with LOCK:
            db = load_db(); fu, fp = find_p(db, (m.text or "").strip())
            if not fp: return bot.reply_to(m, "Не найден.")
            if fp.get("eliminated"): return bot.reply_to(m, "Выгнан. /unban.")
            txt, im = assign_task(fp); save_db(db)
        ok = dm_task(fu, txt, im); bot.reply_to(m, "✅ Отправлено." if ok else "⚠️ Не смог в личку.")
    finally: PENDING.discard(str(adm))

def load_font(sz):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, sz)
            except Exception: pass
    return ImageFont.load_default()

def wrap(draw, txt, font, w):
    out, cur = [], ""
    for x in txt.split():
        t = (cur + " " + x).strip()
        if draw.textbbox((0, 0), t, font=font)[2] <= w or not cur: cur = t
        else: out.append(cur); cur = x
    if cur: out.append(cur)
    return out

def make_meme(raw, cap):
    if not PIL_OK or not raw: return None
    try:
        im = Image.open(io.BytesIO(raw)); im.load(); im = im.convert("RGB")
        if im.width > 1080: im = im.resize((1080, int(im.height * 1080 / im.width)))
        dr = ImageDraw.Draw(im); fs = max(28, im.width // 14); ft = load_font(fs)
        ls = wrap(dr, cap.upper(), ft, im.width - 40); lh = fs + 8; th = len(ls) * lh + 30
        dr.rectangle([0, im.height - th, im.width, im.height], fill=(0, 0, 0))
        y = im.height - th + 15
        for ln in ls:
            w = dr.textbbox((0, 0), ln, font=ft)[2]
            dr.text(((im.width - w) // 2, y), ln, font=ft, fill=(255, 255, 255)); y += lh
        out = io.BytesIO(); im.save(out, "JPEG", quality=88); out.seek(0); return out
    except Exception: return None

def local_meme(cap, seed):
    if not PIL_OK: return None
    rng = random.Random(seed); w = h = 800
    im = Image.new("RGB", (w, h), (rng.randint(10, 200), rng.randint(10, 200), rng.randint(10, 200)))
    dr = ImageDraw.Draw(im)
    for _ in range(30):
        x0, y0 = rng.randint(0, w), rng.randint(0, h); x1, y1 = x0 + rng.randint(30, 300), y0 + rng.randint(30, 300)
        c = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))
        if rng.random() < 0.5: dr.rectangle([x0, y0, x1, y1], outline=c, width=rng.randint(2, 8))
        else: dr.ellipse([x0, y0, x1, y1], outline=c, width=rng.randint(2, 8))
    dr.rectangle([30, 30, w - 30, h - 30], outline=(255, 255, 255), width=6)
    ft = load_font(44); ls = wrap(dr, cap.upper(), ft, w - 100); lh = 54; y = (h - len(ls) * lh) // 2
    for ln in ls:
        tw = dr.textbbox((0, 0), ln, font=ft)[2]
        dr.text(((w - tw) // 2 + 3, y + 3), ln, font=ft, fill=(0, 0, 0))
        dr.text(((w - tw) // 2, y), ln, font=ft, fill=(255, 255, 255)); y += lh
    out = io.BytesIO(); im.save(out, "JPEG", quality=90); out.seek(0); return out

MEME_CAPS = [
    "КОГДА ДУМАЛ, ЧТО ВСЁ ПОД КОНТРОЛЕМ", "Я В ПОНЕДЕЛЬНИК УТРОМ",
    "МОЁ ЛИЦО ПОСЛЕ ТРЕШ-ЗАДАНИЯ", "КОГДА ВСЕ ДЕЛАЮТ ВИД, ЧТО СТАБИЛЬНО",
    "КОГДА ЗАБЫЛ ВЫКЛЮЧИТЬ УТЮГ", "ПОПЫТКА ВЫЖИТЬ ДО ЗАРПЛАТЫ",
    "Я ПОСЛЕ ТРЁХ ЧАСОВ СНА", "КОГДА ПОПРОСИЛ «ПО-БЫСТРОМУ»",
    "АБСУРД, БЛЯТЬ, ОН И В АФРИКЕ АБСУРД", "УЕБИЩЕ +10000 ПОЛУЧЕНО",
    "ПИДОРАСНЯ СНОВА В СБОРЕ", "МОМЕНТ, КОГДА ЗАШЁЛ НЕ В ТУ ДВЕРЬ",
    "КОГДА СКАЗАЛ «Я БОЛЬШЕ НЕ ПЬЮ»", "КОГДА ДРУГ СКАЗАЛ «ТАМ ВСЁ НОРМ»",
]
M_SUF = [", блять", ", сука", ", мразота", " — пиздец", ", вот так", ", блядь", ", ебать", ", гандон"]

def send_meme(m, custom=""):
    cap = custom.strip() if custom else pick_u(MEME_CAPS)
    if not custom and random.random() < 0.5: cap += random.choice(M_SUF)
    cid = str(m.chat.id); raw = None
    with LOCK: db = load_db(); pool = list(db["recent_media"].get(cid, [])); used = set(db.get("used_memes", []))
    for fid in reversed(pool[-10:]):
        try:
            raw = bot.download_file(bot.get_file(fid).file_path)
            if raw: break
        except Exception: pass
    if raw:
        im = make_meme(raw, cap)
        if im:
            try: bot.send_photo(m.chat.id, im, caption=html.escape(cap)); return
            except Exception: pass
    for _ in range(3):
        seed = random.randint(1, 999999)
        if seed in used: continue
        tag = random.choice(MEME_TAGS)
        try:
            req = urllib.request.Request(f"https://loremflickr.com/800/800/{tag}?lock={seed}", headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=8).read()
            if raw and len(raw) > 1024:
                im = make_meme(raw, cap)
                if im:
                    with LOCK:
                        db2 = load_db(); um = db2.get("used_memes", []); um.append(seed); db2["used_memes"] = um[-500:]; save_db(db2)
                    bot.send_photo(m.chat.id, im, caption=html.escape(cap)); return
        except Exception: continue
    im = local_meme(cap, random.randint(1, 999999))
    if im:
        try: bot.send_photo(m.chat.id, im, caption=html.escape(cap)); return
        except Exception: pass
    bot.send_message(m.chat.id, html.escape(cap))

@bot.message_handler(commands=["mem", "meme", "мем"])
def cmd_mem(m): send_meme(m)

def hcat(low):
    if any(w in low for w in ("спасибо", "благодар", "спс")): return "thanks"
    if any(w in low for w in ("привет", "здарова", "хай", "ку", "доброе утро")): return "greeting"
    if any(w in low for w in ("как дела", "как ты", "че как", "чё как")): return "how_are"
    if any(w in low for w in ("пока", "до связи", "увидимся")): return "bye"
    if any(w in low for w in ("молодец", "красава", "крутой", "умница")): return "compliment"
    if any(w in low for w in ("дурак", "лох", "чмо", "уебок", "мразь")): return "insult"
    if "?" in low: return "question"
    return None

def is_fortune(low):
    return any(k in low for k in ("погадай", "предсказание", "что меня ждет", "что меня ждёт", "как пройдет мой день", "как пройдёт мой день", "прогноз на день", "что будет сегодня", "гадание"))

@bot.message_handler(content_types=["text"])
def on_text(m):
    if not m.text or (m.from_user and m.from_user.is_bot): return
    uid, text = str(m.from_user.id), m.text
    if uid in PENDING: return
    low = text.lower().strip()
    is_g = m.chat.type in ("group", "supergroup")

    if is_g and len(text.strip()) >= 4 and not text.startswith("/"):
        try:
            with LOCK:
                db = load_db()
                db["recent_msgs"].append({"chat_id": m.chat.id, "msg_id": m.message_id, "uid": m.from_user.id,
                                          "mention": f"@{m.from_user.username}" if m.from_user.username else (m.from_user.first_name or "бродяга"),
                                          "text": text[:300], "ts": int(time.time())})
                now = int(time.time()); db["recent_msgs"] = [x for x in db["recent_msgs"] if now - int(x.get("ts", 0)) <= 7 * 86400][-300:]
                save_db(db)
        except Exception: pass

    if is_g and re.search(r"быстрое\s+задание", low):
        mm = re.search(r"быстрое\s+задание\s+(.+)", text, re.IGNORECASE)
        if not mm: return bot.reply_to(m, "Укажи @username или имя после «быстрое задание»")
        t = mm.group(1).strip().split()[0]
        with LOCK: db = load_db(); tu, tp = find_p(db, t)
        if not tp: return bot.reply_to(m, "Не нашёл участника.")
        err = offer_quick(m.chat.id, tu, tp, uid)
        if err: bot.reply_to(m, err)
        return

    if is_g and low in ("рейтинг", "топ", "rating"): return cmd_rating(m)
    if is_g and (low == "задание" or low.startswith("задание ") or low in ("моё задание", "мое задание")): return cmd_mytask(m)
    if is_g and (is_fortune(low) or "погадай" in low):
        return bot.reply_to(m, html.escape(fortune_text()))
    if is_g and (low in ("сглыпа", "цитата", "вспомни") or low.startswith(("сглыпа ", "цитата ", "вспомни "))):
        with LOCK: q = sglypa_q(load_db(), str(m.chat.id))
        return bot.reply_to(m, q if q else "Пока нечего вспомнить, блять.")
    if is_g and (low.startswith("стань ") or low.startswith("мимик ") or low.startswith("прикинься ")):
        parts = text.split(maxsplit=1)
        if len(parts) > 1:
            m.text = "/mimic " + parts[1]; return cmd_mimic(m)
    mm = re.match(r"^(?:/mem|/meme|мем)(?:\s+(.*))?$", text.strip(), re.IGNORECASE | re.DOTALL)
    if mm: return send_meme(m, (mm.group(1) or "").strip())
    if text.startswith("/"): return

    # гадание в личке тоже
    if is_fortune(low):
        return bot.reply_to(m, html.escape(fortune_text()))

    if is_g:
        mrep = None
        with LOCK:
            db_m = load_db(); mim = db_m.get("mimic", {}).get(str(m.chat.id))
            if mim:
                if time.time() < mim.get("until", 0):
                    tu = mim.get("uid")
                    pool = [x["text"] for x in db_m.get("recent_msgs", []) if str(x.get("uid")) == str(tu) and x.get("text") and len(x["text"].strip()) >= 5]
                    if pool and random.random() < 0.6:
                        q = random.choice(pool[-40:]); sw = random.choice(TRASH)
                        mrep = random.choice([f"{q}, {sw}", f"{q}. {sw}, блять", f"Я тебе говорю: {q}, {sw}", f"{q} — вот так, {sw}", f"{q}, сука, запомни"])
                else:
                    db_m["mimic"].pop(str(m.chat.id), None); save_db(db_m)
        if mrep: return bot.reply_to(m, html.escape(mrep)[:3900])

    ensure_bot()
    r_me = bool(m.reply_to_message and BOT_ID and m.reply_to_message.from_user and m.reply_to_message.from_user.id == BOT_ID)
    m_me = bool(BOT_USER and ("@" + BOT_USER) in low)
    if is_g and (r_me or m_me or "трешняк" in low):
        try:
            with LOCK: db = load_db(); db["last_mention"] = int(time.time()); save_db(db)
        except Exception: pass

    ans = None
    with LOCK:
        db = load_db(); lrn = None
        for x in db["learned"]:
            tr = x["trigger"].lower()
            if low == tr: lrn = (x["response"], 0.95); break
            if len(tr) >= 4 and tr in low and lrn is None: lrn = (x["response"], 0.55)
        if lrn and random.random() < lrn[1]:
            r = lrn[0].replace("{user}", mention(db["players"].get(uid)))
            while "{rnd}" in r: r = r.replace("{rnd}", random.choice(TRASH), 1)
            ans = html.escape(r)[:3900]
        if not ans and is_g and "кто" in low and any(x in low for x in ("самый", "самая", "самое", "больше всех", "хуже всех", "лучше всех", "тут", "главный")):
            ans = html.escape(who(text, db, uid))
        if not ans and is_g and any(k in low for k in PHILO_KEYS):
            ans = html.escape(philo(text, mention(db["players"].get(uid))))
        p = db["players"].get(uid); snap = db
    if ans: return bot.reply_to(m, ans)

    if "трешняк" not in low:
        cat = hcat(low)
        if cat:
            hr = human(cat, mention(p) if p else (m.from_user.first_name or "бродяга"))
            if hr: return bot.reply_to(m, html.escape(hr)[:3900])

    trig = ("трешняк" in low) or (is_g and (r_me or m_me))
    if is_g and not trig:
        isq = ("?" in text) or any(w in low for w in ("как дела", "привет", "здарова", "как ты", "что думаешь", "как жизнь"))
        if (isq and random.random() < 0.05) or random.random() < 0.01: trig = True
    if trig:
        bot.reply_to(m, html.escape(tresh(text, mention(p) if p else (m.from_user.first_name or "бродяга"), db=snap, chat_id=str(m.chat.id))))

@bot.callback_query_handler(func=lambda c: True)
def on_cb(c):
    d, uid, cid = c.data or "", str(c.from_user.id), str(c.message.chat.id)
    if d == "m:name": bot.answer_callback_query(c.id); return ask_name(c.message.chat.id, c.from_user.id)
    if d == "m:quiz":
        with LOCK:
            db = load_db()
            if uid not in db["players"]:
                bot.answer_callback_query(c.id, "Сначала впиши имя", show_alert=True); return ask_name(c.message.chat.id, c.from_user.id)
            db["quiz"][uid] = {"i": 0, "s": 0}; save_db(db)
        bot.answer_callback_query(c.id); return quiz_q(c.message.chat.id, uid, 0)
    if d.startswith("q:"):
        _, tu, i_s, ch_s = d.split(":")
        if uid != tu: return bot.answer_callback_query(c.id, "Чужой тест", show_alert=True)
        i, ch = int(i_s), int(ch_s)
        with LOCK:
            db = load_db(); pr = db["quiz"].get(uid)
            if not pr or pr["i"] != i: return bot.answer_callback_query(c.id, "Закрыт")
            if ch: pr["s"] += QUIZ[i][1]
            pr["i"] += 1
            if pr["i"] < len(QUIZ):
                save_db(db); bot.answer_callback_query(c.id); return quiz_q(c.message.chat.id, uid, pr["i"])
            tot = pr["s"]; db["quiz"].pop(uid, None); p = db["players"][uid]
            p["quiz_done"] = True; p["quiz_score"] = tot; p["score"] = p.get("score", 0) + tot; save_db(db)
            title, desc = next(((n, ds) for t, n, ds in TITLES if tot <= t), (TITLES[-1][1], TITLES[-1][2]))
            bot.answer_callback_query(c.id)
            send_pic(c.message.chat.id, img_url(f"q{tot}"), f"🏁 <b>Тест пройден!</b>\n{tot} баллов (макс {QMAX})\nТитул: <b>{title}</b>\n{desc}", menu_kb())
        return
    if d == "m:rating": bot.answer_callback_query(c.id); return cmd_rating(c.message)
    if d == "m:mytask": bot.answer_callback_query(c.id); return cmd_mytask(c.message)
    if d == "m:alltasks": bot.answer_callback_query(c.id); return cmd_alltasks(c.message)
    if d == "m:submit":
        bot.answer_callback_query(c.id)
        with LOCK: p = load_db()["players"].get(uid)
        if not p or not p.get("task"): return bot.send_message(c.message.chat.id, "Нет задания.")
        try:
            bot.send_message(int(uid), "📤 Пришли фото/видео-пруф в этот чат.")
            if str(c.message.chat.id) != str(uid): bot.send_message(c.message.chat.id, "📩 Написал в личку.")
        except Exception: bot.send_message(c.message.chat.id, "Открой бота и нажми /start.")
        return
    if d.startswith("pv:"):
        _, vs, pid = d.split(":"); vote = int(vs)
        with LOCK:
            db = load_db(); pr = db["proofs"].get(pid)
            if not pr or pr["status"] != "voting": return bot.answer_callback_query(c.id, "Закрыто", show_alert=True)
            if pr["uid"] == uid: return bot.answer_callback_query(c.id, "За себя нельзя 🙂", show_alert=True)
            if uid in pr["voters"]: return bot.answer_callback_query(c.id, "Уже голосовал", show_alert=True)
            pr["voters"][uid] = vote; pr["yes" if vote else "no"] += 1; y, n = pr["yes"], pr["no"]; save_db(db)
        bot.answer_callback_query(c.id, f"Учтён (👍{y} 👎{n}). Нужно минимум {PROOF_MIN}, итоги через сутки.")
        return
    if d.startswith("qk:accept:"):
        tid = d.split(":", 2)[2]
        with LOCK:
            db = load_db(); qt = db.get("quick_tasks", {}).get(tid)
            if not qt or qt.get("status") != "pending": return bot.answer_callback_query(c.id, "Неактивно", show_alert=True)
            if str(qt.get("target_uid")) != uid: return bot.answer_callback_query(c.id, "Не тебе", show_alert=True)
            if q_count(db, uid) >= Q_MAX_DAY: return bot.answer_callback_query(c.id, "Лимит 3/день", show_alert=True)
            now = int(time.time()); qt["status"] = "accepted"; qt["accepted_at"] = now; qt["deadline"] = now + Q_TASK_SEC
            q_inc(db, uid); task, mn = qt["task"], qt["target_mention"]; save_db(db)
        bot.answer_callback_query(c.id, "Принято!")
        bot.send_message(c.message.chat.id, f"✅ <b>{html.escape(mn)}</b> принял быстрое задание!\n\n🎯 <b>{html.escape(task)}</b>\n\nУ тебя <b>5 минут</b>, чтобы снять кружок в этот чат.\n+2 если выполнишь, -2 если нет.")
        return
    if d.startswith("qk:decline:"):
        tid = d.split(":", 2)[2]
        with LOCK:
            db = load_db(); qt = db.get("quick_tasks", {}).get(tid)
            if qt and qt.get("status") == "pending":
                if str(qt.get("target_uid")) != uid: return bot.answer_callback_query(c.id, "Не тебе", show_alert=True)
                qt["status"] = "declined"; save_db(db)
        bot.answer_callback_query(c.id, "Отказ")
        bot.send_message(c.message.chat.id, f"❌ {html.escape(qt.get('target_mention','Игрок'))} отказался.")
        return
    if d.startswith("qv:"):
        _, vs, tid = d.split(":"); vote = int(vs)
        with LOCK:
            db = load_db(); qt = db.get("quick_tasks", {}).get(tid)
            if not qt or qt.get("status") != "voting": return bot.answer_callback_query(c.id, "Закрыто", show_alert=True)
            if str(qt.get("target_uid")) == uid: return bot.answer_callback_query(c.id, "За себя нельзя", show_alert=True)
            if uid in qt.setdefault("votes", {}): return bot.answer_callback_query(c.id, "Уже голосовал", show_alert=True)
            qt["votes"][uid] = vote
            if vote: qt["yes"] = qt.get("yes", 0) + 1
            else: qt["no"] = qt.get("no", 0) + 1
            y, n = qt["yes"], qt["no"]; save_db(db)
        bot.answer_callback_query(c.id, f"Учтён (👍{y} 👎{n})")
        return
    if d == "m:quickpanel":
        if not is_adm(c.from_user.id): return bot.answer_callback_query(c.id, "Только админ", show_alert=True)
        bot.answer_callback_query(c.id); bot.send_message(c.message.chat.id, "Напиши в беседе: <code>быстрое задание @username</code> (может любой участник).")
        return
    if d == "m:givepanel":
        if not is_adm(c.from_user.id): return bot.answer_callback_query(c.id, "Только админ", show_alert=True)
        kb2 = types.InlineKeyboardMarkup(row_width=1)
        kb2.add(types.InlineKeyboardButton("📢 Всем", callback_data="m:giveall"),
                types.InlineKeyboardButton("👤 Себе", callback_data="m:giveself"),
                types.InlineKeyboardButton("🎯 Игроку", callback_data="m:giveone"))
        bot.answer_callback_query(c.id); bot.send_message(c.message.chat.id, "Кому выдать?", reply_markup=kb2); return
    if d == "m:giveall":
        if not is_adm(c.from_user.id): return bot.answer_callback_query(c.id, "Только админ", show_alert=True)
        bot.answer_callback_query(c.id); day, sent, fail = today_msk(), 0, 0
        with LOCK:
            db = load_db()
            for u, p in db["players"].items():
                if p.get("eliminated"): continue
                txt, im = assign_task(p, day)
                if dm_task(u, txt, im): sent += 1
                else: fail += 1
            save_db(db)
        bot.send_message(c.message.chat.id, f"✅ Выдано: {sent}, не доставлено: {fail}.\nНапишите «задание» в чат.")
        return
    if d == "m:giveself":
        if not is_adm(c.from_user.id): return bot.answer_callback_query(c.id, "Только админ", show_alert=True)
        bot.answer_callback_query(c.id); u = str(c.from_user.id)
        with LOCK:
            db = load_db(); p = db["players"].get(u)
            if not p: return bot.send_message(c.message.chat.id, "Сначала впиши имя.")
            txt, im = assign_task(p); save_db(db)
        dm_task(u, txt, im); bot.send_message(c.message.chat.id, "✅ Отправил в личку."); return
    if d == "m:giveone":
        if not is_adm(c.from_user.id): return bot.answer_callback_query(c.id, "Только админ", show_alert=True)
        bot.answer_callback_query(c.id); adm = str(c.from_user.id); PENDING.add(adm)
        msg = bot.send_message(c.message.chat.id, "Напиши имя, @username или uid:")
        bot.register_next_step_handler(msg, do_give_one, adm); return
    if d == "m:lock":
        if not is_adm(c.from_user.id): return bot.answer_callback_query(c.id, "Только админ", show_alert=True)
        with LOCK:
            db = load_db(); ch = db["chats"].setdefault(cid, {})
            al = [(u, p) for u, p in db["players"].items() if not p.get("eliminated")]
            if len(al) < 2: return bot.answer_callback_query(c.id, "Нужно минимум 2", show_alert=True)
            now = int(time.time()); ch["vote"] = {"active": True, "ends_at": now + WEEK, "ballots": {}}; save_db(db)
            kb = types.InlineKeyboardMarkup(row_width=1)
            for u, p in al: kb.add(types.InlineKeyboardButton(f"Голос за: {pname(p)}", callback_data=f"cast:{cid}:{u}"))
            kb.add(types.InlineKeyboardButton("Итоги", callback_data=f"vres:{cid}"),
                   types.InlineKeyboardButton("Закрыть раунд", callback_data=f"vclose:{cid}"))
        bot.answer_callback_query(c.id); bot.send_message(c.message.chat.id, "Голосование на вылет открыто на 7 дней, блять.", reply_markup=kb); return
    if d == "m:vpanel":
        with LOCK:
            db = load_db(); v = (db["chats"].get(cid) or {}).get("vote")
            if not v or not v.get("active"): return bot.answer_callback_query(c.id, "Нет голосования", show_alert=True)
            kb = types.InlineKeyboardMarkup(row_width=1)
            for u, p in db["players"].items():
                if not p.get("eliminated"): kb.add(types.InlineKeyboardButton(f"Голос за: {pname(p)}", callback_data=f"cast:{cid}:{u}"))
            kb.add(types.InlineKeyboardButton("Итоги", callback_data=f"vres:{cid}"),
                   types.InlineKeyboardButton("Закрыть раунд", callback_data=f"vclose:{cid}"))
        bot.answer_callback_query(c.id); bot.send_message(c.message.chat.id, "Выбери:", reply_markup=kb); return
    if d.startswith("cast:"):
        _, c_id, tu = d.split(":")
        with LOCK:
            db = load_db(); v = (db["chats"].get(c_id) or {}).get("vote")
            if not v or not v.get("active"): return bot.answer_callback_query(c.id, "Закрыто", show_alert=True)
            v["ballots"][uid] = tu; save_db(db); nm = pname(db["players"].get(tu))
        bot.answer_callback_query(c.id, f"Голос за {nm}"); return
    if d.startswith("vres:"):
        _, c_id = d.split(":")
        with LOCK:
            db = load_db(); v = (db["chats"].get(c_id) or {}).get("vote")
            if not v: return bot.answer_callback_query(c.id, "Нет", show_alert=True)
            cnt = {}
            for t in v.get("ballots", {}).values(): cnt[t] = cnt.get(t, 0) + 1
            lines = [f"<b>Голосование:</b> {'идёт' if v.get('active') else 'завершено'}", f"Голосов: {len(v.get('ballots', {}))}"]
            for u, cn in sorted(cnt.items(), key=lambda kv: -kv[1]): lines.append(f"• {html.escape(pname(db['players'].get(u)))}: {cn}")
        bot.answer_callback_query(c.id); bot.send_message(c.message.chat.id, "\n".join(lines)); return
    if d.startswith("vclose:"):
        if not is_adm(c.from_user.id): return bot.answer_callback_query(c.id, "Только админ", show_alert=True)
        _, c_id = d.split(":")
        with LOCK:
            db = load_db(); v = (db["chats"].get(c_id) or {}).get("vote")
            if v:
                v["active"] = False
                if v.get("ballots"):
                    cnt = {}
                    for t in v["ballots"].values(): cnt[t] = cnt.get(t, 0) + 1
                    vic = max(cnt, key=cnt.get)
                    if vic in db["players"]: db["players"][vic]["eliminated"] = True
                save_db(db)
        bot.answer_callback_query(c.id); bot.send_message(c.message.chat.id, "Раунд закрыт, блять."); return

def run_poll():
    try: bot.remove_webhook()
    except Exception: pass
    while True:
        try: bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)
        except Exception as e:
            print("[POLL]", e); time.sleep(10)

if __name__ == "__main__":
    health(); ensure_bot()
    threading.Thread(target=bg_loop, daemon=True).start()
    threading.Thread(target=trash_loop, daemon=True).start()
    threading.Thread(target=distort_loop, daemon=True).start()
    run_poll()
