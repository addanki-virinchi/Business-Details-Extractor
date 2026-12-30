"""Step 5: follow up with everyone who has not replied - a short note, not the documents again.

For each email sent at least N days ago that has no follow-up yet, the Gmail inbox is
checked for a reply (from that address or from anyone at the same company domain).
Replied -> marked and skipped. No reply -> a short follow-up is sent inside the same
Gmail conversation. Nothing has to be renamed: the state lives in work/4_sent_log.csv.
"""
import imaplib
import random
import time
from datetime import datetime, timedelta
from email.parser import BytesHeaderParser
from email.utils import getaddresses

from .common import SENT_LOG_CSV, clean_company_name, fill, load_log, load_template, write_csv
from .send import build_message, connect, credentials, is_quota_error, send_with_retry

IMAP_SERVER = "imap.gmail.com"
FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.in", "outlook.com", "hotmail.com",
             "live.com", "rediffmail.com", "icloud.com", "proton.me", "protonmail.com", "aol.com"}


def domain_of(address):
    return address.rsplit("@", 1)[-1].lower()


def senders_since(sender, password, since):
    """Addresses that wrote to the inbox since `since` (one search, headers only)."""
    imap = imaplib.IMAP4_SSL(IMAP_SERVER)
    try:
        imap.login(sender, password)
    except imaplib.IMAP4.error:
        raise SystemExit("Gmail refused the IMAP login. Check the app password, and that IMAP is enabled in Gmail settings.")
    imap.select("INBOX", readonly=True)
    _, data = imap.search(None, "SINCE", since.strftime("%d-%b-%Y"))
    ids = data[0].split()
    parser, found = BytesHeaderParser(), set()
    for i in range(0, len(ids), 200):
        chunk = b",".join(ids[i:i + 200])
        _, parts = imap.fetch(chunk, "(BODY.PEEK[HEADER.FIELDS (FROM)])")
        for part in parts:
            if isinstance(part, tuple):
                for _, address in getaddresses(parser.parsebytes(part[1]).get_all("From", [])):
                    if address:
                        found.add(address.lower())
    imap.logout()
    return found


def run(days=3, limit=400, delay=4.0, dry_run=False, assume_yes=False):
    log = load_log()
    sent = log[log["Status"] == "sent"].copy()
    if sent.empty:
        raise SystemExit("Nothing has been sent yet, so there is nobody to follow up with.")
    subject_tpl, body_tpl = load_template("followup.txt")

    cutoff = datetime.now().astimezone() - timedelta(days=days)
    sent_at = sent["Sent_At"].map(datetime.fromisoformat)
    due = sent[(sent["Followup_Status"] == "") & (sent_at <= cutoff)]
    waiting = ((sent["Followup_Status"] == "") & (sent_at > cutoff)).sum()
    print(f"[follow-up] {len(sent)} emails sent, {len(due)} older than {days} days without a follow-up, "
          f"{waiting} too recent")
    if due.empty:
        return

    sender, password = credentials(required=not dry_run)
    replied_from = None
    if sender and password:
        print("            checking the inbox for replies ...")
        earliest = min(sent_at[due.index]) - timedelta(days=1)
        replied_from = senders_since(sender, password, earliest) - {sender.lower()}
    else:
        print("            (no Gmail login in .env: reply check skipped for this dry run)")

    log = log.set_index("Email", drop=False)
    replied_domains = {domain_of(a) for a in (replied_from or ()) if domain_of(a) not in FREE_MAIL}
    to_send = []
    for _, r in due.iterrows():
        email = r["Email"]
        if replied_from is not None and (email.lower() in replied_from or
                                         (domain_of(email) not in FREE_MAIL and domain_of(email) in replied_domains)):
            log.loc[email, ["Replied", "Followup_Status"]] = ["yes", "replied"]
        else:
            to_send.append(r)
    if not dry_run:
        write_csv(log.reset_index(drop=True), SENT_LOG_CSV)
    replied = len(due) - len(to_send)
    batch = to_send[:limit] if limit else to_send
    print(f"            {replied} replied (skipped), {len(to_send)} need a follow-up, this run: {len(batch)}")
    if not batch:
        return

    if dry_run:
        r = batch[0]
        name = clean_company_name(r["Company_Name"])
        print("\n--- DRY RUN: nothing is sent. First follow-up would be ---")
        print(f"To: {r['Email']}\nSubject: {fill(subject_tpl, company=name, subject=r['Subject'])}\n")
        print(fill(body_tpl, company=name))
        return

    if not assume_yes and input(f"Send {len(batch)} follow-ups from {sender}? Type 'yes' to continue: ").strip().lower() != "yes":
        print("Cancelled. Nothing was sent.")
        return

    smtp = connect(sender, password)
    done = failed = 0
    try:
        for n, r in enumerate(batch, 1):
            name = clean_company_name(r["Company_Name"])
            subject = fill(subject_tpl, company=name, subject=r["Subject"])
            msg = build_message(sender, r["Email"], subject, fill(body_tpl, company=name),
                                in_reply_to=r["Message_ID"])
            stop = False
            try:
                smtp = send_with_retry(smtp, msg, sender, password)
                status, done = "sent", done + 1
                log.loc[r["Email"], ["Followup_Sent_At", "Followup_Status"]] = [
                    datetime.now().astimezone().isoformat(timespec="seconds"), "sent"]
            except Exception as exc:
                status, failed = "failed", failed + 1
                stop = is_quota_error(exc)
                log.loc[r["Email"], "Error"] = str(exc)[:200]
            write_csv(log.reset_index(drop=True), SENT_LOG_CSV)
            print(f"  [{n}/{len(batch)}] {status:6} {r['Email']}")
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
    print(f"Done: {done} follow-ups sent, {failed} failed.")
