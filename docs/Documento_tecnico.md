# Documentación Técnica del Proyecto: BioPet Manager
**Asignatura**: Base de Datos / Ciencia de Datos  
**Instancia de Evaluación**: Parcial Académico  
**Perfil de la Audiencia**: Tribunal Examinador e Ingenieros de Software  

---

## 1. Idea de la Aplicación (BioPet Manager)

**BioPet Manager** es una plataforma políglota de gestión de salud animal diseñada para digitalizar la interacción clínica entre propietarios de mascotas y profesionales veterinarios. La aplicación no pretende ser una agenda genérica de mascotas, sino un **asistente clínico digital integrado**. 

El sistema consolida el historial médico, vacunas, evolución biométrica (peso), recordatorios de medicación y estudios en un único repositorio. Mediante una lógica de autenticación centralizada por DNI, el backend asocia y mapea automáticamente el perfil del dueño con todas sus mascotas registradas en una interfaz unificada, permitiendo la gestión independiente de cada paciente sin fricción.

---

## 2. Necesidades que Satisface

La aplicación aborda las siguientes ineficiencias del sector veterinario:

1. **Fragmentación y pérdida de datos**: Reemplaza las libretas sanitarias y carnets de vacunación físicos en papel (propensos a pérdidas y deterioro) por un registro inmutable en la base de datos.
2. **Falta de adherencia a tratamientos farmacológicos**: Mitiga los olvidos de dosis y horarios mediante la autogeneración de alertas y recordatorios de medicación.
3. **Falta de trazabilidad y pre-consulta ineficiente**: Permite a los veterinarios conocer de antemano el motivo del turno cargado por el secretario o cliente, y despliega alertas críticas inmediatas (alergias, condiciones crónicas) al abrir la ficha clínica antes de prescribir.
4. **Falta de monitoreo biométrico continuo**: Resuelve la dificultad para detectar variaciones anómalas de peso en el tiempo mediante la visualización de curvas de crecimiento interactivas.

---

## 3. Tecnologías Utilizadas y sus Ventajas

El sistema implementa una **arquitectura de persistencia políglota** con los siguientes componentes:

### A. SQLite (Entorno de Desarrollo)
*   **Propósito**: Base de datos relacional local que almacena los datos estructurados transaccionales (clientes, mascotas, veterinarios, consultas, turnos y estudios).
*   **Ventajas**: Serverless (sin necesidad de configurar un servidor independiente), transacciones ACID nativas, portabilidad absoluta mediante un único archivo `.db` y nula sobrecarga de latencia.

### B. PostgreSQL en Supabase (Entorno de Producción)
*   **Propósito**: Sustituto natural de SQLite para entornos distribuidos.
*   **Ventajas**: Base de datos relacional basada en la nube con soporte nativo para PostgreSQL. Escalabilidad vertical/horizontal, backups automatizados y capacidades de comunicación en tiempo real. 
*   *Nota de Diseño*: La aplicación está parametrizada mediante la variable `MODO_DATABASE`, permitiendo la migración transparente de SQLite a Supabase simplemente cambiando un flag de configuración.

### C. MongoDB
*   **Propósito**: Base de datos documental (NoSQL) que persiste la colección `historial_chat` para el asistente virtual.
*   **Ventajas**: Flexibilidad de esquemas para almacenar documentos JSON semiestructurados donde las conversaciones varían de longitud en el tiempo. Rápida velocidad de inserción y lectura al evitar operaciones complejas de JOIN relacionales para la mensajería de chat.
*   *Resiliencia*: Si el servidor de MongoDB local o remoto se encuentra inaccesible, el backend degrada de forma transparente a memoria de sesión sin interrumpir la experiencia de usuario.

### D. Python & Streamlit
*   **Propósito**: Lenguaje de backend/análisis y framework de UI.
*   **Ventajas**: Permite construir interfaces web de alta velocidad directamente en Python, facilitando la renderización de dataframes, gráficos lineales de evolución y la interacción del chat de forma reactiva.

### E. Fuzzy String Matching (`difflib`)
*   **Propósito**: Algoritmo de comparación y distancia de cadenas de texto implementado en la lógica del chatbot clínico.
*   **Ventajas**: Funciona en memoria y no requiere librerías externas pesadas. Ofrece tolerancia a fallas de escritura comunes en interfaces móviles.

---

## 4. Explicación del Diagrama Entidad-Relación (DER) y la Base de Datos

El motor de BioPet Manager es una base de datos relacional diseñada bajo el estándar de la **Tercera Forma Normal (3NF)**. Su estructura asegura la integridad referencial y elimina la redundancia de datos.

