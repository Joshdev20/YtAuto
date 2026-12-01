# How it works

The pipeline has seven stages. Each one degrades gracefully instead of failing the run.

## 1. Planning

`ytauto/planner.py` turns input into a `Plan` of typed `Scene` objects.

- **Topic, long-form**: one call writes an outline (title plus 4-9 sections), then one call
  per section writes 2-4 scenes. This keeps each request small enough for free tiers and
  gives the video a real argument instead of a list of facts.
- **Topic, shorts**: a single call writes the whole 5-10 scene script.
- **Pasted script**: the text is split into narration beats at sentence boundaries and sent
  in batches of 4-5. The model chooses a visual per beat and is told not to touch the words.
  The pipeline re-applies the original text afterwards, so the script is never rewritten.

If every provider fails, `fallback_planner.py` takes over. With a topic it matches the
subject against `ytauto/demos.py`, a library of eight complete programs (decorators,
generators, dataclasses, asyncio, bounded queues, HTTP round trips, SQLite queries, caching).
Each match contributes a code scene and a terminal scene that runs the program for real, plus
a diagram of the flow. Topics that match nothing get a structural overview instead. With a
pasted script, the creator's narration is kept and the bullets are derived from it.

The model never writes terminal output, HTTP responses, benchmark numbers or quotes. The
prompt forbids it, and the schema has no field for it.

## 2. Scene validation

`normalise_plan` in `ytauto/scene.py` is the honesty gate:

- a terminal scene without an executable demo becomes a code or bullets scene
- an API scene without a real request becomes a diagram or bullets scene
- a diagram with fewer than two nodes becomes bullets
- stock is disabled when `use_stock_footage` is false
- narration longer than 110 words is trimmed
- a single-scene plan gets an outro

## 3. Demo execution

`ytauto/sandbox.py` writes the demo files to a throw-away directory and runs them.

- commands must start with `python3`, `python`, `node`, `bash` or `sh`
- `pip`, `npm`, `apt`, `curl`, `wget`, `git`, shell chaining and redirection are rejected
- the child process gets a minimal environment with no secrets or tokens
- CPU, address space, file descriptor and process limits are set with `setrlimit`
- a hard 25 second timeout kills the process group
- stdout and stderr are captured, ANSI codes stripped, and truncated

For API scenes the sandbox starts the demo server, waits for the port, performs the request,
records the status, latency and body, then kills the server. That captured response is what
the renderer draws.

If a demo fails, the scene degrades to a code view. Nothing is invented.

## 4. Stock footage

`ytauto/stock.py` asks Pixabay for footage only for scenes marked `stock`, which the planner
is told to use at most twice per video, for atmospheric moments. Clips are filtered by
resolution and size, downloaded once, probed with ffprobe, and credited.

If the key is missing, the query returns nothing, or the download fails, the scene becomes a
motion graphic. Stock is never used to pad duration.

## 5. Narration

`ytauto/tts.py` synthesises each scene's narration with Kokoro (ONNX, int8) and caches the
result by a content hash. Abbreviations are expanded for speech (`HTTP` becomes
`H T T P`, `e.g.` becomes `for example`). If Kokoro cannot load, it falls back to
`espeak-ng` so the run still completes.

Scene timing is derived from the real audio length:

```
scene_duration = narration_seconds + crossfade + tail
scene_start    = sum(previous durations) - crossfades
```

Narration is placed just after the incoming crossfade so no word is spoken under a blend.

## 6. Rendering

`ytauto/render/` draws every frame with Pillow.

- `frame.py` paints the background art, header kicker, scene counter, progress bar and lower
  third, and exposes the safe content box.
- `code.py` renders the editor and terminal windows with line numbers, a highlight row, a
  typed-in command and a real output reveal.
- `visuals.py` renders title, section, bullets, numbers, diagrams, API pairs and browser
  mockups.
- `scenes.py` dispatches on scene kind and exposes whether the scene animates.

Frames are streamed as raw RGB into ffmpeg at 12 fps, then retimed to 30 fps. Animated
scenes get motion from the animation itself; stills get a slow Ken Burns move via `zoompan`.

## 7. Assembly

- Each scene becomes its own H.264 clip.
- `concat_with_xfade` chains `xfade` transitions in batches of 12 to keep the filter graph
  small, then recursively fades the batch results. If that fails, it falls back to hard cuts.
- Music is generated from scratch in `audio.py`: a slow pad progression, a sparse arpeggio,
  a sub pulse and filtered noise, all seeded so renders are reproducible.
- `mix` ducks the music with `sidechaincompress` and normalises to -16 LUFS.
- The final mux copies the video stream and adds AAC audio, so there is no second generation
  loss.

## Why the visuals look like a developer tool

- background: near-black navy with a soft accent glow, a dot grid and a vignette
- typography: JetBrains Mono for code and terminals, Inter for headings and body
- colour: cyan accent, green success, amber warning, violet for data stores
- motion: typed commands, line-by-line output reveal, diagram packets, panel slides

The intent is clarity first. Effects never obscure the thing being explained.
