import argparse
import csv
import os
import queue
import re
import shutil
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options

# -----------------------------
# CONFIG
# -----------------------------

BASE_DIR = Path(__file__).resolve().parent
INPUT_CSV = BASE_DIR / "Virinchi_Hyderabad_with_pincode.csv"
OUTPUT_CSV = BASE_DIR / "Virinchi_Hyderabad_emails.csv"

WORKERS = 4             # parallel Chrome windows (lower it if the PC gets slow)
PAGE_LOAD_TIMEOUT = 40  # max seconds to load a page
PAGE_SETTLE = 3         # seconds to stay on every page before reading it
EMAIL_WAIT = 7          # max extra seconds for JavaScript to show an email

FIELDS = ["Original_URL", "Emails", "Career_Page_URL", "Contact_Page_URL"]

EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
# Things that look like emails but are not (image names, tracking IDs, placeholders)
JUNK_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".css", ".js")
JUNK_DOMAINS = ("example.com", "domain.com", "yourdomain.com", "company.com", "sentry.io", "sentry.wixpress.com",
                "sentry-next.wixpress.com")

# One call to the browser instead of two calls per link
LINKS_JS = """
return Array.from(document.querySelectorAll('a[href]'), a =>
    [(a.innerText || a.textContent || '').trim().toLowerCase(), String(a.href)]);
"""

driver_lock = threading.Lock()
drivers = set()


# -----------------------------
# BROWSER
# -----------------------------

def create_driver():
    options = Options()
    options.page_load_strategy = "eager"  # don't wait for images, ads, etc.
    options.add_argument("--window-size=1200,800")
    options.add_argument("--disable-blink-features=AutomationControlled")
    # Stop Chrome from slowing down windows that are hidden behind others
    options.add_argument("--disable-background-timer-throttling")
    options.add_argument("--disable-backgrounding-occluded-windows")
    options.add_argument("--disable-renderer-backgrounding")
    options.add_experimental_option("prefs", {
        "profile.managed_default_content_settings.images": 2,
        "profile.default_content_setting_values.notifications": 2,
    })

    with driver_lock:
        driver = webdriver.Chrome(options=options)
        drivers.add(driver)
    driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
    driver.set_script_timeout(10)
    return driver


def close_driver(driver):
    with driver_lock:
        drivers.discard(driver)
    try:
        driver.quit()
    except Exception:
        pass


def is_alive(driver):
    try:
        driver.current_url
        return True
    except Exception:
        return False


def open_page(driver, url):
    driver.get("about:blank")  # never read the previous company's page by mistake
    try:
        driver.get(url)
    except TimeoutException:
        driver.execute_script("window.stop();")
        if driver.current_url == "about:blank":
            raise


# -----------------------------
# EXTRACTION
# -----------------------------

def extract_emails(html):
    emails = set()
    for email in EMAIL_PATTERN.findall(unquote(html or "")):
        email = email.strip(".").lower()
        if email.endswith(JUNK_SUFFIXES) or email.split("@")[-1] in JUNK_DOMAINS:
            continue
        emails.add(email)
    return sorted(emails)


