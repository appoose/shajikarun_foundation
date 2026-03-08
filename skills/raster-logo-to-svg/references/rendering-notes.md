# Rendering Notes

## Use the right renderer for the job

- Use `magick` for fast threshold sweeps and RMSE comparisons.
- Use `qlmanage` on macOS when a clean SVG uses stroke-only geometry and you need a browser-like preview.
- Do not assume a blank or partial `magick` render means the SVG is invalid. Check another renderer.

## Useful commands

Find trimmed content bounds:

```bash
magick input-logo.png -trim -format '%@ %X %Y' info:
```

Render SVG with ImageMagick:

```bash
magick logo.svg /tmp/logo.png
```

Compare raster and rendered SVG:

```bash
magick compare -metric RMSE reference.png /tmp/logo.png null:
```

Render with Quick Look:

```bash
qlmanage -t -s 1280 -o /tmp logo.svg >/tmp/ql_logo.txt 2>&1
```

Trim the Quick Look output for visual inspection:

```bash
magick /tmp/logo.svg.png -trim +repage /tmp/logo-trim.png
```

## Practical rules

- Keep an exact traced backup before cleaning.
- Recheck at `320`, `640`, and `960` when the SVG will be used in a UI.
- If the traced version scores better but looks worse, keep the score as a reference and judge the clean SVG visually.
