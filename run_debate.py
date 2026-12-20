#!/usr/bin/env python3
"""Standalone Steelman debate runner. Reads a resolution, runs the full debate
against the Anthropic API (web search server-side), writes the transcript and HTML
render, and emails the digest. Designed to run on GitHub Actions with the machine off.

Usage:
  py -3 run_debate.py "The US should adopt a carbon tax"
  RESOLUTION="..." py -3 run_debate.py         # or via env (GitHub Actions)

Optional env: ROLE, PRO_PERSONA, CON_PERSONA, DEPTH, ANTHROPIC_MODEL, EMAIL=0 to skip mail.
"""

import os
import re
import sys
import datetime as dt
from pathlib import Path

# Load local .env files for local runs (both, so keys split across files all load);
# on Actions the env vars are already set and setdefault leaves them untouched.
ROOT = Path(__file__).resolve().parent
for env in (ROOT / ".env", ROOT.parent / "stock-report-agent" / ".env"):
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

from engine.orchestrator import run_debate
from engine.render import adapt, render_artifact, render_email, render_markdown
from send_email import send as send_email


def slugify(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:60] or "debate"


def main():
    resolution = (sys.argv[1] if len(sys.argv) > 1 else os.getenv("RESOLUTION", "")).strip()
    if not resolution:
        sys.exit("No resolution given (arg or RESOLUTION env).")

    role = os.getenv("ROLE", "neutral")
    pro_persona = os.getenv("PRO_PERSONA", "professor")
    con_persona = os.getenv("CON_PERSONA", "professor")
    depth = os.getenv("DEPTH", "thorough")

    print(f"Steelman: \"{resolution}\"")
    R = run_debate(resolution, role, pro_persona, con_persona, depth)
    print(f"Verdict: {R['votes']['PRO']}-{R['votes']['CON']} — {R['winner']}")

    date = dt.date.today().isoformat()
    slug = slugify(resolution)
    (ROOT / "transcripts").mkdir(exist_ok=True)
    (ROOT / "renders").mkdir(exist_ok=True)

    md_path = ROOT / "transcripts" / f"{date}_{slug}.md"
    html_path = ROOT / "renders" / f"{date}_{slug}.html"
    email_path = ROOT / "renders" / f"{date}_{slug}_email.html"

    mode = os.getenv("MODE", "dialogue")
    print(f"Adapting to {mode}...")
    ad = adapt(R, mode)
    md_path.write_text(render_markdown(R), encoding="utf-8")
    html_path.write_text(render_artifact(R, ad, mode), encoding="utf-8")
    email_path.write_text(render_email(R, ad), encoding="utf-8")
    print(f"Wrote {md_path.name}, {html_path.name}")

    if os.getenv("EMAIL", "1") != "0":
        verdict = f"{R['votes']['PRO']}-{R['votes']['CON']} {R['winner']}"
        subject = f"Steelman: {resolution[:70]} - {verdict}"
        subject = subject.encode("ascii", "ignore").decode()  # header-safe
        send_email(str(email_path), subject, attach=str(html_path))
        print("Email sent.")


if __name__ == "__main__":
    main()
