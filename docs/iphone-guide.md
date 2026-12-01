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
| `GROQ_API_KEY` | free key from console.groq.com | Recommended. Full-length scripts, better pacing |
| `PIXABAY_API_KEY` | your free key from pixabay.com/api/docs | Optional, enables stock footage |
| `GEMINI_API_KEY` | free key from aistudio.google.com | Optional second planner |

The run works with no secrets at all. The workflow tries GitHub Models with its own token
first; when your account has no Models access that answers with a plain `OK` and the run
moves on to the built-in planner, which writes real code and terminal scenes from eight
runnable demos. Add `GROQ_API_KEY` when you want the planner to write full 5-15 minute
scripts instead of a shorter structural one.

In the GitHub app: repo -> **Settings** (gear) -> **Secrets and variables** -> **Actions** ->
**New repository secret**.

### 3. Check the workflow is enabled

Open **Actions**. If GitHub asks you to enable workflows, tap **I understand my workflows, go
ahead and enable them**.

## Generate a video

### Option A: from a topic

1. Repo -> **Actions** -> **Generate video** -> **Run workflow**.
2. Fill the form:
   - **topic**: for example `How Docker containers actually work`
   - **format**: `shorts` or `long`
   - **duration_seconds**: `45` for a short, `480` for eight minutes
   - **quality**: `1080p`
   - **voice**: `am_michael` is a clear American male voice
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

## Picking a duration

| Goal | Format | Seconds |
| --- | --- | --- |
| Short, one idea | shorts | 30-59 |
| Short, quick walkthrough | shorts | 45 |
| Standard explainer | long | 300-480 |
| Deep dive | long | 600-900 |

The pipeline does not pad a video to hit the target. If the generated script is shorter than
the target, the video is shorter. Raise the target and the planner writes more scenes.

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
