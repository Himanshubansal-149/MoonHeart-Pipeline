"""Pydantic contracts for every LLM output. Hard rules from agents/*.md live here as validators."""
from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

RECIPIENTS = ("research", "script", "factcheck", "voice", "visuals", "editor", "qa", "publisher",
              "analytics", "owner", "all")

# "Do not invent search volumes."
SEARCH_VOLUME_RE = re.compile(
    r"\b\d[\d,.]*\s*[kKmM]?\+?\s*(monthly\s+)?(searches|search volume|searches per month|queries/mo)", re.I)
WELCOME_RE = re.compile(r"welcome (back )?to (my|the|our) channel|hey (guys|everyone),? welcome", re.I)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ------------------------------------------------------------------ team messaging
class TeamMessage(Strict):
    to: Literal[RECIPIENTS]  # type: ignore[valid-type]
    kind: Literal["handoff", "warning", "question", "lesson", "request"]
    body: str = Field(min_length=5, max_length=1000)


class SelfCheck(Strict):
    rule: str
    passed: bool
    note: str = ""


class AgentEnvelope(Strict):
    """Fields every agent returns besides its main artifact."""
    messages: list[TeamMessage] = Field(default_factory=list, max_length=8)
    self_check: list[SelfCheck] = Field(default_factory=list)


# ------------------------------------------------------------------ research
Category = Literal["space", "earth_weather", "physics", "chemistry", "technology", "internet_computing",
                   "engineering", "biology_nature", "human_body", "everyday_life", "history_of_science"]


class Candidate(Strict):
    """Stage 1: a cheap idea plus the handles code needs to measure real interest."""
    id: str = Field(pattern=r"^c\d{2}$")
    title_idea: str = Field(min_length=10, max_length=100)
    question: str = Field(min_length=10)
    category: Category
    evergreen: bool
    wikipedia_articles: list[str] = Field(min_length=1, max_length=3,
                                          description="exact English Wikipedia article titles most related")
    youtube_queries: list[str] = Field(min_length=1, max_length=2,
                                       description="what a viewer would type into YouTube search")
    timely_hook: str | None = None
    origin: Literal["trending_video", "rising_keyword", "small_channel_breakout", "category_gap", "owner_idea"]
    evidence: list[str] = Field(min_length=1, max_length=6,
                                description="refs from the YouTube evidence that support this idea "
                                            "(v:<video id>, kw:<keyword>, cat:<category>), copied exactly")
    angle: str = Field(min_length=10, max_length=300,
                       description="what this video does that the evidence videos do not")


