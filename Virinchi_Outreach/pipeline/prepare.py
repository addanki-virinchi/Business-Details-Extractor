"""Step 1: raw Google Maps CSV -> software companies only, with a pin code, sorted by pin code."""
import io
import re
from pathlib import Path

import pandas as pd

from .common import COMPANIES_CSV, INPUT_DIR, write_csv

STORE_TYPE = "Software company"

# The scraper sometimes forgot the line break between two records, gluing the next
# record's Maps URL onto the last field of the previous one. Put the break back.
GLUED_RECORDS = re.compile(r'(?<=[^\n,"])(?=https://www\.google\.com/maps/place/)')
PINCODE = re.compile(r"\b[1-9]\d{5}\b")


def find_input(given=None):
    if given:
        return Path(given)
    files = sorted(INPUT_DIR.glob("*.csv"), key=lambda p: p.stat().st_mtime)
    if not files:
        raise SystemExit(f"No CSV found. Put the raw Google Maps CSV in:  {INPUT_DIR}")
    if len(files) > 1:
        print(f"Several CSVs in input/, using the newest: {files[-1].name}")
    return files[-1]


def read_raw(path):
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    text, repaired = GLUED_RECORDS.subn("\n", text)
    if repaired:
        print(f"Repaired {repaired} rows that were glued together in the raw file")
    return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, on_bad_lines="warn")


def extract_pincode(address):
    found = PINCODE.findall(str(address or ""))
    return found[-1] if found else ""


def run(input_csv=None):
    path = find_input(input_csv)
    df = read_raw(path)
    for col in ("Name", "Address", "Website", "Store_Type"):
        if col not in df.columns:
            raise SystemExit(f"{path.name} has no '{col}' column. Columns found: {list(df.columns)}")
    total = len(df)

    if "pin code" not in df.columns:
        df.insert(df.columns.get_loc("Address") + 1, "pin code", "")
    blank = df["pin code"].str.strip() == ""
    df.loc[blank, "pin code"] = df.loc[blank, "Address"].map(extract_pincode)

    df = df[df["Store_Type"].str.strip().str.lower() == STORE_TYPE.lower()]
    if "URL" in df.columns:
        df = df.drop_duplicates("URL")
    # Sort by pin code (companies without one go last), then by name
    df = df.assign(_blank=df["pin code"] == "", _name=df["Name"].str.lower())
    df = df.sort_values(["_blank", "pin code", "_name"]).drop(columns=["_blank", "_name"])

    write_csv(df, COMPANIES_CSV)
    sites = df["Website"].str.strip()
    print(f"[1/4 prepare] {path.name}: {total} rows -> {len(df)} software companies "
          f"({(df['pin code'] != '').sum()} with a pin code, "
          f"{(~sites.str.lower().isin(['', 'not found'])).sum()} with a website)")
    print(f"              saved {COMPANIES_CSV.name}")
    return df
