# Shaji N. Karun Foundation

Static multi-page website scaffold for GitHub Pages.

## Pages

- `index.html` - memorial homepage
- `about.html` - biography and timeline
- `films.html` - selected filmography with temporary public images
- `foundation.html` - foundation direction and logo symbolism
- `contact.html` - temporary contact and project note

## Local preview

Because this is a plain static site, you can preview it with any static file server. For example:

```bash
python3 -m http.server 8000
```

Then open `http://localhost:8000`.

## Deployment

Deployment is configured through GitHub Actions in `.github/workflows/deploy-pages.yml`.

## Interview Ingestion Pipeline

This repo now includes a local research pipeline for long-form interview videos. It can:

- download YouTube interviews with `yt-dlp`
- extract audio and transcribe with the OpenAI API
- sample frames from the video for lightweight visual analysis
- break the interview into episode-style chunks
- generate structured website content notes in JSON and Markdown

### Files

- `scripts/analyze_youtube_interview.py` - main pipeline script
- `research/interviews/shaji-karun-urls.txt` - seed URLs for two Shaji N. Karun interviews
- `research/interviews/outputs/` - generated transcripts and summaries

### Setup

Create a virtual environment, install dependencies, and export your API key:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export OPENAI_API_KEY=your_key_here
```

`ffmpeg` and `yt-dlp` must also be available on your `PATH`.

If you keep secrets in `.env.local`, the script will automatically read `OPENAI_API_KEY` from that file before falling back to the shell environment.

### Example usage

Process the two sample interviews:

```bash
python3 scripts/analyze_youtube_interview.py \
  --url-file research/interviews/shaji-karun-urls.txt
```

Process a single interview:

```bash
python3 scripts/analyze_youtube_interview.py \
  "https://www.youtube.com/watch?v=yU2MX3N0mTY"
```

Reuse already-downloaded media:

```bash
python3 scripts/analyze_youtube_interview.py \
  --skip-download \
  --url-file research/interviews/shaji-karun-urls.txt
```

### Output structure

For each video, the script writes a folder under `research/interviews/outputs/` containing:

- `source.json` - source metadata from YouTube
- `transcript.json` - transcript text and timestamped segments
- `transcript.md` - readable transcript for editorial review
- `episodic_summaries.json` - chunk-by-chunk interview summaries
- `website_content.json` - structured content ideas for the website
- `website_content.md` - human-readable editorial notes
- `manifest.json` - quick index of generated artifacts

Raw video, extracted audio, and sampled frames are stored in generated subfolders and ignored by Git.
