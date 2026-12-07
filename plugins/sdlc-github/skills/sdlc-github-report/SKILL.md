---
name: sdlc-github-report
description: Measure, on the fly, how the code the SDLC Pipeline built in one or more GitHub repositories has held up, and write an honest report with statistics. Reads each feature's verification, phase checks, Ollama review and build log, and compares pipeline-built commits with the rest of each repository's history (how often a change outside the pipeline later edited them, how many of their lines changed again, how much of what they added is tests), with confidence intervals and permutation tests, pooled across repositories. Read-only. Use for "sdlc-github-report", "how good is the code the pipeline built", "report on sdlc-github in <repo>", "show evidence the pipeline works", or "compare pipeline work across my repositories".
---

# SDLC GitHub report

You measure what the SDLC Pipeline built and how it held up, and report it so that
someone who doubts it can check every number. The script `scripts/sdlc_report.py`, in
this skill's base directory, does the counting and the statistics; you choose the
repositories, run it, check what it found, and write the report.

It gives two kinds of evidence:

- **Process evidence**, exact, per feature: did verification pass, were the phase checks
  green on the first run, what did Ollama's review find against the spec, how many
  phases logged a deviation from the plan, how long the build took.
- **Durability**, statistical: pipeline-built commits against every other commit in the
  same repository. How often a change made outside the pipeline later edited them, how
  many of their non-test lines changed again within a window (7 days by default), and
  how much of what they added is tests.

## Rules

- **Evidence, not proof.** The two groups of commits hold different kinds of work, and
  the same people and agents write both. Never write that the report "proves" quality.
  Write what was measured, the interval and the p-value.
- **Quote the script.** Every number in your report comes from its output, unchanged.
  Call a difference significant only when its p is below 0.05, and say "not
  significant" when it isn't, whichever way it points.
- **Keep the caveats.** Any report you write or publish keeps the script's "How to read
  this" section, the window, and the date.
- **Too little data is a result.** When the script says a group is too small, report
  that; don't stretch the numbers that are there.
- **Read-only.** Change nothing in the repositories, and post nothing to GitHub, unless
  the user asks.

## 1. Choose the repositories

- **One repository:** the one this session is on, or the one the user names.
- **Several, or "all my repositories":** find the ones the pipeline has built in. Each
  has a `sdlc/features/<f>/build-log.md`:

  ```bash
  gh api -X GET search/code -f q='filename:build-log.md path:sdlc/features user:<owner>' \
    --paginate -q '.items[].repository.full_name' | sort -u
  ```

  Show the user the list, with how many features each has, before you clone.

Pull requests and phase checks come from the GitHub API (`gh api`, REST). Where it can't
read a repository, the script says so and reports that repository from git alone. In
Claude Code on the web that happens for a repository that isn't attached to the session:
add it (`add_repo`) and, if pull request data matters to the user, ask whether to attach
it with credentials.

## 2. Get full clones

The script needs every commit and the `sdlc/<f>/approved` tags, and refuses a shallow
clone. Cloud sessions clone shallow by default.

```bash
git clone <url> <dir>                                    # no --depth
git -C <dir> rev-parse --is-shallow-repository           # "true": fetch the rest
git -C <dir> fetch --unshallow --tags origin
git -C <dir> fetch --tags origin                         # a clone that is already full
```

If `--unshallow` is refused, fetch a bounded depth (`fetch --depth=5000 origin <default>`)
and say in the report that older history is missing.

## 3. Run it

```bash
python3 <base>/scripts/sdlc_report.py <dir> [<dir> ...] \
  --json <scratchpad>/sdlc-report.json > <scratchpad>/sdlc-report.md
```

- `--window-days N` (default 7): how soon after a commit a later change still counts as
  changing it again. Commits younger than the window aren't counted. With months of
  history, add a 30-day run for a longer view.
- `--no-github`: git only.

It takes seconds per repository for git, plus one API call per feature.

## 4. Check what it found

1. Read the Markdown. Note for each repository how many commits each group has, how
   many are younger than the window, and whether GitHub was read.
2. Open one or two of the commits listed under "Pipeline commits later edited by a
   change outside the pipeline" (`git show --stat <sha>`), and say whether each was a
   fix or planned follow-up work. The script can't tell them apart.
3. If a number looks wrong, find out why before you report it, for example a squashed
   or rewritten history, or a feature whose pull request was opened by hand.

## 5. Report

Lead with the two durability measures and their tests, then the process evidence, then
the caveats. For example:

> In ly2xxx/gco, 8% of pipeline-built commits (3 of 39) were later edited by a change
> made outside the pipeline within 7 days, against 38% of other commits: a difference
> of −30 points (95% CI −46 to −15), p = 0.002. 7% of their non-test lines changed
> again, against 11%, which is not significant (p = 0.63).

- With several repositories, give the pooled result ("All repositories together") and
  each repository's own, so a reader can see whether one repository carries it.
- To share it, offer to publish the report as a page (an Artifact), with the caveats.
  Publish only when the user says yes.

## What each measure means

| Measure | What it counts | Its bias |
| :-- | :-- | :-- |
| Non-test lines changed again | Lines a commit added, outside tests, that a later commit from another feature or outside the pipeline edited or deleted within the window | Doesn't depend on commit size. Planned follow-up work counts as well as fixes. |
| Commits later edited by a change outside the pipeline | Commits that a non-pipeline change edited within the window: a proxy for follow-up fixes | Grows with commit size. Pipeline commits are usually larger, so it works against them. |
| Commits changed again by any later change | As above, by any change, the next pieces of an epic included | Grows with commit size and counts planned work. Shown, but not a fair comparison. |
| Added lines that are tests | Lines in test files, out of all code lines added | Descriptive. |
| Phase checks green on the first run | Phase branches whose first SDLC Phase Check run passed | Exact. |
| Spec behaviours met | Rows of Ollama's review table marked met | Another model's opinion, not a check. |

A pipeline commit has a subject that names a feature (`sdlc(<f>): phase <n>`, or
`<f>: <title>` from a squash merge), or carries a feature's `build-log.md` (an epic
squash-merged as one commit). Everything else, including Dependabot and hand-made fixes,
is "other". Merge commits aren't counted, and a later phase of the same feature doesn't
count as changing the earlier one.

## Gotchas

- **An epic squash-merged as one commit** counts as one pipeline commit, with any fixes
  that were merged into the epic branch outside the pipeline inside it. That flatters
  the pipeline. Say so when a repository merges epics this way.
- **Recent work isn't counted.** A repository whose pipeline work is all from the last
  week has nothing to compare yet. Run it again later.
- **A rewritten or squashed history** leaves nothing to compare.
- **Renamed or moved files** are followed for one commit at a time (`git diff -M`). A
  move with many edits can count as new lines.
- **Build time** runs from the `approved` tag, which moves when the plan is redone, to
  the feature's pull request. A pull request opened by hand isn't found.
