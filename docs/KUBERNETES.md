# Despliegue Kubernetes / EKS

Los manifiestos de [k8s/](../k8s/) no crean ni configuran un clúster AWS. Antes
de usar EKS, crea el clúster mediante el proceso aprobado y configura
`kubectl` para el contexto correcto. Las imágenes por defecto usan
`example.invalid` deliberadamente y no son desplegables; deben reemplazarse con
el registro ECR y tag aprobados.

## Validación local

Desde la raíz, parsear todos los documentos YAML y ejecutar los controles
estáticos registrados en `docs/security/pr1/kubernetes-validation.md`. La
validación del API server, StorageClass/EBS CSI, pull desde ECR, probes y PVC
requiere un clúster autorizado. No crear un clúster para validar estos archivos.

## Preparar despliegue autorizado

1. Construir y publicar las imágenes solo después de recibir aprobación AWS.
   La imagen `edutrack-db-migrate` se construye desde `database/Dockerfile`;
   las otras imágenes tienen Dockerfiles en sus directorios de servicio.
2. Usa un registry/tag ECR reales en una copia temporal de los manifiestos.
   Reemplaza el host `example.invalid` y el tag `latest`; no guardes credenciales
   de AWS ni secretos en esa copia ni en Git.
3. Configura el secreto `edutrack-secrets` con un mecanismo protegido y valores
   reales autorizados. El YAML del repositorio contiene exclusivamente valores
   marcadores y no debe usarse para un despliegue real sin sustituirlos.
4. Aplica en orden: `00-namespace-config.yaml`, `10-postgres.yaml`, espera al
   pod PostgreSQL Ready, `15-database-migration.yaml`, espera al Job
   `db-migrate` Complete y finalmente `20-services.yaml`.
5. Verifica los Deployments, Services, Job y PVC antes de exponer acceso.

Ejemplo de verificación, solo para un clúster previamente autorizado:

```powershell
kubectl get deployments,services,jobs,pvc -n edutrack
kubectl wait --for=condition=Ready pod -l app=postgres -n edutrack --timeout=180s
kubectl wait --for=condition=Complete job/db-migrate -n edutrack --timeout=300s
kubectl port-forward -n edutrack service/gateway 8080:80
```

Los Services son `ClusterIP`; no se incluye Ingress ni `LoadBalancer`. El
StatefulSet utiliza una réplica y PVC de 5 GiB, sin alta disponibilidad. La
retención del volumen, backup y restauración deben verificarse antes de crear
recursos AWS. No ejecutar `kubectl delete` ni eliminar PVC/namespace sin revisar
el estado y la retención de datos.
