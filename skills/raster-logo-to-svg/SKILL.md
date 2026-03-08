---
name: raster-logo-to-svg
description: Convert raster logos or marks in PNG, JPEG, scans, or screenshots into SVG by combining exact threshold tracing, manual vector cleanup, and rendered comparison checks. Use when recreating a logo as SVG, preserving a traced reference before a clean redraw, closing trace artifacts such as holes or jagged edges, or verifying that a rebuilt SVG still matches the raster at multiple sizes.
---

# Raster Logo To Svg

Use this skill in two passes:

1. Create an exact traced SVG reference from the raster.
2. Rebuild a cleaner SVG on top of that reference and verify it by rendering.

## Workflow

### 1. Inspect the source

- Confirm the input file type and canvas size.
- Find the real content bounds before tracing. For white-background logos, this is usually enough:

```bash
magick input-logo.png -trim -format '%@ %X %Y' info:
```

- If the logo sits inside a larger composition, keep the original canvas and record the content offset. Exact comparisons depend on that offset.

### 2. Generate a traced reference SVG

- Use `scripts/trace_logo.py` to convert dark raster runs into SVG path rectangles.
- Keep the traced SVG as a reference asset before attempting any cleanup.
- Sweep threshold values when exactness matters. Lower thresholds often reduce JPEG noise.

Example:

```bash
python3 scripts/trace_logo.py references/logo.jpeg /tmp/logo-traced.svg --trim-auto --threshold 23
```

For known bounds on a larger canvas:

```bash
python3 scripts/trace_logo.py references/logo.jpeg /tmp/logo-traced.svg \
  --crop 224 232 856 648 \
  --viewbox 1280 1003 \
  --threshold 23
```

### 3. Rebuild the clean SVG

- Preserve the traced SVG as `*-traced.svg` or similar.
- Replace straight traced segments with real vector lines, polygons, rectangles, and curves.
- Redraw fragile areas first:
  - Teardrops
  - Small internal triangles
  - Rounded bars or rounded rectangles
  - Letterforms, if the traced wordmark looks rough
- Keep the traced reference open while moving points. The goal is not abstract neatness. The goal is a cleaner SVG that still lands on the raster geometry.

### 4. Verify by rendering, not by reading the XML

- Render the SVG and compare pixels against the raster.
- Check full size and smaller interface sizes such as `320`, `640`, and `960`.
- If a clean stroke-based SVG renders differently in one renderer, compare in another renderer before assuming the SVG is wrong.

Example exact-trace comparison:

```bash
magick /tmp/logo-traced.svg /tmp/logo-traced.png
magick compare -metric RMSE references/logo.jpeg /tmp/logo-traced.png null:
```

When using clean stroke groups on macOS, use Quick Look for a second rendering check:

```bash
qlmanage -t -s 1280 -o /tmp assets/logo.svg >/tmp/ql_logo.txt 2>&1
```

Read [references/rendering-notes.md](references/rendering-notes.md) when:
- `magick` and browser-like previews disagree
- a symbol disappears in one renderer but not another
- you need a repeatable compare sequence for Quick Look output

### 5. Decide which SVG to keep

- Keep the traced SVG if exact match matters more than cleanliness.
- Keep the clean SVG if the traced version has visible holes, dents, or compression artifacts.
- When possible, keep both:
  - `logo-traced.svg` for exact reference
  - `logo.svg` for production use

## Heuristics

- Start with the traced reference even if the final result should be clean.
- Treat teardrops, counters, and tiny enclosed shapes as custom redraws, not threshold artifacts to preserve.
- If the wordmark becomes the biggest source of mismatch, reduce or rebuild the text separately instead of overfitting the symbol.
- When a compare score improves but the visual output gets worse, trust the rendered image.

## Resources

### scripts/

- `scripts/trace_logo.py`: Create a traced reference SVG from a raster logo with fixed thresholding and either automatic trim or explicit crop bounds.

### references/

- [references/rendering-notes.md](references/rendering-notes.md): Renderer caveats and compare commands for traced versus cleaned SVGs.
