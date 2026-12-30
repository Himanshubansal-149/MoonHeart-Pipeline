"""Voice and music for the Gargantua fly-by Short (same tools as sound_blackhole.py). The voice speaks the
on-screen talk of the black hole and Earth, timed to compose_gargantua.WORDS.

Run from yt-agents with the venv:
    .venv/Scripts/python blender/sound_gargantua.py <picture.mp4> <out_dir> [--voice puck]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sound_blackhole as S  # noqa: E402

S.LINES = [
    (0.15, 5.4, "I'm a black hole... and I swallow everything in my path!",
     {"emotion": "excitement", "pace": "medium", "emphasis": ["everything"]}),
    (5.6, 10.4, "Please don't come closer! I have a little Moon!",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["closer", "little Moon"]}),
    (10.6, 14.9, "Too late! Your Moon is mine now!",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["mine"]}),
    (15.1, 19.9, "I'm melting... but I'm still spinning!",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["melting", "spinning"]}),
    (20.1, 23.8, "Lucky little planet. See you next time!",
     {"emotion": "joy", "pace": "medium", "emphasis": ["next time"]}),
]
S.FLUTE = [(0.0, 5.5, "calm"), (5.5, 10.5, "tension"), (10.5, 20.0, "moving"), (20.0, 20.5, "boom"),
           (20.5, S.TOTAL, "ending")]

if __name__ == "__main__":
    args = sys.argv[1:]
    v = args[args.index("--voice") + 1] if "--voice" in args else "puck"
    S.main(Path(args[0]), Path(args[1]), v, "flute")
