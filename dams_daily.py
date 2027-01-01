# dams_daily.py - APWRIMS Daily + Backfill
# Anni dams: anni check lu. Okka dam (ONLY_DAM): fast, check lu levu
import time, os, json, re
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys

DAMS = {
    "Pincha": "Pincha",
    "Gandikota": "Gandikota",
    "Buggavanka": "Buggavanka",
    "Veligallu": "Veligallu",
    "Chitravathi": "Chitravati Balancing Reservoir",
    "Mylavaram": "Mylavaram",
    "Brahmamsagar": "Brahmamsagar",
    "Paidipalem": "Paidipalem",
    "Vamikonda Sagar": "Vamikonda",
    "Sarvaraya Sagar": "Sarvaraja Sagar",
    "TGP SR-I": "Subsidiary Reservoir -I",
    "TGP SR-II": "Subsidiary Reservoir -Ii",
}

LEVEL_RANGE_FT = {
    "Pincha": (940, 1010),
    "Gandikota": (610, 700),
    "Buggavanka": (530, 615),
    "Veligallu": (1230, 1385),
    "Chitravathi": (890, 995),
    "Mylavaram": (595, 665),
    "Brahmamsagar": (540, 715),
    "Paidipalem": (770, 935),
    "Vamikonda Sagar": (590, 660),
    "Sarvaraya Sagar": (575, 665),
    "TGP SR-I": (610, 740),
    "TGP SR-II": (615, 740),
}

DATA_FROM = {
    "Vamikonda Sagar": datetime(2019, 8, 2),
    "Sarvaraya Sagar": datetime(2019, 8, 4),
}

ONLY_DAM = os.environ.get("ONLY_DAM", "").strip()
DAMS_TO_RUN = [ONLY_DAM] if ONLY_DAM in DAMS else list(DAMS.keys())

# Anni dams search chesthe anni check lu, okka dam ayithe fast
STRICT = ONLY_DAM not in DAMS

# Chivari ga teesukunna data, motham run ki gurthu untundhi.
# Kottha dam data deenitho same unte adhi pazha dam dhi
LAST_SIGNATURE = None

# RAW TABLE okkasari matrame print cheyyali
RAW_PRINTED = False

def make_url(start, end):
    return (
        "https://apwrims.ap.gov.in/gis/reservoir"
        "?mainGeoportal__viewType=reservoir"
        "&mainGeoportal__hierarchyType=admin"
        "&mainGeoportal__hierarchyId=RESERVOIR_GIS_ADMIN_NEW"
        "&mainGeoportal__applicationName=reservoir"
        "&mainGeoportal__location=AP%23%236f86292b-dd9a-4987-bb8f-c3940263b349"
        "&mainGeoportal__lUUID=6f86292b-dd9a-4987-bb8f-c3940263b349"
        "&mainGeoportal__timestep=DAILY"
        f"&mainGeoportal__startDate={start}"
        f"&mainGeoportal__endDate={end}"
        "&mainGeoportal__pType=STATE"
        "&mainGeoportal__cType=RESERVOIR"
    )

def wait_overlay(driver):
    for _ in range(20):
        try:
            overlays = driver.find_elements(By.CSS_SELECTOR, ".ngx-overlay")
            if not any(o.is_displayed() for o in overlays):
                return
        except Exception:
            return
        time.sleep(0.5)

def click_text(driver, text, tries=15):
    for _ in range(tries):
        for b in driver.find_elements(By.XPATH, f"//*[contains(text(),'{text}')]"):
            try:
                if b.is_displayed():
                    driver.execute_script("arguments[0].click();", b)
                    print(f"Clicked: {text}", flush=True)
                    return True
            except Exception:
                pass
        time.sleep(1)
    print(f"Click dorakaledhu: {text}", flush=True)
    return False

