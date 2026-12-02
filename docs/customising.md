# Customising

Everything below can be edited from the GitHub app. Commit, then run the workflow.

## Change the colours

`ytauto/theme.py` has the palette:

```python
class Palette:
    bg0: str = "#05080C"      # page background
    bg1: str = "#0B1119"
    panel: str = "#0C131C"    # code window
    text: str = "#E8EFF6"
    muted: str = "#8A9AAC"
    accent: str = "#22D3EE"   # cyan accent
    accent2: str = ...        # green, success
    accent3: str = ...        # secondary accent
```

Change a hex value and every scene follows.

## Change the fonts

Drop a `.ttf` into `assets/fonts/` using the role name:

- `mono.ttf`, `mono-medium.ttf`, `mono-bold.ttf` - code and terminals
- `sans.ttf`, `sans-semibold.ttf`, `sans-bold.ttf` - headings and body

Variable fonts work; the theme selects the `Regular`, `SemiBold` and `Bold` named instances.

## Change a category's behaviour

`ytauto/categories.py` holds one entry per category: the narrator persona, the brief given to
the planner, the visual mix, the honesty rule and the stock cap. Edit the text and the next
run follows it. To add a category:

1. Add an entry to `CATEGORIES` with a unique `key`.
2. Add the key to the `category` options in `.github/workflows/generate.yml`.
3. Run the tests: `python -m pytest tests/test_categories.py`.

## Change the voice

Pick a voice in the workflow form, or set `VIDEO_VOICE` for local runs. Current options:
`am_michael`, `am_adam`, `am_onyx`, `am_fenrir`, `af_heart`, `af_bella`, `af_sarah`,
`af_nicole`, `bm_george`, `bm_fable`, `bf_emma`, `bf_isabella`.

Speaking rate is `SPEECH_SPEED` (default `1.05`). Higher is faster and slightly less clear.

## Change the music

`ytauto/audio.py` synthesises the bed from a four-chord loop. To change the mood:

- edit `CHORDS` for a different progression
- change `beat` in `generate_music` for a slower or faster pulse
- change `music_level` in `mix` for a louder or quieter bed
- pass `seed` to get a different arpeggio pattern

Because the music is generated, there is nothing to license.

## Change the scene mix

`ytauto/planner.py` holds the prompts. Two levers matter most:

- `_section_prompt` and `SHORT_PROMPT` contain the requirement
  "At least one scene must be code, terminal, diagram, api or browser". Raise the count for
  more technical visuals, or add kinds you want to favour.
- `_scene_spec_text` documents each scene kind. Add a new kind here, then add a renderer in
  `ytauto/render/` and dispatch it in `render/scenes.py`.

To force more real demos, make the prompt stricter, for example:
"Every section must contain one terminal scene with a runnable python3 demo that produces
observable output."

## Change the look of a scene kind

Each renderer is self-contained:

| File | Scenes |
| --- | --- |
| `render/visuals.py` | title, section, bullets, numbers, diagram, API, browser, stock overlay |
| `render/code.py` | code editor, terminal |
| `render/frame.py` | background, header, progress bar, lower third |

Common knobs: `theme.px()` scales every size to the output resolution, `window_box` controls
how much of the frame a panel uses, and `ease()` controls animation timing.

## Change the video settings

`ytauto/config.py`:

- `DEFAULT_SECONDS` and `MAX_SECONDS` per format
- `RESOLUTIONS` per format and quality
- `VOICES`
- `crf` (quality versus size, 16-30)

## Add another LLM provider

`ytauto/llm.py` builds providers from environment variables. To add one, append a
`Provider(...)` in `available_providers()` with a base URL that speaks the OpenAI
chat-completions API, then add the secret to the workflow.

## Use stock footage more

1. Set `PIXABAY_API_KEY`.
2. Relax the planner rule "max 2 per video" in `_scene_spec_text`.
3. Optionally lower `min_width` in `stock.py`.

Keep the rule that stock must be relevant. The renderer drops stock scenes that fail, so an
unrelated clip can never fill a gap.
