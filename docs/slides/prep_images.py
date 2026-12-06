"""Prepare the pictures the slide deck uses.

Run from the repository root:  python docs/slides/prep_images.py

Two jobs:

1. Photos. The phone originals carry GPS location in their metadata and are larger than the
   repository's 2,000 KB limit per file. They stay in ``docs/slides/pics/originals/`` (not in
   git). This script writes copies without metadata to ``docs/slides/pics/`` (committed).
2. Deck assets. Crops and resizes at the sizes the slides use, in ``docs/slides/assets/``
   (committed), so ``build_deck.js`` needs no image library.

Needs Pillow only. Safe to run again: it overwrites its own outputs and never touches the
originals.
"""

from pathlib import Path

from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
PICS = HERE / "pics"
ORIGINALS = PICS / "originals"
ASSETS = HERE / "assets"


def load(path: Path) -> Image.Image:
    """Open an image upright (EXIF rotation applied) as RGB, without its metadata."""
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def clean_photos() -> None:
    """Write metadata-free copies of the phone photos, 3,000 px wide."""
    for src in sorted(ORIGINALS.glob("*.jpeg")):
        im = load(src)
        im.thumbnail((3000, 3000))
        im.save(PICS / src.name, "JPEG", quality=88, optimize=True)
        print(f"pics/{src.name}: {im.size[0]} x {im.size[1]}")


def crop_to(im: Image.Image, aspect: float, centre: tuple[float, float]) -> Image.Image:
    """Largest crop with width / height = ``aspect``, centred on ``centre`` (fractions of the
    image), shifted to stay inside the picture."""
    w, h = im.size
    cw, ch = (w, round(w / aspect)) if w / h < aspect else (round(h * aspect), h)
    left = min(max(round(centre[0] * w - cw / 2), 0), w - cw)
    top = min(max(round(centre[1] * h - ch / 2), 0), h - ch)
    return im.crop((left, top, left + cw, top + ch))


def asset(name: str, src: Path, aspect: float | None, centre=(0.5, 0.5), width=1600) -> None:
    im = load(src)
    if aspect is not None:
        im = crop_to(im, aspect, centre)
    if im.size[0] > width:
        im = im.resize((width, round(width * im.size[1] / im.size[0])), Image.LANCZOS)
    im.save(ASSETS / name, "JPEG", quality=90, optimize=True)
    print(f"assets/{name}: {im.size[0]} x {im.size[1]}")


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    if ORIGINALS.is_dir():
        clean_photos()
    # Slide 1: right-hand panel, 5.6 in x 7.5 in.
    asset("title_wrist.jpg", PICS / "on-wrist-not-as-close-up.jpeg", 5.6 / 7.5, (0.55, 0.5), 1500)
    # Slide 3: the closed wearable, 2.1 in x 1.4 in.
    asset("device_closed.jpg", PICS / "lid-on-close-up.jpeg", 2.1 / 1.4, (0.5, 0.5), 900)
    # Slide 6: the open wearable, uncropped 4:3.
    asset("device_open.jpg", PICS / "lid-off-close-up.jpeg", None, width=1200)
    # Slides 3, 6, 13: the coach page; slide 15 has no picture.
    asset("coach_page.jpg", PICS / "FormCoach_coach_page.png", None, width=1700)


if __name__ == "__main__":
    main()
