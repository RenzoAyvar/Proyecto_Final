# Contratos API iniciales

**Estado:** Contratos aprobados para preparar PR1. Planificados, no implementados. JSON/HTTPS cuando se despliegue con TLS; prefijo `/api`. Nginx reverse proxy enruta a los tres servicios. No es Amazon API Gateway.

## Convenciones y seguridad

- Autenticación: `Authorization: Bearer <JWT>`, expiración 30 minutos, sin refresh tokens. Passwords solo en login/alta de usuario y almacenadas mediante Argon2id.
- JWT HS256 con claims `sub`, `role`, `iss`, `aud`, `iat`, `exp`; validar firma, issuer, audience y expiración en cada servicio. El secreto viene de entorno/configuración segura. Nunca escribir token en logs.
- Logout sin refresh ni lista de revocación: el cliente elimina el token; un token sustraído sigue válido hasta `exp`. Si se requiere revocación inmediata, necesita almacenamiento de denylist y decisión explícita.
- IDs UUID; fechas RFC3339 UTC; respuestas JSON. Errores propuestos `{"error":{"code":"...","message":"...","request_id":"..."}}`; 401 sin credenciales válidas, 403 sin permiso, 404 no encontrado o ajeno, 409 conflicto, 422 validación.
- Listas propuestas con `limit`/`offset` y orden estable; límites máximos por fijar al implementar.
- Nginx enruta `/api/auth/*`, `/api/users*` a Identity; `/api/students*`, `/api/courses*`, `/api/periods*`, `/api/grades*`, `/api/settings*` a Academic; `/api/analytics/*` a Analytics. En EKS los Services son internos; acceso inicial con `kubectl port-forward` al Nginx. No crear LB.

## Identity Service — permisos por endpoint

| Método y ruta | Acceso | Entrada y respuesta |
|---|---|---|
| `POST /api/auth/login` | Público; límite de 5 intentos por minuto por IP en Nginx | `{email,password}` → `{access_token,token_type:"Bearer",expires_in:1800,user:{id,email,display_name,role}}`; errores genéricos para credenciales incorrectas |
| `POST /api/auth/logout` | JWT válido | `204`; cliente descarta token. Sin revocación inmediata (explicado arriba) |
| `GET /api/auth/me` | Cualquier usuario autenticado | Identidad actual, nunca hash |
| `GET /api/users` | Administrador | Lista paginada sin secretos; filtros opcionales de rol |
| `POST /api/users` | Administrador | `{email,display_name,role,password,student_id? / teacher_id? / student_code?}` → usuario; hash Argon2id. Para estudiante, `student_code` es obligatorio; Identity crea User y perfil académico en una transacción. |
| `GET /api/users/{id}` | Administrador | Usuario sin hash |
| `PUT /api/users/{id}` | Administrador | Actualiza datos/perfil; no devuelve hash |
| `PATCH /api/users/{id}/active` | Administrador | `{is_active:false}` desactiva; no elimina |

Admin gestiona usuarios. Docente y estudiante no listan ni crean usuarios. No se incluye alta pública, cambio/recuperación de contraseña ni bloqueo administrativo si no está expresamente contemplado en aceptación.

El alta docente/estudiante crea el perfil académico mínimo junto con la cuenta para
satisfacer la restricción transaccional de PostgreSQL que exige correspondencia
entre `users.role` y el perfil. El administrador debe aprovisionar las cuentas
con el comando interactivo `python -m app.bootstrap_admin` para el primer
administrador y luego usar `POST /api/users`. El comando pide la contraseña sin
eco, no define credenciales por defecto y no imprime la contraseña ni su hash.
Los cambios de rol que exijan eliminar un perfil referenciado por matrículas o
cursos se rechazan con `409`; la relación académica no se elimina en cascada.

Todos los errores HTTP usan `{error:{code,message,request_id}}`; el request body
y los detalles de validación no se devuelven. Las contraseñas solo se aceptan
como `SecretStr`, nunca aparecen en respuestas y no se registran. Las respuestas
de usuario usan una lista explícita de campos y omiten siempre `password_hash`.
La autenticación consulta el estado y rol actuales de la cuenta en PostgreSQL:
una cuenta desactivada o cuyo rol cambió deja de aceptar su token anterior.
Logout devuelve `204` y no revoca el JWT; si la cuenta sigue activa, un token
sustraído continúa siendo válido hasta su expiración de 30 minutos.

