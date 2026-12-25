"""Сбор по многим нишам сразу: python -m leadgen.niches --city "Київ,Львів" [--osm ПАПКА]

Google Maps (через Serper) даёт рейтинг, телефон и сразу говорит, есть ли сайт.
OpenStreetMap (файлы .osm.pbf областей) бесплатно добавляет контакты и редкие ниши.
"""
from __future__ import annotations

import argparse
import logging
import re
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

from . import pipeline
from .collectors.google_maps import parse_serper
from .collectors.osm import tags_to_lead
from .config import load_settings
from .context import Context
from .dedupe import dedupe, strong_keys
from .export import COLUMNS, build_row, export
from .geo import resolve
from .http import ApiError, HttpClient
from .models import Lead
from .normalize import classify_url, fold, host_of, name_key, name_tokens
from .scoring import judge
from .store import BudgetExceeded, Store

log = logging.getLogger("leadgen")


@dataclass(frozen=True)
class Niche:
    label: str      # как показывать в таблице
    query: str      # запрос к картам; пусто - только OpenStreetMap
    osm: tuple      # подходящие метки OpenStreetMap, ключ=значение
    who: str        # «роблю сайти для ...»
    items: str      # что будет на сайте
    booking: bool   # нужна ли онлайн-запись


N = Niche
NICHES = [
    N("Салоны красоты", "салон краси", ("shop=beauty", "shop=hairdresser"), "салонів краси", "послуги, ціни, запис", True),
    N("Маникюр", "манікюр", ("beauty=nails", "shop=nails"), "майстрів манікюру", "роботи, ціни, запис", True),
    N("Косметологи", "косметолог", ("beauty=skin_care", "beauty=cosmetics"), "косметологів", "процедури, ціни, запис", True),
    N("Массаж и спа", "масаж", ("shop=massage", "leisure=spa", "leisure=sauna"), "масажних салонів", "послуги, ціни, запис", True),
    N("Тату", "тату салон", ("shop=tattoo",), "тату-студій", "роботи, майстри, запис", True),
    N("Брови и ресницы", "брови вії", ("beauty=eyelash",), "бровістів", "роботи, ціни, запис", True),
    N("Стоматологии", "стоматологія", ("amenity=dentist", "healthcare=dentist"), "стоматологій", "послуги, ціни, лікарі, запис", True),
    N("Ветеринары", "ветеринарна клініка", ("amenity=veterinary",), "ветклінік", "послуги, ціни, лікарі, запис", True),
    N("Груминг", "грумінг", ("shop=pet_grooming",), "грумінг-салонів", "послуги, ціни, запис", True),
    N("Психологи", "психолог", ("healthcare=psychotherapist",), "психологів", "про вас, ціни, запис", True),
    N("СТО", "СТО автосервіс", ("shop=car_repair",), "автосервісів", "послуги, ціни, запис", True),
    N("Шиномонтаж", "шиномонтаж", ("shop=tyres",), "шиномонтажів", "послуги, ціни, як доїхати", False),
    N("Автомойки и детейлинг", "детейлінг автомийка", ("amenity=car_wash",), "автомийок і детейлінгу", "послуги, ціни, запис", True),
    N("Ремонт квартир", "ремонт квартир", ("craft=builder", "craft=painter", "craft=tiler"), "ремонтних бригад", "роботи, ціни, заявка", False),
    N("Мебель на заказ", "меблі на замовлення", ("shop=furniture", "shop=kitchen", "craft=carpenter"), "меблевих майстерень", "роботи, ціни, заявка", False),
    N("Клининг", "клінінгова компанія", ("craft=cleaning", "office=cleaning"), "клінінгу", "послуги, ціни, заявка", False),
    N("Кофейни и кафе", "кав'ярня", ("amenity=cafe", "shop=coffee"), "кав'ярень", "меню, фото, як знайти", False),
    N("Рестораны", "ресторан", ("amenity=restaurant", "amenity=bar", "amenity=pub"), "ресторанів", "меню, фото, бронь столика", False),
    N("Торты и кондитерские", "торти на замовлення", ("shop=confectionery", "shop=pastry"), "кондитерів", "торти, ціни, замовлення", False),
    N("Цветы", "квіти букети", ("shop=florist",), "квіткових магазинів", "букети, ціни, доставка", False),
    N("Курсы и языки", "курси англійської", ("amenity=language_school", "amenity=training", "office=educational_institution"), "мовних шкіл", "курси, ціни, запис", False),
    N("Автошколы", "автошкола", ("amenity=driving_school",), "автошкіл", "курси, ціни, запис", False),
    N("Детские центры", "дитячий центр розвитку", ("amenity=childcare", "leisure=indoor_play", "amenity=kindergarten"), "дитячих центрів", "заняття, ціни, запис", False),
    N("Танцы", "школа танців", ("leisure=dance", "amenity=dancing_school"), "шкіл танців", "розклад, ціни, запис", False),
    N("Фитнес-клубы", "фітнес клуб", ("leisure=fitness_centre", "leisure=sports_centre"), "фітнес-клубів", "розклад, ціни, тренери", False),
    N("Йога", "йога студія", ("sport=yoga",), "йога-студій", "розклад, ціни, запис", False),
    N("Фотостудии и фотографы", "фотостудія", ("shop=photo", "craft=photographer", "shop=photo_studio"), "фотографів", "роботи, ціни, запис", False),
    N("Ремонт телефонов", "ремонт телефонів", ("shop=mobile_phone", "craft=electronics_repair", "shop=electronics_repair"), "сервісів ремонту", "послуги, ціни, як знайти", False),
    N("Ателье", "ательє пошиття одягу", ("shop=tailor", "craft=tailor", "craft=dressmaker", "craft=shoemaker"), "ательє", "послуги, роботи, ціни", False),
    N("Юристы", "адвокат юрист", ("office=lawyer", "office=notary"), "юристів", "послуги, ціни, контакти", False),
    # Дальше только OpenStreetMap: платных запросов на них не тратим.
    N("Отели и хостелы", "", ("tourism=hotel", "tourism=hostel", "tourism=guest_house", "tourism=apartment", "tourism=motel"), "готелів", "номери, ціни, бронь", False),
    N("Клиники и врачи", "", ("amenity=clinic", "amenity=doctors", "healthcare=clinic", "healthcare=doctor", "healthcare=laboratory", "healthcare=physiotherapist"), "клінік", "послуги, ціни, лікарі, запис", False),
    N("Недвижимость", "", ("office=estate_agent",), "агенцій нерухомості", "об'єкти, ціни, заявка", False),
    N("Бухгалтеры и финансы", "", ("office=accountant", "office=tax_advisor", "office=insurance", "office=financial"), "бухгалтерів", "послуги, ціни, контакти", False),
    N("Турагентства", "", ("shop=travel_agency", "office=travel_agent"), "турагенцій", "тури, ціни, заявка", False),
    N("Оптика", "", ("shop=optician",), "оптик", "послуги, ціни, як знайти", False),
    N("Зоомагазины", "", ("shop=pet",), "зоомагазинів", "товари, ціни, доставка", False),
    N("Одежда и обувь", "", ("shop=clothes", "shop=shoes", "shop=boutique", "shop=bag", "shop=fabric"), "магазинів одягу", "товари, ціни, доставка", False),
    N("Подарки и украшения", "", ("shop=gift", "shop=jewelry", "shop=toys", "shop=art", "craft=jeweller"), "магазинів подарунків", "товари, ціни, доставка", False),
    N("Пекарни и еда", "", ("shop=bakery", "shop=deli", "shop=tea", "shop=butcher", "shop=wine", "amenity=fast_food"), "пекарень і магазинів їжі", "асортимент, ціни, як знайти", False),
    N("Автозапчасти и авто", "", ("shop=car_parts", "shop=car", "amenity=car_rental", "shop=motorcycle"), "автомагазинів", "товари, ціни, заявка", False),
    N("Стройка и ремонт дома", "", ("shop=doityourself", "shop=hardware", "shop=doors", "shop=windows", "shop=curtain", "shop=interior_decoration", "shop=tiles", "shop=flooring", "shop=bathroom_furnishing", "craft=window_construction", "craft=electrician", "craft=plumber", "craft=hvac", "craft=metal_construction", "shop=lighting"), "майстерень і будівельних магазинів", "товари, ціни, заявка", False),
    N("Печать и реклама", "", ("shop=copyshop", "craft=printer", "office=advertising_agency", "craft=signmaker", "shop=printing"), "друкарень", "послуги, ціни, заявка", False),
    N("Велосипеды и спорт", "", ("shop=bicycle", "shop=sports", "shop=outdoor"), "спортивних магазинів", "товари, ціни, доставка", False),
    N("Химчистки и прачечные", "", ("shop=laundry", "shop=dry_cleaning"), "хімчисток", "послуги, ціни, доставка", False),
]
# Слова, которые называют профессию, а не заведение: «Стоматологія» - это ещё не имя.
TRADE = frozenset(fold(x).replace("'", "") for x in (
    "стоматологія стоматология стоматологічна клініка клиника кабінет кабинет центр салон краси красоты студія студия "
    "манікюр маникюр педикюр нігтів ногтей косметолог косметологія косметология масаж массаж спа spa beauty nail nails "
    "брови вії бровей ресниц tattoo тату ветеринарна ветеринарная ветклініка грумінг груминг психолог психотерапевт "
    "сто автосервіс автосервис шиномонтаж автомийка автомойка мийка детейлінг detailing ремонт квартир під ключ "
    "меблі мебель кухні замовлення заказ клінінг клининг клінінгова компанія прибирання кафе кав'ярня кофейня cafe coffee "
    "ресторан restaurant бар bar торти торты кондитерська кондитерская квіти цветы букети flowers доставка магазин "
    "курси курсы англійської английского мови школа автошкола дитячий детский розвитку нарощування наращивание торт ламінування ламинирование брів ресницы обучение навчання мікроблейдинг микроблейдинг самообслуговування самообслуживание практикующий практикуючий танців танцев танцю танца татуировки татуювань dance фітнес фитнес "
    "fitness клуб club gym йога yoga фотостудія фотостудия фотограф photo телефонів телефонов сервісний сервис сервіс "
    "ательє ателье пошиття одягу одежды адвокат юрист нотаріус нотариус готель отель hotel hostel хостел оптика зоомагазин "
    "аптека пекарня видавництво іноземних иностранных мов масажу массажа клініки приватна сімейна центру хімчистка химчистка друкарня автозапчастини автозапчасти послуги і та и для the a of").split())
