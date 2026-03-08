#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

DEFAULTS = {
    "tip": [259, 590],
    "top": [645, 263],
    "join": [691, 392],
    "left_apex": [455, 472],
    "inner": [560, 558],
    "center": [652, 744],
    "right_pivot": [734, 622],
    "right_apex": [948, 466],
    "right_lower": [1068, 640],
    "base_right": [796, 746],
    "base_left": [305, 747],
    "drop": {
        "rx": 34,
        "ry": 46,
        "attach_dy": 0,
    },
    "symbol_stroke": 10,
    "rain_stroke": 10,
}


def load_lower_trace(path: Path) -> str:
    src = path.read_text()
    start = src.index('<path d="') + len('<path d="')
    end = src.index('" fill="#000"/>', start)
    return src[start:end]


def pt(v: list[int]) -> str:
    return f"{v[0]},{v[1]}"


def drop_path(tip: list[int], drop: dict[str, int]) -> str:
    attach_x = tip[0]
    attach_y = tip[1] + drop.get("attach_dy", 0)
    rx = drop["rx"]
    ry = drop["ry"]
    left = attach_x - rx
    top = attach_y - int(round(ry * 0.48))
    bottom = attach_y + int(round(ry * 1.02))
    upper_ctrl_y = attach_y - int(round(ry * 0.34))
    upper_left_ctrl_y = attach_y - int(round(ry * 0.62))
    low_ctrl_y = attach_y + int(round(ry * 0.72))
    low_left_ctrl_y = attach_y + int(round(ry * 0.88))
    mid_left_x = attach_x - int(round(rx * 0.94))
    lower_left_x = attach_x - int(round(rx * 0.84))
    bottom_x = attach_x - int(round(rx * 0.22))
    return (
        f"{attach_x} {attach_y} "
        f"C {attach_x - int(round(rx * 0.10))} {upper_ctrl_y} {mid_left_x} {upper_left_ctrl_y} {left} {attach_y} "
        f"C {left} {low_ctrl_y} {lower_left_x} {low_left_ctrl_y} {bottom_x} {bottom} "
        f"C {attach_x + int(round(rx * 0.08))} {low_ctrl_y} {attach_x + int(round(rx * 0.03))} {attach_y + int(round(ry * 0.10))} {attach_x} {attach_y} Z"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a clean vector foundation logo from simple shared nodes.")
    parser.add_argument("output_svg")
    parser.add_argument("--params", help="Optional JSON file with node overrides.")
    parser.add_argument("--trace-source", default="assets/foundation-logo.svg")
    parser.add_argument("--omit-lower-trace", action="store_true")
    args = parser.parse_args()

    params = json.loads(json.dumps(DEFAULTS))
    if args.params:
        overrides = json.loads(Path(args.params).read_text())
        for key, value in overrides.items():
            params[key] = value

    lower_trace = "" if args.omit_lower_trace else load_lower_trace(Path(args.trace_source))

    tip = params["tip"]
    top = params["top"]
    join = params["join"]
    left_apex = params["left_apex"]
    inner = params["inner"]
    center = params["center"]
    right_pivot = params["right_pivot"]
    right_apex = params["right_apex"]
    right_lower = params["right_lower"]
    base_right = params["base_right"]
    base_left = params["base_left"]
    drop = params["drop"]
    symbol_stroke = params["symbol_stroke"]
    rain_stroke = params["rain_stroke"]

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 1003" aria-label="Shaji N Karun Foundation clean logo">
<rect width="1280" height="1003" fill="#fff"/>
<defs>
  <clipPath id="lower-trace"><rect x="240" y="760" width="860" height="150"/></clipPath>
</defs>
<g fill="#fff" stroke="none">
  <polygon points="{pt(tip)} {pt(top)} {pt(join)}"/>
  <polygon points="{pt(base_left)} {pt(left_apex)} {pt(center)}"/>
  <polygon points="{pt(left_apex)} {pt(join)} {pt(inner)}"/>
  <polygon points="{pt(join)} {pt(right_pivot)} {pt(center)} {pt(inner)}"/>
  <polygon points="{pt(right_pivot)} {pt(right_apex)} {pt(right_lower)} {pt(base_right)}"/>
</g>
<g fill="none" stroke="#000" stroke-width="{symbol_stroke}" stroke-linecap="round" stroke-linejoin="round">
  <path d="M {tip[0]} {tip[1]} L {top[0]} {top[1]}"/>
  <path d="M {top[0]} {top[1]} L {join[0]} {join[1]}"/>
  <path d="M {right_pivot[0]} {right_pivot[1]} L {right_apex[0]} {right_apex[1]}"/>
  <path d="M {right_apex[0]} {right_apex[1]} L {right_lower[0]} {right_lower[1]}"/>
  <path d="M {right_lower[0]} {right_lower[1]} L {base_right[0]} {base_right[1]}"/>
  <path d="M {base_left[0]} {base_left[1]} L {base_right[0]} {base_right[1]}"/>
  <path d="M {base_left[0]} {base_left[1]} L {left_apex[0]} {left_apex[1]}"/>
  <path d="M {tip[0]} {tip[1]} L {join[0]} {join[1]}"/>
  <path d="M {left_apex[0]} {left_apex[1]} L {center[0]} {center[1]}"/>
  <path d="M {left_apex[0]} {left_apex[1]} L {inner[0]} {inner[1]}"/>
  <path d="M {inner[0]} {inner[1]} L {join[0]} {join[1]}"/>
  <path d="M {join[0]} {join[1]} L {right_pivot[0]} {right_pivot[1]}"/>
  <path d="M {right_pivot[0]} {right_pivot[1]} L {base_right[0]} {base_right[1]}"/>
  <path d="M {center[0]} {center[1]} L {right_pivot[0]} {right_pivot[1]}"/>
  <path d="M {drop_path(tip, drop)}"/>
</g>
<g fill="none" stroke="#000" stroke-width="{rain_stroke}" stroke-linecap="round">
  <path d="M 254 236 L 284 309"/>
  <path d="M 334 236 L 373 332"/>
  <path d="M 419 269 L 443 328"/>
  <path d="M 490 236 L 514 298"/>
  <path d="M 646 236 L 676 310"/>
  <path d="M 742 236 L 778 332"/>
  <path d="M 812 268 L 837 328"/>
  <path d="M 918 236 L 949 309"/>
  <path d="M 286 361 L 329 478"/>
  <path d="M 420 361 L 450 429"/>
  <path d="M 483 390 L 508 451"/>
  <path d="M 712 352 L 753 449"/>
  <path d="M 816 352 L 854 451"/>
  <path d="M 906 352 L 929 411"/>
  <path d="M 260 445 L 290 532"/>
  <path d="M 744 444 L 775 530"/>
  <path d="M 948 446 L 970 514"/>
  <path d="M 220 365 L 240 415"/>
  <path d="M 382 288 L 403 336"/>
  <path d="M 580 346 L 604 406"/>
  <path d="M 657 316 L 679 373"/>
  <path d="M 868 391 L 891 452"/>
</g>
{'' if args.omit_lower_trace else f'<g clip-path="url(#lower-trace)">\\n  <path d="{lower_trace}" fill="#000"/>\\n</g>'}
</svg>
'''
    Path(args.output_svg).write_text(svg)


if __name__ == "__main__":
    main()
