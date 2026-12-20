# Steelman: a fact-checked debate engine

Give it a claim. Two Claude agents research opposite sides with live web search, argue through a six-phase debate with fact-checking and cross-examination, and a panel of three judges scores the result. You get a readable verdict page and a full transcript with every source.

I built it because asking one model "is X true?" gets you a confident, balanced-sounding answer with no way to tell which parts survive scrutiny. Making two agents attack each other's evidence, then having separate judges score separate things, shows where each position actually holds up.

![Example verdict page](docs/example-verdict.png)

## How a debate runs

| Phase | What happens |
|---|---|
| 1. Blind research | Pro and Con search the web in parallel. Neither sees the other's work. |
| 2. Openings | Each side makes its case with inline citations. |
| 3. Fact-check | Each side attacks the other's claims and tags them `[UNSUPPORTED]` or `[MISREPRESENTED]`. |
| 4. Cross-examination | Direct back-and-forth on the points still standing. |
| 5. Closings | Each side argues from the record. No new sources allowed. |
| 6. Panel | Three judges score evidence, logic and rebuttal separately, and vote. |

## Bias controls

This is the part I cared most about. No single trick does it, so several are stacked:

- **Blind, parallel research,** so neither side anchors on the other.
- **Neutral by default.** The debaters are never told which side you lean toward.
- **Mandatory citations.** Judges are told to discount any claim without a real source URL.
- **An adversarial fact-check phase** that rewards catching the other side cherry-picking or misreading a source.
- **One rubric per judge.** No judge scores the whole debate, so a side can't win on style alone.
- **Judges can re-run searches** on a disputed fact instead of trusting either side's summary.

`DESIGN.md` has the full reasoning, the agent roles, the personas and the citation contract.

## Example

`renders/` and `transcripts/` hold one complete run: *"Remote work is a net benefit for software companies."* The panel split. Both sides ended up agreeing that most of the strongest pro-remote evidence actually describes hybrid work, which is the kind of finding the format is built to surface.

## Running it

```bash
pip install -r requirements.txt
# put ANTHROPIC_API_KEY (and Gmail settings, for email) in .env
python run_debate.py "The US should adopt a carbon tax"
EMAIL=0 python run_debate.py "..."   # skip the email
```

It also runs on GitHub Actions: **Actions → Steelman Debate → Run workflow**, type a resolution, and the result is emailed and committed back to `renders/`. Repo secrets: `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `REPORT_TO_EMAIL`.

Each run writes:

- `transcripts/<date>_<slug>.md`: the full record
- `renders/<date>_<slug>.html`: the verdict page plus the full record
- `renders/<date>_<slug>_email.html`: the email version

## Layout

- `engine/agents.py`: Anthropic API wrapper with the server-side web search tool
- `engine/orchestrator.py`: the six-phase loop and the judge panel
- `engine/render.py`: HTML and email rendering
- `run_debate.py`: entry point
- `send_email.py`: Gmail sender, standard library only

## Known issues

- In the example run, the evidence judge's vote didn't parse, so the panel shows a 1–1 split instead of three votes. The judge parser needs to fail loudly and retry instead of silently dropping a vote.

There is also a Claude Code `/debate` skill that runs the same structure interactively. This repo is the standalone version that runs unattended.
