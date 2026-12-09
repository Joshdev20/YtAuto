# YtAuto

Free, cloud-based video generator for a technology, programming and AI YouTube channel.

Give it a topic or paste a script. It plans the narration, renders the visuals, speaks the
script with Kokoro text-to-speech, mixes original background music, and gives you a finished
MP4 you download from GitHub Actions. No paid APIs, no paid hosting, no software to install
on your phone.

You handle thumbnails, captions, titles, descriptions, hashtags and uploading. This repo does
video only, on purpose.

## What it makes

Vertical 1080x1920 Shorts and horizontal 1920x1080 long-form videos in a dark developer
theme, built from real technical visuals:

- code editor scenes with syntax highlighting and a typed-in animation
- terminal scenes that run a real demo program and show its real output
- architecture diagrams with animated flow and packets
- API request and response scenes captured from a real loopback server
- browser mockups of developer tools
- key-point, number and recap scenes

Narration describes exactly what is on screen, and every technical visual comes from the
scene plan, not from random stock footage.

Nine video categories change the script, the beats and the visual mix, so the channel is not
only code explainers.

## Video categories

Pick one in the workflow form (`category`). It changes who the narrator is, what the video
promises, which scenes carry it and how much stock footage is allowed.

| Category | What the video is | Visuals it leans on | Stock limit |
| --- | --- | --- | --- |
| `explainer` | How a technology works: mental model, mechanism, example, trade-offs | code, terminal, diagram, api, browser | 2 |
| `tutorial` | Build something step by step, runnable by the viewer | code and terminal dominate, browser for the result | 0 |
| `review` | Hands-on test of a tool, device or service, with measured results | stat, browser, terminal, bullets | 2 |
| `comparison` | A vs B on stated criteria, ending in a decision rule | stat, diagram, bullets, terminal | 1 |
| `news` | What shipped, what changed technically, who is affected | bullets, stat, diagram, browser | 3 |
| `story` | Documentary story of a product, company or decision | stock, stat, diagram, bullets | 5 |
| `research` | A paper or technique: method, result, limitation | diagram, stat, code, terminal | 1 |
| `security` | Vulnerability or incident: attack path, fix, lesson | code, diagram, terminal, bullets | 1 |
| `career` | Advice for developers: skills, hiring, growth | bullets, stat, browser, diagram | 2 |

The category also chooses the look: its own accent pair, an animated backdrop, entrance
physics and its own set of scene transitions. A `story` opens on slow amber aurora blooms
with dissolve cuts; a `security` brief opens on a red scan bar with wipe cuts; a `tutorial`
runs green over scrolling code glyphs with slide cuts. The category also caps stock scenes
in code, so a `tutorial` never pads a step with unrelated footage. Five categories keep the strictest honesty rules: `review`, `research`, `news`, `story`
and `comparison` drop any figure that a demo did not print, and `news` also refuses dates,
versions and quotes that were not in the brief.

Stock clips are checked against their own Pixabay tags before download: a clip has to share
a word with the query, so narration about licensing can never sit under unrelated footage.
When nothing relevant is found, the scene becomes a diagram or bullets and the run notes it.

## Look and motion

Every frame is drawn, not assembled from templates: word-by-word spring reveals with
numbers and acronyms picked out in the accent colour, cards that settle on a damped spring,
light sweeps across panels, pulse rings when a node or badge lands, clip reveals on
subtitles, dashed arrows that draw themselves and packets that travel them.

| Style | Accent | Backdrop | Cuts |
| --- | --- | --- | --- |
| `explainer` | cyan | dot grid with a light sweep | fade, smooth slide |
| `tutorial` | green | scrolling code glyphs, live caret | slide, smooth up |
| `review` | amber | instrument ticks and a needle | smooth slide, circle open |
| `comparison` | pink | two wedges that breathe | slide left/right |
| `news` | blue | scrolling wire ticker | smooth slide, wipe |
| `story` | amber-orange | drifting aurora blooms | dissolve |
| `research` | sky blue | drafting paper with construction circles | fade, smooth |
| `security` | red | scan bar over binary rain | wipe, smooth slide |
| `career` | violet | floating cards | smooth up, circle open |

