# dams_daily.py - APWRIMS Daily Data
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

def find_search_box(driver):
    inputs = driver.find_elements(By.XPATH, "//input")
    for inp in inputs:
        try:
            if inp.is_displayed() and "Search" in (inp.get_attribute('placeholder') or ""):
                return inp
        except:
            pass
    for inp in reversed(inputs):
        if inp.is_displayed():
            return inp
    return None

def parse_page(body):
    def find(p):
        m = re.search(p, body, re.I)
        return m.group(1).replace(",", "") if m else None
    releases = {}
    for name, val in re.findall(r"\n(.+?)\s+([\d,]+) cusecs", body):
        if "Total" not in name and name.strip() not in ("Inflow", "Outflow"):
            releases[name.strip()] = float(val.replace(",", ""))
    return {
        "datetime": find(r"Reservoir Details as on : (.+)"),
        "level_ft": find(r"Current Level ([\d.]+) feet"),
        "storage_tmc": find(r"Current Storage ([\d.]+) T\.M\.C"),
        "inflow_cusecs": find(r"Total Inflow ([\d,]+) cusecs"),
        "outflow_cusecs": find(r"Total Outflow ([\d,]+) cusecs"),
        "releases": releases,
    }

def open_data(driver):
    click_text(driver, "Submit")
    time.sleep(8)
    wait_overlay(driver)
    click_text(driver, "DATA")
    time.sleep(6)
    wait_overlay(driver)

def get_dam(driver, dam_name, search_name):
    wait_overlay(driver)
    box = find_search_box(driver)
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
    name_cell = cells[1] if len(cells) > 1 else rows[row_index]
    candidates = []
    for el in name_cell.find_elements(By.XPATH, ".//*"):
        try:
            if el.is_displayed() and el.text.strip():
                candidates.append(el)
        except:
            pass
    target = min(candidates, key=lambda e: len(e.text.strip()))
    driver.execute_script("arguments[0].click();", target)
    print("Dam click chesanu:", target.text, flush=True)
    time.sleep(8)
    wait_overlay(driver)
    body = driver.find_element(By.TAG_NAME, "body").text
    return {"search": search_name, "clicked": True, **parse_page(body)}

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
        try:
            driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
            time.sleep(2)
        except:
            pass
        open_data(driver)

        for dam_name, search_name in DAMS.items():
            print(f"\n=== {dam_name} : search '{search_name}' ===", flush=True)
            for attempt in range(3):
                try:
                    result[dam_name] = get_dam(driver, dam_name, search_name)
                    print(result[dam_name]["level_ft"],
                          result[dam_name]["storage_tmc"], flush=True)
                    break
                except Exception as e:
                    print(f"Try {attempt+1} ERROR:", str(e)[:120], flush=True)
                    result[dam_name] = {"search": search_name, "clicked": False,
                                        "error": str(e)[:200]}
                    time.sleep(5)
                    wait_overlay(driver)
                    if not find_search_box(driver):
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
