"""Готовит данные для страницы: python web/make_data.py output/барбершопы.csv output/ниши.csv  ->  web/leads.json"""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from leadgen.export import COLUMNS, write_xlsx  # noqa: E402
from texts import message  # noqa: E402

rows = [r for path in sys.argv[1:] for r in csv.DictReader(open(path, encoding="utf-8-sig"))]
result, seen, kept = [], set(), []
# Необязательный файл {номер: адрес}: у кого сайт нашёлся при ручной или отдельной проверке.
found_path = Path(__file__).with_name("found_sites.json")
found = json.loads(found_path.read_text(encoding="utf-8")) if found_path.exists() else {}
with_site = {(r.get("niche"), r["name"].lower()) for r in rows if r["website"] and len(r["name"]) > 4}
for r in rows:
    r = {k: v[1:] if v[:1] == "'" else v for k, v in r.items()}
    # Разделы каталогов вместо заведений
    if re.match(r"(Все|Усі|Всі) катег|Салон для животных|Отзывы|Відгуки про", r["name"]) or "/categories" in r["booking_page"]:
        continue
    # В новых нишах тысячи заведений с нормальным сайтом: на странице они только мешают, а в таблице остаются.
    if r.get("niche") and r["priority"] == "COLD":
        continue
    if r.get("niche") and re.match(r"\+[71]\d", r["phone"]):
        continue  # иностранный номер: это не местное заведение
    # Новые барбершопы, найденные среди салонов, показываем вместе с остальными.
    if r.get("niche") == "Салоны красоты" and re.search(r"barber|барбер", r["name"], re.I):
        r["niche"] = ""
    # Заголовок страницы или поста вместо названия
    if re.search(r"Політика конф|Политика конф|призер|Ми працюємо|Мы уже работаем|^\W*#", r["name"]):
        r["name"] = "@" + r["instagram"].rstrip("/").split("/")[-1] if r["instagram"] else "Барбершоп"
    # Стабильный номер: отметки не слетят, если таблицу собрать заново.
    key = r["instagram"] or r["phone"].split(",")[0] or r["booking_page"].split(",")[0] or r["facebook"] or r["website"] or r["maps_url"]
    lead_id = hashlib.sha1(f"{r['city']}|{key}".encode()).hexdigest()[:12]
    if lead_id in seen:
        lead_id = hashlib.sha1(f"{r['city']}|{key}|{r['name']}|{r['address']}".encode()).hexdigest()[:12]
    if lead_id in seen:
        continue
    seen.add(lead_id)
    if r["priority"] == "HOT" and lead_id in found:
        continue
    # У другой точки с тем же названием сайт есть: скорее всего, это сеть.
    if r["priority"] == "HOT" and r["confidence"] == "low" and (r.get("niche"), r["name"].lower()) in with_site:
        continue
    item = {
        "id": lead_id, "niche": r.get("niche", ""), "city": r["city"], "name": r["name"], "pr": r["priority"], "score": int(r["score"]),
        "conf": r["confidence"], "pain": r["pain_point"], "msg": r["first_message"], "channel": r["channel"],
        "url": r["contact_url"], "phone": r["phone"], "email": r["email"], "ig": r["instagram"], "fb": r["facebook"],
        "site": r["website"], "book": r["booking_page"].split(", ")[0], "address": r["address"],
        "rating": r["rating"], "reviews": r["reviews"], "maps": r["maps_url"], "notes": r["notes"],
    }
    item["msg"] = message(item)
    kept.append({**r, "niche": item["niche"] or "Барбершопы", "first_message": item["msg"]})
    result.append({k: v for k, v in item.items() if v not in ("", None)})
out = Path(__file__).with_name("leads.json")
out.write_text("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in result) + "\n]\n", encoding="utf-8")
# Та же выборка в Excel, с теми же сообщениями, что и на странице.
COLUMNS.setdefault("niche", 22)
kept.sort(key=lambda r: (("HOT", "WARM", "COLD").index(r["priority"]), ("high", "medium", "low").index(r["confidence"]), -int(r["score"])))
write_xlsx([{c: r.get(c, "") for c in COLUMNS} for r in kept], Path("output/leads_ukraine.xlsx"))
print(len(result), len({x["id"] for x in result}), out)