Scenes declare the kinds a category uses, and anything else is rewritten before render, so a
`story` never falls back to a code editor and a `news` brief never shows a terminal it did
not run.

## What it does not do

- No YouTube upload, thumbnails, captions, SEO, hashtags or publishing.
- No paid APIs, paid models or paid rendering.
- No fabricated terminal output or HTTP responses. Demos are executed and captured.
- No pretending stock footage is AI-generated.

## How it works

```
topic or script
      |
      v
  planner (free LLM, JSON)  ->  scenes: code / terminal / diagram / api / browser / bullets
      |                                    |
      |                                    +--> demo projects executed in a sandbox
      |                                    +--> Pixabay clips only when truly useful
      v
  Kokoro TTS  ->  per-scene WAV  ->  timeline
      |
      v
  renderer (Pillow)  ->  raw frames  ->  ffmpeg scene clips  ->  crossfade master
      |
      v
  procedural music + ducking + loudness normalisation  ->  MP4  ->  Actions artifact
```

See [docs/how-it-works.md](docs/how-it-works.md) for the stage-by-stage detail.

## Run it from your phone

The full walk-through is in [docs/iphone-guide.md](docs/iphone-guide.md). The short version:

1. Open the repo in the GitHub app or mobile browser.
2. Tap **Actions**, choose **Generate video**, tap **Run workflow**.
3. Fill the form: topic (or script), format, duration, voice.
4. Wait for the green tick.
5. Open the run, scroll to **Artifacts**, tap the `ytauto-...` zip to download the MP4.

For a long script, edit `input/script.txt` in the GitHub app and tick **use_repo_script**
when you run the workflow.

## Inputs

| Input | Values | Notes |
| --- | --- | --- |
| `topic` | text | Used when no script is given. A detailed script is generated from it. |
| `script` | text | Optional. Your words are kept exactly; the planner only picks visuals. |
| `use_repo_script` | true/false | Read `input/script.txt` instead of the `script` field. |
| `category` | see the table above | `explainer` by default. Sets the narrator, the beats and the stock cap. |
| `format` | `shorts`, `long` | 9:16 vertical or 16:9 horizontal. |
| `duration_seconds` | number | Target length. Empty uses the format default (45s shorts, 480s long). Shorts cap at 59s, long-form at 1200s. |
| `quality` | `1080p`, `720p` | 720p is faster and smaller. |
| `voice` | voice id | Kokoro voice, e.g. `am_michael`, `af_heart`. |
| `speed` | 0.80-1.10 | Narration pace. `0.9` is a calm documentary read, `1.0` is neutral. |
| `music` | true/false | Original procedural music, ducked under narration. |
| `stock` | true/false | Pixabay footage for atmospheric scenes only. |
| `retention_days` | 1-90 | How long the artifact stays downloadable. |

## Secrets

Add these under **Settings -> Secrets and variables -> Actions**. All of them are free:

| Secret | Recommended | Why |
| --- | --- | --- |
| `GEMINI_API_KEY` | yes | Free planner with a generous daily limit. Key from aistudio.google.com. Model `gemini-3.1-flash-lite`. |
| `GROQ_API_KEY` | optional | Second free planner. Key from console.groq.com. Model `openai/gpt-oss-120b`. |
| `OPENROUTER_API_KEY` | optional | Any free `:free` model. Default `nvidia/nemotron-3-ultra-550b-a55b:free`. |
| `CEREBRAS_API_KEY` | optional | Another free planner. |
| `PIXABAY_API_KEY` | optional | Stock footage. Without it, stock scenes become motion graphics. |
| `OPENAI_API_KEY` + `OPENAI_BASE_URL` + `OPENAI_MODEL` | optional | Any OpenAI-compatible free endpoint. |

GitHub Models (`models.github.ai`) was retired on 30 July 2026, so the workflow no longer
calls it. If no key is present it falls back to a shared keyless endpoint, and then to the
offline planner.

