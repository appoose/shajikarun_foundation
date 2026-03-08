# Report Fields

- `reference`: Raster input path.
- `candidate`: SVG input path.
- `trim`: Whether both images were trimmed before compare.
- `results[]`: One item per renderer and size.
- `results[].renderer`: `magick` or `qlmanage`.
- `results[].size`: Requested render size.
- `results[].rmse`: Raw ImageMagick RMSE text.
- `results[].artifacts`: Paths to rendered and compared images when available.
