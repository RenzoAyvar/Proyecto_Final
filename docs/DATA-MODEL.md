# Modelo de datos inicial

**Estado:** Modelo lógico aprobado para preparar PR1. Planificado, no implementado. Una instancia PostgreSQL compartida con esquemas lógicos; deployment AWS dentro de Kubernetes con PVC queda para una fase posterior autorizada.

## Esquemas propuestos

Se proponen esquemas `identity`, `academic` y `analytics` en una base PostgreSQL. La capacidad de controlar permisos a nivel esquema no reemplaza autorización de API. Si la herramienta de migraciones elegida no gestiona bien esquemas múltiples, usar prefijos/tablas bajo una sola base requiere aprobación.

### `identity`

- `users(id UUID PK, email TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL, password_hash TEXT NOT NULL, role ENUM(admin,teacher,student), is_active BOOLEAN NOT NULL, created_at, updated_at)`.
- Contraseña nunca retornada por API; persistir hash Argon2id con parámetros seguros de biblioteca mantenida.
- No usar tablas `teacher_profiles` ni `student_profiles`. La relación canónica nace en las tablas académicas: `academic.teachers.user_id` y `academic.students.user_id`, ambas FK UNIQUE hacia `identity.users.id`.
- Esta dirección evita dependencias circulares: primero se migran usuarios; después se crean estudiantes/docentes con sus FK.
- `UNIQUE(user_id)` garantiza como máximo una entidad académica por usuario. La aplicación debe conservar `users.role=teacher` con `teachers.user_id` y `users.role=student` con `students.user_id`; el administrador no debe tener entidad académica.

### `academic`

- `students(id UUID PK, user_id UUID UNIQUE NOT NULL FK identity.users, student_code TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL, email TEXT NULL, is_demo BOOLEAN NOT NULL DEFAULT true, created_at, updated_at, is_active BOOLEAN NOT NULL DEFAULT true)`.
- `teachers(id UUID PK, user_id UUID UNIQUE NOT NULL FK identity.users, display_name TEXT NOT NULL, is_demo BOOLEAN NOT NULL DEFAULT true, created_at, updated_at, is_active BOOLEAN NOT NULL DEFAULT true)`.
- `periods(id UUID PK, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, start_date DATE NOT NULL, end_date DATE NOT NULL, CHECK(start_date <= end_date))`.
- `courses(id UUID PK, code TEXT NOT NULL, name TEXT NOT NULL, period_id UUID NOT NULL FK periods, teacher_id UUID NOT NULL FK teachers, is_active BOOLEAN NOT NULL DEFAULT true, UNIQUE(id,period_id), UNIQUE(code,period_id))`.
- `evaluations(id UUID PK, course_id UUID NOT NULL, period_id UUID NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL, weight NUMERIC(5,2) NOT NULL CHECK(weight >= 0 AND weight <= 100), is_mandatory BOOLEAN NOT NULL DEFAULT true, is_active BOOLEAN NOT NULL DEFAULT true, UNIQUE(id,course_id), FOREIGN KEY(course_id,period_id) REFERENCES courses(id,period_id), UNIQUE(course_id,period_id,code))`.
- `enrollments(id UUID PK, student_id UUID NOT NULL FK students, course_id UUID NOT NULL FK courses, created_at, updated_at, is_active BOOLEAN NOT NULL DEFAULT true, UNIQUE(id,course_id), UNIQUE(student_id,course_id))`.
- `grades(id UUID PK, enrollment_id UUID NOT NULL, course_id UUID NOT NULL, evaluation_id UUID NOT NULL, score NUMERIC(4,2) NOT NULL CHECK(score BETWEEN 0 AND 20), created_by UUID NOT NULL FK identity.users, updated_by UUID NOT NULL FK identity.users, created_at, updated_at, FOREIGN KEY(enrollment_id,course_id) REFERENCES enrollments(id,course_id), FOREIGN KEY(evaluation_id,course_id) REFERENCES evaluations(id,course_id), UNIQUE(enrollment_id,evaluation_id))`.

`UNIQUE(enrollment_id,evaluation_id)` evita duplicar notas de una misma matrícula/evaluación; no existen intentos repetidos. Email de estudiante es opcional. Si se requieren recuperaciones/intentos, deben ser evaluaciones diferenciadas aprobadas explícitamente. Estudiantes, cursos y periodos tienen datos ficticios; usuario demo no implica credenciales compartidas.

### `analytics`

- `course_period_metrics(period_id, course_id, student_count, graded_count, average_score, passed_count, failed_count, pass_rate, fail_rate, threshold, computed_at, source_run_id)`; PK compuesta `(period_id,course_id)` más versión/run si se necesita historial.
- `period_metrics(period_id, student_count, course_count, graded_count, average_score, passed_count, failed_count, pass_rate, fail_rate, threshold, computed_at, source_run_id)`.
- `academic_settings(key TEXT PK, value NUMERIC(5,2), updated_by UUID, updated_at)`; singleton global `passing_threshold`, valor inicial 11.00. Solo administrador puede actualizarlo.
- Distribución puede calcularse al consultar o materializar agregados; no almacenar snapshots de bins hasta acordar intervalos.

