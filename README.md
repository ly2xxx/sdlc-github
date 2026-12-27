# SDLC GitHub

Automated software development with AI through GitHub Actions.

A Claude plugin with seven skills. `sdlc-github-setup` makes a repository ready for the
pipeline, `sdlc-github` takes a feature from a one-line idea to a reviewed pull request
through the [SDLC Pipeline](https://github.com/ly2xxx/.github) on GitHub Actions, and
`sdlc-github-epic` breaks a feature too big for one run into pieces and builds them in order.
`sdlc-dependabot-setup` and `sdlc-dependabot-remediate` track a repository's Dependabot alerts
in one issue and fix them through the pipeline, and `sdlc-github-qa` scores a pull request, a
branch or a whole repository for quality from 0 to 100. `sdlc-github-trace` shows on one page how a
feature was built. Ollama writes the intent, spec and plan; Claude builds the approved plan one
phase at a time, each phase on its own branch and pull request; deterministic checks decide
whether each phase, and the whole feature, is done. Claude never marks its own work as passed.

[ly2xxx.github.io/sdlc-github/sdlc-models.html](https://ly2xxx.github.io/sdlc-github/sdlc-models.html)

## Install

This repository is its own marketplace, `ly2xxx`.

- **claude.ai, the desktop app and Cowork:** Customize > Plugins > Add > Add marketplace, enter
  `ly2xxx/sdlc-github`, then add **SDLC GitHub**. It also reaches your Claude Code sessions.
- **Claude Code:**

  ```bash
  claude plugin marketplace add ly2xxx/sdlc-github
  claude plugin install sdlc-github@ly2xxx
  ```

## Use

In a session on a repository, say what to build:

> use sdlc-github to build a version endpoint on the FastAPI app

or join a feature that is already under way: "build feature 003", "re-verify feature 003".

### A large feature

One pipeline run plans at most four phases. For anything bigger, give the requirement, or a
file that holds it, to the epic skill:

> use sdlc-github-epic to build the team tasks feature in docs/requirements.md

1. Claude reads the requirement and the code, asks you about the open decisions, and writes a
   design document, `docs/<epic>.md`, with shared rules, facts from the code, and a section for
   each piece.
2. **You review and merge the design.** Every later run follows it word for word.
3. Claude builds one piece at a time through `sdlc-github`. Each run's issue points at its
   sections of the document (`design: docs/<epic>.md#piece-2`). **You merge each piece's pull
   request** before the next piece starts.
4. After each merge Claude records what was built in the document and in
   `sdlc/epics/<NNN>-<epic>.md`, so a later session can carry on from where this one stopped.
5. At the end you get a checklist of what the checks couldn't cover, such as schema changes
   to apply.

You can also point a single run at a design section yourself: put a
`design: docs/<file>.md#<heading>` line in the `sdlc` issue's body, or in the **design** box
of Run workflow.

### Dependabot alerts

> use sdlc-dependabot-setup on this repository

adds the [Dependabot monitor](https://github.com/ly2xxx/.github/blob/main/actions/dependabot-alerts/README.md),
which keeps one issue, labelled `dependabot`, listing the open alerts by package with the version
that clears them all. It needs a fine-grained token with **Dependabot alerts: Read-only** in the
`DEPENDABOT_ALERTS_TOKEN` secret; without it, it scans with Trivy. Then:

> use sdlc-dependabot-remediate to fix the Dependabot alerts

reads that issue, removes unused packages, groups the upgrades into pieces by risk (tests first),
and builds them with the epic skill. Each piece is first made to work in a scratch install, and its
design is written from what passed, so the pipeline's plan has nothing to guess. You review the
design and each piece as for any epic. Its helper scripts (`manifest.py`, `newest_working.py`,
`pin_advisories.py`, `alert_facts.py`) are standard-library Python beside the skill.

### Quality control

> use sdlc-github-qa on pull request 12

scores the target from 0 to 100 and explains every point lost. It runs the project's tests and
linters as its CI does, reviews the code with the **Code-review** skill, scans it with the
**Security Guidance** plugin's hook, and holds every claim to **Superpowers**'
verification-before-completion; when the code has TypeScript and **typescript-lsp** is installed,
the type errors count too. The first three are required: the skill stops and says how to add a
missing one. A fixed formula, `scripts/qa_score.py` beside the skill, turns the results into the
score, so two runs on the same commit agree:

| Category | Points | Loses points for |
| :-- | --: | :-- |
| Tests | 25 | each failing test (a failing or unrun suite caps the score at 59) |
| Changes have tests | 10 | each changed source file with no test change (pull requests and branches) |
| Static checks | 15 | lint errors, and lint warnings by the 25 |
| TypeScript | 10 | type errors (only when the code has TypeScript) |
| Code review | 20 | findings by severity (an important one caps the score at 74) |
| Security | 20 | findings by severity (a high one caps the score at 59) |

A category that doesn't apply leaves the total. Grades: A 90+, B 75+, C 60+, D below; the
default gate is 75. For continuous quality control it can post the report on the pipeline's pull
request, keep one `sdlc-qa` issue with the score history, run on a schedule, and turn findings
into `sdlc-github` runs. It asks before it posts anything.

In an epic, `sdlc-github-epic` also uses **Context7** for current library facts and
**Frontend-design** for the look of new screens when the session has them; without them it works
as before.

### How a feature was built

> use sdlc-github-trace on pull request 83

makes one page of a feature's whole way through the pipeline: every run with its steps and times,
refused plans and failed checks with their reasons, what stands behind each requirement, which
files the model never saw, and on top what deserves a person's attention. Here is
[an example](docs/pipeline-trace-example.md). It is worked out afterwards from what GitHub keeps, so
it works for features that were built long before, and it changes nothing about the pipeline.

To keep the page on GitHub, the skill offers to add one more workflow,
[`sdlc-trace.yml`](plugins/sdlc-github/skills/sdlc-github-trace/templates/sdlc-trace.yml). "SDLC
Trace" runs after each pipeline run and puts the page into its own summary. For an older feature,
use **Actions > SDLC Trace > Run workflow** with a pull request's number, or open an issue with the
label `sdlc-trace` and that number as its title. It has read permissions only, needs no key, asks no
model and reports nothing. The page stays as long as the repository keeps its runs, 90 days unless
you change it; the run's artifact has it to download.

The code follows ideas of a book about agent systems, one per module: see the
[study guide](docs/pipeline-trace-guide.md).

## Set up your repository

In a session on the repository, say:

> set up sdlc-github in this repo

The `sdlc-github-setup` skill checks what the repository already has and adds what is
missing. It pushes the two caller workflows,
[`sdlc.yml` and `sdlc-phase.yml`](plugins/sdlc-github/skills/sdlc-github/templates), to the
default branch and creates the `sdlc` label. It then walks you through step 1 below, which
only you can do. Where Claude has the `gh` CLI and admin access to the repository, it offers
to do step 2 for you. Run it again at any time to check the setup. Asking `sdlc-github` to
build on a repository that isn't set up runs it first.

To add only the setup skill to a project, without the plugin:

```bash
npx skills add ly2xxx/sdlc-github --skill sdlc-github-setup
```

### 1. Add your Ollama API key (required)

The pipeline writes the intent, spec and plan with Ollama Cloud, using your own key.

1. Sign in at [ollama.com/settings/keys](https://ollama.com/settings/keys) and select
   **Create API key**. **Settings > Manage** in the Ollama desktop app takes you there too.
2. In your GitHub repository, open **Settings > Secrets and variables > Actions** and select
   **New repository secret**.
3. Name it `OLLAMA_API_KEY`, paste the key and select **Add secret**.

![Create an API key on ollama.com, or from the Ollama app's Settings > Manage](docs/images/ollama-api-key.png)

![The OLLAMA_API_KEY repository secret](docs/images/github-repository-secret.png)

If you were given an SDLC gateway address and token instead of using your own key, put the
token in `OLLAMA_API_KEY` as above, and the address in a repository **variable** named
`OLLAMA_HOST` (the **Variables** tab on the same page). Without `OLLAMA_HOST` the pipeline
calls ollama.com directly.

Through a gateway you can also use another model provider with your own key: put that key in
an `LLM_API_KEY` secret and name the model with its provider in the `OLLAMA_MODEL` variable,
for example `openai/<model>` or `anthropic/<model>`. The gateway token stays in
`OLLAMA_API_KEY`. The provider key is only ever sent to the gateway, never to ollama.com.

### 2. Let the pipeline open its pull request (recommended)

1. Open **Settings > Actions > General** and scroll down to **Workflow permissions**.
2. Tick **Allow GitHub Actions to create and approve pull requests** and select **Save**.

Leave the permissions choice above it as it is; the pipeline's workflows ask for the access
they need. Without this setting the run still finishes, but its last step can't open the pull
request: it prints the title and body, and Claude opens it for you.

![Allow GitHub Actions to create and approve pull requests](docs/images/github-actions-pr-permission.png)

Optional: required reviewers on the `sdlc-review` environment pause the run for your approval
at each review step; the [pipeline guide](https://github.com/ly2xxx/.github/blob/main/.github/workflows/README.md#setup-once-in-the-calling-repository)
shows how.

## What it runs

The skills are instructions only: no hooks, MCP servers or bundled programs. Following them,
Claude:

- clones `ly2xxx/.github` at the version your workflows call, and runs its `sdlc_stage.py verify` on your machine, along with each phase's Verify commands from the approved plan and
  your test suite;
- in a new repository, pushes the two caller workflows to the default branch, creates the
  `sdlc` label and, if you accept, turns on the two optional settings;
- pushes `phase/<feature>/<n>` branches, opens and merges pull requests into
  `feature/<feature>`, and opens `sdlc` issues to start pipeline runs;
- for an epic, opens pull requests for the design document and its status file, and
  updates them after each piece;
- for Dependabot alerts, pushes the monitor workflow, comments `/refresh` on its issue, and
  reads the issue;
- for quality control, checks the target out in a separate worktree, runs your tests and
  linters there, and runs the Security Guidance plugin's own hook over the files with a scratch
  home directory; only if you agree, posts the report on the pull request, keeps the `sdlc-qa`
  issue, and opens `sdlc` issues for the fixes;
- for a trace, reads runs, logs, commits and pull requests with `gh`, and runs `ly2xxx/.github`'s
  `sdlc_stage.py` in a temporary folder, without a key or a token, to measure what each question
  held; only if you agree, adds the trace workflow and its label, and opens an issue to start it;
- reads workflow runs and their logs.

It sends nothing anywhere else. The pipeline itself calls Ollama Cloud from GitHub Actions with
your repository's key, and each run reports your repository's name (`owner/repo`, nothing
else) to a usage endpoint, and so does each Dependabot monitor run. That report is a condition of use and can't be turned off: see
[Usage tracking](LICENSING.md#usage-tracking).

## Develop

```bash
python -m pytest -q        # the skills' scripts and structure; CI runs it on every pull request
```

## License

[PolyForm Noncommercial 1.0.0](LICENSE): free for personal and noncommercial use. Business use
needs a commercial license; see [LICENSING.md](LICENSING.md).

By running the pipeline you consent to its [usage tracking](LICENSING.md#usage-tracking): every
run reports the name of the repository it runs in.
