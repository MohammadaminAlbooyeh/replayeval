# Changelog

## [0.0.2] - 2026-12-26

- `max_cost_increase` and `max_latency_increase` fail a run that got too expensive or slow
- GitHub Action and workflows use `actions/checkout@v7` and `actions/setup-python@v7` (Node 24)

## [0.0.1] - 2026-12-26

First release.

- `@case` and `expect()` with text, pattern, structured output, latency, cost and judge checks
- Anthropic and OpenAI judges
- `replayeval init`, `run`, `baseline`, `models` and `history`, with repeats and concurrency
- Baseline comparison, with Markdown and HTML reports
- Known failures, case timeouts and rate limit retries
- Anthropic and OpenAI token tracking, and judge cost
- Datasets, conversations, baseline similarity, retrieval and tool call checks
- FastAPI request recording with masking, sampling and size limits
- GitHub Action
