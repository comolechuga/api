# Conventions

- All code, comments, docs and commit messages are in English.
- Commit directly to `main`; there are no pull requests. CI deploys every push to `main`.
- Never run `terraform apply` or `destroy` locally. Only `terraform plan -var auth0_cli_login=true -var image=<image>` and read-only commands.
- The API contract lives in `comolechuga/platform` at `docs/contracts.md` (section 8). Change it there before changing an interface, and keep `src/openapi.ts` in sync with the routes.
- Run `npm run typecheck && npm test` and `terraform fmt -recursive` before pushing.
