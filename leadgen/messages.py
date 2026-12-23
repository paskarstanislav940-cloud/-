"""Тексты для продаж: pain_point (вам, по-русски) и first_message (клиенту, на его языке).

В сообщении только то, что скрипт действительно видел. Тексты правятся прямо здесь.
"""
from __future__ import annotations

from .models import Audit, Company
from .normalize import host_of
from .scoring import Verdict

PAIN_POINTS = {
    "no_site": "Сайт не найден: клиенты из поиска уходят к конкурентам",
    "social_only": "Только соцсети, своего сайта нет: из Google клиенты не приходят",
    "linkhub_only": "Вместо сайта страница со ссылками: нет цен, мастеров и позиций в поиске",
    "booking_only": "Только карточка на площадке записи: рядом показывают конкурентов",
    "site_down": "Сайт не открывается: теряются клиенты с карт и рекламы",
    "parked": "На домене заглушка вместо сайта",
    "no_ssl": "Нет рабочего HTTPS: браузер помечает сайт как небезопасный",
    "no_mobile": "Сайт не адаптирован под телефон",
    "slow": "Сайт медленно загружается",
    "no_booking": "На сайте не найдена онлайн-запись",
    "seo": "Сайт в порядке, но слабая база для поиска",
    "ok": "Явных проблем нет: только SEO или развитие",
    "unchecked": "Сайт не удалось проверить автоматически: откройте вручную",
}

GREETING = {
    "ru": "Здравствуйте! ", "uk": "Вітаю! ", "pl": "Dzień dobry! ", "en": "Hi! ",
}
INTRO = {
    "ru": "Меня зовут {sender}. ", "uk": "Мене звати {sender}. ", "pl": "Nazywam się {sender}. ",
    "en": "My name is {sender}. ",
}
PRAISE = {
    "ru": "Пишу по поводу «{name}»: {rating} на карте при {reviews} отзывах, это сильный результат. ",
    "uk": "Пишу щодо «{name}»: {rating} на карті при {reviews} відгуках, це сильний результат. ",
    "pl": "Piszę w sprawie „{name}”: ocena {rating} w mapach przy {reviews} opiniach to świetny wynik. ",
    "en": "I came across {name} on the map: {rating} from {reviews} reviews is a great result. ",
}
PLAIN = {
    "ru": "Пишу по поводу «{name}». ", "uk": "Пишу щодо «{name}». ",
    "pl": "Piszę w sprawie „{name}”. ", "en": "I'm writing about {name}. ",
}

