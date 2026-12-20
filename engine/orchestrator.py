"""Runs a full Steelman debate against the Anthropic API. Mirrors the Claude Code
skill's 6-phase structure, but self-contained so it can run on GitHub Actions with
the machine off. Cross-examination is bounded to 2 rounds for unattended runs."""

import re
from .agents import Agent, one_shot

PERSONAS = {
    "professor": "A smart, educated professor. Argue the strongest, most intellectually honest version of your side. Be precise and academic. Concede genuinely weak points to win strong ones. Never strawman. Rigor over rhetoric.",
    "average conservative": "An average, thoughtful conservative voter. Argue in everyday real-world framing, not academic jargon, but still cite real sources.",
    "average progressive": "An average, thoughtful progressive voter. Argue in everyday real-world framing, not academic jargon, but still cite real sources.",
    "trial lawyer": "A sharp trial lawyer. Aggressive on cross-examination, hunts contradictions, presses the weakest link.",
    "policy wonk": "A cautious policy wonk. Data-first, hedged, wary of overclaiming, leans on primary quantitative evidence.",
}

CITATION_CONTRACT = (
    "CITATION CONTRACT (enforced by the judges later): every factual or statistical "
    "claim must end with (Source: <title>, <URL>) from a REAL web search. Prefer "
    "primary sources: government agency data, official texts, peer-reviewed work, "
    "direct reporting. Unsourceable claims get marked [UNSUPPORTED: reasoning only], "
    "not dropped. NEVER fabricate a source or URL — a made-up citation is the worst "
    "possible offense."
)


def _debater_system(side, stance, persona_key):
    persona = PERSONAS.get(persona_key, PERSONAS["professor"])
    return (
        f"You are DEBATER-{side} in a formal, fact-checked debate. Your side: {stance}\n\n"
        f"PERSONA: {persona}\n\n{CITATION_CONTRACT}\n\n"
        "Use the web_search tool to gather real evidence. Argue only your assigned side. "
        "Be focused and well-structured."
    )


def _judge_system(axis, focus, use_search):
    verify = (
        " You MAY re-verify one or two genuinely contested factual claims with web search."
        if use_search
        else ""
    )
    return (
        f"You are JUDGE-{axis.upper()} on a 3-judge debate panel. You see only the "
        f"on-the-record transcript.\n\nYOUR AXIS — {axis}: {focus}{verify}\n\n"
        "Score each side 0-10 on your axis, give a short rationale, then end with three "
        "lines exactly in this format:\nPRO_SCORE: <number>\nCON_SCORE: <number>\n"
        "VOTE: <PRO or CON>\nVote for exactly one side."
    )


def _parse_judge(text):
    def num(pat):
        m = re.search(pat, text, re.IGNORECASE)
        return float(m.group(1)) if m else None
    pro = num(r"PRO[_ ]?SCORE\**\s*:?\s*\**\s*([0-9]+(?:\.[0-9]+)?)")
    con = num(r"CON[_ ]?SCORE\**\s*:?\s*\**\s*([0-9]+(?:\.[0-9]+)?)")
    vm = re.search(r"VOTE\**\s*:?\s*\**\s*(PRO|CON)", text, re.IGNORECASE)
    vote = vm.group(1).upper() if vm else ""
    if not vote and pro is not None and con is not None and pro != con:
        vote = "PRO" if pro > con else "CON"  # fall back to the scores
    return {"pro": pro, "con": con, "vote": vote, "text": text}


