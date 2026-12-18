# Evidencia de pentesting manual PR1

## Alcance y entorno

- Fecha: 2026-12-18.
- Alcance: API local EduTrack, gateway Nginx y servicios Docker Compose.
- URL objetivo: `http://localhost:18080`.
- Base de datos: servicio PostgreSQL del proyecto aislado `edutrack-pr1-pentest`;
  puerto temporal 55432. No se usó el volumen PostgreSQL de desarrollo ni se
  enviaron solicitudes a AWS o sistemas externos.
- Datos: cuentas y registros académicos ficticios creados para la prueba.
- Herramientas: Docker Compose 27.0.3, Python requests, PowerShell HttpClient,
  curl y pruebas Pytest. No se instaló ni ejecutó ZAP.
- Reproducción: levantar un Compose separado con puertos locales dedicados,
  crear cuentas ficticias, seguir cada solicitud y eliminar solo ese proyecto
  temporal al terminar.

Los tokens y contraseñas de prueba se omitieron de los registros y nunca se
incluyen en este reporte.

## Pruebas y evidencias

| ID | Objetivo y solicitud controlada | Resultado HTTP/observado | Vulnerabilidad, severidad y recomendación |
|---|---|---|---|
| SEC-01 | `GET /api/periods` sin `Authorization` | 401; respuesta genérica `unauthorized` | No se observó exposición. |
| SEC-02 | `GET /api/periods` con Bearer malformado | 401 | No se observó bypass. |
| SEC-03 | `GET /api/periods` con JWT firmado de prueba cuya expiración ya pasó | 401 | Expiración rechazada. |
| SEC-04 | Cambiar el claim `role` de un token válido sin volver a firmarlo; `GET /api/periods` | 401 | No se observó escalamiento por manipulación del claim. |
| SEC-05 | Docente A: `GET /api/grades?course_id=<curso-de-docente-B>` | 403 después de la corrección | **Hallazgo inicial HIGH:** el endpoint carecía de filtro de propiedad del curso. Identificado por revisión de autorización; no se conservó respuesta HTTP anterior al arreglo y no se atribuye una reproducción pre-fix. Se aplicó la corrección puntual solicitada y se verificó el 403 con cuentas docentes ficticias. Mantener el caso como regresión. |
| SEC-06 | Estudiante: `GET /api/analytics/summary` | 403 | No se observó acceso de estudiante a analítica administrativa. |
| SEC-07 | `GET /api/grades?course_id=%27%20OR%201%3D1` (entrada SQLi inocua en parámetro UUID) | 422; no se ejecutó SQL ni se expusieron errores internos | No se observó inyección en este parámetro. La prueba no equivale a una auditoría completa de todas las consultas. |
| SEC-08 | Administrador: `POST /api/grades` con nota 21 | 422; no se persistió una nota fuera de rango | Validación de dominio rechaza valores superiores a 20. |
| SEC-09 | Login con contraseña ficticia incorrecta | 401; mensaje genérico, sin contraseña enviada ni hash en respuesta, sin `Set-Cookie` | No se observó divulgación de secreto. La autenticación utiliza Bearer, no cookies. |
| SEC-10 | Doce intentos rápidos de login inválido en `/api/auth/login` | 1 respuesta 401 seguida de 11 respuestas 429 | Rate limiting del gateway activo. |
| SEC-11 | `GET /docs` al gateway | 200 `text/html`, contenido del frontend; no se encontró interfaz Swagger | No se expusieron rutas de documentación del servicio. La respuesta 200 proviene del fallback SPA. |
| SEC-12 | Conexión desde host a `localhost:8000` para alcanzar servicios backend | Conexión rechazada; servicios Identity, Academic y Analytics no publican puertos host | No se observó acceso directo a puertos de backend. |
| SEC-13 | Revisar cabeceras de `/healthz` | 200. No aparecen `Content-Security-Policy`, `X-Frame-Options` ni `X-Content-Type-Options`; se reciben dos valores `Content-Type` (`application/octet-stream` y `application/json`). | **LOW:** endurecer cabeceras HTTP y emitir un solo `Content-Type` JSON. HSTS no se evalúa en HTTP local sin TLS. Queda para mitigación priorizada. |
| SEC-14 | Revisar puertos publicados del Compose aislado | Gateway `0.0.0.0:18080`; PostgreSQL `0.0.0.0:55432`; servicios API sin puerto host | **MEDIUM:** Compose publica PostgreSQL en todas las interfaces del host. Para redes locales no confiables, limitarlo a loopback o quitar el mapeo. No se intentó acceso desde otra máquina. |

## Riesgos de autorización pendientes

La inspección de la implementación y las pruebas de integración identifican
discrepancias respecto a los permisos descritos en
[`docs/API-CONTRACTS.md`](../../API-CONTRACTS.md). No se registran como
solicitudes manuales ejecutadas ni se atribuyen códigos HTTP que no fueron
observados:

- **HIGH — alcance de lectura Academic:** `/api/courses` incluye el rol
  estudiante y no limita los resultados de docentes a cursos asignados;
  `/api/periods` no aplica el alcance por historial/asignación; `/api/evaluations`
  acepta estudiantes y no limita por curso. La lista de matrículas tampoco
  filtra cursos de docentes.
- **HIGH — alcance de Analytics para docentes:** los endpoints permiten rol
  docente, pero no filtran las consultas a sus cursos asignados.
- **Pendiente de retest manual:** usar cuentas locales ficticias de dos
  docentes/estudiantes para consultar cursos, matrículas, periodos,
  evaluaciones y agregados ajenos mediante el gateway. Mantener la evidencia
  inicial y no considerar estos riesgos mitigados.

### Evidencia HTTP redactada

Solicitudes ejecutadas (los identificadores reales y credenciales se omiten):

```http
GET /api/periods HTTP/1.1
Host: localhost:18080
```

Resultado: `401`.

```http
GET /api/grades?course_id=<UUID-del-curso-de-otro-docente> HTTP/1.1
Host: localhost:18080
Authorization: Bearer <JWT-de-docente-ficticio>
```

Resultado tras la corrección: `403`.

```http
GET /api/grades?course_id=%27%20OR%201%3D1 HTTP/1.1
Host: localhost:18080
Authorization: Bearer <JWT-de-administrador-ficticio>
```

Resultado: `422` por formato UUID inválido.

```http
POST /api/grades HTTP/1.1
Host: localhost:18080
Authorization: Bearer <JWT-de-administrador-ficticio>
Content-Type: application/json

{"enrollment_id":"<UUID>","evaluation_id":"<UUID>","score":21}
```

Resultado: `422`; no se creó calificación.

## Hallazgos y seguimiento

1. **HIGH — scope de calificaciones de docente.** Corrección puntual en PR1 y
   retest `403` documentado arriba. No implica que todos los hallazgos de
   autorización estén agotados.
2. **HIGH — scope de lectura Academic/Analytics.** Discrepancias de permisos
   observadas en implementación; pentest de confirmación pendiente según el
   apartado anterior.
3. **MEDIUM — publicación de PostgreSQL en Compose.** Riesgo de exposición en
   interfaces accesibles del host; recomendar bind a loopback para desarrollo.
4. **LOW — cabeceras y Content-Type del gateway.** No hay cabeceras anti-frame,
   CSP ni `nosniff`; el health check presenta valores Content-Type duplicados.

Las recomendaciones de los hallazgos 2–4 no se declaran corregidas. Revisarlas
y retestearlas en PR2. No se hicieron pruebas destructivas, fuzzing amplio ni
actividad fuera del entorno aislado.
