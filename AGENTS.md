# Repository Guidelines

## Project Structure & Module Organization
`trae_agent/` contains the CLI (`cli.py`), agent runtime, tool adapters, and utilities that ship in the wheel. `saga_planner/` implements the task planner models, while `docs/` holds design notes, tool references, and roadmap material. Tests live in `tests/` and mirror package layouts (`agent/`, `tools/`, `utils/`). Benchmark and replay assets are stored under `evaluation/` and `trajectories/`. Configuration examples (`trae_config.yaml.example`, `trae_config.json.example`) sit at the root.

## Build, Test, and Development Commands
Run `make install-dev` to create the uv-managed virtualenv and install all extras, or use `uv sync --all-extras` inside an existing environment. Format and lint with `make fix-format` (wraps `ruff format` and `ruff check --fix`). Use `make test` or `make uv-test` to execute pytest with provider integration tests skipped; unset `SKIP_OLLAMA_TEST`, `SKIP_OPENROUTER_TEST`, and `SKIP_GOOGLE_TEST` to exercise remote providers. The CLI can be exercised locally via `uv run trae-cli interactive` or `uv run trae-cli run "<task>"`.

## Coding Style & Naming Conventions
Target Python 3.12+. Keep imports sorted and code formatted with Ruff (line length 100). Follow PEP 8, prefer descriptive snake_case for functions and variables, PascalCase for classes, and constant-style UPPER_SNAKE for environment keys. Retain type hints and docstrings on public entry points. Commit hook users should run `uv run pre-commit run --all-files` before pushing.

## Testing Guidelines
Pytest is configured in `pyproject.toml` with `tests/` as the root and markers `unit`, `integration`, and `slow`. Name new test modules `test_<module>.py` and co-locate fixtures beside the code under test. Request coverage reports with `uv run pytest --cov=trae_agent --cov-report=term-missing`. When adding provider-dependent scenarios, document required environment variables and guard tests with `pytest.mark.skipif` so default CI remains green.

## Commit & Pull Request Guidelines
Git history favors short, typed subjects such as `fix: guard docker cleanup (#286)` or `doc: update bug template (#321)`. Write imperative summaries, reference related issues or PR numbers in parentheses, and avoid bundling unrelated changes. Each PR should include a concise description, passing CI, updated docs or examples when behavior changes, and screenshots or transcripts for UX-impacting work. Link to planning issues in the body and confirm tests plus linting in the checklist.

## Configuration & Secrets
Copy `trae_config.yaml.example` to `trae_config.yaml` for local secrets; the file is git-ignored, so never commit API keys. Prefer environment variables for sensitive overrides (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, etc.) and note provider-specific `base_url` values in PR descriptions when they change defaults.
