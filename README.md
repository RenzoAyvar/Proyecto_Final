# EduTrack

## Propósito

Entorno local del MVP de EduTrack. Identity administra autenticación y cuentas,
Academic expone la gestión académica protegida y Analytics calcula indicadores
persistidos. El proyecto mantiene datos ficticios y no crea infraestructura AWS.

## Requisitos locales

- Docker Desktop o Docker Engine.
- Docker Compose v2.
- Python 3.12+ para ejecutar las pruebas de integración opcionales.
- Node.js 24 LTS para ejecutar el frontend fuera de Docker (rango admitido: `>=24 <25`; Vitest 4 requiere Node.js 22.12 o superior).

## Inicio

```powershell
Copy-Item .env.example .env
$secretBytes = New-Object byte[] 48
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try { $rng.GetBytes($secretBytes) } finally { $rng.Dispose() }
$env:JWT_SECRET = [Convert]::ToBase64String($secretBytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
docker compose up --build -d
docker compose ps
```

El secreto JWT se genera en memoria para esta sesión y no se almacena en Git ni
en `.env`. Identity no inicia sin `JWT_SECRET` externo de al menos 32 bytes.
Para crear el primer administrador de forma interactiva (la contraseña no se
muestra ni se guarda en un archivo):

```powershell
docker compose exec identity python -m app.bootstrap_admin
```

Acceso:

- Aplicación y gateway: `http://localhost:8080`
- Health del gateway: `http://localhost:8080/healthz`
- Health Identity: `http://localhost:8080/healthz/identity`
- Health Academic: `http://localhost:8080/healthz/academic`
- Health Analytics: `http://localhost:8080/healthz/analytics`
- PostgreSQL: `localhost:5432`

## Detener

```powershell
docker compose down
```

Para eliminar también el volumen local de PostgreSQL:

```powershell
docker compose down -v
```

## Pruebas

Con el entorno levantado:

```powershell
python -m pip install -r tests/requirements.txt
python -m pytest tests -v
```

Las pruebas PostgreSQL de Identity y Fase 2 requieren `TEST_DATABASE_ADMIN_URL`
dirigida a una instancia aislada; consulta
[pruebas PostgreSQL aisladas](./docs/POSTGRES-TESTING.md). Las pruebas
`test_local_health.py` requieren el gateway en `http://localhost:8080`.

## Migraciones y datos de demostración

Al ejecutar `docker compose up --build`, el servicio de una sola ejecución `db-migrate`
aplica las migraciones Alembic y carga datos ficticios idempotentes antes de iniciar
Identity y Academic. También se puede ejecutar manualmente desde la raíz:

```powershell
python -m pip install -r database/requirements.txt
$env:DATABASE_URL = "postgresql+psycopg://<usuario>:<password>@localhost:5432/<base>"
alembic -c database/alembic.ini upgrade head
python -m database.seed
```

Para las pruebas de migración e integridad PostgreSQL, sigue el procedimiento de
[pruebas PostgreSQL aisladas](./docs/POSTGRES-TESTING.md). No apuntes
`TEST_DATABASE_ADMIN_URL` al PostgreSQL de desarrollo: las pruebas crean y eliminan
bases temporales y deben ejecutarse contra una instancia aislada.

El estado y las limitaciones de cierre de PR1 están en el
[informe de validación](./docs/PR1-VALIDATION.md), con la
[evidencia de pentesting manual](./docs/security/pr1/manual-results.md) y la
[revisión estática Kubernetes](./docs/security/pr1/kubernetes-validation.md).

## Frontend local sin Docker

```powershell
cd frontend
npm ci
npm run dev
npm run build
npm test
```
