# PostgreSQL integration tests

The database tests create and drop a uniquely named database using
`TEST_DATABASE_ADMIN_URL`. Run them only against an isolated PostgreSQL instance:
they require a role with `CREATEDB` and drop every database they create.

Do not point this variable at the development database or use the PostgreSQL
service in `docker-compose.yml`. That service attaches the persistent
`postgres_data` development volume. The procedure below uses a separately
named container, a randomly published loopback port, and a 512 MiB `tmpfs`;
it does not create or attach a Docker volume.

> Do not run the container startup commands until explicitly authorized. They
> start a new PostgreSQL container. Do not run `docker compose up` for this
> validation.

## Start an isolated instance (PowerShell)

Run these commands from the repository root in one PowerShell session. The
password is generated in memory and is not written to a file:

```powershell
$ErrorActionPreference = "Stop"
$container = "edutrack-pg-test-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
$bytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $rng.GetBytes($bytes)
} finally {
    $rng.Dispose()
}
$password = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')

docker run --detach `
  --name $container `
  --env "POSTGRES_USER=edutrack_test_admin" `
  --env "POSTGRES_PASSWORD=$password" `
  --env "POSTGRES_DB=postgres" `
  --tmpfs /var/lib/postgresql/data:rw,size=512m `
  --publish 127.0.0.1::5432 `
  postgres:16-alpine
if ($LASTEXITCODE -ne 0) { throw "Could not start the isolated PostgreSQL container." }

$ready = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    docker exec $container pg_isready -U edutrack_test_admin -d postgres *> $null
    if ($LASTEXITCODE -eq 0) {
        $ready = $true
        break
    }
    Start-Sleep -Seconds 2
}
if (-not $ready) { throw "The isolated PostgreSQL instance did not become ready." }

$publishedPort = docker port $container 5432/tcp
if ($LASTEXITCODE -ne 0) { throw "Could not determine the isolated PostgreSQL port." }
$port = [int]($publishedPort -replace '^.*:', '')
$encodedPassword = [Uri]::EscapeDataString($password)
$env:TEST_DATABASE_ADMIN_URL = "postgresql+psycopg://edutrack_test_admin:$encodedPassword@127.0.0.1:$port/postgres"
```

`TEST_DATABASE_ADMIN_URL` must be an SQLAlchemy Psycopg URL to the isolated
instance's `postgres` database. The test fixture creates a fresh
`edutrack_test_<random>` database for each test, migrates it, and drops only
that database in fixture cleanup. Do not set `DATABASE_URL` to the development
database for these tests.

## Run and verify

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_database.py -v -rs
```

Require all collected PostgreSQL tests to pass with no skips. In particular,
`test_initial_migration_round_trips_and_matches_models` upgrades to `head`,
checks the migration state, downgrades to `base`, and upgrades to `head` again.
`test_demo_seed_is_idempotent_and_uses_fictional_data` runs the seed twice and
checks record counts. Other tests exercise database constraints and deferred
integrity triggers. A skipped test is not a pass.

To run the complete validation suite, including Identity, Academic, Analytics,
ELT, and local gateway checks, use:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v -rs
```

The full suite also uses `TEST_DATABASE_ADMIN_URL` only for isolated temporary
databases. The local gateway health checks target the Compose gateway at
`http://localhost:8080`; do not point the PostgreSQL admin URL at the development
database.

The tests do not run the development Compose stack and do not touch
`postgres_data`. When finished, stop only the specifically named test container
to release its temporary storage and clear the session-only connection value:

```powershell
docker stop $container
Remove-Item Env:\TEST_DATABASE_ADMIN_URL
```

The stopped test container is intentionally not removed by these instructions.

## Concurrency behavior

Migration `0002_transactional_integrity` takes one transaction-scoped
PostgreSQL advisory lock in a `BEFORE STATEMENT` trigger for each evaluation
`INSERT`, `UPDATE`, or `DELETE`. Because the lock is held through commit, it
serializes evaluation writers before deferred weight checks acquire course
row locks. This prevents opposite-order multi-course writes, including writes
spread across several statements, from forming a lock cycle with each other.
The exact-100.00 checks remain deferred and unchanged. The trade-off is that
evaluation writes are serialized within the database, even when they affect
different courses.

The deferred weight check also updates the affected course row to create an
MVCC version. That version change is necessary: a `REPEATABLE READ` transaction
with an older snapshot then fails with `40001` instead of validating against a
stale total.

The domain helper `replace_course_evaluations` retries only PostgreSQL
`40P01` and `40001`, by rerunning the whole database transaction up to three
attempts by default, with 50 ms then 100 ms waits. Its `max_attempts` and
`retry_delay_seconds` keyword arguments can override those defaults; the
attempt limit is constrained to 1–5. It does not retry other database errors;
after the limit, the original error propagates. Callers using direct SQL
remain responsible for their own transaction retries. Deadlocks involving
unrelated locks already held before an evaluation write can still occur and
are not hidden by the trigger.
