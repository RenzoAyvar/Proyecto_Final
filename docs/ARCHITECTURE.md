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

Identity emite JWT HS256 con expiración de 30 minutos y sin refresh tokens. El secreto se obtiene exclusivamente de variables de entorno o configuración segura. Argon2id protege contraseñas. Academic y Analytics validan firma y claims con el mismo secreto protegido. Autorización siempre en backend con relaciones vigentes de curso/matrícula; frontend solo refleja permisos. Logout elimina el token del cliente y no revoca JWT existentes antes de expirar.

Nginx resuelve rutas hacia servicios internos. No reemplaza autorización ni validación JWT de cada endpoint.
Identity comprueba en PostgreSQL que la cuenta siga activa y que el rol del token coincida con el rol actual. La desactivación o un cambio de rol invalida inmediatamente el uso del token anterior; logout no lo revoca. Un token sustraído de una cuenta todavía activa sigue válido hasta expirar.

## PostgreSQL dentro de Kubernetes: limitaciones

Esta elección cumple el prototipo, pero PostgreSQL en pod StatefulSet con PVC implica responsabilidad operativa del equipo:

- El PVC inicial debe ser de 5 GiB y no garantiza backups recuperables. El respaldo se realiza manualmente con `pg_dump` y la restauración con `pg_restore`; ambas deben probarse.
- El almacenamiento EBS normalmente está ligado a una zona de disponibilidad. Si el pod se programa en otra AZ, puede quedar pendiente; una topología de un nodo reduce movimiento pero también reduce disponibilidad.
- Actualizaciones de imagen, corrupción, pérdida del PVC o error de operador pueden provocar interrupción o pérdida de datos; Kubernetes no configura automáticamente HA de base de datos.
- Si el clúster/nodo se elimina o el PVC se borra por política/acción, los datos pueden perderse. No asumir retención o borrado automático sin revisar StorageClass y reclaim policy.
- Sin réplicas/failover, reinicio y restauración son manuales. No alojar datos reales ni usarlo como producción.
- El pipeline debe ordenar migraciones/backup y no ejecutar múltiples Jobs concurrentes que alteren el esquema.

Para demostración, StatefulSet de una réplica + PVC y procedimiento explícito de inicialización/backup/restore es el patrón propuesto. Especificar StorageClass (EBS CSI y permisos/add-on si aplica), tamaño, AZ, reclaim policy y retención antes de manifiestos. Operar EBS CSI puede requerir roles/add-on de EKS; costo y permisos deben incorporarse.

## Riesgo de un único nodo

Un worker node reduce costo EC2, pero crea punto único de falla y limita capacidad: caída/mantenimiento del nodo detiene Nginx, servicios y PostgreSQL; los pods no pueden reubicarse a otro worker inexistente. El PVC puede quedar ligado a AZ, y CPU/memoria disputadas pueden degradar toda la demo. El control plane EKS sigue teniendo cargo por separado. No ofrece alta disponibilidad ni aislamiento de fallos. Esta decisión es parte del prototipo y debe aceptar su riesgo.

## Observabilidad y despliegue

Deployments para stateless services/Nginx; StatefulSet para PostgreSQL; ClusterIP Services internos; ConfigMaps para configuración no sensible; secretos suministrados fuera del repo según mecanismo aprobado. Probes health/readiness, límites de recursos y logs sanitizados. Job para seed/ELT/migración solo si una ejecución controlada lo justifica. Instrucciones EKS deben incluir crear/verificar/eliminar y datos del PVC; no escribir pasos ambiguos de cleanup.

## Decisiones cerradas y preparación posterior

1. JWT: HS256, 30 minutos, sin refresh tokens ni denylist. Logout solo del cliente.
2. Umbral: global, configurable por administrador, inicial 11.00.
3. Cálculo: dos decimales, half up, promedio ponderado y pesos totales exactos de 100 %.
4. PostgreSQL: una réplica, PVC inicial de 5 GiB, un nodo, sin HA, backup/restauración manual.
5. AWS todavía sin crear: región, tipo de nodo, StorageClass, red, bucket S3 y retención requieren aprobación posterior.
6. Harness: implementación y conectores requieren configuración manual real; no se inventan identificadores ni secretos.

La demostración local y la arquitectura de 3 servicios son viables. La exposición port-forward evita un LB, pero no elimina el costo base de EKS, EC2/EBS, ECR/S3, logging y transferencia aplicable.
