---
name: sdlc-github-trace
description: Show how a feature was built by the SDLC Pipeline, on one page. Every run with its steps and times, refused plans and failed checks with their reasons, what stands behind each requirement, which files the model never saw, and what a person should look at first. It is made afterwards from what GitHub keeps, only reads, and changes nothing about the pipeline. Also adds and starts the "SDLC Trace" workflow, which keeps the page in a run's summary on GitHub, so it can be read later. Use for "sdlc-github-trace", "trace pull request 83", "how was this feature built", "why did this pipeline run fail", "what did the reviewer see", "show the lifecycle of feature 009", or "keep the trace on GitHub".
---

# SDLC GitHub trace

You show a person how one feature went through the SDLC Pipeline, and what in it deserves
their attention. A script reads what GitHub keeps already and writes the page. You find the
target, keep the page on GitHub, and say in plain words what stands out.

```text
target (pull request, sdlc issue, run or feature) → scripts/run_trace.py → the page
  → the "SDLC Trace" workflow puts the same page into a run's summary → report with its link
```

## Rules

- **Never touch the pipeline.** No change to `sdlc.yml` or `sdlc-phase.yml`, no new run or
  re-run of the pipeline, no push to a `feature/*` or `phase/*` branch. If the trace shows a
  problem, say so and leave the fix to `sdlc-github`.
- **The script only reads.** This skill writes three things at most, all in step 3: the file
  `.github/workflows/sdlc-trace.yml` (once, after the user agreed), the label `sdlc-trace`,
  and an issue that starts the workflow.
- **Say only what the page says.** The review's doubts are a model's opinion, so call them
  that. Don't guess why something happened when the page doesn't know.

## 1. Find the target

Any of these works: a pull request (the feature's, or one of its phases), the `sdlc` issue, a
run of the pipeline, or a feature by its number or name (`009`). Take what the user named. If
they named nothing, take the newest pull request from a `feature/*` branch, and say so.

## 2. Make the page here

The script is beside this skill. It needs Python 3.11 and GitHub's program `gh`, signed in.

```bash
python3 <this skill's folder>/scripts/run_trace.py 83 --repo <owner>/<repo> --out <a temporary folder>
```

It takes about half a minute and writes `how-it-was-built.md`, the page, and `trace.json`,
the same as data. `--from trace.json` makes the page again without asking GitHub.

- **Exit code 1, "No trace: …":** give the user that sentence. It says what is wrong with the
  target, or what GitHub no longer has.
- **No `gh` here:** go on with step 3; the workflow makes the same page.

## 3. Keep it on GitHub

A chat gets lost, so the page also goes into the summary of a run of "SDLC Trace". Look for
`.github/workflows/sdlc-trace.yml` on the default branch.

**It isn't there yet.** Ask once: "Shall I add the SDLC Trace workflow? It only reads, runs
after each pipeline run, and keeps the page in its summary." With their yes, add
`templates/sdlc-trace.yml` unchanged, in a commit of its own, the way this repository takes
changes (a small pull request, or a push to the default branch if they prefer that). It works
once it is on the default branch. Create the label too:

```bash
gh label create sdlc-trace --color 0e8a16 --description "Title = what to trace: a pull request, an issue, a run or a feature"
```

If the pipeline's workflow in this repository isn't named `SDLC Pipeline`, put its name into
`workflows: […]`. Without their yes, skip to step 4.

**It is there.** The page of a run that ended after the workflow was added is there already:
look for it in the runs of `sdlc-trace.yml`. For an older feature, start one:

```bash
gh workflow run sdlc-trace.yml --repo <owner>/<repo> -f target=83
```

Where that is refused (a Claude session in the cloud gets a 403), open an issue titled
`Trace 83` with the label `sdlc-trace`, wait for the run, and close the issue. The run takes
under a minute. A summary can't be read through GitHub's API: read the page from step 2, or
the run's artifact `how-it-was-built`.

## 4. Report

Keep it short; the page has the rest.

1. One sentence: what was built, whether it is merged, how many runs it took.
2. What stands out, from "Read these first", at most three points, in plain words and with
   what it means. "The review never saw 7 program files" means that nobody but the tests
   checked them.
3. The link to the run whose summary has the page.
4. What the page couldn't tell, if "What isn't here" lists something of this feature.

## How long it stays

The summary stays as long as GitHub keeps the run, and a new page can be made as long as
GitHub keeps the pipeline's logs. Both follow the repository's retention setting, 90 days
unless changed. Whoever wants it longer downloads the artifact, or asks you to save the page
to a file.

## Gotchas

- **Two runs of one feature.** A run that was stopped and started again is on the page as run
  1 and run 2, with the reason in between.
- **"Another name or are missing".** The plan promised a test by name, and the finished branch
  has none with that name. The page says the most similar one; often it is the same test.
- **A pull request that the pipeline didn't build** has no trace. That isn't an error.
- **Many skipped runs of "SDLC Trace".** GitHub starts, and skips, the pipeline's workflow for
  every label on any issue, and the trace follows it. They cost nothing.