def build_days(dates, rows):
    days = []
    for i, date in enumerate(dates):
        day = {"date": date, "releases": {}}
        for name, vals in rows.items():
            if i >= len(vals):
                continue
            if name.startswith("Current Level"):
                day["level_ft"] = vals[i]
            elif name.startswith("Current Storage"):
                day["storage_tmc"] = vals[i]
            elif name.startswith("Total Inflow"):
                day["inflow_cusecs"] = vals[i]
            elif name.startswith("Total Outflow"):
                day["outflow_cusecs"] = vals[i]
            else:
                day["releases"][name.replace(" (Cusecs)", "")] = vals[i]
        days.append(day)
    return days

def parse_trend_dom(driver):
    global RAW_PRINTED
    try:
        tables = driver.find_elements(By.TAG_NAME, "table")
    except Exception:
        return []
    for table in tables:
        try:
            rows = []
            for tr in table.find_elements(By.TAG_NAME, "tr"):
                cells = []
                for c in tr.find_elements(By.XPATH, "./th|./td"):
                    text = c.text.strip()
                    text = re.sub(r"(\d{2}-\d{2}-)\s+(\d{4})",
                                  r"\1\2", text)
                    text = re.sub(r"\s+", " ", text)
                    cells.append(text)
                if cells:
                    rows.append(cells)
        except Exception:
            continue

        # Debug: Trend table raw ga ela undho okkasari chupinchu
        if not RAW_PRINTED and any(
                "Reservoir Details" in cell
                for row in rows for cell in row):
            print("RAW TABLE:", rows[:4], flush=True)
            RAW_PRINTED = True

        dates = []
        header_index = -1
        for i, cells in enumerate(rows):
            found = [c for c in cells
                     if re.fullmatch(r"\d{2}-\d{2}-\d{4}", c)]
            if len(found) >= 1:
                dates = found
                header_index = i
                break
        if not dates:
            continue
        data_rows = {}
        for cells in rows[header_index + 1:]:
            label = cells[0]
            if "(feet)" in label or "(T.M.C)" in label or "(Cusecs)" in label:
                vals = cells[1:1 + len(dates)]
                vals += [""] * (len(dates) - len(vals))
                data_rows[label] = vals
        if data_rows:
            return build_days(dates, data_rows)
    return []

def parse_trend(body):
    body = re.sub(r"(\d{2})-\s*\n\s*(\d{2})-\s*\n\s*(\d{4})",
                  r"\1-\2-\3", body)
    body = re.sub(r"(\d{2}-\d{2}-)\s*\n\s*(\d{4})", r"\1\2", body)
    body = re.sub(r"(\d{2}-)\s*\n\s*(\d{2}-\d{4})", r"\1\2", body)
    body = re.sub(r"(\d{2}-\d{2}-)\s+(\d{4})", r"\1\2", body)
    body = body.replace("Reservoir\nDetails", "Reservoir Details")

    dates, rows = [], {}
    for line in body.split("\n"):
        line = line.strip()
        if line.startswith("Reservoir Details") and "-" in line:
            found = re.findall(r"\d{2}-\d{2}-\d{4}", line)
            if len(found) >= 1:
                dates = found
        elif "(feet)" in line or "(T.M.C)" in line or "(Cusecs)" in line:
            m = re.match(r"(.+?\((?:feet|T\.M\.C|Cusecs)\))\s+([\d.,\s-]+)$", line)
            if m:
                rows[m.group(1)] = m.group(2).split()
    days = build_days(dates, rows)
    if days and days[0].get("level_ft"):
        return days

    lines = [l.strip() for l in body.split("\n") if l.strip()]
    start = 0
    for i, line in enumerate(lines):
        if line.startswith("Reservoir Details"):
            start = i
            break
    lines = lines[start:]

    dates = []
    for line in lines:
        for d in re.findall(r"\d{2}-\d{2}-\d{4}", line):
            if d not in dates:
                dates.append(d)
        if dates and ("(feet)" in line or "(T.M.C)" in line):
            break
    if not dates:
        return days

    rows = {}
    i = 0
    while i < len(lines):
        m = re.match(r"^(.+?\((?:feet|T\.M\.C|Cusecs)\))$", lines[i])
        if not m:
            i += 1
            continue
        label = m.group(1)
        vals = []
        i += 1
        while i < len(lines) and len(vals) < len(dates):
            if re.match(r"^-?[\d,]+(\.\d+)?$", lines[i]) or lines[i] == "-":
                vals.append(lines[i])
                i += 1
            else:
                break
        if vals:
            rows[label] = vals
    return build_days(dates, rows)

