# Contratos API iniciales

**Estado:** Propuesta consolidada tras decisiones de arquitectura; requiere revisión antes de congelar OpenAPI. JSON/HTTPS cuando se despliegue con TLS; prefijo `/api`. Nginx reverse proxy enruta a los tres servicios. No es Amazon API Gateway.

## Convenciones y seguridad

- Autenticación: `Authorization: Bearer <JWT>`, expiración 30 minutos, sin refresh tokens. Passwords solo en login/alta de usuario y almacenadas mediante Argon2id.
- JWT: claims propuestos `sub` (user UUID), `role`, `iss`, `aud`, `iat`, `exp`; validar firma, issuer, audience y expiración en cada servicio. Algoritmo/gestión de clave queda para decisión de implementación. Nunca escribir token en logs.
- Logout sin refresh ni lista de revocación: el cliente elimina el token; un token sustraído sigue válido hasta `exp`. Si se requiere revocación inmediata, necesita almacenamiento de denylist y decisión explícita.
- IDs UUID; fechas RFC3339 UTC; respuestas JSON. Errores propuestos `{"error":{"code":"...","message":"...","request_id":"..."}}`; 401 sin credenciales válidas, 403 sin permiso, 404 no encontrado o ajeno, 409 conflicto, 422 validación.
- Listas propuestas con `limit`/`offset` y orden estable; límites máximos por fijar al implementar.
- Nginx enruta `/api/auth/*`, `/api/users*` a Identity; `/api/students*`, `/api/courses*`, `/api/periods*`, `/api/grades*` a Academic; `/api/analytics/*` a Analytics. En EKS los Services son internos; acceso inicial con `kubectl port-forward` al Nginx. No crear LB.

## Identity Service — permisos por endpoint

| Método y ruta | Acceso | Entrada y respuesta |
|---|---|---|
| `POST /api/auth/login` | Público; limitar intentos en aplicación/proxy | `{email,password}` → `{access_token,token_type:"Bearer",expires_in:1800,user:{id,email,display_name,role}}`; errores genéricos para credenciales incorrectas |
| `POST /api/auth/logout` | JWT válido | `204`; cliente descarta token. Sin revocación inmediata (explicado arriba) |
| `GET /api/auth/me` | Cualquier usuario autenticado | Identidad actual, nunca hash |
| `GET /api/users` | Administrador | Lista paginada sin secretos; filtros opcionales de rol |
| `POST /api/users` | Administrador | `{email,display_name,role,password,student_id? / teacher_id?}` → usuario; hash Argon2id; ID académico obligatorio para alumno/docente |

Admin gestiona usuarios. Docente y estudiante no listan ni crean usuarios. No se incluye alta pública, cambio/recuperación de contraseña ni bloqueo administrativo si no está expresamente contemplado en aceptación.

## Academic Service — permisos por endpoint

| Método y ruta | Administrador | Docente | Estudiante | Regla de entrada/salida |
|---|---|---|---|---|
| `GET /api/students` | Todos | No permitido (scope MVP) | Solo su propio registro (o 404) | filtros y paginación; no aceptar identidad del alumno desde cliente para ampliar acceso |
| `POST /api/students` | Sí | No | No | `{student_code,display_name,email?}` |
| `GET /api/courses` | Todos | Solo asignados | No permitido en MVP | filtro `period_id?`; respuesta no incluye estudiantes de otros cursos |
| `POST /api/courses` | Sí | No | No | `{code,name,period_id,teacher_id}` |
| `GET /api/courses/{course_id}/evaluations` | Todas | Si curso asignado | No permitido | devuelve evaluaciones existentes para registrar notas |
| `POST /api/courses/{course_id}/evaluations` | Sí | No | No | `{code,name,weight?}`; requiere aprobación de que administrar evaluaciones está dentro del alcance |
| `GET /api/periods` | Todos | Periodos con cursos asignados | Periodos con historial propio | lista simple/paginada |
| `POST /api/periods` | Sí | No | No | `{code,name,start_date,end_date}` |
| `GET /api/grades` | Todas | Solo cursos asignados | Solo propias | filtros `student_id?,course_id?,period_id?,evaluation_id?`; los filtros no sobreescriben scope del principal |
| `POST /api/grades` | Sí* | Solo curso asignado y alumno matriculado | No | `{enrollment_id,evaluation_id,score}`; 0–20; unicidad matrícula+evaluación |
| `PUT /api/grades/{id}` | Sí* | Solo si curso asignado | No | `{score}`; comprobar scope de curso en backend |
| `GET /api/students/{id}/history` | Cualquier alumno | Solo alumnos matriculados en curso asignado* | Solo si `id` es propio | datos por curso/periodo/evaluación; ID ajeno devuelve 404 |
| `POST /api/enrollments` | Sí | No | No | `{student_id,course_id}`; único par |

