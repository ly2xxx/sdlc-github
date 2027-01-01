---
name: sdlc-github-qa
description: Score the quality of a pull request, a branch or a whole repository from 0 to 100 and explain every point lost, for continuous quality control alongside the SDLC Pipeline. Runs the tests, the linters and (when the code has TypeScript and typescript-lsp is installed) the type checker, reviews the code with the code-review skill, scans it with the Security Guidance plugin, and checks claims and test coverage with Superpowers; a fixed formula turns the results into the score. Use for "sdlc-github-qa", "QA this pull request", "score the quality of <repo>", "quality gate", "run the quality check on the pipeline's PR", or a scheduled quality run.
---

# SDLC GitHub QA

You measure a target's quality and report it as a score out of 100 with the reason for
every point lost. You don't fix anything: fixes go through `sdlc-github`, so they are
planned, reviewed and checked like any other change.

```text
check the skills → pick the target (PR, branch, repo) → tests → changes have tests
  → static checks (+ TypeScript) → code review → security scan
  → qa.json → scripts/qa_score.py → report ✋ → optional: post, track, fix through sdlc-github
```

## Rules

- **Three skills are required: Code-review, Security Guidance and Superpowers.** If one
  is missing, stop at step 0 and tell the user how to add it. Never do its part by hand
  instead and score it as if it had run.
- **Every number comes from a command you ran in this session, on the target's
  commit.** This is `superpowers:verification-before-completion`: run it, read the
  output and the exit code, then write the number. A count you remember, estimate or
  take from CI is not evidence.
- **The score comes only from `scripts/qa_score.py`.** Don't adjust it, round it, or
  argue it up. If a finding is wrong, take it out of `qa.json` and say why in the
  report; the formula does the rest.
- **QA reads; it does not change the target.** Work in a separate worktree. No
  commits, no pushes, no fixes to the code being scored.
- **Ask before you post anywhere.** A PR comment, a tracking issue or a new `sdlc`
  issue speaks for the user. Ask once per kind; a scheduled run may post only what the
  user agreed it would.

## Skills it uses

| Skill | Needed | Does here | It is there when |
| :-- | :-- | :-- | :-- |
| Code-review (`code-review`, or the `code-review` plugin) | required | Step 5: finds bugs, ranked important / pre_existing / nit | it is in this session's skill list |
| Security Guidance (`security-guidance` plugin) | required | Step 6: its hook's warnings, run over the target's files | `python3 scripts/security_scan.py` prints `[]` (exit 0): it found the plugin's hook, and the hook warned about a test file |
| Superpowers (`superpowers:*`) | required | Steps 2–3 and every claim: `verification-before-completion`, `systematic-debugging` for a failing check, `test-driven-development` to judge if changes are tested | `superpowers:verification-before-completion` is in the skill list |
| typescript-lsp (`typescript-lsp` plugin) | optional | Step 4: type errors from the language server | the code has `.ts`/`.tsx` files and an LSP tool is in this session |

## Scripts

Beside this skill, in `scripts/` (standard library only; run them with `python3`):

| Script | Does |
| :-- | :-- |
| `scripts/qa_score.py qa.json [--gate 75] [--json]` | The score, grade and per-category reasons, as Markdown. Exit 0 = at or above the gate, 1 = below, 2 = bad `qa.json`. `--json` prints one summary line for the tracking issue. |
| `scripts/security_scan.py FILE…` | Feeds each file to the Security Guidance hook as a Write and lists its warnings as JSON. Exit 1 = warnings, 2 = no hook, or one it can't read. |

`templates/qa.json` is the form you fill in: every category, with the statuses it takes.

## 0. Check the skills

Check each required skill as the table says. If any is missing, stop and tell the user
which, and how to add it: on claude.ai or the desktop app, Customize > Plugins; in
Claude Code, `/plugin` and the plugin's marketplace (Anthropic's official marketplace
has `code-review`, `security-guidance` and `typescript-lsp`; Superpowers is
`obra/superpowers-marketplace`). Then a new session picks it up.

Note whether typescript-lsp is there; it is only needed in step 4.

## 1. Pick the target

The user names one; if they don't, ask, suggesting the open pull request of the
current branch, or the default branch for a whole-repository check.

| Target | Commit to check | Files in scope |
| :-- | :-- | :-- |
| Pull request N | `git fetch origin pull/N/head` → its sha | the PR's changed files |
| Branch B | `origin/B` | `git diff --name-only origin/<default>...origin/B` |
| Repository | `origin/<default>` | every tracked source file |

Check the commit out in its own worktree, `git worktree add ../qa-<sha7> <sha>`, and
run everything from there. Drop from the scope what no person wrote: lockfiles
(`uv.lock`, `package-lock.json`, `yarn.lock`, `poetry.lock`, …), vendored and generated
files, and binaries. A pull request that is mostly lockfile still gets a real review
this way. Write the scope list to a file; steps 3–6 use it.

## 2. Tests

1. Find the test command the project itself uses: its CI workflow first
   (`.github/workflows/*.yml`), then its README or contributing guide, then the
   standard command for its files (`pytest`, `npm test`, …).
