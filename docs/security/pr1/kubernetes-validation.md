# Validación estática de manifiestos Kubernetes

## Entorno y alcance

- Fecha: 2026-12-18.
- Alcance: documentos bajo `k8s/`.
- No se creó ni contactó un clúster Kubernetes o recurso AWS.
- `kubectl` client 1.29.2 está instalado; no hay API server/contexto activo.

## Controles locales

PyYAML parseó los cuatro manifiestos: 16 recursos YAML. La revisión local de los
manifiestos comprobó namespaces, selectores frente a labels, puertos de Service
frente a puertos de contenedor, referencias ConfigMap/Secret y claves, probes,
requests/limits, PVC, tipos de Service e imágenes.

Resultado: los selectores y puertos revisados coinciden; todas las cargas
namespaced usan `edutrack`; Services son internos y no hay `LoadBalancer`; el
StatefulSet declara PVC `ReadWriteOnce` de 5 GiB; las aplicaciones declaran
readiness/liveness y recursos; las referencias de ConfigMap/Secret apuntan a
claves declaradas. El Secret del repositorio contiene solo valores marcador.
Las seis imágenes de aplicación/migración con `example.invalid` son
intencionalmente placeholders y deben sustituirse antes del despliegue.

Esta fue una revisión YAML/estática local; no se ejecutó un validador de schema
contra un API server.

## Requiere clúster

`kubectl` cliente 1.29.2 está disponible, pero `kubectl config current-context`
indica que no hay contexto configurado. No se verificó la admisión del API
server, la disponibilidad de StorageClass y EBS CSI, el bind/resize del PVC, el
pull de ECR, el scheduling, la ejecución del Job ni la respuesta real de probes
y Services. Estos controles requieren un clúster aprobado y no se simulan.