class CandidatesOutput(Strict):
    candidates: list[Candidate] = Field(min_length=16, max_length=24)
    ideation_notes: str = Field(default="", max_length=1500)

    @model_validator(mode="after")
    def _unique(self):
        ids = [c.id for c in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("candidate ids must be unique")
        return self


class Scores(Strict):
    demand: int = Field(ge=1, le=5, description="how many people want this answered (judgement + data)")
    curiosity_gap: int = Field(ge=1, le=5, description="how strongly the title makes people need the answer")
    originality: int = Field(ge=1, le=5, description="fresh angle vs existing YouTube videos")
    ease_of_visuals: int = Field(ge=1, le=5, description="explainable with diagrams/animation/free imagery")
    global_appeal: int = Field(ge=1, le=5, description="viewers 13-40 worldwide")
    india_appeal: int = Field(ge=1, le=5, description="relevance for the Hindi audio track audience")
    evergreen_value: int = Field(ge=1, le=5, description="still worth watching in 2 years")
    shorts_potential: int = Field(ge=1, le=5, description="can be cut into strong 30-60 s Shorts")
    accuracy_risk: int = Field(ge=1, le=5, description="5 = easy to get wrong or contested; higher is worse")


class TopicIdea(Strict):
    candidate_id: str = Field(pattern=r"^c\d{2}$")
    title_idea: str = Field(min_length=10, max_length=100)
    alt_titles: list[str] = Field(min_length=2, max_length=3)
    thumbnail_text: str = Field(min_length=1, max_length=40, description="max 4 words, true to the video")
    hook: str = Field(min_length=10, max_length=300, description="the first spoken sentence")
    question: str = Field(min_length=10, description="the core question the video answers")
    category: Category
    who_is_curious: str = Field(min_length=5)
    search_phrasing: list[str] = Field(min_length=1, max_length=6)
    search_phrasing_hi: list[str] = Field(default_factory=list, max_length=3,
                                          description="how a Hindi speaker would search (Devanagari or Hinglish)")
    why_now: str = Field(min_length=10)
    evergreen: bool
    timely_until: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    emotional_driver: Literal["awe", "surprise", "mystery", "utility", "fear_relief", "nostalgia", "humour"]
    misconception: str = Field(min_length=5, description="a common wrong belief the video can correct")
    shorts_angles: list[str] = Field(min_length=1, max_length=3)
    sources: list[HttpUrl] = Field(default_factory=list, description="leave empty: the writer finds fact sources "
                                   "after the owner picks a topic")
    authoritative_source_count: int = Field(default=0, ge=0)
    evidence: list[str] = Field(default_factory=list, description="the evidence refs behind this topic")
    visual_plan: str = Field(min_length=10)
    visualisable_without_presenter: bool
    data_evidence: str = Field(min_length=10, description="how the measured data supports or contradicts this pick; "
                                                          "quote numbers exactly as given")
    flop_risk: str = Field(min_length=10, description="the strongest reason this video might fail")
    confidence: Literal["low", "medium", "high"]
    scores: Scores
    risks: list[str] = Field(default_factory=list)

    @field_validator("thumbnail_text")
    @classmethod
    def _four_words(cls, v: str) -> str:
        if len(v.split()) > 4:
            raise ValueError("thumbnail_text must be 4 words or fewer")
        return v

    @model_validator(mode="after")
    def _no_volumes(self):
        blob = " ".join([self.question, self.why_now, self.who_is_curious, self.data_evidence, *self.search_phrasing])
        if SEARCH_VOLUME_RE.search(blob):
            raise ValueError("contains a search-volume figure; use only the measured data provided")
        if not self.evergreen and not self.timely_until:
            raise ValueError("timely (non-evergreen) topics need timely_until (YYYY-MM-DD)")
        return self


class RejectedIdea(Strict):
    idea: str
    reason: Literal["duplicate", "unverifiable", "piracy", "money_promise", "bypass_terms", "advice_risk",
                    "conspiracy", "gore", "copyright_footage", "kids_primary", "weak_data", "saturated", "other"]
    note: str = ""


class TopicsOutput(AgentEnvelope):
    """Stage 3 (analyst) output from the model."""
    topics: list[TopicIdea] = Field(min_length=10, max_length=10)
    rejected_ideas: list[RejectedIdea] = Field(default_factory=list)
    analyst_notes: str = Field(default="", max_length=2000, description="patterns you saw in the data")


class RankedTopic(TopicIdea):
    """A final topic after code adds measured data, source checks and the transparent score."""
    measured: dict = Field(default_factory=dict)
    source_status: dict[str, str] = Field(default_factory=dict)
    rank_score: float = 0.0
    rank_breakdown: dict[str, float] = Field(default_factory=dict)


class ResearchReport(AgentEnvelope):
    """What lands in topics.json."""
    generated_at: str
    data_coverage: dict
    weights_used: dict
    topics: list[RankedTopic] = Field(min_length=10, max_length=10)
    rejected_ideas: list[RejectedIdea] = Field(default_factory=list)
    analyst_notes: str = ""
    candidates_considered: int = 0


# ------------------------------------------------------------------ script
VisualType = Literal["diagram", "animation", "text_card", "open_imagery", "stock", "screen_recording"]


class Claim(Strict):
    text: str = Field(min_length=5)
    status: Literal["sourced", "analogy"]
    source_url: HttpUrl | None = None

    @model_validator(mode="after")
    def _sourced_has_url(self):
        if self.status == "sourced" and not self.source_url:
            raise ValueError(f"claim marked sourced has no source_url: {self.text[:60]!r}")
        return self


class Scene(Strict):
    id: str = Field(pattern=r"^s\d{2}$")
    narration: str = Field(min_length=10)
    on_screen_visual: str = Field(min_length=3, description="what the viewer sees; concrete enough to draw")
    visual_type: VisualType
    source_url: HttpUrl | None = None
    claims: list[Claim] = Field(default_factory=list)


class Chapter(Strict):
    title: str = Field(min_length=2, max_length=60)
    scene_ids: list[str] = Field(min_length=1)


class Misconception(Strict):
    myth: str = Field(min_length=5)
    correction: str = Field(min_length=5)
    source_url: HttpUrl
    scene_id: str


class ScriptOutput(AgentEnvelope):
    title_options: list[str] = Field(min_length=3, max_length=3)
    description: str = Field(min_length=50, max_length=5000)
    tags: list[str] = Field(min_length=3, max_length=30)
    chapters: list[Chapter] = Field(min_length=2)
    scenes: list[Scene] = Field(min_length=4)
    misconception: Misconception
    personal_observation_scene_id: str
    structure_label: str = Field(min_length=3, description="Short name of this video's structure")
    structure_differs_because: str = Field(min_length=10)
    extra_sources: list[HttpUrl] = Field(default_factory=list)

    @field_validator("title_options")
    @classmethod
    def _titles(cls, v: list[str]) -> list[str]:
        for t in v:
            if len(t) > 100 or len(t) < 15:
                raise ValueError(f"title must be 15-100 chars: {t!r}")
        if len({t.lower() for t in v}) != 3:
            raise ValueError("title options must be distinct")
        return v

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        if sum(len(t) for t in v) + len(v) > 500:
            raise ValueError("tags exceed YouTube's 500-character limit")
        return v

    @property
    def word_count(self) -> int:
        return sum(len(s.narration.split()) for s in self.scenes)

    @property
    def scene_ids(self) -> list[str]:
        return [s.id for s in self.scenes]

    @model_validator(mode="after")
    def _structure(self):
        ids = self.scene_ids
        if len(ids) != len(set(ids)):
            raise ValueError("scene ids must be unique")
        wc = self.word_count
        if not 600 <= wc <= 900:
            raise ValueError(f"narration is {wc} words; must be 600-900")
        opening = " ".join(self.scenes[0].narration.split()[:60])
        if WELCOME_RE.search(opening):
            raise ValueError("opening must show the result, not 'welcome to my channel'")
        for ch in self.chapters:
            missing = [i for i in ch.scene_ids if i not in ids]
            if missing:
                raise ValueError(f"chapter {ch.title!r} references unknown scenes {missing}")
        if self.misconception.scene_id not in ids:
            raise ValueError("misconception.scene_id is not a scene")
        if self.personal_observation_scene_id not in ids:
            raise ValueError("personal_observation_scene_id is not a scene")
        if not any(c for s in self.scenes for c in s.claims):
            raise ValueError("no claims listed; every factual statement must appear as a claim")
        return self


# ------------------------------------------------------------------ fact-check
Verdict = Literal["supported", "unsupported", "outdated", "misleading", "unverifiable"]


class ClaimVerdict(Strict):
    ref: str = Field(pattern=r"^s\d{2}\.c\d{2}$|^misconception$|^s\d{2}\.n\d{2}$",
                     description="claim reference exactly as given in the input (e.g. s03.c02)")
    verdict: Verdict
    evidence: str = Field(min_length=5, max_length=800,
                          description="what the source actually says (short paraphrase or quote), or why not")
    source_checked: HttpUrl | None = None
    fix: str = Field(default="", max_length=600, description="required change when the verdict is not supported")

    @model_validator(mode="after")
    def _fix_when_not_supported(self):
        if self.verdict != "supported" and len(self.fix.strip()) < 5:
            raise ValueError(f"{self.ref}: a '{self.verdict}' verdict needs a concrete fix")
        return self


class RequiredEdit(Strict):
    scene_id: str = Field(pattern=r"^s\d{2}$")
    problem: str = Field(min_length=5, max_length=600)
    fix: str = Field(min_length=5, max_length=600)


class FactcheckOutput(AgentEnvelope):
    verdicts: list[ClaimVerdict] = Field(min_length=1)
    required_edits: list[RequiredEdit] = Field(default_factory=list)
    viewer_actions: list[str] = Field(default_factory=list, description="experiments/commands suggested to "
                                      "viewers; never run them, list them for the owner to try first")
    overall: Literal["pass", "fail"]
    summary: str = Field(min_length=10, max_length=1500)


class FactcheckReport(FactcheckOutput):
    """What lands in factcheck.json: the model's verdicts plus code-side evidence."""
    loop: int = 1
    url_status: dict[str, str] = Field(default_factory=dict)
    unsourced_numbers: list[str] = Field(default_factory=list)
    near_duplicate_of: str | None = None
    similarity: float = 0.0
    decided_by_code: list[str] = Field(default_factory=list)


# ------------------------------------------------------------------ localisation (Hindi)
class HindiScene(Strict):
    id: str = Field(pattern=r"^s\d{2}$")
    narration_hi: str = Field(min_length=10)


class GlossaryEntry(Strict):
    en: str = Field(min_length=1, max_length=60)
    hi: str = Field(min_length=1, max_length=60)


class LocaliseOutput(AgentEnvelope):
    title_hi: str = Field(min_length=5, max_length=100)
    scenes: list[HindiScene] = Field(min_length=4)
    glossary: list[GlossaryEntry] = Field(default_factory=list, max_length=40)


# ------------------------------------------------------------------ visuals (shot list)
ShotKind = Literal["title_card", "big_number", "compare", "steps", "scale", "text", "image"]
GENERATED_KINDS = {"title_card", "big_number", "compare", "steps", "scale", "text"}


class Row(Strict):
    label: str = Field(min_length=1, max_length=28)
    value: str = Field(min_length=1, max_length=22, description="shown as written, e.g. '4.6 billion years'")
    number: float | None = Field(default=None, gt=0, description="scale only: the plain number behind value")


class Shot(Strict):
    kind: ShotKind
    seconds: float = Field(ge=1.5, le=30)
    heading: str = Field(default="", max_length=60)
    text: str = Field(default="", max_length=110)
    number: str = Field(default="", max_length=14)
    items: list[str] = Field(default_factory=list, max_length=5)
    rows: list[Row] = Field(default_factory=list, max_length=5)
    image_source: Literal["nasa", "commons"] | None = None
    image_query: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def _fields_for_kind(self) -> "Shot":
        k, need = self.kind, []
        if k == "title_card" and not self.heading:
            need.append("heading")
        if k == "big_number" and not (self.number and self.text):
            need.append("number and text (the label under the number)")
        if k == "compare" and len(self.rows) != 2:
            need.append("exactly 2 rows")
        if k == "steps" and not 2 <= len(self.items) <= 5:
            need.append("2-5 items")
        if k == "steps" and any(len(i) > 50 for i in self.items):
            need.append("items of at most 50 characters")
        if k == "scale" and not (self.heading and 2 <= len(self.rows) <= 5 and all(r.number for r in self.rows)):
            need.append("heading and 2-5 rows that each have a number")
        if k == "text" and not self.text:
            need.append("text")
        if k == "image" and not (self.image_source and self.image_query and self.text):
            need.append("image_source, image_query and text (a caption, also the fallback card)")
        if need:
            raise ValueError(f"{k} shot needs {', '.join(need)}")
        return self


class SceneShots(Strict):
    id: str = Field(pattern=r"^s\d{2}$")
    shots: list[Shot] = Field(min_length=1, max_length=8)


class ThumbnailPlan(Strict):
    texts: list[str] = Field(min_length=2, max_length=2, description="two different texts, max 4 words each")
    image_source: Literal["nasa", "commons"]
    image_query: str = Field(min_length=3, max_length=80)

    @field_validator("texts")
    @classmethod
    def _short(cls, v: list[str]) -> list[str]:
        for t in v:
            if not 1 <= len(t.split()) <= 4 or len(t) > 28:
                raise ValueError(f"thumbnail text must be 1-4 words and at most 28 characters: {t!r}")
        if v[0].strip().lower() == v[1].strip().lower():
            raise ValueError("the two thumbnail texts must differ")
        return v


class ShotListOutput(AgentEnvelope):
    scenes: list[SceneShots] = Field(min_length=4)
    thumbnail: ThumbnailPlan


# ------------------------------------------------------------------ picker (rebuilt team)
class PickedVideo(Strict):
    id: str = Field(pattern=r"^[\w-]{11}$")
    rank: int = Field(ge=1, le=10)
    subject: str = Field(min_length=3, max_length=60, description="what it is about, e.g. 'pulsar spin speed'")
    hook: str = Field(min_length=5, max_length=160, description="the one-line hook that makes people stop scrolling")
    why_it_works: str = Field(min_length=20, max_length=400)
    our_better_version: str = Field(min_length=20, max_length=400, description="how we make it better, in our own words")
    animated_visual_plan: str = Field(min_length=20, max_length=300, description="animation only, no real photos")
    risks: str = Field(default="", max_length=300)


class PickerOutput(AgentEnvelope):
    top10: list[PickedVideo] = Field(min_length=10, max_length=10)
    best_id: str = Field(pattern=r"^[\w-]{11}$")
    best_reason: str = Field(min_length=20, max_length=500)


# ------------------------------------------------------------------ team: breakdown
Evidence = Annotated[str, Field(pattern=r"^(frame [1-9]|title|description|tags|numbers|comparison|inferred)$")]
Confidence = Literal["high", "medium", "low"]


class Segment(Strict):
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)
    beat: Literal["hook", "setup", "build", "turn", "payoff", "loop", "outro"]
    what_happens: str = Field(min_length=10, max_length=300)
    on_screen_text: str = Field(default="", max_length=200, description="exact text read from a frame, else empty")
    narration: str = Field(max_length=300, description="what is said; mark guesses with 'likely:'")
    music_and_sound: str = Field(max_length=200)
    visual: str = Field(min_length=10, max_length=300, description="look, motion, framing, colours")
    evidence: list[Evidence] = Field(min_length=1, max_length=6)
    confidence: Confidence
    quality: int = Field(ge=1, le=10)
    what_works: str = Field(min_length=5, max_length=250)
    weakness: str = Field(min_length=3, max_length=250)
    our_improvement: str = Field(min_length=10, max_length=300, description="animation only, in our own words")


