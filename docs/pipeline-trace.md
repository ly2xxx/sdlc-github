# Pipeline trace: how a feature was built

A new skill, `sdlc-github-trace`, makes one page that says how a feature went through the SDLC Pipeline: every run with its steps and times, what was refused and why, what stands behind each requirement, and what the model never got to see. A new workflow, "SDLC Trace", puts the same page into its run's summary, so it can be read later. Both only read what GitHub keeps already. It is built in 3 pieces, in order. An example, made by the prototype: [`pipeline-trace-example.md`](pipeline-trace-example.md).

## Rules for every piece

- **Nothing that works is touched.** No change to `ly2xxx/.github`, to a repository's `sdlc.yml` or `sdlc-phase.yml`, or to any file of another skill in this plugin.
- **It only reads GitHub.** Every request is `gh api --method GET`. Only `trace_github.py` starts `gh`; a test proves both. The workflow's permissions are all `read`.
- **It never guesses.** Everything on the page comes from a log, a document, a commit or a pull request. What GitHub no longer has is listed under "What isn't here". No model is asked.
- All code is in `plugins/sdlc-github/skills/sdlc-github-trace/scripts/`: Python 3.11, standard library only, flat modules named `trace_*.py` (never `trace.py`, which Python has), and the command `run_trace.py`.
- Each module belongs to one idea of the book 《企业级AgentOS架构设计与工程实践》. Its docstring says the book's idea with its chapter, what is ours, and what the real tool would add. The phase has the idea's name.
- Text from outside (titles, plans, reviews, logs) is escaped before it is on the page: no tag, link or mention of its own. The pipeline's `OLLAMA_HOST` is never shown.
- The page is Markdown without HTML, and fits a phone: lists, short code lines, no tables.
- Tests are in `tests/test_trace_*.py`, with an invented feature in `tests/trace_stand_in.py` in the place of GitHub: no network, no key, under ten seconds.
- Plain English, short comments that say why.

## Facts the plan must not guess

- `tests/conftest.py` puts each skill's `scripts` folder on `sys.path`; add the new one there. `tests/test_skills.py` checks every `SKILL.md`: `name` is the folder, `description` has 50 to 1,024 letters, and every file named as `` `scripts/…` `` or `` `templates/…` `` exists.
- A run: `actions/runs/{id}`. Its jobs: `actions/runs/{id}/attempts/{n}/jobs`, key `jobs`. A job's log: `actions/jobs/{id}/logs`. `referenced_workflows` has the pipeline's commit. A repository's callers also run, and are skipped, for every other issue label: `conclusion` is `skipped`.
- A log line is a time with seven decimals, a space, and the text. What the pipeline's script said is between `##[group]Run python3 "$GITHUB_ACTION_PATH/sdlc_stage.py" "$COMMAND"` with its settings (`COMMAND: stage`, `STAGE: plan`) up to `##[endgroup]`, and `##[end-action id=…;outcome=success;…]`. The security scan's script is `security_scan.py`.
- The commands: `resolve`, `stage`, `freeze`, `wait`, `verify`, `review`, `pr`. Lines to read: `Feature <f> on feature/<f>, starting at <stage>.`, `Calling <model>` with progress lines after it, `##[warning]The plan is incomplete; asking once more: <problems>`, and the reports `# Verification:`, `## Ollama review` and the table of the security scan.
- The review's job is green even when the review failed; `outcome=` tells. The security scan's job has the same name as its rules' source.
- The bot's commits are `sdlc(<f>): intent|spec|plan`. Their parent is the state that the question was made from. The review's diff is the one from the pull request's base to the commit it checked out, without the three documents, cut at `MAX_CONTEXT_CHARS`.
- Phases are pull requests into `feature/<f>` from `phase/<f>/<n>`. Their checks are runs of `sdlc-phase.yml` on that branch.
- Newer versions of `gh` refuse to give out logs, because of their colour codes, without `--allow-escape-sequences`; older ones don't know that option.
- Whoever can't start a workflow (a Claude session in the cloud) can open an issue with a label.

## Done