`NUMERIC(5,2)` se usa para pesos, notas y umbral. Tasas se expresan NUMERIC y se redondean half up a dos decimales en la API.

## Relaciones

```text
identity.users 1──0..1 academic.teachers
identity.users 1──0..1 academic.students
periods 1──N courses 1──N enrollments N──1 students
courses 1──N evaluations
courses 1──N enrollments 1──N grades 1──1 evaluations
courses/periods 1──N analytics aggregates
```

El modelo separa autenticación e identidad académica. La asignación de docente a curso y matrícula a curso es fuente de verdad para autorización; nunca aceptar el scope del token como sustituto de relaciones vigentes.

## Reglas de integridad y privacidad

- Nota entre 0 y 20; aprobación `score >= threshold`, threshold por defecto 11.
- Una matrícula vincula estudiante y curso de un periodo; curso ya pertenece a periodo.
- Una evaluación pertenece a un curso. Una nota relaciona una matrícula con una evaluación del mismo curso.
- Constraint UNIQUE(enrollment_id,evaluation_id) impide nota duplicada; cambios actualizan ese registro y guardan actor/fecha.
- Docente asignado debe coincidir con `courses.teacher_id` al escribir nota.
- Estudiante autenticado se resuelve a `students.id`; consulta propia siempre filtrada en backend.
- Seed/demo idempotente mediante claves estables y `UPSERT`/control equivalente; `is_demo=true` facilita identificar datos.
- Agregados siempre reconstruibles desde datos académicos; guardar `source_run_id` y timestamp para trazabilidad.
- Desactivación obligatoria para registros con relaciones académicas o calificaciones. Borrado físico solo si no existen relaciones; preferir claves inmutables para trazabilidad.

### Responsabilidad PostgreSQL

- Claves UNIQUE/FK garantizan una única relación usuario-estudiante o usuario-docente.
- `courses(id,period_id)` evita evaluaciones con periodos que no pertenecen al curso.
- `evaluations(id,course_id)` y las FK compuestas de `grades` garantizan que matrícula y evaluación estén en el mismo curso.
- `UNIQUE(enrollment_id,evaluation_id)` garantiza una sola nota por matrícula/evaluación.
- `CHECK(weight >= 0 AND weight <= 100)` y `CHECK(score BETWEEN 0 AND 20)` limitan rangos individuales.
- Al insertar, actualizar o desactivar una evaluación, un trigger deferrable puede validar al final de la transacción que los pesos activos sumen 100.00 para su curso/periodo.
- PostgreSQL también puede validar el periodo y el curso mediante las claves compuestas descritas; no se debe confiar solamente en validación de aplicación.

### Responsabilidad del servicio

- Antes de crear o actualizar pesos, el servicio bloquea el curso/periodo, calcula la suma de evaluaciones activas y usa una transacción única.
- Los pesos se expresan como `NUMERIC(5,2)` y se suman exactamente: `SUM(weight) = 100.00`, sin punto flotante.
- Crear, actualizar o desactivar una evaluación conserva la suma válida al confirmar la transacción.
- Una actualización parcial de peso no puede dejar el curso/periodo con una suma temporal inconsistente; el servicio rechaza o agrupa los cambios antes del commit.
- El promedio definitivo no se calcula si existe una evaluación obligatoria sin calificación o si los pesos activos no suman 100.00.
- El servicio valida roles, asignación docente, matrícula activa y coherencia académico-periodo antes de escribir una nota.
- El borrado administrativo requiere una comprobación de relaciones; ante relaciones, el endpoint de desactivación es obligatorio.

## Orden de migraciones

1. Crear el esquema `identity` y `identity.users`.
2. Crear los esquemas/tablas académicas básicas de periodos, estudiantes y docentes.
   - `students.user_id` y `teachers.user_id` pueden referenciar usuarios ya migrados.
3. Crear cursos y matrículas.
4. Crear evaluaciones con las FK compuestas hacia curso/periodo.
5. Crear calificaciones con las FK compuestas hacia matrícula/evaluación y los índices UNIQUE.
6. Crear configuraciones globales analíticas y tablas de agregados.
7. Registrar seed ficticio sólo después de crear todas las claves y triggers.

En revertir, ejecutar el orden inverso y eliminar primero calificaciones, evaluaciones, matrículas, cursos y entidades académicas antes de usuarios.

## Decisiones cerradas

- Escala NUMERIC 0–20 con dos decimales.
- Pesos NUMERIC de evaluación y suma exacta de 100.00 por curso/periodo.
- Umbral global singleton, inicial 11.00, editable solo por administrador.
- Promedio ponderado y redondeo half up a dos decimales.
- Faltantes obligatorios o pesos inválidos impiden promedio definitivo.
- No hay borrado físico con relaciones académicas/calificaciones.
