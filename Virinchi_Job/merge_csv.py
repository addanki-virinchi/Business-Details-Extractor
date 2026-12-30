"""Add the scraped emails to the company list (Website = Original_URL)."""
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
COMPANIES_CSV = BASE_DIR / "Virinchi_Hyderabad_with_pincode.csv"
EMAILS_CSV = BASE_DIR / "Virinchi_Hyderabad_emails.csv"
OUTPUT_CSV = BASE_DIR / "Virinchi_Hyderabad_merged.csv"


def read(path):
    # Read everything as text so pin codes and phone numbers stay unchanged
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


companies = read(COMPANIES_CSV)
emails = read(EMAILS_CSV)

companies["_key"] = companies["Website"].str.strip()
emails["_key"] = emails["Original_URL"].str.strip()
emails = emails.drop_duplicates("_key", keep="last")

# Left join: every company is kept, even if it has no match
merged = companies.merge(emails, on="_key", how="left", validate="many_to_one")
matched = merged["Original_URL"].notna().sum()

merged = merged.drop(columns=["_key", "Original_URL"]).fillna("")
merged.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")

has_email = (~merged["Emails"].isin(["", "None", "Error"])).sum()
print(f"Companies: {len(companies)}")
print(f"Matched a website: {matched}")
print(f"With an email: {has_email}")
print(f"Saved to {OUTPUT_CSV}")