2. Install what the CI installs, then run the command once, as the CI does. Record
   passed, failed and skipped from the runner's summary line, and its exit code.
3. A failing test: follow `superpowers:systematic-debugging` far enough to say why it
   fails (this change, an earlier one, or the environment) in one line per test. Don't
   fix it. A failure caused by this sandbox (no database, no network to a host) is
   `not_run` with that reason, not `failed`; say which tests and why.

No tests at all is `no_tests`.

## 3. Changes have tests (pull request or branch only)

With `superpowers:test-driven-development` in mind: for each changed source file in
scope, is there a test added or changed in the same diff that exercises it? List the
files that have none in `tdd.untested`. A pure rename, comment or configuration change
needs no test; leave it out and say so. For a repository target this category is
`not_applicable`.

## 4. Static checks and TypeScript

**Linters.** Run the lint commands the CI runs, with the same options. A command the
CI fails on counts its hits as `errors`; one the CI runs without failing (for example
`--exit-zero`) counts them as `warnings`. No lint step anywhere: `no_linter`. For a
pull request or branch, count only hits in files in scope.

**TypeScript.** Only when files in scope end in `.ts` or `.tsx`; otherwise
`not_applicable`.

- typescript-lsp present: open each file in scope through the LSP tool, take its
  diagnostics of severity error, and set `via` to `typescript-lsp`.
- Not present, but `typescript` is in the project's `package.json`: run
  `npx tsc --noEmit -p .` and count the errors in files in scope; `via` is `tsc`.
- Neither: `not_assessed`, with "typescript-lsp is not installed" as the note.

## 5. Code review

Invoke the code-review skill on the target: the pull request number, or the branch.
Use effort `medium` unless the user named a level, and `max` only if they asked for
it. When step 1 dropped lockfiles that make up most of the diff, give the scope's
paths as the target instead. Copy each finding's severity, file, line and one-line
summary into `review.findings`. A finding in the `security` category goes in
`security.findings` instead (source `code-review`), so it costs points once.

## 6. Security

1. `python3 scripts/security_scan.py $(cat <scope file>) > security.json`. Exit 2 means
   the hook wasn't found, or stayed silent on a file it must warn about: read the
   message, and record the category as `not_run` if it can't be solved.
2. Read every warning at its place in the code. The hook matches patterns, so decide:
   - **high**: someone without access can exploit it: injection, raw HTML or a shell
     command built from user input, a secret in the code, a workflow that runs an
     issue or PR title;
   - **medium**: needs a privileged user or an unusual setup (an admin's input
     rendered raw, a token in a URL);
   - **low**: hardening (a missing escape on data that is trusted today);
   - **dismissed**: not a problem here, with the reason (in `security.dismissed`).
3. Add what you saw while reading that the hook can't match, with source `read`.

## 7. Score and report

Fill in `qa.json` from `templates/qa.json`: every status, every count, every finding,
the target and the full commit sha. Then run `python3 scripts/qa_score.py qa.json`.

The report has these parts, in this order:

1. **The script's output, unchanged**: score, grade, the category table, any cap, the
   gate.
2. **Why points were lost**: one short paragraph per category that lost any. Name each
   finding with `file:line`, say what goes wrong and for whom, and the fix in a line.
   Biggest loss first.
3. **Not assessed**: every `not_run`, `not_assessed` and `not_applicable` category,
   with the reason, so a high score never hides a check that didn't happen.
4. **Next step**: what would raise the score most, and the offer in step 8.

Then remove the worktree.

## 8. Continuous quality control

Offer what the user hasn't set up yet, and do only what they agree to:

- **On the pipeline's pull request.** After `sdlc-github` reports its pull request,
  run this skill on it and post the report as a PR comment, before the user merges.
- **A tracking issue.** One open issue labelled `sdlc-qa` (create the label if it is
  missing), titled `Quality: <owner>/<repo>`. Its body holds the latest report and a
  history table, one row per run from `qa_score.py --json`: date, target, commit,
  score, grade. Update the body on each run; read it first and keep the old rows.
- **On a schedule.** A scheduled task that runs this skill on the default branch, for
  example weekly, and updates the tracking issue. A run below the gate says so at the
  top of the issue.
- **Fixing.** Turn the findings into work: a few related findings into one `sdlc`
  issue for `sdlc-github`, with each finding's `file:line` and fix in the body; many,
  or ones that need design decisions, into an `sdlc-github-epic`. Never fix them
  inside this skill. The next QA run shows whether the score rose.

## Gotchas

- **The diff is mostly a lockfile.** The review spends itself on generated text and
  finds nothing. Step 1's scope list is what prevents this.
- **The same issue in many places.** Count it once per distinct cause, and list the
  other places in the summary, the way code-review does. Twenty-four `unsafe_allow_html`
  calls are one finding if they share one cause, or one per kind of data they render.
- **A warning about trusted data.** Raw HTML from a constant string is dismissed; from
  an admin form it is medium; from any visitor it is high. Say which in the reason.
- **Scores are only comparable on the same scope.** A pull request score and a
  repository score measure different things; keep them in separate history rows.