`*` Confirmar si administradores pueden escribir notas y si docente puede ver historial individual (la regla permite analytics de cursos y notas de sus estudiantes, pero no fija endpoint de historial). Propuesta consistente: admin gestión completa; docente escribe y consulta alumnos de cursos asignados; admin puede corregir notas.

## Analytics Service — permisos por endpoint

| Método y ruta | Administrador | Docente | Estudiante | Salida/filtros |
|---|---|---|---|---|
| `GET /api/analytics/overview` | Indicadores generales | No | No | conteos, promedio, tasas, umbral; opcional `period_id` |
| `GET /api/analytics/courses` | Todos | Solo cursos asignados | No | agregados por curso y periodo |
| `GET /api/analytics/periods` | Todos | Periodos con cursos asignados | No | agregados por periodo; filtro opcional |
| `GET /api/analytics/performance` | Distribución global o filtros | Distribución de cursos asignados | No | bins de notas; forma/intervalos por fijar |

Estudiante ve su propio promedio e historial en Academic, no analítica agregada. Las métricas se calculan desde registros actuales de la base de demostración; el ELT materializa agregados analíticos y debe reconciliarse con la fuente.

## Validación de calificación y agregados

- `score` decimal inclusivo de 0 a 20; escala decimal exacta por confirmar (propuesta `NUMERIC(4,2)`). Una evaluación identifica el componente de calificación. UNIQUE(`enrollment_id`,`evaluation_id`) impide duplicados; intentos distintos no existen salvo decisión explícita posterior.
- Umbral configurable, default 11; aprobado si `score >= threshold`. Determinar rol/configuración y alcance global o periodo antes de publicar endpoint de configuración.
- Tasas se calculan sobre notas registradas (no todas las matrículas): `graded_count` es denominador; 0 denominador retorna tasas `null`. Confirmar esta semántica/redondeo antes de freeze.

## Criterios de aceptación por servicio

**Identity:** login válido entrega JWT que vence a los 30 min; inválido devuelve 401 genérico; hash persistido es Argon2id; ningún endpoint expone hash; todas las rutas privadas rechazan token ausente, vencido o mal firmado; alumno/docente no pueden listar/crear usuarios; logout descarta token en cliente.

**Academic:** admin puede crear/consultar los recursos enumerados y gestionar notas según alcance que se apruebe; no ampliar a editar/eliminar hasta resolver la diferencia de alcance. Filtros por identidad impiden leer información ajena; docente solo lista cursos asignados y crea/actualiza notas de matrículas de esos cursos; se rechazan cursos ajenos, alumno no matriculado y score fuera de rango; score 0 y 20 se aceptan; la unicidad impide segunda nota para misma matrícula/evaluación; estudiante solo obtiene sus notas e historial (ID ajeno retorna 404).

**Analytics:** respuestas se derivan de datos en PostgreSQL; admin ve agregados generales; docente solo sus cursos; estudiante no accede a endpoints de agregados; promedio/tasas concuerdan con dataset sintético conocido; threshold default 11 y boundary 11 aprobado/menor desaprobado; conjunto sin notas no divide por cero y devuelve tasas nulas.

## Contradicciones y preguntas bloqueantes

1. «Administrador: gestión completa» sugiere CRUD, pero SPEC-001 original solo enumera crear/consultar estudiantes, cursos y periodos, y el contrato inicial no incluye editar/eliminar usuarios, estudiantes, cursos o periodos. Confirmar si CRUD completo está autorizado o se conserva el listado MVP.
2. La regla de unicidad exige evaluación como dimensión y el modelo propone `evaluations`; la lista API inicial no define cómo se crean ni consultan. Confirmar si el administrador gestiona evaluaciones (endpoints de arriba), si se crean solo mediante seed ficticio o si cada curso tendrá una evaluación fija.
3. Confirmar si admin puede registrar/corregir notas y si docente accede al historial individual de estudiantes de cursos asignados. La propuesta concede ambas acciones al admin y lectura limitada al docente.
4. JWT necesita algoritmo de firma y distribución/rotación de clave; logout client-side deja un token robado válido hasta expirar. Confirmar si basta con ese comportamiento.
5. Precisar escala decimal, fórmula de promedio, pesos, denominador/redondeo de tasas, distribución y threshold global/por periodo/rol de configuración.

Estas preguntas deben cerrarse antes de congelar OpenAPI o el esquema/migraciones. Las rutas de evaluations anteriores son una opción de diseño, no una implementación autorizada.
