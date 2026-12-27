# Pipeline trace: status

Design: [`docs/pipeline-trace.md`](../../docs/pipeline-trace.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: One run, one page | | [13](https://github.com/ly2xxx/sdlc-github/issues/13) | [14](https://github.com/ly2xxx/sdlc-github/pull/14), [15](https://github.com/ly2xxx/sdlc-github/pull/15), [16](https://github.com/ly2xxx/sdlc-github/pull/16), [17](https://github.com/ly2xxx/sdlc-github/pull/17) | merged |
| 2: The whole task | | | [18](https://github.com/ly2xxx/sdlc-github/pull/18), [19](https://github.com/ly2xxx/sdlc-github/pull/19), [20](https://github.com/ly2xxx/sdlc-github/pull/20), [21](https://github.com/ly2xxx/sdlc-github/pull/21) | merged |
| 3: Kept on GitHub | | | [22](https://github.com/ly2xxx/sdlc-github/pull/22), [24](https://github.com/ly2xxx/sdlc-github/pull/24), [26](https://github.com/ly2xxx/sdlc-github/pull/26) | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Nothing. The workflow goes into the repositories that use the pipeline with a small pull request each.

## Deviations and follow-ups

- The repository has no `OLLAMA_API_KEY`, so the first run stopped at once (issue 13). The phases of every piece are plain pull requests into `main` instead, checked by the repository's own tests.
- Piece 3: the first real run said "No trace", because a newer `gh` keeps logs with colour codes back. Fixed, and every log that can't be read is now said with its reason.
