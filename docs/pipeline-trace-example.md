# How it was built: Bounce Back on the shared engine

**Built and merged.** 3 runs of the pipeline, 23 December 2026, 10:22 UTC to 10:46. [Pull request 152](https://github.com/ly2xxx/yang_film_studio/pull/152) · [The documents](https://github.com/ly2xxx/yang_film_studio/tree/HEAD/sdlc/features/013-vdlc-shows-piece-7-bounce-back)

## Read these first

- The pull request's last commit (`d0bf7e3`) isn't the one that was verified (`34e23af`).
- **The review never saw 33 of the 41 changed files, 16 of them program code:** `shows/sports-daily/install.sh`, `shows/sports-daily/look.py`, `shows/sports-daily/prompts.py`, `shows/sports-daily/sources.py`, `shows/sports-daily/stage.py` and 28 more. The changes were cut at 60,000 letters.
- The question for plan.md had no room for 23 files that the documents name: `shows/sports-daily/install.sh`, `shows/sports-daily/tools/animate.py`, `shows/sports-daily/tools/book.py` and 20 more.
- Run 1 of 3 stopped: It was stopped by hand during “4 the build”.
- Run 2 of 3 failed: “5 verify” failed. “Whole test suite” found exit code 1: 2 failed, 372 passed, 3 warnings in 7.99s. “Phase 1: The call” found exit code 1: 2 failed, 12 passed in 0.10s.
- 1 check of a phase failed before the merge.
- The review doubts 17 of 28 behaviours of the spec.
- 26 tests that the plan promised have another name or are missing.
- The builder noted 18 deviations from the plan in the build log.

## The steps

### Run 1 of 3: stopped

[The run](https://github.com/ly2xxx/yang_film_studio/actions/runs/51308490102) on 23 December 2026, 10:22 UTC, started by ly2xxx, from intent.

```text
16:30  the run
 0:02  ├ find the feature
 0:11  ├ 1 intent.md
 0:11  │  └ ask the model
 1:11  ├ 2 spec.md
 1:10  │  └ ask the model
 2:13  ├ 3 plan.md
 2:13  │  └ ask the model
10:59  └ 4 the build: stopped
 4:33     ├ phase 1
 0:49     └ phase 2
```

It was stopped by hand during “4 the build”.

Then [a fix](https://github.com/ly2xxx/yang_film_studio/pull/148) was merged: the fonts for the pipeline's checks, from main.

Then [phase 3](https://github.com/ly2xxx/yang_film_studio/pull/146) was merged: The stage, and the old code goes.

### Run 2 of 3: failed

[The run](https://github.com/ly2xxx/yang_film_studio/actions/runs/51311898096) on 23 December 2026, 10:40 UTC, started by ly2xxx, from build.

```text
1:08  the run
0:02  ├ find the feature
0:08  ├ 5 security scan
0:15  └ 5 verify: failed
```

“5 verify” failed. “Whole test suite” found exit code 1: 2 failed, 372 passed, 3 warnings in 7.99s. “Phase 1: The call” found exit code 1: 2 failed, 12 passed in 0.10s.

Then [phase 1](https://github.com/ly2xxx/yang_film_studio/pull/150) was merged: The install command's test asks for the fonts too.

### Run 3 of 3: finished

[The run](https://github.com/ly2xxx/yang_film_studio/actions/runs/51312531794) on 23 December 2026, 10:44 UTC, started by ly2xxx, from build.

```text
2:36  the run
0:02  ├ find the feature
0:10  ├ 5 security scan
0:11  ├ 5 verify
1:04  ├ 5 review
1:03  │  └ ask the model
0:04  └ 6 open the pull request
```

GitHub takes some seconds to start a machine for each step. They are in a run's time, but in no step's.

## From each requirement to its check

The plan says which phase delivers what. The review's verdict is a model's opinion; whether a test exists was looked up.

1. `.github/workflows/bounce-back.yml` is the short call at 06:17 UTC with today's form (language All/English/Chinese with All first; issue, pick, note), who may …  
   [phase 1](https://github.com/ly2xxx/yang_film_studio/pull/144); 4 behaviours of spec.md; the review doubts nothing
2. `shows/sports-daily/` holds `show.toml`, `sources.py`, `prompts.py`, `checks.py`, `stage.py`, `look.py` and `install.sh`, following Safe Mode's files of the …  
   [phase 1](https://github.com/ly2xxx/yang_film_studio/pull/144), [phase 2](https://github.com/ly2xxx/yang_film_studio/pull/145), phase 3; 15 behaviours of spec.md; the review doubts 7 of 15: 5, 6, 9, 10, 12, 13, 15
3. The five committed episodes pass the new checks: `script.json` calls `graphic` `card`, has no `games` in a segment, and has `lang` and `end_card`; …  
   [phase 2](https://github.com/ly2xxx/yang_film_studio/pull/145); 4 behaviours of spec.md; the review doubts 4 of 4: 19, 20, 21, 22
4. The intended differences hold: the script book has Safe Mode's layout with today's text and pictures; the video's sound is about -15 LUFS; a list made without …  
   [phase 2](https://github.com/ly2xxx/yang_film_studio/pull/145), phase 3; 6 behaviours of spec.md; the review doubts 4 of 6: 11, 14, 23, 24
5. A hand comparison, noted in `build-log.md`, matches the old code on topics issues, prompts, fact sheets, markers, 3,000 scripts' verdicts, the spoken words of …  
   phase 3; 3 behaviours of spec.md; the review doubts 2 of 3: 26, 27
6. The existing tests still pass.  
   [phase 1](https://github.com/ly2xxx/yang_film_studio/pull/144), [phase 2](https://github.com/ly2xxx/yang_film_studio/pull/145), phase 3; 1 behaviour of spec.md; the review doubts nothing

**The review's verdict:** Does not meet the spec. The visible `checks.problems` omits the required Chinese `names` refusal and hook-length check, and the build log records an English mix at -13.8 LUFS, outside the specified -16 to -14 range. It has [6 concerns](https://github.com/ly2xxx/yang_film_studio/pull/152).

**Tests that the plan promised:** 1 of 27 exist under that name.

- Phase 1: no `test_the_workflow_is_the_short_call_to_the_engine`
- Phase 1: no `test_the_form_offers_all_three_languages_with_all_first`; the most similar is `test_the_form_offers_the_languages`
- Phase 1: no `test_the_job_passes_the_show_form_values_and_secrets_by_name`
- Phase 1: no `test_the_job_keeps_its_guard_and_concurrency`
- Phase 1: no `test_the_test_workflow_runs_install_and_the_fonts_without_ffmpeg`
- Phase 1: no `test_install_reads_the_workflow_commit_and_fetches_it_into_the_engine_folder`
- Phase 1: no `test_install_stops_when_the_workflow_names_no_full_commit`
- Phase 2: no `test_show_toml_holds_bounce_backs_values`
- And 18 more, in trace.json.

## The build

- **Phase 1: The call.** [Pull request 144](https://github.com/ly2xxx/yang_film_studio/pull/144), passed its check: 340 passed in 6.22s.
- **Phase 2: The news and the words.** [Pull request 145](https://github.com/ly2xxx/yang_film_studio/pull/145), passed its check: 113 passed in 0.86s.
- **A fix: the fonts for the pipeline's checks, from main.** [Pull request 148](https://github.com/ly2xxx/yang_film_studio/pull/148), no check.
- **Phase 3: The stage, and the old code goes.** [Pull request 146](https://github.com/ly2xxx/yang_film_studio/pull/146), passed its check after 1 failed one: 73 passed, 3 warnings in 3.13s.
  - [A check failed](https://github.com/ly2xxx/yang_film_studio/actions/runs/51311214957): “Phase 3: The stage, and the old code goes” found exit code 1: 17 failed, 56 passed, 3 warnings in 3.68s.
- **Phase 1: The install command's test asks for the fonts too.** [Pull request 150](https://github.com/ly2xxx/yang_film_studio/pull/150), passed its check: 14 passed in 0.12s.
- **Phase 2: checks.py says which checks are the engine's.** [Pull request 153](https://github.com/ly2xxx/yang_film_studio/pull/153), passed its check: 113 passed in 0.50s.

## The rules

What code decided at the end of run 3.

- ✅ **Scope** needed only files that the plan names, found 40 changed files, none outside
- ✅ **Frozen files** needed no change, found none changed
- ✅ **Contract** needed intent.md, spec.md and plan.md as approved, found unchanged
- ✅ **Whole test suite** needed exit code 0, found exit code 0: 374 passed, 3 warnings in 5.87s
- ✅ **Phase 1: The call** needed exit code 0, found exit code 0: 14 passed in 0.06s
- ✅ **Phase 2: The news and the words** needed exit code 0, found exit code 0: 113 passed in 0.49s
- ✅ **Phase 3: The stage, and the old code goes** needed exit code 0, found exit code 0: 73 passed in 2.79s
- ✅ **Secrets (gitleaks, this branch's commits)** needed nothing new on this branch, found nothing
- ✅ **Vulnerable dependencies (Trivy)** needed nothing new on this branch, found nothing
- ✅ **Misconfigurations (Trivy)** needed nothing new on this branch, found nothing

## What the model was shown

A question has room for a fixed number of letters. What doesn't fit is cut or left out.

**Intent.md** (run 1), by `deepseek-v4.1-flash:cloud`: 60,065 letters.

- Whole: the instructions, owner, the idea, `docs/vdlc-shows.md#rules-for-every-piece`, `docs/vdlc-shows.md#facts-the-plan-must-not-guess`, `docs/vdlc-shows.md#done`, `docs/vdlc-shows.md#piece-7`, repository files, `shows/sports-daily/install.sh`, `shows/sports-daily/requirements.in`, `shows/tech-daily/install.sh`, `.github/workflows/sdlc-phase.yml` and 7 more
- Cut short: `README.md`, `shows/sports-daily/tools/episode.py`
- **No room for:** `shows/sports-daily/tools/animate.py`, `shows/sports-daily/tools/book.py`, `shows/sports-daily/tools/topics.py`, `shows/sports-daily/tools/voice.py`, `shows/tech-daily/look.py`, `shows/tech-daily/sources.py`, `shows/tech-daily/stage.py`, `shows/sports-daily/tests/test_flow.py`, `shows/sports-daily/README.md`

**Spec.md** (run 1), by `deepseek-v4.1-flash:cloud`: 59,942 letters.

- Whole: the instructions, `intent.md`, `docs/vdlc-shows.md#rules-for-every-piece`, `docs/vdlc-shows.md#facts-the-plan-must-not-guess`, `docs/vdlc-shows.md#done`, `docs/vdlc-shows.md#piece-7`, facts from the code, repository files, `shows/sports-daily/install.sh`, `shows/sports-daily/requirements.in`, `shows/tech-daily/install.sh`, `.github/workflows/sdlc-phase.yml` and 6 more
- Cut short: `README.md`
- **No room for:** `shows/sports-daily/tools/animate.py`, `shows/sports-daily/tools/book.py`, `shows/sports-daily/tools/episode.py`, `shows/sports-daily/tools/topics.py`, `shows/sports-daily/tools/voice.py`, `shows/tech-daily/look.py`, `shows/tech-daily/prompts.py`, `shows/tech-daily/sources.py`, `shows/tech-daily/stage.py`, `shows/sports-daily/tests/test_flow.py`, `shows/sports-daily/README.md`

**Plan.md** (run 1), by `deepseek-v4.1-flash:cloud`: 62,934 letters.

- Whole: the instructions, `intent.md`, `spec.md`, `docs/vdlc-shows.md#rules-for-every-piece`, `docs/vdlc-shows.md#facts-the-plan-must-not-guess`, `docs/vdlc-shows.md#done`, `docs/vdlc-shows.md#piece-7`, feature, how verification runs, facts from the code, repository files
- Cut short: `README.md`
- **No room for:** `shows/sports-daily/install.sh`, `shows/sports-daily/tools/animate.py`, `shows/sports-daily/tools/book.py`, `shows/sports-daily/tools/episode.py`, `shows/sports-daily/tools/topics.py`, `shows/sports-daily/tools/voice.py`, `shows/tech-daily/checks.py`, `shows/tech-daily/install.sh`, `shows/tech-daily/look.py`, `shows/tech-daily/prompts.py`, `shows/tech-daily/sources.py`, `shows/tech-daily/stage.py` and 11 more

**The review** (run 3), by `deepseek-v4.1-flash:cloud`: 60,000 letters of changes.

- Whole: `.github/workflows/bounce-back-tests.yml`, `.github/workflows/bounce-back.yml`, `sdlc/features/013-vdlc-shows-piece-7-bounce-back/build-log.md`, `shows/sports-daily/README.md`, `shows/sports-daily/checks.py`, `shows/sports-daily/episodes/2026-12-22-man-united-zh/script.json`, `shows/sports-daily/episodes/2026-12-22-man-united-zh/timing.json`
- Cut short: `shows/sports-daily/episodes/2026-12-22-man-united/script.json`
- **No room for:** `shows/sports-daily/install.sh`, `shows/sports-daily/look.py`, `shows/sports-daily/prompts.py`, `shows/sports-daily/sources.py`, `shows/sports-daily/stage.py`, `shows/sports-daily/tools/animate.py`, `shows/sports-daily/tools/book.py`, `shows/sports-daily/tools/episode.py`, `shows/sports-daily/tools/feed.py`, `shows/sports-daily/tools/llm.py`, `shows/sports-daily/tools/mail.py`, `shows/sports-daily/tools/sfx.py` and 21 more

## What isn't here

- The words of a refused plan, the tokens, and what the builder tried before each pull request: GitHub doesn't have them.