CHAIN = 5  # столько одинаковых вывесок - уже сеть со своим маркетингом
STATE_SITES = ("gov.ua", "sadik.ua", "klasna.com", "education.ua")

# Государственные и коммунальные заведения сами сайт не покупают.
STATE = re.compile(
    r"\b(ЗДО|ДНЗ|КНП|КЗ|КП|КУ|ЦПМСД|НВК|ДЮСШ|СЮСШ)\b|державн|государствен|комунальн|коммунальн|муніципальн|первинної мед|"
    r"амбулаторія|дошкільн|дошкольн|ясла|спеціальна школа|спортивна школа|музична школа|поліклініка|поликлиника|міськ\w+ (лікарн|клініч)|пологов|диспансер|нотаріальна контора", re.I)
BY_LABEL = {x.label: x for x in NICHES}
BY_TAG = {tag: x for x in NICHES for tag in x.osm}
# Уточняющие метки важнее общих: beauty=nails важнее shop=beauty.
TAG_KEYS = ("beauty", "sport", "shop", "amenity", "healthcare", "craft", "office", "leisure", "tourism")


def job(city: str, niche: Niche) -> str:
    return f"niche:{city}:{niche.label}"


def collect_google(ctx: Context, city: str) -> None:
    """Один запрос на нишу и город: 20 самых заметных мест за 3 кредита."""
    lang = ctx.settings.langs[0]
    for niche in NICHES:
        if not niche.query or ctx.store.task_result(job(city, niche), "google") is not None:
            continue
        ctx.store.spend("serper", 3)
        data = ctx.http.json("POST", "https://google.serper.dev/maps", delay=0.25,
                             headers={"X-API-KEY": ctx.settings.serper_key},
                             json={"q": f"{niche.query} {ctx.city(lang)}", "gl": ctx.settings.country.lower(), "hl": lang})
        places = data.get("places", [])
        leads = []
        for place in places:
            lead = parse_serper(ctx, place, any_niche=True)
            if lead:
                # Кнопка записи в карточке часто ведёт в Instagram или на площадку.
                lead.links += [x for x in place.get("bookingLinks") or [] if classify_url(x) != "site"]
                leads.append(lead)
        ctx.store.save_leads(job(city, niche), leads, "google", len(places))


