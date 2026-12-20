"""Turns a finished debate into the Steelman outputs. The primary view is a short,
readable DIALOGUE (PRO and CON trade punchy turns, the judge interjects fact-checks,
and delivers a closing verdict). The full verbatim record stays in a collapsible
appendix. renders/_style_block.html supplies the base stylesheet; a dialogue-specific
stylesheet is appended. The page is assembled deterministically in Python; only the
dialogue adaptation and the short takeaways come from a single model call."""

import json
import re
from pathlib import Path
from .agents import one_shot

CANONICAL = Path(__file__).resolve().parent.parent / "renders" / "_style_block.html"


def _style_block():
    html = CANONICAL.read_text(encoding="utf-8")
    m = re.search(r"<style>.*?</style>", html, re.DOTALL)
    return m.group(0) if m else "<style></style>"


DIALOGUE_CSS = """<style>
  .dialogue { display: flex; flex-direction: column; gap: 0.85rem; margin-top: 1.5rem; }
  .beat { max-width: 88%; }
  .beat .who { font-family: var(--font-sans); font-size: 0.64rem; font-weight: 700;
    text-transform: uppercase; letter-spacing: 0.11em; margin: 0 0 0.28rem; }
  .beat .bubble { padding: 0.72rem 1rem; border-radius: 14px; font-size: 1.01rem; line-height: 1.55; }
  .beat.pro { align-self: flex-start; }
  .beat.pro .who { color: var(--pro); padding-left: 0.15rem; }
  .beat.pro .bubble { background: var(--pro-soft); border: 1px solid var(--pro); border-bottom-left-radius: 4px; }
  .beat.con { align-self: flex-end; }
  .beat.con .who { color: var(--con); text-align: right; padding-right: 0.15rem; }
  .beat.con .bubble { background: var(--con-soft); border: 1px solid var(--con); border-bottom-right-radius: 4px; }
  .beat.judge { align-self: center; width: 100%; max-width: 100%; }
  .beat.judge .who { color: var(--steel); text-align: center; }
  .beat.judge .bubble { background: var(--surface); border: 1px dashed var(--steel);
    border-radius: 8px; font-size: 0.95rem; color: var(--muted); }
  .beat.judge .bubble b { color: var(--ink); }
  .beat.verdict { align-self: center; width: 100%; max-width: 100%; margin-top: 0.4rem; }
  .beat.verdict .who { color: var(--steel); text-align: center; }
  .beat.verdict .bubble { background: var(--surface); border: 2px solid var(--steel);
    border-radius: 8px; font-size: 1.03rem; color: var(--ink); }
  .src-inline { color: var(--faint); font-size: 0.84em; }
</style>"""

_JSON_SHAPE = (
    "Output STRICT JSON only — no prose, no code fence. Shape:\n"
    '{"summary": ["3-4 one-line takeaways in plain language"], '
    '"beats": [{"speaker": "PRO|CON|JUDGE", "kind": "turn|factcheck|verdict", "text": "..."}]}\n'
)

_COMMON_RULES = (
    "- Keep the real facts and put a short source name in parentheses, e.g. (Census) or "
    "(Dallas Fed). Use ONLY facts, numbers, and sources present in the transcript — never "
    "invent anything.\n"
    "- End with EXACTLY ONE JUDGE 'verdict' beat: the final result (score and winner) and "
    "the single biggest reason, in 2-3 sentences.\n"
)

