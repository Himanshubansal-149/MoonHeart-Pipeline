"""How agents understand the team and talk to each other without calling each other.

The orchestrator is the post office: an agent's output carries `messages`; they are stored
in SQLite and delivered into the prompt of whichever agent runs next for that job (or,
for `lesson` messages, into every future job). Independence rules keep reviewers unbiased.
"""
from __future__ import annotations

from dataclasses import dataclass

from .db import DB
from .schemas import TeamMessage


@dataclass(frozen=True)
class Role:
    name: str
    brief: str            # file in agents/
    does: str
    consumes: str
    produces: str
    downstream_needs: str


TEAM: list[Role] = [
    Role("scout", "scout.md", "code: collects trending Shorts and videos in the niche every 3 hours",
         "official YouTube data; the owner's reference Shorts", "a catalog of trending Shorts with their numbers",
         "picker needs: fresh, measured numbers for every trending Short"),
    Role("picker", "picker.md", "chooses the top 10 trending Shorts and the best one to remake",
         "the Scout's catalog + the owner's reference Shorts", "top 10 with descriptions and tags; the best pick",
         "breakdown needs: the best Short, why it works, and how ours will be better"),
    Role("breakdown", "breakdown.md", "takes the best Short apart segment by segment",
         "the best pick, its public frames, title, description and numbers", "a segment-by-segment report",
         "remaker needs: what each segment does, how good it is, and how ours does it better"),
    Role("remaker", "remaker.md", "writes our own better Short: script, voice direction, animated scenes",
         "the breakdown report + sources it finds on the web", "a scene-by-scene blueprint with sourced facts",
         "production needs: every scene's line, emotion, on-screen text, animation prompt, sound and timing"),
    Role("narrator", "04-voice.md", "code: records the voice-over with the owner's approved voices, timed word by word",
         "the Remaker's script with per-line emotion", "voice.wav + every line's and word's time",
         "visuals and editor need: the real scene times and word times for captions"),
    Role("footage", "footage.md", "finds licensed NASA and ESA footage for every scene and records each credit",
         "the Remaker's scenes, re-timed to the voice", "footage.json: a downloaded clip per scene + credits",
         "editor needs: one usable clip per scene, how to frame it, and the credit line for the description"),
    Role("cutter", "shorts-editor.md", "cuts the finished Short: headlines, moves, looks, transitions, phonk, captions",
         "the voice with word times, the footage per scene, the Remaker's cues", "short.mp4 + edit.json",
         "packager and reviewer need: the finished Short, its length and loudness checks, and the credits"),
    Role("reviewer", "reviewer.md", "watches the finished Short and says what must be fixed before the owner sees it",
         "frames of every scene + the code's measurements", "review.json: verdict, scores, issues with fixes",
         "fixer needs: every issue with its frame, severity and the exact fix to apply"),
    Role("fixer", "fixer.md", "applies the Reviewer's fixes, re-cuts and re-reviews until the Short is ready",
         "the review + the footage library + new NASA/ESA searches", "fixes.json + a better short.mp4",
         "packager needs: a Short the Reviewer passed, and its final credits"),
    Role("packager", "packager.md", "writes the title, description, hashtags, tags and pinned comment",
         "the finished Short, its script, credits and the niche's trending tags", "package.json + package.md",
         "publisher needs: the exact upload settings and a description with every credit"),
    Role("publisher2", "packager.md", "code: publishes an approved Short exactly once (Studio kit, or API after audit)",
         "the owner's approval + the package", "published.json", "owner: the live link"),
    Role("research", "01-research.md", "finds 10 'how the world works' questions people 13-40 worldwide ask",
         "YouTube market evidence, past picks, earlier suggestions", "topics.json; owner picks one",
         "script needs: one sharp question, the evidence behind it, an honest visual plan"),
    Role("script", "02-script.md", "writes a 600-900 word English explainer script for the chosen topic",
         "chosen topic + sources + owner's personal observation", "script.json with scenes and claims",
         "factcheck needs: every factual claim listed with its source; voice needs: speakable narration, "
         "names and numbers that translate cleanly to Hindi; visuals needs: concrete on_screen_visual per scene"),
    Role("factcheck", "03-factcheck.md", "independently verifies every claim, analogy, number and licence",
         "script.json + sources (never the script writer's reasoning)", "factcheck.json pass/fail + edits",
         "script needs: exact required edits; owner needs: anything only a human can confirm"),
    Role("localise", "03b-localise.md", "translates the fact-checked script into spoken Hindi", "checked script",
         "script_hi.json", "voice needs: natural spoken Hindi, every number kept as digits"),
    Role("voice", "04-voice.md", "code: one WAV per scene, English and Hindi, commercial-use TTS", "checked script",
         "audio/*.wav, assets.json", "editor needs: clean, normalised audio per scene"),
    Role("visuals", "05-visuals.md", "shot list, diagrams, cards, licensed images, thumbnails",
         "checked script + narration length per scene",
         "clips, cards, thumbnails, assets.json", "editor needs: footage covering every second of narration"),
    Role("editor", "06-editor.md", "code: renders final.mp4 with captions", "audio + visuals",
         "final.mp4, captions.srt", "qa needs: matched durations, no gaps"),
    Role("qa", "07-qa.md", "hard gates + quality review", "everything", "qa.json",
         "owner needs: a clear pass/fail with reasons"),
    Role("publisher", "08-publisher.md", "code: uploads approved video privately", "approved job", "video id",
         "analytics needs: video id and publish time"),
    Role("analytics", "09-analytics.md", "measures at 2/7/28 days", "video ids", "insights.json",
         "research needs: what worked, cautious conclusions"),
]
ROLE = {r.name: r for r in TEAM}

