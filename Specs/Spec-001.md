# SPEC-001 — MVP funcional de EduTrack

**Estado:** Planificación aprobada para preparar PR1; sistema no implementado
**Depende de:** SPEC-000

## 1. Objetivo

Construir una primera versión funcional de EduTrack que permita gestionar información académica ficticia y consultar indicadores de rendimiento.

## 2. Roles

### Administrador
- Crea, consulta y actualiza usuarios, estudiantes, cursos, periodos y evaluaciones.
- Desactiva registros.
- No elimina físicamente registros con relaciones académicas o calificaciones asociadas.
- Configura nombre y peso de evaluaciones.
- Configura la nota aprobatoria global; valor inicial 11.
- Registra y corrige calificaciones.
- Consulta todos los indicadores.

### Docente
- Consulta cursos asignados.
- Registra y corrige calificaciones de estudiantes matriculados en sus cursos asignados.
- Consulta calificaciones de esos estudiantes, sin historial completo de otros cursos.
- Consulta estadísticas de sus cursos asignados.

### Estudiante
- Consulta exclusivamente sus propias calificaciones, promedio calculable e historial propio.

## 3. Funcionalidades

### Autenticación
- Inicio de sesión.
- Contraseñas almacenadas con hash Argon2id.
- Autorización basada en roles.
- JWT HS256 con expiración de 30 minutos; no implementar refresh tokens.
- Secretos mediante variables de entorno o mecanismos seguros de configuración.
- Cierre de sesión.
- Endpoints protegidos en backend.
- Logout elimina el token del cliente. Documentar que un token sustraído sigue válido hasta expirar; no hay revocación inmediata.

### Gestión académica
- Crear, consultar y actualizar usuarios, estudiantes, cursos, periodos y evaluaciones.
- Desactivar registros sin borrado físico si tienen relaciones académicas o calificaciones.
- Registrar y corregir calificaciones.
- Consultar historial académico dentro del alcance del rol.
- Validar que las calificaciones estén dentro del rango de 0 a 20.
- Almacenar notas con dos posiciones decimales y redondeo half up.
- Conservar `created_by` y `updated_by` y sus fechas en cada calificación.
- El docente solo puede registrar o modificar notas de cursos que tiene asignados.
- El estudiante solo consulta sus propias calificaciones e historial.
- Evitar duplicados por matrícula y evaluación.

### Analítica
El dashboard deberá mostrar:
- Cantidad de estudiantes.
- Cantidad de cursos.
- Promedio general.
- Porcentaje de aprobados.
- Porcentaje de desaprobados.
- Rendimiento por curso.
- Distribución de calificaciones.

La nota aprobatoria global es configurable por el administrador; valor inicial 11/20.
El promedio ponderado es la suma de nota por peso entre 100.
Los pesos deben sumar exactamente 100 % por curso y periodo antes del promedio definitivo.
No calcular el promedio definitivo si faltan evaluaciones obligatorias o los pesos no suman 100 %.
Aplicar redondeo half up a dos decimales de forma idéntica en backend y pruebas.

## 4. Datos de demostración

Crear un mecanismo de carga de datos ficticios que permita:
- Crear estudiantes.
- Crear docentes.
- Crear cursos.
- Crear periodos.
- Crear matrículas o relaciones estudiante-curso.
- Generar calificaciones de demostración.

Los datos deben identificarse claramente como datos ficticios.

La carga de datos debe ser idempotente o evitar duplicados al ejecutarse nuevamente.

Todos los datos de demostración deben ser ficticios y claramente identificados.

## 5. Contratos API iniciales

### Identity Service
- POST /api/auth/login
- POST /api/auth/logout
- GET /api/auth/me
- GET /api/users
- POST /api/users

### Academic Service
- GET /api/students
- POST /api/students
- GET /api/courses
- POST /api/courses
- GET /api/periods
- POST /api/periods
- GET /api/grades
- POST /api/grades
- PUT /api/grades/{id}

### Analytics Service
- GET /api/analytics/overview
- GET /api/analytics/courses
- GET /api/analytics/periods
- GET /api/analytics/performance

