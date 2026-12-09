# Run YtAuto entirely from your iPhone

You need a GitHub account and this repository. Nothing else. No laptop, no terminal, no
software installs.

## One-time setup (5 minutes)

### 1. Get the GitHub app (or use Safari)

The GitHub mobile app is the easiest. You can also use `github.com` in Safari and request the
desktop site if a button is hard to reach.

### 2. Add your secrets

Only do this once. Open the repo, then:

**Settings -> Secrets and variables -> Actions -> New repository secret**

| Name | Value | Needed? |
| --- | --- | --- |
| `GEMINI_API_KEY` | free key from aistudio.google.com | Recommended. Writes full-length scripts (`gemini-3.1-flash-lite`) |
| `GROQ_API_KEY` | free key from console.groq.com | Optional second planner (`openai/gpt-oss-120b`) |
| `OPENROUTER_API_KEY` | free key from openrouter.ai/keys | Optional third planner (free models only) |
| `PIXABAY_API_KEY` | your free key from pixabay.com/api/docs | Optional, enables stock footage |

The run works with no secrets at all. GitHub Models was retired in July 2026, so the workflow
no longer uses it: it tries the free planners above, then a shared keyless endpoint, then the
built-in planner. The built-in planner writes real code and terminal scenes from eight
runnable demos, but its narration is short - a five-minute request can come back as a
one-minute video. Add `GEMINI_API_KEY` (free, no card) for 5-15 minute long-form scripts.

In the GitHub app: repo -> **Settings** (gear) -> **Secrets and variables** -> **Actions** ->
**New repository secret**. Type the name exactly, paste the key as the value, and tap **Add
secret**. Do this once per key; the values never appear again after saving, and the workflow
can read them but nothing in the repo can.

If a long-form run comes back much shorter than the duration you asked for, the run now shows
an orange warning that names the missing key. That warning means the planner fell back to the
built-in offline script writer.

### 3. Check the workflow is enabled

Open **Actions**. If GitHub asks you to enable workflows, tap **I understand my workflows, go
ahead and enable them**.

## Generate a video

### Option A: from a topic

1. Repo -> **Actions** -> **Generate video** -> **Run workflow**.
2. Fill the form:
   - **topic**: for example `How Docker containers actually work`
   - **category**: what kind of video this is. `explainer` for how something works,
     `tutorial` to build it, `review` for a hands-on test, `comparison` for A vs B,
     `news` for what shipped, `story` for a documentary, `research` for a paper,
     `security` for an incident breakdown, `career` for developer advice
   - **format**: `shorts` or `long`
   - **duration_seconds**: leave it empty. Shorts default to 45 seconds, long-form to
     480 seconds (eight minutes). Type a number only when you want something else.
   - **quality**: `1080p`
   - **voice**: `am_michael` is a clear American male voice
   - **speed**: `0.9` is a calm documentary pace. Use `1.0` for a faster read.
   - **music**, **stock**: leave on unless you want them off
3. Tap **Run workflow**. The page reloads and a new run appears with a yellow dot.
4. Wait. A short takes about 4-8 minutes. A long video takes 10-40 minutes depending on
   length and resolution.
5. When the dot turns green, open the run.
6. Scroll to the bottom. Under **Artifacts** tap `ytauto-shorts-123` (or `ytauto-long-123`).
7. iOS downloads a zip. Open it in Files, and the MP4 is inside.

### Option B: from a full script

1. In the repo, open `input/script.txt`.
2. Tap the pencil icon, paste your script, tap **Commit changes**.
3. **Actions -> Generate video -> Run workflow**.
4. Set **use_repo_script** to `true`.
5. Set the format and duration to match your script.
6. Run it.

Your words are kept word for word. The planner only decides what appears on screen for each
beat.

### Option C: paste a script into the form

The `script` field is a single-line box on GitHub, so long scripts are awkward. Pasting works
because the pipeline joins lines, but Option B is cleaner for anything longer than a few
sentences.

## Picking a category

The category decides the script shape, not just a label. It is the second most important
choice after the topic.

| Goal | Category | Format |
| --- | --- | --- |
| Explain a mechanism | `explainer` | long |
| Walk through a build | `tutorial` | long |
| Test a tool or device | `review` | long |
| Compare two tools | `comparison` | long |
| Report something that shipped | `news` | shorts or long |
| Tell a company's story | `story` | long |
| Explain a paper | `research` | long |
| Break down an incident | `security` | long |
| Career or team advice | `career` | shorts or long |

Each category also caps stock footage, from zero for `tutorial` up to five for `story`, so a
build tutorial or a code breakdown never fills time with unrelated clips. A clip is only
downloaded when its own Pixabay tags share a word with the search, so narration about
licensing cannot end up under a clip of a diver. If nothing relevant exists, the scene
becomes a diagram or bullets and the run notes it.

Each category also has its own look, and you do not choose it separately:

| Category | Look |
| --- | --- |
| `explainer` | cyan over a dot grid with a light sweep |
| `tutorial` | green over scrolling code glyphs with a live caret |
| `review` | amber instrument ticks with a moving needle |
| `comparison` | pink wedges that breathe |
| `news` | blue with a scrolling wire ticker |
| `story` | amber-orange aurora blooms |
| `research` | sky blue drafting paper with construction circles |
| `security` | red scan bar over binary rain |
| `career` | violet floating cards |

The cuts between scenes change too: `story` dissolves, `security` wipes, `tutorial` slides.

## Picking a duration

| Goal | Format | Seconds |
| --- | --- | --- |
| Short, one idea | shorts | 30-59 |
| Short, quick walkthrough | shorts | 45 |
| Standard explainer | long | 300-480 |
| Deep dive | long | 600-900 |

The pipeline does not pad a video to hit the target, but it does trim narration when the
script runs long, so the finished video lands within roughly 15% of the number you typed.
Shorts stop at 59 seconds; long-form above about ten minutes gets close to the job time
limit, so prefer 720p for the longest ones.

## Where the files are

Each run produces a folder with:

- `your-title-shorts.mp4` - the finished video
- `your-title-shorts-plan.json` - the full scene plan and narration
- `your-title-shorts-summary.txt` - duration, size, scene mix, engine used
- `your-title-shorts-credits.txt` - stock footage credits and licences
- `your-title-shorts-preview.jpg` - one frame, useful to check the look before you publish

## Reading the run summary

At the bottom of the run page GitHub shows a **Summary** section written by the render. It
lists the title, duration, size, scene kinds, voice and any notes, such as
`scene 4: terminal demo failed`.

If you see a note like that, the video is still complete. That scene fell back to a code view
instead of showing output that was never produced.

## Common questions

**Can I run two videos at once?**
Yes, but the second run queues behind the first for the same branch. Two long renders at the
same time are slow anyway.

**Can I edit the video after?**
Yes. The MP4 is a normal H.264 file. Import it into CapCut, InShot or your editor of choice
on the phone.

**Can I get a different voice?**
Pick another voice in the form. `af_heart` and `bf_emma` are female voices. `am_onyx` is
deeper.

**Can I change the look?**
Yes, see [customising.md](customising.md). Colours, fonts, scene mix and prompt rules live in
the repo and can be edited from the GitHub app.

**What if the run fails?**
Open the failed step and read the last 20 lines. Most failures are a missing secret name or a
provider rate limit. See [troubleshooting.md](troubleshooting.md).

**Does anything cost money?**
No. The repo is public, so standard GitHub-hosted runners are free. The models, the voice and
the music are free. The workflow never turns on billing.
