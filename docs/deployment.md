# Deploy the clinic scheduler for free

Use Supabase for PostgreSQL and a Render Free Python web service for Django. Django serves the pages and WhiteNoise serves the collected static files from the same service.

## 1. Create the Supabase database

1. Sign in to Supabase. Open an organization on the **Free** plan and choose **New project**. Name the project, choose a region near the Render region you plan to use, and generate a strong database password. Save it in your password manager.
2. If the creation form offers the Data API, leave it disabled. You can also turn it off from the project's **Data API** integration after creation. Django uses a PostgreSQL connection for all database access. [Supabase Data API settings](https://supabase.com/docs/guides/api/securing-your-api#disable-the-data-api)
3. When the database is ready, click **Connect**, select **Session pooler**, and copy the PostgreSQL **URI** on port **5432**. Keep the pooler host and the username that includes the project reference. This endpoint works with IPv4. [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
4. Replace the password placeholder with the URL-encoded database password and set `sslmode=require`. You can encode the password in PowerShell using the following commands. Keep this shell open through the Render setup so you can reuse the URI.

   ```powershell
   $clinicPoolerTemplate = (Read-Host 'Paste the unedited Session pooler URI from Supabase Connect').Trim()
   if ($clinicPoolerTemplate -notmatch '\[(YOUR-DATABASE-PASSWORD|YOUR-PASSWORD)\]') {
       throw 'Copy the URI from Supabase with its original password placeholder still present.'
   }
   $clinicDbPassword = [System.Net.NetworkCredential]::new('', (Read-Host 'Supabase database password' -AsSecureString)).Password
   $clinicEncodedPassword = [Uri]::EscapeDataString($clinicDbPassword)
   $clinicPoolerUrl = $clinicPoolerTemplate -replace '\[(YOUR-DATABASE-PASSWORD|YOUR-PASSWORD)\]', $clinicEncodedPassword
   if ($clinicPoolerUrl -match '[?&]sslmode=') {
       $clinicPoolerUrl = $clinicPoolerUrl -replace '([?&])sslmode=[^&]*', '${1}sslmode=require'
   } elseif ($clinicPoolerUrl.Contains('?')) {
       $clinicPoolerUrl += '&sslmode=require'
   } else {
       $clinicPoolerUrl += '?sslmode=require'
   }
   Remove-Variable clinicDbPassword, clinicEncodedPassword, clinicPoolerTemplate
   ```

## 2. Apply migrations and seed from your computer

Render Free has no service shell or one-off jobs. Run these commands in PowerShell from the repository root, using the same Git commit you will deploy. This uses the remote database only for migrations and the one-time demo seed. [Render Free limitations](https://render.com/docs/free)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }

if (-not $clinicPoolerUrl) {
    $clinicPoolerUrl = [System.Net.NetworkCredential]::new('', (Read-Host 'Completed Supabase session-pooler URL' -AsSecureString)).Password
}
$env:DATABASE_URL = $clinicPoolerUrl
try {
    .\.venv\Scripts\python.exe manage.py migrate --noinput
    if ($LASTEXITCODE -ne 0) { throw 'Migration failed.' }
    .\.venv\Scripts\python.exe manage.py migrate --check
    if ($LASTEXITCODE -ne 0) { throw 'Migrations are pending.' }

    $env:CLINIC_DEMO_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'New disposable demo password (use a unique strong password)' -AsSecureString)).Password
    .\.venv\Scripts\python.exe manage.py seed_demo
    if ($LASTEXITCODE -ne 0) { throw 'Demo seed failed.' }
} finally {
    Remove-Item Env:DATABASE_URL, Env:CLINIC_DEMO_PASSWORD -ErrorAction SilentlyContinue
}
```

On a fresh database, the seed creates four ordinary login accounts with the same disposable demo password. Save that password for the reviewer. Existing demo accounts keep their current passwords. Seeded alert times are relative to the first successful run. If those requests have passed by review time, create two new requests through the normal availability and booking screens, one within 24 hours and one within the final hour.

New demo installations use these reviewer email addresses.

| Role | Email |
|---|---|
| Front desk | `demo-desk@example.com` |
| Ananya Rao, provider | `demo-provider-ananya.rao@example.com` |
| Arjun Mehta, provider | `demo-provider-arjun.mehta@example.com` |
| Neha Patel, provider | `demo-provider-neha.patel@example.com` |

Rerunning the seed against an earlier demo database updates the recognized synthetic identities in place, with the same passwords, appointments and audit records. The three provider login addresses change on that database when the seed runs. Verify those sign-ins before updating an existing reviewer handoff.

## 3. Create the Render web service

1. In Render, choose **New → Web Service**. Connect GitHub and select the [Clinic Appointment Scheduling repository](https://github.com/krishna2029/client-appointment-scheduling-).
2. Use branch `main`, leave **Root Directory** blank, select **Python** and select the **Free** instance type. Choose the region nearest the database. Set **Auto-Deploy** to **Off** so you can run migrations before any future release that needs them. [Render web service setup](https://render.com/docs/web-services)
3. Enter these values under the build and deploy settings.

   | Field | Value |
   |---|---|
   | Build Command | `bash build.sh` |
   | Start Command | `bash start.sh` |
   | Health Check Path | `/accounts/login/` |

4. In **Environment**, set the following before creating the service.

   | Key | Value |
   |---|---|
   | `PYTHON_VERSION` | `3.14.10` |
   | `DJANGO_DEBUG` | `0` |
   | `DJANGO_SECRET_KEY` | Generate it with the Django command below and keep the same value across redeploys. |
   | `DATABASE_URL` | Paste the same session-pooler URI you used locally, with `sslmode=require`. |

   Generate a key that passes Django's deployment checks and copy it without printing it.

   ```powershell
   .\.venv\Scripts\python.exe -B -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())" | Set-Clipboard
   ```

   Paste it into Render's `DJANGO_SECRET_KEY` field. If a build failed with `security.W009`, replace the previous key under **Environment**, then choose **Save, rebuild, and deploy**. [Render environment variable settings](https://render.com/docs/configure-environment-variables)

   To copy the completed URI without printing it, run `Set-Clipboard -Value $clinicPoolerUrl` in the same PowerShell session. Paste it into Render's `DATABASE_URL` field, then run `Set-Clipboard -Value ''` and `Remove-Variable clinicPoolerUrl`.

   Render supplies `PORT` and `RENDER_EXTERNAL_HOSTNAME`. Django automatically allows that hostname and trusts its HTTPS origin. For a custom domain, set `DJANGO_ALLOWED_HOSTS` to the hostname and `DJANGO_CSRF_TRUSTED_ORIGINS` to its full HTTPS origin. Separate multiple entries with commas. Keep the demo password in your password manager and the temporary seed shell. [Render environment variables](https://render.com/docs/environment-variables) [Render Python versions](https://render.com/docs/python-version)

5. Click **Deploy Web Service**. The build installs the requirements, runs Django deployment checks and collects static files. Startup checks for pending migrations before binding Gunicorn to Render's port. For later releases with schema changes, use the new commit locally, apply its migrations once from your workstation, then select **Manual Deploy → Deploy latest commit**. Coordinate downtime for migrations that are incompatible with the running version. Run the seed only when preparing demo records.

## 4. Verify the public application

1. Open the deploy event in **Events** and inspect its build and startup output. Expect a successful deployment check, static collection and Gunicorn startup. Use **Logs** for runtime HTTP errors. If startup reports pending migrations, run step 2's migration commands against the same pooler URI, then deploy again. [Render deploys](https://render.com/docs/deploys)
2. Open the HTTPS URL shown on the service overview in a private browser window. Render Free can sleep after 15 minutes without traffic, so allow time for the first request. Verify the login form loads and `/static/admin/css/base.css` returns CSS, then sign in as front desk and as a provider using the demo emails in [SUBMISSION.md](../SUBMISSION.md). Exercise a form POST, the dashboard and the calendar and confirm the provider sees only their authorized appointments.
3. Run the ten [end-to-end checks](plan.md#end-to-end-acceptance-checklist). Record the tested version, exact public URL, verified reviewer logins and observed cold-start behavior in [SUBMISSION.md](../SUBMISSION.md). Use only the disposable synthetic reviewer password for that handoff. Keep the Django signing key and database credentials private.

HSTS applies to the configured app host for one year. The production check explicitly silences Django's HSTS subdomain and preload suggestions. The Render proxy supplies the HTTPS protocol header, so Django recognizes hosted HTTPS requests when applying redirects, checking CSRF and setting secure cookies.

If startup reports a DNS error and the reported hostname contains password text or a bracket, rebuild the URI using step 1. The placeholder is replaced in full, including its brackets, and reserved characters in the password are percent-encoded. Run `manage.py migrate --check` against the rebuilt URI to verify the connection before replacing Render's `DATABASE_URL`. Share only logs with any credential fragments removed. [PostgreSQL connection URI format](https://www.postgresql.org/docs/current/libpq-connect.html#LIBPQ-CONNSTRING-URIS)
