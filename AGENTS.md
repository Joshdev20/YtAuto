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

## Offline planner

`ytauto/demos.py` holds eight complete stdlib programs. `find_demos(topic)` matches keywords
and `fallback_planner._demo_plan` turns each match into a code scene plus a terminal scene
whose output is captured by the sandbox. Add a demo when you want the zero-key path to cover
a new subject; run `pytest tests/test_runtime.py -k bundled_demo` after adding one.

## Visual system

- `ytauto/render/motion.py` holds every entrance/exit curve (`ease`, `pop_line`,
  `word_reveal`, `camera`). Scene renderers animate in on `t < 0.35`; keep entrances short
  so the frame is never empty for long.
- `ytauto/render/visuals.py` has `_type_scale(theme)` (1.45x on 16:9, 1.0 on 9:16). Pass the
  resulting `ts(size)` callable to any new block that needs 16:9-sized type.
- Code and terminal layout is cached per scene in `ytauto/render/code.py` (`_cached`). Layout
  costs glyph metrics per character, so never recompute it per frame.
- Vertical diagrams stack (`tb`) once a row would hold more than two nodes.

## Gotchas

- `Pipeline.run` sets `spec.output_dir = paths.out`; construct `RuntimePaths` first.
- Crossfade offsets: `offset_k = sum(d[0..k]) - (k+1) * overlap`.
- Animated scenes stream raw RGB into ffmpeg; stills use `zoompan`.
- Tests that render need `assets/fonts` present.
