# Virinchi Outreach

Raw Google Maps CSV -> software companies -> emails from their websites -> valid emails -> send -> follow up.
No file ever needs to be renamed.

## One-time setup

1. Copy `.env.example` to `.env` and put in the Gmail address and a Gmail **app password**.
2. `pip install -r requirements.txt` (the project's `.venv` already has what is needed).

## Every time

1. Drop the raw CSV into `input/` (any file name).
2. Run the two commands:

```
python run.py build        # steps 1-3, can take hours the first time; safe to stop (Ctrl+C) and re-run
python run.py send         # asks "yes" before sending
```

3. A few days later:

```
python run.py followup     # skips anyone who replied, follows up with the rest
```

`python run.py all` does `build` + `send` in one go. `python run.py status` shows where things stand.
Add `--dry-run` to `send` or `followup` to see what would happen without sending anything.

## What each step does

| Step | Command | Result in `work/` |
|---|---|---|
| 1 prepare | `run.py prepare` | `1_companies.csv`: only `Store_Type = Software company`, pin code column added, sorted by pin code |
| 2 scrape | `run.py scrape` | `2_scraped_emails.csv`: emails found on each website (resumes where it stopped) |
| 3 validate | `run.py validate` | `3_recipients.csv` (one row per email to contact), `3_targets.csv`, `3_discarded.csv` (no valid email, with the reason) |
| 4 send | `run.py send` | `4_sent_log.csv`: who was sent what, and when |
| 5 follow-up | `run.py followup` | same log: replies and follow-ups are recorded in it |

## Email types

Every email gets a type, best first: **hr > person > info > support > sales**.
By default `hr`, `person` and `info` are contacted, and **every** valid address of a company gets the email.
`support`, `sales` and junk (`noreply@`, `your@email.com`, image names, dead domains) are dropped, and a company with
nothing left is discarded. To also use support/sales: `python run.py build --keep hr,person,info,support,sales`.

## Good to know

- **No double sends.** The log remembers every address; running `send` again only sends to new ones.
- **Gmail limit.** `send` stops after 400 emails per run (`--limit`). Run it again the next day.
- **Follow-up** is a short note sent in the same Gmail conversation (no documents again). It goes out only if there is
  no reply from that address or anyone at the same company domain, and only once per address (`--days 3` is the wait).
  It needs IMAP enabled in Gmail settings.
- **Change the wording** in `templates/email.txt` and `templates/followup.txt` (`{company}` is filled in per company).
- New raw data for a new city: put the new CSV in `input/` and empty `work/` (or move it elsewhere) first.