ADAPT_SYSTEMS = {
    "dialogue": (
        "You adapt a rigorous, fact-checked debate transcript into a short, lively DIALOGUE a "
        "general reader can follow in two minutes.\n" + _JSON_SHAPE +
        "Rules:\n"
        "- PRO and CON ALTERNATE. Each turn is 1-3 short, punchy sentences in plain language — "
        "no walls of text.\n"
        "- Insert a JUDGE 'factcheck' beat right after any claim the transcript flagged as "
        "misleading, cherry-picked, unsupported, or that the opponent seriously contested. Say "
        "whether it holds up and why in one or two sentences. Use 3-6 of these.\n"
        "- Cover the main angles actually argued. 18-28 beats total.\n" + _COMMON_RULES
    ),
    "conversation": (
        "You adapt a rigorous, fact-checked debate transcript into a natural, fast CONVERSATION "
        "— like a transcript of two sharp, informed people actually arguing the question across "
        "a table, with a moderator (the JUDGE) keeping them honest.\n" + _JSON_SHAPE +
        "Rules:\n"
        "- Make it feel spoken and reactive: PRO and CON answer each other's LAST point directly, "
        "push back mid-thought ('Hold on—', 'Sure, but that ignores...'), ask each other pointed "
        "questions, and concede when caught. Usually ONE sentence per beat, occasionally two. "
        "Contractions, plain language, no jargon.\n"
        "- The JUDGE is a moderator: interject a short 'factcheck' beat whenever a claim is shaky "
        "or contested ('Quick check: that number's real, but it leaves out X'). Use 4-7.\n"
        "- Keep it moving and genuinely back-and-forth: 30-46 short beats.\n" + _COMMON_RULES
    ),
}


def adapt(R, mode="dialogue"):
    system = ADAPT_SYSTEMS.get(mode, ADAPT_SYSTEMS["dialogue"])
    scores = "; ".join(f"{a}: Pro {j['pro']}/Con {j['con']} vote {j['vote']}"
                       for a, j in R["judges"].items())
    prompt = (f'RESOLUTION: "{R["resolution"]}"\n'
              f'VERDICT: {R["votes"]["PRO"]}-{R["votes"]["CON"]}, winner {R["winner"]}\n'
              f'JUDGE SCORES: {scores}\n\nTRANSCRIPT:\n\n{R["transcript"]}\n\n'
              "Produce the JSON now.")
    raw = one_shot(system, prompt, use_search=False, max_tokens=5000)
    try:
        return _parse_json(raw)
    except Exception:
        return _fallback_adapt(R)


def _parse_json(s):
    s = s.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-z]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s)
    i, j = s.find("{"), s.rfind("}")
    data = json.loads(s[i:j + 1])
    assert isinstance(data.get("beats"), list) and data["beats"]
    data.setdefault("summary", [])
    return data


def _fallback_adapt(R):
    beats = []
    for key, sp in [("pro_open", "PRO"), ("con_open", "CON"),
                    ("pro_rebut", "PRO"), ("con_rebut", "CON"),
                    ("pro_close", "PRO"), ("con_close", "CON")]:
        txt = (R.get(key) or "").strip()
        if txt:
            beats.append({"speaker": sp, "kind": "turn", "text": txt[:400] + "..."})
    beats.append({"speaker": "JUDGE", "kind": "verdict",
                  "text": f"Verdict: {R['votes']['PRO']}-{R['votes']['CON']}, "
                          f"winner {R['winner']}."})
    return {"summary": [], "beats": beats}


# ---- deterministic HTML assembly ----------------------------------------------

