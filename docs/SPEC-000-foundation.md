# SPEC-000 — Fundación y arquitectura de EduTrack

**Estado:** Planificación aprobada para preparar PR1; sistema no implementado
**Versión fuente:** 1.0 (`Specs/Spec-000.md`)  
**Fecha de revisión:** 2026-12-17

## Objetivo y límites

EduTrack es un prototipo complementario de seguimiento y analítica académica universitaria, inspirado en necesidades de gestión de la UNAS. Usará exclusivamente datos ficticios; no se conectará al sistema institucional ni procesará información personal real.

Esta especificación funda el trabajo y precede al MVP de [SPEC-001](SPEC-001-mvp.md). Esta fase documenta e inspecciona: no construye la aplicación ni crea infraestructura AWS. El proyecto debe ejecutarse localmente antes de cualquier despliegue. No se autoriza un tercer Pull Request: el plan contempla PR1 (MVP, despliegue y pentest inicial) y PR2 (correcciones confirmadas, regresión y retest).

## Objetivos tecnológicos

- Frontend React, TypeScript y Vite, con dashboard de gráficos sencillos.
- Tres servicios backend FastAPI: Identity, Academic y Analytics.
- PostgreSQL para el MVP, con separación lógica por dominio y una instancia compartida.
- Docker y Kubernetes, con EKS y capacidad de cómputo EC2, y ECR para imágenes.
- ELT con Python: archivos originales en S3 cuando AWS esté configurado, transformaciones y tablas analíticas.
- Harness CI para validar código, pruebas, compilación, imágenes y manifiestos.
- Pytest, Vitest, OWASP ZAP y revisiones manuales de seguridad, con evidencia reproducible.
- Nginx como reverse proxy; JWT HS256 con expiración de 30 minutos, sin refresh tokens, y Argon2id para hash de contraseñas.
- Docker Compose para desarrollo. En AWS, EKS con imágenes en ECR; PostgreSQL dentro de Kubernetes con PVC y exposición inicial interna mediante `kubectl port-forward`.

## Principios y restricciones

1. Datos sintéticos claramente identificados; no usar datos reales ni integrar sistemas institucionales.
2. No almacenar credenciales en el repositorio; no exponer PostgreSQL públicamente.
3. No añadir servicios AWS innecesarios. NAT Gateway o balanceadores requieren justificación y aprobación previa.
4. No introducir tecnologías ni funcionalidades ajenas al alcance sin justificar y aprobar la decisión.
5. No declarar ejecuciones de pruebas o integraciones sin evidencia observada.
6. Documentar instrucciones reproducibles para creación, verificación y eliminación de infraestructura antes de desplegar.
7. Identificar los costos antes de crear recursos. Esta fase no autoriza ni crea recursos AWS ni ejecuta acciones facturables.
8. No desplegar Load Balancers en la exposición inicial de EKS. PostgreSQL en PVC y un solo nodo son decisiones de prototipo, no garantías de alta disponibilidad ni de respaldo.

## Criterios de aceptación de la fundación

- Arquitectura local, límites entre servicios, contratos API y modelo inicial documentados antes de codificar.
- Cada requisito del MVP tiene criterios comprobables y cobertura de pruebas planificada.
- Configuración de Harness y AWS pendiente de cuenta, identificadores, región, permisos y aprobaciones está enumerada sin inventarlos.
- Costos, riesgos, decisiones abiertas y proceso de limpieza se documentan antes del despliegue.

## Decisiones cerradas

- JWT HS256, expiración de 30 minutos, sin refresh tokens, secretos por entorno/configuración segura.
- Nota aprobatoria global configurable por el administrador; valor inicial 11/20.
- Escala 0–20 con dos decimales y redondeo half up.
- Evaluaciones por curso y periodo, peso obligatorio y pesos totales exactos de 100 %.
- Promedio ponderado; no hay promedio definitivo si faltan evaluaciones obligatorias o pesos inválidos.
- Administrador puede CRUD administrativo y desactivar; no borrar físicamente registros relacionados.
- Un nodo de cómputo y PostgreSQL con PVC inicial de 5 GiB; sin alta disponibilidad.
- Región, tamaño exacto, red, retención y presupuesto AWS aún no se seleccionan y no hay infraestructura creada.

## Referencia

La especificación fuente completa está en `Specs/Spec-000.md`. Este documento conserva su alcance y explicita pendientes de diseño para revisión previa a PR1.
