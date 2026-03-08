#!/usr/bin/env python3

from __future__ import annotations

import argparse
import io
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent


def ensure_venv_site_packages() -> None:
    for site_packages in (REPO_ROOT / ".venv" / "lib").glob("python*/site-packages"):
        if str(site_packages) not in sys.path:
            sys.path.append(str(site_packages))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a hybrid cubist portrait that preserves source structure while using an AI painterly pass."
    )
    parser.add_argument("input_path", type=Path)
    parser.add_argument("--output-path", type=Path)
    parser.add_argument("--backend", choices=("openai", "bfl"), default="bfl")
    parser.add_argument("--model")
    return parser.parse_args()


def output_path_for(input_path: Path) -> Path:
    return input_path.parent / "cubist" / f"{input_path.stem}_cubist_hybrid.png"


def upscale_for_work(image: Image.Image) -> Image.Image:
    if image.height < 1100:
        scale = 1280 / image.height
        width = int(round(image.width * scale))
        height = int(round(image.height * scale))
        image = image.resize((width, height), Image.Resampling.LANCZOS)

    aligned_width = max(64, int(round(image.width / 16.0)) * 16)
    aligned_height = max(64, int(round(image.height / 16.0)) * 16)
    if (aligned_width, aligned_height) == image.size:
        return image
    return image.resize((aligned_width, aligned_height), Image.Resampling.LANCZOS)


def edge_map(image: Image.Image) -> Image.Image:
    edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
    edges = ImageOps.autocontrast(edges)
    return edges.filter(ImageFilter.GaussianBlur(radius=0.8))


def shift_mask(image: Image.Image, dx: int, dy: int) -> Image.Image:
    shifted = Image.new("L", image.size, 0)
    src_left = max(0, -dx)
    src_top = max(0, -dy)
    src_right = min(image.width, image.width - dx) if dx >= 0 else image.width
    src_bottom = min(image.height, image.height - dy) if dy >= 0 else image.height
    if src_right <= src_left or src_bottom <= src_top:
        return shifted
    region = image.crop((src_left, src_top, src_right, src_bottom))
    shifted.paste(region, (max(0, dx), max(0, dy)))
    return shifted


def subject_mask(image: Image.Image) -> Image.Image:
    seed = Image.new("L", image.size, 0)
    pixels = seed.load()
    source = image.load()
    for y in range(image.height):
        for x in range(image.width):
            r, g, b = source[x, y]
            value = max(r, g, b)
            if value > 45 or (r > 35 and r > b * 1.35):
                pixels[x, y] = 255

    mask = seed.copy()
    for dx, dy in [(-18, 0), (-38, 0), (-18, -20), (-18, 20), (-52, 10)]:
        mask = ImageChops.lighter(mask, shift_mask(seed, dx, dy))
    mask = mask.filter(ImageFilter.GaussianBlur(8))
    return mask.point(lambda value: 255 if value > 35 else 0)


def posterize_source(image: Image.Image) -> Image.Image:
    base = ImageOps.autocontrast(image)
    base = ImageEnhance.Color(base).enhance(0.7)
    base = ImageEnhance.Contrast(base).enhance(1.35)
    base = ImageEnhance.Sharpness(base).enhance(0.7)
    return ImageOps.posterize(base, 3)


def lift_subject_shadows(image: Image.Image, subject: Image.Image) -> Image.Image:
    lifted = image.copy()
    pixels = lifted.load()
    mask = subject.load()
    width, height = lifted.size
    for y in range(height):
        for x in range(width):
            if mask[x, y] < 12:
                continue
            r, g, b = pixels[x, y]
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            if lum < 24:
                pixels[x, y] = (28, 41, 66) if x < width * 0.62 else (86, 58, 46)
            elif lum < 48:
                pixels[x, y] = (58, 76, 103) if x < width * 0.62 else (132, 95, 72)
    return lifted


