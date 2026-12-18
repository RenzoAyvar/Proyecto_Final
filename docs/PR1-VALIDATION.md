# Informe de cierre de validación PR1

**Fecha:** 2026-12-18  
**Rama:** `feature/pr1-foundation-local`  
**Alcance:** validación local, base PostgreSQL aislada, pentest manual controlado,
Kubernetes estático. No se creó infraestructura AWS.

## Resultados

| Área | Resultado y evidencia |
|---|---|
| PostgreSQL / suite backend | `pytest tests -q -rs`: **46 passed, 0 failed, 0 skipped**, código 0, 11.67 s. La conexión apuntó al contenedor dedicado `edutrack-pr1-pg-276e94a6`, expuesto solo en loopback y con `/var/lib/postgresql/data` en tmpfs de 512 MiB. El fixture crea una base aleatoria, ejecuta Alembic hasta `head` y elimina solo esa base temporal. |
| Las 32 pruebas PostgreSQL omitidas previamente | Se ejecutó el subconjunto `tests/test_database.py tests/test_identity.py`: **34 passed**, código 0; de ellas, **32 eran las previamente omitidas por falta de `TEST_DATABASE_ADMIN_URL`**. La suite completa también pasó con cero skips. |
| Advertencia Python | Una advertencia deprecada de Starlette/AnyIO: `anyio.abc.BlockingPortal`; no afecta el resultado. |
| Academic / Analytics | Las pruebas de integración usan PostgreSQL real aislado y verifican autenticación, roles, creación y lectura persistida, restricciones, 409/422/404, filtros, paginación, resultados vacíos e indicadores. Véanse [test_academic_service.py](../tests/test_academic_service.py) y [test_analytics_service.py](../tests/test_analytics_service.py). |
| Frontend | `npm.cmd test`: 1 test passed, código 0. `npm.cmd run build`: TypeScript y Vite completaron, código 0. Browser E2E no ejecutado; la UI actual es una página estática sin flujos interactivos. |
| Docker Compose | `docker compose config --quiet`: aprobado con un `JWT_SECRET` marcador solo para validación de configuración. No se usó ese valor como secreto de runtime. |
| Nginx | `nginx -t` dentro del gateway aislado: sintaxis correcta. |
| Pentest manual | Solicitudes locales con resultados 401, 403, 422 y 429. Evidencia y hallazgos en [manual-results.md](./security/pr1/manual-results.md). |
| Kubernetes | PyYAML parseó 4 archivos / 16 recursos. Revisión estática de namespace, selectores, puertos, env refs, probes, recursos, PVC, Services e imágenes. Sin clúster/contexto Kubernetes; no se creó AWS. Evidencia en [kubernetes-validation.md](./security/pr1/kubernetes-validation.md). |
| ZAP | No instalado ni ejecutado; no es requisito. Se conserva pentest manual y documentación de evidencias. |

### Estado de la última edición de tests

Después de la ejecución verde se añadieron aserciones de autenticación,
restricciones de rol, paginación y filtros. Se intentó repetir la suite después
de esa edición, pero la ejecución fue rechazada y no se reintentó. Por tanto, el
resultado de 46 pruebas verdes corresponde al estado inmediatamente anterior a
esas aserciones añadidas; el árbol final requiere repetir `pytest tests -q -rs`
antes de declarar la validación final aprobada.