class Claim(Strict):
    claim: str = Field(min_length=5, max_length=200)
    seen_in: Evidence
    verdict: Literal["true", "false", "misleading", "unsure"]
    note: str = Field(default="", max_length=250)


class Scores(Strict):
    hook: int = Field(ge=1, le=10)
    visuals: int = Field(ge=1, le=10)
    script: int = Field(ge=1, le=10)
    sound: int = Field(ge=1, le=10)
    packaging: int = Field(ge=1, le=10)


class Speech(Strict):
    voice: str = Field(max_length=200, description="voice type, pace and emotion; say 'unknown' if not evident")
    style_of_lines: str = Field(min_length=10, max_length=300, description="how sentences are written: length, tense, person")
    evidence: list[Evidence] = Field(min_length=1, max_length=4)
    confidence: Confidence


class Music(Strict):
    style: str = Field(max_length=200, description="genre, tempo and energy curve; 'unknown' if not evident")
    credited_track: str = Field(default="", max_length=200, description="only if named in the description")
    licence_quote: str = Field(default="", max_length=200, description="exact words from the description that grant reuse")
    reuse: Literal["yes_licence_shown", "no"]
    evidence: list[Evidence] = Field(min_length=1, max_length=4)
    confidence: Confidence


class RemakeAdvice(Strict):
    angle: str = Field(min_length=20, max_length=400, description="our better or equal version, in our own words")
    keep: list[str] = Field(min_length=2, max_length=6, description="formats and devices worth keeping")
    change: list[str] = Field(min_length=2, max_length=6, description="what we do better")
    title_ideas: list[str] = Field(min_length=3, max_length=5)
    target_seconds: int = Field(ge=8, le=60)
    visual_style: str = Field(min_length=20, max_length=300, description="animated or generated only, never real photos")