def level_in_range(dam_name, day):
    low, high = LEVEL_RANGE_FT[dam_name]
    try:
        return low < float(day["level_ft"]) < high
    except Exception:
        return False

def mark_out_of_range(dam_name, days):
    for d in days:
        if level_in_range(dam_name, d):
            d.pop("out_of_range", None)
        else:
            d["out_of_range"] = True
            print(f"  OUT OF RANGE {d['date']}: level {d['level_ft']}, "
                  "data peduthunna, app lo red lo kanipisthundhi",
                  flush=True)
    return days

def days_signature(days):
    return tuple(sorted(
        (d["date"], d.get("level_ft"), d.get("storage_tmc"))
        for d in days))

def find_search_box(driver):
    for inp in driver.find_elements(By.XPATH, "//input"):
        try:
            if inp.is_displayed() and "Search" in (inp.get_attribute('placeholder') or ""):
                return inp
        except Exception:
            pass
    return None

def wait_search_box(driver):
    for _ in range(20):
        if find_search_box(driver):
            return True
        time.sleep(0.5)
    return False

def open_data(driver):
    click_text(driver, "Submit", tries=2)
    wait_overlay(driver)
    click_text(driver, "DATA")
    wait_overlay(driver)
    wait_search_box(driver)

def go_back(driver):
    for _ in range(10):
        for b in driver.find_elements(
                By.XPATH, "//*[normalize-space(text())='Andhra Pradesh']"):
            try:
                if b.is_displayed():
                    driver.execute_script("arguments[0].click();", b)
                    print("Clicked: Andhra Pradesh", flush=True)
                    wait_overlay(driver)
                    if wait_search_box(driver):
                        return True
            except Exception:
                pass
        time.sleep(0.5)
    print("Andhra Pradesh dorakaledhu, DATA click chesthunna", flush=True)
    click_text(driver, "DATA")
    wait_overlay(driver)
    return wait_search_box(driver)

def pick_row(driver, dam_name, rows):
    if dam_name == "TGP SR-II":
        pattern = r"Subsidiary Reservoir\s*-\s*Ii\b"
    elif dam_name == "TGP SR-I":
        pattern = r"Subsidiary Reservoir\s*-\s*I(?!i)"
    else:
        return rows[0]
    for r in rows:
        print("Row chusthunna:", r.text.replace("\n", " | ")[:120], flush=True)
        if re.search(pattern, r.text):
            print("Exact row dorikindhi:", dam_name, flush=True)
            return r
    raise Exception(f"{dam_name} exact row dorakaledhu")

def clear_search_box(driver, box):
    driver.execute_script("""
        const el = arguments[0];
        el.focus();
        el.value = '';
        el.dispatchEvent(new Event('input', {bubbles: true}));
        el.dispatchEvent(new Event('change', {bubbles: true}));
        el.dispatchEvent(new KeyboardEvent('keyup', {bubbles: true}));
    """, box)
    time.sleep(0.5)
    wait_overlay(driver)

def type_search(driver, search_name):
    for attempt in range(3):
        box = find_search_box(driver)
        if not box:
            raise Exception("Search box ledhu")
        driver.execute_script("arguments[0].click();", box)
        time.sleep(0.5)
        box.send_keys(Keys.CONTROL, "a")
        box.send_keys(Keys.DELETE)
        box.clear()
        clear_search_box(driver, box)

        value = box.get_attribute("value") or ""
        if value:
            print(f"Search box clear kaledhu, '{value}' undhi, "
                  f"malli try chesthunna ({attempt+1}/3)", flush=True)
            continue

        for ch in search_name:
            box.send_keys(ch)
            time.sleep(0.03)
        time.sleep(0.5)
        wait_overlay(driver)

        value = box.get_attribute("value") or ""
        print(f"Search box lo undhi: '{value}'", flush=True)
        if value.strip().lower() == search_name.lower():
            return
        print(f"Search peru sarigga padaledhu, "
              f"malli try chesthunna ({attempt+1}/3)", flush=True)
    raise Exception(f"Search box lo '{search_name}' type cheyyalekapoyindhi")