Los contratos definitivos, parámetros, respuestas y permisos deberán documentarse antes de implementarlos.

## 6. Frontend

Crear las siguientes vistas:

- Login.
- Dashboard administrativo.
- Gestión de estudiantes.
- Gestión de cursos.
- Registro de calificaciones.
- Dashboard docente.
- Dashboard estudiante.
- Consulta de historial académico.

La navegación y los datos visibles deben respetar el rol autenticado.

Utilizar gráficos sencillos y legibles. No invertir tiempo en animaciones o personalizaciones visuales innecesarias.

## 7. ELT

Implementar un pipeline que:

1. Extraiga calificaciones y relaciones académicas autorizadas.
2. Genere archivos estructurados en formato CSV o JSON.
3. Cargue los datos originales en Amazon S3.
4. Transforme los registros con Python.
5. Calcule promedios, aprobados, desaprobados y estadísticas por curso.
6. Cargue los resultados en tablas analíticas.
7. Permita repetir el proceso sin duplicar resultados.

El pipeline debe poder ejecutarse manualmente para la demostración.

Si AWS todavía no está configurado, debe existir un modo local de pruebas que no requiera credenciales reales.

En modo local, Docker Compose puede almacenar los registros raw localmente. En AWS, se almacenan en S3 antes de la transformación y carga analítica.

## 8. Pruebas

Backend:
- Login válido e inválido.
- Permisos por rol.
- Registro de calificaciones.
- Validación de rangos.
- Consulta de información propia.
- Restricción de información ajena.

Frontend:
- Renderizado del dashboard.
- Inicio de sesión.
- Navegación según rol.
- Visualización de indicadores.
- Manejo de errores de API.

Analytics:
- Cálculo correcto de promedios.
- Cálculo correcto de porcentajes.
- Tratamiento de periodos sin registros.
- Consistencia entre datos fuente y resultados.

## 9. Criterios de aceptación

- [ ] El usuario puede iniciar sesión.
- [ ] JWT HS256 vence a los 30 minutos; no hay refresh tokens; contraseñas usan Argon2id.
- [ ] Los tres roles tienen permisos diferenciados.
- [ ] El administrador puede gestionar datos académicos.
- [ ] El docente puede registrar calificaciones autorizadas.
- [ ] El estudiante solo puede consultar su información.
- [ ] No se duplican notas para matrícula y evaluación; no hay intentos múltiples implícitos.
- [ ] El dashboard presenta indicadores calculados desde los datos.
- [ ] Los datos de demostración pueden cargarse.
- [ ] El backend tiene pruebas automatizadas.
- [ ] El frontend tiene pruebas automatizadas.
- [ ] El pipeline ELT funciona localmente.
- [ ] Existe documentación para ejecutar el sistema.
- [ ] Administrador puede crear, consultar, actualizar y desactivar usuarios, estudiantes, cursos, periodos y evaluaciones.
- [ ] No se elimina físicamente ningún registro con relaciones académicas o calificaciones asociadas.
- [ ] Evaluaciones pertenecen a curso y periodo y tienen nombre y peso.
- [ ] Los pesos suman exactamente 100 % antes de calcular el promedio definitivo.
- [ ] Faltantes obligatorios o pesos inválidos impiden el cálculo definitivo.
- [ ] Las notas usan 0–20 y dos decimales; el redondeo es half up igual en backend y pruebas.
- [ ] Cada calificación conserva creador y último modificador.
- [ ] El docente solo escribe y consulta dentro de cursos asignados y matrículas válidas.
- [ ] El estudiante solo consulta sus datos propios.
- [ ] El umbral inicial es 11 y solo el administrador puede configurarlo globalmente.

## 10. Fuera de alcance

- Matrícula institucional real.
- Pagos.
- Asistencia.
- Horarios.
- Integración con sistemas de la UNAS.
- Aplicación móvil.
- Inteligencia artificial predictiva.
- Notificaciones externas.
- Múltiples universidades.
- Datos personales reales.

No agregar estas funcionalidades durante el MVP.