class BreakdownOutput(AgentEnvelope):
    video_id: str = Field(pattern=r"^[\w-]{11}$")
    summary: str = Field(min_length=30, max_length=500)
    format: str = Field(min_length=10, max_length=300, description="e.g. 'list of 5 what-if scenes, one per beat'")
    segments: list[Segment] = Field(min_length=3, max_length=12)
    scores: Scores
    speech: Speech
    music: Music
    claims: list[Claim] = Field(default_factory=list, max_length=12)
    why_it_went_viral: list[str] = Field(min_length=2, max_length=6)
    shared_with_references: list[str] = Field(min_length=1, max_length=6)
    weaknesses: list[str] = Field(min_length=1, max_length=6)
    remake: RemakeAdvice
    unknowns: list[str] = Field(min_length=1, max_length=6, description="what we could not see or hear")


# ------------------------------------------------------------------ team: remaker
Emotion = Literal["awe", "wonder", "curiosity", "suspense", "tension", "dread", "urgency", "calm", "warmth",
                  "playful", "triumph", "sadness", "shock", "excitement", "joy"]


class Delivery(Strict):
    """How the narrator performs the line: the emotional voice reads this."""
    emotion: Emotion
    pace: Literal["slow", "medium", "fast"]
    emphasis: list[str] = Field(default_factory=list, max_length=4, description="words in the line to stress")
    pause_after_s: float = Field(default=0.2, ge=0, le=1.5)


