# EduReach cloud pilot

Use a fresh staging project with synthetic contacts. This path leaves local Compose unchanged.
Before publishing, review the working tree and include the new migrations, application modules,
backend/scripts/preflight.py, backend/scripts/create_admin.py, backend/.dockerignore,
the three Railway files, netlify.toml and the database health workflow. Exclude local
environment files, exports, backups and dist archives. Review Git history for secrets.

## Provision services

1. Reserve a Netlify site name and a Railway API domain. Disable automatic deployment
   until configuration is complete. Use the repository root for Netlify configuration.
2. Create an empty Supabase project. Disable the Data API if unused before migrations
   so tables in public are accessible only through the intended database connections.
   Copy the **Session pooler** connection string on port 5432. Preserve the pooler
   username and host, URL-encode the password, use the postgresql+psycopg scheme
   and require TLS. Session pooling supports the campaign advisory locks.
3. Add private Redis in Railway with persistence and noeviction. Create three services
   from the same Git revision. Set Root Directory to /backend on each. Railway rejected
   custom config file paths for this project. Use the TOML files below as references
   for direct service settings. Configure Dockerfile, startup command and one replica
   on each service, plus the pre-deploy command and health check on the API.

| Service | Settings reference | Networking |
| --- | --- | --- |
| API | /backend/railway-api.toml | Public HTTPS, Railway supplies PORT |
| Worker | /backend/railway-worker.toml | Private |
| Beat | /backend/railway-beat.toml | Private, exactly one scheduler |

## Variables

Set these on all three Railway services. Replace every example value. Store private
values only in the service secret settings. Generate JWT and Fernet keys independently.
Preserve the existing Fernet key if migrating encrypted provider records.

```dotenv
APP_ENV=production
ALLOW_PUBLIC_REGISTRATION=false
DATABASE_URL=postgresql+psycopg://postgres.PROJECT:ENCODED_PASSWORD@POOLER_HOST:5432/postgres?sslmode=verify-full&sslrootcert=/app/supabase-ca.crt
REDIS_URL=${{Redis.REDIS_URL}}
TRUSTED_HOSTS=localhost,healthcheck.railway.app,API_HOST
CORS_ORIGINS=https://SITE.netlify.app
JWT_SECRET_KEY=REPLACE_WITH_RANDOM_SECRET
MSG91_CREDENTIALS_ENCRYPTION_KEY=REPLACE_WITH_FERNET_KEY
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=0
DELIVERY_THREADS=4
```

Use the actual Redis service name in the reference. API_HOST is a hostname without a scheme.
Mount persistent storage on the API at /app/storage/uploads. Supabase Storage is not configured.
Set only the public VITE_API_BASE_URL=https://API_HOST in Netlify for the application.
Use the exact production frontend origin in CORS_ORIGINS without a trailing slash.

## Start and verify

1. Deploy API first. Confirm preflight and migrations completed, then verify
   /health/ready returns HTTP 200 with healthy database and Redis checks.
   Run python -m scripts.create_admin interactively inside the API once for a new database.
2. Deploy the worker, then Beat. Disable service sleeping for background jobs.
   Stop the previous Beat before replacement to avoid overlap. Check usage and cost
   limits before leaving services running. Free credits may run out.
3. Deploy Netlify. Test a deep link, login and a synthetic import. Verify uploads
   persist across a restart. Test scheduling with a provider double before live sends.
4. On GitHub set the Actions variable EDUREACH_API_URL to the HTTPS API origin.
   Run EduReach database health manually on the default branch and check the result.
   Scheduled probes are best effort. Monitor Supabase pause warnings separately.
5. Before using real data, verify an independent encrypted backup and restore,
   review database grants and public routes, and test worker recovery and duplicate prevention.
   The Compose backup service does not automatically back up Supabase.

For local configuration checks run python -m unittest infrastructure.test_cloud
and npm --prefix frontend run build from the repository root.
