"""Shared paths and helpers. Every step reads and writes the same fixed file names,
so nothing ever has to be renamed by hand."""
import os
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT / "input"          # drop the raw Google Maps CSV here (any file name)
WORK_DIR = ROOT / "work"            # everything the pipeline creates
TEMPLATE_DIR = ROOT / "templates"

COMPANIES_CSV = WORK_DIR / "1_companies.csv"        # software companies + pin code, sorted by pin code
SCRAPED_CSV = WORK_DIR / "2_scraped_emails.csv"     # raw emails found on each website
TARGETS_CSV = WORK_DIR / "3_targets.csv"            # companies that have at least one valid email
RECIPIENTS_CSV = WORK_DIR / "3_recipients.csv"      # one row per email address to contact
DISCARDED_CSV = WORK_DIR / "3_discarded.csv"        # companies dropped, with the reason
SENT_LOG_CSV = WORK_DIR / "4_sent_log.csv"          # what was sent, replies, follow-ups

LOG_COLUMNS = [
    "Email", "Company_Name", "Email_Type", "Pin_Code", "Subject", "Message_ID",
    "Sent_At", "Status", "Error", "Replied", "Followup_Sent_At", "Followup_Status",
]


def ensure_dirs():
    for folder in (INPUT_DIR, WORK_DIR, TEMPLATE_DIR):
        folder.mkdir(exist_ok=True)


def load_env():
    """Read ROOT/.env (KEY=VALUE lines) into os.environ without any extra package."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def read_csv(path):
    # Everything as text so pin codes and phone numbers are never changed
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def write_csv(df, path):
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, path)  # never leaves a half-written file behind


def load_log():
    if SENT_LOG_CSV.exists() and SENT_LOG_CSV.stat().st_size:
        log = read_csv(SENT_LOG_CSV)
        for col in LOG_COLUMNS:
            if col not in log.columns:
                log[col] = ""
        return log[LOG_COLUMNS]
    return pd.DataFrame(columns=LOG_COLUMNS)


def clean_company_name(name):
    """'Acme Soft - A Software Company In Hyderabad' -> 'Acme Soft' (for the greeting)."""
    name = re.split(r"\s[-|–—]\s|\s*\|\s*", str(name or "").strip())[0]
    name = re.sub(r"\s*\(.*?\)", "", name).strip(" ,.-")
    return name or "your"


def load_template(name):
    """templates/<name>.txt: first line 'Subject: ...', blank line, then the body."""
    text = (TEMPLATE_DIR / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    head, _, body = text.partition("\n\n")
    if not head.lower().startswith("subject:"):
        raise SystemExit(f"{name}: the first line must start with 'Subject:' followed by a blank line.")
    return head.split(":", 1)[1].strip(), body.strip()


def fill(text, **values):
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text