class RemakeScene(Strict):
    n: int = Field(ge=1)
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)
    beat: Literal["hook", "setup", "build", "turn", "payoff", "loop", "outro"]
    narration: str = Field(default="", max_length=260, description="spoken English; empty for a silent beat")
    delivery: Delivery
    on_screen_text: str = Field(default="", max_length=140,
                                description="voice mode: 1-5 words; no-voice mode: the sentence that tells the story")
    visual: str = Field(min_length=15, max_length=400, description="what we see: the footage clip, or the animation")
    image_prompt: str = Field(default="", max_length=600,
                              description="animated mode only: prompt for an image/animation generator, 9:16")
    motion: str = Field(min_length=5, max_length=200, description="camera move and animation in the scene")
    sfx: str = Field(default="", max_length=120)
    music_cue: Literal["intro", "build", "hold", "drop", "quiet", "silence", "resolve"]
    fact_ids: list[str] = Field(default_factory=list, max_length=4)
    clip: str | None = Field(default=None, max_length=80, description="footage mode: the menu key of the clip shown")
    backup_clip: str | None = Field(default=None, max_length=80, description="footage mode: another menu key, or null")
    framing: Literal["globe", "fill"] | None = Field(
        default=None, description="footage mode. globe: a round object centred on stars; fill: crop to fill the screen")
    clip_start: Literal["start", "middle", "end"] | None = Field(default=None, description="footage mode: which part of the clip")
    clip_fit: int | None = Field(default=None, ge=1, le=10, description="footage mode: how well the clip shows the line, 10 perfect")


