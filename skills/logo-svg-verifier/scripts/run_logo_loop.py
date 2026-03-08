#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run a creator/verifier loop for SVG logo work.")
    p.add_argument("--reference", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--create-cmd", required=True, help="Shell command template. May use {iteration}, {reference}, {candidate}, {workdir}.")
    p.add_argument("--iterations", type=int, default=1)
    p.add_argument("--workdir", default=".")
    p.add_argument("--report-dir", default="/tmp/logo-loop-reports")
    p.add_argument("--verify-script", default="skills/logo-svg-verifier/scripts/verify_logo.py")
    p.add_argument("--sizes", nargs="+", type=int, default=[1280, 960, 640, 320])
    p.add_argument("--renderers", nargs="+", default=["magick"])
    p.add_argument("--trim", action="store_true")
    return p.parse_args()


def run_shell(cmd: str, cwd: Path) -> None:
    proc = subprocess.run(cmd, shell=True, cwd=str(cwd), text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"creator command failed: {cmd}")


def main() -> int:
    args = parse_args()
    workdir = Path(args.workdir).resolve()
    report_dir = Path(args.report_dir).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    reference = str(Path(args.reference).resolve())
    candidate = str(Path(args.candidate).resolve())
    verify_script = str(Path(args.verify_script).resolve())

    summary = []
    for iteration in range(1, args.iterations + 1):
        cmd = args.create_cmd.format(iteration=iteration, reference=reference, candidate=candidate, workdir=str(workdir))
        run_shell(cmd, workdir)
        report_path = report_dir / f"iteration-{iteration:03d}.json"
        verify_cmd = [
            sys.executable,
            verify_script,
            reference,
            candidate,
            "--report",
            str(report_path),
            "--artifact-dir",
            str(report_dir / f"artifacts-{iteration:03d}"),
            "--sizes",
            *[str(x) for x in args.sizes],
            "--renderers",
            *args.renderers,
        ]
        if args.trim:
            verify_cmd.append("--trim")
        proc = subprocess.run(verify_cmd, text=True, capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(f"verifier failed on iteration {iteration}\n{proc.stdout}\n{proc.stderr}")
        data = json.loads(proc.stdout)
        summary.append({
            "iteration": iteration,
            "report": str(report_path),
            "results": data["results"],
        })

    print(json.dumps({"iterations": summary}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
