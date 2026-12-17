# ThirdEye Backend — Setup, Authentication & Administrator Bootstrap

## 1. Local Environment Variables (`backend/.env`)

Ensure `backend/.env` exists (never commit `.env` to Git) and configure your secrets based on [`.env.example`](.env.example):

1. Generate a strong `JWT_SECRET_KEY` (at least 32 characters) in PowerShell:

```powershell
cd D:\Projects\ThirdEye\backend
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

2. Add the generated secret and desired token lifetimes to `backend/.env`:

```env
JWT_SECRET_KEY=<paste-generated-secret-here>
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_HOURS=12
REFRESH_TOKEN_REMEMBER_ME_DAYS=14
REFRESH_TOKEN_PEPPER=
```

> Never commit or echo `JWT_SECRET_KEY`, `DATABASE_URL`, or `MIGRATION_DATABASE_URL` in logs or repository files.

---

## 2. Initial Administrator & RBAC Bootstrap

The backend **never** auto-seeds default users during FastAPI startup and exposes **no** public registration or bootstrap API route.

After database migrations (`f55e83540c19`, `e615e2f5af07`) and role-separation scripts are applied, run the interactive bootstrap command manually from `D:\Projects\ThirdEye\backend`:

```powershell
cd D:\Projects\ThirdEye\backend
.\.venv\Scripts\python.exe -m scripts.bootstrap_admin
```

You will be prompted interactively for:
- Administrator Full Name
- Official Email
- Department
- Password (hidden input; minimum 12 chars with uppercase, lowercase, digit, and symbol)
- Confirm Password (hidden input)

### Optional Flags & Controlled Elevated Setup

- **Sync RBAC role & permissions only (idempotent, no user created):**

```powershell
.\.venv\Scripts\python.exe -m scripts.bootstrap_admin --sync-rbac-only
```

- **Controlled setup using the `thirdeye_migrator` role (if runtime DML privileges are ever restricted further):**
  By default, the script connects using `DATABASE_URL` (`thirdeye_app`), which already holds `SELECT, INSERT, UPDATE` on `roles`, `permissions`, `role_permissions`, `users`, and `user_roles` plus `SELECT, INSERT` on `audit_logs`. If `thirdeye_app` lacks write access to RBAC tables in a locked-down environment, **do not grant extra privileges to `thirdeye_app`** — instead run the bootstrap once under `MIGRATION_DATABASE_URL` (`thirdeye_migrator`):

```powershell
.\.venv\Scripts\python.exe -m scripts.bootstrap_admin --db-role migrator
```

---

## 3. Running the FastAPI Server & Verification

```powershell
cd D:\Projects\ThirdEye\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Run tests without touching PostgreSQL:

```powershell
cd D:\Projects\ThirdEye\backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