class StyleBible(Strict):
    look: str = Field(min_length=20, max_length=400)
    palette: list[str] = Field(min_length=3, max_length=6, description="hex colours like #0B1026")
    typography: str = Field(min_length=10, max_length=200)
    recurring: list[str] = Field(min_length=1, max_length=5, description="elements that stay the same across scenes")

    @field_validator("palette")
    @classmethod
    def _hex(cls, v: list[str]) -> list[str]:
        import re as _re
        for c in v:
            if not _re.fullmatch(r"#[0-9A-Fa-f]{6}", c):
                raise ValueError(f"{c} is not a #RRGGBB colour")
        return v


class MusicPlan(Strict):
    mood: str = Field(min_length=5, max_length=150)
    genre: str = Field(min_length=3, max_length=80)
    bpm: int = Field(ge=50, le=180)
    energy_curve: str = Field(min_length=10, max_length=250)
    source: Literal["royalty_free_library", "licensed_from_original"]


class VoicePlan(Strict):
    persona: str = Field(min_length=10, max_length=200, description="who is speaking and how, e.g. a hushed cinematic male narrator")
    gender: Literal["male", "female"]
    overall_emotion: Emotion


class SourcedFact(Strict):
    id: str = Field(pattern=r"^f\d{1,2}$")
    statement: str = Field(min_length=10, max_length=250)
    source_url: HttpUrl
    source_name: str = Field(min_length=3, max_length=100)
    quote: str = Field(min_length=10, max_length=300, description="the words on that page that support it")


class RemakeOutput(AgentEnvelope):
    based_on: str = Field(pattern=r"^[\w-]{11}$")
    title: str = Field(min_length=10, max_length=70)
    logline: str = Field(min_length=20, max_length=300)
    why_better: list[str] = Field(min_length=2, max_length=6)
    voice: VoicePlan
    style: StyleBible
    music: MusicPlan
    scenes: list[RemakeScene] = Field(min_length=3, max_length=14)
    facts: list[SourcedFact] = Field(default_factory=list, max_length=10)
    loops: bool = Field(description="the last scene flows straight back into the first")
    not_copied: list[str] = Field(min_length=1, max_length=6, description="what we deliberately did differently from the original")


class TopicSearch(AgentEnvelope):
    queries: list[str] = Field(min_length=4, max_length=12,
                               description="2-5 plain words each, as NASA/ESA would title a video on this topic")


# ------------------------------------------------------------------ footage scout
class SceneSearch(Strict):
    n: int = Field(ge=1)
    need: str = Field(min_length=5, max_length=200, description="the real footage this scene needs, concretely")
    queries: list[str] = Field(min_length=1, max_length=3, description="2-5 plain words each, as NASA/ESA title it")


class FootageSearch(AgentEnvelope):
    scenes: list[SceneSearch] = Field(min_length=1, max_length=14)


