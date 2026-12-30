"""Grade every rendered frame (bloom + warm sunset grade) and encode a preview mp4.
python make_preview.py <frames_dir> <out.mp4> [fps]
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from grade_hero import grade

src = Path(sys.argv[1])
dst = Path(sys.argv[2])
fps = sys.argv[3] if len(sys.argv) > 3 else "30"
gdir = src / "graded"
gdir.mkdir(exist_ok=True)
frames = sorted(p for p in src.glob("g*.png"))
for i, f in enumerate(frames):
    grade(f, gdir / f"f{i:05d}.png")
dst.parent.mkdir(parents=True, exist_ok=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", fps, "-i", str(gdir / "f%05d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-vf", "scale=1920:-2:flags=lanczos", str(dst)], check=True)
print("wrote", dst, len(frames), "frames")
