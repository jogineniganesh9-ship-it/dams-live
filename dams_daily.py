# dams_daily.py - APWRIMS Daily, 7 days trend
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
ROW_INDEX = {"TGP SR-I": 1, "TGP SR-II": 0}

def wait_overlay(driver):
    for _ in range(12):
        overlays = driver.find_elements(By.CSS_SELECTOR, ".ngx-overlay")
        if not any(o.is_displayed() for o in overlays):
            return
        time.sleep(3)

def click_text(driver, text):
    for _ in range(8):
        for b in driver.find_elements(By.XPATH, f"//*[contains(text(),'{text}')]"):
            try:
                if b.is_displayed():
                    driver.execute_script("arguments[0].click();", b)
                    print(f"Clicked: {text}", flush=True)
                    return True
            except:
                pass
        time.sleep(5)
    print(f"Click dorakaledhu: {text}", flush=True)
    return False

def parse_trend(body):
    dates = []
    rows = {}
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

def open_data(driver):
    click_text(driver, "Submit")
    time.sleep(8)
    wait_overlay(driver)
    click_text(driver, "DATA")
    time.sleep(6)
    wait_overlay(driver)

def get_dam(driver, dam_name, search_name):
    box = None
    for inp in driver.find_elements(By.XPATH, "//input"):
        try:
            if inp.is_displayed() and "Search" in (inp.get_attribute('placeholder') or ""):
                box = inp
                break
        except:
            pass
    if not box:
        raise Exception("Search box ledhu")
    driver.execute_script("arguments[0].click();", box)
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(Keys.DELETE)
    box.clear()
    box.send_keys(search_name)
    time.sleep(8)
    wait_overlay(driver)

    rows = driver.find_elements(By.XPATH, f"//tr[contains(.,'{search_name}')]")
    print(f"Rows: {len(rows)}", flush=True)
    row_index = ROW_INDEX.get(dam_name, 0)
    if len(rows) <= row_index:
        raise Exception("Row dorakaledhu")
    cells = rows[row_index].find_elements(By.TAG_NAME, 'td')
    name_cell = cells[1]
    candidates = []
    for el in name_cell.find_elements(By.XPATH, ".//*"):
        try:
            if el.is_displayed() and el.text.strip():
                candidates.append(el)
        except:
            pass
    target = min(candidates, key=lambda e: len(e.text.strip()))
    print("Click chesthunna:", target.text, flush=True)
    driver.execute_script("arguments[0].click();", target)
    time.sleep(8)
    wait_overlay(driver)

    click_text(driver, "Trend")
    time.sleep(8)
    wait_overlay(driver)

    body = driver.find_element(By.TAG_NAME, "body").text
    days = parse_trend(body)
    if not days:
        print(body[:2000], flush=True)
        raise Exception("Trend data ledhu")
    return {"search": search_name, "clicked": True, "days": days}

def main():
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
        time.sleep(20)
        driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        time.sleep(2)
        open_data(driver)

        for dam_name, search_name in DAMS.items():
            print(f"\n=== {dam_name} : search '{search_name}' ===", flush=True)
            for attempt in range(3):
                try:
                    result[dam_name] = get_dam(driver, dam_name, search_name)
                    print("Days:", len(result[dam_name]["days"]),
                          result[dam_name]["days"][0], flush=True)
                    break
                except Exception as e:
                    print(f"Try {attempt+1} ERROR:", str(e)[:120], flush=True)
                    result[dam_name] = {"search": search_name, "clicked": False,
                                        "error": str(e)[:200]}
                    time.sleep(5)
                    wait_overlay(driver)
                    click_text(driver, "DATA")
                    time.sleep(6)
                    wait_overlay(driver)
            if not click_text(driver, "DATA"):
                driver.get(URL)
                time.sleep(20)
                open_data(driver)
            else:
                time.sleep(4)
                wait_overlay(driver)
    finally:
        driver.quit()

    with open('apwrims_daily.json', 'w', encoding='utf-8') as f:
        json.dump({"end_date": END_DATE, "dams": result}, f, indent=2)
    print("\nSaved apwrims_daily.json", flush=True)

if __name__ == "__main__":
    main()