## Academic Service — permisos por endpoint

| Método y ruta | Administrador | Docente | Estudiante | Regla de entrada/salida |
|---|---|---|---|---|
| `GET /api/students` | Todos | No permitido (scope MVP) | Solo su propio registro (o 404) | filtros y paginación; no aceptar identidad del alumno desde cliente para ampliar acceso |
| `POST /api/students` | Sí | No | No | `{student_code,display_name,email?}` |
| `PUT /api/students/{id}` | Sí | No | No | Actualiza datos sin borrar relaciones |
| `PATCH /api/students/{id}/active` | Sí | No | No | Desactiva registro |
| `GET /api/courses` | Todos | Solo asignados | No permitido en MVP | filtro `period_id?`; respuesta no incluye estudiantes de otros cursos |
| `POST /api/courses` | Sí | No | No | `{code,name,period_id,teacher_id}` |
| `PUT /api/courses/{id}` | Sí | No | No | Actualiza datos/asignación |
| `PATCH /api/courses/{id}/active` | Sí | No | No | Desactiva curso |
| `GET /api/courses/{course_id}/evaluations` | Todas | Si curso asignado | No permitido | devuelve evaluaciones existentes para registrar notas |
| `POST /api/courses/{course_id}/evaluations` | Sí | No | No | `{code,name,period_id,weight,is_mandatory?}` |
| `PUT /api/courses/{course_id}/evaluations/{evaluation_id}` | Sí | No | No | `{name,weight,is_mandatory?}`; no cambia curso ni periodo |
| `PATCH /api/courses/{course_id}/evaluations/{evaluation_id}/active` | Sí | No | No | `{is_active:boolean}`; desactivar conserva el registro |
| `GET /api/settings/passing-threshold` | Sí | No | No | Retorna `{value:"11.00",updated_by,updated_at}` |
| `PUT /api/settings/passing-threshold` | Sí | No | No | `{value:"11.00"}`; umbral global; solo administrador |
| `GET /api/periods` | Todos | Periodos con cursos asignados | Periodos con historial propio | lista simple/paginada |
| `POST /api/periods` | Sí | No | No | `{code,name,start_date,end_date}` |
| `PUT /api/periods/{id}` | Sí | No | No | Actualiza periodo |
| `PATCH /api/periods/{id}/active` | Sí | No | No | Desactiva periodo |
| `GET /api/grades` | Todas | Solo cursos asignados | Solo propias | filtros `student_id?,course_id?,period_id?,evaluation_id?`; los filtros no sobreescriben scope del principal |
| `POST /api/grades` | Sí* | Solo curso asignado y alumno matriculado | No | `{enrollment_id,evaluation_id,score}`; 0–20; unicidad matrícula+evaluación |
| `PUT /api/grades/{id}` | Sí* | Solo si curso asignado | No | `{score}`; comprobar scope de curso en backend |
| `GET /api/students/{id}/history` | Cualquier alumno | Solo alumnos matriculados en curso asignado* | Solo si `id` es propio | datos por curso/periodo/evaluación; ID ajeno devuelve 404 |
| `POST /api/enrollments` | Sí | No | No | `{student_id,course_id}`; único par |

`*` Admin registra/corrige todas las notas; docente registra/corrige solo estudiantes matriculados en cursos asignados. El docente consulta calificaciones e historial limitado a esos cursos.

## Analytics Service — permisos por endpoint

| Método y ruta | Administrador | Docente | Estudiante | Salida/filtros |
|---|---|---|---|---|
| `GET /api/analytics/overview` | Indicadores generales | No | No | conteos, promedio, tasas, umbral; opcional `period_id` |
| `GET /api/analytics/courses` | Todos | Solo cursos asignados | No | agregados por curso y periodo |
| `GET /api/analytics/periods` | Todos | Periodos con cursos asignados | No | agregados por periodo; filtro opcional |
| `GET /api/analytics/performance` | Distribución global o filtros | Distribución de cursos asignados | No | bins de notas; forma/intervalos por fijar |

Estudiante ve su propio promedio e historial en Academic, no analítica agregada. Las métricas se calculan desde registros actuales de la base de demostración; el ELT materializa agregados analíticos y debe reconciliarse con la fuente.

