# dams_live.py - APWRIMS 12 Dams - App Live Matrame, Telegram Ledhu
import time
import re
import json
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys

URL = "https://apwrims.ap.gov.in/gis/apsw?mainGeoportal__location=Andhra%20Pradesh&mainGeoportal__hierarchyId=RESERVOIR_GIS_ADMIN&mainGeoportal__hierarchyType=admin&mainGeoportal__applicationName=apsw&mainGeoportal__viewType=apsw&mainGeoportal__uuid=all&mainGeoportal__sourceType=AWLR&mainGeoportal__sourceName=&mainGeoportal__locationLevel=State&mainGeoportal__sensorDetailView=No"

# App lo dam peru : APWRIMS lo search chese peru
DAMS = {
    "Pincha": "Pincha",
    "Gandikota": "Gandikota",
    "Buggavanka": "Buggavanka",
    "Veligallu": "Veligallu",
    "Chitravathi": "Chitravathi Balancing Reservoir-sw",
    "Mylavaram": "Mylavaram",
    "Brahmamsagar": "Brahmamsagar",
    "Brahmamsagar": "Brahmam Sagar Reservoir (SPVBR)",
    "Paidipalem": "Paidipalem",
    "Vamikonda Sagar": "Vamikond Sagar Reservoir-sw",
    "Sarvaraya Sagar": "Sarvaraja Sagar-sw",
    "TGP SR-I": "NTR TGP Subsidary Reservoir No.1-sw",
    "TGP SR-II": "Subsidiary Reservoir",
}

def open_site(driver):
    print("1. Site open...")
    driver.get(URL)
    time.sleep(20)
    try:
        driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        time.sleep(2)
    except:
        pass
    print("2. DATA click...")
    for _ in range(3):
        try:
            for b in driver.find_elements(By.XPATH, "//*[contains(text(),'DATA')]"):
                if b.is_displayed():
                    driver.execute_script("arguments[0].click();", b)
                    break
            break
        except:
            pass
        time.sleep(3)
    time.sleep(8)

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

def get_dam(driver, dam_name, search_name):
    print(f"\n3. Search {dam_name}...")
    search_box = find_search_box(driver)
    if not search_box:
        print(f"{dam_name}: Search box ledhu")
        return None
    search_box.click()
    search_box.send_keys(Keys.CONTROL, "a")
    search_box.send_keys(Keys.DELETE)
    search_box.clear()
    search_box.send_keys(search_name)
    time.sleep(8)

    rows = driver.find_elements(By.XPATH, f"//tr[contains(.,'{search_name}')]")
    print(f"{dam_name}: {len(rows)} rows vachayi")
    for tr in rows:
        cols = tr.find_elements(By.TAG_NAME, "td")
        texts = [c.text.strip() for c in cols]
        print("  Row:", texts)
        if len(cols) < 4:
            continue
        station, level, full_dt = texts[1], texts[2], texts[3]
        clean = re.sub(r'[^0-9.]', '', level)
        if not clean:
            continue
        level_m = float(clean)
        try:
            app_dt = datetime.strptime(full_dt, "%d/%m/%Y %H:%M:%S").strftime("%d-%m-%Y %I:%M %p")
        except:
            app_dt = full_dt
        return {
            "station": station,
            "level_m": f"{level_m:.3f}",
            "level_ft": f"{level_m * 3.28084:.3f}",
            "datetime": app_dt,
        }
    print(f"{dam_name}: Data dorakaledhu")
    return None

def main():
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
        open_site(driver)
        for dam_name, search_name in DAMS.items():
            try:
                data = get_dam(driver, dam_name, search_name)
                if data:
                    result[dam_name] = data
            except Exception as e:
                print(f"{dam_name} ERROR: {e}")
    finally:
        driver.quit()

    # Pazha Pincha app kuda pani cheyyadaniki Pincha data paina kuda peduthunnam
    live_data = dict(result.get("Pincha", {}))
    live_data["dams"] = result
    with open('apwrims_live.json', 'w', encoding='utf-8') as f:
        json.dump(live_data, f, indent=2)
    print(f"\nApp Live Updated: {len(result)}/12 dams")
    print(json.dumps(live_data, indent=2))

if __name__ == "__main__":
    main()
