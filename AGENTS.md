# YtAuto agent notes

Automated technical explainer video generator. Python + Pillow renderer + ffmpeg, driven by
GitHub Actions.

## Commands

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q                                  # unit + render tests (~30s)
python -m ytauto --topic "..." --format shorts --seconds 30 --quality 720p --skip-llm
```

Local renders need `ffmpeg` and (optionally) `espeak-ng`. Kokoro models download to
`KOKORO_MODEL_DIR` (default `.ytauto-work/models`). Set `FONT_DIR=assets/fonts` to use the
bundled fonts offline.

## Conventions

- Every scene kind must degrade to something honest when its asset fails. Never render
  invented terminal output or HTTP responses; those come from `sandbox.py` execution.
- Scene JSON schema lives in `ytauto/planner.py` (`_scene_spec_text`) and is validated by
  `normalise_plan` in `ytauto/scene.py`.
- Renderers take `(frame, t, clock, canvas)` and return a new canvas. `t` is 0..1.
- All sizes go through `theme.px()` so 720p and 1080p stay consistent.
- ffmpeg calls must pass `-nostdin` (background jobs otherwise stop on SIGTTIN).
- Inputs arrive through environment variables only; never interpolate them into shell.

## Gotchas

- `Pipeline.run` sets `spec.output_dir = paths.out`; construct `RuntimePaths` first.
- Crossfade offsets: `offset_k = sum(d[0..k]) - (k+1) * overlap`.
- Animated scenes stream raw RGB into ffmpeg; stills use `zoompan`.
- Tests that render need `assets/fonts` present.
