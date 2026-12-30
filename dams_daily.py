# dams_daily.py - APWRIMS Daily + Backfill (Trend kinda data, prathi date check)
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

EXPECTED = {
    "Pincha": "pincha",
    "Gandikota": "gandikota",
    "Buggavanka": "buggavanka",
    "Veligallu": "veligallu",
    "Chitravathi": "chitravati",
    "Mylavaram": "mylavaram",
    "Brahmamsagar": "brahmamsagar",
    "Paidipalem": "paidipalem",
    "Vamikonda Sagar": "vamikonda",
    "Sarvaraya Sagar": "sarvaraja",
    "TGP SR-I": "subsidiary reservoir -i",
    "TGP SR-II": "subsidiary reservoir -ii",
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
    for _ in range(30):
        try:
            overlays = driver.find_elements(By.CSS_SELECTOR, ".ngx-overlay")
            if not any(o.is_displayed() for o in overlays):
                return
        except Exception:
            return
        time.sleep(1)

def click_text(driver, text, tries=20):
    for _ in range(tries):
        for b in driver.find_elements(By.XPATH, f"//*[contains(text(),'{text}')]"):
            try:
                if b.is_displayed():
                    driver.execute_script("arguments[0].click();", b)
                    print(f"Clicked: {text}", flush=True)
                    return True
            except Exception:
                pass
        time.sleep(2)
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
    try:
        tables = driver.find_elements(By.TAG_NAME, "table")
    except Exception:
        return []
    for table in tables:
        try:
            rows = []
            for tr in table.find_elements(By.TAG_NAME, "tr"):
                cells = [c.text.strip() for c in
                         tr.find_elements(By.XPATH, "./th|./td")]
                if cells:
                    rows.append(cells)
        except Exception:
            continue
        dates = []
        header_index = -1
        for i, cells in enumerate(rows):
            found = [c for c in cells
                     if re.fullmatch(r"\d{2}-\d{2}-\d{4}", c)]
            if len(found) > 1:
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
    body = re.sub(r"(\d{2}-\d{2}-)\s*\n\s*(\d{4})", r"\1\2", body)
    body = re.sub(r"(\d{2}-)\s*\n\s*(\d{2}-\d{4})", r"\1\2", body)
    body = re.sub(r"\n\s*(\((?:feet|T\.M\.C|Cusecs)\))", r" \1", body)
    body = body.replace("Reservoir\nDetails", "Reservoir Details")

    dates, rows = [], {}
    for line in body.split("\n"):
        line = line.strip()
        if line.startswith("Reservoir Details") and "-" in line:
            found = re.findall(r"\d{2}-\d{2}-\d{4}", line)
            if len(found) > 1:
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

def header_matches(dam_name, search_name, body):
    expected = EXPECTED[dam_name]
    for line in body.split("\n"):
        line = line.strip().lower()
        if "reservoir" not in line:
            continue
        if search_name.lower() in line or expected in line:
            return True
    return False

def exact_header_matches(dam_name, search_name, body):
    expected = EXPECTED[dam_name]
    lines = [l.strip().lower() for l in body.split("\n") if l.strip()]
    found = False
    for line in lines:
        if len(line) >= 60:
            continue
        if line.startswith(expected):
            found = True
        for other_name, other_expected in EXPECTED.items():
            if other_name == dam_name:
                continue
            if line.startswith(other_expected):
                return False
    return found

def valid_levels(days):
    levels = []
    for d in days:
        try:
            levels.append(float(d["level_ft"]))
        except Exception:
            continue
    return levels

def level_in_range(dam_name, days):
    low, high = LEVEL_RANGE_FT[dam_name]
    levels = valid_levels(days)
    return bool(levels) and all(low < level < high for level in levels)

def data_correct(dam_name, days, body="", search_name=""):
    if not valid_levels(days):
        return False
    if exact_header_matches(dam_name, search_name, body):
        return level_in_range(dam_name, days)
    # Header lo dam peru kanapadakapothe (TGP dams), level range tho patu
    # aa dam ke unna release perlu chudali
    if dam_name in ("TGP SR-I", "TGP SR-II"):
        keys = " ".join(
            k.lower() for d in days for k in d["releases"].keys())
        return level_in_range(dam_name, days) and "bund" in keys
    return level_in_range(dam_name, days)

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
        time.sleep(1)
    return False

def open_data(driver):
    click_text(driver, "Submit", tries=3)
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
        time.sleep(1)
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
    time.sleep(1)
    wait_overlay(driver)

def type_search(driver, search_name):
    for attempt in range(3):
        box = find_search_box(driver)
        if not box:
            raise Exception("Search box ledhu")
        driver.execute_script("arguments[0].click();", box)
        time.sleep(1)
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
            time.sleep(0.15)
        time.sleep(1)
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

def get_dam(driver, dam_name, search_name, expected_days=0,
            prev_signature=None):
    type_search(driver, search_name)
    rows = []
    first_word = search_name.split()[0]
    for i in range(40):
        time.sleep(1)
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
    time.sleep(2)

    days = []
    body = ""
    stable = 0
    last_signature = None
    for click_try in range(2):
        click_text(driver, "Trend", tries=5)
        wait_overlay(driver)
        print(f"Trend click {click_try+1}/2", flush=True)

        for i in range(60):
            try:
                body = driver.find_element(By.TAG_NAME, "body").text
                days = parse_trend_dom(driver) or parse_trend(body)
            except Exception as e:
                print(f"Page maruthundhi, malli chusthunna: {str(e)[:60]}",
                      flush=True)
                time.sleep(1)
                continue
            if data_correct(dam_name, days, body, search_name):
                if prev_signature and \
                        days_signature(days) == prev_signature:
                    if i % 10 == 0:
                        print("Vachina data mundhu dam dhe, "
                              f"{dam_name} dhi kadhu, wait chesthunna...",
                              flush=True)
                    stable = 0
                elif len(days) >= expected_days:
                    print(f"Correct data vachindhi (click {click_try+1}, {i}s wait)",
                          flush=True)
                    print("Releases:", list(days[0]["releases"].keys())[:3],
                          flush=True)
                    return days
                else:
                    if days_signature(days) == last_signature:
                        stable += 1
                    else:
                        stable = 0
                        last_signature = days_signature(days)
                    if stable >= 5:
                        print(f"Dates takkuva ({len(days)}/{expected_days}), "
                              "table maratledhu, vachina dates "
                              "teesukuntunna", flush=True)
                        return days
            elif days and valid_levels(days):
                if i % 10 == 0:
                    print(f"Vachina data {dam_name} dhi kadhu, "
                          f"level {days[0].get('level_ft')}, "
                          f"releases: {list(days[0]['releases'].keys())[:2]}, "
                          "wait chesthunna...", flush=True)
                stable = 0
            if (click_try == 1 and i >= 10 and not valid_levels(days)
                    and "No Data Available" in body
                    and header_matches(dam_name, search_name, body)):
                print(f"{dam_name} ki ee dates lo No Data Available",
                      flush=True)
                return []
            time.sleep(1)
        print("60 seconds ayina data raledhu, "
              "Trend malli click chesthunna...", flush=True)

    if days and data_correct(dam_name, days, body, search_name) and \
            not (prev_signature and days_signature(days) == prev_signature):
        print(f"2 clicks ayyayi, vachina {len(days)} dates matrame, "
              "teesukuntunna", flush=True)
        return days
    print("DEBUG days:", days[:2], flush=True)
    lines = [l.strip() for l in body.split("\n") if l.strip()]
    print("DEBUG dam peru lines:", flush=True)
    for l in lines:
        low = l.lower()
        if any(name in low for name in EXPECTED.values()):
            print("  |", repr(l), flush=True)
    for i, line in enumerate(lines):
        if line.startswith("Reservoir Details"):
            print("DEBUG mundhu lines:", flush=True)
            for l in lines[max(0, i-10):i]:
                print("  |", repr(l), flush=True)
            print("DEBUG table lines:", flush=True)
            for l in lines[i:i+60]:
                print("  |", repr(l), flush=True)
            break
    raise Exception(f"{dam_name} correct data raledhu (pazha data ne undhi)")

def same_day(old, new):
    for key in ("level_ft", "storage_tmc", "inflow_cusecs", "outflow_cusecs"):
        if str(old.get(key, "")) != str(new.get(key, "")):
            return False
    return old.get("releases", {}) == new.get("releases", {})

def spike_dates(new_days):
    days = sorted(new_days,
                  key=lambda d: datetime.strptime(d["date"], "%d-%m-%Y"))
    bad = set()
    for i in range(1, len(days) - 1):
        try:
            prev = float(days[i - 1]["level_ft"])
            cur = float(days[i]["level_ft"])
            nxt = float(days[i + 1]["level_ft"])
        except Exception:
            continue
        if abs(prev - nxt) < 1 and abs(cur - prev) > 3 and abs(cur - nxt) > 3:
            bad.add(days[i]["date"])
            print(f"  SPIKE {days[i]['date']}: level {cur}, "
                  f"mundhu {prev}, venaka {nxt}, nammatledhu",
                  flush=True)
    return bad

def merge_days(result, dam_name, search_name, new_days,
               no_data_dates=None, allow_replace=True):
    old = result.get(dam_name, {}).get("days", [])
    by_date = {d["date"]: d for d in old}
    no_data = set(result.get(dam_name, {}).get("no_data", []))
    bad = spike_dates(new_days)

    for d in new_days:
        if d["date"] in bad:
            continue
        if not d.get("level_ft") or d["level_ft"] == "-":
            print(f"  LEVEL LEDHU {d['date']}: vadilesthunna", flush=True)
            continue
        no_data.discard(d["date"])
        pazhadhi = by_date.get(d["date"])
        if pazhadhi is None:
            if allow_replace:
                print(f"  KOTTHADHI {d['date']}: level {d.get('level_ft')}",
                      flush=True)
                by_date[d["date"]] = d
            else:
                print(f"  SUSPECT KOTTHADHI {d['date']}: level "
                      f"{d.get('level_ft')}, dates anni raledhu kabatti "
                      "pettatledhu", flush=True)
        elif same_day(pazhadhi, d):
            print(f"  MATCH {d['date']}: level {d.get('level_ft')}, "
                  "unna data ne unchutha", flush=True)
        elif not allow_replace:
            print(f"  SUSPECT {d['date']}: pazha level "
                  f"{pazhadhi.get('level_ft')} -> kottha level "
                  f"{d.get('level_ft')}, dates anni raledhu kabatti "
                  "marchatledhu", flush=True)
        else:
            print(f"  MATCH KALEDHU {d['date']}: pazha level "
                  f"{pazhadhi.get('level_ft')} -> kottha level "
                  f"{d.get('level_ft')}, kotthadhi peduthunna", flush=True)
            by_date[d["date"]] = d

    for date in (no_data_dates or []):
        pazhadhi = by_date.get(date)
        if pazhadhi and pazhadhi.get("level_ft") not in (None, "", "-"):
            print(f"  NO DATA {date}: pazha correct data undhi, "
                  "unchutha", flush=True)
            no_data.discard(date)
            continue
        if date in by_date:
            del by_date[date]
        print(f"  NO DATA AVAILABLE {date}", flush=True)
        no_data.add(date)

    days = sorted(by_date.values(),
                  key=lambda d: datetime.strptime(d["date"], "%d-%m-%Y"))
    result[dam_name] = {
        "search": search_name,
        "clicked": True,
        "days": days,
        "no_data": sorted(no_data,
                          key=lambda d: datetime.strptime(d, "%d-%m-%Y")),
    }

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
            time.sleep(30)
    print("5 sarlu try chesina page open kaledhu, ee window vadilesthunna",
          flush=True)
    return False

def scrape_window(driver, start, end, result, only_dams=None,
                  target_dates=None):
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
        print("Ee window lo check cheyyalsina dams levu, window skip",
              flush=True)
        return

    url = make_url(start.strftime("%Y%m%d"), end.strftime("%Y%m%d"))
    print(f"\n##### {start.date()} to {end.date()} #####", flush=True)
    print("URL:", url, flush=True)
    if not open_url(driver, url):
        return
    time.sleep(15)
    driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
    time.sleep(1)
    open_data(driver)

    if target_dates is None:
        target_dates = expected_dates(start + timedelta(days=1), end)
    expected_days = min(6, len(target_dates))
    prev_signature = None
    for dam_name in todo:
        search_name = DAMS[dam_name]
        print(f"\n=== {dam_name} ===", flush=True)
        days = None
        for attempt in range(3):
            try:
                days = get_dam(driver, dam_name, search_name,
                               expected_days,
                               prev_signature=prev_signature)
                break
            except Exception as e:
                print(f"ERROR attempt {attempt+1}/3:",
                      str(e)[:120], flush=True)
                wait_overlay(driver)
                if attempt == 2:
                    break
                if "Row dorakaledhu" in str(e):
                    # Page state poyindhi, site malli open cheyyali,
                    # lekapothe taruvatha dams ki kuda rows 0 vasthayi
                    print(f"{dam_name} rows 0, site malli open chesi "
                          "ade dam check chesthunna", flush=True)
                    if not open_url(driver, url):
                        break
                    time.sleep(15)
                    driver.find_element(
                        By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
                    time.sleep(1)
                    open_data(driver)
                else:
                    print(f"{dam_name} malli try chesthunna, "
                          "venakki velli click chestha", flush=True)
                    go_back(driver)
        if days is not None:
            if days:
                prev_signature = days_signature(days)
            days = [d for d in days if d["date"] in target_dates]
            if not days:
                from_date = DATA_FROM.get(dam_name)
                no_data_dates = [
                    d for d in target_dates
                    if not from_date
                    or datetime.strptime(d, "%d-%m-%Y") >= from_date
                ]
                merge_days(result, dam_name, search_name, [],
                           no_data_dates=no_data_dates,
                           allow_replace=True)
            else:
                got = {d["date"] for d in days}
                miss = [date for date in target_dates if date not in got]
                if miss:
                    print(f"  Gamanika: {', '.join(miss)} raledhu, "
                          "taruvatha check chestha", flush=True)
                dash_dates = [
                    d["date"] for d in days
                    if not d.get("level_ft") or d["level_ft"] == "-"
                ]
                if dash_dates:
                    print(f"  Level ledhu (No Data): "
                          f"{', '.join(dash_dates)}", flush=True)
                merge_days(result, dam_name, search_name, days,
                           no_data_dates=dash_dates,
                           allow_replace=True)
            print("Days:", len(days),
                  [(d["date"], d.get("level_ft")) for d in days], flush=True)
        if not go_back(driver):
            if not open_url(driver, url):
                return
            time.sleep(15)
            open_data(driver)

def fill_missing(driver, result, start, end, out_path):
    missing = print_missing(result, start, end, "Miss dates kosam vethakadam")
    if not missing:
        return
    for dam_name, miss in missing.items():
        for date_str in reversed(miss):
            have = {d["date"] for d in result.get(dam_name, {}).get("days", [])}
            no_data = set(result.get(dam_name, {}).get("no_data", []))
            if date_str in have or date_str in no_data:
                print(f"{dam_name} {date_str} mundhe vachindhi / No Data, skip",
                      flush=True)
                continue
            day = datetime.strptime(date_str, "%d-%m-%Y")
            print(f"\n--- {dam_name} {date_str} matrame check ---",
                  flush=True)
            scrape_window(driver, day - timedelta(days=6), day,
                          result, only_dams=[dam_name],
                          target_dates=[date_str])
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
    print_missing(result, start, end, "Start lo unna data batti")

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
