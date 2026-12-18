# Modelo de datos inicial

**Estado:** Propuesta lógica consolidada con decisiones aprobadas. Una instancia PostgreSQL compartida con esquemas lógicos; deployment AWS dentro de Kubernetes con PVC. Propuesta de evaluaciones explícitas para hacer cumplir la unicidad solicitada.

## Esquemas propuestos

Se proponen esquemas `identity`, `academic` y `analytics` en una base PostgreSQL. La capacidad de controlar permisos a nivel esquema no reemplaza autorización de API. Si la herramienta de migraciones elegida no gestiona bien esquemas múltiples, usar prefijos/tablas bajo una sola base requiere aprobación.

### `identity`

- `users(id UUID PK, email TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL, password_hash TEXT NOT NULL, role ENUM(admin,teacher,student), is_active BOOLEAN NOT NULL, created_at, updated_at)`.
- Contraseña nunca retornada por API; persistir hash Argon2id con parámetros seguros de biblioteca mantenida (parámetros concretos a fijar al implementar).
- Vinculación relacional: `teacher_profiles(user_id PK/FK identity.users, teacher_id UNIQUE FK academic.teachers)` y `student_profiles(user_id PK/FK identity.users, student_id UNIQUE FK academic.students)`. CHECK/trigger o validación transaccional de aplicación garantiza que roles teacher/student tienen exactamente su relación correspondiente y admin no tiene profile académico. Se necesita definir la estrategia de FK entre esquemas/migraciones.

### `academic`

- `students(id UUID PK, student_code TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL, email TEXT NULL, is_demo BOOLEAN NOT NULL DEFAULT true, created_at)`.
- `teachers(id UUID PK, user_id UUID UNIQUE FK identity.users, display_name TEXT NOT NULL, is_demo BOOLEAN NOT NULL DEFAULT true)`.
- `periods(id UUID PK, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, start_date DATE NOT NULL, end_date DATE NOT NULL, CHECK(start_date <= end_date))`.
- `courses(id UUID PK, code TEXT NOT NULL, name TEXT NOT NULL, period_id UUID FK periods, teacher_id UUID FK teachers, UNIQUE(code,period_id))`.
- `enrollments(id UUID PK, student_id UUID FK students, course_id UUID FK courses, created_at, UNIQUE(student_id,course_id))`.
- `evaluations(id UUID PK, course_id UUID FK courses, code TEXT NOT NULL, name TEXT NOT NULL, weight NUMERIC(5,2) NULL, UNIQUE(course_id,code))`. Un único intento/calificación por evaluación; múltiples evaluaciones explícitas representan componentes diferentes de la nota.
- `grades(id UUID PK, enrollment_id UUID FK enrollments, evaluation_id UUID FK evaluations, score NUMERIC(4,2) NOT NULL CHECK(score BETWEEN 0 AND 20), created_by UUID FK identity.users, updated_by UUID FK identity.users, created_at, updated_at, UNIQUE(enrollment_id,evaluation_id))`.
- Restricción adicional: `enrollments.course_id` debe coincidir con `evaluations.course_id`. Puede implementarse con FK compuesta (UNIQUE `(id,course_id)` y pareja referenciada) o validación transaccional del servicio; preferir FK compuesta para integridad declarativa.

`UNIQUE(enrollment_id,evaluation_id)` evita duplicar notas de una misma matrícula/evaluación; no existen intentos repetidos. Email de estudiante es opcional. Si se requieren recuperaciones/intentos, deben ser evaluaciones diferenciadas aprobadas explícitamente. Estudiantes, cursos y periodos tienen datos ficticios; usuario demo no implica credenciales compartidas.

### `analytics`

- `course_period_metrics(period_id, course_id, student_count, graded_count, average_score, passed_count, failed_count, pass_rate, fail_rate, threshold, computed_at, source_run_id)`; PK compuesta `(period_id,course_id)` más versión/run si se necesita historial.
- `period_metrics(period_id, student_count, course_count, graded_count, average_score, passed_count, failed_count, pass_rate, fail_rate, threshold, computed_at, source_run_id)`.
- `academic_settings(key TEXT PK, value NUMERIC, period_id UUID NULL, updated_by UUID, updated_at)` para umbral configurable; valor inicial 11. Debe decidirse si configuración única/global o por periodo y qué rol puede cambiarla. Si es global MVP, una fila singleton evita ambigüedad.
- Distribución puede calcularse al consultar o materializar agregados; no almacenar snapshots de bins hasta acordar intervalos.

Los `NUMERIC` y tasas se almacenan con precisión definida (p.ej. tasas en decimal 0–1) y se redondean en la API; escala final pendiente.

## Relaciones

```text
identity.users 1──0..1── teacher_profiles 0..1──1 academic.teachers
identity.users 1──0..1── student_profiles 0..1──1 academic.students
periods 1──N courses 1──N enrollments N──1 students
courses 1──N evaluations 1──N grades N──1 enrollments
courses/periods 1──N analytics aggregates (reconstruibles desde fuente)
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
- Política de borrado/retención y pseudonimización no definida; como los datos son sintéticos, no inventar requisitos adicionales.

## Decisiones antes de migraciones

Precisión/escala decimal, si threshold es global o por periodo y quién lo cambia, pesos de evaluación y fórmula para el promedio final, relación docente-historial, y estrategia de migración entre esquemas. Fórmula sugerida solo si se aprueba: promedio simple de notas registradas; no se asume ponderación por ausencia de requisito. No hay código ni migraciones creados todavía.