def render_artifact(R, ad, mode="dialogue"):
    sub = {"conversation": "A fact-checked debate, adapted into a conversation"}.get(
        mode, "A fact-checked debate, adapted into dialogue")
    beats_html = _beats_html(ad["beats"])
    summary_html = "".join(f"<li>{_esc(s)}</li>" for s in ad.get("summary", []))
    matchup = _matchup_html(R)
    verdict = _verdict_banner(R)
    scorecard = _scorecard_html(R)
    appendix = _appendix_html(R)
    sources = _sources_html(R["transcript"])
    title = f"Steelman — {R['resolution'][:70]}"

    summary_section = (f'<section class="register"><h2>In short</h2><ul>{summary_html}</ul></section>'
                       if summary_html else "")

    body = f"""<div class="wrap">
  <header class="masthead"><div class="wordmark">Steelman</div>
    <div class="masthead-sub">{sub}</div></header>
  <section class="resolution">
    <span class="eyebrow">The Question</span>
    <h1>{_esc(R['resolution'])}</h1>
    {matchup}
    {verdict}
  </section>
  {summary_section}
  <div class="phase"><span class="phase-tag">The Debate</span></div>
  <div class="dialogue">
{beats_html}
  </div>
  <div class="phase"><span class="phase-tag">Scorecard</span></div>
  {scorecard}
  {appendix}
  {sources}
  <p class="colophon">Steelman &middot; a fact-checked adversarial debate with a 3-judge panel.
  The dialogue above is an adaptation for readability; the full verbatim record is in the appendix.
  A verdict on who argued the question better, not an endorsement.</p>
</div>"""
    return f"<title>{_esc(title)}</title>\n{_style_block()}\n{DIALOGUE_CSS}\n{body}\n"


def _beats_html(beats):
    out = []
    for b in beats:
        sp = str(b.get("speaker", "")).upper()
        kind = str(b.get("kind", "turn")).lower()
        text = _esc(str(b.get("text", "")))
        if sp == "JUDGE" and kind == "verdict":
            cls, who = "beat verdict", "Judge &middot; Verdict"
        elif sp == "JUDGE":
            cls, who = "beat judge", "Judge &middot; Fact-check"
        elif sp == "PRO":
            cls, who = "beat pro", "Pro"
        else:
            cls, who = "beat con", "Con"
        out.append(f'    <div class="{cls}"><div class="who">{who}</div>'
                   f'<div class="bubble">{text}</div></div>')
    return "\n".join(out)


def _matchup_html(R):
    pro = _side_label(R.get("pro_persona", "professor"), "For")
    con = _side_label(R.get("con_persona", "professor"), "Against")
    return (f'<div class="matchup">'
            f'<div class="corner pro"><div class="side-label">Pro</div>'
            f'<div class="stance">{pro}</div></div>'
            f'<div class="vs">versus</div>'
            f'<div class="corner con"><div class="side-label">Con</div>'
            f'<div class="stance">{con}</div></div></div>')


def _side_label(persona, default):
    names = {"average conservative": "The conservative case",
             "average progressive": "The progressive case",
             "trial lawyer": "The prosecutorial case",
             "policy wonk": "The data-first case",
             "professor": default + " the resolution"}
    return names.get(persona, default + " the resolution")


def _verdict_banner(R):
    w = R["winner"]
    if w == "SPLIT":
        return ('<div class="verdict-banner"><span class="verdict-chip">Split</span>'
                '<span class="vtext">The panel split — no majority.</span></div>')
    return (f'<div class="verdict-banner"><span class="verdict-chip">'
            f'{R["votes"]["PRO"]}&ndash;{R["votes"]["CON"]} {w}</span>'
            f'<span class="vtext">The panel ruled for <strong>{w}</strong>.</span></div>')