def find_rows(driver, text):
    return driver.find_elements(
        By.XPATH,
        "//tr[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', "
        f"'abcdefghijklmnopqrstuvwxyz'), '{text.lower()}')]")

def get_dam(driver, dam_name, search_name, target_dates):
    type_search(driver, search_name)
    rows = []
    first_word = search_name.split()[0]
    for i in range(20):
        time.sleep(0.5)
        wait_overlay(driver)
        try:
            rows = find_rows(driver, search_name)
            if not rows:
                rows = find_rows(driver, first_word)
        except Exception:
            rows = []
        if rows:
            break
    print(f"Rows: {len(rows)}", flush=True)
    if not rows:
        raise Exception("Row dorakaledhu")
    row = pick_row(driver, dam_name, rows)
    print("Row:", row.text.replace("\n", " | ")[:200], flush=True)
    target = None
    for el in row.find_elements(By.XPATH, ".//*"):
        try:
            if el.is_displayed() and el.text.strip() in (
                    "Medium", "Major", "Minor"):
                target = el
                break
        except Exception:
            pass
    if target is None:
        target = row
    print("Click chesthunna:", target.text.strip()[:80], flush=True)
    driver.execute_script("arguments[0].click();", target)
    wait_overlay(driver)
    time.sleep(1)

    click_text(driver, "Trend", tries=5)
    wait_overlay(driver)

    wait_seconds = 45 if STRICT else 25
    stable_need = 5 if STRICT else 2
    dash_stable_need = 8
    days = []
    mana_days = []
    dash_dates = []
    stable = 0
    last_signature = None
    for i in range(wait_seconds):
        try:
            body = driver.find_element(By.TAG_NAME, "body").text
            days = parse_trend_dom(driver) or parse_trend(body)
        except Exception:
            time.sleep(0.5)
            continue

        mana_days = [d for d in days
                     if d["date"] in target_dates
                     and d.get("level_ft") not in (None, "", "-")]
        dash_dates = [d["date"] for d in days
                      if d["date"] in target_dates
                      and d.get("level_ft") == "-"]

        if mana_days or dash_dates:
            signature = (days_signature(mana_days), tuple(dash_dates))

            if STRICT and mana_days and LAST_SIGNATURE and \
                    days_signature(mana_days) == LAST_SIGNATURE:
                if i % 10 == 0:
                    print("  Pazha dam data la undhi, wait chesthunna",
                          flush=True)
                stable = 0
                last_signature = signature
                time.sleep(1)
                continue

            if STRICT and mana_days and not all(
                    level_in_range(dam_name, d) for d in mana_days):
                if i % 10 == 0:
                    print(f"  Level range bayata undhi: "
                          f"{[(d['date'], d.get('level_ft')) for d in mana_days]}, "
                          "wait chesthunna", flush=True)
                stable = 0
                last_signature = signature
                time.sleep(1)
                continue

            if signature == last_signature:
                stable += 1
            else:
                stable = 0
                last_signature = signature

            anni_vachayi = len(mana_days) + len(dash_dates) \
                >= len(target_dates)
            anni_need = dash_stable_need if dash_dates else \
                (3 if STRICT else 0)
            if anni_vachayi and mana_days and stable >= anni_need:
                print(f"Data vachindhi ({i}s wait): "
                      f"{[(d['date'], d.get('level_ft')) for d in mana_days]}",
                      flush=True)
                return (mana_days, dash_dates) if STRICT else \
                    (mark_out_of_range(dam_name, mana_days), dash_dates)
            if stable >= (dash_stable_need if dash_dates
                          else stable_need):
                if mana_days:
                    print(f"Dates takkuva vachayi ({i}s wait), "
                          f"stable ga undhi, teesukuntunna: "
                          f"{[(d['date'], d.get('level_ft')) for d in mana_days]}",
                          flush=True)
                    return (mana_days, dash_dates) if STRICT else \
                        (mark_out_of_range(dam_name, mana_days), dash_dates)
                print(f"{dam_name} {', '.join(dash_dates)} ki data '-' "
                      "stable ga undhi, data ledhu ani teesukuntunna",
                      flush=True)
                return [], dash_dates

        if not mana_days and not dash_dates and i >= (10 if STRICT else 5):
            if "No Data Available" in body:
                print(f"{dam_name} ki ee dates lo No Data Available",
                      flush=True)
                return [], list(target_dates)
            if days:
                signature = days_signature(days)
                if signature == last_signature:
                    stable += 1
                else:
                    stable = 0
                    last_signature = signature
                if stable >= (5 if STRICT else 2):
                    print(f"{dam_name} table lo unna dates: "
                          f"{[d['date'] for d in days]}, "
                          "mana date ledhu, data ledhu ani teesukuntunna",
                          flush=True)
                    return [], list(target_dates)
        time.sleep(1)

    if dash_dates and not mana_days:
        return [], dash_dates
    if mana_days and not STRICT:
        print("Wait ayipoyindhi, vachina data teesukuntunna", flush=True)
        return mark_out_of_range(dam_name, mana_days), dash_dates
    if mana_days and STRICT:
        raise Exception(f"{dam_name} data check lu pass kaledhu: "
                        f"{[(d['date'], d.get('level_ft')) for d in mana_days]}")
    raise Exception(f"{dam_name} data raledhu")

