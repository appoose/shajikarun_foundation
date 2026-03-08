#!/usr/bin/env python3

from __future__ import annotations

import argparse
import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
API_ROOT = "https://api.bfl.ai/v1"


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


def request_json(
    url: str,
    *,
    method: str,
    api_key: str,
    payload: dict[str, object] | None = None,
) -> dict[str, object]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "accept": "application/json",
            "Content-Type": "application/json",
            "x-key": api_key,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"BFL API request failed ({exc.code}): {details}") from exc


def download_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"accept": "*/*"})
    with urllib.request.urlopen(request, timeout=180) as response:
        return response.read()


def encode_image(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def edit_images_bfl(
    image_paths: list[Path],
    prompt: str,
    *,
    model: str = "flux-2-max",
    width: int | None = None,
    height: int | None = None,
    output_format: str = "png",
    safety_tolerance: int = 2,
    max_wait_seconds: int = 360,
) -> bytes:
    load_env_file(REPO_ROOT / ".env.local")
    api_key = os.getenv("BFL_API_KEY")
    if not api_key:
        raise SystemExit("Set BFL_API_KEY in .env.local or your shell before running this script.")

    payload: dict[str, object] = {
        "prompt": prompt,
        "output_format": output_format,
        "safety_tolerance": safety_tolerance,
    }
    if width is not None:
        payload["width"] = width
    if height is not None:
        payload["height"] = height

    for index, path in enumerate(image_paths, start=1):
        key = "input_image" if index == 1 else f"input_image_{index}"
        payload[key] = encode_image(path)

    submit = request_json(f"{API_ROOT}/{model}", method="POST", api_key=api_key, payload=payload)
    polling_url = submit.get("polling_url")
    if not isinstance(polling_url, str) or not polling_url:
        raise SystemExit(f"BFL API response did not include a polling URL: {submit}")

    delay = 1.0
    deadline = time.time() + max_wait_seconds
    while time.time() < deadline:
        result = request_json(polling_url, method="GET", api_key=api_key)
        status = str(result.get("status", "")).lower()
        if status in {"ready", "completed"}:
            result_payload = result.get("result")
            if not isinstance(result_payload, dict):
                raise SystemExit(f"BFL API returned an unexpected result payload: {result}")
            image_url = result_payload.get("sample") or result_payload.get("url")
            if not isinstance(image_url, str) or not image_url:
                raise SystemExit(f"BFL API did not return an image URL: {result}")
            return download_bytes(image_url)
        if status in {"error", "failed", "moderated", "content_moderated"}:
            raise SystemExit(f"BFL image edit failed: {json.dumps(result, ensure_ascii=True)}")
        time.sleep(delay)
        delay = min(delay * 1.5, 8.0)

    raise SystemExit(f"BFL image edit timed out after {max_wait_seconds} seconds.")


def output_path_for(input_path: Path) -> Path:
    return input_path.parent / "cubist" / f"{input_path.stem}_cubist_bfl.png"


def default_prompt() -> str:
    return (
        "Preserve the exact same person, pose, profile, and silhouette from the input image while repainting it as a tasteful cubist portrait. "
        "Use angular painted planes, restrained ochre, slate blue, warm brown, dusty rose, cream, and black, with subtle brush texture and strong dark contours. "
        "Do not invent a different face and do not change the subject's identity."
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a BFL cubist image edit next to the input image.")
    parser.add_argument("input_path", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--output-path", type=Path)
    parser.add_argument("--model", default="flux-2-max")
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    parser.add_argument("--prompt")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = args.input_path.resolve()
    output_path = (args.output_path or output_path_for(input_path)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    prompt = args.prompt or default_prompt()
    image_paths = [input_path]
    if args.reference:
        image_paths.append(args.reference.resolve())

    image_bytes = edit_images_bfl(
        image_paths,
        prompt,
        model=args.model,
        width=args.width,
        height=args.height,
    )
    output_path.write_bytes(image_bytes)
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