def niche_of(tags) -> Niche | None:
    for key in TAG_KEYS:
        for value in (tags.get(key) or "").split(";"):
            if niche := BY_TAG.get(f"{key}={value.strip()}"):
                return niche
    return None


def collect_osm(contexts: dict[str, Context], folder: Path) -> None:
    """Читает выгрузки областей и раскладывает заведения с контактами по городам."""
    import osmium

    for path in sorted(folder.glob("*.pbf")):
        stat = path.stat()
        task = f"osm:{path.name}:{stat.st_size}:{int(stat.st_mtime)}"
        store = next(iter(contexts.values())).store
        if store.task_result("niches", task) is not None:
            continue
        found: dict[str, list[Lead]] = {}
        reader = osmium.FileProcessor(str(path), osmium.osm.NODE | osmium.osm.WAY).with_locations()
        reader = reader.with_filter(osmium.filter.KeyFilter("name"))
        for item in reader:
            niche = niche_of(item.tags)
            # brand:wikidata есть у крупных сетей: у них свои отделы маркетинга.
            if not niche or "brand:wikidata" in item.tags:
                continue
            tags = {t.k: t.v for t in item.tags}
            if item.is_node():
                lat, lon = item.location.lat, item.location.lon
            else:
                point = next((n.location for n in item.nodes if n.location.valid()), None)
                if not point:
                    continue
                lat, lon = point.lat, point.lon
            for city, ctx in contexts.items():
                south, west, north, east = ctx.geo.bbox
                if south <= lat <= north and west <= lon <= east:
                    kind = "node" if item.is_node() else "way"
                    lead = tags_to_lead(ctx, {"type": kind, "id": item.id, "tags": tags, "lat": lat, "lon": lon})
                    if lead.phones or lead.emails or any(classify_url(x) in ("instagram", "facebook") for x in lead.links):
                        found.setdefault(job(city, niche), []).append(lead)
                    break
        for name, leads in found.items():
            store.save_leads(name, leads)
        total = sum(map(len, found.values()))
        store.save_leads("niches", [], task, total)
        log.info("[osm] %s: %d с контактами", path.name, total)