def merge_days(result, dam_name, search_name, new_days):
    old = result.get(dam_name, {}).get("days", [])
    by_date = {d["date"]: d for d in old}
    no_data = set(result.get(dam_name, {}).get("no_data", []))

    for d in new_days:
        no_data.discard(d["date"])
        pazhadhi = by_date.get(d["date"])
        if pazhadhi is None:
            print(f"  KOTTHADHI {d['date']}: level {d.get('level_ft')}",
                  flush=True)
        elif str(pazhadhi.get("level_ft")) != str(d.get("level_ft")):
            print(f"  MARCHANU {d['date']}: pazha level "
                  f"{pazhadhi.get('level_ft')} -> kottha level "
                  f"{d.get('level_ft')}", flush=True)
        by_date[d["date"]] = d

    days = sorted(by_date.values(),
                  key=lambda d: datetime.strptime(d["date"], "%d-%m-%Y"))
    result[dam_name] = {
        "search": search_name,
        "clicked": True,
        "days": days,
        "no_data": sorted(no_data,
                          key=lambda d: datetime.strptime(d, "%d-%m-%Y")),
    }

def add_no_data(result, dam_name, search_name, dates):
    if not dates:
        return
    dam_data = result.setdefault(dam_name, {
        "search": search_name, "clicked": True,
        "days": [], "no_data": []})
    have = {d["date"] for d in dam_data.get("days", [])}
    for date in dates:
        if date not in have and date not in dam_data["no_data"]:
            dam_data["no_data"].append(date)
    print(f"  {', '.join(dates)} ki data ledhu, no_data lo pettanu",
          flush=True)

def load_result(path):
    if os.path.exists(path):
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f).get("dams", {})
        except Exception:
            return {}
    return {}

def save_result(path, result):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({"dams": result}, f, indent=2)
    total = sum(len(v.get("days", [])) for v in result.values())
    print(f"Saved {path}: {total} records", flush=True)

def expected_dates(start, end):
    dates = []
    cur = start
    while cur <= end:
        dates.append(cur.strftime("%d-%m-%Y"))
        cur += timedelta(days=1)
    return dates

def missing_dates(result, start, end):
    want = expected_dates(start, end)
    missing = {}
    for dam_name in DAMS_TO_RUN:
        have = {d["date"] for d in result.get(dam_name, {}).get("days", [])}
        no_data = set(result.get(dam_name, {}).get("no_data", []))
        miss = []
        for d in want:
            if d in have or d in no_data:
                continue
            from_date = DATA_FROM.get(dam_name)
            if from_date and datetime.strptime(d, "%d-%m-%Y") < from_date:
                continue
            miss.append(d)
        if miss:
            missing[dam_name] = miss
    return missing