BODY = {
    "ru": {
        "no_site": "Не получилось найти ваш сайт с ценами и записью. Делаю для барбершопов простые сайты: услуги, "
                   "мастера, запись в пару касаний. Показать пример, как это может выглядеть у вас?",
        "social_only": "Соцсети у вас есть, а сайт найти не получилось. Из-за этого вас сложнее найти тем, кто ищет "
                       "барбершоп в Google. Могу бесплатно набросать главную страницу под вас. Прислать?",
        "linkhub_only": "Сейчас вместо сайта у вас страница со ссылками. Небольшой сайт с ценами, мастерами и "
                        "записью помог бы ещё и находить вас в Google. Показать пример?",
        "booking_only": "Онлайн-запись у вас есть, а ваш собственный сайт найти не получилось. На площадке записи рядом с вами видны и "
                        "другие барбершопы. Могу сделать сайт, где записываются только к вам, а запись "
                        "останется той же. Показать пример?",
        "site_down": "Ваш сайт {site} у меня не открылся. Возможно, клиенты видят "
                     "то же самое. Могу бесплатно посмотреть, в чём причина. Интересно?",
        "parked": "На {site} сейчас заглушка вместо сайта. Могу быстро сделать страницу с услугами, ценами и "
                  "записью. Показать пример?",
        "no_ssl": "У вашего сайта {site} нет рабочего защищённого соединения, и браузер может пугать "
                  "посетителей предупреждением. Это быстро чинится. Рассказать, что нужно сделать?",
        "no_mobile": "Ваш сайт {site} не подстраивается под экран телефона, а барбершоп обычно ищут именно с "
                     "него. Могу показать, как он выглядел бы в мобильной версии. Прислать?",
        "slow": "Страница {site} загружалась около {seconds} с, часть людей столько не ждёт. "
                "Могу прислать короткий список, что именно тормозит. Интересно?",
        "no_booking": "На {site} не видно онлайн-записи. Её можно добавить на текущий сайт, без "
                      "переделки: клиент сам выбирает мастера и время. Показать, как это работает?",
        "seo": "У вас хороший сайт {site}, но не заполнены вещи, важные для поиска в Google. "
               "Могу бесплатно прислать короткий список, что поправить. Нужно?",
        "ok": "У вас хороший сайт {site}. Помогаю барбершопам получать больше записей из Google и карт. "
              "Прислать пару идей именно для вас?",
        "unchecked": "Помогаю барбершопам с сайтами, онлайн-записью и продвижением в Google. "
                     "Могу бесплатно посмотреть ваш сайт {site} и прислать короткие замечания. Интересно?",
    },
    "uk": {
        "no_site": "Не вдалося знайти ваш сайт із цінами та записом. Роблю для барбершопів прості сайти: послуги, "
                   "майстри, запис у кілька дотиків. Показати приклад, як це може виглядати у вас?",
        "social_only": "Соцмережі у вас є, а сайт знайти не вдалося. Через це вас важче знайти тим, хто шукає "
                       "барбершоп у Google. Можу безкоштовно накидати головну сторінку для вас. Надіслати?",
        "linkhub_only": "Зараз замість сайту у вас сторінка з посиланнями. Невеликий сайт із цінами, майстрами та "
                        "записом допоміг би ще й знаходити вас у Google. Показати приклад?",
        "booking_only": "Онлайн-запис у вас є, а ваш власний сайт знайти не вдалося. На майданчику запису поруч із вами видно й "
                        "інші барбершопи. Можу зробити сайт, де записуються лише до вас, а запис залишиться "
                        "тим самим. Показати приклад?",
        "site_down": "Ваш сайт {site} у мене не відкрився. Можливо, клієнти бачать те "
                     "саме. Можу безкоштовно подивитися, у чому причина. Цікаво?",
        "parked": "На {site} зараз заглушка замість сайту. Можу швидко зробити сторінку з послугами, цінами та "
                  "записом. Показати приклад?",
        "no_ssl": "У вашого сайту {site} немає робочого захищеного з'єднання, і браузер може лякати "
                  "відвідувачів попередженням. Це швидко виправляється. Розповісти, що потрібно зробити?",
        "no_mobile": "Ваш сайт {site} не підлаштовується під екран телефона, а барбершоп зазвичай шукають саме "
                     "з нього. Можу показати, який вигляд він мав би в мобільній версії. Надіслати?",
        "slow": "Сторінка {site} завантажувалася близько {seconds} с, частина людей стільки не чекає. "
                "Можу надіслати короткий список, що саме гальмує. Цікаво?",
        "no_booking": "На {site} не видно онлайн-запису. Його можна додати на поточний сайт без "
                      "переробки: клієнт сам обирає майстра й час. Показати, як це працює?",
        "seo": "У вас хороший сайт {site}, але не заповнені речі, важливі для пошуку в Google. "
               "Можу безкоштовно надіслати короткий список, що виправити. Потрібно?",
        "ok": "У вас хороший сайт {site}. Допомагаю барбершопам отримувати більше записів із Google і карт. "
              "Надіслати кілька ідей саме для вас?",
        "unchecked": "Допомагаю барбершопам із сайтами, онлайн-записом і просуванням у Google. "
                     "Можу безкоштовно подивитися ваш сайт {site} і надіслати короткі зауваження. Цікаво?",
    },
    "pl": {
        "no_site": "Nie udało mi się znaleźć Państwa strony z cennikiem i rezerwacją. Tworzę proste strony dla "
                   "barberów: usługi, zespół, rezerwacja w kilka kliknięć. Czy mogę pokazać przykład?",
        "social_only": "Social media już są, ale strony internetowej nie udało mi się znaleźć. Przez to trudniej Państwa znaleźć "
                       "osobom, które szukają barbera w Google. Mogę bezpłatnie przygotować szkic strony głównej. "
                       "Przesłać?",
        "linkhub_only": "Zamiast strony mają Państwo teraz stronę z linkami. Mała strona z cennikiem, zespołem i "
                        "rezerwacją pomogłaby też w Google. Czy mogę pokazać przykład?",
        "booking_only": "Rezerwacja online już działa, ale Państwa własnej strony nie udało mi się znaleźć. Na portalu rezerwacyjnym obok "
                        "Państwa widać też inne salony. Mogę zrobić stronę tylko dla Państwa, a system rezerwacji "
                        "zostanie ten sam. Czy mogę pokazać przykład?",
        "site_down": "Strona {site} u mnie się nie otworzyła. Możliwe, że klienci widzą to "
                     "samo. Mogę bezpłatnie sprawdzić przyczynę. Czy to interesujące?",
        "parked": "Pod adresem {site} zamiast strony jest zaślepka. Mogę szybko przygotować stronę z usługami, "
                  "cennikiem i rezerwacją. Czy mogę pokazać przykład?",
        "no_ssl": "Strona {site} nie ma działającego bezpiecznego połączenia, więc przeglądarka może "
                  "ostrzegać odwiedzających. Da się to szybko naprawić. Napisać, co trzeba zrobić?",
        "no_mobile": "Strona {site} nie dopasowuje się do ekranu telefonu, a barbera zwykle szuka się "
                     "właśnie na telefonie. Mogę pokazać, jak wyglądałaby wersja mobilna. Przesłać?",
        "slow": "Strona {site} ładowała się około {seconds} s, część osób tyle nie czeka. "
                "Mogę przesłać krótką listę, co ją spowalnia. Czy to interesujące?",
        "no_booking": "Na {site} nie widać rezerwacji online. Można ją dodać do obecnej strony bez "
                      "przebudowy: klient sam wybiera barbera i godzinę. Pokazać, jak to działa?",
        "seo": "Mają Państwo dobrą stronę {site}, ale brakuje kilku rzeczy ważnych dla Google. "
               "Mogę bezpłatnie przesłać krótką listę poprawek. Przesłać?",
        "ok": "Mają Państwo dobrą stronę {site}. Pomagam barberom zdobywać więcej rezerwacji z Google i map. "
              "Przesłać kilka pomysłów dla Państwa?",
        "unchecked": "Pomagam barberom ze stronami, rezerwacją online i pozycją w Google. "
                     "Mogę bezpłatnie obejrzeć stronę {site} i przesłać krótkie uwagi. Czy to interesujące?",
    },
    "en": {
        "no_site": "I looked for your website with prices and booking but couldn't find one. I build simple sites for "
                   "barbershops: services, barbers, booking in a couple of taps. Can I show you an example?",
        "social_only": "I found your social media but no website, so people searching for a barber on Google are less "
                       "likely to find you. I can sketch a homepage for you for free. Shall I send it?",
        "linkhub_only": "Right now you have a page of links instead of a website. A small site with prices, barbers and "
                        "booking would also help people find you on Google. Can I show you an example?",
        "booking_only": "You already take bookings online, but I couldn't find your own website. On a booking platform "
                        "people see other barbershops next to you. I can build a site just for you and keep the same "
                        "booking system. Can I show you an example?",
        "site_down": "I tried to open {site}, but it didn't load for me. Your clients may be seeing the same thing. "
                     "I can check the cause for free. Interested?",
        "parked": "I opened {site} and found a placeholder instead of a website. I can quickly make a page with "
                  "services, prices and booking. Can I show you an example?",
        "no_ssl": "I opened {site}: it has no working secure connection, so browsers may warn visitors away. "
                  "It's a quick fix. Shall I explain what's needed?",
        "no_mobile": "I looked at {site}: it doesn't adapt to phone screens, and that's where most people look for a "
                     "barber. I can show you how a mobile version would look. Shall I send it?",
        "slow": "I looked at {site}: the page took about {seconds} s to load, and some people won't wait that long. "
                "I can send a short list of what slows it down. Interested?",
        "no_booking": "I looked at {site} and couldn't find online booking. It can be added to your current site "
                      "without a rebuild: clients pick a barber and a time themselves. Shall I show you how it works?",
        "seo": "I looked at {site}: it's a good site, but a few things that matter for Google are missing. "
               "I can send a short list of fixes for free. Want it?",
        "ok": "I looked at {site}: nicely done. I help barbershops get more bookings from Google and maps. "
              "Shall I send a couple of ideas for you?",
        "unchecked": "I help barbershops with websites, online booking and Google visibility. "
                     "I can review {site} for free and send short notes. Interested?",
    },
}


