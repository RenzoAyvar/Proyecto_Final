# SPEC-000 — Fundación y arquitectura de EduTrack

**Estado:** Planificación aprobada para preparar PR1; sistema no implementado
**Proyecto:** EduTrack  
**Versión:** 2.0
**Fecha de revisión:** 2026-12-17

## 1. Objetivo

Construir un prototipo de plataforma complementaria de seguimiento y analítica académica universitaria, inspirado en las necesidades de gestión académica de la UNAS.

El sistema utilizará datos ficticios. No se conectará al sistema institucional de la UNAS ni utilizará información personal real.

## 2. Objetivo tecnológico

Demostrar la integración de:

- AWS EC2 y Amazon EKS.
- Docker y Amazon ECR.
- Kubernetes.
- Arquitectura de microservicios.
- FastAPI y React.
- PostgreSQL.
- Proceso ELT con Python y Amazon S3.
- Harness CI para ejecutar y verificar las validaciones.
- SPEC verificables.
- Pytest y Vitest.
- Pruebas manuales de seguridad con evidencia reproducible.

## 3. Arquitectura

### Frontend
- React.
- TypeScript.
- Vite.
- Dashboard con gráficos.
- Comunicación con los servicios mediante Nginx como reverse proxy. No utilizar Amazon API Gateway.

### Microservicio 1: Identity Service
Responsabilidades:
- Autenticación.
- Gestión de usuarios.
- Roles: administrador, docente y estudiante.
- Administración administrativa de usuarios y desactivación.
- Emisión y validación de identidad para los demás servicios.

### Microservicio 2: Academic Service
Responsabilidades:
- Gestión administrativa de estudiantes, cursos, periodos, matrículas y evaluaciones.
- Creación y corrección de calificaciones, incluida autorización por rol.
- Enfoque académico y aplicación de permisos por asignación/matrícula.
- Consulta de historial académico dentro del alcance autorizado.
- No calcula métricas analíticas ni gestiona contraseñas.

### Microservicio 3: Analytics Service
Responsabilidades:
- Indicadores académicos.
- Promedios ponderados de estudiantes y cursos cuando las reglas estén completas.
- Porcentajes de aprobación.
- Distribución de calificaciones.
- Estadísticas por curso y periodo.
- No registra calificaciones ni modifica datos académicos maestros.

### Base de datos
- PostgreSQL.
- Una instancia para el MVP.
- Inicialmente, una réplica dentro del clúster y PVC de 5 GiB.
- No ofrecer alta disponibilidad: un solo nodo es un punto único de falla.
- Respaldo y restauración manual mediante `pg_dump` y `pg_restore`; documentar prueba recuperable.
- Separación lógica de esquemas o tablas por dominio.
- No implementar una base de datos independiente por microservicio en esta primera versión.
- En el prototipo AWS, desplegar PostgreSQL dentro de Kubernetes con PVC y documentar las limitaciones de disponibilidad, recuperación y retención.

### ELT
- Python para extraer datos académicos y transformarlos.
- Amazon S3 para almacenar datos originales (raw) en modo AWS.
- Transformación de registros académicos.
- Carga de resultados en tablas analíticas.
- Proceso ejecutable y reproducible; localmente sin credenciales AWS.

### Infraestructura
- AWS EC2 como capacidad de cómputo de los nodos.
- Amazon EKS como orquestador.
- Amazon ECR como registro de imágenes.
- Amazon S3 como almacenamiento del ELT.
- IAM para permisos.
- Kubernetes Deployments, Services, ConfigMaps, Secrets y Jobs según corresponda.
- Docker Compose para desarrollo local. En AWS, EKS y ECR para imágenes.
- La exposición inicial en EKS usa servicios internos y `kubectl port-forward`; no crear Load Balancers sin autorización.
- El escenario mínimo propuesto usa un solo nodo de trabajo y documenta su punto único de falla; requiere aceptación antes de desplegar.

### Autenticación
- JWT HS256 Bearer con expiración de 30 minutos y sin refresh tokens.
- Secretos exclusivamente mediante variables de entorno o mecanismo seguro de configuración.
- Argon2id para contraseñas.
- Logout mediante eliminación del token del cliente.
- No revocar JWT antes de expirar: salvo implementación futura con estado, el token sustraído sigue válido hasta 30 minutos.

## 4. Restricciones

- No usar información real de estudiantes.
- No integrar sistemas institucionales.
- No utilizar servicios AWS innecesarios.
- No crear NAT Gateway ni balanceadores de carga sin justificación y aprobación.
- No almacenar credenciales en el repositorio.
- No inicializar ni modificar repositorios Git sin autorización.
- No exponer PostgreSQL públicamente.
- No introducir tecnologías adicionales sin justificar su necesidad.
- No construir funcionalidades fuera del MVP.
- No crear más de dos Pull Requests.
- No crear infraestructura AWS en esta fase.
- No crear Load Balancers ni NAT Gateway sin autorización previa.

## 5. Calidad y seguridad

Todo requisito deberá tener criterios de aceptación verificables.

Las pruebas deberán incluir:
- Pruebas unitarias.
- Pruebas de integración.
- Pruebas de frontend.
- Pruebas de autorización.
- Pruebas de seguridad.
- Evidencias reproducibles.

No se declarará una prueba como ejecutada si no existe evidencia real de su ejecución.

## 6. Harness

Harness será la plataforma utilizada para gestionar y ejecutar las validaciones del proyecto mediante pipelines.

Debe contemplar:
- Validación del código.
- Ejecución de Pytest.
- Ejecución de Vitest.
- Validación de compilación frontend.
- Construcción de imágenes.
- Validación de manifiestos Kubernetes.
- Registro de resultados y evidencias.

Codex no debe inventar integraciones, credenciales ni identificadores de Harness. Debe identificar las configuraciones que requieren intervención manual.

## 7. Pull Requests

PR1:
Construcción funcional del MVP, despliegue y pentesting inicial.

PR2:
Mitigación de hallazgos confirmados, regresión y retesting.

No se autoriza un tercer PR.

## 8. Criterio general de aceptación

La arquitectura debe poder ejecutarse localmente antes de desplegarse en AWS.

El despliegue EKS deberá ser reproducible y contar con instrucciones de creación, verificación y eliminación de recursos.

Los costos de AWS deberán identificarse antes de crear infraestructura.

## 9. Decisiones cerradas

- Escala académica de 0 a 20 con dos posiciones decimales.
- Nota aprobatoria global configurable por el administrador, inicial 11.
- Evaluaciones por curso y periodo, con nombre y peso.
- Pesos exactos de 100 % por curso y periodo antes del promedio definitivo.
- Promedio ponderado con redondeo half up a dos decimales.
- No calcular promedio definitivo ante evaluaciones obligatorias faltantes o pesos incompletos.
- Auditoría de calificaciones: creador y último modificador.
- Desactivación en lugar de eliminación física cuando existan relaciones académicas o calificaciones.
- JWT HS256, 30 minutos, sin refresh tokens.
- Secretos JWT exclusivamente por configuración segura/variables de entorno.
- Argon2id y logout por eliminación del token del cliente.
- PostgreSQL en clúster con PVC inicial de 5 GiB y una réplica; sin alta disponibilidad.
- Respaldo/restauración manual con `pg_dump`/`pg_restore`.
- Sin Load Balancer, NAT Gateway ni infraestructura AWS sin autorización previa.
