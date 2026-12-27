# Study guide: the pipeline trace

The skill `sdlc-github-trace` in small parts, each one built around one idea of the book 《企业级AgentOS架构设计与工程实践》. Read them in this order; each file is short, and its first lines say the book's idea, what is ours, and what the real tool would add.

All files are in [`plugins/sdlc-github/skills/sdlc-github-trace/scripts`](../plugins/sdlc-github/skills/sdlc-github-trace/scripts).

| Module | Phase | The book's practice | Pull request |
| :-- | :-- | :-- | :-- |
| `trace_record.py` | 1.1 | **Pydantic (2):** clear objects that are checked | [14](https://github.com/ly2xxx/sdlc-github/pull/14) |
| `trace_github.py` | 1.2 | **LiteLLM (4):** one door for every call | [15](https://github.com/ly2xxx/sdlc-github/pull/15), [24](https://github.com/ly2xxx/sdlc-github/pull/24) |
| `trace_rules.py` | 1.3 | **OPA (7):** decisions by rules, with reasons | [16](https://github.com/ly2xxx/sdlc-github/pull/16) |
| `trace_run.py`, `trace_page.py` | 1.4 | **OpenTelemetry (8):** a run as steps with times | [17](https://github.com/ly2xxx/sdlc-github/pull/17) |
| `trace_task.py` | 2.1 | **Temporal (9):** a long task with a history | [18](https://github.com/ly2xxx/sdlc-github/pull/18) |
| `trace_evidence.py` | 2.2 | **RAG (6):** every statement keeps its source | [19](https://github.com/ly2xxx/sdlc-github/pull/19) |
| `trace_asked.py` | 2.3 | **LiteLLM and RAG (4, 6):** what a question held | [20](https://github.com/ly2xxx/sdlc-github/pull/20) |
| `trace_page.first` | 2.4 | What a person should look at first | [21](https://github.com/ly2xxx/sdlc-github/pull/21) |
| `actions/sdlc-trace`, `sdlc-trace.yml` | 3.1 | **OpenTelemetry (8):** the exporter | [22](https://github.com/ly2xxx/sdlc-github/pull/22) |
| `SKILL.md` | 3.2 | How Claude uses all of it | [26](https://github.com/ly2xxx/sdlc-github/pull/26) |

## See each idea at work

Make a trace of any feature that the pipeline built, then look at both files:

```bash
python3 plugins/sdlc-github/skills/sdlc-github-trace/scripts/run_trace.py 152 --repo ly2xxx/yang_film_studio --out /tmp/trace
```

1. **Pydantic.** Open `trace.json`, change a `true` to `"yes"`, and run the command with `--from /tmp/trace/trace.json`. It refuses the file and names the place.
2. **LiteLLM.** The first line it prints counts the requests to GitHub. All of them went through one function, `GitHub.get`.
3. **OPA.** On the page, "The rules" says for each decision what was needed and what was found.
4. **OpenTelemetry.** On the page, "The steps" is a tree with times. In `trace.json`, each step has a `span_id` and the `parent_id` of the step it belongs to.
5. **Temporal.** The page tells why the first run stopped, what was merged in between, and why the next run was needed.
6. **RAG.** "From each requirement to its check" leads from a wish to a pull request. "What the model was shown" says what had no room.

## Two ways to trace

The daily shows and this skill follow the same ideas from two sides:

| | The shows' run trace | The pipeline trace |
| :-- | :-- | :-- |
| When | the program notes each step while it runs | worked out afterwards from logs and commits |
| Good | exact, with tokens and every answer | nothing in the pipeline changes, and older runs have one too |
| Price | the program must be changed | what nobody wrote down can't be known |

The first is what the book describes. The second fits a system that works and shouldn't be touched. The shows' guide: [run-trace-guide.md](https://github.com/ly2xxx/.vdlc-shows/blob/main/docs/run-trace-guide.md).