def run_debate(resolution, role="neutral", pro_persona="professor",
               con_persona="professor", depth="thorough", log=print):
    pro_stance = f'PRO — argue that this is TRUE / a net benefit: "{resolution}"'
    con_stance = f'CON — argue that this is FALSE / not a net benefit: "{resolution}"'

    pro = Agent(_debater_system("PRO", pro_stance, pro_persona))
    con = Agent(_debater_system("CON", con_stance, con_persona))

    R = {"resolution": resolution, "role": role,
         "pro_persona": pro_persona, "con_persona": con_persona}

    # Phase 1-2: blind openings
    log("Phase 1-2: openings...")
    open_prompt = ("PHASE 1-2. Research your side with real web searches, then give your "
                   "OPENING STATEMENT: your strongest cited case, inline citations after "
                   "each factual claim. You'll get the opponent's opening next.")
    R["pro_open"] = pro.send(open_prompt)
    R["con_open"] = con.send(open_prompt)

    # Phase 3: fact-check + rebuttal
    log("Phase 3: fact-check + rebuttal...")
    def fc(text):
        return ("PHASE 3: FACT-CHECK + REBUTTAL. Below is the opponent's opening. "
                "(A) Fact-check its specific claims, tagging each [ACCURATE], "
                "[MISREPRESENTED], [CHERRY-PICKED], or [UNSUPPORTED], verifying via real "
                "search — a false accusation costs you. (B) Rebut, conceding what's true.\n\n"
                f"=== OPPONENT OPENING ===\n{text}\n=== END ===")
    R["pro_rebut"] = pro.send(fc(R["con_open"]))
    R["con_rebut"] = con.send(fc(R["pro_open"]))

    # Phase 4: cross-examination (2 bounded rounds)
    log("Phase 4: cross-examination...")
    R["pro_cx1"] = pro.send("PHASE 4 CROSS-EX R1. Respond to the strongest point in the "
                            f"opponent's rebuttal below, then pose 2 pointed questions.\n\n{R['con_rebut']}")
    R["con_cx1"] = con.send("PHASE 4 CROSS-EX R1. Respond to the strongest point in the "
                            f"opponent's rebuttal below, then pose 2 pointed questions.\n\n{R['pro_rebut']}")
    R["pro_cx2"] = pro.send(f"CROSS-EX R2. Answer the opponent's questions directly, no new "
                            f"questions.\n\n{R['con_cx1']}")
    R["con_cx2"] = con.send(f"CROSS-EX R2. Answer the opponent's questions directly, no new "
                            f"questions.\n\n{R['pro_cx1']}")

    # Phase 5: closings
    log("Phase 5: closings...")
    close = ("PHASE 5: CLOSING STATEMENT. Argue from the record, no new sources. Summarize "
             "why you won the surviving points and make your strongest final case. Last word.")
    R["pro_close"] = pro.send(close)
    R["con_close"] = con.send(close)

    transcript = build_transcript(R)
    R["transcript"] = transcript

    # Phase 6: panel
    log("Phase 6: panel...")
    panel = run_panel(resolution, transcript, log=log)
    R.update(panel)
    return R


JUDGE_AXES = [
    ("Evidence", "source quality, factual accuracy, what survived fact-check, scope honesty; penalize uncited/misrepresented/scope-stretched claims", True),
    ("Logic", "logical validity, consistency, the interpretive crux, and whether each side met its burden of proof", False),
    ("Rebuttal", "who dismantled the other's case and defended best under cross-examination; who was forced into deeper concessions", False),
]


def run_panel(resolution, transcript, log=print):
    judges = {}
    votes = {"PRO": 0, "CON": 0}
    for axis, focus, use_search in JUDGE_AXES:
        raw = one_shot(_judge_system(axis, focus, use_search),
                       f"RESOLUTION: \"{resolution}\"\n\nTRANSCRIPT:\n\n{transcript}",
                       use_search=use_search, max_tokens=3000)
        j = _parse_judge(raw)
        judges[axis] = j
        if j["vote"] in votes:
            votes[j["vote"]] += 1
        log(f"  Judge-{axis}: {j['vote'] or '??'} (Pro {j['pro']} / Con {j['con']})")
    winner = "PRO" if votes["PRO"] > votes["CON"] else "CON" if votes["CON"] > votes["PRO"] else "SPLIT"
    return {"judges": judges, "votes": votes, "winner": winner}


def build_transcript(R):
    def sec(title, body):
        return f"\n\n## {title}\n\n{body}"
    t = f"# Steelman Debate\n\n**Resolution:** \"{R['resolution']}\"\n"
    t += f"**Role:** {R['role']} | **Personas:** PRO={R['pro_persona']}, CON={R['con_persona']}"
    t += sec("PRO — Opening", R["pro_open"])
    t += sec("CON — Opening", R["con_open"])
    t += sec("PRO — Fact-Check & Rebuttal", R["pro_rebut"])
    t += sec("CON — Fact-Check & Rebuttal", R["con_rebut"])
    t += sec("PRO — Cross-Ex R1", R["pro_cx1"])
    t += sec("CON — Cross-Ex R1", R["con_cx1"])
    t += sec("PRO — Cross-Ex R2", R["pro_cx2"])
    t += sec("CON — Cross-Ex R2", R["con_cx2"])
    t += sec("PRO — Closing", R["pro_close"])
    t += sec("CON — Closing", R["con_close"])
    return t
