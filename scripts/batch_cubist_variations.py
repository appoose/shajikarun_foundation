#!/usr/bin/env python3

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageEnhance


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(REPO_ROOT / "scripts"))

from create_cubist_portrait_bfl import edit_images_bfl  # noqa: E402


BASE_PROMPT = (
    "Use the first image as the portrait source and the second image only as an abstract geometry reference. "
    "Create an artist-interpreted cubist portrait or portrait-style scene of the exact same subject shown in the source photo. "
    "Preserve the real person, pose, composition, and overall lighting mood from the source image. "
    "Render it in a flatter poster-like cubist style: matte gouache-like fills, hand-drawn contour lines, connected triangular and wedge-shaped planes, "
    "and less oil-painterly texture. Organize the face, body, and background using interlocking triangles and clean diagonals inspired by the rhythm of the foundation logo, "
    "so the geometry feels structurally connected across the composition rather than randomly faceted. "
    "Use a restrained palette of warm ochre, muted cream, dusty rose, pale blue-gray, deep navy, and black, while respecting the source image's original mood and major color relationships. "
    "Keep it clearly hand-painted, not photographic, not glossy, and not 3D. Do not use the logo literally, do not add text, and do not change the person."
)


VARIATIONS = [
    (
        "var1",
        "Make this version slightly lighter, flatter, and cleaner, with clearer poster-like separation of planes and softer pastel surfaces.",
    ),
    (
        "var2",
        "Make this version darker and moodier, with broader shadow masses and sharper triangular cadence, but still flatter than an oil painting.",
    ),
    (
        "var3",
        "Make this version more contour-driven and graphic, with stronger black linework and more deliberate connected wedge geometry.",
    ),
    (
        "var4",
        "Make this version the most balanced: refined, calm, flat cubist poster geometry with controlled darkness and elegant connected triangles.",
    ),
]


def round32(n: int) -> int:
    return max(256, int(round(n / 32.0)) * 32)


def working_size(image: Image.Image) -> tuple[int, int]:
    if image.width >= image.height:
        width = 1536
        height = round32(image.height * width / image.width)
        return width, height
    height = 1216
    width = round32(image.width * height / image.height)
    return width, height


def build_working_image(src_path: Path, out_dir: Path) -> tuple[Path, int, int]:
    src = Image.open(src_path).convert("RGB")
    width, height = working_size(src)
    working = src.resize((width, height), Image.Resampling.LANCZOS)
    working = ImageEnhance.Sharpness(working).enhance(1.25)
    working = ImageEnhance.Contrast(working).enhance(1.05)
    working_path = out_dir / f"{src_path.stem}_batch_working.png"
    working.save(working_path)
    return working_path, width, height


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate four cubist variants for each supplied image.")
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument(
        "--reference",
        type=Path,
        default=REPO_ROOT / "references" / "foundation_logo.jpeg",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "playground" / "cubist",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    reference = args.reference.resolve()

    for image_path in args.images:
        src_path = image_path.resolve()
        working_path, width, height = build_working_image(src_path, output_dir)
        for suffix, prompt_tail in VARIATIONS:
            prompt = f"{BASE_PROMPT} {prompt_tail}"
            output_path = output_dir / f"{src_path.stem}_cubist_logo_rhythm_reference_style_{suffix}.png"
            image_bytes = edit_images_bfl(
                [working_path, reference],
                prompt,
                model="flux-2-max",
                width=width,
                height=height,
            )
            output_path.write_bytes(image_bytes)
            print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
