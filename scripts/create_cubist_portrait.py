#!/usr/bin/env python3

from __future__ import annotations

import argparse
import colorsys
import math
import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat


@dataclass(frozen=True)
class Point:
    x: float
    y: float


PALETTE = [
    (12, 12, 14),
    (30, 33, 41),
    (53, 82, 130),
    (108, 128, 171),
    (157, 107, 112),
    (198, 148, 156),
    (214, 186, 121),
    (236, 218, 160),
    (208, 236, 240),
    (238, 233, 224),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a cubist-styled portrait next to the source image."
    )
    parser.add_argument("input_path", type=Path)
    parser.add_argument(
        "--output-path",
        type=Path,
        help="Optional explicit output path. Defaults to sibling cubist/<stem>_cubist.png.",
    )
    return parser.parse_args()


def luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def dist_sq(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return sum((x - y) * (x - y) for x, y in zip(a, b))


def blend(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(round((1.0 - t) * x + t * y)) for x, y in zip(a, b))


def choose_palette_color(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    r, g, b = rgb
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)

    if l < 0.11:
        return (10, 10, 12)
    if l < 0.2:
        return (22, 24, 30) if r >= b else (45, 68, 106)
    if l > 0.82:
        return (239, 235, 226) if s < 0.15 else (208, 236, 240)
    if 0.03 <= h <= 0.11 and s > 0.28:
        return (236, 218, 160) if l > 0.45 else (214, 186, 121)
    if h >= 0.55 and s > 0.16:
        return (108, 128, 171) if l > 0.4 else (53, 82, 130)
    if r > g * 1.08 and r > b * 1.2:
        return (198, 148, 156) if l > 0.38 else (157, 107, 112)

    return min(PALETTE, key=lambda candidate: dist_sq(candidate, rgb))


def edge_map(image: Image.Image) -> Image.Image:
    gray = image.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edges = ImageOps.autocontrast(edges)
    edges = edges.filter(ImageFilter.GaussianBlur(radius=0.5))
    return edges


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
            if value > 45 or (r > 35 and r > b * 1.4):
                pixels[x, y] = 255

    mask = seed.copy()
    for dx, dy in [(-20, 0), (-40, 0), (-20, -20), (-20, 20), (-55, 10)]:
        mask = ImageChops.lighter(mask, shift_mask(seed, dx, dy))

    mask = mask.filter(ImageFilter.GaussianBlur(8))
    return mask.point(lambda v: 255 if v > 35 else 0)


def add_unique(points: set[tuple[int, int]], width: int, height: int, x: float, y: float) -> None:
    px = int(round(clamp(x, 0, width - 1)))
    py = int(round(clamp(y, 0, height - 1)))
    points.add((px, py))


def generate_points(image: Image.Image, rng: random.Random) -> list[Point]:
    width, height = image.size
    edges = edge_map(image)
    subject = subject_mask(image)
    pts: set[tuple[int, int]] = set()

    for x in range(0, width, max(18, width // 7)):
        add_unique(pts, width, height, x, 0)
        add_unique(pts, width, height, x, height - 1)
    for y in range(0, height, max(18, height // 9)):
        add_unique(pts, width, height, 0, y)
        add_unique(pts, width, height, width - 1, y)

    coarse_x = max(28, width // 5)
    coarse_y = max(32, height // 6)
    coarse_jitter_x = max(8, width // 30)
    coarse_jitter_y = max(8, height // 30)
    for gx in range(coarse_x // 2, width, coarse_x):
        for gy in range(coarse_y // 2, height, coarse_y):
            add_unique(
                pts,
                width,
                height,
                gx + rng.randint(-coarse_jitter_x, coarse_jitter_x),
                gy + rng.randint(-coarse_jitter_y, coarse_jitter_y),
            )

    dense_x = max(12, width // 18)
    dense_y = max(14, height // 18)
    dense_jitter_x = max(5, width // 40)
    dense_jitter_y = max(5, height // 40)
    for gx in range(dense_x, width, dense_x):
        for gy in range(dense_y, height, dense_y):
            if edges.getpixel((gx, gy)) < 52 and subject.getpixel((gx, gy)) < 10:
                continue
            add_unique(
                pts,
                width,
                height,
                gx + rng.randint(-dense_jitter_x, dense_jitter_x),
                gy + rng.randint(-dense_jitter_y, dense_jitter_y),
            )

    sample_step = max(3, min(width, height) // 85)
    edge_points: list[tuple[int, int, int]] = []
    for y in range(sample_step, height - sample_step, sample_step):
        for x in range(sample_step, width - sample_step, sample_step):
            value = edges.getpixel((x, y))
            if value > 78:
                edge_points.append((value, x, y))
    edge_points.sort(reverse=True)

    for _, x, y in edge_points[: max(32, (width * height) // 1500)]:
        add_unique(
            pts,
            width,
            height,
            x + rng.randint(-4, 4),
            y + rng.randint(-4, 4),
        )

    return [Point(float(x), float(y)) for x, y in sorted(pts)]


def area2(a: Point, b: Point, c: Point) -> float:
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def circumcircle_contains(triangle: tuple[Point, Point, Point], point: Point) -> bool:
    ax, ay = triangle[0].x - point.x, triangle[0].y - point.y
    bx, by = triangle[1].x - point.x, triangle[1].y - point.y
    cx, cy = triangle[2].x - point.x, triangle[2].y - point.y

    det = (
        (ax * ax + ay * ay) * (bx * cy - cx * by)
        - (bx * bx + by * by) * (ax * cy - cx * ay)
        + (cx * cx + cy * cy) * (ax * by - bx * ay)
    )
    orientation = area2(*triangle)
    if abs(orientation) < 1e-9:
        return False
    return det > 1e-9 if orientation > 0 else det < -1e-9


def delaunay(points: list[Point], width: int, height: int) -> list[tuple[Point, Point, Point]]:
    margin = max(width, height) * 10
    p1 = Point(-margin, -margin)
    p2 = Point(width / 2.0, height + margin)
    p3 = Point(width + margin, -margin)
    triangles: list[tuple[Point, Point, Point]] = [(p1, p2, p3)]

    for point in points:
        bad_triangles = [tri for tri in triangles if circumcircle_contains(tri, point)]
        polygon: list[tuple[Point, Point]] = []

        for tri in bad_triangles:
            for edge in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
                reversed_edge = (edge[1], edge[0])
                if reversed_edge in polygon:
                    polygon.remove(reversed_edge)
                elif edge in polygon:
                    polygon.remove(edge)
                else:
                    polygon.append(edge)

        triangles = [tri for tri in triangles if tri not in bad_triangles]
        for edge in polygon:
            triangles.append((edge[0], edge[1], point))

    return [
        tri
        for tri in triangles
        if p1 not in tri and p2 not in tri and p3 not in tri and abs(area2(*tri)) > 0.5
    ]


def average_color(image: Image.Image, triangle: tuple[Point, Point, Point]) -> tuple[int, int, int]:
    mask = Image.new("L", image.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon([(p.x, p.y) for p in triangle], fill=255)
    stat = ImageStat.Stat(image, mask)
    return tuple(int(round(channel)) for channel in stat.mean)


def average_scalar(image: Image.Image, triangle: tuple[Point, Point, Point]) -> float:
    mask = Image.new("L", image.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon([(p.x, p.y) for p in triangle], fill=255)
    stat = ImageStat.Stat(image, mask)
    return stat.mean[0]


def triangle_center(triangle: tuple[Point, Point, Point]) -> tuple[float, float]:
    return (
        (triangle[0].x + triangle[1].x + triangle[2].x) / 3.0,
        (triangle[0].y + triangle[1].y + triangle[2].y) / 3.0,
    )


def render_cubist(image: Image.Image, seed: int) -> Image.Image:
    width, height = image.size
    rng = random.Random(seed)
    points = generate_points(image, rng)
    triangles = delaunay(points, width, height)
    edges = edge_map(image)
    subject = subject_mask(image)

    canvas = Image.new("RGBA", (width, height), (236, 232, 224, 255))
    draw = ImageDraw.Draw(canvas, "RGBA")

    for tri in sorted(triangles, key=lambda item: abs(area2(*item)), reverse=True):
        raw = average_color(image, tri)
        edge_strength = average_scalar(edges, tri)
        subject_strength = average_scalar(subject, tri)
        base = choose_palette_color(raw)
        center_x, center_y = triangle_center(tri)
        vignette = 0.9 + 0.14 * ((center_y / max(1, height)) - 0.5)

        if subject_strength < 24:
            bg_palette = [(236, 232, 224), (226, 220, 208), (223, 228, 231), (232, 222, 214)]
            color = blend(bg_palette[int(center_y / max(1, height) * len(bg_palette)) % len(bg_palette)], (240, 236, 229), 0.45)
        elif luminance(base) < 52:
            if subject_strength > 48:
                if center_x < width * 0.58:
                    shadow_target = (43, 63, 102)
                elif center_y > height * 0.58:
                    shadow_target = (157, 107, 112)
                else:
                    shadow_target = (30, 33, 41)
                color = blend(base, shadow_target, 0.46 if luminance(raw) < 30 else 0.3)
            else:
                shadow_target = (43, 63, 102) if edge_strength > 42 else (24, 22, 24)
                color = blend(base, shadow_target, 0.22)
        else:
            target = tuple(int(clamp(channel * vignette, 0, 255)) for channel in base)
            color = blend(base, target, 0.45)
        alpha = 238 if edge_strength < 20 else 246
        draw.polygon([(p.x, p.y) for p in tri], fill=color + (alpha,))

    for tri in triangles:
        raw = average_color(image, tri)
        edge_strength = average_scalar(edges, tri)
        subject_strength = average_scalar(subject, tri)
        if subject_strength < 24:
            stroke_alpha = 32
        elif edge_strength < 24:
            stroke_alpha = 26
        elif edge_strength < 52:
            stroke_alpha = 76
        else:
            stroke_alpha = 134 if luminance(raw) > 45 else 164
        draw.line(
            [(tri[0].x, tri[0].y), (tri[1].x, tri[1].y), (tri[2].x, tri[2].y), (tri[0].x, tri[0].y)],
            fill=(24, 20, 18, stroke_alpha),
            width=1,
        )

    add_contours(canvas, image)
    add_scratches(canvas, image, rng)
    return canvas.convert("RGB")


def add_contours(canvas: Image.Image, original: Image.Image) -> None:
    edges = edge_map(original)
    strong = edges.point(lambda v: 255 if v > 146 else 0)
    strong = strong.filter(ImageFilter.MaxFilter(3))
    strong = strong.filter(ImageFilter.GaussianBlur(radius=0.6))

    black = Image.new("RGBA", canvas.size, (12, 10, 10, 0))
    black.putalpha(ImageChops.multiply(strong, Image.new("L", canvas.size, 125)))
    canvas.alpha_composite(black)


def add_scratches(canvas: Image.Image, original: Image.Image, rng: random.Random) -> None:
    width, height = canvas.size
    draw = ImageDraw.Draw(canvas, "RGBA")
    edge_strength = edge_map(original)

    count = max(40, (width * height) // 1800)
    for _ in range(count):
        x = rng.randint(8, width - 8)
        y = rng.randint(8, height - 8)
        if edge_strength.getpixel((x, y)) < 35 and rng.random() < 0.75:
            continue
        length = rng.randint(max(5, min(width, height) // 45), max(10, min(width, height) // 18))
        angle = rng.choice([math.pi / 5, math.pi / 3, math.pi / 2.6, -math.pi / 5, -math.pi / 3])
        dx = math.cos(angle) * length
        dy = math.sin(angle) * length
        color = (248, 245, 237, rng.randint(46, 92))
        draw.line((x, y, x + dx, y + dy), fill=color, width=1)


def output_path_for(input_path: Path) -> Path:
    return input_path.parent / "cubist" / f"{input_path.stem}_cubist.png"


def main() -> int:
    args = parse_args()
    input_path = args.input_path
    output_path = args.output_path or output_path_for(input_path)

    image = Image.open(input_path).convert("RGB")
    if max(image.size) > 900:
        scale = 900 / max(image.size)
        new_size = (int(image.width * scale), int(image.height * scale))
        image = image.resize(new_size, Image.Resampling.LANCZOS)

    seed = hash(str(input_path.resolve())) & 0xFFFFFFFF
    cubist = render_cubist(image, seed)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cubist.save(output_path)
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
