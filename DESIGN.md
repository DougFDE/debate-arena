# Debate Arena: Design Doc

A fact-checked, adversarial debate engine. You submit a resolution or an argument;
two research agents take opposing sides, research independently, then debate and
fact-check each other under a formal round structure. A 3-judge panel votes.

Name: **Steelman** (locked). Folder stays `debate-arena` for now.

---

## 1. What it is

A Claude Code skill (`/debate`) that runs a full competitive debate on any claim
you give it, grounded in real cited web research, and produces a saved transcript
plus a panel verdict. Built as a terminal skill first; the orchestration loop is
designed to lift into a web app later with no rewrite of the core logic.

Primary use for now: researching contested questions without picking a side
prematurely, and seeing where each position actually holds up once
its facts are checked.

---

## 2. Locked decisions

| Decision | Choice |
|---|---|
| Platform | Claude Code skill now; port core loop to web app later |
| Debate format | 6-phase competitive round (below) |
| Sourcing | Mandatory cited web research; uncited/misrepresented claims penalized |
| Judges | 3-person panel: Evidence / Logic / Rebuttal |
| Your role | Skill asks each run: observe neutrally, or take a side |
| Output | Full markdown transcript + verdict saved to file |
| Depth | Thorough (multiple search passes, real cross-examination) |

---

## 3. Bias controls (the point of the project)

No single mechanism, several stacked:

1. **Blind, parallel research.** Pro and Con research at the same time and never
   see each other's work until openings. Neither can anchor on the other.
2. **Random side assignment** when you observe neutrally. The model does not know
   which side you personally lean toward.
3. **Mandatory citations.** Every factual claim carries a real source URL from live
   search. A claim with no source is a claim the judges are told to discount.
4. **Adversarial fact-check phase.** Each side is rewarded for catching the other
   misrepresenting a source, cherry-picking, or stating something unsupported.
5. **Three judges, three rubrics.** No judge scores the whole thing; each scores one
   axis, so "wins the vibes" cannot beat "wins the evidence."
6. **Judges re-verify contested claims.** A judge may re-run a search on a disputed
   fact rather than trust either debater's summary of it.

---

## 4. Round structure

| Phase | Who acts | What happens |
|---|---|---|
| 0. Setup | Orchestrator | Parse the resolution, confirm your role (neutral vs. side), assign Pro/Con, set depth. |
| 1. Blind research | Pro + Con (parallel) | Each independently gathers cited evidence for its assigned side. No cross-visibility. |
| 2. Opening statements | Pro, then Con | Each lays out its strongest case with inline citations. |
| 3. Fact-check + rebuttal | Con on Pro, Pro on Con | Each attacks the other's specific claims; flags uncited, stale, or misrepresented points as `[UNSUPPORTED]` / `[MISREPRESENTED]`. |
| 4. Cross-examination | Pro <-> Con | Uncapped direct back-and-forth on surviving contested points. Runs until neither side raises a new point, or you call it. |
| 5. Closings | Pro, then Con | Each argues why it won the points that survived fact-check. |
| 6. Panel vote | 3 Judges (parallel) | Each judge scores its axis, writes reasoning, votes. Majority wins; ties reported as hung. |

---

## 5. Agent roles

- **Orchestrator**: you're looking at it (me, running the skill). Owns the loop,
  relays statements between debaters, assembles the transcript, spawns judges.
- **Debater-Pro / Debater-Con**: persistent background agents with web search.
  Spawned once, kept alive across phases via follow-up messages so each retains
  its own research context (its evidence, its notes) without re-fetching.
- **Judge-Evidence**: scores source quality, factual accuracy, whether claims
  survived fact-check. Re-verifies disputed facts.
- **Judge-Logic**: scores logical validity, internal consistency, unsupported leaps,
  fallacies. Ignores who had prettier sources.
- **Judge-Rebuttal**: scores how effectively each side dismantled the other and
  defended its own case under cross-ex.

Judges are spawned fresh at phase 6 with the full transcript and no memory of the
debaters' private reasoning, only what was said on the record.

---

## 6. Personas

Each debater can be assigned a persona that controls *how* it argues, not *which*
side it argues or whether it has to cite. A persona sets the register, knowledge
depth, and rhetorical style; the citation contract and the assigned position stay
fixed underneath it.

- **Default persona**: a sharp, neutral debater arguing the strongest cited case
  for its side. Use when you just want the best version of each position.
