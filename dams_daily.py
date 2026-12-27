# dams_daily.py - APWRIMS Daily Data Test
import time
import os
import json
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys

# Date ivvakapothe eeroju date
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

# App peru : Search lo kotte peru - tarvatha marchukondi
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

def click_text(driver, text):
    for b in driver.find_elements(By.XPATH, f"//*[contains(text(),'{text}')]"):
        try:
            if b.is_displayed():
                driver.execute_script("arguments[0].click();", b)
                print(f"Clicked: {text}")
                return True
        except:
            pass
    print(f"Click dorakaledhu: {text}")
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

def main():
    print("URL:", URL)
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

        click_text(driver, "Submit")
        time.sleep(10)
        click_text(driver, "DATA")
        time.sleep(8)

        for dam_name, search_name in DAMS.items():
            print(f"\n=== {dam_name} : search '{search_name}' ===")
            try:
                box = find_search_box(driver)
                if not box:
                    print("Search box ledhu")
                    continue
                box.click()
                box.send_keys(Keys.CONTROL, "a")
                box.send_keys(Keys.DELETE)
                box.clear()
                box.send_keys(search_name)
                time.sleep(8)

                rows = driver.find_elements(By.XPATH, f"//tr[contains(.,'{search_name}')]")
                print(f"Rows: {len(rows)}")
                for tr in rows[:5]:
                    print(" Row:", [c.text.strip() for c in tr.find_elements(By.TAG_NAME, 'td')])

                # Reservoir name click
                clicked = False
                for el in driver.find_elements(By.XPATH, f"//*[contains(text(),'{search_name}')]"):
                    try:
                        if el.is_displayed() and el.tag_name not in ('input',):
                            driver.execute_script("arguments[0].click();", el)
                            clicked = True
                            print("Dam click chesanu:", el.text)
                            break
                    except:
                        pass
                time.sleep(8)

                body = driver.find_element(By.TAG_NAME, "body").text
                print(body[:3000])
                result[dam_name] = {"search": search_name, "clicked": clicked, "page_text": body[:5000]}

                # Malli DATA ki velladaniki page reload
                driver.get(URL)
                time.sleep(15)
                click_text(driver, "Submit")
                time.sleep(8)
                click_text(driver, "DATA")
                time.sleep(8)
            except Exception as e:
                print(dam_name, "ERROR:", e)
    finally:
        driver.quit()

    with open('apwrims_daily.json', 'w', encoding='utf-8') as f:
        json.dump({"end_date": END_DATE, "dams": result}, f, indent=2)
    print("\nSaved apwrims_daily.json")

if __name__ == "__main__":
    main()
