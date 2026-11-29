# Documentation UI assets

Served by the API itself instead of a CDN, so no third-party script runs on
`api.comolechuga.cl`, where Swagger UI holds the user's access token (see
"Custom Docs UI Static Assets" in the FastAPI docs).

| File | Package | npm integrity (tarball) |
|---|---|---|
| `swagger-ui-bundle.js`, `swagger-ui.css` | `swagger-ui-dist@5.35.0` | `sha512` verified against the npm registry on 2026-11-29 |
| `redoc.standalone.js` | `redoc@2.5.4` | `sha512` verified against the npm registry on 2026-11-29 |
| `favicon.png` | `web/public/favicon-32.png` | — |

To upgrade, download the package tarball from the npm registry, check its
`dist.integrity`, and copy the same files. The license files sit next to them.
