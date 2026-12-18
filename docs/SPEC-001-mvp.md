# SPEC-001 — MVP funcional de EduTrack

**Estado:** Propuesto  
**Depende de:** SPEC-000  
**Fuente:** `Specs/Spec-001.md`  
**Fecha de revisión:** 2026-12-17

## Objetivo

Gestionar datos académicos ficticios y consultar indicadores de rendimiento. No se implementa en la fase de planificación.

## Roles y capacidades requeridas

| Rol | Capacidades requeridas |
|---|---|
| Administrador | Gestionar usuarios, estudiantes, cursos y periodos; consultar todos los indicadores. |
| Docente | Consultar cursos asignados; registrar calificaciones de esos cursos; ver sus estadísticas. |
| Estudiante | Consultar únicamente sus calificaciones, promedio e historial. |

Las rutas listadas en la fuente son iniciales. Los filtros de propiedad y relaciones de usuario deben aplicarse en backend y no confiarse al frontend.

## Requisitos funcionales

### Autenticación

- Inicio y cierre de sesión, consulta de identidad actual, contraseñas almacenadas con hash seguro y autorización por rol.
- Endpoints protegidos en backend.
- Decisión cerrada: JWT Bearer con expiración de 30 minutos, sin refresh tokens en el MVP; hash Argon2id. Logout elimina el token del cliente; JWT sustraído sigue válido hasta expirar (no hay revocación inmediata).

### Gestión académica

- Crear y consultar estudiantes, cursos y periodos.
- Registrar y actualizar calificaciones de 0 a 20 inclusive.
- Consultar historial académico.
- El docente solo modifica notas de cursos asignados; estudiante solo consulta datos propios.

### Analítica

- Indicadores: cantidad de estudiantes/cursos, promedio general, aprobados/desaprobados, rendimiento por curso y distribución de notas.
- Nota aprobatoria configurable, inicial 11/20 inclusive. El rol autorizado y alcance global/por periodo para cambiarla requieren decisión antes de exponer esa operación.
- Especificar denominadores, redondeo, filtros y tratamiento de cursos/periodos sin calificaciones antes de implementar.

### Datos de demostración

- Carga repetible de estudiantes, docentes, cursos, periodos, matrículas y calificaciones sintéticas.
- Marcar claramente los datos como ficticios; idempotente o sin duplicados al repetir la carga.

### Frontend

- Vistas: login, dashboard administrativo, estudiantes, cursos, registro de notas, dashboard docente, dashboard estudiante e historial.
- Datos y navegación acordes al rol; gráficos sencillos y legibles, sin animaciones ni personalización visual fuera de necesidad.

### ELT

- Extraer calificaciones y relaciones académicas autorizadas; generar CSV o JSON; almacenar originales en S3 cuando esté disponible; transformar con Python; calcular indicadores y cargar tablas analíticas.
- Proceso manual y repetible, sin duplicar resultados. Modo local sin credenciales AWS.
- Decisión cerrada de arquitectura AWS: Python extrae datos académicos, almacena raw en S3, transforma y carga resultados analíticos a PostgreSQL. Localmente, Docker Compose ejecuta los servicios y ELT sin credenciales AWS, con almacenamiento raw local.

## Criterios de aceptación verificables

- [ ] Login válido e inválido; cierre de sesión e identidad actual verificables.
- [ ] JWT expira en 30 minutos, no existe endpoint de refresh, contraseñas usan Argon2id y no se exponen hashes.
- [ ] Los tres roles reciben permisos diferenciados, incluidos intentos de leer/modificar información ajena.
- [ ] Administrador gestiona las entidades autorizadas.
- [ ] Docente consulta cursos asignados y solo registra/actualiza sus notas.
- [ ] Estudiante consulta solo sus notas, promedio e historial.
- [ ] Se rechazan notas inferiores a 0 o superiores a 20; se aceptan los extremos.
- [ ] Docente no escribe en cursos no asignados; estudiante no consulta a otros estudiantes.
- [ ] Unicidad de matrícula+curso+evaluación impide duplicados; no hay intentos múltiples implícitos.
- [ ] Dashboard calcula las métricas desde datos y especifica tratamiento de conjuntos vacíos.
- [ ] Carga de datos ficticios repetible sin duplicados.
- [ ] Pruebas backend (Pytest), frontend (Vitest) y ELT cubren los casos de esta especificación.
- [ ] ELT se ejecuta en modo local sin credenciales AWS y permite repetirlo idempotentemente.
- [ ] Documentación permite ejecutar y verificar localmente el sistema.
- [ ] Despliegue EKS, si se autoriza, es reproducible, verificable y tiene procedimiento de eliminación documentado.

## Pruebas requeridas por la fuente

- Backend: login válido/inválido; roles; registro/rango de notas; propiedad; denegación de información ajena.
- Frontend: dashboard, login, navegación por rol, indicadores y errores de API.
- Analytics: promedios, porcentajes, periodos vacíos y consistencia fuente/resultados.
- Seguridad: pruebas manuales y OWASP ZAP en alcance acordado, con evidencia y hallazgos confirmados.

## Fuera de alcance

Matrícula institucional real, pagos, asistencia, horarios, integración UNAS, aplicación móvil, analítica predictiva/IA, notificaciones externas, múltiples universidades y datos personales reales.

## Decisiones pendientes

Resolver la diferencia entre «gestión completa» del administrador y el alcance original de crear/consultar; determinar creación/consulta de evaluaciones necesaria para la regla de duplicados; fijar permisos de escritura admin, consulta docente de historial, revocación de logout, rol/alcance del umbral, precisión/fórmula de promedios y porcentajes. Ver [API-CONTRACTS](API-CONTRACTS.md), [DATA-MODEL](DATA-MODEL.md) y [IMPLEMENTATION-PLAN](IMPLEMENTATION-PLAN.md). La fuente completa permanece en `Specs/Spec-001.md`.