### Entidades Principales:
*   **Cliente**: Almacena datos personales del propietario (`IDCliente`, `DNI`, `Nombres`, `Apellidos`, `Correo`, `Password`, `TelefonoMovil`, `Direccion`).
*   **Mascota**: Representa los pacientes (`IDMascota`, `Nombre`, `Raza`, `FechaNacimiento`, `Peso_Actual`, `Descripcion`). Mapeada a un `IDCliente` (Relación 1 a N, un cliente puede tener muchas mascotas, pero una mascota pertenece a un solo cliente).
*   **Veterinario**: Registra los profesionales médicos (`IDVeterinario`, `NombreCompleto`, `Password`).
*   **Consulta**: Entidad transaccional central que registra cada visita médica (`IDConsulta`, `IDMascota`, `IDVeterinario`, `Fecha`, `Sintomas`, `Diagnostico`).
*   **Medicacion_Activa**: Registra los tratamientos farmacológicos vinculados a una consulta (`IDMedicacion`, `IDMascota`, `IDConsulta`, `NombreMedicina`, `Dosis`, `Frecuencia`, `Duracion`).
*   **Estudio_Clinico**: Almacena las órdenes de laboratorio, radiografías o estudios médicos asociados a una consulta (`IDEstudio`, `IDConsulta`, `TipoEstudio`, `FechaProgramada`, `Resultado`, `Estado`).
*   **Recordatorio**: Entidad reactiva que almacena las alertas del cliente (`IDRecordatorio`, `IDMascota`, `Tipo`, `FechaHora`, `Estado`).

---

## 5. Partes Complicadas e Inteligencia de Datos (La "Parte Difícil")

Durante el desarrollo, nos enfrentamos a desafíos de diseño lógico y de integración que resolvimos mediante técnicas de bases de datos avanzadas:

### A. Resolución de Relaciones Muchos a Muchos (N:M)
Para evitar la redundancia y garantizar la consistencia, normalizamos relaciones complejas:
1.  **`Veterinario_Especialidad`**: Un veterinario puede poseer múltiples especialidades, y una especialidad puede pertenecer a varios veterinarios. Esta tabla intermedia asocia `IDVeterinario` con `IDEspecialidad`. Si un veterinario modifica su número telefónico, se edita una sola vez en la tabla `Veterinario` y se propaga automáticamente, sin afectar ni duplicar sus especialidades.
2.  **`Turno_Motivo` y `MotivoTurno`**: En lugar de guardar el motivo del turno como texto libre (lo que introduce inconsistencias en las búsquedas y reportes), creamos un catálogo estandarizado en `MotivoTurno` y lo enlazamos al turno mediante la tabla intermedia.

### B. Trigger por Software para la Automatización de Recordatorios
La automatización de alertas críticas no depende de la acción manual del usuario. Cuando el veterinario prescribe una medicación ingresando la frecuencia y duración, el backend ejecuta un bucle que calcula los timestamps de tomas futuras e inserta automáticamente múltiples registros en la tabla `Recordatorio` para la vista del cliente.

### C. Consultas SQL Complejas (JOINs y Agregaciones)
Para consolidar la vista clínica de la mascota en el consultorio veterinario y alimentar el contexto del Asistente Virtual, se construyeron consultas relacionales optimizadas:

*   **Query para enlazar Consultas y Estudios Clínicos asociados**:
    ```sql
    SELECT e.IDEstudio, m.Nombre as Mascota, e.TipoEstudio, e.FechaProgramada, e.Resultado, e.Estado
    FROM Estudio_Clinico e
    JOIN Consulta c ON e.IDConsulta = c.IDConsulta
    JOIN Mascota m ON c.IDMascota = m.IDMascota
    ORDER BY e.FechaProgramada DESC;
    ```
*   **Query para recuperar turnos diarios de un profesional**:
    ```sql
    SELECT t.Hora, c.Nombres || ' ' || c.Apellidos as Dueño, m.Nombre as Mascota, t.Motivo, t.Estado
    FROM Turno t
    JOIN Mascota m ON t.IDMascota = m.IDMascota
    JOIN Cliente c ON m.IDCliente = c.IDCliente
    WHERE t.IDVeterinario = ? AND t.Fecha = ?
    ORDER BY t.Hora ASC;
    ```

### D. Tolerancia a Errores Ortográficos (Algoritmo Fuzzy Matching)
El chatbot lee la base de datos clínica relacional en base al `IDMascota` activo y responde de forma contextualizada. Para evitar fallas de reconocimiento por errores tipográficos al escribir, implementamos la librería `difflib`:
*   El parser tokeniza el mensaje en palabras limpias.
*   Compara palabras de longitud mayor o igual a 4 caracteres contra los catálogos de intención mediante `difflib.get_close_matches` usando un umbral (`cutoff`) de `0.72`.
*   Esto mapea palabras mal deletreadas (ej: *"estudeos"*, *"estidos"*, *"vauca"*, *"pesaa"*) a las categorías correctas de la base de datos (`estudios`, `vacunas`, `peso`), garantizando una experiencia de usuario robusta y sin interrupciones.