- Piece 1: `trace_record.py` ([14](https://github.com/ly2xxx/sdlc-github/pull/14)), `trace_github.py` ([15](https://github.com/ly2xxx/sdlc-github/pull/15)), `trace_rules.py` ([16](https://github.com/ly2xxx/sdlc-github/pull/16)), `trace_run.py`, `trace_page.py` and `run_trace.py` for one run ([17](https://github.com/ly2xxx/sdlc-github/pull/17)). Tests with an invented feature, `tests/trace_stand_in.py`.
- Piece 2: `trace_task.py` ([18](https://github.com/ly2xxx/sdlc-github/pull/18)), `trace_evidence.py` ([19](https://github.com/ly2xxx/sdlc-github/pull/19)), `trace_asked.py` ([20](https://github.com/ly2xxx/sdlc-github/pull/20)), `trace_page.first` ([21](https://github.com/ly2xxx/sdlc-github/pull/21)). The command takes any target; what has no trace is one sentence.
- Piece 3: `actions/sdlc-trace` and `templates/sdlc-trace.yml` ([22](https://github.com/ly2xxx/sdlc-github/pull/22), corrected in [24](https://github.com/ly2xxx/sdlc-github/pull/24)), `SKILL.md`, README, study guide, version 1.6.0 ([26](https://github.com/ly2xxx/sdlc-github/pull/26)).
- Version 1.6.1: for a change that is too long for the review, the trace asks the pipeline as that run used it which files were shown (`trace_asked.review`, the pipeline's `review_diff`). An older pipeline has no such function: it cut the whole diff in the order of the file names.

## Piece 1: One run, one page

`run_trace.py <run> --repo owner/name --out DIR` writes `how-it-was-built.md` and `trace.json` for one run.

1. **Pydantic (chapter 2): what a trace must look like.** `trace_record.py`: the dataclasses `Event, Part, Call, Rule, Span, Run, Requirement, Promise, Task`; `dump(task)` and `load(text)` check every field and refuse a wrong one by its path (`trace.runs.0.spans.2.name`); `new_id(length, *parts)` gives the same run the same id.
2. **LiteLLM (chapter 4): one door to GitHub.** `trace_github.py`: `GitHub(repository)` with `get, json, every, file, log, diff, archive`. The same request is made once, a server's error is tried three times, and `Unavailable` says in words why something isn't there.
3. **OPA (chapter 7): every decision with its reason.** `trace_rules.py`: `of(command, stage, said)` gives a `Rule` (needed, found, passed, problems) for the plan's completeness, scope, frozen files, contract, each command of the verification, and the security scan.
4. **OpenTelemetry (chapter 8): the run as steps with times.** `trace_run.py`: `read(github, run, attempt)` gives a `Run` whose spans are the jobs and, inside them, each question to the model. `trace_page.py`: `page(task)` with the steps as a tree, the tries of the plan, the rules, and "What isn't here". `run_trace.py`, for a run, and `--from trace.json`.

## Piece 2: The whole task

The target can be a pull request, a phase's pull request, the `sdlc` issue, a run or a feature. The page tells the feature's whole way.

1. **Temporal (chapter 9): a task that outlives its runs.** `trace_task.py`: all runs of a feature in their order, why each stopped, which pull request was merged in between, each phase inside the run that waited for it, and its checks, the failed ones with their reason. `run_trace.py` finds the feature. A target that the pipeline didn't build gives one plain sentence and exit code 1.
2. **RAG (chapter 6): from each requirement to its source.** `trace_evidence.py`: each row of the plan's Coverage table with its phases, their pull requests and the review's doubts; each test the plan promised, looked up in the finished branch, with the most similar name when it is missing; which changed files the review saw whole, cut or not at all.
3. **LiteLLM and RAG (chapters 4 and 6): what each question held.** `trace_asked.py` gets the pipeline's own script at the run's commit and the repository as it was, lets the script's `prompt_parts` put the question together again, and measures it. It runs apart: a new folder, no key, no token, no model. Only for `ly2xxx/.github`.
4. **Read these first.** `trace_page.first(...)` picks what a person should look at, by code: an unverified last commit, program files that the review never saw, failed runs, refused plans, doubts, missing tests, edits by people, deviations.

## Piece 3: Kept on GitHub

1. **OpenTelemetry (chapter 8), the exporter: the page goes where it is kept.** `actions/sdlc-trace/action.yml`, a composite action with one input, `target`: runs `run_trace.py` with `github.token`, puts the page into the run's summary and both files into an artifact. "No trace" is a sentence in the summary, not a red run. The caller `templates/sdlc-trace.yml` beside the skill, named "SDLC Trace", starts after each finished "SDLC Pipeline" run (not a skipped one), with **Run workflow** and a target, or with an issue labelled `sdlc-trace` whose title is the target. The target reaches the script only as an environment variable.
2. **The skill.** `SKILL.md`: make the page here with the script; put it on GitHub with the workflow, which it adds to a repository after asking, on its own, without touching the pipeline's files; report "Read these first" in plain words with the link to the run. README, a study guide `docs/pipeline-trace-guide.md` (module, phase, the book's practice, pull request), and version 1.6.0.

Afterwards, the caller goes into the repositories that use the pipeline, each with its own small pull request.
