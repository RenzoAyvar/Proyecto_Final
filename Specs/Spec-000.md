# SPEC-000 — Fundación y arquitectura de EduTrack

**Estado:** Propuesto  
**Proyecto:** EduTrack  
**Versión:** 1.0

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
- OWASP ZAP y pruebas manuales de seguridad.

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
- Autorización de operaciones.

### Microservicio 2: Academic Service
Responsabilidades:
- Gestión de estudiantes ficticios.
- Gestión de cursos.
- Gestión de periodos académicos.
- Registro de calificaciones.
- Consulta de historial académico.

### Microservicio 3: Analytics Service
Responsabilidades:
- Indicadores académicos.
- Promedios.
- Porcentajes de aprobación.
- Distribución de calificaciones.
- Estadísticas por curso y periodo.

### Base de datos
- PostgreSQL.
- Una instancia para el MVP.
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
- JWT Bearer con expiración de 30 minutos, sin refresh tokens en el MVP.
- Argon2id para hash de contraseñas.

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
