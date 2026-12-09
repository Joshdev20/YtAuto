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
- `ytauto/categories.py` is the single source of truth for video categories. A category
  supplies the narrator persona, the planning brief, the visual mix, the honesty rule and
  `max_stock`. Prompts are assembled from it in `ytauto/planner.py`; the stock cap is
  enforced again in `normalise_plan`. Adding a category means a `CATEGORIES` entry plus a
  new option in the workflow `category` input.

## Offline planner

`ytauto/demos.py` holds eight complete stdlib programs. `find_demos(topic)` matches keywords
and `fallback_planner._demo_plan` turns each match into a code scene plus a terminal scene
whose output is captured by the sandbox. Add a demo when you want the zero-key path to cover
a new subject; run `pytest tests/test_runtime.py -k bundled_demo` after adding one.

## Duration

`fit_duration` in `ytauto/planner.py` trims narration to a word budget
(`target_seconds * 2.55 * speed`) before audio is generated, because the planner routinely
overshoots its own word budget. It trims on sentence boundaries so every beat survives, and
only drops scenes when the per-scene word floor cannot fit.

## Visual identity

`ytauto/render/style.py` maps each category to a `VisualStyle`: accent pair, backdrop
painter, entrance physics (spring, rise, stagger, camera zoom), chrome variant and the
xfade transitions used between scenes. `ytauto/render/backdrops.py` paints the animated
layer per frame; anything expensive there must be cached (see the glyph strips and rain
tile), because frame cost is the render budget. Renderers read `theme.style` and
`theme.palette` rather than hard-coding colours or easing.

`Category.scene_kinds` lists the scene kinds a category may use, and `normalise_plan`
rewrites any other kind before render, so a non-code category cannot fall back to code or
terminal scenes.

Stock footage is vetted before download: `stock.is_relevant` needs a tag that shares a word
with the query *and* reads as technology. Pixabay returns unrelated clips (a diver for
"data center servers") and one stray tag is enough to fool a plain word match.

`story` and `comparison` join `review`, `research` and `news` in `strict_numbers`: a scene
whose demo does not print the figure becomes bullets, and the narration is rewritten to
describe the idea rather than the failed run.

## Visual system

- `ytauto/render/motion.py` holds every entrance/exit curve (`ease`, `pop_line`,
  `word_reveal`, `camera`). Scene renderers animate in on `t < 0.35`; keep entrances short
  so the frame is never empty for long.
- `ytauto/render/visuals.py` has `_type_scale(theme)` (1.45x on 16:9, 1.0 on 9:16). Pass the
  resulting `ts(size)` callable to any new block that needs 16:9-sized type.
- Code and terminal layout is cached per scene in `ytauto/render/code.py` (`_cached`). Layout
  costs glyph metrics per character, so never recompute it per frame.
- Vertical diagrams stack (`tb`) once a row would hold more than two nodes.
- `Theme.px` floors a value at `10 * scale`, not a flat 10, so 720p keeps its proportions.
  Never position text with a hand-tuned `px()` offset; use `draw.text_mid` (left aligned,
  vertically centred on a baseline) or `draw.text_center`, both of which measure the font.

## Gotchas

- `Pipeline.run` sets `spec.output_dir = paths.out`; construct `RuntimePaths` first.
- `Planner` output is untrusted: `scenes_from` drops non-object and invalid entries, and a
  plan with fewer than two usable scenes falls back to the offline planner. A zero-scene
  plan used to reach ffmpeg and die on a filtergraph with no inputs.
- Crossfade offsets: `offset_k = sum(d[0..k]) - (k+1) * overlap`.
- Animated scenes stream raw RGB into ffmpeg; stills use `zoompan`.
- Tests that render need `assets/fonts` present.

## Timing and fitting

- `SceneRenderer.draw` maps scene progress through `ENTRANCE_SECONDS` before handing it to
  a renderer, so entrance animations run at a fixed wall-clock rate (~1s for stills, 3s for
  code) no matter how long the narration makes the scene. `clock` stays in real seconds.
- Anything drawn inside a box must fit it: use `draw.fit_text(draw, text, font, max_width)`
  for single lines, `theme.wrap` plus a shrink loop for blocks, and clip to the panel with a
  rounded-rect alpha mask (see `_draw_node` in `visuals.py`).
