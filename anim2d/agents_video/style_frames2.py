"""Style frames, round 2: the MoonSpirit Garden world, workplaces with spirits, agent card with its spirit,
the new architecture map, the daily-upload call. Usage: python style_frames2.py <out_dir>"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from design import BY_NAME, MUTED, ORANGE, W, WHITE, background, card_box, cairo_layer, robot, text, watermark  # noqa
from scenes import STAGES, architecture, bloom, workplace, world  # noqa
from world import SPIRITS, spirit  # noqa

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


def save(img, name):
    watermark(img)
    img.convert("RGB").save(OUT / f"{name}.jpg", quality=92)


def scene(draw):
    return bloom(cairo_layer(draw).convert("RGB"))


def s01_welcome():
    img = scene(lambda c: world(c, 6.0))
    text(img, (760, 120), [("WELCOME TO THE ", WHITE), ("WORLD OF SPIRITS", ORANGE)], 96)
    text(img, (760, 220), [("MoonSpirit Garden", (210, 225, 255))], 64, "SemiBold Condensed")
    save(img, "s01_welcome")


def s02_world_pan():
    img = scene(lambda c: world(c, 14.0, cam_x=420))
    save(img, "s02_world_pan")


def s03_workplace(name, place):
    a = BY_NAME[name]
    img = scene(lambda c: workplace(c, name, 3.0))
    card_box(img, (90, 900, 760, 1040), a[2])
    text(img, (130, 945), [(a[0].upper() + " ", a[2]), (a[1].upper(), WHITE)], 54, anchor="lm", shadow=False)
    text(img, (130, 1005), [(place + "  ·  spirit " + SPIRITS[name], MUTED)], 34, "SemiBold Condensed", "lm", False)
    save(img, f"s03_workplace_{name.lower()}")


def s04_card_with_spirit(name, l1, l2):
    a = BY_NAME[name]
    img = background(4.0, (0.3, 0.5, a[2], 0.5)).convert("RGBA")

    def draw(c):
        spirit(c, SPIRITS[name], 520, 330, 2.3, 2.0, a[2])
        robot(c, 560, 700, 1.15, a[2], a[3], t=1.3, mood=0.5)
    img.alpha_composite(bloom(cairo_layer(draw).convert("RGB"), 0.5).convert("RGBA") if False else cairo_layer(draw))
    img = bloom(img.convert("RGB"), 0.6)
    text(img, (1080, 330), [(a[0].upper(), a[2])], 160, anchor="lm")
    text(img, (1080, 450), [(a[1].upper(), WHITE)], 72, anchor="lm")
    card_box(img, (1060, 540, 1800, 880), a[2])
    text(img, (1100, 600), [("ROLE", MUTED)], 34, "SemiBold Condensed", "lm", False)
    text(img, (1100, 670), [(l1, WHITE)], 46, "SemiBold Condensed", "lm", False)
    text(img, (1100, 740), [(l2, WHITE)], 46, "SemiBold Condensed", "lm", False)
    text(img, (1100, 830), [("SPIRIT  ", MUTED), (SPIRITS[name].upper(), a[2])], 40, "SemiBold Condensed", "lm", False)
    save(img, f"s04_card_{name.lower()}")


def s05_architecture():
    holder = {}

    def draw(c):
        holder["c"] = architecture(c, 5.0)
    img = scene(draw)
    text(img, (W / 2, 60), [("THE ", WHITE), ("ARCHITECTURE", ORANGE)], 70)
    x0, x1, top = 110, 1810, 250
    sw = (x1 - x0) / len(STAGES)
    for i, (label, _) in enumerate(STAGES):
        text(img, (x0 + i * sw + sw / 2, top + 40), [(label, WHITE)], 46, shadow=False)
    for cx, cy, m in holder["c"]:
        if m == "YOU":
            text(img, (cx, cy), [("YOU APPROVE", (20, 20, 40))], 34, shadow=False)
        else:
            text(img, (cx + 70, cy - 10), [(m.upper(), BY_NAME[m][2])], 34, anchor="lm", shadow=False)
    text(img, (W / 2, 170), [("LEARN", (60, 220, 255)), ("  ·  Ana sends every lesson back to the start", MUTED)], 36,
         "SemiBold Condensed", shadow=False)
    items = [("OTTO", "the heartbeat, every hour"), ("SHARED FOLDER", "+ one database line per Short"),
             ("CLAUDE CODE", "the brain of the thinking agents"), ("SAFETY RULES", "approval · PAUSE · secrets")]
    fw = (x1 - x0) / len(items)
    for i, (h, s) in enumerate(items):
        cx = x0 + i * fw + fw / 2
        text(img, (cx, 850), [(h, ORANGE)], 46, shadow=False)
        text(img, (cx, 905), [(s, MUTED)], 32, "SemiBold Condensed", shadow=False)
    text(img, (W / 2, 1020), [("FOUNDATION", (150, 165, 205))], 34, "SemiBold Condensed", shadow=False)
    save(img, "s05_architecture")


def s06_daily():
    img = scene(lambda c: world(c, 20.0, cam_x=200))
    from PIL import ImageDraw
    ov = Image.new("RGBA", img.size, (4, 6, 20, 150))
    img.alpha_composite(ov)
    text(img, (W / 2, 380), [("A NEW VIDEO ", WHITE), ("EVERY DAY", ORANGE)], 130)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([W / 2 - 330, 520, W / 2 + 130, 640], 60, fill=(230, 40, 40, 255))
    text(img, (W / 2 - 100, 580), [("SUBSCRIBE", WHITE)], 64, shadow=False)
    d.ellipse([W / 2 + 170, 520, W / 2 + 290, 640], fill=(255, 255, 255, 255))
    # bell
    bx, by = W / 2 + 230, 578
    d.pieslice([bx - 32, by - 40, bx + 32, by + 30], 180, 360, fill=(30, 30, 50, 255))
    d.rectangle([bx - 32, by - 6, bx + 32, by + 20], fill=(30, 30, 50, 255))
    d.ellipse([bx - 9, by + 20, bx + 9, by + 36], fill=(30, 30, 50, 255))
    text(img, (W / 2, 720), [("and turn on your notifications, so you never miss one", (220, 230, 255))], 50,
         "SemiBold Condensed")
    save(img, "s06_daily")


s01_welcome()
s02_world_pan()
s03_workplace("Max", "the observatory")
s03_workplace("Blaze", "the forge")
s03_workplace("Rita", "the screening room")
s04_card_with_spirit("Penny", "Chooses the 10 Shorts worth learning from", "and the single best one to remake")
s05_architecture()
s06_daily()
print("done")
