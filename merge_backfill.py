# merge_backfill.py
import os, json, glob

def date_key(d):
    return d[6:] + d[3:5] + d[:2]

for path in glob.glob("data/*.json"):
    name = os.path.basename(path)
    parts = name.replace(".json", "").split("_")
    if len(parts) < 3:
        continue
    year, part = parts[0], parts[1]
    target = f"data/{year}_{part}.json"
    with open(path, encoding="utf-8") as f:
        new = json.load(f).get("dams", {})
    old = {}
    if os.path.exists(target):
        with open(target, encoding="utf-8") as f:
            old = json.load(f).get("dams", {})
    for dam_name, data in new.items():
        old_days = {d["date"]: d
                    for d in old.get(dam_name, {}).get("days", [])}
        for d in data.get("days", []):
            old_days[d["date"]] = d
        no_data = set(old.get(dam_name, {}).get("no_data", []))
        no_data.update(data.get("no_data", []))
        for d in data.get("days", []):
            no_data.discard(d["date"])
        old[dam_name] = {
            "search": data.get("search", dam_name),
            "clicked": True,
            "days": sorted(old_days.values(),
                           key=lambda x: date_key(x["date"])),
            "no_data": sorted(no_data, key=date_key),
        }
    with open(target, "w", encoding="utf-8") as f:
        json.dump({"dams": old}, f, indent=2)
    os.remove(path)
    print(f"Merged {name} -> {target}")
