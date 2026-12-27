import json, os, re, time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

END_DATE = os.environ.get("END_DATE", "20261227")
URL = (
    "https://apwrims.ap.gov.in/gis/reservoir"
    "?mainGeoportal__viewType=reservoir"
    "&mainGeoportal__hierarchyType=admin"
    "&mainGeoportal__hierarchyId=RESERVOIR_GIS_ADMIN_NEW"
    "&mainGeoportal__applicationName=reservoir"
    "&mainGeoportal__location=AP%23%236f86292b-dd9a-4987-bb8f-c3940263b349"
    "&mainGeoportal__lUUID=6f86292b-dd9a-4987-bb8f-c3940263b349"
    "&mainGeoportal__timestep=DAILY"
    "&mainGeoportal__startDate=20260601"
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

def parse_page(body):
    def find(p):
        m = re.search(p, body, re.I)
        return m.group(1).replace(",", "") if m else None
    releases = {}
    for name, val in re.findall(r"\n(.+?)\s+([\d,]+) cusecs", body):
        if "Total" not in name:
            releases[name.strip()] = float(val.replace(",", ""))
    return {
        "datetime": find(r"Reservoir Details as on : (.+)"),
        "level_ft": find(r"Current Level ([\d.]+) feet"),
        "storage_tmc": find(r"Current Storage ([\d.]+) T\.M\.C"),
        "inflow_cusecs": find(r"Total Inflow ([\d,]+) cusecs"),
        "outflow_cusecs": find(r"Total Outflow ([\d,]+) cusecs"),
        "releases": releases,
    }

def find_search(driver):
    for _ in range(18):
        inputs = driver.find_elements(By.TAG_NAME, "input")
        for el in inputs:
            ph = (el.get_attribute("placeholder") or "").lower()
            if "search" in ph and el.is_displayed():
                return el
        time.sleep(5)
    print("Inputs:", driver.execute_script("""
        return [...document.querySelectorAll('input')]
            .map(i => [i.placeholder, i.type, i.name, i.id].join('|'));
    """), flush=True)
    print(driver.find_element(By.TAG_NAME, "body").text[:1000], flush=True)
    raise Exception("Search box dorakaledhu")

opts = Options()
opts.add_argument("--headless=new")
opts.add_argument("--no-sandbox")
opts.add_argument("--disable-dev-shm-usage")
opts.add_argument("--window-size=1600,1200")
driver = webdriver.Chrome(options=opts)
result = {}

try:
    driver.get(URL)
    print("Title:", driver.title, flush=True)
    find_search(driver)
    print("Search box dorikindi", flush=True)
    time.sleep(3)

    for dam_name, search_name in DAMS.items():
        print(f"=== {dam_name} ===", flush=True)
        try:
            search = find_search(driver)
            search.click()
            search.send_keys(Keys.CONTROL, "a")
            search.send_keys(Keys.DELETE)
            search.send_keys(search_name)
            time.sleep(3)

            row_index = ROW_INDEX.get(dam_name, 0)
            clicked = driver.execute_script("""
                const rows = [...document.querySelectorAll('tbody tr')]
                    .filter(r => r.innerText.trim() &&
                            !r.innerText.includes('No Data'));
                const row = rows[arguments[0]];
                if (!row) return false;
                (row.querySelector('a') || row.cells[1] || row).click();
                return true;
            """, row_index)
            print("Clicked:", clicked, flush=True)
            time.sleep(4)

            body = driver.find_element(By.TAG_NAME, "body").text
            result[dam_name] = {"search": search_name, "clicked": clicked,
                                **parse_page(body)}
            print(result[dam_name]["level_ft"],
                  result[dam_name]["storage_tmc"], flush=True)
        except Exception as e:
            print("ERROR", dam_name, e, flush=True)
            result[dam_name] = {"search": search_name, "clicked": False,
                                "error": str(e)}
finally:
    driver.quit()

with open("apwrims_daily.json", "w") as f:
    json.dump({"end_date": END_DATE, "dams": result}, f, indent=2)
print("Done")
