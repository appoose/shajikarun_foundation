#!/usr/bin/env python3
"""Download YouTube interviews and generate transcript-driven website content."""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from openai import OpenAI


DEFAULT_OUTPUT_ROOT = Path("research/interviews/outputs")
DEFAULT_FRAME_COUNT = 8
DEFAULT_EPISODE_MINUTES = 6
TRANSCRIPTION_MODEL = "gpt-4o-transcribe"
ANALYSIS_MODEL = "gpt-5"
REPO_ROOT = Path(__file__).resolve().parent.parent
MIN_SUBTITLE_WORDS = 80


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download a YouTube interview, transcribe it, and generate episodic summaries."
    )
    parser.add_argument("urls", nargs="*", help="One or more YouTube URLs.")
    parser.add_argument(
        "--url-file",
        type=Path,
        help="Optional newline-delimited file of YouTube URLs.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=DEFAULT_OUTPUT_ROOT,
        help=f"Directory where generated files are written. Default: {DEFAULT_OUTPUT_ROOT}",
    )
    parser.add_argument(
        "--frame-count",
        type=int,
        default=DEFAULT_FRAME_COUNT,
        help=f"How many frames to sample for visual analysis. Default: {DEFAULT_FRAME_COUNT}",
    )
    parser.add_argument(
        "--episode-minutes",
        type=int,
        default=DEFAULT_EPISODE_MINUTES,
        help=f"Approximate duration of each summary episode in minutes. Default: {DEFAULT_EPISODE_MINUTES}",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Reuse an already-downloaded video inside the output folder.",
    )
    parser.add_argument(
        "--keep-audio",
        action="store_true",
        help="Keep the extracted audio file after analysis.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    urls = collect_urls(args.urls, args.url_file)
    if not urls:
        raise SystemExit("Provide at least one URL or pass --url-file.")

    assert_tool("yt-dlp")
    assert_tool("ffmpeg")
    assert_tool("ffprobe")

    load_env_file(REPO_ROOT / ".env.local")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("Set OPENAI_API_KEY in .env.local or your shell before running this script.")

    client = create_openai_client(api_key)

    args.output_root.mkdir(parents=True, exist_ok=True)
    for url in urls:
        process_url(
            client=client,
            url=url,
            output_root=args.output_root,
            frame_count=args.frame_count,
            episode_minutes=args.episode_minutes,
            skip_download=args.skip_download,
            keep_audio=args.keep_audio,
        )
    return 0


def collect_urls(cli_urls: list[str], url_file: Path | None) -> list[str]:
    urls = [url.strip() for url in cli_urls if url.strip()]
    if url_file:
        urls.extend(
            line.strip()
            for line in url_file.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
    return dedupe_preserve_order(urls)


def dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def process_url(
    client: Any,
    url: str,
    output_root: Path,
    frame_count: int,
    episode_minutes: int,
    skip_download: bool,
    keep_audio: bool,
) -> None:
    metadata = fetch_video_metadata(url)
    video_id = metadata["id"]
    slug = slugify(metadata["title"]) or video_id

    interview_root = output_root / f"{video_id}-{slug}"
    media_dir = interview_root / "media"
    frames_dir = interview_root / "frames"
    interview_root.mkdir(parents=True, exist_ok=True)
    media_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    if outputs_already_complete(interview_root):
        print(f"\n==> {metadata['title']}", flush=True)
        print(f"Skipping completed output set at {interview_root}", flush=True)
        return

    (interview_root / "source.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"\n==> {metadata['title']}", flush=True)

    video_path = ensure_video_downloaded(url, video_id, media_dir, skip_download)
    subtitle_path = ensure_subtitles_downloaded(url, video_id, media_dir)
    audio_path = media_dir / f"{video_id}.mp3"
    extract_audio(video_path, audio_path)

    frame_paths = sample_frames(video_path, frames_dir, metadata.get("duration"), frame_count)
    transcript_payload = None
    if subtitle_path is not None:
        candidate_payload = normalize_vtt_transcript(subtitle_path.read_text(encoding="utf-8"))
        if subtitles_are_usable(candidate_payload, metadata.get("duration")):
            transcript_payload = candidate_payload

    if transcript_payload is None:
        transcript = transcribe_audio(client, audio_path)
        transcript_payload = normalize_transcript(transcript, metadata.get("duration"))
    transcript_payload["video"] = {
        "id": video_id,
        "title": metadata["title"],
        "url": url,
        "channel": metadata.get("channel"),
        "duration_seconds": metadata.get("duration"),
    }

    (interview_root / "transcript.json").write_text(
        json.dumps(transcript_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (interview_root / "transcript.md").write_text(
        render_transcript_markdown(transcript_payload),
        encoding="utf-8",
    )

    episodes = build_episode_windows(
        transcript_payload["segments"],
        max(1, episode_minutes * 60),
    )
    episodic_analysis = summarize_episodes(
        client=client,
        metadata=metadata,
        transcript_payload=transcript_payload,
        episodes=episodes,
    )
    (interview_root / "episodic_summaries.json").write_text(
        json.dumps(episodic_analysis, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    website_content = analyze_for_website(
        client=client,
        metadata=metadata,
        transcript_payload=transcript_payload,
        episodic_analysis=episodic_analysis,
        frame_paths=frame_paths,
    )
    (interview_root / "website_content.json").write_text(
        json.dumps(website_content, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (interview_root / "website_content.md").write_text(
        render_website_markdown(metadata, episodic_analysis, website_content),
        encoding="utf-8",
    )

    manifest = {
        "source_url": url,
        "video_id": video_id,
        "title": metadata["title"],
        "channel": metadata.get("channel"),
        "duration_seconds": metadata.get("duration"),
        "outputs": {
            "transcript_json": str(interview_root / "transcript.json"),
            "transcript_markdown": str(interview_root / "transcript.md"),
            "episodic_summaries_json": str(interview_root / "episodic_summaries.json"),
            "website_content_json": str(interview_root / "website_content.json"),
            "website_content_markdown": str(interview_root / "website_content.md"),
        },
    }
    (interview_root / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    if not keep_audio and audio_path.exists():
        audio_path.unlink()

    print(f"Saved outputs to {interview_root}", flush=True)


def fetch_video_metadata(url: str) -> dict[str, Any]:
    result = run_command(
        [
            "yt-dlp",
            "--no-playlist",
            "--dump-single-json",
            url,
        ],
        capture_output=True,
    )
    data = json.loads(result.stdout)
    return {
        "id": data["id"],
        "title": data["title"],
        "channel": data.get("channel") or data.get("uploader"),
        "duration": data.get("duration"),
        "upload_date": data.get("upload_date"),
        "description": data.get("description", ""),
    }


def outputs_already_complete(interview_root: Path) -> bool:
    required_files = [
        interview_root / "manifest.json",
        interview_root / "transcript.json",
        interview_root / "transcript.md",
        interview_root / "episodic_summaries.json",
        interview_root / "website_content.json",
        interview_root / "website_content.md",
        interview_root / "source.json",
    ]
    return all(path.exists() and path.stat().st_size > 0 for path in required_files)


def ensure_video_downloaded(url: str, video_id: str, media_dir: Path, skip_download: bool) -> Path:
    existing = find_existing_video(media_dir, video_id)
    if skip_download and existing:
        return existing

    run_command(
        [
            "yt-dlp",
            "--no-playlist",
            "--merge-output-format",
            "mp4",
            "--output",
            str(media_dir / f"{video_id}.%(ext)s"),
            url,
        ]
    )
    downloaded = find_existing_video(media_dir, video_id)
    if downloaded is None:
        raise RuntimeError(f"Unable to locate downloaded video for {video_id}")
    return downloaded


def find_existing_video(media_dir: Path, video_id: str) -> Path | None:
    for candidate in sorted(media_dir.glob(f"{video_id}.*")):
        if candidate.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}:
            return candidate
    return None


def extract_audio(video_path: Path, audio_path: Path) -> None:
    run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-b:a",
            "96k",
            str(audio_path),
        ]
    )


def ensure_subtitles_downloaded(url: str, video_id: str, media_dir: Path) -> Path | None:
    existing = find_existing_subtitle(media_dir, video_id)
    if existing is not None:
        return existing

    try:
        run_command(
            [
                "yt-dlp",
                "--skip-download",
                "--write-auto-subs",
                "--write-subs",
                "--sub-format",
                "vtt",
                "--sub-langs",
                "en.*,en",
                "--output",
                str(media_dir / f"{video_id}.%(ext)s"),
                url,
            ]
        )
    except subprocess.CalledProcessError:
        return find_existing_subtitle(media_dir, video_id)
    return find_existing_subtitle(media_dir, video_id)


def find_existing_subtitle(media_dir: Path, video_id: str) -> Path | None:
    subtitle_candidates = [
        media_dir / f"{video_id}.en-orig.vtt",
        media_dir / f"{video_id}.en.vtt",
    ]
    for candidate in subtitle_candidates:
        if candidate.exists():
            return candidate
    for candidate in sorted(media_dir.glob(f"{video_id}*.vtt")):
        if candidate.exists():
            return candidate
    return None


def sample_frames(video_path: Path, frames_dir: Path, duration: int | None, frame_count: int) -> list[Path]:
    if frame_count <= 0:
        return []

    if duration is None:
        duration = probe_duration(video_path)
    if duration <= 0:
        return []

    safe_start = min(10, max(0, duration // 10))
    safe_end = max(safe_start + 1, duration - min(10, max(0, duration // 10)))
    span = max(1, safe_end - safe_start)
    step = span / float(frame_count)

    paths: list[Path] = []
    for index in range(frame_count):
        second = safe_start + int(math.floor(index * step))
        frame_path = frames_dir / f"frame-{index + 1:02d}.jpg"
        run_command(
            [
                "ffmpeg",
                "-y",
                "-ss",
                str(second),
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-update",
                "1",
                "-vf",
                "scale=960:-1",
                str(frame_path),
            ]
        )
        paths.append(frame_path)
    return paths


def transcribe_audio(client: OpenAI, audio_path: Path) -> Any:
    with audio_path.open("rb") as audio_file:
        return client.audio.transcriptions.create(
            model=TRANSCRIPTION_MODEL,
            file=audio_file,
            response_format="text",
        )


def normalize_transcript(transcript: Any, duration_hint: int | None = None) -> dict[str, Any]:
    if isinstance(transcript, str):
        text = clean_whitespace(transcript)
        return {
            "language": None,
            "duration": duration_hint,
            "text": text,
            "segments": [
                {
                    "index": 0,
                    "start": 0.0,
                    "end": float(duration_hint or 0.0),
                    "text": text,
                }
            ]
            if text
            else [],
        }

    segments = []
    for index, segment in enumerate(getattr(transcript, "segments", []) or []):
        segments.append(
            {
                "index": index,
                "start": round(float(getattr(segment, "start", 0.0)), 2),
                "end": round(float(getattr(segment, "end", 0.0)), 2),
                "text": clean_whitespace(getattr(segment, "text", "")),
            }
        )
    return {
        "language": getattr(transcript, "language", None),
        "duration": getattr(transcript, "duration", None),
        "text": clean_whitespace(getattr(transcript, "text", "")),
        "segments": segments,
    }


def normalize_vtt_transcript(vtt_text: str) -> dict[str, Any]:
    segments: list[dict[str, Any]] = []
    lines = [line.rstrip() for line in vtt_text.splitlines()]
    index = 0

    while index < len(lines):
        line = lines[index].strip()
        if not line or line == "WEBVTT":
            index += 1
            continue
        if "-->" not in line:
            index += 1
            continue

        start_raw, end_raw = [part.strip() for part in line.split("-->", 1)]
        index += 1

        while index < len(lines) and not lines[index].strip():
            index += 1

        text_lines: list[str] = []
        while index < len(lines):
            current_line = lines[index].strip()
            if not current_line or "-->" in current_line:
                break
            text_lines.append(current_line)
            index += 1

        if index < len(lines) and "-->" in lines[index]:
            pass
        else:
            while index < len(lines) and not lines[index].strip():
                index += 1

        text = strip_vtt_tags(clean_whitespace(" ".join(text_lines)))
        if text:
            segments.append(
                {
                    "index": len(segments),
                    "start": parse_vtt_timestamp(start_raw),
                    "end": parse_vtt_timestamp(end_raw.split(" ", 1)[0]),
                    "text": text,
                }
            )

    duration = segments[-1]["end"] if segments else None
    return {
        "language": None,
        "duration": duration,
        "text": clean_whitespace(" ".join(segment["text"] for segment in segments)),
        "segments": segments,
    }


def strip_vtt_tags(value: str) -> str:
    value = re.sub(r"<\d{2}:\d{2}:\d{2}\.\d{3}>", "", value)
    value = re.sub(r"</?[^>]+>", "", value)
    return clean_whitespace(value)


def subtitles_are_usable(transcript_payload: dict[str, Any], duration_hint: int | None) -> bool:
    text = transcript_payload.get("text", "")
    word_count = len(text.split())
    if word_count >= MIN_SUBTITLE_WORDS:
        return True
    if duration_hint and duration_hint <= 90 and word_count >= 20:
        return True
    return False


def parse_vtt_timestamp(value: str) -> float:
    cleaned = value.replace(",", ".")
    parts = cleaned.split(":")
    if len(parts) == 3:
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = float(parts[2])
        return round(hours * 3600 + minutes * 60 + seconds, 2)
    if len(parts) == 2:
        minutes = int(parts[0])
        seconds = float(parts[1])
        return round(minutes * 60 + seconds, 2)
    raise ValueError(f"Unexpected VTT timestamp: {value}")


def build_episode_windows(segments: list[dict[str, Any]], target_seconds: int) -> list[dict[str, Any]]:
    if not segments:
        return []

    episodes: list[dict[str, Any]] = []
    current_segments: list[dict[str, Any]] = []
    current_start = segments[0]["start"]

    for segment in segments:
        if not current_segments:
            current_start = segment["start"]
        current_segments.append(segment)
        current_end = segment["end"]
        if current_end - current_start >= target_seconds:
            episodes.append(episode_from_segments(len(episodes) + 1, current_segments))
            current_segments = []

    if current_segments:
        episodes.append(episode_from_segments(len(episodes) + 1, current_segments))

    return episodes


def episode_from_segments(index: int, segments: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "episode": index,
        "start": segments[0]["start"],
        "end": segments[-1]["end"],
        "transcript_excerpt": " ".join(segment["text"] for segment in segments).strip(),
    }


def summarize_episodes(
    client: Any,
    metadata: dict[str, Any],
    transcript_payload: dict[str, Any],
    episodes: list[dict[str, Any]],
) -> dict[str, Any]:
    episode_blocks = []
    for episode in episodes:
        episode_blocks.append(
            (
                f"Episode {episode['episode']} | {format_timestamp(episode['start'])}"
                f" - {format_timestamp(episode['end'])}\n{episode['transcript_excerpt']}"
            )
        )

    prompt = f"""
You are preparing editorial research notes for a memorial and archive website about filmmaker Shaji N. Karun.

Video title: {metadata['title']}
Channel: {metadata.get('channel') or 'Unknown'}

Create JSON with this exact shape:
{{
  "episodes": [
    {{
      "episode": 1,
      "time_range": "00:00-05:59",
      "headline": "short heading",
      "summary": "2-4 sentence summary",
      "themes": ["theme 1", "theme 2"],
      "people": ["person 1"],
      "films": ["film 1"],
      "website_use": "how the site could reuse this segment"
    }}
  ]
}}

Rules:
- Return valid JSON only.
- Base the response strictly on the transcript material.
- Preserve uncertainty when the transcript is ambiguous.
- Keep headings factual, not promotional.

Transcript episodes:

{chr(10).join(episode_blocks)}
""".strip()

    response = client.responses.create(
        model=ANALYSIS_MODEL,
        input=prompt,
    )
    payload = parse_json_response(response.output_text)
    if "episodes" not in payload:
        raise RuntimeError("Model response did not include episodic summaries.")
    return payload


def analyze_for_website(
    client: Any,
    metadata: dict[str, Any],
    transcript_payload: dict[str, Any],
    episodic_analysis: dict[str, Any],
    frame_paths: list[Path],
) -> dict[str, Any]:
    transcript_excerpt = transcript_payload["text"][:20000]
    episode_digest = json.dumps(episodic_analysis, ensure_ascii=False)

    content: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": [
                {
                    "type": "input_text",
                    "text": (
                        "You are generating structured editorial notes for a static website about "
                        "Shaji N. Karun. Use the transcript and sampled frames from a YouTube interview "
                        "to identify useful website content. Return valid JSON only."
                    ),
                },
                {
                    "type": "input_text",
                    "text": (
                        "Return this exact shape:\n"
                        "{\n"
                        '  "hero_blurb": "2-3 sentences",\n'
                        '  "long_summary": "1 short paragraph",\n'
                        '  "key_topics": ["topic"],\n'
                        '  "notable_quotes": [{"quote": "quote text", "speaker": "speaker or unknown", "time_range": "00:00-00:30"}],\n'
                        '  "timeline_highlights": [{"time_range": "00:00-04:00", "event": "what is discussed"}],\n'
                        '  "visual_observations": ["what the sampled frames show"],\n'
                        '  "content_angles": ["possible article or exhibit angles"],\n'
                        '  "archive_tags": ["keyword"],\n'
                        '  "editorial_risks": ["gaps, uncertainties, or verification needs"]\n'
                        "}"
                    ),
                },
                {
                    "type": "input_text",
                    "text": (
                        f"Video metadata:\n{json.dumps(metadata, ensure_ascii=False, indent=2)}\n\n"
                        f"Episodic transcript summaries:\n{episode_digest}\n\n"
                        f"Transcript excerpt:\n{transcript_excerpt}"
                    ),
                },
            ],
        }
    ]

    for frame_path in frame_paths:
        content[0]["content"].append(
            {
                "type": "input_image",
                "image_url": f"data:image/jpeg;base64,{encode_image(frame_path)}",
                "detail": "low",
            }
        )

    response = client.responses.create(
        model=ANALYSIS_MODEL,
        input=content,
    )
    return parse_json_response(response.output_text)


def render_transcript_markdown(transcript_payload: dict[str, Any]) -> str:
    lines = [
        f"# {transcript_payload['video']['title']}",
        "",
        f"- Source: {transcript_payload['video']['url']}",
        f"- Channel: {transcript_payload['video'].get('channel') or 'Unknown'}",
        f"- Duration: {format_timestamp(float(transcript_payload.get('duration') or 0))}",
        "",
        "## Transcript",
        "",
    ]
    for segment in transcript_payload["segments"]:
        lines.append(
            f"**{format_timestamp(segment['start'])} - {format_timestamp(segment['end'])}**  "
            f"{segment['text']}"
        )
    lines.append("")
    return "\n".join(lines)


def render_website_markdown(
    metadata: dict[str, Any],
    episodic_analysis: dict[str, Any],
    website_content: dict[str, Any],
) -> str:
    lines = [
        f"# Website Content Notes: {metadata['title']}",
        "",
        f"- Source URL: https://www.youtube.com/watch?v={metadata['id']}",
        f"- Channel: {metadata.get('channel') or 'Unknown'}",
        "",
        "## Hero Blurb",
        "",
        website_content.get("hero_blurb", "").strip(),
        "",
        "## Long Summary",
        "",
        website_content.get("long_summary", "").strip(),
        "",
        "## Key Topics",
        "",
    ]

    for topic in website_content.get("key_topics", []):
        lines.append(f"- {topic}")

    lines.extend(["", "## Episodic Summaries", ""])
    for episode in episodic_analysis.get("episodes", []):
        lines.append(
            f"### Episode {episode['episode']} ({episode['time_range']})"
        )
        lines.append("")
        lines.append(f"**{episode['headline']}**")
        lines.append("")
        lines.append(episode["summary"])
        lines.append("")
        if episode.get("website_use"):
            lines.append(f"Website use: {episode['website_use']}")
            lines.append("")

    lines.extend(["## Notable Quotes", ""])
    for item in website_content.get("notable_quotes", []):
        speaker = item.get("speaker") or "Unknown"
        time_range = item.get("time_range") or "Unknown"
        lines.append(f"- {item.get('quote', '').strip()} ({speaker}, {time_range})")

    lines.extend(["", "## Content Angles", ""])
    for angle in website_content.get("content_angles", []):
        lines.append(f"- {angle}")

    lines.extend(["", "## Editorial Risks", ""])
    for risk in website_content.get("editorial_risks", []):
        lines.append(f"- {risk}")

    lines.append("")
    return "\n".join(lines)


def parse_json_response(text: str) -> dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)


def encode_image(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def probe_duration(video_path: Path) -> int:
    result = run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
    )
    return int(float(result.stdout.strip()))


def slugify(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return re.sub(r"-{2,}", "-", value)


def clean_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def format_timestamp(value: float) -> str:
    total_seconds = max(0, int(value))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def assert_tool(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"Required tool not found on PATH: {name}")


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


def create_openai_client(api_key: str) -> Any:
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - handled at runtime
        raise SystemExit(
            "The `openai` package is required. Install dependencies with `pip install -r requirements.txt`."
        ) from exc
    return OpenAI(api_key=api_key)


def run_command(command: list[str], capture_output: bool = False) -> subprocess.CompletedProcess[str]:
    print(f"$ {' '.join(command)}", flush=True)
    return subprocess.run(
        command,
        check=True,
        text=True,
        capture_output=capture_output,
    )


if __name__ == "__main__":
    sys.exit(main())
