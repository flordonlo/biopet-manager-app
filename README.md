# BioPet Manager

Plataforma web de gestión de salud animal que conecta a dueños de mascotas y veterinarios sobre una misma historia clínica, actualizada en tiempo real.

Trabajo final de **Ciencia de Datos para Medicina I** · Ingeniería Biomédica · Universidad Austral · 2026

<img width="1100" height="619" alt="arquitectura" src="https://github.com/user-attachments/assets/2fa80477-31fc-450a-b586-cbd1a2e9d38d" />


## Problema

La salud animal todavía se gestiona en papel: historiales dispersos, dosis olvidadas y veterinarios que atienden sin conocer alergias o tratamientos previos.

## Funcionalidades

- **Portal del dueño:** ficha completa de cada mascota con peso, consultas, medicación activa, estudios y vacunas.
- **Portal del veterinario:** agenda diaria, vista de todos los pacientes, carga de consultas, recetas y estudios, y alerta de alergias antes de recetar.
- **Recordatorios automáticos:** al cargar una receta se generan todos los recordatorios de la medicación según frecuencia y duración, con aviso por correo electrónico.
- **Curva de peso** para detectar cambios a lo largo del tiempo.
- **Turnos** autogestionados, con motivo de consulta.
- **Asistente por chat** por mascota, con búsqueda tolerante a errores ortográficos (difflib) y respuestas con Gemini cuando hay una clave configurada.

## Arquitectura

Persistencia políglota:

- **PostgreSQL:** base relacional normalizada en tercera forma normal, con integridad referencial por claves foráneas y transacciones para los datos clínicos.
- **MongoDB:** historial del chatbot en documentos JSON, aislado por mascota.
- **Streamlit:** interfaz web y lógica de negocio en Python.

![Modelo relacional en tercera forma normal](imagenes/modelo_relacional.png)

![Chatbot clínico con historial en MongoDB](imagenes/chatbot.png)

## Archivos

| Archivo o carpeta | Contenido |
| --- | --- |
| `mi_app.py` | Aplicación principal en Streamlit: portales, recordatorios, turnos y gráficos. |
| `asistente.py` | Chatbot clínico: contexto de la mascota desde PostgreSQL e historial en MongoDB. |
| `notificaciones.py` | Envío de recordatorios por correo electrónico. |
| `css/global.css` | Estilos de la interfaz. |
| `base_de_datos/` | Esquema de PostgreSQL y datos de ejemplo (generados, no son personas reales). |
| `docs/` | Documento técnico, manual de arquitectura, reporte detallado, presentación y bocetos de la interfaz. |

## Cómo ejecutarlo

1. Instalar las dependencias:
   ```
   pip install -r requirements.txt
   ```
2. Crear la base en PostgreSQL: `base_de_datos/esquema_postgresql.sql` crea solo las tablas, y `base_de_datos/datos_de_ejemplo.sql` crea las tablas con datos de prueba.
3. Copiar `.streamlit/secrets.toml.example` como `.streamlit/secrets.toml` y completar las credenciales. Ese archivo no se sube al repositorio.
4. Ejecutar:
   ```
   streamlit run mi_app.py
   ```

## Equipo

Eugenia Jaime · Felicitas Soto · Florencia Donlo