def print_missing(result, start, end, title):
    missing = missing_dates(result, start, end)
    if not missing:
        print(f"{title}: MISS ayina dates levu, anni vachayi", flush=True)
        return missing
    print(f"{title}: MISS ayina dates", flush=True)
    for dam_name, miss in missing.items():
        print(f"  {dam_name} ({len(miss)}): {', '.join(miss)}", flush=True)
    return missing

def open_url(driver, url):
    for attempt in range(5):
        try:
            driver.get(url)
            return True
        except Exception as e:
            print(f"Page open kaledhu (try {attempt+1}/5): {str(e)[:100]}",
                  flush=True)
            time.sleep(15)
    print("5 sarlu try chesina page open kaledhu, ee window vadilesthunna",
          flush=True)
    return False

def open_site(driver, url):
    if not open_url(driver, url):
        return False
    time.sleep(6)
    try:
        driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
    except Exception:
        pass
    time.sleep(0.5)
    open_data(driver)
    return True

def scrape_window(driver, start, end, result, only_dams=None,
                  target_dates=None):
    global LAST_SIGNATURE
    dams = only_dams if only_dams else DAMS_TO_RUN

    todo = []
    for dam_name in dams:
        from_date = DATA_FROM.get(dam_name)
        if from_date and end < from_date:
            print(f"{dam_name}: ee dates ki data ledhu "
                  f"({from_date.date()} nunchi vasthundhi), search vadhu",
                  flush=True)
        else:
            todo.append(dam_name)
    if not todo:
        return

    if target_dates is None:
        target_dates = expected_dates(start + timedelta(days=1), end)

    url = make_url(start.strftime("%Y%m%d"), end.strftime("%Y%m%d"))
    print(f"\n##### {start.date()} to {end.date()} #####", flush=True)
    if not open_site(driver, url):
        return

    attempts = 3 if STRICT else 2
    for dam_name in todo:
        search_name = DAMS[dam_name]
        print(f"\n=== {dam_name} ===", flush=True)
        days = None
        dash_dates = []
        for attempt in range(attempts):
            try:
                days, dash_dates = get_dam(driver, dam_name, search_name,
                                           target_dates)
                break
            except Exception as e:
                print(f"ERROR attempt {attempt+1}/{attempts}:",
                      str(e)[:160], flush=True)
                wait_overlay(driver)
                if attempt == attempts - 1:
                    break
                if "Row dorakaledhu" in str(e):
                    print(f"{dam_name} rows 0, site malli open chesthunna",
                          flush=True)
                    if not open_site(driver, url):
                        break
                else:
                    go_back(driver)
        if days:
            LAST_SIGNATURE = days_signature(days)
            merge_days(result, dam_name, search_name, days)
            got = {d["date"] for d in days}
            miss = [date for date in target_dates
                    if date not in got and date not in dash_dates]
            if miss:
                print(f"  Gamanika: {', '.join(miss)} raledhu, "
                      "taruvatha check chestha", flush=True)
        add_no_data(result, dam_name, search_name, dash_dates)
        if days is None:
            print("  Data raledhu, taruvatha check chestha", flush=True)
        if not go_back(driver):
            if not open_site(driver, url):
                return

def fill_missing(driver, result, start, end, out_path):
    missing = print_missing(result, start, end, "Miss dates kosam vethakadam")
    if not missing:
        return
    for dam_name, miss in missing.items():
        miss_sorted = sorted(
            miss, key=lambda d: datetime.strptime(d, "%d-%m-%Y"))
        groups = []
        for date_str in miss_sorted:
            day = datetime.strptime(date_str, "%d-%m-%Y")
            if groups and (day - groups[-1][0]).days <= 6:
                groups[-1][1].append(date_str)
            else:
                groups.append([day, [date_str]])
        for first_day, group in reversed(groups):
            have = {d["date"] for d in result.get(dam_name, {}).get("days", [])}
            group = [d for d in group if d not in have]
            if not group:
                continue
            last_day = datetime.strptime(group[-1], "%d-%m-%Y")
            print(f"\n--- {dam_name} {', '.join(group)} check ---",
                  flush=True)
            scrape_window(driver, first_day - timedelta(days=1), last_day,
                          result, only_dams=[dam_name],
                          target_dates=group)
            save_result(out_path, result)
    print_missing(result, start, end, "Okasari vethikina taruvatha")

