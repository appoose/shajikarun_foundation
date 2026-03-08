#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List


def run(cmd: List[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd)}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}")
    return proc


def magick_compare(a: Path, b: Path) -> str:
    proc = subprocess.run([
        "magick",
        "compare",
        "-metric",
        "RMSE",
        str(a),
        str(b),
        "null:",
    ], text=True, capture_output=True)
    metric = (proc.stderr or proc.stdout).strip()
    if not metric:
        metric = f"exit={proc.returncode}"
    return metric


def render_magick(candidate: Path, out_png: Path, size: int) -> None:
    run(["magick", "-background", "white", "-density", "144", str(candidate), "-resize", f"{size}x{size}", str(out_png)])


def render_qlmanage(candidate: Path, out_dir: Path, size: int) -> Path:
    if shutil.which("qlmanage") is None:
        raise RuntimeError("qlmanage not available")
    run(["qlmanage", "-t", "-s", str(size), "-o", str(out_dir), str(candidate)])
    png = out_dir / f"{candidate.name}.png"
    if not png.exists():
        alt = Path("/private") / out_dir.relative_to(Path("/")) / f"{candidate.name}.png"
        if alt.exists():
            return alt
        raise RuntimeError(f"Quick Look output not found for {candidate}")
    return png


def trim_image(src: Path, dst: Path) -> None:
    run(["magick", str(src), "-trim", "+repage", str(dst)])


def crop_image(src: Path, dst: Path, geometry: str) -> None:
    run(["magick", str(src), "-crop", geometry, "+repage", str(dst)])


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Verify an SVG logo against a raster reference.")
    p.add_argument("reference")
    p.add_argument("candidate")
    p.add_argument("--sizes", nargs="+", type=int, default=[1280, 960, 640, 320])
    p.add_argument("--renderers", nargs="+", choices=["magick", "qlmanage"], default=["magick"])
    p.add_argument("--crop", help="Optional ImageMagick crop geometry, e.g. 849x642+225+235")
    p.add_argument("--trim", action="store_true")
    p.add_argument("--report", help="Optional JSON report path.")
    p.add_argument("--artifact-dir", default="/tmp/logo-verify")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    reference = Path(args.reference).resolve()
    candidate = Path(args.candidate).resolve()
    artifact_dir = Path(args.artifact_dir).resolve()
    artifact_dir.mkdir(parents=True, exist_ok=True)

    results = []

    for size in args.sizes:
        ref_base = artifact_dir / f"ref-{size}.png"
        run(["magick", str(reference), "-resize", f"{size}x{size}", str(ref_base)])
        ref_cmp = ref_base
        if args.crop:
            ref_cmp = artifact_dir / f"ref-{size}-crop.png"
            crop_image(ref_base, ref_cmp, args.crop)
        if args.trim:
            trimmed = artifact_dir / f"ref-{size}-trim.png"
            trim_image(ref_cmp, trimmed)
            ref_cmp = trimmed

        for renderer in args.renderers:
            out_png = artifact_dir / f"{candidate.stem}-{renderer}-{size}.png"
            try:
                if renderer == "magick":
                    render_magick(candidate, out_png, size)
                else:
                    tmpdir = artifact_dir / f"ql-{size}"
                    tmpdir.mkdir(parents=True, exist_ok=True)
                    ql_png = render_qlmanage(candidate, tmpdir, size)
                    shutil.copyfile(ql_png, out_png)

                cmp_png = out_png
                if args.crop:
                    cropped = artifact_dir / f"{candidate.stem}-{renderer}-{size}-crop.png"
                    crop_image(out_png, cropped, args.crop)
                    cmp_png = cropped
                if args.trim:
                    trimmed = artifact_dir / f"{candidate.stem}-{renderer}-{size}-trim.png"
                    trim_image(cmp_png, trimmed)
                    cmp_png = trimmed

                metric = magick_compare(ref_cmp, cmp_png)
                results.append({
                    "renderer": renderer,
                    "size": size,
                    "rmse": metric,
                    "artifacts": {
                        "reference": str(ref_cmp),
                        "rendered": str(cmp_png),
                    },
                })
            except Exception as exc:
                results.append({
                    "renderer": renderer,
                    "size": size,
                    "error": str(exc),
                    "artifacts": {
                        "reference": str(ref_cmp),
                    },
                })

    report = {
        "reference": str(reference),
        "candidate": str(candidate),
        "trim": args.trim,
        "results": results,
    }

    text = json.dumps(report, indent=2)
    if args.report:
        Path(args.report).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
