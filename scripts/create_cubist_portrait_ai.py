#!/usr/bin/env python3

from __future__ import annotations

import argparse
import base64
import os
from contextlib import ExitStack
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "gpt-image-1"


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


def output_path_for(input_path: Path) -> Path:
    return input_path.parent / "cubist" / f"{input_path.stem}_cubist_ai.png"


def build_preserve_identity_prompt(include_style_suffix: bool = True) -> str:
    prompt = (
        "Transform the input photo into a cubist painted portrait while preserving the exact same person, the same side-profile pose, "
        "the same silhouette, the same facial proportions, the same hairstyle mass, and the same lighting direction from the source image. "
        "Do not invent a different face. Do not rotate the head. Do not make the subject frontal. Keep the image clearly recognizable as the source person. "
        "Render it as a tasteful hand-painted cubist illustration with angular painted planes, bold dark contour lines, flat brushy color shapes, "
        "and subtle paper texture. Use a restrained palette of cream, ochre, dusty rose, slate blue, warm brown, and black on a light paper background. "
        "Avoid photorealism, avoid generic AI beauty-portrait features, avoid low-poly CGI facets, avoid changing age or ethnicity, and avoid text."
    )
    if include_style_suffix:
        prompt += (
            " Style direction: early-20th-century cubist illustration, simplified geometric facial planes, strong black contouring, "
            "cream paper background, and muted painterly colors similar to a classic cubist poster portrait."
        )
    return prompt


def edit_images(
    image_paths: list[Path],
    prompt: str,
    *,
    model: str = DEFAULT_MODEL,
    quality: str = "high",
    size: str = "1024x1536",
) -> bytes:
    load_env_file(REPO_ROOT / ".env.local")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("Set OPENAI_API_KEY in .env.local or your shell before running this script.")

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - runtime only
        raise SystemExit("The `openai` package is required. Activate .venv before running this script.") from exc

    client = OpenAI(api_key=api_key)
    with ExitStack() as stack:
        files = [stack.enter_context(path.open("rb")) for path in image_paths]
        result = client.images.edit(
            model=model,
            image=files,
            prompt=prompt,
            quality=quality,
            size=size,
        )

    if not result.data:
        raise SystemExit("The image API returned no image data.")
    return base64.b64decode(result.data[0].b64_json)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create an AI-generated cubist portrait next to the source image."
    )
    parser.add_argument("input_path", type=Path)
    parser.add_argument(
        "--reference",
        type=Path,
        default=REPO_ROOT / "references" / "portrait_cubist.png",
        help="Style reference image.",
    )
    parser.add_argument("--output-path", type=Path)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--reference-mode",
        choices=("style-text", "blend"),
        default="style-text",
        help="Use the reference as a text-described style guide or as an additional image input.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    input_path = args.input_path.resolve()
    reference_path = args.reference.resolve()
    output_path = (args.output_path or output_path_for(input_path)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    prompt = build_preserve_identity_prompt(include_style_suffix=True)
    if args.reference_mode == "blend":
        prompt = (
            "Use the first image as the source portrait and the second image only as a style reference, not as subject content. "
            + prompt
        )
        image_paths = [input_path, reference_path]
    else:
        image_paths = [input_path]

    image_bytes = edit_images(image_paths, prompt, model=args.model)
    output_path.write_bytes(image_bytes)
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
