"""One entry point for the whole workflow.

    python run.py build        raw CSV -> software companies -> emails from websites -> valid emails
    python run.py send         send the first email to everyone in the list
    python run.py followup     follow up with everyone who has not replied

Other commands: prepare, scrape, validate (single steps), all (build + send), status.
"""
import argparse
import sys

from pipeline import common, followup, prepare, scrape, send, validate


def status():
    def rows(path):
        return len(common.read_csv(path)) if path.exists() else None

    log = common.load_log()
    sent = log[log["Status"] == "sent"]
    print("Workflow status")
    print(f"  1 companies (software, by pin code) : {rows(common.COMPANIES_CSV)}")
    print(f"  2 websites scraped                  : {rows(common.SCRAPED_CSV)}")
    print(f"  3 companies with a valid email      : {rows(common.TARGETS_CSV)}")
    print(f"    emails to contact                 : {rows(common.RECIPIENTS_CSV)}")
    print(f"  4 first emails sent                 : {len(sent)}")
    print(f"    replied                           : {(log['Replied'] == 'yes').sum()}")
    print(f"    follow-ups sent                   : {(log['Followup_Status'] == 'sent').sum()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, help_text):
        p = sub.add_parser(name, help=help_text)
        return p

    def build_options(p):
        p.add_argument("--input", help="raw CSV (default: the newest CSV in input/)")
        p.add_argument("--workers", type=int, default=scrape.WORKERS, help="parallel Chrome windows")
        p.add_argument("--limit-sites", type=int, help="only scrape this many websites (testing)")
        p.add_argument("--retry-empty", action="store_true", help="visit sites again where no email was found")
        p.add_argument("--all-sites", action="store_true", help="scrape every website again from scratch")
        p.add_argument("--keep", default=",".join(validate.DEFAULT_KEEP),
                       help="email types to contact: hr,person,info,support,sales (default: %(default)s)")
        p.add_argument("--no-dns", action="store_true", help="skip the check that email domains exist")
        p.add_argument("--max-per-company", type=int, default=0, help="at most N emails per company (0 = all)")

    def send_options(p):
        p.add_argument("--dry-run", action="store_true", help="show what would be sent, send nothing")
        p.add_argument("--limit", type=int, default=400, help="max emails this run (Gmail allows ~500/day)")
        p.add_argument("--delay", type=float, default=4.0, help="seconds between emails")
        p.add_argument("--yes", action="store_true", help="do not ask for confirmation")

    build_options(add("build", "prepare + scrape + validate (everything before sending)"))
    build_options(add("all", "build, then send"))
    send_options(sub.choices["all"])
    build_options(add("prepare", "step 1: software companies with pin code, sorted"))
    build_options(add("scrape", "step 2: find emails on the websites"))
    build_options(add("validate", "step 3: keep valid emails, name their type"))
    send_options(add("send", "step 4: send the first email"))
    fu = add("followup", "step 5: follow up with non-repliers")
    send_options(fu)
    fu.add_argument("--days", type=int, default=3, help="wait this many days after the first email")
    add("status", "show where the workflow stands")

    args = parser.parse_args()
    common.ensure_dirs()
    common.load_env()

    if args.command in ("build", "all", "prepare"):
        prepare.run(args.input)
    if args.command in ("build", "all", "scrape"):
        scrape.run(args.workers, args.limit_sites, args.all_sites, args.retry_empty)
    if args.command in ("build", "all", "validate"):
        validate.run(tuple(k.strip() for k in args.keep.split(",")), not args.no_dns, args.max_per_company)
    if args.command in ("all", "send"):
        send.run(args.limit, args.delay, args.dry_run, args.yes)
    if args.command == "followup":
        followup.run(args.days, args.limit, args.delay, args.dry_run, args.yes)
    if args.command == "status":
        status()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)
