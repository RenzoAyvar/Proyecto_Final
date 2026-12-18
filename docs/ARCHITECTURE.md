# Arquitectura de EduTrack

**Estado:** Consolidada con las decisiones del usuario; requisitos aún por aclarar señalados al final. No implementada.

## Topología lógica

```text
Browser (React/TypeScript/Vite)
          │ /api/*
          ▼
   Nginx reverse proxy
    ┌─────┼────────────┐
    ▼     ▼            ▼
 Identity Academic  Analytics   (FastAPI)
    └─────┼────────────┘
          ▼
 PostgreSQL: una instancia, esquemas por dominio
          ▲                         ▲
          └──── ELT Python ─────────┘
                └── raw S3 (AWS)
```

### Desarrollo local

Docker Compose inicia frontend, Nginx, tres servicios FastAPI y PostgreSQL. Datos de demostración exclusivamente ficticios. ELT corre en modo local sin credenciales AWS, conserva el raw en archivos locales y carga resultados analíticos a PostgreSQL. Variables de ejemplo no contienen secretos reales.

### Prototipo AWS aprobado en alcance

EKS aloja Nginx, servicios, PostgreSQL y PVC; Docker images en ECR. Servicios internos ClusterIP; acceso inicial mediante `kubectl port-forward`, sin Load Balancer. ELT Python extrae del modelo académico, escribe raw en S3, transforma y carga tablas analíticas PostgreSQL. IAM de mínimo privilegio debe separar identidad de workloads/pipeline. No se crea recurso en esta fase.

## Autenticación y autorización

Identity emite JWT Bearer con expiración de 30 minutos, sin refresh tokens. Argon2id protege hashes de contraseñas. Academic y Analytics validan firma/claims localmente con configuración/clave acordada, o validan vía Identity si se decide introspección (preferencia de prototipo: validación local usando una clave compartida protegida, pero algoritmo/gestión deben decidirse). Autorización siempre en el backend con relaciones actuales de curso/matrícula; frontend solo refleja permisos. Logout sin refresh implica descarte del token en cliente, no revocación inmediata.

Nginx resuelve rutas hacia servicios internos. No reemplaza autorización ni validación JWT de cada endpoint.
Como el rol viaja en JWT, cambios de rol o desactivación pueden tardar hasta 30 minutos en afectar tokens ya emitidos; no existe revocación inmediata en el alcance actual.

## PostgreSQL dentro de Kubernetes: limitaciones

Esta elección cumple el prototipo, pero PostgreSQL en pod StatefulSet con PVC implica responsabilidad operativa del equipo:

- Un PVC persistente no garantiza backups recuperables. Hace falta definir y verificar backup/restore fuera del ciclo del pod.
- El almacenamiento EBS normalmente está ligado a una zona de disponibilidad. Si el pod se programa en otra AZ, puede quedar pendiente; una topología de un nodo reduce movimiento pero también reduce disponibilidad.
- Actualizaciones de imagen, corrupción, pérdida del PVC o error de operador pueden provocar interrupción o pérdida de datos; Kubernetes no configura automáticamente HA de base de datos.
- Si el clúster/nodo se elimina o el PVC se borra por política/acción, los datos pueden perderse. No asumir retención o borrado automático sin revisar StorageClass y reclaim policy.
- Sin réplicas/failover, reinicio y restauración son manuales. No alojar datos reales ni usarlo como producción.
- El pipeline debe ordenar migraciones/backup y no ejecutar múltiples Jobs concurrentes que alteren el esquema.

Para demostración, StatefulSet de una réplica + PVC y procedimiento explícito de inicialización/backup/restore es el patrón propuesto. Especificar StorageClass (EBS CSI y permisos/add-on si aplica), tamaño, AZ, reclaim policy y retención antes de manifiestos. Operar EBS CSI puede requerir roles/add-on de EKS; costo y permisos deben incorporarse.

## Riesgo de un único nodo

Un worker node reduce costo EC2, pero crea punto único de falla y limita capacidad: caída/mantenimiento del nodo detiene Nginx, servicios y PostgreSQL; los pods no pueden reubicarse a otro worker inexistente. El PVC puede quedar ligado a AZ, y CPU/memoria disputadas pueden degradar toda la demo. El control plane EKS sigue teniendo cargo por separado. No ofrece alta disponibilidad ni aislamiento de fallos. Confirmar si la demostración acepta este riesgo. Mínimo costo práctico puede usar un solo nodo; alternativa de dos nodos mejora tolerancia parcial, con costo mayor y sin convertir por sí sola a PostgreSQL en HA.

## Observabilidad y despliegue

Deployments para stateless services/Nginx; StatefulSet para PostgreSQL; ClusterIP Services internos; ConfigMaps para configuración no sensible; secretos suministrados fuera del repo según mecanismo aprobado. Probes health/readiness, límites de recursos y logs sanitizados. Job para seed/ELT/migración solo si una ejecución controlada lo justifica. Instrucciones EKS deben incluir crear/verificar/eliminar y datos del PVC; no escribir pasos ambiguos de cleanup.

## Decisiones restantes que afectan implementación

1. Algoritmo de firma JWT y distribución/rotación de claves; si la firma es simétrica, cómo entregar el secreto a tres servicios sin almacenarlo en el repositorio.
2. Logout: confirmar que es client-side y el token no se revoca antes de 30 minutos, o autorizar denylist (estado adicional).
3. Umbral: quién puede cambiarlo y global o por periodo; precisión de notas, fórmula de promedio, pesos, tasas y bins.
4. Aceptación de worker único y parámetros PostgreSQL PVC/backup/restore.
5. Región, cuotas, tipo de instancia, duración/costo máximo, StorageClass, bucket S3 y retención.
6. Harness delegate/runner y credenciales AWS/IAM federadas.

La demostración local y la arquitectura de 3 servicios son viables. La exposición port-forward evita un LB, pero no elimina el costo base de EKS, EC2/EBS, ECR/S3, logging y transferencia aplicable.