def wait_for_emails(driver):
    """Let the page settle, scroll to the footer, then wait for an email."""
    time.sleep(PAGE_SETTLE)
    try:
        # Many sites load the footer (where emails live) only after scrolling
        driver.execute_script("if (document.body) window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1)
    except WebDriverException:
        pass
    end = time.time() + EMAIL_WAIT
    while True:
        emails = extract_emails(driver.page_source)
        if emails or time.time() >= end:
            return emails
        time.sleep(0.5)


def pick_contact_url(base_url, links):
    base_host = urlparse(base_url).netloc.lower().removeprefix("www.")
    other_site = None

    for text, href in links:
        if not href.lower().startswith("http"):
            continue
        if not ("contact" in href.lower()
                or any(k in text for k in ("contact", "get in touch", "reach us", "write to"))):
            continue
        if urlparse(href).netloc.lower().endswith(base_host):
            return href
        other_site = other_site or href

    return other_site or urljoin(base_url, "/contact")


def pick_career_url(links):
    for text, href in links:
        if href.lower().startswith("http") and ("career" in text or "career" in href.lower()):
            return href
    return "Not Found"


def scrape_site(driver, url):
    open_page(driver, url if "://" in url else f"http://{url}")
    home_url = driver.current_url

    emails = wait_for_emails(driver)
    # Read links now, so we never have to load the home page a second time
    links = driver.execute_script(LINKS_JS)
    career_url = pick_career_url(links)
    contact_url = "Not Found"

    if not emails:
        contact_url = pick_contact_url(home_url, links)
        try:
            open_page(driver, contact_url)
            emails = wait_for_emails(driver)
            if career_url == "Not Found":
                career_url = pick_career_url(driver.execute_script(LINKS_JS))
        except WebDriverException:
            pass  # keep what we got from the home page

    return {
        "Original_URL": url,
        "Emails": ", ".join(emails) if emails else "None",
        "Career_Page_URL": career_url,
        "Contact_Page_URL": contact_url,
    }


def worker(tasks, results, stop):
    driver = None
    while not stop.is_set():
        try:
            url = tasks.get_nowait()
        except queue.Empty:
            break

        try:
            if driver is None:
                driver = create_driver()
            row = scrape_site(driver, url)
        except Exception as e:
            row = dict.fromkeys(FIELDS, "Error")
            row["Original_URL"] = url
            message = (str(e).strip().splitlines() or [type(e).__name__])[0]
            print(f"Error on {url}: {message[:150]}")
            # Replace a crashed or closed window
            if driver is not None and not is_alive(driver):
                close_driver(driver)
                driver = None

        if not stop.is_set():
            results.put(row)

    if driver is not None:
        close_driver(driver)


# -----------------------------
# INPUT / OUTPUT
# -----------------------------

def load_done_urls(output_csv, redo_all=False):
    """Prepare the output file and return the URLs that are already finished.

    Only rows that have an email count as finished. "None" and "Error" rows are
    removed so those sites get visited again. A backup is made first.
    """
    kept = []
    if output_csv.exists() and output_csv.stat().st_size:
        old = pd.read_csv(output_csv, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        backup = output_csv.with_name(f"{output_csv.stem}_backup_{time.strftime('%Y%m%d_%H%M%S')}.csv")
        shutil.copy2(output_csv, backup)
        print(f"Backup of previous results: {backup.name}")
        if not redo_all:
            kept = old[~old["Emails"].isin(["None", "Error"])].to_dict("records")

    temp = output_csv.with_suffix(".tmp")
    with open(temp, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(kept)
    os.replace(temp, output_csv)

    return {row["Original_URL"] for row in kept}


def main():
    parser = argparse.ArgumentParser(description="Find emails and career pages on company websites.")
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--limit", type=int, help="only process this many sites (for testing)")
    parser.add_argument("--output", type=Path, default=OUTPUT_CSV)
    parser.add_argument("--all", action="store_true", help="visit every website again")
    args = parser.parse_args()

    websites = pd.read_csv(INPUT_CSV)["Website"].dropna().astype(str).str.strip()
    urls = [u for u in websites.unique() if u and u.lower() != "not found"]

    done = load_done_urls(args.output, args.all)
    pending = [u for u in urls if u not in done][:args.limit]
    print(f"{len(urls)} unique websites, {len(done)} already done, {len(pending)} to process")
    if not pending:
        return

    tasks, results, stop = queue.Queue(), queue.Queue(), threading.Event()
    for url in pending:
        tasks.put(url)

    threads = [threading.Thread(target=worker, args=(tasks, results, stop), daemon=True)
               for _ in range(min(args.workers, len(pending)))]

    start = time.time()
    count = 0
    try:
        with open(args.output, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            for t in threads:
                t.start()

            # Only this thread writes the file; every result is saved immediately
            while count < len(pending):
                try:
                    row = results.get(timeout=1)
                except queue.Empty:
                    if not any(t.is_alive() for t in threads) and results.empty():
                        break
                    continue

                writer.writerow(row)
                f.flush()
                count += 1

                eta = (time.time() - start) / count * (len(pending) - count) / 60
                print(f"[{count}/{len(pending)}] {row['Original_URL']} -> {row['Emails']} "
                      f"(about {eta:.0f} min left)")

        print(f"\nDone! {count} sites saved to {args.output}")
    except KeyboardInterrupt:
        print(f"\nStopped. {count} sites saved. Run again to continue.")
    except PermissionError:
        print(f"\nCannot write {args.output}. Close it in Excel and run again.")
    finally:
        stop.set()
        for driver in list(drivers):
            close_driver(driver)


if __name__ == "__main__":
    main()
