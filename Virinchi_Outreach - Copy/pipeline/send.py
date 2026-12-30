"""Step 4: write each email from templates/email.txt and send it through Gmail.

Replaces generate_emai_content.py + send_emails.py. Every send is written to
work/4_sent_log.csv straight away, so running it again never emails the same
address twice and a crash loses nothing.
"""
import os
import random
import smtplib
import ssl
import time
from datetime import datetime
from email.message import EmailMessage
from email.utils import make_msgid

from .common import (LOG_COLUMNS, RECIPIENTS_CSV, SENT_LOG_CSV, clean_company_name, fill, load_env, load_log,
                     load_template, read_csv, write_csv)

SMTP_SERVER, SMTP_PORT = "smtp.gmail.com", 465
QUOTA_HINTS = ("5.4.5", "daily user sending", "quota", "rate limit")


def credentials(required=True):
    load_env()
    sender = os.environ.get("GMAIL_ADDRESS", "").strip()
    password = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()
    if required and not (sender and password):
        raise SystemExit("Missing GMAIL_ADDRESS / GMAIL_APP_PASSWORD. Copy .env.example to .env and fill it in.")
    return sender, password


def connect(sender, password):
    smtp = smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, context=ssl.create_default_context(), timeout=60)
    try:
        smtp.login(sender, password)
    except smtplib.SMTPAuthenticationError:
        raise SystemExit("Gmail refused the login. Use a Gmail *app password* (not the normal password) in .env.")
    return smtp


def build_message(sender, to, subject, body, in_reply_to=None):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, subject
    msg["Message-ID"] = make_msgid(domain=sender.split("@")[-1])
    if in_reply_to:  # makes Gmail show the follow-up inside the original conversation
        msg["In-Reply-To"] = msg["References"] = in_reply_to
    msg.set_content(body)
    return msg


def send_with_retry(smtp, msg, sender, password):
    """Send; reconnect once if Gmail dropped the connection. Returns the (possibly new) connection."""
    try:
        smtp.send_message(msg)
    except smtplib.SMTPServerDisconnected:
        smtp = connect(sender, password)
        smtp.send_message(msg)
    return smtp


def is_quota_error(exc):
    return any(hint in str(exc).lower() for hint in QUOTA_HINTS)


def run(limit=400, delay=4.0, dry_run=False, assume_yes=False):
    if not RECIPIENTS_CSV.exists():
        raise SystemExit("3_recipients.csv is missing. Run the build step first (python run.py build).")
    subject_tpl, body_tpl = load_template("email.txt")
    recipients = read_csv(RECIPIENTS_CSV)

    log = load_log()
    done = set(log.loc[log["Status"] == "sent", "Email"].str.lower())
    todo = recipients[~recipients["Email"].str.lower().isin(done)]
    batch = todo.head(limit) if limit else todo
    print(f"[4/4 send] {len(recipients)} recipients, {len(done)} already sent, {len(todo)} waiting; "
          f"this run: {len(batch)}")
    if batch.empty:
        return

    sender, password = credentials(required=not dry_run)
    if dry_run:
        first = batch.iloc[0]
        name = clean_company_name(first["Company_Name"])
        print("\n--- DRY RUN: nothing is sent. First email would be ---")
        print(f"To: {first['Email']}  ({first['Email_Type']})\nSubject: {fill(subject_tpl, company=name)}\n")
        print(fill(body_tpl, company=name))
        print("\n--- recipients (pin code, company, email, type) ---")
        for _, r in batch.head(15).iterrows():
            print(f"  {r['Pin_Code'] or '------'}  {r['Company_Name'][:40]:40}  {r['Email']}  [{r['Email_Type']}]")
        if len(batch) > 15:
            print(f"  ... and {len(batch) - 15} more")
        return

    if not assume_yes and input(f"Send {len(batch)} emails from {sender}? Type 'yes' to continue: ").strip().lower() != "yes":
        print("Cancelled. Nothing was sent.")
        return

    smtp = connect(sender, password)
    log = log.set_index("Email", drop=False)
    sent = failed = 0
    try:
        for n, (_, r) in enumerate(batch.iterrows(), 1):
            name = clean_company_name(r["Company_Name"])
            subject = fill(subject_tpl, company=name)
            msg = build_message(sender, r["Email"], subject, fill(body_tpl, company=name))
            entry = {"Email": r["Email"], "Company_Name": r["Company_Name"], "Email_Type": r["Email_Type"],
                     "Pin_Code": r["Pin_Code"], "Subject": subject, "Message_ID": msg["Message-ID"],
                     "Sent_At": datetime.now().astimezone().isoformat(timespec="seconds"),
                     "Status": "sent", "Error": "", "Replied": "", "Followup_Sent_At": "", "Followup_Status": ""}
            stop = False
            try:
                smtp = send_with_retry(smtp, msg, sender, password)
                sent += 1
            except Exception as exc:
                entry["Status"], entry["Error"] = "failed", str(exc)[:200]
                failed += 1
                stop = is_quota_error(exc)
            log.loc[r["Email"]] = [entry[c] for c in LOG_COLUMNS]
            write_csv(log.reset_index(drop=True), SENT_LOG_CSV)
            print(f"  [{n}/{len(batch)}] {entry['Status']:6} {r['Email']}  ({name})")
            if stop:
                print("Gmail's daily sending limit was reached. Run the same command again tomorrow.")
                break
            time.sleep(delay + random.uniform(0, 2))
    except KeyboardInterrupt:
        print("\nStopped. Everything sent so far is saved - run the same command again to continue.")
    finally:
        try:
            smtp.quit()
        except Exception:
            pass
    print(f"Done: {sent} sent, {failed} failed. Log: {SENT_LOG_CSV.name}")
