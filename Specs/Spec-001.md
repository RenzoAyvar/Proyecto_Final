# SPEC-001 — MVP funcional de EduTrack

**Estado:** Propuesto  
**Depende de:** SPEC-000

## 1. Objetivo

Construir una primera versión funcional de EduTrack que permita gestionar información académica ficticia y consultar indicadores de rendimiento.

## 2. Roles

### Administrador
- Gestiona usuarios.
- Gestiona estudiantes.
- Gestiona cursos.
- Gestiona periodos académicos.
- Consulta todos los indicadores.

### Docente
- Consulta los cursos asignados.
- Registra calificaciones de sus cursos.
- Consulta estadísticas de sus cursos.

### Estudiante
- Consulta sus propias calificaciones.
- Consulta su promedio.
- Consulta su historial académico.

## 3. Funcionalidades

### Autenticación
- Inicio de sesión.
- Contraseñas almacenadas con hash Argon2id.
- Autorización basada en roles.
- JWT Bearer con expiración de 30 minutos; no implementar refresh tokens en el MVP.
- Cierre de sesión.
- Endpoints protegidos en backend.
- Documentar que logout descarta el token en el cliente; un token sustraído sigue válido hasta expirar salvo que se apruebe revocación con estado.

### Gestión académica
- Crear y consultar estudiantes.
- Crear y consultar cursos.
- Crear y consultar periodos académicos.
- Registrar y actualizar calificaciones.
- Consultar historial académico.
- Validar que las calificaciones estén dentro del rango de 0 a 20.
- El docente solo puede registrar o modificar notas de cursos que tiene asignados.
- El estudiante solo consulta sus propias calificaciones e historial.
- Evitar duplicados para la misma matrícula, curso y evaluación; el modelo identifica evaluaciones explícitamente y no permite intentos múltiples implícitos.

### Analítica
El dashboard deberá mostrar:
- Cantidad de estudiantes.
- Cantidad de cursos.
- Promedio general.
- Porcentaje de aprobados.
- Porcentaje de desaprobados.
- Rendimiento por curso.
- Distribución de calificaciones.

Para el MVP, se considerará aprobada una calificación igual o superior a 11. Este umbral será configurable.

El valor inicial es 11/20. Definir quién puede cambiar el umbral y si se configura globalmente o por periodo antes de implementar esa operación. Los indicadores se calcularán con datos persistidos en la base de demostración.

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
- [ ] JWT Bearer vence a los 30 minutos; no hay refresh tokens; contraseñas usan Argon2id.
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