Comando de repetición, desde la raíz y con el PostgreSQL de pruebas aislado:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q -rs
```

Configurar `TEST_DATABASE_ADMIN_URL` solo con el contenedor temporal de pruebas,
nunca con el volumen o puerto PostgreSQL de desarrollo. Las llamadas de
`test_local_health.py` consultan health checks del gateway local en `:8080` y
no escriben datos.

## Pentest manual y hallazgos

- **HIGH, corregido y retesteado:** un docente podía consultar calificaciones
  de un curso ajeno; luego del arreglo, la solicitud devuelve 403.
- **HIGH, pendiente:** el alcance de lectura de cursos, periodos, matrículas,
  evaluaciones y Analytics para docentes/estudiantes presenta discrepancias
  respecto al contrato. La evidencia disponible es revisión de implementación;
  el retest manual con cuentas de dos roles queda pendiente.
- **MEDIUM, pendiente:** el PostgreSQL del Compose de pentest se publicó en
  `0.0.0.0:55432`; limitar el bind a loopback o retirar el puerto host.
- **LOW, pendiente:** faltan CSP, `X-Frame-Options` y `X-Content-Type-Options`;
  `/healthz` mostró valores `Content-Type` duplicados/discordantes.

Las entradas se conservan para seguimiento en PR2; solo se reporta mitigado el
hallazgo de calificaciones con su retest. La prueba SQLi fue acotada al
parámetro UUID y no sustituye una auditoría de todas las consultas. Sin
credenciales reales ni pruebas contra servicios externos.

## Alcance funcional pendiente

La API implementada es de lectura/creación en Academic: no hay rutas de
actualización o borrado (`PUT`, `PATCH`, `DELETE`), ni están implementados todos
los endpoints del contrato inicial (por ejemplo, passing threshold e historial
del estudiante). Analytics implementa `/summary`, `/distribution`, `/by-course`,
`/by-period` y `/evolution`; los nombres del contrato inicial difieren. Estos
gaps están documentados y no se consideran CRUD completo.

## Kubernetes: verificaciones no ejecutadas

La admisión del API server, StorageClass/EBS CSI, bind y persistencia real del
PVC, autorización ECR, scheduling, ejecución del Job y probes/Services requieren
un clúster aprobado. No se verificaron en este entorno.

## Estado de Git

- Rama de trabajo: `feature/pr1-foundation-local`.
- Hay cambios tracked y archivos nuevos relacionados con PR1; no se hizo
  commit, push, merge ni Pull Request.
- `edutrack-eks.yaml` permaneció sin seguimiento y no se modificó.
- Se preservaron la pila y el volumen PostgreSQL de desarrollo; la base de
  integración se alojó en tmpfs aislado.

## Archivos modificados y nuevos

**Modificados:** `.gitignore`, `README.md`, `Specs/Spec-000.md`,
`database/models.py`, `docker-compose.yml`, `docs/IMPLEMENTATION-PLAN.md`,
`docs/POSTGRES-TESTING.md`, `docs/SPEC-000-foundation.md`,
`docs/SPEC-001-mvp.md`, `gateway/nginx.conf`, `harness/README.md`,
`services/academic/app/main.py`, `services/academic/requirements.txt`,
`services/analytics/Dockerfile`, `services/analytics/app/main.py` y
`services/analytics/requirements.txt`.

**Nuevos:** `database/migrations/versions/0003_analytics_metrics.py`,
`docs/API-PERMISSIONS.md`, `docs/KUBERNETES.md`, `docs/PENTEST-PR1.md`,
`docs/PR1-VALIDATION.md`, `docs/security/pr1/manual-results.md`,
`docs/security/pr1/kubernetes-validation.md`, `elt/__init__.py`,
`elt/run_elt.py`, los cuatro manifiestos `k8s/*.yaml`, `tests/conftest.py`,
`tests/test_academic_service.py`, `tests/test_analytics_service.py` y
`tests/test_elt.py`.

`edutrack-eks.yaml` ya aparecía como archivo sin seguimiento en la inspección
inicial y no se modificó. Los JSON de `elt/raw/` son salidas locales ignoradas,
no forman parte de los cambios Git reportados.

## Conclusión

**NEEDS SIGN-OFF:** hay evidencia local de las validaciones completadas y el
resultado anterior de la suite fue verde, pero las últimas aserciones requieren
re-ejecución. El retest de autorización Academic/Analytics y la validación con
API server/EKS siguen pendientes. No declarar PR1 completamente aprobado hasta
cerrar esos puntos o aceptar formalmente sus limitaciones.
