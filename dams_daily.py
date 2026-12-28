# dams_daily.py - APWRIMS Daily, 7 days trend, fast
import time, os, json, re
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys

END_DATE = os.environ.get("END_DATE", datetime.now().strftime("%Y%m%d"))
START_DATE = os.environ.get("START_DATE", "20260601")

URL = (
    "https://apwrims.ap.gov.in/gis/reservoir"
    "?mainGeoportal__viewType=reservoir"
    "&mainGeoportal__hierarchyType=admin"
    "&mainGeoportal__hierarchyId=RESERVOIR_GIS_ADMIN_NEW"
    "&mainGeoportal__applicationName=reservoir"
    "&mainGeoportal__location=AP%23%236f86292b-dd9a-4987-bb8f-c3940263b349"
    "&mainGeoportal__lUUID=6f86292b-dd9a-4987-bb8f-c3940263b349"
    "&mainGeoportal__timestep=DAILY"
    f"&mainGeoportal__startDate={START_DATE}"
    f"&mainGeoportal__endDate={END_DATE}"
    "&mainGeoportal__pType=STATE"
    "&mainGeoportal__cType=RESERVOIR"
)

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
    "TGP SR-I": "Subsidiary",
    "TGP SR-II": "Subsidiary",
}
# Subsidiary search chesthe paina SR-II, kinda SR-I vasthundhi
ROW_INDEX = {"TGP SR-I": 1, "TGP SR-II": 0}

# Trend releases lo ee peru unte ne aa dam data correct ani ardham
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
    "TGP SR-I": "subsidiary reservoir -i-",
    "TGP SR-II": "subsidiary reservoir -ii-",
}

def wait_overlay(driver):
    for _ in range(30):
        overlays = driver.find_elements(By.CSS_SELECTOR, ".ngx-overlay")
        if not any(o.is_displayed() for o in overlays):
            return
        time.sleep(1)

def click_text(driver, text):
    for _ in range(20):
        for b in driver.find_elements(By.XPATH, f"//*[contains(text(),'{text}')]"):
            try:
                if b.is_displayed():
                    driver.execute_script("arguments[0].click();", b)
                    print(f"Clicked: {text}", flush=True)
                    return True
            except:
                pass
        time.sleep(2)
    print(f"Click dorakaledhu: {text}", flush=True)
    return False

def parse_trend(body):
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

def data_correct(dam_name, days):
    # releases lo ee dam pere undha ledha chusthundhi
    # pazha dam data aithe peru match avvadu, wait chesthundhi
    if not days:
        return False
    expected = EXPECTED[dam_name]
    for day in days:
        keys = " ".join(day["releases"].keys()).lower()
        if expected in keys:
            return True
    # Veligallu ki releases empty ga ravochu, appudu level undha chalu
    if dam_name == "Veligallu" and all(not d["releases"] for d in days):
        return bool(days[0].get("level_ft"))
    return False

def find_search_box(driver):
    for inp in driver.find_elements(By.XPATH, "//input"):
        try:
            if inp.is_displayed() and "Search" in (inp.get_attribute('placeholder') or ""):
                return inp
        except:
            pass
    return None

def wait_search_box(driver):
    for _ in range(20):
        if find_search_box(driver):
            return True
        time.sleep(1)
    return False

def open_data(driver):
    click_text(driver, "Submit")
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
            except:
                pass
        time.sleep(1)
    print("Andhra Pradesh dorakaledhu, DATA click chesthunna", flush=True)
    click_text(driver, "DATA")
    wait_overlay(driver)
    return wait_search_box(driver)

def pick_row(driver, dam_name, rows):
    # Subsidiary aithe row text lo -II / -I chusi select chesthundhi
    if dam_name in ("TGP SR-I", "TGP SR-II"):
        pattern = r"-\s*II\b" if dam_name == "TGP SR-II" else r"-\s*I(?!I)"
        for r in rows:
            if re.search(pattern, r.text):
                print("Row text:", r.text.replace("\n", " | ")[:120], flush=True)
                return r
        print("Row text lo I/II dorakaledhu, index vaduthunna", flush=True)
    return rows[ROW_INDEX.get(dam_name, 0)]

def get_dam(driver, dam_name, search_name):
    box = find_search_box(driver)
    if not box:
        raise Exception("Search box ledhu")
    driver.execute_script("arguments[0].click();", box)
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(Keys.DELETE)
    box.clear()
    box.send_keys(search_name)

    rows = []
    for _ in range(20):
        time.sleep(1)
        wait_overlay(driver)
        rows = driver.find_elements(By.XPATH, f"//tr[contains(.,'{search_name}')]")
        if len(rows) > ROW_INDEX.get(dam_name, 0):
            break
    print(f"Rows: {len(rows)}", flush=True)
    if len(rows) <= ROW_INDEX.get(dam_name, 0):
        raise Exception("Row dorakaledhu")
    row = pick_row(driver, dam_name, rows)
    cells = row.find_elements(By.TAG_NAME, 'td')
    candidates = []
    for el in cells[1].find_elements(By.XPATH, ".//*"):
        try:
            if el.is_displayed() and el.text.strip():
                candidates.append(el)
        except:
            pass
    target = min(candidates, key=lambda e: len(e.text.strip()))
    print("Click chesthunna:", target.text, flush=True)
    driver.execute_script("arguments[0].click();", target)
    wait_overlay(driver)
    time.sleep(2)

    click_text(driver, "Trend")
    wait_overlay(driver)

    # Ikkade main fix: correct dam data vache varaku wait
    for i in range(30):
        body = driver.find_element(By.TAG_NAME, "body").text
        days = parse_trend(body)
        if data_correct(dam_name, days):
            print(f"Correct data vachindhi ({i}s wait)", flush=True)
            return {"search": search_name, "clicked": True, "days": days}
        if i % 5 == 4:
            print("Inka pazha data undhi, wait chesthunna...", flush=True)
        time.sleep(1)
    raise Exception(f"{dam_name} correct data raledhu (pazha data ne undhi)")

def main():
    start = time.time()
    print("URL:", URL, flush=True)
    opt = Options()
    opt.add_argument("--headless=new")
    opt.add_argument("--no-sandbox")
    opt.add_argument("--disable-dev-shm-usage")
    opt.add_argument("--window-size=1920,1080")
    opt.add_argument("--disable-gpu")
    opt.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
    driver = webdriver.Chrome(options=opt)
    result = {}
    try:
        driver.get(URL)
        time.sleep(15)
        driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        time.sleep(1)
        open_data(driver)

        for dam_name, search_name in DAMS.items():
            print(f"\n=== {dam_name} [{time.time()-start:.0f}s] ===", flush=True)
            for attempt in range(3):
                try:
                    result[dam_name] = get_dam(driver, dam_name, search_name)
                    print("Days:", len(result[dam_name]["days"]), flush=True)
                    break
                except Exception as e:
                    print(f"Try {attempt+1} ERROR:", str(e)[:120], flush=True)
                    result[dam_name] = {"search": search_name, "clicked": False,
                                        "error": str(e)[:200]}
                    wait_overlay(driver)
                    go_back(driver)
            if not go_back(driver):
                driver.get(URL)
                time.sleep(15)
                open_data(driver)
    finally:
        driver.quit()

    with open('apwrims_daily.json', 'w', encoding='utf-8') as f:
        json.dump({"end_date": END_DATE, "dams": result}, f, indent=2)
    print(f"\nSaved. TOTAL: {time.time()-start:.0f}s", flush=True)

if __name__ == "__main__":
    main()
