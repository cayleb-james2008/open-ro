# Contributing to open-ro

Thanks for contributing to open-ro. We follow concise, review-friendly engineering practices inspired by [Google Engineering Practices](https://google.github.io/eng-practices/).

## Before You Start

- For non-trivial changes, open an issue first to align on scope and behavior.
- Keep pull requests small, focused on one logical change, and free of unrelated formatting churn.

## Development Workflow

1. Fork the repository and create a topic branch from `main` (`feat/...`, `fix/...`, `docs/...`).
2. Make minimal, well-tested changes matching existing project style and security boundaries.
3. For playbook, skill or script changes, run `python3 scripts/validate_pack.py`, `python3 scripts/vault_lint.py` and `pytest -q scripts tests`. For changes to the local app (`src/`, `frontend/`), run `cargo test -- --test-threads=1` and `npm --prefix frontend run check:ui` before opening a PR. For interface changes, also run `npm --prefix frontend run check:users` and `npm --prefix frontend run check:journeys`. The `check-ui` workflow runs on every pull request.
4. Use [Conventional Commits](https://www.conventionalcommits.org/) for commit and PR titles:
   - `feat(scope): add ...`
   - `fix(scope): resolve ...`
   - `docs: clarify ...`
   - `ci: pin workflow action SHAs`

## Pull Request Checklist

- Tests and linters pass locally with no skipped assertions.
- Public docs and examples match the implemented behavior.
- No secrets, credentials, `.env` files, or local machine paths are committed.