def _scorecard_html(R):
    rows = ""
    for axis, j in R["judges"].items():
        pro, con, vote = j.get("pro"), j.get("con"), j.get("vote") or "-"
        rows += (f'<tr><td class="axis">{axis}</td>'
                 f'<td class="num">{_fmt(pro)}</td><td class="num">{_fmt(con)}</td>'
                 f'<td class="vote">{vote}</td></tr>')
    return (f'<table class="scorecard"><caption>Scores by axis (0&ndash;10)</caption>'
            f'<thead><tr><th>Judge / Axis</th><th class="num">Pro</th>'
            f'<th class="num">Con</th><th class="vote">Vote</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def _appendix_html(R):
    entries = [
        ("pro_open", "pro", "Pro", "Opening"), ("con_open", "con", "Con", "Opening"),
        ("pro_rebut", "pro", "Pro", "Fact-Check & Rebuttal"),
        ("con_rebut", "con", "Con", "Fact-Check & Rebuttal"),
        ("pro_cx1", "pro", "Pro", "Cross-Ex R1"), ("con_cx1", "con", "Con", "Cross-Ex R1"),
        ("pro_cx2", "pro", "Pro", "Cross-Ex R2"), ("con_cx2", "con", "Con", "Cross-Ex R2"),
        ("pro_close", "pro", "Pro", "Closing"), ("con_close", "con", "Con", "Closing"),
    ]
    blocks = []
    for key, cls, side, label in entries:
        txt = (R.get(key) or "").strip()
        if not txt:
            continue
        blocks.append(_doc(cls, side, label, txt))
    for axis, j in R.get("judges", {}).items():
        blocks.append(_doc("panel", "Judge", f"{axis} — full opinion", j.get("text", "")))
    if not blocks:
        return ""
    return ('<section class="appendix">'
            '<div class="phase"><span class="phase-tag">Appendix &middot; Full Record</span></div>'
            '<p class="intro">The complete, verbatim statements and full judge opinions '
            'behind the dialogue above.</p>' + "\n".join(blocks) + '</section>')


def _doc(cls, side, label, text):
    paras = "".join(f"<p>{_esc(p.strip())}</p>" for p in text.split("\n") if p.strip())
    return (f'<details class="doc {cls}"><summary><span class="s-side">{side}</span>'
            f'<span class="s-title">{_esc(label)}</span></summary>'
            f'<div class="doc-body">{paras}</div></details>')


def _sources_html(transcript):
    seen = {}
    for title, url in re.findall(r'\(Source:\s*([^,\)]+),\s*(https?://[^\)\s]+)\)', transcript):
        u = url.strip().rstrip('.,);')
        seen.setdefault(u, title.strip())
    for url in re.findall(r'https?://[^\s\)\]<>"]+', transcript):
        u = url.rstrip('.,);')
        seen.setdefault(u, u.split("//")[-1].split("/")[0])
    if not seen:
        return ""
    items = "".join(
        f'<li><span class="title">{_esc(t)}</span> '
        f'<a href="{_esc(u)}">{_esc(u.split("//")[-1].split("/")[0])}</a></li>'
        for u, t in list(seen.items())[:40])
    return (f'<section class="sources"><h2>Sources on the record</h2><ol>{items}</ol></section>')


# ---- email --------------------------------------------------------------------

def render_email(R, ad):
    w = R["winner"]
    chip = "Split" if w == "SPLIT" else f'{R["votes"]["PRO"]}&ndash;{R["votes"]["CON"]} {w}'
    verdict_line = "The panel split." if w == "SPLIT" else f"The panel ruled for <strong style='color:#B0552B'>{w}</strong>."
    summary = "".join(
        f'<p style="margin:0 0 9px;font-size:15px;line-height:1.55;">&bull; {_esc(s)}</p>'
        for s in ad.get("summary", [])) or ""
    # first several dialogue beats as a taste
    taste = []
    for b in ad["beats"][:6]:
        sp = str(b.get("speaker", "")).upper()
        color = "#0E7C6B" if sp == "PRO" else "#B0552B" if sp == "CON" else "#35566A"
        who = {"PRO": "Pro", "CON": "Con"}.get(sp, "Judge")
        taste.append(
            f'<div style="margin:0 0 10px;"><div style="font-family:Arial,sans-serif;'
            f'font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:1px;'
            f'color:{color};margin-bottom:2px;">{who}</div>'
            f'<div style="font-size:14px;line-height:1.5;">{_esc(str(b.get("text","")))}</div></div>')
    taste_html = "".join(taste)
    rows = ""
    for axis, j in R["judges"].items():
        rows += (f'<tr><td style="padding:7px 4px;border-bottom:1px solid #DEE1DB;font-weight:600;">{axis}</td>'
                 f'<td align="right" style="padding:7px 4px;border-bottom:1px solid #DEE1DB;color:#565C64;">{_fmt(j.get("pro"))}</td>'
                 f'<td align="right" style="padding:7px 4px;border-bottom:1px solid #DEE1DB;color:#B0552B;font-weight:700;">{_fmt(j.get("con"))}</td>'
                 f'<td align="right" style="padding:7px 4px;border-bottom:1px solid #DEE1DB;font-weight:700;">{_esc(j.get("vote") or "-")}</td></tr>')
    return f"""<div style="margin:0;padding:0;background:#E9EBE6;">
<div style="max-width:600px;margin:0 auto;padding:28px 26px 34px;background:#F5F6F3;font-family:Georgia,serif;color:#1B1E24;">
  <div style="font-family:Arial,sans-serif;font-weight:700;letter-spacing:4px;text-transform:uppercase;font-size:12px;color:#35566A;border-bottom:2px solid #1B1E24;padding-bottom:12px;">Steelman</div>
  <div style="font-family:Arial,sans-serif;text-transform:uppercase;letter-spacing:2px;font-size:11px;color:#868C94;margin-top:22px;">The Question</div>
  <div style="font-size:22px;line-height:1.25;font-weight:bold;margin-top:8px;">{_esc(R['resolution'])}</div>
  <div style="margin-top:18px;background:rgba(176,85,43,0.10);border:1px solid #B0552B;border-radius:4px;padding:13px 15px;">
    <span style="display:inline-block;background:#B0552B;color:#F5F6F3;font-family:Arial,sans-serif;font-weight:700;font-size:12px;letter-spacing:1px;text-transform:uppercase;padding:4px 9px;border-radius:2px;">{chip}</span>
    <span style="font-size:15px;margin-left:8px;">{verdict_line}</span>
  </div>
  <div style="font-family:Arial,sans-serif;text-transform:uppercase;letter-spacing:2px;font-size:11px;color:#35566A;font-weight:700;margin-top:26px;">In short</div>
  <div style="margin-top:10px;">{summary}</div>
  <div style="font-family:Arial,sans-serif;text-transform:uppercase;letter-spacing:2px;font-size:11px;color:#35566A;font-weight:700;margin-top:24px;">How it opened</div>
  <div style="margin-top:12px;">{taste_html}</div>
  <div style="font-family:Arial,sans-serif;text-transform:uppercase;letter-spacing:2px;font-size:11px;color:#35566A;font-weight:700;margin-top:24px;">Scorecard</div>
  <table style="width:100%;border-collapse:collapse;margin-top:10px;font-family:Arial,sans-serif;font-size:14px;">
    <tr style="color:#868C94;font-size:11px;text-transform:uppercase;letter-spacing:1px;"><td style="padding:6px 4px;border-bottom:1px solid #DEE1DB;">Axis</td><td align="right" style="padding:6px 4px;border-bottom:1px solid #DEE1DB;">Pro</td><td align="right" style="padding:6px 4px;border-bottom:1px solid #DEE1DB;">Con</td><td align="right" style="padding:6px 4px;border-bottom:1px solid #DEE1DB;">Vote</td></tr>
    {rows}
  </table>
  <div style="font-family:Arial,sans-serif;font-size:12px;color:#868C94;margin-top:20px;">The full dialogue debate, every statement, and the judges' full opinions are in the attached HTML.</div>
</div></div>"""


def render_markdown(R):
    t = R["transcript"] + "\n\n## Panel Verdict\n\n"
    t += f"**{R['votes']['PRO']}-{R['votes']['CON']} — winner {R['winner']}**\n\n"
    for axis, j in R["judges"].items():
        t += f"### Judge-{axis} — Pro {j['pro']} / Con {j['con']} — vote {j['vote']}\n\n{j['text']}\n\n"
    return t


def _fmt(x):
    return "&mdash;" if x is None else (f"{x:g}")


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