def pain_point(verdict: Verdict, audit: Audit | None) -> str:
    text = PAIN_POINTS[verdict.pain]
    if audit and verdict.pain in ("site_down", "no_ssl", "unchecked") and audit.error:
        text += f" ({audit.error})"
    if verdict.pain == "slow" and audit:
        text += f" ({audit.load_seconds:.1f} с)"
    if verdict.pain == "seo" and audit:
        text += f" ({', '.join(audit.seo_issues)})"
    if verdict.confidence != "high" and verdict.pain != "unchecked":
        text += " [не перепроверено: поищите сайт вручную]"
    rest = [PAIN_POINTS[p].split(":")[0].lower() for p in verdict.problems[1:]]
    return text + (". Ещё: " + "; ".join(rest) if rest else "")


def first_message(company: Company, verdict: Verdict, audit: Audit | None, lang: str, sender: str = "") -> str:
    name = company.name.strip()
    values = {
        "name": name, "sender": sender, "site": host_of(company.website),
        "rating": f"{company.rating:.1f}" if company.rating else "", "reviews": company.reviews,
        "seconds": round(audit.load_seconds) if audit and audit.load_seconds else "",
    }
    parts = [GREETING[lang]]
    if sender:
        parts.append(INTRO[lang])
    if (company.rating or 0) >= 4.5 and (company.reviews or 0) >= 30:
        parts.append(PRAISE[lang])
    elif name:
        parts.append(PLAIN[lang])
    parts.append(BODY[lang][verdict.pain])
    return "".join(parts).format(**values)