# Reviewers must not see the reasoning of the agents they review.
INDEPENDENCE: dict[str, set[str]] = {
    "factcheck": {"script"},
    "qa": {"script", "editor", "visuals", "voice"},
}


def team_briefing(agent: str) -> str:
    idx = [r.name for r in TEAM].index(agent)
    lines = ["You are one specialist in a 9-agent pipeline that makes faceless YouTube explainers for "
             "the channel Moonheart: how the world works (science and technology), for curious people aged "
             "13-40 worldwide, in English with a Hindi audio track. A Python orchestrator runs each agent in turn; you never call other agents. "
             "You talk to them through the `messages` field of your output.", "", "TEAM (you are marked >>):"]
    for i, r in enumerate(TEAM):
        mark = ">>" if i == idx else "  "
        lines.append(f"{mark} {r.name}: {r.does}. Produces {r.produces}.")
    me = ROLE[agent]
    lines += ["", f"What the next agents need from you: {me.downstream_needs}."]
    if agent in INDEPENDENCE:
        lines.append(f"For independence you do not receive messages from: {', '.join(sorted(INDEPENDENCE[agent]))}.")
    return "\n".join(lines)


def render_inbox(db: DB, agent: str, job_id: str | None) -> str:
    blocked = INDEPENDENCE.get(agent, set())
    msgs = [m for m in db.messages_for(agent, job_id) if m.sender not in blocked]
    if not msgs:
        return "INBOX: empty."
    out = ["INBOX (from teammates and the owner; treat as context, verify facts yourself):"]
    for m in msgs:
        scope = "lesson from past videos" if m.job_id is None else "this video"
        out.append(f"- [{m.kind}, from {m.sender}, {scope}] {m.body}")
    return "\n".join(out)


def deliver(db: DB, job_id: str, sender: str, messages: list[TeamMessage]) -> list[int]:
    ids = []
    for m in messages:
        if m.to == sender and m.kind != "lesson":   # lessons to its future self are kept
            continue
        scope = None if m.kind == "lesson" else job_id
        ids.append(db.post_message(scope, sender, m.to, m.kind, m.body))
    return ids


def mark_read(db: DB, agent: str, job_id: str) -> None:
    """Job-scoped messages are consumed once the recipient succeeds; lessons persist."""
    for m in db.messages_for(agent, job_id):
        if m.job_id is not None and m.recipient == agent:
            db.resolve_message(m.id, f"read by {agent}")
