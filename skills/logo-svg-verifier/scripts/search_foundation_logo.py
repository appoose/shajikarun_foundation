#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import subprocess
from pathlib import Path

BASE = {
    "tip": [289, 628],
    "top": [607, 281],
    "join": [681, 396],
    "left_apex": [442, 475],
    "inner": [537, 613],
    "center": [653, 768],
    "right_pivot": [737, 625],
    "right_apex": [936, 502],
    "right_lower": [1068, 643],
    "base_right": [793, 745],
    "base_left": [309, 744],
    "drop": {"rx": 28, "ry": 30, "attach_dy": -1},
    "symbol_stroke": 8,
    "rain_stroke": 10,
}

MUTABLE_POINTS = {
    "tip": 8,
    "top": 10,
    "join": 10,
    "left_apex": 12,
    "inner": 18,
    "center": 12,
    "right_pivot": 12,
    "right_apex": 14,
    "right_lower": 12,
    "base_right": 10,
    "base_left": 8,
}
DROP_MUTABLE = {"rx": 6, "ry": 8, "attach_dy": 4}
SCALAR_MUTABLE = {
    "symbol_stroke": 1,
    "rain_stroke": 1,
}
RMSE_RE = re.compile(r"\(([^)]+)\)")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Search for a better clean foundation logo using create/verify iterations.")
    p.add_argument("--reference", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--iterations", type=int, default=40)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--workdir", default=".")
    p.add_argument("--report-dir", default="/tmp/foundation-logo-search")
    p.add_argument("--generator", default="skills/raster-logo-to-svg/scripts/generate_foundation_logo_clean.py")
    p.add_argument("--verifier", default="skills/logo-svg-verifier/scripts/verify_logo.py")
    p.add_argument("--crop", default="849x642+225+235")
    p.add_argument("--sizes", nargs="+", default=["1280", "640"])
    p.add_argument("--renderers", nargs="+", default=["qlmanage"])
    p.add_argument("--start-params", help="Optional JSON file to seed the search.")
    p.add_argument("--point-scale", type=float, default=1.0)
    p.add_argument("--drop-scale", type=float, default=1.0)
    p.add_argument("--mutation-rate", type=float, default=0.75)
    p.add_argument("--trim", action="store_true")
    return p.parse_args()


def score_report(path: Path) -> float:
    data = json.loads(path.read_text())
    scores = []
    for item in data["results"]:
        if "rmse" not in item:
            return float("inf")
        m = RMSE_RE.search(item["rmse"])
        if not m:
            return float("inf")
        scores.append(float(m.group(1)))
    return sum(scores) / len(scores)


def mutate(params: dict, rng: random.Random, point_scale: float, drop_scale: float, mutation_rate: float) -> dict:
    out = json.loads(json.dumps(params))
    for key, spread in MUTABLE_POINTS.items():
        if rng.random() < mutation_rate:
            scaled = max(1, round(spread * point_scale))
            out[key][0] += rng.randint(-scaled, scaled)
            out[key][1] += rng.randint(-scaled, scaled)
    for key, spread in DROP_MUTABLE.items():
        if rng.random() < mutation_rate:
            scaled = max(1, round(spread * drop_scale))
            out["drop"][key] += rng.randint(-scaled, scaled)
    for key, spread in SCALAR_MUTABLE.items():
        if rng.random() < mutation_rate:
            scaled = max(1, round(spread * point_scale))
            out[key] += rng.randint(-scaled, scaled)
    out["drop"]["rx"] = max(18, out["drop"]["rx"])
    out["drop"]["ry"] = max(24, out["drop"]["ry"])
    out["drop"]["attach_dy"] = max(-8, min(8, out["drop"]["attach_dy"]))
    out["symbol_stroke"] = max(6, min(16, out["symbol_stroke"]))
    out["rain_stroke"] = max(6, min(16, out["rain_stroke"]))
    return out


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n")


def run(cmd: list[str], cwd: Path) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd)}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}")


def main() -> None:
    args = parse_args()
    rng = random.Random(args.seed)
    workdir = Path(args.workdir).resolve()
    report_dir = Path(args.report_dir).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    candidate = Path(args.candidate).resolve()
    reference = Path(args.reference).resolve()
    generator = Path(args.generator).resolve()
    verifier = Path(args.verifier).resolve()

    best = json.loads(Path(args.start_params).read_text()) if args.start_params else BASE
    best_score = float("inf")
    best_svg = report_dir / "best.svg"
    best_params = report_dir / "best-params.json"

    for iteration in range(1, args.iterations + 1):
        params = best if iteration == 1 else mutate(best, rng, args.point_scale, args.drop_scale, args.mutation_rate)
        params_path = report_dir / f"params-{iteration:03d}.json"
        report_path = report_dir / f"report-{iteration:03d}.json"
        artifact_dir = report_dir / f"artifacts-{iteration:03d}"
        candidate_iter = report_dir / f"{candidate.stem}-{iteration:03d}{candidate.suffix or '.svg'}"
        write_json(params_path, params)

        run([
            "python3", str(generator), str(candidate_iter),
            "--params", str(params_path),
            "--omit-lower-trace",
        ], workdir)
        verify_cmd = [
            "python3", str(verifier), str(reference), str(candidate_iter),
            "--crop", args.crop,
            "--sizes", *args.sizes,
            "--renderers", *args.renderers,
            "--report", str(report_path),
            "--artifact-dir", str(artifact_dir),
        ]
        if args.trim:
            verify_cmd.insert(6, "--trim")
        run(verify_cmd, workdir)

        score = score_report(report_path)
        if score < best_score:
            best = params
            best_score = score
            shutil.copyfile(candidate_iter, best_svg)
            shutil.copyfile(params_path, best_params)
            status = "best"
        else:
            status = "keep"

        print(json.dumps({
            "iteration": iteration,
            "score": score,
            "best_score": best_score,
            "status": status,
        }))

    if best_svg.exists():
        shutil.copyfile(best_svg, candidate)


if __name__ == "__main__":
    main()
