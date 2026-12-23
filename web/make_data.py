"""Готовит данные для страницы: python web/make_data.py output/таблица.csv  ->  web/leads.json"""
import csv
import hashlib
import json
import sys
from pathlib import Path

rows = csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"))
result, seen = [], set()
for r in rows:
    r = {k: v[1:] if v[:1] == "'" else v for k, v in r.items()}
    # Стабильный номер: отметки не слетят, если таблицу собрать заново.
    key = r["instagram"] or r["phone"].split(",")[0] or r["booking_page"].split(",")[0] or r["facebook"] or r["website"] or r["maps_url"]
    lead_id = hashlib.sha1(f"{r['city']}|{key}".encode()).hexdigest()[:12]
    if lead_id in seen:
        lead_id = hashlib.sha1(f"{r['city']}|{key}|{r['name']}|{r['address']}".encode()).hexdigest()[:12]
    seen.add(lead_id)
    item = {
        "id": lead_id, "city": r["city"], "name": r["name"], "pr": r["priority"], "score": int(r["score"]),
        "conf": r["confidence"], "pain": r["pain_point"], "msg": r["first_message"], "channel": r["channel"],
        "url": r["contact_url"], "phone": r["phone"], "email": r["email"], "ig": r["instagram"], "fb": r["facebook"],
        "site": r["website"], "book": r["booking_page"].split(", ")[0], "address": r["address"],
        "rating": r["rating"], "reviews": r["reviews"], "maps": r["maps_url"], "notes": r["notes"],
    }
    result.append({k: v for k, v in item.items() if v not in ("", None)})
out = Path(__file__).with_name("leads.json")
out.write_text("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in result) + "\n]\n", encoding="utf-8")
print(len(result), len({x["id"] for x in result}), out)
