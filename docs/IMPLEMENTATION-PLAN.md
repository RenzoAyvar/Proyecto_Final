# Plan de implementación y validación

**Estado:** Planificación aprobada para preparar PR1; sistema no implementado. Límite de dos PR según SPEC-000.

## Preparación del repositorio independiente (solo procedimiento)

El repositorio remoto independiente ya existe en `https://github.com/RenzoAyvar/Proyecto_Final`. La existencia remota no implica que el entorno local actual esté preparado ni que Git haya sido inicializado en esta carpeta.

No ejecutar Git init, crear ramas, crear commits ni modificar el remoto durante la planificación. Cuando se autorice PR1, preparar o seleccionar una copia de trabajo independiente basada en ese remoto, sin mezclar archivos o historiales de otros proyectos. Mantener el `.gitignore` de EduTrack, revisar credenciales/temporales y verificar `git status` antes de cualquier modificación.

La rama por defecto, el flujo de PR y la identidad Git deben verificarse desde el repositorio autorizado después de recibir la autorización. No apuntar el remoto al repositorio padre ni copiar un `.git` ajeno. Las operaciones que cambien Git quedan fuera de esta corrección documental.

## Repositorio propuesto

```text
.
├── docs/                         # SPEC, arquitectura, contratos, datos, plan, costos
├── harness/                      # guía y pipeline Harness tras conocer identificadores
│   └── pipelines/
├── frontend/                     # React, TypeScript, Vite, Vitest
├── services/
│   ├── identity-service/          # FastAPI, Pytest, OpenAPI, Dockerfile
│   ├── academic-service/         # FastAPI, Pytest, OpenAPI, Dockerfile
│   └── analytics-service/        # FastAPI, Pytest, OpenAPI, Dockerfile
├── elt/                          # extracción, transformación, carga, pruebas
├── database/                     # migraciones y seed ficticio idempotente
├── deploy/
│   ├── compose/                   # ejecución local integrada con Docker Compose
│   └── kubernetes/
│       ├── base/                  # recursos comunes
│       └── overlays/{local,aws-demo}/ # diferencias explícitas por entorno
├── scripts/                      # validación local y utilidades reproducibles
├── .gitignore
└── README.md
```

Cada servicio tendrá Dockerfile propio porque se construye y despliega de forma independiente. Kubernetes tendrá `base` con Nginx Deployment/Service, Deployments y ClusterIP Services para APIs, StatefulSet PostgreSQL con PVC, ConfigMaps y probes. Secrets solo mediante mecanismo seguro documentado, sin valores reales. Overlay `aws-demo` mantiene acceso interno y port-forward; no declarar LoadBalancer. Jobs controlados para migración, seed/ELT solo si resultan necesarios. Compose reunirá frontend, Nginx, tres servicios y PostgreSQL para local.

## Secuencia sugerida para PR1

1. Congelar contratos, modelo y test cases con las decisiones cerradas: HS256/30 min, umbral 11, pesos 100 %, half up y permisos.
2. Inicializar estructura, README de desarrollo, convenciones y ejemplos `.env.example` sin secretos.
3. Implementar migraciones y seed ficticio repetible; validar restricciones.
4. Implementar Identity con JWT HS256 30 min, Argon2id y pruebas de login/claims/roles/expiración.
5. Implementar Academic con propiedad y autorización en backend; pruebas de rango, matrícula, evaluación, duplicados, asignación y datos propios/ajenos.
6. Implementar Analytics y cálculos deterministas desde datos PostgreSQL, pruebas de casos vacíos/denominadores y scopes admin/docente.
7. Implementar ELT con interfaz de destino local y S3, idempotencia, trazabilidad y pruebas offline.
8. Implementar frontend por rol, manejo de errores y Vitest.
9. Integrar Compose y ejecutar instrucciones desde entorno limpio.
10. Crear manifests/imagen y despliegue EKS solo después de aprobar cuenta, red, costo, acceso port-forward, almacenamiento PVC y plan de recuperación; documentar verificación y eliminación.
11. Configurar Harness CI y recopilar ejecución real; ejecutar pentest inicial OWASP ZAP y revisión manual con alcance documentado. Cerrar PR1 con evidencia y hallazgos.

## Entregas pequeñas y verificables de PR1

