# Open-source repos and tools for a zero-budget, local, faceless science/tech explainer pipeline (as of 22 Dec 2026)

Scope: Windows 11, RTX 5050 8 GB, 16 GB RAM; existing stack = `claude -p` (LLM), SQLite, Kokoro TTS, FFmpeg. Output = 6-10 min EN explainers + Hindi audio track + captions + Shorts. Channel will be monetised, so non-commercial licences and paid APIs are flagged.

All star counts, last-push dates, licence SPDX IDs and archive flags below were pulled live from the GitHub REST API (`api.github.com/repos/<owner>/<repo>`) on 2026-12-22. "Pushed" = last push to any branch (a close proxy for the last commit).

## Q1. Automated video generators: which are maintained, which need paid APIs?

### Takeaway
MoneyPrinterTurbo is the only full generator that is massively adopted (150k stars), actively maintained (pushed 22 Dec 2026), MIT-licensed and able to run free (Edge TTS, Pexels/Pixabay, local faster-whisper, Ollama, plus self-hosted Kokoro/Chatterbox). Most others are stale, archived, AGPL, or depend on OpenAI/ElevenLabs. All of them are built for stock-footage "listicle" Shorts, not diagram-heavy explainers, so they are useful to borrow from, not to adopt whole.

### Cited Findings
**Repo stats table (GitHub API, 2026-12-22)**

