"""Voice and music for the black hole fly-by Short (same tools as sound_blackhole.py, new lines and arrangement).

Run from yt-agents with the venv:
    .venv/Scripts/python blender/sound_flyby.py <picture.mp4> <out_dir> [--voice puck]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sound_blackhole as S  # noqa: E402

# slot start, slot end, line, delivery: happy and excited, timed to blackhole_flyby.py
S.LINES = [
    (0.15, 3.9, "It's a calm day on Earth, with the Moon floating by.",
     {"emotion": "joy", "pace": "medium", "emphasis": ["calm"]}),
    (4.0, 7.9, "But wait... something dark is racing toward us!",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["racing"]}),
    (8.0, 11.5, "It's a black hole, and it's coming super close!",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["super close"]}),
    (11.6, 15.0, "First, it snatches the Moon into its glowing disk!",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["snatches"]}),
    (15.1, 18.9, "Then it stretches Earth like an egg, and the ground cracks open!",
     {"emotion": "excitement", "pace": "fast", "emphasis": ["egg", "cracks"]}),
    (19.0, 23.8, "And just like that, it zooms away, leaving our glowing planet behind.",
     {"emotion": "joy", "pace": "medium", "emphasis": ["zooms"]}),
]
# the flute-and-bass tune: calm hook, tension as it closes in (whoosh and crash at 11.6), the full groove
# while the Moon and Earth suffer, a deep hit as it leaves, and the happy ending phrase
S.FLUTE = [(0.0, 8.0, "calm"), (8.0, 11.6, "tension"), (11.6, 19.0, "moving"), (19.0, 19.5, "boom"),
           (19.5, S.TOTAL, "ending")]

if __name__ == "__main__":
    args = sys.argv[1:]
    v = args[args.index("--voice") + 1] if "--voice" in args else "puck"
    S.main(Path(args[0]), Path(args[1]), v, "flute")
