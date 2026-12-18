# Harness CI — estructura inicial

Este directorio reserva espacio para la configuración de Harness. En esta fase no se añade un pipeline YAML: no hay account/org/project/pipeline identifiers, conexión Git, delegate/runner, conectores, credenciales o región reales. Completar esos campos inventando valores produciría configuración inválida o engañosa.

## Diseño del pipeline PR

Orden propuesto: checkout → gates documentales SPEC-000 → Pytest de Identity → Pytest de Academic → Pytest de Analytics → Pytest ELT → integración PostgreSQL → Vitest → build frontend → build de imágenes sin publicar → validación de Compose/manifiestos → entorno Compose efímero → espera de readiness → ZAP baseline/pasivo contra Nginx local → teardown Compose → resumen de evidencia. Cada suite presenta su propio resultado. En PR se utiliza PostgreSQL efímero local al runner; no se escribe en AWS. Publicar a ECR o desplegar EKS requiere etapa posterior, permisos y aprobación.

## Preparación manual requerida

Consultar [plan de implementación](../docs/IMPLEMENTATION-PLAN.md#harness-ci-propuesto) para lista de configuración: cuenta/proyecto, conexión Git y triggers, delegate/runner, versiones/runtime, status check, secretos protegidos y conector AWS federado si se autoriza publicar/desplegar.

## Criterios de pruebas por SPEC

- SPEC-000: documentación y estructura, control de secretos, configuración Compose/manifiestos, lint/build. Este gate no aprovisiona.
- SPEC-001 Identity: login y Argon2id, claims y expiración de JWT, permisos, rutas con token ausente/vencido/alterado, no refresh.
- SPEC-001 Academic: permisos por rol, asignaciones, matrícula, rango 0–20, aislamiento estudiante, unicidad matrícula+evaluación.
- SPEC-001 Analytics: cálculos desde PostgreSQL, threshold inicial 11, scope admin/docente y periodo vacío.
- SPEC-001 frontend: Vitest de login/vistas por rol/indicadores/errores y build Vite.
- SPEC-001 ELT: extracción sintética desde Postgres de CI, raw local, transformación/carga e idempotencia. Pruebas de integración con S3 real quedan fuera del PR CI sin una etapa AWS aprobada.
- SPEC-000/001 seguridad: pruebas backend de autenticación/autorización y ZAP baseline/pasivo contra Compose local en cada PR; pentest/escaneo activo se separan como validación controlada de PR1 y retest de PR2.

Harness debe fallar el pipeline ante suite fallida y conservar logs/resultados sanitizados ligados al commit. No hay evidencia de ejecución hasta tener Harness configurado y observar una corrida real.

Cuando Harness esté disponible, registrar pipeline YAML exportado desde la cuenta como fuente de verdad y documentar identificadores reales no secretos. Nunca guardar tokens, claves AWS ni contraseñas en este directorio.