1. **E1 — Esqueleto local:** estructura de frontend/tres servicios y Compose con variables de ejemplo. Verificación: servicios y frontend arrancan.
2. **E2 — Migraciones y seed:** esquemas, desactivación, auditoría y constraints. Verificación: migración limpia y seed repetible.
3. **E3 — Identity:** login/me/logout, HS256 30 min, Argon2id y gestión/desactivación. Verificación: Pytest de auth/roles/expiración.
4. **E4 — Academic maestro:** CRUD/desactivación de estudiantes, cursos, periodos y evaluaciones. Verificación: admin autorizado y borrado protegido.
5. **E5 — Calificaciones:** nota, auditoría y permisos docente. Verificación: 0/20, unicidad, asignación/matrícula y corrección.
6. **E6 — Cálculo académico:** half up, pesos 100 %, faltantes y umbral 11. Verificación: casos conocidos.
7. **E7 — Analytics:** indicadores y visibilidad admin/docente. Verificación: reconciliación y vacíos.
8. **E8 — ELT:** extracción raw local, transformación y carga idempotente. Verificación: segunda ejecución sin duplicados.
9. **E9 — Frontend:** login, navegación por rol y vistas académicas. Verificación: Vitest/build.
10. **E10 — Integración local:** Nginx, Compose, base y servicios. Verificación: smoke test desde entorno limpio.
11. **E11 — CI:** Harness real con Pytest/Vitest/build/manifiestos/ZAP. Verificación: ejecución observada y artefactos.
12. **E12 — Preparación K8s:** manifiestos, PVC 5 GiB, backup/restauración documentados. Verificación: lint sin provisión AWS.

## Harness CI propuesto

Pipeline PR sin secretos/AWS por defecto: checkout → validación de documentación/estructura → Pytest por servicio y ELT → pruebas de integración con PostgreSQL de CI → Vitest → build frontend → build de imágenes sin publicar → validación de manifests Kubernetes → reporte y publicación de resultados como artefactos. Configurar triggers para PR y branch protection/status check en Harness/Git provider. Publicar a ECR y desplegar EKS requieren etapa posterior aprobada, rol IAM mínimo, control de costo y credenciales protegidas.

### Ejecución de criterios por SPEC en Harness

- **SPEC-000 (fundación):** validar presencia/referencias de documentos, revisión de cambios de alcance/secretos, consistencia de configuración y lint/parse de Compose/manifiestos cuando existan; ejecutar pruebas de construcción. Este gate no crea AWS. Evidencia: commit, salida de cada step y artefactos de validación.
- **SPEC-001 / Identity:** job pytest dedicado al login válido/inválido, hash Argon2id, claims/expiración 30 min, rutas protegidas y denegaciones por rol. Al no haber refresh tokens, probar ausencia de endpoint de refresh. No afirmar revocación logout; documentar descarte cliente y expiración residual.
- **SPEC-001 / Academic:** pytest de CRUD autorizado, nota 0/20, límites inválidos, aislamiento estudiante, curso asignado/no asignado y uniqueness matrícula+evaluación; integración con PostgreSQL de CI.
- **SPEC-001 / Analytics:** pytest contra dataset sintético persistido: promedio, aprobado en threshold y reprobado debajo, tasas, filtros de rol, periodo sin notas y reconciliación fuente/agregado.
- **SPEC-001 / Frontend:** Vitest para login, navegación por rol, indicadores y errores; build Vite.
- **SPEC-001 / ELT:** ejecución offline/local con fixture o PostgreSQL CI, verificar raw local en modo local, transformación, carga a PostgreSQL e idempotencia por segunda corrida. Harness PR no escribe en S3.
- **Seguridad:** pruebas automatizadas de auth/permisos cada PR. Harness levanta entorno Compose efímero, espera readiness y ejecuta ZAP baseline/pasivo contra Nginx local; guarda reporte como artefacto y baja Compose incluso si falla. Fijar versión de imagen ZAP al implementar pipeline. El escaneo activo y pentest inicial/retest se ejecutan con alcance acordado y evidencia controlada, nunca contra producción.
- **EKS/S3:** PR pipeline solo valida manifiestos/contrato de jobs y la lógica del adaptador S3 con mocks/localstack-like service solo si su uso se aprueba (no añadir servicio sin decisión). No crea clúster, bucket o ECR. Smoke test real es manual/etapa separada tras aprobación de AWS.

