"""
Maps_v2.py - pass pincodes + search terms, get all Google Maps place URLs in a CSV.
Uses the same scraping logic that works in Maps_v1.py (plain uc.Chrome, click first
result, scroll the results panel), wrapped in loops over search terms x pincodes.
"""
import csv
import os
import time
from urllib.parse import quote

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# ---- EDIT THESE ----
PINCODES = [
    "410301", "410302", "410401", "410402", "410403", "410405",
    "410406", "410501", "410502", "410503", "410504", "410505",
    "410506", "410507", "410508", "410509", "410510", "410511",
    "410512", "410513", "410515", "410516", "410517",
    "411001", "411002", "411003", "411004", "411005", "411006",
    "411007", "411008", "411009", "411011", "411012", "411013",
    "411014", "411015", "411016", "411017", "411018", "411019",
    "411020", "411021", "411022", "411023", "411024", "411025",
    "411026", "411027", "411028", "411030", "411031", "411032",
    "411033", "411034", "411035", "411036", "411037", "411038",
    "411039", "411040", "411041", "411042", "411043", "411044",
    "411045", "411046", "411047", "411048", "411051", "411052",
    "411057", "411058", "411060", "411061", "411062",
    "412101", "412102", "412103", "412104", "412105", "412106",
    "412107", "412108", "412109", "412110", "412112", "412115",
    "412201", "412202", "412203", "412204", "412205", "412206",
    "412207", "412208", "412209", "412210", "412211", "412212",
    "412213", "412214", "412215", "412216", "412218",
    "413102", "413104", "413106", "413114", "413130", "413132",
    "413801", "413802"
]
SEARCH_TERMS = ["Software companies pune"]
OUTPUT_CSV = 'maps_urls.csv'
# --------------------

FIELDS = ['URL', 'Search_Term', 'Pincode', 'Search_Query']
PANEL_SELECTOR = "div.m6QErb.DxyBCb.kA9KIf.dS8AEf.ecceSd"  # same as Maps_v1.py
MAX_ATTEMPTS = 20


def scrape_one(driver, search_term, pincode):
    query = f"{search_term} {pincode}".strip()
    print(f"\nSearching: {query}")
    driver.get(f"https://www.google.com/maps/search/{quote(query)}")
    time.sleep(5)

    # Same as v1: click the first result so the results panel is ready
    try:
        WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.CLASS_NAME, "hfpxzc"))
        ).click()
    except Exception as e:
        print(f"No results / first result not clickable: {type(e).__name__}")
        return []
    time.sleep(3)

    urls = {}
    attempts = 0
    while attempts < MAX_ATTEMPTS:
        try:
            panel = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, PANEL_SELECTOR))
            )
            last_height = driver.execute_script("return arguments[0].scrollHeight", panel)

            for a in driver.find_elements(By.CSS_SELECTOR, "a[href*='maps/place']"):
                url = a.get_attribute('href')
                if url and url not in urls:
                    urls[url] = {'URL': url, 'Search_Term': search_term,
                                 'Pincode': pincode, 'Search_Query': query}

            driver.execute_script('arguments[0].scrollTop = arguments[0].scrollHeight', panel)
            time.sleep(2)
            new_height = driver.execute_script("return arguments[0].scrollHeight", panel)
            print(f"Scroll attempt {attempts + 1}, {len(urls)} unique URLs")

            attempts = attempts + 1 if new_height == last_height else 0

            # nudge up/down to trigger lazy loading
            driver.execute_script('arguments[0].scrollTop = arguments[0].scrollHeight - 100', panel)
            time.sleep(0.5)
            driver.execute_script('arguments[0].scrollTop = arguments[0].scrollHeight', panel)
        except Exception as e:
            print(f"Scroll error: {e}")
            attempts += 1
            time.sleep(1)

    return list(urls.values())


def save(rows, seen):
    new = [r for r in rows if r['URL'] not in seen]
    seen.update(r['URL'] for r in new)
    if not new:
        return 0
    exists = os.path.exists(OUTPUT_CSV)
    with open(OUTPUT_CSV, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if not exists:
            w.writeheader()
        w.writerows(new)
    return len(new)


def run(pincodes=PINCODES, search_terms=SEARCH_TERMS):
    seen = set()
    if os.path.exists(OUTPUT_CSV):
        with open(OUTPUT_CSV, newline='', encoding='utf-8') as f:
            seen = {r['URL'] for r in csv.DictReader(f)}

    all_rows = []
    for term in search_terms:
        for pin in pincodes:
            # fresh browser per search, like v1 (one driver per run)
            driver = uc.Chrome()
            try:
                rows = scrape_one(driver, term, pin)
            except Exception as e:
                print(f"Error for '{term} {pin}': {e}")
                rows = []
            finally:
                try:
                    driver.quit()
                except Exception:
                    pass
            added = save(rows, seen)
            all_rows.extend(rows)
            print(f"'{term} {pin}': {len(rows)} found, {added} new saved to {OUTPUT_CSV}")
    print(f"\nDone. {len(all_rows)} URLs found in total. Output: {OUTPUT_CSV}")
    return all_rows


if __name__ == "__main__":
    run()
