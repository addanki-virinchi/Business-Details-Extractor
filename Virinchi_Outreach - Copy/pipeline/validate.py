"""Step 3: keep only the emails worth contacting, and name each one by type.

Type (best first):   hr  >  person  >  info  >  support  >  sales
  hr       hr@, careers@, jobs@, talent@ ...   (best for a job enquiry)
  person   anything that is not a generic mailbox (john@, john.doe@, ceo@ ...)
  info     info@, contact@, hello@, enquiry@ ...
  support  support@, help@, care@ ...
  sales    sales@, marketing@, business@ ...
Dropped:   junk (noreply@, abuse@, privacy@, placeholders like your@email.com, image names ...)

By default hr, person and info are kept. Every kept address of a company gets the email.
"""
import re
import socket
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .common import (COMPANIES_CSV, DISCARDED_CSV, RECIPIENTS_CSV, SCRAPED_CSV, TARGETS_CSV,
                     read_csv, write_csv)

try:  # optional: a real MX lookup when dnspython is installed
    import dns.resolver
except ImportError:
    dns = None

PRIORITY = {"hr": 0, "person": 1, "info": 2, "support": 3, "sales": 4}
DEFAULT_KEEP = ("hr", "person", "info")

ROLE_WORDS = {
    "hr": {"hr", "hrd", "hrteam", "humanresources", "career", "careers", "job", "jobs", "recruit", "recruiter",
           "recruitment", "recruiting", "hiring", "talent", "talentacquisition", "people", "peopleops",
           "join", "joinus", "work", "workwithus", "resume", "resumes", "cv", "apply"},
    "info": {"info", "information", "contact", "contacts", "contactus", "hello", "hi", "hey", "enquiry",
             "enquiries", "inquiry", "inquiries", "query", "queries", "mail", "email", "office", "admin",
             "general", "connect", "reach", "reachus", "team", "ask", "talktous", "letstalk", "welcome",
             "corporate", "mailus", "write", "reception", "frontdesk", "india", "hyderabad", "hyd", "uk", "usa", "us", "global"},
    "support": {"support", "help", "helpdesk", "care", "wecare", "customercare", "customersupport",
                "service", "services", "servicedesk", "feedback", "assist", "techsupport", "itsupport",
                "myhelp", "contactsupport", "tallyservice", "refunds", "billing", "accounts", "orders", "payments",
                "payment", "payroll", "invoice", "invoices", "finance", "procurement", "vendor", "vendors"},
    "sales": {"sales", "sale", "marketing", "business", "bd", "bizdev", "partners", "partner", "partnership",
              "partnerships", "leads", "advertising", "ads", "growth", "sellwithus", "pr", "buy"},
    "junk": {"noreply", "norepl", "donotreply", "mailerdaemon", "postmaster", "webmaster", "abuse", "privacy",
             "legal", "security", "unsubscribe", "press", "media", "investor", "investors", "investorrelations", "ir",
             "compliance", "ethics", "reportfraud", "report", "grievance", "dpo", "gdpr", "copyright", "spam",
             "root", "test", "testing", "demo", "your", "you", "yourname", "youremail", "name", "firstname",
             "lastname", "user", "username", "someone", "example", "sample", "filler", "abc", "xyz",
             "john", "jane", "johndoe", "janedoe", "domain", "company", "yourcompany"},
}

PLACEHOLDER_DOMAINS = {
    "example.com", "example.org", "domain.com", "yourdomain.com", "company.com", "email.com", "test.com",
    "mysite.com", "yoursite.com", "website.com", "yourcompany.com", "companyname.com", "sentry.io",
    "sentry.wixpress.com", "sentry-next.wixpress.com", "wixpress.com", "godaddy.com", "gserviceaccount.com", "w3schools.com", "wordpress.com", "wordpress.org",
}
SUBSTRINGS = (("noreply", "junk"), ("donotreply", "junk"), ("careers", "hr"), ("recruit", "hr"), ("hiring", "hr"),
              ("support", "support"), ("helpdesk", "support"), ("sales", "sales"), ("marketing", "sales"),
              ("enquir", "info"), ("inquir", "info"))
FILE_TLDS = {"png", "jpg", "jpeg", "gif", "svg", "webp", "avif", "ico", "bmp", "tiff", "css", "js", "json",
             "woff", "woff2", "ttf", "eot", "mp4", "pdf", "html", "php", "xml", "map"}

EMAIL_RE = re.compile(r"^[a-z0-9][a-z0-9._%+-]{0,63}@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
FOUND_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}")
ESCAPE_PREFIX = re.compile(r"^(?:u00[0-9a-f]{2}|x[0-9a-f]{2}|%[0-9a-f]{2})", re.I)  # '>info@' seen in page source


def parse_emails(raw):
    """All distinct, lower-cased addresses in a scraped 'a@x.com, b@y.com' string."""
    seen, result = set(), []
    for found in FOUND_RE.findall(str(raw or "")):
        email = found.strip(".").lower()
        local, _, domain = email.partition("@")
        local = ESCAPE_PREFIX.sub("", local)
        email = f"{local}@{domain}"
        if email not in seen:
            seen.add(email)
            result.append(email)
    return result