Los nombres de steps, runtimes y YAML final dependen del Harness real. Mantener jobs con resultados visibles por SPEC y no ocultar fallas con `allow failure`.

No se crea YAML de pipeline con organization/project/pipeline identifiers, conectores, delegate selectors ni credenciales inventadas. Ver `harness/README.md`.

### Configuración manual Harness

- Crear/seleccionar cuenta, organization y project; enlazar repositorio y definir trigger/evento de PR y rama base.
- Instalar/registrar delegate en entorno aprobado si el runner no soporta las tareas requeridas; mantenerlo sin exposición pública innecesaria.
- Configurar imágenes/versión de ejecución para Python y Node, o container build service; definir recursos y cachés.
- Para futuras etapas AWS: conector AWS mediante rol federado/credencial aprobada, región, acceso ECR/EKS/S3 estrictamente mínimo; no poner keys en YAML.
- Definir secretos/variables protegidas y enmascaradas, policy de retención de logs/artefactos y status check obligatorio de PR.
- Probar el pipeline con PR de prueba y guardar evidencia de ejecución, versión de steps y logs sanitizados.

## PR2

Corregir únicamente hallazgos confirmados de PR1; añadir pruebas de regresión; repetir las pruebas afectadas, análisis ZAP y revisión manual relevante; documentar matriz hallazgo → corrección → evidencia y riesgos aceptados. PR2 cierra el alcance; no crear PR3.

## Estrategia de pruebas y evidencias

| Capa | PR1 | Evidencia revisable |
|---|---|---|
| Unitarias backend/ELT | Pytest para validación, permisos, cálculos y transformación/idempotencia | salida del comando, conteo/resultados y commit |
| Integración API/DB | rutas, persistencia, límites de rol y filtros propiedad con DB de prueba local | logs sanitizados, casos y resultado |
| Frontend | Vitest para render, login/nav por rol, métricas y errores | salida Vitest y build Vite |
| ELT local | dataset sintético, salida raw local, resultados analíticos, segunda corrida sin duplicados | dataset versionado ficticio, comando, diff/conteos |
| Contenedores/K8s | build; validar manifiestos y despliegue si autorizado | logs de build, versión de validador y `kubectl` observado |
| Seguridad | controles de autorización; ZAP y revisión manual de alcance acordado | configuración/fecha/herramienta, hallazgos con severidad y evidencia redactada |
| CI | ejecuciones Harness por commit/PR | URL/ID reales y logs sanitizados, una vez disponibles |

Ninguna fila se reporta como aprobada antes de ejecutar. En fase actual no hay pruebas de aplicación que correr.

## ELT local y luego S3

Pipeline Python invocable manualmente. Local: extraer de PostgreSQL Compose, guardar CSV/JSON raw local ignorado, validar/transformar y cargar agregados en PostgreSQL. AWS: extraer el modelo académico, escribir objetos raw en prefijo S3 particionado por fecha/run, transformar y cargar resultados en PostgreSQL dentro de EKS. Usar ID de corrida, checksum y transacción/upsert para impedir duplicados; retención/versioning y política de reproceso se deciden antes de despliegue. No incluir credenciales AWS en Compose ni Harness PR pipeline. No añadir servicio ETL administrado, catálogo, orquestador o scheduler.

## Secuencia de gate AWS

Inventario y cálculo de costos → aprobación de topología/presupuesto → credenciales/roles por configuración manual → plan de despliegue y cleanup revisado → creación manual/automatizada autorizada en una tarea posterior. Esta tarea no ejecuta ningún paso de aprovisionamiento.

## Dependencias y comandos locales iniciales

Dependencias previstas: Git solo después de aprobación, Docker Desktop/Engine, Docker Compose, Python 3.12+, Node.js LTS, npm, PostgreSQL cliente (`pg_dump`, `pg_restore`), Pytest, FastAPI/SQLAlchemy/Uvicorn, React/Vite/Vitest y Argon2id compatible.

Comandos que podrán ejecutarse una vez exista el proyecto:

```powershell
docker compose up --build
docker compose down
pytest
npm test
npm run build
docker compose exec postgres pg_dump --format=custom --file=/backup/edutrack.dump edutrack
docker compose exec postgres pg_restore --clean --if-exists --dbname=edutrack /backup/edutrack.dump
```

No instalar dependencias ni ejecutar estas herramientas hasta aprobar PR1. No hay infraestructura creada ni se requiere AWS para desarrollo local.
