"""Простые сообщения украинским языком: коротко и по делу, с деталями конкретного заведения.

Варианты написаны целиком, чтобы не было каши из кусочков. Какой достанется заведению,
зависит от его номера, поэтому при пересборке текст не меняется.
Все формы нейтральные: подходят и мужчине, и женщине.
"""
import json
import re
import unicodedata

from leadgen.niches import BY_LABEL, TRADE
from leadgen.normalize import fold, name_tokens

CITY_WORDS = frozenset(fold(x) for x in (
    "Київ Киев Kyiv Kiev Києві Харків Харьков Kharkiv Харкові Одеса Одесса Odesa Odessa Одесі Дніпро Днепр Dnipro Дніпрі "
    "Львів Львов Lviv Львові Запоріжжя Запорожье Запорізька Zaporizhzhia Вінниця Винница Vinnytsia Вінниці Вінницька "
    "Украина Україна Украине"
).split())
FILLER = frozenset(fold(x) for x in (
    "чоловічі чоловіча дитячі дитяча сімейна стрижок гоління гоління курси перукар цирюльня в у на з центр центрі "
    "відгуки доступними цінами школа барберов барберів перший майстер house room послуги політика конфіденційності photos by hair").split())
PLATFORMS = {"alteg": "Altegio", "easyweek": "EasyWeek", "bookon": "BookON", "wlaunch": "WLaunch", "fresha": "Fresha",
             "booksy": "Booksy", "bumpix": "Bumpix", "dikidi": "DIKIDI"}

HI = ["Привіт!", "Вітаю!", "Доброго дня!", "Добрий день!", "Привіт)", "Вітаю)"]

TEXT = {
    "social": [
        "Дивлюсь {name}, інста є, а сайту не видно. Роблю сайти для {who}, простенькі: {items}. Скинути приклади?",
        "Робите сайт для {name} чи поки тільки інста? Можу допомогти, є кілька прикладів. Показати?",
        "Питання по {name}: сайт у вас є? Бо я бачу тільки соцмережі. Якщо нема, можу зробити. Скину приклади, як це виглядає?",
        "Роблю сайти для {who}. У {name} бачу тільки соцмережі. Не думали зробити свій сайт? Можу показати приклади.",
        "Пишу по {name}. Сайту у вас не бачу, а люди часто гуглять ціни, перш ніж прийти. Можу зробити, недовго. Скинути приклади?",
        "Не бачу сайту у {name}, тільки соцмережі. Це так задумано чи просто руки не дійшли? Якщо друге, то можу зробити) Є приклади.",
        "Хочу запропонувати вам сайт для {name}. Одна сторінка: {items}, адреса. Глянете приклади?",
        "А сайт для {name} не плануєте? Я якраз роблю для {who}. Можу скинути пару варіантів, подивитесь чи подобається.",
    ],
    "none": [
        "Шукаю сайт {name} і не бачу. Його нема чи я погано шукаю?) Роблю сайти для {who}, можу показати приклади.",
        "Є питання по {name}. Сайту у вас нема, правильно? Можу зробити простий: {items}. Скинути приклади?",
        "Роблю сайти для {who}. У {name} сайту не видно. Цікаво було б зробити? Можу показати, як виглядає.",
        "Бачу {name} на карті, а сайту нема. Якщо хочете, зроблю: {items}. Показати приклади?",
        "Пишу по {name}. На карті ви є, а де ціни подивитись, незрозуміло. Можу зробити вам сайт. Скинути приклади?",
        "Скажіть, а у {name} є сайт? Не можу знайти. Якщо нема, можу допомогти, роблю якраз для {who}.",
        "Хочу запропонувати сайт для {name}. Без зайвого: {items}. Глянете приклади?",
    ],
    "booking": [
        "Бачу, у {name} запис через {platform}, а свого сайту нема. Можу зробити, а запис лишиться той самий. Показати приклади?",
        "Питання по {name}: є у вас сайт чи тільки сторінка запису в {platform}? Роблю сайти для {who}, можу скинути приклади.",
        "Роблю сайти для {who}. У {name} бачу тільки {platform}. Можна зробити свій сайт і туди вставити цей же запис. Цікаво?",
        "Пишу по {name}. Запис у вас є, це добре, а сайту не бачу. Можу зробити: фото, ціни і кнопка на ваш {platform}. Скинути приклади?",
        "Не думали зробити для {name} нормальний сайт, а не тільки {platform}? Нічого переносити не треба, просто підключу запис. Можу показати приклади.",
        "У {name} клієнти записуються через {platform}, так? Можу зробити сайт, а запис підв'яжу ваш. Глянете приклади?",
        "Хочу запропонувати сайт для {name}. {platform} лишається як є, просто буде своя сторінка з фото і цінами. Показати, як виглядає?",
    ],
    "linkhub": [
        "Бачу, у {name} сторінка з посиланнями замість сайту. Можу зробити нормальний сайт: {items}. Скинути приклади?",
        "Пишу по {name}. У вас зараз просто список посилань, а можна зробити свій сайт. Роблю для {who}, показати приклади?",
    ],
    "no_booking": [
        "Дивлюсь сайт {name} і не бачу, де записатись онлайн. Його нема чи я не там шукаю? Якщо треба, можу додати.",
        "Пишу по сайту {name}. Онлайн-запису там не видно. Можу поставити, сайт переробляти не треба. Цікаво?",
        "Питання по {name}: до вас тільки дзвонити чи можна записатись на сайті? Не бачу кнопки. Можу зробити.",
    ],
    "down": [
        "Сайт {name} у мене не відкривається. Ви в курсі? Можу глянути, що з ним.",
        "Пишу по {name}. Відкриваю ваш сайт, а він не працює. Можливо, це тільки в мене, але краще перевірте. Якщо що, можу допомогти.",
    ],
    "broken": [
        "Пишу по сайту {name}. Там є пара технічних моментів, які можна швидко поправити. Скинути, що саме?",
        "Дивлюсь сайт {name}, є що підправити. Можу написати списком, це безкоштовно. Треба?",
    ],
    "ok": [
        "Бачу, у {name} вже є сайт, виглядає нормально. Якщо треба буде щось доробити чи оновити, напишіть, я роблю сайти для {who}.",
        "Питання по сайту {name}: ним хтось займається? Якщо треба щось поміняти чи додати, можу допомогти.",
        "Роблю сайти для {who}. У {name} сайт є, тому нав'язувати новий не буду) Але якщо захочете оновити, можу скинути приклади.",
        "Пишу по {name}. Сайт у вас є, а чи приходять з нього люди? Якщо не дуже, можу подивитись, що можна зробити.",
        "Дивлюсь сайт {name}. Не думали його освіжити? Можу показати, як роблю для {who}, а ви скажете, цікаво чи ні.",
        "Скажіть, вас влаштовує сайт {name}? Якщо є що поміняти, я якраз цим займаюсь. Можу скинути приклади.",
    ],
    "unknown": [
        "Питання по {name}: сайтом у вас хтось займається? Якщо треба щось поміняти чи додати, можу допомогти.",
        "Скажіть, вас влаштовує сайт {name}? Якщо є що поміняти, я якраз цим займаюсь. Можу скинути приклади.",
    ],
    "seo": [
        "Дивлюсь сайт {name}. Сам сайт ок, але для гугла там дещо не заповнено. Можу скинути, що саме. Треба?",
        "Пишу по сайту {name}. Є кілька дрібниць, через які гугл може гірше вас показувати. Написати, що поправити?",
        "Питання по {name}: сайт з гугла людей приводить? Бачу пару речей, які там не заповнені. Можу скинути списком.",
        "Сайт {name} нормальний, але є що підправити для пошуку. Там небагато. Скинути, що саме?",
    ],
}
PRAISE = ["Відгуки у вас класні.", "Рейтинг {rating} у гуглі, круто."]


