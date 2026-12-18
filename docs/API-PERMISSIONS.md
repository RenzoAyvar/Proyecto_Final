# Matriz de permisos

| Operación | Administrador | Docente | Estudiante |
|---|---:|---:|---:|
| Usuarios y cuentas | CRUD/desactivación | Sin acceso | Sin acceso |
| Periodos | CRUD | Lectura | Lectura |
| Cursos | CRUD | Lectura/lectura asignada | Lectura |
| Estudiantes | CRUD/perfil | Lectura | Solo su matrícula |
| Docentes | CRUD/perfil | Lectura propia | Sin acceso |
| Matrículas | Crear/listar | Crear/listar | Solo propias |
| Evaluaciones | CRUD | Listar | Listar |
| Calificaciones | Crear/actualizar/listar | Crear para sus cursos/listar | Solo propias |
| Analytics | Lectura agregada | Lectura agregada | Sin acceso |

Todas las rutas protegidas responden 401 sin token válido y 403 cuando el rol no
está autorizado. Los tokens se verifican con firma HS256, emisor, audiencia,
expiración y coincidencia entre el rol del token y el rol persistido.
