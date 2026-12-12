# Render deployment setup (private personal instance)

The deployment is split into two Render services and one managed database:

- **Render Static Site**: React/Vite frontend, root directory `frontend`.
- **Render Web Service**: FastAPI backend, Docker root directory `backend`, health check `/health`.
- **Neon**: PostgreSQL database. Keep Neon; do not use Render's temporary free PostgreSQL for persistent project data.

The backend is private at the application layer. Do not deploy it with missing authentication secrets or expose provider credentials in frontend variables.

## 1. Create the backend Web Service

In Render, choose **New → Web Service**, connect `giovix17/betting`, and select the validated `main` branch after merging the deployment configuration.

Configure:

| Setting | Value |
|---|---|
| Name | `betting-api` |
| Runtime | Docker |
| Root Directory | `backend` |
| Dockerfile Path | `Dockerfile` |
| Region | Frankfurt (or the closest available EU region) |
| Instance | Free for initial personal testing |
| Health Check Path | `/health` |

The container binds to `0.0.0.0` and uses Render's injected `PORT`. The service must use Neon PostgreSQL in production; Render's local filesystem is ephemeral.

### Backend environment variables

Set these in Render → backend service → Environment. Never commit their values or send them in chat.

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATA_MODE` | `DISABLED` |
| `DATABASE_URL` | Neon pooled PostgreSQL connection URI (secret) |
| `APP_LOGIN_PASSWORD` | A unique password of at least 16 characters for your private login (secret) |
| `SESSION_SECRET` | Random secret of at least 32 characters (secret) |
| `FRONTEND_ORIGIN` | Exact public HTTPS origin of the Render Static Site, no trailing slash |
| `CORS_ORIGINS` | Same exact frontend origin, no trailing slash |
| `FOOTBALL_DATA_API_KEY` | Optional provider token (secret; leave unset initially) |
| `ODDS_API_KEY` | Optional ODSS provider token (secret; leave unset initially) |
| `ODDS_API_BOOKMAKERS` | `sisal` |
| `ODDS_API_BASE_URL` | `https://odss-api.com` |
| `FOOTBALL_DATA_COMPETITIONS` | `SA,PL,BL1,PD,FL1,CL` |

Generate `SESSION_SECRET` locally with a cryptographically secure generator, for example:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The password and session secret are different values. The login password must be at least 16 characters. Store both only in Render's secret environment settings.

## 2. Create the frontend Static Site

Choose **New → Static Site**, connect the same repository and branch.

| Setting | Value |
|---|---|
| Name | `betting-dashboard` |
| Root Directory | `frontend` |
| Build Command | `npm ci && npm run build` |
| Publish Directory | `dist` |

Add the frontend environment variable:

- `VITE_API_BASE_URL` = `https://YOUR-BACKEND.onrender.com/api`

Use the actual backend URL assigned by Render. Redeploy the Static Site after changing this variable.

After the Static Site is created, copy its exact HTTPS origin into both `FRONTEND_ORIGIN` and `CORS_ORIGINS` on the backend, then redeploy the backend.

## 3. Authentication and security behaviour

- All `/api/*` endpoints require a signed, HTTP-only session cookie.
- `POST /auth/login` checks the configured password and exact frontend Origin.
- `POST /auth/logout` clears the cookie; `GET /auth/me` validates the session.
- Login is throttled after five failed attempts per client IP in a rolling 15-minute window. This process-local limiter must be complemented by edge/WAF rate limiting if multiple backend instances are used.
- State-changing requests, including logout, require the exact configured Origin.
- Responses include clickjacking, MIME-sniffing, referrer and permissions protections; API/auth responses are not cacheable.
- `/ready` checks database connectivity; `/health` remains a lightweight liveness check.
- Production cookies are Secure, HttpOnly, SameSite=None, and expire after seven days.
- State-changing API requests require the configured frontend Origin.
- API documentation routes are disabled in production.
- Production startup refuses SQLite, because Render's container filesystem is ephemeral.

This is single-user application authentication, not a substitute for a full identity provider or multi-user account system. Use a unique password and do not share the backend URL as a public API.

## 4. Validation sequence

1. Confirm backend deployment succeeds and `/health` reports `authentication_configured: true`.
2. Confirm `GET /api/historical/summary` returns 401 without a session.
3. Open the Static Site and sign in with the password configured on the backend.
4. Confirm the dashboard loads and the historical summary request is authenticated.
5. Confirm an incorrect password is rejected.
6. Confirm `DATA_MODE=DISABLED` remains in effect until providers, quota, freshness and database persistence have been tested.
7. Only then add provider tokens as backend-only secrets and test each provider with a single manual request.

## 5. Cost and operational notes

- Render Free Web Services sleep after inactivity and can take time to wake. They are suitable for initial personal testing, not guaranteed always-on availability.
- Keep the database on Neon. Do not store user data or SQLite files on the Render service filesystem.
- Check current Render and Neon free-tier limits before relying on them. A free plan can have usage limits and service interruptions.
- ODSS is a third-party odds aggregator, not an official Sisal API. Check the current plan terms and quota; do not redistribute odds data.
- Keep the scanner and ticket generation disabled until data quality and out-of-sample validation justify enabling research outputs.