def group(pain: str) -> str:
    for start, key in (("Только соцсети", "social"), ("Только карточка", "booking"), ("Вместо сайта", "linkhub"),
                       ("На сайте не найдена", "no_booking"), ("Сайт не открывается", "down"), ("Сайт не найден", "none"),
                       ("На домене заглушка", "none"), ("Сайт в порядке", "seo"), ("Явных проблем", "ok"),
                       ("Сайт не удалось", "unknown")):
        if pain.startswith(start):
            return key
    return "broken"


GENERIC = re.compile(
    r"(?<![\w-])(мужская|мужской|чоловіча|чоловічий|міні-перукарня|парикмахерская|перукарня|салон краси|салон красоты|"
    r"барбершоп|barbershop|barber shop)(?![\w-])", re.I)


def own_tokens(text: str) -> list[str]:
    return [t for t in name_tokens(text, CITY_WORDS) if t not in FILLER]


def short_name(name: str, barber: bool = True) -> str:
    """«Dino Barbershop — дитячі стрижки у Вінниці» -> «Dino Barbershop». Без своего имени - пустая строка."""
    name = re.sub(r"^(Салон|Барбершоп|Барбер)\s*[«\"]([^»\"]+)[»\"]?.*", r"\2", unicodedata.normalize("NFKC", name).strip())
    for part in re.split(r"\s*[|•·—–▷:(\[/]\s*|\s+-\s+|\s*,\s+", name):
        part = re.sub(r"[^\w\s&.+'’№-]|_", " ", part)
        part = re.sub(r"\s+(в|у|на|in|on)\s+.*$", "", re.sub(r"\s+", " ", part), flags=re.I).strip(" .-&+")
        # Город в конце не нужен: и так понятно.
        words = part.split()
        while len(words) > 1 and fold(words[-1]) in CITY_WORDS:
            words.pop()
        while len(words) > 1 and fold(words[0]) in CITY_WORDS:
            words.pop(0)
        part = " ".join(words)
        # «Зарина Парикмахерская» -> «Зарина»: иначе фразы не склоняются.
        if re.search(r"[А-Яа-яІіЇїЄє]", part) or len(part) > 34:
            bare = re.sub(r"\s+", " ", GENERIC.sub(" ", part)).strip(" .-&+")
            if len(re.sub(r"[^A-Za-zА-Яа-яІіЇїЄєҐґ]", "", bare)) >= 3:
                part = bare
        own = own_tokens(part)
        if not barber:
            own = [t for t in own if t not in TRADE]
            # «Клінінгова компанія Чистий Кит» -> «Чистий Кит»: так фраза не ломается на падежах.
            words = part.split()

            def trade(word):
                return re.search(r"[А-Яа-яІіЇїЄєҐґ]", word) and all(t in TRADE for t in name_tokens(word))

            while len(words) > 1 and trade(words[0]):
                words.pop(0)
            while len(words) > 1 and fold(words[-1]) in ("studiya", "studiia", "salon", "centr"):
                words.pop()
            # После «ремонт» или «студія» остаются обрывки вроде «комп'ютерів» и «жінок»: имя с маленькой не начинается.
            while words and re.match(r"[а-яіїєґ]", words[0]):
                words.pop(0)
            text = " ".join(words)
            if words and part.split()[0] != words[0] and re.fullmatch(r"[А-ЯІЇЄҐ][а-яіїєґ’']+(ого|ої|их|ів|ов|ой)( .*)?", text):
                words = []  # «Студия Ногтевой Эстетики»
            part = " ".join(words)
            own = [t for t in own_tokens(part) if t not in TRADE] if len(part) >= 3 else []
        if own and len("".join(own)) > 1 and len(part) <= 34:
            return part
    # Длинная вывеска без разделителей: имя обычно в кавычках или латиницей.
    if not barber:
        quoted = re.search(r"[«\"“]([^«»\"“”]{3,30})[»\"”]", name)
        latin = re.search(r"[A-Z][\w.&'-]*(?: [A-Z&][\w.&'-]*){0,3}", name)
        for match in (quoted and quoted[1], latin and latin[0]):
            if match and [t for t in own_tokens(match) if t not in TRADE]:
                return match.strip(" .-&'")
    return ""


