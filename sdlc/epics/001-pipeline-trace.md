# Pipeline trace: status

Design: [`docs/pipeline-trace.md`](../../docs/pipeline-trace.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: One run, one page | | [13](https://github.com/ly2xxx/sdlc-github/issues/13) | [14](https://github.com/ly2xxx/sdlc-github/pull/14), [15](https://github.com/ly2xxx/sdlc-github/pull/15), [16](https://github.com/ly2xxx/sdlc-github/pull/16), [17](https://github.com/ly2xxx/sdlc-github/pull/17) | merged |
| 2: The whole task | | | [18](https://github.com/ly2xxx/sdlc-github/pull/18), [19](https://github.com/ly2xxx/sdlc-github/pull/19), [20](https://github.com/ly2xxx/sdlc-github/pull/20), [21](https://github.com/ly2xxx/sdlc-github/pull/21) | merged |
| 3: Kept on GitHub | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Piece 3.

## Deviations and follow-ups

- The repository has no `OLLAMA_API_KEY`, so the first run stopped at once (issue 13). The phases of every piece are plain pull requests into `main` instead, checked by the repository's own tests.
