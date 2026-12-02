# Troubleshooting

## The run fails in "Generate video"

Open the step log and read the last 20 lines. The most common causes:

| Message | Cause | Fix |
| --- | --- | --- |
| `LLM ... returned text/plain: 'OK'` | A retired or proxy endpoint answered instead of the model | Confirm the base URL in `ytauto/llm.py`. Add `GEMINI_API_KEY` or `GROQ_API_KEY` (free) for LLM plans. |
| Long video comes back under a minute | No LLM key, so the offline planner wrote a short script | Add `GEMINI_API_KEY`, and leave `duration_seconds` blank so the format default applies. |
| `no LLM provider configured` | No key at all | The offline planner still renders a real video from the demo library. |
| `LLM ... HTTP 429` | Free-tier rate limit | Wait, or add a second provider secret. The client already retries and rotates. |
| `missing required tools: ffmpeg` | The install step was skipped | Re-run the workflow. |
| `Pixabay search failed: HTTP 400` | Invalid or missing key | Remove the key, or fix it. Stock scenes become motion graphics. |
| `Kokoro unavailable, falling back to espeak-ng` | Model download failed | The video still renders with a robotic voice. Re-run to retry the download. |
| `input/script.txt is missing or empty` | `use_repo_script` was on without a script | Paste the script or turn the flag off. |
| `provide a topic or a script` | Both inputs empty | Fill the topic field. |

## The run is cancelled after a long time

The job has `timeout-minutes: 350`. A 15 minute 1080p video can approach that on a standard
runner. Options:

- use `quality: 720p`
- shorten `duration_seconds`
- split the topic into two videos

## The artifact is missing

Artifacts are only uploaded when the render succeeds. Check the run conclusion first. Also
check `retention_days`: after that period GitHub deletes the artifact.

## The video is shorter than the target duration

The pipeline never pads. Duration comes from the generated narration. Raise
`duration_seconds` and the planner writes more scenes. For a pasted script, the length is
whatever your words produce.

## A scene fell back to code or bullets

Read the run summary notes. A note like `scene 4: terminal demo failed` means the generated
demo did not run, so the renderer showed the code instead of inventing output. That is
working as intended.

To get more real demos, make the topic more concrete, for example
`Build a Python HTTP server with the standard library` instead of `Python networking`.

## Stock footage is not used

- `PIXABAY_API_KEY` must be set
- the `stock` input must be `true`
- Pixabay must return a clip with enough resolution and length
- the planner only requests stock for at most two scenes

When any of these fail, the scene becomes a motion graphic. That is normal.

## Text is cut off in code scenes

Long lines are wrapped or the font shrinks until the snippet fits. Very long snippets are
truncated with `…`. Ask for shorter snippets in the prompt, or split the scene.

## The audio is quiet or the music is too loud

Loudness is normalised to -16 LUFS with a -1.5 dB true peak. Music is ducked to roughly
-15 dB under speech. To change the level, edit `music_level` in `ytauto/audio.py`, or turn
music off with the `music` input.

## Rendering is slow

Frame rendering is CPU bound. Roughly:

| Output | Typical render time |
| --- | --- |
| 45s Short, 1080p | 3-6 min |
| 8 min long, 1080p | 15-30 min |
| 8 min long, 720p | 8-15 min |

The first run also downloads the Kokoro model (about 140 MB). Later runs restore it from the
Actions cache.

## A secret leaks into a log

Secrets are never printed. The LLM client logs only the provider name and model. If you
suspect a leak, rotate the key in the provider dashboard and update the repository secret.

## Reproducing a failure locally

```bash
python -m ytauto --topic "your topic" --format shorts --seconds 30 --quality 720p --json
```

Set `LOG_LEVEL=DEBUG` for more detail. The work directory `.ytauto-work` keeps intermediate
audio and scene clips, so you can inspect the exact file that failed.
