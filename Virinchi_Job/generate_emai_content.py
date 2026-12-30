from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, List, Tuple

import pandas as pd


INPUT_CSV = Path("Emails_Hyderabad_IT.csv")
OUTPUT_CSV = Path("Emails_need_to_be.csv")

# Update these placeholders before sending.
RESUME_LINK = "Resume Link: https://drive.google.com/file/d/1cz9LMupP6mCvwxj2xfo-qTqE_nt4tv74/view?usp=sharing"
LINKEDIN_LINK = "Linkedin : https://www.linkedin.com/in/virinchi-addanki/"
GITHUB_LINK = "Github Link : https://github.com/addanki-virinchi"
PORTFOLIO_LINK = "Portfolio Link : https://virinchi-addanki.onrender.com/"
PHONE_NUMBER = "+91 6300906085"
EMAIL_ADDRESS = "virinchiaddanki@gmail.com"


EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}")
IMAGE_TLDS = {
    "png",
    "jpg",
    "jpeg",
    "gif",
    "webp",
    "svg",
    "ico",
    "bmp",
    "tiff",
}

PRIORITY_BUCKETS = [
    # Best targets for job/contract inquiries.
    re.compile(r"(hr|humanresources|talent|recruit|hiring|career|jobs|people|staff|join|work)"),
    # General inboxes.
    re.compile(r"(info|contact|hello|admin|office|support)"),
    # Business development / sales (least ideal but still valid).
    re.compile(r"(sales|business|marketing|partners|bd)"),
]


def extract_emails(text: str | float) -> List[str]:
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return []
    raw = str(text)
    found = EMAIL_REGEX.findall(raw)
    cleaned: List[str] = []
    for email in found:
        local, domain = email.split("@", 1)
        tld = domain.rsplit(".", 1)[-1].lower()
        if tld in IMAGE_TLDS:
            continue
        if "logo" in local.lower() or "logo" in domain.lower():
            # Most likely an image filename captured as an email-like token.
            continue
        cleaned.append(email)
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

def build_email_body(company_name: str) -> str:
    company = company_name.strip() if company_name else "your team"
    
    return (
    f"Hi {company} Team,\n\n"

    "I'm Virinchi Addanki, a Software Engineer specializing in Python, "
    "data engineering, web scraping, AI automation, and full-stack development.\n\n"

    "I have experience working with a database of 9+ million healthcare professional "
    "records, handling data cleaning, deduplication, validation, enrichment, and "
    "database optimization using Python, SQL, and PostgreSQL.\n\n"

    "I've also built a UK healthcare recruitment automation platform that automates "
    "nursing shift bookings across multiple NHS trusts, including scheduling, "
    "monitoring, reporting, and payment integrations.\n\n"

    "My other projects include large-scale web scraping and ETL pipelines processing "
    "millions of records, AI-powered document extraction, and VocalLocal, a real-time "
    "speech transcription and translation platform supporting 20+ languages.\n\n"

    "My technical experience includes Python, FastAPI, Flask, Playwright, Selenium, "
    "Pandas, PostgreSQL, REST APIs, JavaScript, Docker, DigitalOcean, Render, "
    "Google Cloud, and AI integrations using OpenAI, Gemini, and Whisper.\n\n"

    f"I'd love to explore how I can contribute to {company} through data engineering, "
    "recruitment automation, database management, AI solutions, or software development. "
    "I'm open to full-time remote roles, contract opportunities, and freelance projects.\n\n"

    "You can find my work here:\n"
    "Portfolio: https://virinchi-addanki.onrender.com/\n"
    "GitHub: https://github.com/addanki-virinchi\n"
    "LinkedIn: https://www.linkedin.com/in/virinchi-addanki/\n"
    "Resume: https://drive.google.com/file/d/1cz9LMupP6mCvwxj2xfo-qTqE_nt4tv74/view?usp=sharing\n\n"

    "Would you be open to a quick 15-minute call to discuss potential opportunities?\n"
    f"You can reach me at {PHONE_NUMBER}.\n\n"

    "Best regards,\n"
    "Virinchi Addanki"


)


def main() -> None:
    if not INPUT_CSV.exists():
        raise SystemExit(f"Missing input file: {INPUT_CSV}")

    df = pd.read_csv(INPUT_CSV)

    if "Emails" not in df.columns or "Name" not in df.columns:
        raise SystemExit("Input CSV must contain at least 'Emails' and 'Name' columns.")

    rows = []
    for _, row in df.iterrows():
        name = str(row.get("Name", "")).strip()
        emails = extract_emails(row.get("Emails", ""))
        best_email = choose_best_email(emails)
        if not best_email:
            continue

        rows.append(
            {
                "Company_Name": name,
                "Selected_Email": best_email,
                "All_Emails": ", ".join(emails),
                "Email_Subject": f"Python & Data Engineer | Healthcare Automation | {name}",
                "Email_Body": build_email_body(name),
                "Website": row.get("Website", ""),
                "Career_Page_URL": row.get("Career_Page_URL", ""),
            }
        )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUTPUT_CSV, index=False)
    print(f"Wrote {len(out_df)} rows to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