## Validación de calificación y agregados

- `score` NUMERIC entre 0 y 20 inclusive y se expresa con dos decimales.
- Evaluación contiene curso, periodo, nombre y peso; UNIQUE(`course_id`,`period_id`,`code`) impide duplicados.
- UNIQUE(`enrollment_id`,`evaluation_id`) impide una segunda nota para la misma matrícula/evaluación.
- Pesos activos suman exactamente 100.00 % por curso y periodo; no existe promedio definitivo si no.
- Umbral global configurable solo por administrador; valor inicial 11.00. Es aprobado si promedio final >= umbral.
- Todos los promedios/notas usan redondeo half up a dos decimales.
- Tasas usan calificaciones registradas como denominador; sin notas, retornan `null`.

## Integridad académica y errores

- Crear evaluación: `period_id` debe coincidir exactamente con `courses.period_id`. Si no coincide, responder `422 Unprocessable Entity`.
- Actualizar evaluación: no admite cambiar `course_id` ni `period_id`; solo nombre, peso y obligatoriedad. Cambiar curso/periodo requiere crear una evaluación nueva y desactivar la anterior.
- Desactivar evaluación: responde `204` si se desactiva sin romper relaciones; si la desactivación deja pesos activos distintos de 100.00, puede responder `409` o ejecutar la operación dentro de una transacción que rechace el resultado.
- Actualizar pesos: aceptar cambios parciales solamente si el conjunto final transaccional de pesos activos sigue sumando 100.00. Preferir una operación por evaluación que valide el conjunto completo; ante inconsistencia final responder `422` y no confirmar cambios.
- Pesos fuera de `0.00–100.00`, suma distinta de `100.00` o evaluación obligatoria sin calificación bloquean el promedio definitivo.
- Matrícula y evaluación deben tener el mismo `course_id`; si no, crear/calificar responde `422`.
- Una calificación repetida para `(enrollment_id,evaluation_id)` responde `409`.
- Umbral fuera de `0.00–20.00` o con formato decimal inválido responde `422`.
- Umbral de usuario no administrador responde `403`; umbral inexistente responde `404`.

### PostgreSQL y servicio

PostgreSQL implementa FK, UNIQUE, CHECK y claves compuestas para coherencia declarativa. El servicio implementa la suma exacta de pesos por curso/periodo, el bloqueo transaccional, la corrección parcial, la obligatoriedad y la autorización por asignación/matrícula. PostgreSQL puede reforzar pesos mediante trigger deferrable; no sustituye el bloqueo/validación del servicio.

## Criterios de aceptación por servicio

**Identity:** login válido entrega JWT que vence a los 30 min; inválido devuelve 401 genérico; hash persistido es Argon2id; ningún endpoint expone hash; todas las rutas privadas rechazan token ausente, vencido o mal firmado; alumno/docente no pueden listar/crear usuarios; logout descarta token en cliente.

**Academic:** admin crea, consulta, actualiza y desactiva recursos académicos y gestiona notas; desactivación conserva relaciones y borrado físico con relaciones devuelve 409. Filtros por identidad impiden lectura ajena; docente solo crea/actualiza notas y consulta matrículas de cursos asignados; se rechazan curso ajeno, alumno no matriculado y nota fuera de rango; 0 y 20 se aceptan; unicidad impide segunda nota; estudiante solo recibe datos propios.

**Analytics:** respuestas se derivan de datos en PostgreSQL; admin ve agregados generales; docente solo sus cursos; estudiante no accede a endpoints de agregados; promedio/tasas concuerdan con dataset sintético conocido; threshold default 11 y boundary 11 aprobado/menor desaprobado; conjunto sin notas no divide por cero y devuelve tasas nulas.

## Decisiones cerradas

1. Admin puede CRUD administrativo y desactivación de usuarios, estudiantes, cursos, periodos y evaluaciones.
2. Borrado físico se rechaza si existen relaciones académicas/calificaciones.
3. Evaluaciones se crean/actualizan/desactivan por admin y pertenecen a curso/periodo.
4. Admin y docente autorizado pueden registrar/corregir notas; docente solo cursos asignados y matrículas.
5. JWT es HS256, expira en 30 minutos y no tiene refresh/denylist.
6. Escala, pesos, umbral y redondeo siguen esta especificación y el modelo de datos.
