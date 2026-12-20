#!/usr/bin/env python3
"""Send a debate digest by email. Reuses the Gmail app-password architecture from
the stock-report-agent. Standard library only — no third-party dependencies.

Usage:
  py -3 send_email.py --html body.html --subject "Steelman: ..." [--attach render.html] [--to addr]

Credentials are read from environment, or from a .env file (this project's first,
then the stock-report-agent's), looking for:
  GMAIL_ADDRESS, GMAIL_APP_PASSWORD, REPORT_TO_EMAIL
"""

import argparse
import os
import smtplib
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.header import Header
from pathlib import Path

ENV_CANDIDATES = [
    Path(__file__).resolve().parent / ".env",
    Path(__file__).resolve().parent.parent / "stock-report-agent" / ".env",
]


def load_env():
    for env_path in ENV_CANDIDATES:
        if not env_path.exists():
            continue
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            os.environ.setdefault(key, val)


def send(html, subject, attach=None, to=None):
    """Send an HTML email. `html` is a path to the body file. Importable by the
    debate runner; also used by the CLI below."""
    load_env()
    gmail = os.getenv("GMAIL_ADDRESS")
    app_pw = os.getenv("GMAIL_APP_PASSWORD")
    to_email = to or os.environ["REPORT_TO_EMAIL"]

    if not gmail or not app_pw:
        sys.exit("GMAIL_ADDRESS / GMAIL_APP_PASSWORD not found in env or .env")

    body_html = Path(html).read_text(encoding="utf-8")

    msg = MIMEMultipart("mixed")
    msg["From"] = f"Steelman Debate <{gmail}>"
    msg["To"] = to_email
    msg["Subject"] = Header(subject, "utf-8")
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    if attach:
        p = Path(attach)
        part = MIMEApplication(p.read_bytes(), _subtype="html")
        part.add_header("Content-Disposition", "attachment", filename=p.name)
        msg.attach(part)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(gmail, app_pw.replace(" ", ""))
        server.sendmail(gmail, to_email, msg.as_string())

    print(f"Sent '{subject}' to {to_email}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", required=True, help="Path to the HTML email body")
    ap.add_argument("--subject", required=True)
    ap.add_argument("--attach", help="Optional file to attach (e.g. the full render)")
    ap.add_argument("--to", help="Override recipient")
    args = ap.parse_args()
    send(args.html, args.subject, attach=args.attach, to=args.to)


if __name__ == "__main__":
    main()
