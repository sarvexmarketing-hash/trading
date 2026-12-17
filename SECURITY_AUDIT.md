# Security Audit & Hardening Report

## Implemented Controls

1. **Authentication & Password Hashing (`app/core/security.py`)**:
   - Passwords hashed with `bcrypt` (`rounds=12`).
   - Stateless `HS256` JWT access tokens with `exp` and `iat` claims (`PyJWT>=2.9.0`).
   - Protected routes (`/portfolio`, `/paper-trading/*`, `/backtests/run`, `/risk/analytics`, `/settings/risk`) enforce `get_current_user` HTTP Bearer validation (`401 Unauthorized` when missing/invalid).
2. **Role-Based Access Control (`app/api/deps.py`)**:
   - `require_role(...)` dependency supports `admin`, `analyst`, `trader`, `viewer` separation.
3. **Input Validation & Injection Prevention**:
   - Strict Pydantic v2 schemas with numeric bounds (`gt`, `ge`, `le`) and `EmailStr` validation.
   - SQLAlchemy parameterized ORM queries throughout (zero string-interpolated SQL).
4. **Rate Limiting (`app/core/rate_limit.py`)**:
   - Sliding-window per-IP rate limiter (`RATE_LIMIT_PER_MINUTE=120`) returning `429` with `X-RateLimit-*` headers.
5. **CORS & Secret Isolation (`app/main.py`, `app/core/config.py`)**:
   - Explicit allowed origins via `CORS_ORIGINS` (no wildcard `*` with credentials).
   - Zero secrets or API keys exposed in `frontend/` (`NEXT_PUBLIC_API_URL` only).
6. **Audit Trail (`app/core/audit.py`)**:
   - Records `USER_REGISTERED`, `USER_LOGIN`, `LOGIN_FAILED`, `PAPER_ORDER_FILLED`, `PAPER_ORDER_REJECTED`, and `RISK_SETTINGS_UPDATED` with IP address and structured metadata.
7. **Execution Safety**:
   - `ALLOW_LIVE_EXECUTION=false` hard-coded in default config; paper trading is completely isolated from live brokerage execution.

## Production Checklist Before Public Exposure

- Replace default `SECRET_KEY` in `.env` with `openssl rand -hex 32`.
- Enable TLS termination (HTTPS) at reverse proxy / Railway edge.
- Restrict `CORS_ORIGINS` strictly to production frontend origin(s).
- Enable PostgreSQL SSL (`sslmode=require`) and automated `pg_dump` backups.
