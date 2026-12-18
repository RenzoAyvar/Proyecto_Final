# SPEC-001 — MVP funcional de EduTrack

**Estado:** Planificación aprobada para preparar PR1; sistema no implementado
**Depende de:** SPEC-000  
**Fuente:** `Specs/Spec-001.md`  
**Fecha de revisión:** 2026-12-17

## Objetivo

Gestionar datos académicos ficticios y consultar indicadores de rendimiento. No se implementa en la fase de planificación.

## Roles y capacidades requeridas

| Rol | Capacidades requeridas |
|---|---|
| Administrador | Gestionar y desactivar usuarios, estudiantes, cursos, periodos y evaluaciones; registrar/corregir calificaciones; configurar umbral; consultar indicadores generales. |
| Docente | Consultar cursos asignados; registrar/corregir calificaciones de sus matrículas; consultar calificaciones y estadísticas de sus cursos. |
| Estudiante | Consultar exclusivamente sus calificaciones, promedio calculable e historial propio. |

Las rutas listadas en la fuente son iniciales. Los filtros de propiedad y relaciones de usuario deben aplicarse en backend y no confiarse al frontend.

## Requisitos funcionales

### Autenticación

- Inicio y cierre de sesión, consulta de identidad actual, contraseñas Argon2id y autorización por rol.
- Endpoints protegidos en backend.
- JWT HS256 con expiración de 30 minutos y sin refresh tokens. Secretos exclusivamente por entorno/configuración segura. Logout elimina el token del cliente; el JWT sustraído sigue válido hasta expirar (no hay revocación inmediata).

### Gestión académica

- Administrador crea, consulta, actualiza y desactiva usuarios, estudiantes, cursos, periodos y evaluaciones.
- Desactivación en lugar de borrado físico si existen relaciones académicas o calificaciones.
- Administrador registra/corrige calificaciones.
- Registrar notas de 0 a 20 inclusive con dos decimales.
- Docente modifica/consulta solo cursos asignados y matrículas; estudiante solo datos propios.

### Analítica

- Indicadores: cantidad de estudiantes/cursos, promedio general, aprobados/desaprobados, rendimiento por curso y distribución de notas.
- Nota aprobatoria global configurable por administrador; inicial 11/20.
- Promedio ponderado por pesos de evaluación; pesos exactos de 100 % por curso y periodo.
- Sin promedio definitivo si faltan evaluaciones obligatorias o pesos inválidos.
- Redondeo half up a dos decimales; idéntico en backend y pruebas.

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
- Seguridad: pruebas manuales controladas en alcance acordado, con evidencia y hallazgos confirmados. ZAP no es requisito.

## Fuera de alcance

Matrícula institucional real, pagos, asistencia, horarios, integración UNAS, aplicación móvil, analítica predictiva/IA, notificaciones externas, múltiples universidades y datos personales reales.

## Criterios académicos adicionales

- [ ] Evaluación pertenece a curso y periodo y tiene nombre/peso.
- [ ] Pesos suman exactamente 100.00 % antes del promedio definitivo.
- [ ] Faltan evaluaciones obligatorias o pesos inválidos impiden el promedio.
- [ ] Nota, resultado y umbral usan dos decimales y redondeo half up.
- [ ] Cada calificación conserva creador y último modificador.
- [ ] Desactivación conserva relaciones; borrado físico se rechaza con relaciones/calificaciones.
- [ ] Docente no accede a estudiantes o historial fuera de cursos asignados.
- [ ] Estudiante no accede a datos ajenos.

No quedan decisiones académicas pendientes. Las decisiones regionales y de infraestructura AWS permanecen explícitamente fuera de esta fase.