def classify(email):
    """Return hr / person / info / support / sales / junk for one syntactically valid address."""
    local, _, domain = email.partition("@")
    tld = domain.rsplit(".", 1)[-1]
    if (not EMAIL_RE.match(email) or ".." in email or tld in FILE_TLDS
            or any(domain == d or domain.endswith("." + d) for d in PLACEHOLDER_DOMAINS)):
        return "junk"
    if re.fullmatch(r"[0-9a-f]{16,}", local) or re.fullmatch(r"[a-z]?[0-9a-f]{20,}", local) or local.isdigit():
        return "junk"  # tracking ids such as ffa1feb0b9da76...@sentry...

    tokens = [t for t in re.split(r"[._+\-0-9]+", local) if t]
    whole = "".join(tokens)
    candidates = [whole] + tokens[:1] + tokens[-1:]
    for kind in ("junk", "hr", "support", "sales", "info"):  # junk first so "no-reply" never counts as info
        if any(c in ROLE_WORDS[kind] for c in candidates):
            return kind
    # role words glued to a region or number: saleseu@, uksales@, aptssales@, noreplyhr@
    for word, kind in SUBSTRINGS:
        if word in whole:
            return kind
    return "person"


def domains_that_exist(domains, workers=32):
    """Check each domain once: MX record when dnspython is installed, else a normal DNS lookup."""
    def check(domain):
        if dns is not None:
            try:
                dns.resolver.resolve(domain, "MX", lifetime=6)
                return True
            except Exception:
                pass
        try:
            socket.getaddrinfo(domain, None)
            return True
        except OSError:
            return False

    domains = sorted(domains)
    with ThreadPoolExecutor(workers) as pool:
        return dict(zip(domains, pool.map(check, domains)))


def run(keep=DEFAULT_KEEP, check_dns=True, max_per_company=0):
    for path, step in ((COMPANIES_CSV, "prepare"), (SCRAPED_CSV, "scrape")):
        if not path.exists():
            raise SystemExit(f"{path.name} is missing. Run the {step} step first (python run.py {step}).")

    companies = read_csv(COMPANIES_CSV)
    scraped = read_csv(SCRAPED_CSV).drop_duplicates("Original_URL", keep="last")
    scraped = scraped.rename(columns={"Original_URL": "Website"})[["Website", "Emails", "Career_Page_URL"]]
    scraped["Website"] = scraped["Website"].str.strip()
    companies["Website"] = companies["Website"].str.strip()
    data = companies.merge(scraped, on="Website", how="left").fillna("")  # keeps the pin-code order

    # 1) classify every address
    rows = []  # (company index, email, type)
    for i, raw in enumerate(data["Emails"]):
        for email in parse_emails(raw):
            rows.append((i, email, classify(email)))
    found = pd.DataFrame(rows, columns=["idx", "Email", "Type"])

    # 2) drop addresses whose domain does not exist (they would only bounce)
    usable = found[found["Type"].isin(keep)].copy()
    if check_dns and len(usable):
        domains = usable["Email"].str.split("@").str[1].unique()
        print(f"              checking {len(domains)} email domains ...")
        alive = domains_that_exist(domains)
        dead = ~usable["Email"].str.split("@").str[1].map(alive)
        print(f"              {dead.sum()} addresses dropped (domain does not exist)")
        usable = usable[~dead]

    # 3) best type first, every address only once across all companies
    usable["Priority"] = usable["Type"].map(PRIORITY)
    usable = usable.sort_values(["idx", "Priority", "Email"])
    usable = usable.drop_duplicates("Email", keep="first")
    if max_per_company:
        usable = usable.groupby("idx").head(max_per_company)

    # 4) write the results
    info = data[["Name", "pin code", "Website", "Career_Page_URL"]].rename(
        columns={"Name": "Company_Name", "pin code": "Pin_Code"})
    recipients = usable.join(info, on="idx")[
        ["Pin_Code", "Company_Name", "Email", "Type", "Priority", "Website", "Career_Page_URL"]
    ].rename(columns={"Type": "Email_Type"})
    write_csv(recipients, RECIPIENTS_CSV)

    grouped = usable.groupby("idx").agg(Valid_Emails=("Email", "; ".join), Email_Types=("Type", "; ".join))
    targets = data.join(grouped, how="inner")
    write_csv(targets, TARGETS_CSV)

    reasons = pd.Series("no email found on website", index=data.index)
    types_by_company = found.groupby("idx")["Type"].agg(set)
    for i, kinds in types_by_company.items():
        reasons[i] = ("only " + "/".join(sorted(kinds)) + " emails" if not kinds & set(keep)
                      else "email domain does not exist")
    discarded = data.drop(index=targets.index).assign(Reason=reasons)
    write_csv(discarded, DISCARDED_CSV)

    counts = recipients["Email_Type"].value_counts().reindex(list(PRIORITY)).dropna().astype(int)
    print(f"[3/4 validate] {len(data)} companies -> {len(targets)} with a valid email, "
          f"{len(discarded)} discarded")
    print(f"              {len(recipients)} emails to send: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    print(f"              saved {RECIPIENTS_CSV.name}, {TARGETS_CSV.name}, {DISCARDED_CSV.name}")
    return recipients