class FootagePick(Strict):
    n: int = Field(ge=1)
    clip: str = Field(min_length=3, max_length=80, description="a candidate key from the list")
    backup: str | None = Field(default=None, max_length=80, description="a different candidate key, or null")
    framing: Literal["globe", "fill"] = Field(description="globe: a round object centred on stars; fill: crop to fill the screen")
    start: Literal["start", "middle", "end"] = Field(description="which part of the clip to use")
    fit: int = Field(ge=1, le=10, description="how well it shows the scene: 10 perfect, 5 loosely related")
    why: str = Field(min_length=10, max_length=300)


class FootagePicks(AgentEnvelope):
    picks: list[FootagePick] = Field(min_length=1, max_length=14)
    gaps: list[str] = Field(default_factory=list, max_length=8, description="scenes nothing fits well, and what would")


# ------------------------------------------------------------------ editor
class SceneEdit(Strict):
    n: int = Field(ge=1)
    headline: str = Field(min_length=1, max_length=40, description="big text at the top: 1-5 words, KEY WORDS in capitals, one emoji")
    move: Literal["push_in", "pull_out", "drift"]
    look: Literal["natural", "punch", "darken", "drain_colour", "warm", "cool"]
    enter: Literal["cut", "flash", "fade_in"]
    exit: Literal["cut", "fade_out", "black_at_word"]
    black_word: str | None = Field(default=None, max_length=30, description="for black_at_word: the spoken word where the picture cuts to black")
    music: Literal["full", "filtered", "stop", "quiet", "riser", "silence"]
    speed: float = Field(ge=0.5, le=4.0, description="1 normal, 2 twice as fast, 0.5 slow motion")


class EditPlan(AgentEnvelope):
    scenes: list[SceneEdit] = Field(min_length=1, max_length=14)
    loop_back: bool = Field(description="end on the opening shot so the Short loops")
    bpm: int = Field(ge=110, le=150, description="phonk tempo")
    idea: str = Field(min_length=10, max_length=300, description="the edit's rhythm in one sentence")


# ------------------------------------------------------------------ reviewer
class FrameIssue(Strict):
    frame: int = Field(ge=1, description="the frame number it is seen in")
    kind: Literal["baked_text", "off_topic", "hard_to_read", "framing", "dull", "glitch", "other"]
    severity: Literal["low", "medium", "high"]
    what: str = Field(min_length=10, max_length=300)
    fix: Literal["replace_clip", "crop_edge", "change_headline", "change_look", "none"]
    search: str | None = Field(default=None, max_length=60, description="replace_clip: 2-5 words to search NASA/ESA for")
    edge: Literal["top", "bottom", "left", "right"] | None = Field(default=None, description="crop_edge: which edge holds the problem")
    new_headline: str | None = Field(default=None, max_length=40, description="change_headline: the better headline")


class SceneReview(Strict):
    n: int = Field(ge=1)
    score: int = Field(ge=1, le=10)
    matches_line: bool = Field(description="the picture shows what the voice is saying")
    issues: list[FrameIssue] = Field(default_factory=list, max_length=5)


class ReviewScores(Strict):
    hook: int = Field(ge=1, le=10)
    visuals: int = Field(ge=1, le=10)
    story: int = Field(ge=1, le=10)
    text_and_captions: int = Field(ge=1, le=10)
    pacing: int = Field(ge=1, le=10)


class ReviewOutput(AgentEnvelope):
    scenes: list[SceneReview] = Field(min_length=1, max_length=14)
    scores: ReviewScores
    verdict: Literal["ready", "fix", "redo"]
    summary: str = Field(min_length=20, max_length=500)
    best_moment: str = Field(min_length=5, max_length=200)
    top_fixes: list[str] = Field(default_factory=list, max_length=5)


# ------------------------------------------------------------------ packager
class PackageOutput(AgentEnvelope):
    title: str = Field(min_length=15, max_length=70, description="the YouTube title: curiosity, not clickbait; at most 1 emoji")
    opening: str = Field(min_length=30, max_length=400, description="2-4 short lines in MoonHeart's voice that pull the viewer in")
    hashtags: list[str] = Field(min_length=3, max_length=5, description="#Shorts plus 2-4 more")
    tags: list[str] = Field(min_length=5, max_length=15, description="search tags, plain words, no #")
    pinned_comment: str = Field(min_length=15, max_length=300, description="a question that makes people answer")
    title_options: list[str] = Field(min_length=2, max_length=4, description="other titles you considered")