| Repo | Stars | Last push | Licence | Stack | Status |
|---|---|---|---|---|---|
| [harry0703/MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | 150,209 | 2026-12-22 | MIT | Python | Active |
| [FujiwaraChoki/MoneyPrinterV2](https://github.com/FujiwaraChoki/MoneyPrinterV2) | 32,764 | 2026-09-15 | **AGPL-3.0** | Python | Active-ish |
| [RayVentura/ShortGPT](https://github.com/RayVentura/ShortGPT) | 8,278 | 2025-02-10 | MIT | Python | **Stale (~22 months)** |
| [gyoridavid/short-video-maker](https://github.com/gyoridavid/short-video-maker) | 1,546 | 2026-12-01 | MIT (+Remotion licence) | TypeScript | **Archived** |
| [alamshafil/auto-shorts](https://github.com/alamshafil/auto-shorts) | 343 | 2024-12-07 | MIT | JavaScript | **Archived** |
| [SamurAIGPT/Text-To-Video-AI](https://github.com/SamurAIGPT/Text-To-Video-AI) | 11 | 2026-10-08 | MIT | Notebook | Negligible traction |
| [linyqh/NarratoAI](https://github.com/linyqh/NarratoAI) | 12,183 | 2026-10-24 | MIT | Python | Active (film-commentary/narration editing) |
| [mutonby/openshorts](https://github.com/mutonby/openshorts) | 10,760 | 2026-12-20 | MIT | Python | Active (long-to-Shorts clipping) |
| [Anil-matcha/AI-Youtube-Shorts-Generator](https://github.com/Anil-matcha/AI-Youtube-Shorts-Generator) (redirected from SamurAIGPT) | 6,856 | 2026-12-18 | MIT | Python | Active (long-to-Shorts clipping) |
| [Anil-matcha/Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI) | 39,727 | 2026-12-22 | MIT | JavaScript | Active (generative-AI app hub; not a pipeline) |

**MoneyPrinterTurbo details**
- LLMs: many cloud providers (OpenAI, Anthropic, Gemini, DeepSeek, Qwen, etc.) plus Ollama as a local runtime option — [README](https://github.com/harry0703/MoneyPrinterTurbo)
- TTS: Edge TTS (free, no key, default), paid options (Azure V2, ElevenLabs, MiniMax, Fish Audio…), and **self-hosted Chatterbox and Kokoro** — [README](https://github.com/harry0703/MoneyPrinterTurbo)
- Subtitle timing: two modes — `edge` uses the TTS engine's word-boundary timestamps (fast, no GPU, default); `whisper` runs local faster-whisper for more accurate timing (large-v3 ~3 GB, large-v3-turbo ~1.6 GB download) — [README](https://github.com/harry0703/MoneyPrinterTurbo)
- Footage: Pexels, Pixabay (free keys), Coverr, local uploads, plus optional AI-video services — [README](https://github.com/harry0703/MoneyPrinterTurbo)
- Windows: x64 desktop build, `webui.bat`, Docker via WSL; avoid paths with spaces/special characters. Hardware: 4+ cores, 8-16 GB RAM, GPU optional (4 GB VRAM recommended, mainly for Whisper) — [README](https://github.com/harry0703/MoneyPrinterTurbo)
- Paid APIs not strictly required; free path = Edge TTS + Pexels/Pixabay + local Whisper — [README](https://github.com/harry0703/MoneyPrinterTurbo)

**MoneyPrinterV2**
- Automates Twitter bot, YouTube Shorts, Amazon/Twitter affiliate marketing, and local-business cold outreach; CRON scheduler; Python 3.12; AGPL-3.0; README credits gpt4free and KittenTTS — [README](https://github.com/FujiwaraChoki/MoneyPrinterV2)

**ShortGPT**
- Uses OpenAI for scripting/editing, ElevenLabs or free EdgeTTS for voice (EdgeTTS lists Hindi among 30+ languages), Pexels and Bing Image for assets — [README (stable branch)](https://github.com/RayVentura/ShortGPT)

**short-video-maker (gyoridavid)**
- Stack: Remotion for composition, kokoro-js for narration, whisper.cpp captions, Pexels footage, FFmpeg; exposes an **MCP server** (`create-short-video`, `get-video-status`) and REST API; scene model = narration text + search terms per scene — [README](https://github.com/gyoridavid/short-video-maker)
- Archived ("feel free to fork it"); English-only because kokoro-js lacked other languages; needs a free Pexels key; 3-4 GB RAM — [README](https://github.com/gyoridavid/short-video-maker)

### Inferences
- Paid-API dependence: MoneyPrinterTurbo = optional; ShortGPT = effectively requires OpenAI (paid) for its automation; MoneyPrinterV2 leans on gpt4free (unofficial reverse-engineered access, ToS/reliability risk) — avoid for a monetised channel.
- AGPL-3.0 (MoneyPrinterV2, also aeneas below): fine to *use* locally; copying its code into your pipeline obliges you to release your pipeline under AGPL if you distribute it or run it as a network service. Safer to borrow ideas only.
- Worth borrowing from MoneyPrinterTurbo: the dual subtitle-timing strategy (TTS timestamps first, faster-whisper fallback), the Pexels/Pixabay search-term-per-segment B-roll matcher, and its Kokoro/Chatterbox self-hosted TTS adapters. From short-video-maker: the scene JSON schema (text + search terms) and the MCP-server wrapper pattern, which maps neatly onto `claude -p` tool use.
- For Shorts cut from long videos, openshorts and AI-Youtube-Shorts-Generator are the actively maintained clip-extraction references (both MIT); their specific clip-scoring methods were not checked here.
- Edge TTS (used by MoneyPrinterTurbo/ShortGPT) calls Microsoft's online Read-Aloud endpoint without an official licence for commercial redistribution; treat as a ToS risk and not "local".

### Gaps
- Did not verify whether MoneyPrinterTurbo implements Ken Burns/zoom-pan on stills or which Python library does the assembly (README mentions only ffmpeg).
- MoneyPrinterV2's current LLM/TTS/upload mechanics (README omits them; Selenium + Firefox profile upload is my recollection, not verified).
- AutoShorts and Text2Video output quality not assessed (archived / negligible traction).
- No newer 2025-2026 *long-form explainer* generator with major traction was found beyond the LLM-to-Manim projects in Q2.

## Q2. Explainer animation: which tool is best for an LLM agent writing diagrams and animations reliably?

### Takeaway
Manim Community (Python, MIT, 44.6k stars, pushed daily) is the best fit: it is Python like the rest of the pipeline, and every major LLM-to-animation research project (TheoremExplainAgent, Code2Video, Math-To-Manim, generative-manim) targets it, so prompts, agent patterns and failure-repair loops already exist. Remotion is free only for individuals/companies of up to 3 people; Motion Canvas and Revideo are MIT but TypeScript and less active.

### Cited Findings
| Repo | Stars | Last push | Licence | Stack |
|---|---|---|---|---|
| [ManimCommunity/manim](https://github.com/ManimCommunity/manim) | 44,652 | 2026-12-22 | MIT | Python |
| [3b1b/manim](https://github.com/3b1b/manim) (ManimGL, original) | 98,015 | 2026-09-09 | MIT | Python |
| [showlab/Code2Video](https://github.com/showlab/Code2Video) | 2,590 | 2026-11-17 | MIT | Python |
| [HarleyCoops/Math-To-Manim](https://github.com/HarleyCoops/Math-To-Manim) | 3,361 | 2026-12-21 | MIT | Python |
| [TIGER-AI-Lab/TheoremExplainAgent](https://github.com/TIGER-AI-Lab/TheoremExplainAgent) | 1,531 | 2025-07-27 | MIT | Python |
| [marcelo-earth/generative-manim](https://github.com/marcelo-earth/generative-manim) | 954 | 2026-12-21 | Apache-2.0 | Python |
| [motion-canvas/motion-canvas](https://github.com/motion-canvas/motion-canvas) | 21,492 | 2026-07-02 | MIT | TypeScript |
| [remotion-dev/remotion](https://github.com/remotion-dev/remotion) | 80,802 | 2026-12-22 | Custom (NOASSERTION) | TypeScript/React |
| [midrender/revideo](https://github.com/midrender/revideo) (redirected from redotvideo/revideo) | 4,302 | 2026-07-15 | MIT | TypeScript |

- **Code2Video**: agentic framework writing executable Manim code (Manim CE v0.19.0) from a knowledge point; three agents — Planner (storyboard), Coder ("debuggable code synthesis"), Critic ("layout refinement with anchors", uses a VLM); best code quality reported with Claude-4-Opus, best VLM critic gemini-2.5-pro; optional IconFinder API; evaluated on MMMC benchmark (117 topics) with TeachQuiz, aesthetics and efficiency metrics — [README](https://github.com/showlab/Code2Video)
- **TheoremExplainAgent**: generates long-form Manim videos explaining theorems; ACL 2025 main (Oral); paper [arXiv 2502.19400](https://arxiv.org/abs/2502.19400); TheoremExplainBench dataset on HF; Python 3.12 + Manim CE + LaTeX — [README](https://github.com/TIGER-AI-Lab/TheoremExplainAgent). Last push July 2025 (research code, now static).
- **Math-To-Manim**: very active (Dec 2026 film releases), showcase of 3D Manim films on advanced maths topics — [README](https://github.com/HarleyCoops/Math-To-Manim)
- **generative-manim**: suite for creating Manim videos from text with GPT-4o/Claude, plus open models via Featherless; web demo and hosted "Animo" platform — [README](https://github.com/marcelo-earth/generative-manim)
- **Remotion licence**: Free License for "individuals and companies of up to 3 people"; otherwise Company License — "Remotion for Automators" $0.01/render (min $100/month), "Remotion for Creators" $25/seat/month, Enterprise from $500/month — [Remotion pricing](https://www.remotion.dev/docs/license/pricing). Remotion 5.0 introduced licence changes and render telemetry — [Remotion license index](https://www.remotion.dev/docs/license)

### Inferences
- A solo creator qualifies for Remotion's free tier, but Remotion adds a Node/Chromium stack; for a Python pipeline, Manim CE + FFmpeg avoids a second runtime and any future licence exposure if the team grows past 3.
- Code2Video's Planner→Coder→Critic loop is the most borrowable pattern: run `claude -p` as Planner and Coder, render with Manim, then feed a rendered frame back to Claude (it accepts images) as the Critic to catch overlapping/out-of-frame elements — replaces the Gemini VLM, so no extra paid API. Its "anchor" layout idea (placing objects on a fixed grid of named anchor points rather than free coordinates) is the key reliability trick, though its exact implementation was not inspected.
- Practical reliability rules for LLM-written Manim (from the shared approach of these repos): pin Manim CE version in the prompt, render each scene independently, catch exceptions and feed the traceback back to the LLM for repair, cap retries, and fall back to a static diagram.
- LaTeX (MiKTeX) is needed on Windows for `MathTex`; CPU rendering is fine at 1080p30 for diagram scenes.

### Gaps
- No head-to-head reliability numbers (render success rate) between Code2Video and TheoremExplainAgent were found in the READMEs; the arXiv papers would have them but were not fetched.
- Motion Canvas activity is slowing (last push July 2026); whether it is still maintained long-term is unclear.

## Q3. Free, local TTS for English and Hindi: which gives natural Hindi?

### Takeaway
Kokoro-82M does support Hindi but its four Hindi voices are graded only "C" (minutes of data, weak G2P). For natural Hindi, AI4Bharat's **Indic Parler-TTS** (Apache-2.0, ~0.9B params, Hindi speakers Rohit and Divya recommended, Native Speaker Score ~84%) is the best fully free-for-commercial option; **IndicF5** (MIT per HF card) and **Chatterbox multilingual** (MIT, lists `hi`) are strong alternatives worth an A/B listening test. XTTS-v2 is under the non-commercial Coqui Public Model License — avoid.

### Cited Findings
| Repo / model | Stars | Last push | Licence | Hindi? |
|---|---|---|---|---|
| [hexgrad/kokoro](https://github.com/hexgrad/kokoro) (Kokoro-82M) | 10,958 | 2025-08-06 | Apache-2.0 | Yes, grade C |
| [remsky/Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI) | 5,821 | 2026-12-01 | Apache-2.0 | (wrapper) |
| [rhasspy/piper](https://github.com/rhasspy/piper) | 11,347 | 2025-08-26 | MIT | **Archived** |
| [OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl) (Piper successor) | 6,707 | 2026-12-21 | **GPL-3.0** | hi_IN voice listed |
| [huggingface/parler-tts](https://github.com/huggingface/parler-tts) | 5,599 | 2024-12-10 | Apache-2.0 | via Indic Parler-TTS |
| [AI4Bharat/Indic-TTS](https://github.com/AI4Bharat/Indic-TTS) | 445 | 2024-11-08 | MIT | Yes (older FastPitch/HiFiGAN) |
| [ai4bharat/IndicF5](https://github.com/ai4bharat/IndicF5) | 176 | 2025-09-24 | MIT on HF card (no LICENSE detected on GitHub) | Yes |
| [coqui-ai/TTS](https://github.com/coqui-ai/TTS) | 46,354 | 2024-08-16 | MPL-2.0 (code) | Stale; company shut |
| [idiap/coqui-ai-TTS](https://github.com/idiap/coqui-ai-TTS) (maintained fork) | 2,363 | 2026-12-21 | MPL-2.0 | — |
| [SWivid/F5-TTS](https://github.com/SWivid/F5-TTS) | 15,794 | 2026-12-18 | MIT (code) | Base model not Hindi |
| [resemble-ai/chatterbox](https://github.com/resemble-ai/chatterbox) | 29,102 | 2026-11-04 | MIT | Yes (multilingual) |
| [SparkAudio/Spark-TTS](https://github.com/SparkAudio/Spark-TTS) | 10,968 | 2025-04-09 | Apache-2.0 | — |

- Kokoro Hindi voices: `hf_alpha`, `hf_beta` (female), `hm_omega`, `hm_psi` (male), all overall grade C; `lang_code='h'` with espeak-ng `hi` fallback; total Hindi training data 1-10 hours; non-English support "may be limited by weak G2P and/or limited training data"; 9 languages total — [Kokoro VOICES.md](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md)
- Piper's maintained successor lists a Hindi (hi_IN) voice — [piper1-gpl VOICES.md](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md)
- Indic Parler-TTS: 21 languages incl. Hindi and English; Hindi speakers Rohit, Divya, Aman, Rani (Rohit and Divya recommended); ~0.9B params; Apache-2.0; Hindi Native Speaker Score 83.43 (pretrained) / 84.79 (fine-tuned); no VRAM figures given; ~235k downloads — [HF model card](https://huggingface.co/ai4bharat/indic-parler-tts) and [HF API](https://huggingface.co/api/models/ai4bharat/indic-parler-tts)
- IndicF5: HF card licence `mit`, gated access ("auto" approval) — [HF API](https://huggingface.co/api/models/ai4bharat/IndicF5)
- XTTS-v2 licence: `coqui-public-model-license` — [HF API](https://huggingface.co/api/models/coqui/XTTS-v2)
- Chatterbox: MIT; language list includes `hi` among 23 languages — [HF API](https://huggingface.co/api/models/ResembleAI/chatterbox)

### Inferences
- XTTS-v2's CPML is a non-commercial licence (Coqui, which sold commercial licences, shut down), so it is unsuitable for a monetised channel. F5-TTS code is MIT but its pretrained base checkpoints were trained on Emilia (CC-BY-NC) — check the model card before commercial use; IndicF5 is a separate MIT-labelled Indic model.
- Piper1-gpl is GPL-3.0: invoking it as a separate CLI process is generally fine; linking its code into your own distributed software would carry GPL obligations. Piper's Hindi is robotic-but-clear and very fast on CPU — usable as a fallback only.
- Recommended stack: keep Kokoro for English (grade A/B voices like `af_heart` are the strongest of its set), use Indic Parler-TTS (Divya/Rohit) or IndicF5 for Hindi, and run a blind listening test against Chatterbox multilingual. 0.9B Parler fits in 8 GB VRAM in fp16 (inference, not verified).
- RTX 5050 is Blackwell (sm_120): PyTorch needs a CUDA 12.8+ build; older pinned torch versions in research repos may fail on GPU and must be upgraded or run on CPU.
- Hindi narration should be generated from a Hindi script (translated text), not by feeding English text to a Hindi voice; numbers/units/English technical terms need a normalisation pass (Devanagari vs Latin script) before TTS.

### Gaps
- No independent MOS comparison of Kokoro-hi vs Indic Parler-TTS vs IndicF5 vs Chatterbox-hi was found.
- VRAM/speed for Indic Parler-TTS and IndicF5 on 8 GB cards not documented.
- Exact Chatterbox multilingual model licence for the multilingual checkpoint (vs English) not separately verified.

## Q4. Subtitles, word-level alignment, karaoke captions, and Hindi translation

### Takeaway
Because the script text is already known, the best approach is *forced alignment* rather than transcription: WhisperX (BSD-2, 27k stars, active) or stable-ts (MIT, but archived May 2026) give word-level timestamps; faster-whisper (MIT, active) is the engine underneath. aeneas is AGPL. IndicTrans2 (MIT) is the open EN→HI translator, though `claude -p` itself may translate science prose better.

### Cited Findings
| Repo | Stars | Last push | Licence | Status |
|---|---|---|---|---|
| [openai/whisper](https://github.com/openai/whisper) | 115,303 | 2026-08-31 | MIT | Active |
| [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) | 27,690 | 2026-12-21 | MIT | Active |
| [m-bain/whisperX](https://github.com/m-bain/whisperX) | 27,036 | 2026-11-21 | BSD-2-Clause | Active |
| [jianfch/stable-ts](https://github.com/jianfch/stable-ts) | 2,292 | 2026-05-30 | MIT | **Archived** |
| [readbeyond/aeneas](https://github.com/readbeyond/aeneas) | 2,883 | 2026-11-16 | **AGPL-3.0** | Active-ish |
| [AI4Bharat/IndicTrans2](https://github.com/AI4Bharat/IndicTrans2) | 508 | 2025-10-03 | MIT | Static since Oct 2025 |

- MoneyPrinterTurbo's proven method: use the TTS engine's own word timestamps first; fall back to local faster-whisper for accuracy — [README](https://github.com/harry0703/MoneyPrinterTurbo)
- short-video-maker generates captions by running whisper.cpp over the narration audio so captions match speech timing — [README](https://github.com/gyoridavid/short-video-maker)
- YouTube's caption-upload API no longer auto-syncs (`sync` deprecated), so uploaded caption files must already contain accurate timing — [captions.insert docs](https://developers.google.com/youtube/v3/docs/captions/insert)

### Inferences
- Kokoro's Python pipeline exposes per-token timestamps for English (it is what MoneyPrinterTurbo's Kokoro adapter can use); if available in your Kokoro version, that avoids Whisper entirely for English captions. For Hindi audio, run WhisperX alignment with a Hindi wav2vec2 model (WhisperX supports `hi` alignment models), or align the known Hindi text.
- Karaoke-style burned-in captions for Shorts: generate ASS subtitles with `\k` (karaoke) tags from word timings and burn with FFmpeg's `subtitles`/`ass` filter — no extra dependency. Upload clean SRT/VTT separately for each language via `captions.insert`.
- stable-ts being archived means pinning a version if used; WhisperX is the safer long-term choice. aeneas's AGPL licence and old Python/eSpeak dependencies make it a poor fit.
- IndicTrans2 is MIT and runs locally (1B and distilled ~200M variants exist), but for 6-10 minute technical scripts, `claude -p` (already paid for via the existing plan) with a glossary of technical terms is likely to give more natural Hindi; IndicTrans2 is a free backup.

### Gaps
- Did not verify WhisperX's current Hindi alignment model or its Windows/CUDA 12.8 install path.
- No benchmark comparing IndicTrans2 vs LLM translation for science content was found.

## Q5. Upload automation and multi-language audio tracks via the YouTube Data API

### Takeaway
The YouTube Data API v3 can upload videos, set per-language titles/descriptions (`localizations`), set `defaultAudioLanguage`, upload caption tracks, and set thumbnails — but **it cannot add a second (dubbed) audio track**. Multi-language audio must be uploaded manually in YouTube Studio's Subtitles/Languages editor, and the feature is limited to eligible creators.

### Cited Findings
- `videos` resource: `localizations` map holds per-language title/description keyed by BCP-47 code and requires a default language; `snippet.defaultAudioLanguage` = "language spoken in the video's default audio track"; the only audio info is read-only `fileDetails.audioStreams`; `insert` uploads a video + metadata, `update` updates metadata only; no method adds an audio track — [videos docs](https://developers.google.com/youtube/v3/docs/videos)
- `captions.insert`: media upload with `snippet.videoId`, `language`, `name`; max 20 MiB; requires `youtube.force-ssl` or `youtubepartner` scope; `sync` auto-timing deprecated — [captions.insert docs](https://developers.google.com/youtube/v3/docs/captions/insert)
- Multi-language audio: per YouTube Help, available to "a subset of creators with access to Advanced features" with gradual expansion; creators upload their own dubbed tracks in Studio — [YouTube Help 13338784](https://support.google.com/youtube/answer/13338784?hl=en); news coverage reports a broader rollout to "millions of creators" — [Neowin](https://www.neowin.net/news/youtube-rolls-out-multi-language-audio-support-for-millions-of-creators/), [TechSpot](https://www.techspot.com/news/109424-youtube-rolls-out-multi-language-audio-dubbing-millions.html) (conflicts in scope with the help page; the help page is authoritative)
- Upload tools: [youtube/api-samples](https://github.com/youtube/api-samples) (official, 6,049 stars, pushed 2026-12-17, includes Python `upload_video.py`); [tokland/youtube-upload](https://github.com/tokland/youtube-upload) (2,191 stars, last push 2024-04-25, no licence detected — stale); [porjo/youtubeuploader](https://github.com/porjo/youtubeuploader) (903 stars, pushed 2026-12-15, Apache-2.0, Go single binary) — GitHub API

### Inferences
- Pipeline design: automate upload (private/scheduled), EN + HI `localizations`, `defaultAudioLanguage='en'`, EN + HI caption tracks, and thumbnail via API; then leave a single manual Studio step to attach the Hindi audio track (export it as a separate WAV/MP3 matching the video length exactly).
- Default API quota is 10,000 units/day and a `videos.insert` historically costs 1,600 units (~6 uploads/day) — from prior knowledge, not re-verified this session. New OAuth projects that are unverified upload videos as private until the API project passes Google's audit — also prior knowledge; verify before relying on scheduled public uploads.
- Alternative if multi-language audio is not enabled on the channel: publish a separate Hindi-dubbed upload (or a Hindi channel) via the API.

### Gaps
- Exact current quota cost of `videos.insert` and `captions.insert` not confirmed in the fetched pages.
- Whether multi-language audio is now available to all monetised channels in India as of Dec 2026 is unconfirmed (official page still says "subset").

## Q6. Thumbnails and A/B testing

### Takeaway
No standout open-source thumbnail generator was found worth adopting; the practical free approach is templated thumbnails (Pillow/HTML render of a Manim frame + bold text) and then YouTube Studio's built-in Test & Compare, which tests up to three titles/thumbnails and picks the winner by watch-time share.

### Cited Findings
- Test & Compare: up to three options per video (titles, thumbnails, or combinations); the option with the highest watch time is shown to all viewers at the end of the test — [YouTube Help 16391400](https://support.google.com/youtube/answer/16391400?hl=en)
- Winners are judged by watch time share; result labels include "Winner" (statistically significant) and "Preferred" — [YouTube Help 13861714](https://support.google.com/youtube/answer/13861714)
- Title testing expanded in 2025 — [Tubefilter](https://www.tubefilter.com/2025/07/16/youtube-feature-test-and-compare-titles-thumbnails/)
- Thumbnail upload by API: `thumbnails.set` exists in the Data API (not fetched this session; see [api-samples](https://github.com/youtube/api-samples)).

### Inferences
- Test & Compare is Studio-only (no API found), so it is a manual step per video. A third-party guide claims Shorts are not supported — unverified.
- Generate 3 thumbnail variants per video automatically (different hook text / hero image) so the manual Studio test is a two-minute task.

### Gaps
- Did not survey GitHub for open-source thumbnail generators (search budget); none known with significant traction.

## Q7. Free asset sources with APIs and licence notes

### Takeaway
NASA imagery is the safest backbone (generally public domain in the US, commercial use allowed with no endorsement implied and no logos/identifiable astronauts in promotional contexts). ESA is usable only for items explicitly labelled CC BY-SA 3.0 IGO (attribution + share-alike); other ESA material is non-commercial without permission. Pexels/Pixabay are free with keys; Wikimedia Commons/Openverse require per-file licence checks.

### Cited Findings
- NASA: content "generally [is] not subject to copyright in the United States"; NASA insignia/logotype are protected; third-party material marked with holder's name needs that holder's permission; commercial use must not imply endorsement; identifiable current astronauts/employees cannot be used commercially; acknowledge NASA as source; AI-generated outputs must not be attributed to NASA — [NASA Brand Center](https://www.nasa.gov/nasa-brand-center/images-and-media/)
- ESA: where expressly stated, images/videos are CC BY-SA 3.0 IGO; credit format e.g. "ESA/Photographer, CC BY-SA 3.0 IGO"; adaptations must use the same licence (ESA can waive share-alike on request) — [ESA CC BY-SA 3.0 IGO page](https://www.esa.int/Services/Creative_Commons_Attribution-ShareAlike_3.0_IGO_CC_BY-SA_3.0_IGO_licence); ESA's general terms exclude commercial use without written authorisation for non-CC material — [ESA Multimedia Terms](https://www.esa.int/ESA_Multimedia/Terms_and_Conditions)
- MoneyPrinterTurbo and short-video-maker both use Pexels (and MoneyPrinterTurbo Pixabay) with free API keys — [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo), [short-video-maker](https://github.com/gyoridavid/short-video-maker)

### Inferences
- A monetised YouTube video is commercial use; for ESA, filter strictly to CC BY-SA 3.0 IGO items and put the credit line in the description and on screen. Whether share-alike "infects" the whole video is debated; ESA's waiver option exists.
- Store licence, source URL and attribution text per asset in SQLite and auto-generate the description credits block.
- NASA Image and Video Library API (`images-api.nasa.gov`) needs no key; Wikimedia Commons API returns `extmetadata` (LicenseShortName, Artist) per file; Openverse aggregates CC media with a licence filter (`license_type=commercial`) — from prior knowledge, not fetched this session.

### Gaps
- Pexels and Pixabay licence texts were not fetched this session (commonly: free commercial use, no attribution required, no reselling unaltered/identifiable-person restrictions — verify on their licence pages).
- Openverse, Wikimedia Commons and NASA API endpoint details not verified live.
