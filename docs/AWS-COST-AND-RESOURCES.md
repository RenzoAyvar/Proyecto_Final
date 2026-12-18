# Recursos AWS y arquitectura de costo mínimo para prototipo

**Estado:** estimación cualitativa alineada con arquitectura; no se crearon recursos. Región, horario, tamaños, almacenamiento, tráfico y backups aún no están definidos, así que no es una cotización total. Precios consultados en páginas oficiales el 2026-12-17: [EKS](https://aws.amazon.com/eks/pricing/), [EC2](https://aws.amazon.com/ec2/pricing/on-demand/), [EBS](https://aws.amazon.com/ebs/pricing/), [ECR](https://aws.amazon.com/ecr/pricing/), [S3](https://aws.amazon.com/s3/pricing/), [VPC](https://aws.amazon.com/vpc/pricing/) y [Elastic Load Balancing](https://aws.amazon.com/elasticloadbalancing/pricing/).

## Inventario mínimo de demostración

| Recurso | Propuesta mínima para demo | Factor de costo / riesgo |
|---|---|---|
| EKS cluster/control plane | Un clúster, versión Kubernetes con soporte estándar | AWS indica USD 0.10/h por clúster estándar o USD 0.60/h extendido; referencia de 730 horas: USD 73 o USD 438, solo plano de control |
| Worker EC2 | Un nodo pequeño para todos los pods | Horas de instancia, IPv4 pública si se asigna y volumen EBS raíz; dominio único de falla |
| PVC EBS | Un volumen cifrado de 5 GiB para StatefulSet PostgreSQL | GB-mes, IOPS/throughput si se aprovisionan; ligado a AZ; backup agrega almacenamiento/transferencia |
| ECR | Repositorios para Nginx, 3 servicios y frontend (o entrega combinada aprobada) | GB almacenados/mes, retención de imágenes y transferencia; requiere limpieza |
| S3 | Un bucket/prefijo raw para ELT | GB almacenados, requests PUT/GET/list, retención/versioning y recuperación/transferencia |
| IAM | Roles EKS/worker/workloads; rol Harness solo si se aprueba posteriormente | Los roles por sí solos normalmente no tienen tarifa directa; sí carga de seguridad/configuración |
| VPC/subnets/security groups/IGW | Red existente o nueva para el clúster | IPv4 pública y transferencia entre AZ pueden costar; endpoints pueden cobrar horas/datos |
| CloudWatch (si se habilita) | Logs mínimos de app/control plane y retención corta | Ingesta, retención y consultas; logs EKS pueden aumentar volumen |
| Load Balancer / NAT Gateway | Excluidos de topología inicial | LB cobra horas/capacidad, NAT horas/GB procesados; no crear sin autorización |

El escenario de un nodo minimiza costo, pero el usuario debe aceptar explícitamente su capacidad y riesgo. EKS cobra control plane mientras exista el cluster aunque se detengan los pods. La referencia de 730 horas excluye EC2, EBS, ECR, S3, IPv4, logs, solicitudes, transferencia e impuestos/créditos; no es el costo total esperado.

## La ruta de red es una decisión de costo y seguridad

`kubectl port-forward` evita un Application Load Balancer, pero los nodos aún deben descargar imágenes y el ELT acceder a S3. Un nodo privado requiere NAT o endpoints. El endpoint gateway para S3 no tiene cargo adicional; endpoints interface (p.ej. ECR API/DKR, CloudWatch) tienen cargos por hora y datos procesados. Una alternativa de menos servicios es usar nodo en subnet pública con IP pública y security groups sin ingreso no requerido, salida por IGW; esto agrega costo IPv4 y exposición. NAT Gateway simplifica salida privada pero cobra por hora y GB. Elegir red/salida antes de crear EKS. No se provisiona ninguna opción aquí.

## PostgreSQL en EKS y almacenamiento persistente

Usar una réplica PostgreSQL StatefulSet + PVC respaldado por EBS para la demo descartable. Costos: nodo, volumen y snapshots. Definir StorageClass/controlador CSI, cifrado, tamaño, AZ y política de retención del volumen al borrarlo. PVC no es backup: planificar dump/snapshot y prueba de restauración, definir retención y revisar que eliminar namespace/clúster no borre datos necesarios. El volumen puede persistir y seguir facturando tras limpieza; inventariar y eliminar solo tras decidir el destino de los datos. Una réplica/nodo no tiene failover y puede quedar indisponible ante fallo de nodo/AZ.

## Controles de costo previos a trabajar en AWS

- Elegir región y estimar topología exacta con AWS Pricing Calculator; registrar horas de uso y supuestos.
- Acordar límite de gasto y calendario de demostración; detener/eliminar clúster entre demos solo después de respaldar/decidir los datos.
- Etiquetar recursos con proyecto/ambiente/responsable; configurar alertas de presupuesto si están disponibles (avisan, no limitan el gasto).
- Fijar tags de imágenes y política de ciclo de vida de ECR/S3/logs/snapshots.
- Revisar volúmenes EBS, snapshots, imágenes ECR, objetos S3, IP públicas, balanceadores y NAT residuales tras cleanup.
- Preferir Compose local hasta necesitar despliegue AWS; revisar la arquitectura no requiere recursos cloud facturables.

## Configuración manual y bloqueos de aprobación

Cuenta y región AWS; cuotas; topología de red y salida de nodos; clase/cantidad de nodos; tamaño/AZ/clase del PVC PostgreSQL, backup/restauración y retención; acceso al endpoint EKS; bucket S3, retención y cifrado; ciclo de vida ECR; confianza de roles IAM y mínimo privilegio; retención de logs; gasto máximo; responsable y proceso de limpieza. Confirmar también aceptación de un solo nodo, porque no ofrece alta disponibilidad. No crear recursos hasta aprobar estimación y procedimiento de limpieza.

## Decisiones cerradas de recursos

- Un nodo de trabajo para el prototipo.
- PostgreSQL dentro del clúster con un PVC inicial de 5 GiB.
- Sin alta disponibilidad por diseño de un nodo y una réplica PostgreSQL.
- Respaldo/restauración manual con `pg_dump`/`pg_restore`.
- Sin Load Balancer ni NAT Gateway sin autorización previa.
- Sin infraestructura AWS creada en la fase documental.
