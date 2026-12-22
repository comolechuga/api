# Conventions

- All code, comments, docs and commit messages are in English.
- Commit directly to `main`; there are no pull requests. The `deploy` workflow is currently disabled in GitHub, so a push does not deploy. When it is enabled, CI deploys every push to `main`.
- Never run `terraform apply` or `destroy` locally. Only `terraform plan -var auth0_cli_login=true -var image=<image>` and read-only commands.
- The API contract lives in `comolechuga/platform` at `docs/contracts.md` (section 8). Change it there before changing an interface.
- Follow FastAPI's documented defaults (errors as `{"detail": ...}`, 422 for validation, Pydantic models with snake_case fields, dependencies with `Annotated`). The only deliberate deviation: a missing scope is 403, not 401.
- Run `uv run ruff format . && uv run ruff check . && uv run pytest` and `terraform fmt -recursive` before pushing.