def street(address: str) -> str:
    first = address.split(",")[0].strip()
    match = re.fullmatch(r"(?:вулиця|вул\.?|улица|ул\.?)\s+(.+?)(?:\s+\d.*)?|(.+?)\s+вулиця", first, re.I)
    value = (match.group(1) or match.group(2)) if match else ""
    return value if re.fullmatch(r"[А-Яа-яІіЇїЄєҐґ'’.\- ]{4,30}", value) else ""


def message(lead: dict) -> str:
    seed = int(lead["id"], 16)

    def pick(options):
        nonlocal seed
        seed, index = divmod(seed, len(options))
        return options[index]

    key, niche = group(lead["pain"]), BY_LABEL.get(lead.get("niche", ""))
    who, items = (niche.who, niche.items) if niche else ("барбершопів", "ціни, майстри, запис")
    name, place = short_name(lead["name"], niche is None), street(lead.get("address", ""))
    platform = next((v for k, v in PLATFORMS.items() if k in lead.get("book", "")), "")
    options = TEXT[key]
    # Пишем только то, что точно про это заведение: инста, карта и площадка есть не у всех.
    if "instagram.com" not in json.dumps(lead):
        options = [x for x in options if "інста" not in x]
    if not lead.get("address"):
        options = [x for x in options if "карті" not in x]
    if not platform:
        options = [x for x in options if not x.startswith("Хочу") and "нормальний сайт, а не" not in x]
    if niche and lead.get("conf") == "low" and key in ("none", "social"):
        # Сайт может существовать: спрашиваем, а не утверждаем.
        options = [x for x in options if re.search(r"правильно\?|є сайт\?|погано шукаю|сайт у вас є\?", x)]
    hello, body = pick(HI), pick(options)
    label = name or "вашого барбершопу"
    # Улица - всем без имени и каждому третьему с именем: видно, что пишут именно им.
    if place and (not name or pick([0, 0, 1])):
        label += f" (вул. {place})"
    text = body.format(name=label, platform=platform or "сервіс запису", who=who, items=items)
    text = re.sub(r"^(Дивлюсь|Бачу) вашого барбершопу", r"\1 ваш барбершоп", text)
    text = re.sub(r"\bпо вашого", "по вашому", text)
    if niche:
        for a, b in (("вашого барбершопу", "вашого бізнесу"), ("вашому барбершопу", "вашому бізнесу"),
                     ("ваш барбершоп", "ваш бізнес")):
            text = text.replace(a, b)
    reviews, rating = int(float(lead.get("reviews") or 0)), float(lead.get("rating") or 0)
    if reviews >= 40 and rating >= 4.7 and pick([0, 1]):
        hello += " " + pick(PRAISE).format(rating=f"{rating:g}")
    return f"{hello} {text}"
