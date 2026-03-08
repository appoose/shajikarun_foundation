---
name: logo-svg-verifier
description: Verify an SVG logo or symbol against a raster reference by rendering it, comparing pixels, trimming when needed, checking multiple sizes, and producing machine-readable reports. Use when validating a rebuilt logo, comparing traced versus cleaned SVGs, or running an automated create/verify loop.
---

# Logo Svg Verifier

Use this skill when a logo rebuild needs proof, not just visual opinion.

## Workflow

1. Render the candidate SVG.
2. Compare it against the raster reference.
3. Check at full size and smaller UI sizes.
4. Save a JSON report for each run.

## Commands

Primary verifier:

```bash
python3 scripts/verify_logo.py reference.png candidate.svg --renderers magick qlmanage --sizes 1280 960 640 320
```

Trim content before comparing when the raster sits on a larger white canvas:

```bash
python3 scripts/verify_logo.py reference.png candidate.svg --trim --renderers magick qlmanage --sizes 1280
```

Run a creator/verifier loop with any creator command:

```bash
python3 scripts/run_logo_loop.py \
  --reference references/foundation_logo.jpeg \
  --candidate assets/foundation-logo-clean.svg \
  --create-cmd 'python3 skills/raster-logo-to-svg/scripts/trace_logo.py references/foundation_logo.jpeg assets/foundation-logo-clean.svg --threshold {iteration}' \
  --iterations 3
```

## Rules

- Treat the JSON report as the source of truth for repeatability.
- Use `--trim` when comparing content bounds matters more than page canvas placement.
- Use `qlmanage` on macOS to catch renderer differences for stroke-based SVGs.
- Keep reports under a stable directory so later runs can be compared.

## Resources

- `scripts/verify_logo.py`: Render and compare a candidate SVG to a raster reference.
- `scripts/run_logo_loop.py`: Run any creator command and verify the result after each iteration.
- `references/report-fields.md`: Meaning of the report fields.
