#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable

from PIL import Image


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Trace a raster logo into an SVG by thresholding dark pixel runs."
    )
    parser.add_argument("input_image", help="Path to the raster input image.")
    parser.add_argument("output_svg", help="Path to the SVG file to write.")
    parser.add_argument(
        "--threshold",
        type=int,
        default=23,
        help="Pixels darker than this grayscale value become black. Default: 23.",
    )
    parser.add_argument(
        "--viewbox",
        nargs=2,
        metavar=("WIDTH", "HEIGHT"),
        type=int,
        help="Overall SVG viewBox size. Default: use the source image size.",
    )
    parser.add_argument(
        "--crop",
        nargs=4,
        metavar=("LEFT", "TOP", "WIDTH", "HEIGHT"),
        type=int,
        help="Explicit crop rectangle inside the source image.",
    )
    parser.add_argument(
        "--trim-auto",
        action="store_true",
        help="Automatically trim non-white content from the source image.",
    )
    parser.add_argument(
        "--trim-threshold",
        type=int,
        default=250,
        help="Pixels darker than this count as content during auto-trim. Default: 250.",
    )
    parser.add_argument(
        "--background",
        default="#fff",
        help="Background fill for the SVG. Default: #fff.",
    )
    return parser.parse_args()


def auto_trim_bounds(image: Image.Image, threshold: int) -> tuple[int, int, int, int]:
    gray = image.convert("L")
    px = gray.load()
    w, h = gray.size
    left = w
    top = h
    right = -1
    bottom = -1
    for y in range(h):
        for x in range(w):
            if px[x, y] < threshold:
                if x < left:
                    left = x
                if y < top:
                    top = y
                if x > right:
                    right = x
                if y > bottom:
                    bottom = y
    if right == -1:
        raise SystemExit("No non-white content found during auto-trim.")
    return left, top, right - left + 1, bottom - top + 1


def iter_black_runs(image: Image.Image, threshold: int, offset_x: int, offset_y: int) -> Iterable[str]:
    gray = image.convert("L")
    w, h = gray.size
    px = gray.load()
    for y in range(h):
        x = 0
        while x < w:
            if px[x, y] < threshold:
                start = x
                while x < w and px[x, y] < threshold:
                    x += 1
                run = x - start
                yield f"M{offset_x + start} {offset_y + y}h{run}v1h-{run}z"
            else:
                x += 1


def main() -> None:
    args = parse_args()
    source = Image.open(args.input_image).convert("RGB")
    source_w, source_h = source.size

    if args.crop and args.trim_auto:
        raise SystemExit("Use either --crop or --trim-auto, not both.")

    if args.crop:
        left, top, width, height = args.crop
    elif args.trim_auto:
        left, top, width, height = auto_trim_bounds(source, args.trim_threshold)
    else:
        left, top, width, height = 0, 0, source_w, source_h

    cropped = source.crop((left, top, left + width, top + height))

    if args.viewbox:
        view_w, view_h = args.viewbox
    else:
        view_w, view_h = source_w, source_h

    path_data = "".join(iter_black_runs(cropped, args.threshold, left, top))
    svg = "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {view_w} {view_h}">',
            f'  <rect width="{view_w}" height="{view_h}" fill="{args.background}"/>',
            f'  <path d="{path_data}" fill="#000"/>',
            "</svg>",
            "",
        ]
    )
    Path(args.output_svg).write_text(svg)


if __name__ == "__main__":
    main()