---

## 6. Herramientas y Conceptos de Clase Aplicados

El proyecto materializa de forma directa los siguientes contenidos dictados en la cursada:
1.  **Diseño de Esquemas y Modelado de Datos**: Aplicación del modelo Entidad-Relación y definición de restricciones de dominio (tipos de datos, nulidad, unicidad).
2.  **Normalización**: Transformación del modelo para cumplir con la Tercera Forma Normal (3NF), eliminando la redundancia y previniendo anomalías de inserción, actualización y borrado.
3.  **Álgebra Relacional en la Práctica**: Uso intensivo de proyecciones, selecciones y operaciones de reunión (`JOIN`) de múltiples tablas para consolidar la información.
4.  **Arquitectura Políglota de Persistencia**: Implementación práctica de base de datos híbrida (SQL relacional para transacciones y NoSQL para datos de conversación flexibles).

---

## 7. Funciones de la Aplicación y su Aplicación Diaria

### Perfil: Cliente (Dueño de Mascota)
*   **Grilla de Recordatorios**: En su día a día, el dueño abre la app y visualiza si tiene vacunas o tomas de remedios pendientes hoy.
*   **Gráficos Biométricos**: Al pesar a la mascota en la veterinaria, la curva de peso se actualiza linealmente para verificar que el animal crezca de forma saludable.
*   **Turnos Autogestionados**: Permite agendar una cita eligiendo un motivo predefinido, el cual se inserta como recordatorio en su panel.
*   **Asistente Clínico 💬**: Permite chatear directamente en la app para consultar dosis de medicamentos o cuándo toca la próxima vacuna sin tener que buscar en la ficha clínica manualmente.

### Perfil: Veterinario / Secretario
*   **Gestión de Agenda Diaria**: Permite visualizar la lista de pacientes a atender hoy y el motivo exacto de su consulta.
*   **Pre-Consulta (Alertas Críticas)**: Al cargar la ficha del animal, la app muestra un banner de seguridad llamativo si la mascota tiene alergias (ej: *Alergia a la Penicilina*), evitando errores fatales de medicación en el consultorio.
*   **Consultorio Digital y Estudios**: Facilita registrar los síntomas, diagnósticos, recetar medicación activa y cargar estudios clínicos adjuntando documentos o imágenes directamente.

---

## 8. Conclusiones

*   **Estabilidad del Software**: Un sistema es tan sólido como la base de datos que lo soporta. El diseño normalizado (3NF) de BioPet Manager garantiza que la información clínica no sea redundante y permanezca libre de anomalías.
*   **Arquitectura Híbrida como Estándar Moderno**: La combinación de SQLite/PostgreSQL y MongoDB demuestra ser altamente eficiente. Separa la carga transaccional pesada de la clínica de la carga conversacional semiestructurada del chat de asistencia.
*   **La Lógica de Negocio y UX**: La automatización de procesos mediante triggers lógicos (generación automática de recordatorios de medicamentos) y algoritmos de tolerancia a errores (`difflib`) eleva la calidad de un desarrollo académico a un producto de software profesional.

---

## 9. Mejoras a Futuro (Para una Versión 2.0)

Para escalar BioPet Manager a un producto comercial de gran envergadura, se proponen las siguientes mejoras:

1.  **Migración Completa a la Nube (Producción)**: Migrar el almacenamiento documental de MongoDB local a una instancia de MongoDB Atlas en la nube, y consolidar la base relacional en Supabase para habilitar accesos simultáneos y concurrentes a nivel país.
2.  **Integración de Inteligencia Artificial Generativa (RAG)**: Reemplazar el chatbot basado en reglas y diccionarios de palabras clave por un LLM (mediante la API de Gemini) utilizando técnicas de Generación Aumentada por Recuperación (RAG) sobre el historial clínico de SQLite. Esto permitiría diagnósticos asistidos más complejos y un lenguaje natural conversacional ilimitado.
3.  **Notificaciones Push en Tiempo Real**: Incorporar un servicio de mensajería en la nube (como Firebase Cloud Messaging) para enviar notificaciones directas al dispositivo móvil del usuario cuando se acerque la hora de una toma médica o vacuna.
4.  **Auditoría y Trazabilidad Médica (Audit Logs)**: Implementar una tabla de historial de modificaciones en el esquema SQL que registre qué usuario y en qué momento realizó cambios sobre la ficha de un paciente, asegurando cumplimiento legal y responsabilidad civil clínica.