def paper_background(size: tuple[int, int], seed: int) -> Image.Image:
    width, height = size
    background = Image.new("RGB", size, (238, 229, 212))
    draw = ImageDraw.Draw(background)
    rng = random.Random(seed)
    for index in range(18):
        t = index / 17 if index else 0
        color = (
            int(241 - t * 18),
            int(232 - t * 12),
            int(216 - t * 10),
        )
        draw.rectangle((0, int(t * height), width, int((t + 1 / 17) * height) + 2), fill=color)
    for _ in range(max(120, (width * height) // 500)):
        x = rng.randint(0, width - 1)
        y = rng.randint(0, height - 1)
        alpha = rng.randint(8, 18)
        tone = rng.randint(214, 241)
        draw.point((x, y), fill=(tone, tone - 4, tone - 9))
        if rng.random() < 0.08:
            draw.line((x, y, min(width - 1, x + rng.randint(6, 20)), y), fill=(tone - alpha, tone - alpha, tone - alpha))
    return background


def highlight_mask(image: Image.Image) -> Image.Image:
    return image.convert("L").point(lambda value: 255 if value > 82 else 0).filter(ImageFilter.GaussianBlur(1.4))


def lit_profile_mask(image: Image.Image) -> Image.Image:
    edges = edge_map(image)
    return edges.point(lambda value: 255 if value > 92 else 0).filter(ImageFilter.MaxFilter(3))


def create_guide(source: Image.Image, seed: int) -> tuple[Image.Image, Image.Image, Image.Image, Image.Image]:
    subject = subject_mask(source)
    poster = lift_subject_shadows(posterize_source(source), subject)
    paper = paper_background(source.size, seed)
    guide = Image.composite(poster, paper, subject)

    contour = lit_profile_mask(source)
    contour_rgba = Image.new("RGBA", source.size, (26, 22, 20, 0))
    contour_rgba.putalpha(contour)
    guide_rgba = guide.convert("RGBA")
    guide_rgba.alpha_composite(contour_rgba)

    warm_glow = highlight_mask(source)
    glow_rgba = Image.new("RGBA", source.size, (246, 210, 144, 0))
    glow_rgba.putalpha(warm_glow.point(lambda value: min(110, value // 2)))
    guide_rgba.alpha_composite(glow_rgba)
    return guide_rgba.convert("RGB"), subject, contour, paper


def fit_to_source(ai_image: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    target_width, target_height = target_size
    scale = max(target_width / ai_image.width, target_height / ai_image.height)
    resized = ai_image.resize(
        (int(round(ai_image.width * scale)), int(round(ai_image.height * scale))),
        Image.Resampling.LANCZOS,
    )
    left = max(0, (resized.width - target_width) // 2)
    top = max(0, (resized.height - target_height) // 2)
    return resized.crop((left, top, left + target_width, top + target_height))


def composite_final(
    source: Image.Image,
    guide: Image.Image,
    ai_image: Image.Image,
    subject: Image.Image,
    contour: Image.Image,
    paper: Image.Image,
) -> Image.Image:
    ai_fit = fit_to_source(ai_image, source.size).convert("RGB")
    blended_subject = Image.blend(ai_fit, guide, 0.18)
    result = Image.composite(blended_subject, paper, subject)

    contour_alpha = contour.point(lambda value: min(180, int(value * 0.9)))
    contour_layer = Image.new("RGBA", source.size, (20, 18, 16, 0))
    contour_layer.putalpha(contour_alpha)
    result_rgba = result.convert("RGBA")
    result_rgba.alpha_composite(contour_layer)

    profile_highlight = highlight_mask(source).point(lambda value: min(76, value // 4))
    highlight_layer = Image.new("RGBA", source.size, (244, 224, 175, 0))
    highlight_layer.putalpha(profile_highlight)
    result_rgba.alpha_composite(highlight_layer)

    shadow = source.convert("L").point(lambda value: 0 if value > 24 else 255).filter(ImageFilter.GaussianBlur(3))
    shadow_layer = Image.new("RGBA", source.size, (22, 30, 52, 0))
    shadow_layer.putalpha(ImageChops.multiply(shadow, subject).point(lambda value: min(70, value // 4)))
    result_rgba.alpha_composite(shadow_layer)
    return result_rgba.convert("RGB")


def save_guide_image(guide: Image.Image, input_path: Path) -> Path:
    guide_path = input_path.parent / "cubist" / f"{input_path.stem}_cubist_hybrid_guide.png"
    guide_path.parent.mkdir(parents=True, exist_ok=True)
    guide.save(guide_path)
    return guide_path


def save_working_source_image(source: Image.Image, input_path: Path) -> Path:
    source_path = input_path.parent / "cubist" / f"{input_path.stem}_cubist_hybrid_source.png"
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source.save(source_path)
    return source_path


def main() -> int:
    args = parse_args()
    input_path = args.input_path.resolve()
    output_path = (args.output_path or output_path_for(input_path)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    source = upscale_for_work(Image.open(input_path).convert("RGB"))
    seed = hash(str(input_path)) & 0xFFFFFFFF
    guide, subject, contour, paper = create_guide(source, seed)
    working_source_path = save_working_source_image(source, input_path)
    guide_path = save_guide_image(guide, input_path)

    prompt = (
        "Both input images show the same person. Preserve the exact identity, profile angle, silhouette, hairstyle outline, "
        "nose bridge, lips, chin, neck, and shoulder line from those inputs. The second image is a structural guide for the same subject, "
        "not a different person and not a style reference to be copied literally. Repaint the subject as a tasteful cubist portrait with "
        "angular painted planes, confident dark contour lines, muted ochre, slate blue, dusty rose, warm brown, and cream colors, "
        "subtle brush texture, and a light paper background. Do not change the person, do not rotate the head, do not beautify the face, "
        "and do not replace the facial features with another identity."
    )

    if args.backend == "openai":
        ensure_venv_site_packages()
        from create_cubist_portrait_ai import edit_images

        model = args.model or "gpt-image-1"
        image_bytes = edit_images([working_source_path, guide_path], prompt, model=model)
    else:
        from create_cubist_portrait_bfl import edit_images_bfl

        model = args.model or "flux-2-max"
        image_bytes = edit_images_bfl(
            [working_source_path, guide_path],
            prompt,
            model=model,
            width=source.width,
            height=source.height,
        )

    ai_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    final = composite_final(source, guide, ai_image, subject, contour, paper)
    final.save(output_path)
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