- **Named personas**: set per debater, independently. Examples:
  - `smart educated professor`: steel-mans; academic, precise, concedes weak points
    to win strong ones.
  - `average conservative` / `average progressive`: argues the most common
    real-world version of the position, everyday framing, still must cite.
  - `sharp trial lawyer`: aggressive on cross-ex, hunts contradictions.
  - `cautious policy wonk`: data-first, hedged, wary of overclaiming.

This is how "both real-world and steel-man" get resolved: pick the persona per
debate. A professor vs. professor round is a steel-man clash; an average-conservative
vs. average-progressive round mirrors a debate you'd actually encounter; you can even
mismatch them (professor vs. average voter) to see how framing beats or loses to rigor.

Personas never exempt a side from citations or fact-checking, and judges score the
argument on the record, not the character. A persona is a lens, not a handicap.

At setup the skill offers: default for both, or set a persona per side.

---

## 7. Orchestration loop (skill mechanics)

The skill file is a set of instructions the orchestrator follows. High level:

```
1. Read the resolution. Ask: neutral or take a side? Set personas (default or named
   per side). Confirm depth.
2. Assign Pro/Con (random if neutral; opponent argues against you if you took a side).
3. Spawn Debater-Pro and Debater-Con in parallel (background), each with:
   - its assigned position
   - its persona (default or named)
   - instruction to do cited web research and return an opening statement
   - the citation contract (every claim -> URL)
4. Collect both openings. Append to transcript.
5. Send Con's opening to Pro and Pro's opening to Con; request fact-check + rebuttal.
6. Cross-ex: relay each side's last turn to the other, repeat. Stop when a full round
   adds no new point, or when you interrupt. Each round appended to transcript.
7. Request closings from both.
8. Spawn 3 judges in parallel with the full transcript. Collect votes + reasoning.
9. Tally. Write everything to a dated transcript file. Print verdict summary.
```

Persistent debaters via follow-up messages are what make phases 3-5 coherent: each
agent remembers its own evidence and can defend it under cross-ex.

Depth = "thorough" means: multiple search passes allowed in phase 1, at least one
full fact-check pass, and cross-ex that runs to natural exhaustion rather than a fixed
count.

---

## 8. Citation contract

Given to every debater, enforced by judges:

- Every factual or statistical claim ends with a source: `(Source: <title>, <URL>)`.
- Prefer primary sources (agency data, official texts, peer-reviewed work, direct
  reporting) over aggregators or opinion pieces.
- If a claim cannot be sourced, mark it `[UNSUPPORTED: reasoning only]` rather than
  dropping it. Judges weight these near zero.
- Misstating what a source says is the worst offense; the fact-check phase exists to
  catch it and Judge-Evidence penalizes it hard.

---

## 9. Output file

Saved to `projects/debate-arena/transcripts/YYYY-MM-DD_<slug>.md`:

- The resolution and your role
- Assigned sides
- Every phase verbatim, citations inline
- The fact-check flags
- Each judge's axis score, reasoning, and vote
- Final tally and verdict
- A short "what actually held up" summary at the top for fast re-reading

---

## 10. Path to a web app (later, not now)

The loop in section 7 is UI-agnostic. To become option 3:

- Replace the CLI skill wrapper with a backend that runs the same loop via the
  Anthropic API (subagents -> API calls or the Agent SDK).
- Stream each phase to a frontend instead of a terminal.
- The transcript file becomes a stored record / shareable page.

Nothing in the round structure, roles, citation contract, or judging changes. That
is the reason to build the skill first: it is the prototype of the real engine, for
free, on your existing usage.

---

## 11. Resolved / open questions

Resolved:
- **Steel-man vs. real-world**: solved by personas (section 6). Pick per debate.
- **Cross-ex length**: uncapped; runs until a full round adds no new point, or you
  stop it.

Still open (sensible defaults noted; override anytime):
1. **Name**: keep "Debate Arena" or pick something. Default: keep it.
2. **Hung panel**: a judge could abstain, leaving no majority. Default: report as
   "no decision, panel split" with each axis shown, rather than forcing a tiebreak.
3. **Topic guardrails**: any subjects it should refuse or handle carefully? Default:
   handle any political/policy topic, but never fabricate sources and refuse to help
   with clearly illegal targeting or harm. No topic-level censorship otherwise.
4. **Persona library**: start with the ~5 named personas in section 6, or do you
   want a specific roster? Default: ship those 5, add more as you use it.