def process(contexts: dict[str, Context], skip: set[str]) -> list[dict]:
    """skip - ключи заведений, которые уже есть в другом списке."""
    companies = []  # (город, ниша, заведение)
    taken = set(skip)
    signs = Counter(name_key(x.name) for city, ctx in contexts.items() for n in NICHES
                    for x in ctx.store.leads(job(city, n)))
    for city, ctx in contexts.items():
        for niche in NICHES:
            for company in dedupe(ctx.store.leads(job(city, niche)), ctx.city_words):
                # Один и тот же салон находится по нескольким запросам: оставляем первую нишу.
                own = [t for t in name_tokens(company.name, ctx.city_words) if t not in TRADE]
                site = host_of(company.website or "")
                chain = company.locations >= CHAIN or (own and signs[name_key(company.name)] >= CHAIN)
                if chain or STATE.search(company.name) or site.endswith(STATE_SITES) or re.search(r"\bdnz|\.edu\.|\.sch\.", site):
                    continue
                keys = company_keys(company)
                if keys & taken:
                    continue
                taken |= keys
                companies.append((city, niche, company))
    any_ctx = next(iter(contexts.values()))
    audits = pipeline.run_audits(any_ctx, [c for _, _, c in companies])
    rows = []
    for city, niche, company in companies:
        s = contexts[city].settings
        audit = audits.get(company.website) if company.website else None
        if audit and not niche.booking:
            audit = replace(audit, booking="unknown")  # этой нише запись на сайте не обязательна
        # Владелец сам указал Instagram вместо сайта в карточке Google: значит, сайта нет.
        confirmed = company.site_known and bool(company.instagram or company.facebook or company.booking or company.linkhubs)
        verdict = judge(company, audit, confirmed, s.slow_seconds)
        if verdict.pain in ("site_down", "parked") and not company.site_known:
            verdict.confidence = "medium"  # адрес сайта на OpenStreetMap мог устареть
        if audit and verdict.pain == "no_ssl" and "только по HTTP" in audit.error:
            verdict.confidence = "medium"  # HTTPS мог не открыться именно у нас
        row = build_row(company, verdict, audit, s.msg_lang, s.sender, city)
        row["niche"] = niche.label
        rows.append(row)
    return rows


def company_keys(company) -> set[str]:
    links = [x for x in (company.website, company.instagram, company.facebook, *company.booking) if x]
    return strong_keys(Lead("", "", phones=company.phones, links=links)) - {"uid::"} | {f"uid:{x}" for x in company.uids}


def main() -> int:
    parser = argparse.ArgumentParser(prog="leadgen.niches", description=__doc__.splitlines()[0])
    parser.add_argument("--city", required=True, help="города через запятую")
    parser.add_argument("--osm", type=Path, help="папка с файлами .osm.pbf")
    parser.add_argument("--no-google", action="store_true", help="не тратить запросы Serper")
    parser.add_argument("--format", choices=["csv", "xlsx", "both"], default="both")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    base = load_settings(None, {"city": args.city, "format": args.format})
    store = Store(base.db_path, base.monthly_limits)
    contexts = {}
    for city in (x.strip() for x in args.city.split(",") if x.strip()):
        ctx = Context(replace(base, city=city), store, HttpClient(base.user_agent))
        ctx.geo = resolve(ctx)
        if not ctx.geo.bbox:
            log.warning("%s: границы не найдены, город пропущен", city)
            continue
        contexts[city] = ctx
        if not args.no_google and base.serper_key:
            try:
                collect_google(ctx, city)
            except (ApiError, BudgetExceeded) as exc:
                log.warning("[google] %s: %s", city, exc)
        log.info("%s: собрано", city)
    if args.osm:
        collect_osm(contexts, args.osm)

    # Не повторяем тех, кто уже есть в списке барбершопов.
    skip = {k for ctx in contexts.values() for x in store.leads(ctx.settings.job) if x.source != "verify"
            for k in strong_keys(x)}
    rows = process(contexts, skip)
    COLUMNS.setdefault("niche", 22)
    for path in pipeline.finish(base, rows, f"niches-{len(contexts)}-cities"):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
