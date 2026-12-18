# EduTrack

## Propósito

Entorno local de fundación para EduTrack. Esta fase prepara contenedores y salud básica; no implementa autenticación, reglas académicas ni infraestructura AWS.

## Requisitos locales

- Docker Desktop o Docker Engine.
- Docker Compose v2.
- Python 3.12+ para ejecutar las pruebas de integración opcionales.
- Node.js 24 LTS para ejecutar el frontend fuera de Docker (rango admitido: `>=24 <25`; Vitest 4 requiere Node.js 22.12 o superior).

## Inicio

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

El `.env` de ejemplo contiene valores locales no secretos. Cambiar las variables solo afecta PostgreSQL y el secreto local de desarrollo.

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

Las pruebas requieren que el gateway esté disponible en `http://localhost:8080`.

## Frontend local sin Docker

```powershell
cd frontend
npm ci
npm run dev
npm run build
npm test
```
