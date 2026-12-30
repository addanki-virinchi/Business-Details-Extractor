from __future__ import annotations

import argparse
import csv
import os
import re
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Iterable, List, Tuple

import pandas as pd


DEFAULT_INPUT = Path("Emails_need_to_be.csv")
DEFAULT_LOG = Path("sent_log.csv")
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 465

EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}")

PRIORITY_BUCKETS = [
    # Best targets for job/contract inquiries.
    re.compile(r"(hr|humanresources|talent|recruit|hiring|career|jobs|people|staff|join|work)"),
    # General inboxes.
    re.compile(r"(info|contact|hello|admin|office|support)"),
    # Business development / sales (least ideal but still valid).
    re.compile(r"(sales|business|marketing|partners|bd)"),
]


def parse_emails(raw: str | float) -> List[str]:
    if raw is None:
        return []
    if isinstance(raw, float) and pd.isna(raw):
        return []
    found = EMAIL_REGEX.findall(str(raw))
    cleaned: List[str] = []
    for email in found:
        cleaned.append(email.strip())
    # Deduplicate while preserving order.
    seen = set()
    result = []
    for email in cleaned:
        key = email.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(email)
    return result


def score_email(email: str) -> Tuple[int, int]:
    lower = email.lower()
    for i, pattern in enumerate(PRIORITY_BUCKETS):
        if pattern.search(lower):
            return (i, len(email))
    return (len(PRIORITY_BUCKETS), len(email))


def choose_best_email(emails: Iterable[str]) -> str | None:
    emails = list(emails)
    if not emails:
        return None
    # Sort by bucket priority then shorter length as a tie-breaker.
    return sorted(emails, key=score_email)[0]


def select_email(row: dict) -> str | None:
    selected = str(row.get("Selected_Email", "") or "").strip()
    if selected:
        return selected
    all_emails = parse_emails(row.get("All_Emails", ""))
    if not all_emails:
        all_emails = parse_emails(row.get("Emails", ""))
    return choose_best_email(all_emails)


def build_message(sender: str, recipient: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)
    return msg


def load_rows(input_path: Path) -> List[dict]:
    df = pd.read_csv(input_path)
    return df.to_dict(orient="records")


def write_log_header(writer: csv.DictWriter) -> None:
    writer.writeheader()


def main() -> None:
    parser = argparse.ArgumentParser(description="Send cold emails from output_contact.csv.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Input CSV file.")
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG, help="Log CSV file.")
    parser.add_argument("--dry-run", action="store_true", help="Do not send emails; only log.")
    parser.add_argument("--limit", type=int, default=0, help="Send only the first N rows.")
    parser.add_argument("--from-email", dest="from_email", default="", help="Override sender email.")
    args = parser.parse_args()

    if not args.input.exists():
        raise SystemExit(f"Missing input file: {args.input}")

    sender = (args.from_email or os.environ.get("GMAIL_ADDRESS", "")).strip()
    password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()

    if not args.dry_run:
        if not sender:
            raise SystemExit("Missing sender email. Set GMAIL_ADDRESS or use --from-email.")
        if not password:
            raise SystemExit("Missing Gmail app password. Set GMAIL_APP_PASSWORD.")

    rows = load_rows(args.input)
    if args.limit and args.limit > 0:
        rows = rows[: args.limit]

    log_fields = [
        "Company_Name",
        "Selected_Email",
        "Email_Subject",
        "Sent",
        "Resume_Attached",
        "Timestamp",
        "Error",
    ]

    smtp = None
    if not args.dry_run:
        context = ssl.create_default_context()
        smtp = smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, context=context)
        smtp.login(sender, password)

    with args.log.open("w", newline="", encoding="utf-8") as log_file:
        writer = csv.DictWriter(log_file, fieldnames=log_fields)
        write_log_header(writer)

        for row in rows:
            company = str(row.get("Company_Name", "") or "").strip()
            subject = str(row.get("Email_Subject", "") or "").strip()
            body = str(row.get("Email_Body", "") or "").strip()
            selected_email = select_email(row)
            timestamp = datetime.now().astimezone().isoformat(timespec="seconds")

            if not selected_email:
                writer.writerow(
                    {
                        "Company_Name": company,
                        "Selected_Email": "",
                        "Email_Subject": subject,
                        "Sent": "no",
                        "Resume_Attached": "no",
                        "Timestamp": timestamp,
                        "Error": "No email found",
                    }
                )
                continue

            if not subject or not body:
                writer.writerow(
                    {
                        "Company_Name": company,
                        "Selected_Email": selected_email,
                        "Email_Subject": subject,
                        "Sent": "no",
                        "Resume_Attached": "no",
                        "Timestamp": timestamp,
                        "Error": "Missing subject or body",
                    }
                )
                continue

            if args.dry_run:
                writer.writerow(
                    {
                        "Company_Name": company,
                        "Selected_Email": selected_email,
                        "Email_Subject": subject,
                        "Sent": "dry_run",
                        "Resume_Attached": "no",
                        "Timestamp": timestamp,
                        "Error": "Dry run - not sent",
                    }
                )
                continue

            try:
                msg = build_message(sender, selected_email, subject, body)
                smtp.send_message(msg)
                writer.writerow(
                    {
                        "Company_Name": company,
                        "Selected_Email": selected_email,
                        "Email_Subject": subject,
                        "Sent": "yes",
                        "Resume_Attached": "no",
                        "Timestamp": timestamp,
                        "Error": "",
                    }
                )
            except Exception as exc:
                writer.writerow(
                    {
                        "Company_Name": company,
                        "Selected_Email": selected_email,
                        "Email_Subject": subject,
                        "Sent": "no",
                        "Resume_Attached": "no",
                        "Timestamp": timestamp,
                        "Error": str(exc),
                    }
                )

    if smtp is not None:
        smtp.quit()

    print(f"Wrote log to {args.log}")


if __name__ == "__main__":
    main()