Without any key the run still works. The offline planner builds the video from a library of
eight real, runnable demos (decorators, generators, dataclasses, asyncio, queues, HTTP,
SQLite, caching). Those runs contain genuine code and terminal scenes with captured output,
but the narration is much shorter than an LLM plan, so a 300-second request can come back as
a one-minute video. Add `GEMINI_API_KEY` (free) when you want full 5-15 minute long-form
scripts.

## Cost

- Public repo: standard GitHub-hosted Actions minutes are free.
- Free LLM tiers (Gemini, Groq, OpenRouter, Cerebras): no billing.
- Kokoro TTS: runs locally on the runner, free, Apache-2.0 weights.
- Pixabay: free API, free licence for commercial use.
- Music: generated by the code in this repo, so it is original.

Nothing here activates billing, paid plans or paid APIs. The workflow only uses the
`GITHUB_TOKEN` it is given.

## Honesty and licensing rules in the code

- Terminal scenes must carry an executable demo. The sandbox runs it and captures stdout.
- API scenes must carry a real loopback server and request. The response is captured live.
- If a demo fails, the scene degrades to a code view instead of showing invented output, and
  the narration is rewritten to describe that code instead of the output that never appeared.
- A measurement scene has to prove its numbers. When the scene carries a demo, only the
  figures that demo printed survive; in `review`, `research` and `news`, a stat scene without
  an executable demo is dropped and its numeric sentences are removed.
- If Pixabay is missing or returns nothing useful, the scene becomes a motion graphic.
- Credits for any stock clip are written to `*-credits.txt` in the artifact.

## Limits

- Finished length lands within about 15% of the requested duration. `fit_duration` trims
  narration to a word budget before any audio is generated, so a 45s short renders in
  roughly 45-55s instead of double.
- A full 1080p long-form render is CPU-bound. Expect roughly 3-8 minutes of render time
  per minute of finished video on a standard runner, so 10-15 minute videos fit in one job
  but leave little headroom. Use 720p for the fastest turnaround.
- `timeout-minutes` is 350. Very long videos, or a cold Kokoro model download, may need a
  second run.
- YouTube Shorts longer than 59s are rejected by the config.
- The LLM free tiers are rate limited. A retry usually lands on a different provider.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
# ffmpeg and espeak-ng are required
python -m ytauto --topic "How Docker containers work" --format shorts --seconds 45
```

Useful flags: `--script-file`, `--skip-llm`, `--no-music`, `--no-stock`, `--quality 720p`,
`--out out`, `--json`.

Tests: `python -m pytest -q`

## Repo layout

```
ytauto/
  cli.py            command line entry point
  config.py         input parsing and formats
  planner.py        LLM -> scene plan (topic or script)
  fallback_planner.py  offline plan when no LLM is available
  demos.py          eight runnable programs used by the offline planner
  scene.py          typed scene models and validation
  sandbox.py        runs demo projects, captures output
  tts.py            Kokoro text-to-speech with espeek fallback
  audio.py          procedural music, ducking, loudness
  stock.py          Pixabay search and download
  video.py          ffmpeg scene encoding, crossfades, mux
  pipeline.py       end-to-end orchestration
  theme.py          dark theme, fonts, background art
  highlight.py      syntax highlighting
  render/           frame, code, terminal, diagram, API, browser renderers
  render/style.py   per-category accents, backdrop, motion and transitions
  render/backdrops.py  the nine animated backdrop painters
  render/motion.py  springs, kinetic type, reveals, sweeps, draw-on arrows
assets/fonts/       bundled fonts (JetBrains Mono, Inter)
input/script.txt    long-script input for phone use
tests/              unit and render tests
docs/               phone guide, how it works, troubleshooting, customisation
```

## Docs

- [Phone guide](docs/iphone-guide.md)
- [How it works](docs/how-it-works.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Customising](docs/customising.md)

## Licence

Code: MIT. Fonts: SIL Open Font Licence. Kokoro weights: Apache-2.0. Pixabay clips: Pixabay
licence. Music: generated by this repo.