def month_windows(start, end):
    cur = start
    while cur <= end:
        if cur.day <= 7:
            chunk_end = cur.replace(day=7)
        elif cur.day <= 14:
            chunk_end = cur.replace(day=14)
        elif cur.day <= 21:
            chunk_end = cur.replace(day=21)
        elif cur.day <= 28:
            chunk_end = cur.replace(day=28)
        else:
            next_month = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
            chunk_end = next_month - timedelta(days=1)
        chunk_end = min(chunk_end, end)
        yield cur, chunk_end
        cur = chunk_end + timedelta(days=1)

def parse_env_date(value):
    digits = re.sub(r"\D", "", value or "")
    if len(digits) < 8:
        return None
    if len(digits) > 8:
        print(f"Gamanika: date lo extra digits unnayi '{value}', "
              "modhati 8 teesukuntunna", flush=True)
        digits = digits[:8]
    return datetime.strptime(digits, "%Y%m%d")

def main():
    start_time = time.time()
    backfill_year = os.environ.get("BACKFILL_YEAR", "").strip()

    if backfill_year:
        year = int(backfill_year)
        part = int(os.environ.get("BACKFILL_PART", "1"))
        start_month = (part - 1) * 3 + 1
        start = datetime(year, start_month, 1)
        if part == 4:
            end = datetime(year, 12, 31)
        else:
            end = datetime(year, start_month + 3, 1) - timedelta(days=1)
        end = min(end, datetime.now())
        if ONLY_DAM in DAMS:
            slug = ONLY_DAM.lower().replace(" ", "_").replace("-", "_")
            out_path = f"data/{year}_{part}_{slug}.json"
        else:
            out_path = f"data/{year}_{part}.json"
    else:
        end = parse_env_date(os.environ.get("END_DATE")) or datetime.now()
        end = end.replace(hour=0, minute=0, second=0, microsecond=0)
        start = parse_env_date(os.environ.get("START_DATE")) \
            or (end - timedelta(days=6))
        out_path = "apwrims_daily.json"

    result = load_result(out_path)
    if not result and backfill_year and ONLY_DAM in DAMS:
        result = load_result(f"data/{year}_{part}.json")
    print(f"Start: {start.date()}, End: {end.date()}, File: {out_path}",
          flush=True)
    print(f"Dams: {', '.join(DAMS_TO_RUN)}", flush=True)
    print(f"Mode: {'STRICT anni check lu' if STRICT else 'FAST okka dam'}",
          flush=True)

    for dam_name in DAMS_TO_RUN:
        if dam_name in result:
            print(f"{dam_name} pazha data teesesthunna, "
                  "kotthaga teesukuntunna", flush=True)
            del result[dam_name]

    opt = Options()
    if os.environ.get("HEADLESS", "1") == "1":
        opt.add_argument("--headless=new")
    opt.add_argument("--no-sandbox")
    opt.add_argument("--disable-dev-shm-usage")
    opt.add_argument("--window-size=1920,1080")
    opt.add_argument("--disable-gpu")
    opt.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
    driver = webdriver.Chrome(options=opt)
    try:
        for chunk_start, chunk_end in month_windows(start, end):
            print(f"\n##### Chunk {chunk_start.date()} to {chunk_end.date()} #####",
                  flush=True)
            scrape_window(driver, chunk_start - timedelta(days=1), chunk_end,
                          result,
                          target_dates=expected_dates(chunk_start, chunk_end))
            save_result(out_path, result)
        fill_missing(driver, result, start, end, out_path)
    finally:
        driver.quit()

    save_result(out_path, result)
    print_missing(result, start, end, "FINAL")
    print(f"\nTOTAL: {time.time()-start_time:.0f}s", flush=True)

if __name__ == "__main__":
    main()
