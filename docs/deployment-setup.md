# Private deployment setup

This project is intended to run as a private, personal research tool. Do not expose the backend publicly until authentication and access controls have been configured and tested.

## Architecture

- Netlify: Vite/React frontend (repository root uses `netlify.toml`).
- Azure Container Apps: containerized FastAPI backend (build context: `backend/`, Dockerfile: `backend/Dockerfile`).
- Neon: managed PostgreSQL database in the EU region.
- Provider credentials: backend-only environment secrets.

## 1. Neon connection string

In Neon Console, open the project and choose **Connect**. Select the application database and enable the pooled connection option. Copy the PostgreSQL connection URI.

Store it as the Azure Container App secret/environment variable named `DATABASE_URL`. Never add it to Git, Netlify, frontend variables, issue comments, or chat messages.

The application currently uses SQLAlchemy with psycopg2. Use a standard PostgreSQL URI beginning with `postgresql://` and retain `?sslmode=require` when supplied by Neon.

## 2. Azure Container Apps

Create a Container Apps environment in a region close to the Neon region (prefer West Europe if available in the subscription). Deploy from the GitHub repository using:

- Source repository: `giovix17/betting`
- Branch: `main` after this deployment preparation is merged
- Build context / app location: `backend`
- Dockerfile: `backend/Dockerfile`
- Ingress: external only if needed for Netlify connectivity; restrict ingress with authentication before using the app with real data.
- Target port: `8000`
- Minimum replicas: `0` for low-cost personal usage where supported.

Configure these backend environment variables/secrets:

| Name | Initial value |
|---|---|
| `DATABASE_URL` | Neon pooled PostgreSQL URI (secret) |
| `CORS_ORIGINS` | Exact Netlify site origin, without trailing slash |
| `DATA_MODE` | `DISABLED` initially |
| `FOOTBALL_DATA_API_KEY` | Football-data token (secret) |
| `ODDS_API_KEY` | ODSS token (secret) |
| `ODDS_API_BOOKMAKERS` | `sisal` |
| `ODDS_API_BASE_URL` | `https://odss-api.com` |
| `FOOTBALL_DATA_COMPETITIONS` | `SA,PL,BL1,PD,FL1,CL` |

Do not switch `DATA_MODE=LIVE` until database connectivity, provider access, quota and response freshness have been tested. Do not enable frequent scheduled odds polling on the limited ODSS plan.

## 3. Netlify frontend

Connect the same GitHub repository to Netlify. The root `netlify.toml` sets the frontend base directory, build command, publish directory, and SPA fallback.

After the backend is deployed, set this Netlify environment variable:

- `VITE_API_BASE_URL` = `https://YOUR-BACKEND-HOST/api`

Use the actual HTTPS origin assigned to the Container App. Trigger a new Netlify deploy after changing environment variables.

## 4. Validation sequence

1. Confirm backend startup and `/health`.
2. Confirm Neon tables are created and persistent across backend restarts.
3. Confirm CORS permits only the exact Netlify origin.
4. Verify the football-data provider separately.
5. Verify the ODSS feed with a single manual request and confirm Sisal is the returned bookmaker.
6. Confirm timestamps, stale flags, and snapshot persistence.
7. Keep scanner/ticket generation disabled until the historical evaluation and data coverage justify enabling research outputs.

## Important security and licensing notes

- Never commit secrets or put them in `VITE_*` variables.
- CORS is not authentication. Do not treat a CORS allowlist as protection for a public API.
- ODSS is a third-party aggregator, not an official Sisal API. Check the current plan terms; this deployment is for personal use only and must not redistribute quote data.
- No deployment is considered production-ready until authentication, rate limiting, database backup/recovery, and provider error handling have been checked.
