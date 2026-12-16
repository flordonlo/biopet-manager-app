import pymongo
import psycopg2
import pandas as pd
from datetime import datetime
import difflib

class ChatbotManager:
    def __init__(self, mongo_uri="", sqlite_db_path="", api_key=None):
        self.api_key = api_key
        if self.api_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                self.gemini_active = True
                self.model = genai.GenerativeModel('gemini-flash-latest')
            except Exception as e:
                print(f"Error inicializando Gemini: {e}")
                self.gemini_active = False
        else:
            self.gemini_active = False

        """
        Inicializa la conexión con MongoDB para el historial de chat,
        y almacena la ruta de SQLite para obtener el contexto clínico del paciente.
        """
        self.pg_db_uri = sqlite_db_path
        try:
            self.mongo_client = pymongo.MongoClient(mongo_uri, serverSelectionTimeoutMS=2000)
            self.db = self.mongo_client["BioPetManager"]
            self.chats_col = self.db["historial_chat"]
            # Verificar conexión
            self.mongo_client.server_info()
            self.mongo_active = True
        except Exception as e:
            print(f"⚠️ No se pudo conectar a MongoDB. El historial de chat será temporal (en memoria de sesión). Error: {e}")
            self.mongo_active = False

    def obtener_historial(self, id_cliente, id_mascota):
        """
        Recupera el historial de chat desde MongoDB para la mascota y cliente actuales.
        Si MongoDB no está activo, devuelve una lista vacía.
        """
        if not self.mongo_active:
            return []
        session_id = f"cli_{id_cliente}_pet_{id_mascota}"
        doc = self.chats_col.find_one({"session_id": session_id})
        return doc["mensajes"] if doc else []

    def guardar_mensaje(self, id_cliente, id_mascota, remitente, contenido):
        """
        Guarda un nuevo mensaje en la conversación dentro de MongoDB.
        """
        if not self.mongo_active:
            return
        session_id = f"cli_{id_cliente}_pet_{id_mascota}"
        nuevo_mensaje = {
            "remitente": remitente,
            "contenido": contenido,
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        self.chats_col.update_one(
            {"session_id": session_id},
            {
                "$setOnInsert": {"idCliente": id_cliente, "idMascota": id_mascota},
                "$push": {"mensajes": nuevo_mensaje}
            },
            upsert=True
        )

    def obtener_contexto_mascota(self, id_mascota):
        """
        Obtiene los datos clínicos de la mascota desde SQLite para alimentar el contexto del bot.
        """
        conn = psycopg2.connect(self.pg_db_uri)
        cursor = conn.cursor()
        
        # 1. Datos básicos
        cursor.execute("SELECT Nombre, Raza, Peso_Actual, FechaNacimiento FROM Mascota WHERE IDMascota = %s", (id_mascota,))
        pet_info = cursor.fetchone()
        if not pet_info:
            conn.close()
            return None
        
        nombre, raza, peso, nacimiento = pet_info
        
        # Override peso with the most recent one from Seguimiento_Peso
        cursor.execute("SELECT Peso_KG FROM Seguimiento_Peso WHERE IDMascota = %s ORDER BY Fecha DESC LIMIT 1", (id_mascota,))
        latest_peso = cursor.fetchone()
        if latest_peso:
            peso = latest_peso[0]
        
        # 2. Medicacion (Activa e Historica con fechas exactas precalculadas)
        cursor.execute("""
            SELECT m.NombreMedicina, m.Dosis, m.Frecuencia, m.Duracion, c.Fecha, 
            CASE 
                WHEN m.Duracion ILIKE '%%Permanente%%' THEN NULL
                WHEN regexp_replace(m.Duracion, '\\D', '', 'g') = '' THEN NULL
                ELSE c.Fecha + ((CAST(regexp_replace(m.Duracion, '\\D', '', 'g') AS INTEGER) - 1) || ' days')::interval 
            END as FechaFin
            FROM Medicacion_Activa m 
            JOIN Consulta c ON m.IDConsulta = c.IDConsulta
            WHERE m.IDMascota = %s ORDER BY c.Fecha DESC LIMIT 15
        """, (id_mascota,))
        todas_meds = cursor.fetchall()
        
        medicaciones_activas = []
        medicaciones_pasadas = []
        import datetime
        hoy = datetime.date.today().isoformat()
        
        for m in todas_meds:
            nombre_med, dosis, frec, duracion, fecha_inicio, fecha_fin = m
            estado_str = f"{nombre_med} ({dosis}, {frec}). Inicio: {fecha_inicio}. Fin: {fecha_fin}."
            if fecha_fin and str(fecha_fin)[:10] >= hoy:
                medicaciones_activas.append(estado_str)
            else:
                medicaciones_pasadas.append(estado_str)
                
        medicaciones = f"Activas: {medicaciones_activas}. Pasadas: {medicaciones_pasadas}."
        
        # 3. Próximo turno
        cursor.execute("""
            SELECT t.Fecha, t.Hora, t.Motivo, v.NombreCompleto
            FROM Turno t 
            JOIN Veterinario v ON t.IDVeterinario = v.IDVeterinario
            WHERE t.IDMascota = %s AND t.Fecha >= CURRENT_DATE
            ORDER BY t.Fecha ASC, t.Hora ASC LIMIT 1
        """, (id_mascota,))
        proximo_turno = cursor.fetchone()
        
        # 4. Historial de Peso
        cursor.execute("SELECT Fecha, Peso_KG FROM Seguimiento_Peso WHERE IDMascota = %s ORDER BY Fecha DESC LIMIT 10", (id_mascota,))
        pesos_hist = cursor.fetchall()
        
        # 5. Recordatorios
        cursor.execute("SELECT Tipo, FechaHora, Estado FROM Recordatorio WHERE IDMascota = %s ORDER BY FechaHora DESC LIMIT 10", (id_mascota,))
        recordatorios = cursor.fetchall()
        
        # 6. Estudios clínicos
        cursor.execute("""
            SELECT e.TipoEstudio, e.FechaProgramada, e.Resultado, e.Estado
            FROM Estudio_Clinico e
            JOIN Consulta c ON e.IDConsulta = c.IDConsulta
            WHERE c.IDMascota = %s ORDER BY e.FechaProgramada DESC LIMIT 10
        """, (id_mascota,))
        estudios = cursor.fetchall()
        
        # 7. Vacunación
        cursor.execute("SELECT Fecha, NombreVacuna FROM Vacunacion WHERE IDMascota = %s ORDER BY Fecha DESC", (id_mascota,))
        vacunas = cursor.fetchall()
        
        # 8. Historial de Consultas
        cursor.execute("SELECT Fecha, Sintomas, Diagnostico FROM Consulta WHERE IDMascota = %s ORDER BY Fecha DESC LIMIT 10", (id_mascota,))
        consultas = cursor.fetchall()
        
        conn.close()
        
        return {
            "nombre": nombre,
            "raza": raza,
            "peso_actual": peso,
            "nacimiento": nacimiento,
            "medicaciones": medicaciones,
            "proximo_turno": proximo_turno,
            "pesos_hist": pesos_hist,
            "recordatorios": recordatorios,
            "estudios": estudios,
            "vacunas": vacunas,
            "consultas": consultas
        }

    def generar_respuesta(self, mensaje_usuario, id_mascota):
        """
        Analiza el mensaje del usuario y responde de forma inteligente basándose en la historia clínica real.
        Si Gemini está activo, se usa LLM; de lo contrario usa fallback por palabras clave.
        """
        import re
        contexto = self.obtener_contexto_mascota(id_mascota)
        if not contexto:
            return "Lo siento, no encontré información clínica para tu mascota."

        msg = mensaje_usuario.lower()
        nombre_pet = contexto["nombre"]
        
        # GEMINI RAG
        if self.gemini_active:
            try:
                ctx_str = f"Mascota: {nombre_pet}, Raza: {contexto['raza']}, Peso: {contexto['peso_actual']}kg, Nacimiento: {contexto['nacimiento']}. "
                ctx_str += f"Medicación: {contexto['medicaciones']}. "
                ctx_str += f"Próximo turno: {contexto['proximo_turno']}. "
                ctx_str += f"Recordatorios: {contexto['recordatorios']}. "
                ctx_str += f"Estudios: {contexto['estudios']}. "
                ctx_str += f"Vacunas: {contexto['vacunas']}. "
                ctx_str += f"Consultas previas: {contexto['consultas']}."
                
                prompt = (
                    f"Eres el asistente virtual veterinario de BioPet Manager. La fecha actual es {datetime.now().date().isoformat()}. "
                    f"Hablas directamente con el dueño de la mascota '{nombre_pet}'. "
                    f"Aquí tienes su historial clínico actual: {ctx_str}. "
                    f"Responde de forma amigable, profesional y conversacional a la siguiente pregunta del dueño basándote estrictamente en el historial clínico proporcionado: '{mensaje_usuario}'. "
                    f"Si el dueño pide un resumen general, incluye peso, medicación, vacunas y turnos de forma resumida en un párrafo. "
                    f"Nunca inventes datos médicos."
                )
                
                response = self.model.generate_content(prompt)
                return "🤖 " + response.text.strip()
            except Exception as e:
                print(f"Gemini falló: {e}")
                pass

        # Limpiar y separar el mensaje en palabras individuales
        words = re.findall(r'\b\w+\b', msg)

        # Definicin de palabras clave por categora
        keywords_med = ["medicacion", "medicamento", "remedio", "pastilla", "jarabe", "medicaciones", "medicamentos", "dosis", "receta"]
        keywords_turnos = ["turno", "cita", "veterinario", "control", "turnos", "citas", "veterinarios", "controles"]
        keywords_peso = ["peso", "gordo", "flaco", "pesa", "kg", "kilogramos", "pesos"]
        keywords_recordatorios = ["recordatorio", "pendiente", "aviso", "recordatorios", "pendientes", "avisos"]
        keywords_vacunas = ["vacuna", "vacunas", "vacunacion", "vacunacin"]
        keywords_estudios = ["estudio", "analisis", "radiografia", "radiografa", "eco", "ecografia", "ecografa", "sangre", "estudios", "anlisis", "ecografas", "radiografas"]
        keywords_consultas = ["consulta", "consultas", "historial", "visita", "visitas"]

        def coincide_categoria(palabras_clave):
            for kw in palabras_clave:
                if kw in msg: return True
            for w in words:
                if w.lower() == nombre_pet.lower(): continue
                if len(w) >= 4:
                    if difflib.get_close_matches(w, palabras_clave, n=1, cutoff=0.85):
                        return True
            return False

        # Responder sobre Medicacin
        if coincide_categoria(keywords_med):
            if contexto["medicaciones"] and ("Activas: ['" in contexto["medicaciones"] or "Pasadas: ['" in contexto["medicaciones"]):
                return f"💊 Actualmente, **{nombre_pet}** tiene este registro de medicación:\n{contexto['medicaciones']}"
            else:
                return f" 💊 No encontré registros de medicación cargados para **{nombre_pet}**."

        # Responder sobre Turnos/Citas
        elif coincide_categoria(keywords_turnos):
            if contexto["proximo_turno"]:
                fecha, hora, vet, motivo = contexto["proximo_turno"]
                return f" El prximo turno de **{nombre_pet}** es el **{fecha} a las {hora} hs** con el/la Dr/a. **{vet}** por el motivo de: *{motivo}*."
            else:
                return f" **{nombre_pet}** no tiene turnos programados prximos en el calendario."

        # Responder sobre Peso/Evolucin fsica
        elif coincide_categoria(keywords_peso):
            resp = f" El peso actual registrado de **{nombre_pet}** es de **{contexto['peso_actual']} kg**.\n"
            if contexto["pesos_hist"]:
                resp += "\n*Historial reciente de peso:* \n"
                for fecha, peso in contexto["pesos_hist"]:
                    resp += f"- El {fecha} pesaba {peso} kg.\n"
            return resp

        # Responder sobre Recordatorios
        elif coincide_categoria(keywords_recordatorios):
            if contexto["recordatorios"]:
                resp = f" Aqu tienes los recordatorios recientes de **{nombre_pet}**:\n"
                for tipo, fecha, estado in contexto["recordatorios"]:
                    estado_str = " Realizado" if estado in ("Realizado", "Completado") else " Pendiente"
                    resp += f"- **{tipo}** ({fecha}) | Estado: {estado_str}\n"
                return resp
            else:
                return f" No encontr recordatorios registrados para **{nombre_pet}**."

        # Responder sobre Vacunas
        elif coincide_categoria(keywords_vacunas):
            if contexto["vacunas"]:
                resp = f" Aqu est el historial de vacunacin de **{nombre_pet}**:\n"
                for fecha, nombre_vac in contexto["vacunas"]:
                    resp += f"- **{nombre_vac}** ({fecha})\n"
                return resp
            else:
                return f" No encontr registros de vacunas aplicadas para **{nombre_pet}**."

        # Responder sobre Estudios clnicos
        elif coincide_categoria(keywords_estudios):
            if contexto["estudios"]:
                resp = f" Aqu estn los estudios clnicos recientes de **{nombre_pet}**:\n"
                for tipo, fecha, resultado, estado in contexto["estudios"]:
                    resp += f"- **{tipo}** ({fecha}) | Estado: **{estado}** | Resultado: *{resultado}*\n"
                return resp
            else:
                return f" No encontr estudios clnicos registrados para **{nombre_pet}**."

        # Responder sobre Consultas/Historial
        elif coincide_categoria(keywords_consultas):
            if contexto["consultas"]:
                resp = f" Aqu estn las consultas mdicas recientes de **{nombre_pet}**:\n"
                for fecha, sintomas, diag in contexto["consultas"]:
                    resp += f"- **{fecha}**: Motivo/Sntomas: *{sintomas}* | Diagnstico: *{diag}*\n"
                return resp
            else:
                return f" No encontr consultas mdicas registradas para **{nombre_pet}**."

        # Saludos
        elif any(x in msg for x in ["hola", "buenas", "buen dia", "buenas tardes"]):
            return f" Hola! Soy el asistente virtual de BioPet Manager. Estoy aqu para ayudarte con la salud de **{nombre_pet}**. Puedes preguntarme sobre su **peso**, **medicaciones**, **prximos turnos**, **recordatorios/vacunas** o **estudios clnicos**."

        # Respuesta genrica pero interactiva
        else:
            return (
                f" Entiendo tu consulta sobre **{nombre_pet}**. \n\n"
                f"Como asistente de BioPet Manager, puedo darte detalles clnicos en tiempo real. Por favor, intenta preguntarme algo como:\n"
                f"- *'Qu medicacin est tomando {nombre_pet}?'*\n"
                f"- *'Cundo es el prximo turno?'*\n"
                f"- *'Cunto pesa {nombre_pet}?'*\n"
                f"- *'Qu recordatorios o vacunas tiene pendientes?'*\n"
                f"- *'Cules son sus ltimos estudios clnicos?'*\n"
                f"- *'Cul es su historial de consultas?'*"
            )

    def obtener_historial_vet(self, id_veterinario):
        """
        Recupera el historial de chat para un veterinario específico.
        """
        if not self.mongo_active:
            return []
        session_id = f"vet_{id_veterinario}"
        doc = self.chats_col.find_one({"session_id": session_id})
        return doc["mensajes"] if doc else []

    def guardar_mensaje_vet(self, id_veterinario, remitente, contenido):
        """
        Guarda un mensaje en la conversación de chat de un veterinario específico en MongoDB.
        """
        if not self.mongo_active:
            return
        session_id = f"vet_{id_veterinario}"
        nuevo_mensaje = {
            "remitente": remitente,
            "contenido": contenido,
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        self.chats_col.update_one(
            {"session_id": session_id},
            {
                "$setOnInsert": {"idVeterinario": id_veterinario},
                "$push": {"mensajes": nuevo_mensaje}
            },
            upsert=True
        )

    def generar_respuesta_vet(self, mensaje_usuario, id_veterinario):
        """
        Genera una respuesta inteligente para el veterinario. Si detecta el nombre
        de una mascota de la clínica (o un nombre muy similar), le provee su historial clínico condensado.
        """
        import re
        import string
        
        msg = mensaje_usuario.lower()
        msg_clean = re.sub(r'[^\w\s]', '', msg)
        words = msg_clean.split()
        
        conn = psycopg2.connect(self.pg_db_uri)
        cursor = conn.cursor()
        cursor.execute("SELECT IDMascota, Nombre FROM Mascota")
        mascotas = cursor.fetchall()
        conn.close()
        
        mascotas.sort(key=lambda x: len(x[1]), reverse=True)
        mascota_detectada = None
        
        # 1. Buscar coincidencia exacta usando expresiones regulares con límites de palabra
        for id_m, nombre in mascotas:
            # re.escape maneja nombres con caracteres especiales o espacios (ej. "Max 2")
            if re.search(r'\b' + re.escape(nombre.lower()) + r'\b', msg_clean):
                mascota_detectada = (id_m, nombre)
                break
                
        # 2. Si no hay coincidencia exacta, buscar similitud SOLAMENTE en las palabras que empiezan con mayúscula o si la query es corta
        if not mascota_detectada:
            nombres_mascotas = {n.lower(): (id_m, n) for id_m, n in mascotas}
            palabras_comunes = {"como", "esta", "salud", "turno", "ver", "estado", "historial", "clinico", "de", "la", "el", "que", "para"}
            for w in words:
                if len(w) >= 3 and w not in palabras_comunes:
                    matches = difflib.get_close_matches(w, nombres_mascotas.keys(), n=1, cutoff=0.85)
                    if matches:
                        match_name = matches[0]
                        mascota_detectada = nombres_mascotas[match_name]
                        break
                            
        if mascota_detectada:
            id_m, nombre = mascota_detectada
            contexto = self.obtener_contexto_mascota(id_m)
            if contexto:
                if self.gemini_active:
                    try:
                        ctx_str = f"Mascota: {nombre}, Raza: {contexto['raza']}, Peso: {contexto['peso_actual']}kg, Nacimiento: {contexto['nacimiento']}. "
                        ctx_str += f"Medicación: {contexto['medicaciones']}. "
                        ctx_str += f"Próximo turno: {contexto['proximo_turno']}. "
                        ctx_str += f"Recordatorios: {contexto['recordatorios']}. "
                        ctx_str += f"Estudios: {contexto['estudios']}. "
                        ctx_str += f"Vacunas: {contexto['vacunas']}. "
                        ctx_str += f"Consultas previas: {contexto['consultas']}."
                        
                        prompt = (
                            f"Eres el asistente clínico de IA avanzado de BioPet Manager exclusivo para veterinarios. La fecha actual es {datetime.now().date().isoformat()}. "
                            f"El veterinario te está consultando sobre el paciente '{nombre}'. "
                            f"Aquí tienes el historial clínico condensado extraído de la base de datos: {ctx_str}. "
                            f"Responde de manera técnica, concisa y muy profesional a la siguiente consulta basándote estrictamente en los datos: '{mensaje_usuario}'. "
                            f"Estructura la respuesta usando Markdown (negritas, viñetas) para una lectura clínica rápida. Nunca inventes datos médicos."
                        )
                        
                        response = self.model.generate_content(prompt)
                        return "🤖 " + response.text.strip()
                    except Exception as e:
                        print(f"Gemini falló en vet: {e}")
                        pass

                resp = f"🩺 **Historial Clínico de {nombre}**:\n\n"
                resp += f"- **Raza**: {contexto['raza']}\n"
                resp += f"- **Peso Actual**: {contexto['peso_actual']} kg\n"
                resp += f"- **Fecha de Nacimiento**: {contexto['nacimiento']}\n"
                
                if contexto["medicaciones"] and ("Activas: ['" in contexto["medicaciones"] or "Pasadas: ['" in contexto["medicaciones"]):
                    resp += f"\n💊 **Medicación:**\n  {contexto['medicaciones']}\n"
                else:
                    resp += "\n💊 *Sin medicación registrada.*\n"
                    
                if contexto["proximo_turno"]:
                    f, h, mot, v = contexto["proximo_turno"]
                    resp += f"\n📅 **Próximo Turno agendado**: {f} a las {h} hs con Dr/a. {v} (Motivo: *{mot}*)\n"

                if contexto["recordatorios"]:
                    resp += "\n🔔 **Recordatorios recientes:**\n"
                    for tipo, fecha, estado in contexto["recordatorios"]:
                        estado_str = "✅ Realizado" if estado in ("Realizado", "Completado") else "⏳ Pendiente"
                        resp += f"  * **{tipo}** - {fecha} ({estado_str})\n"

                if contexto["estudios"]:
                    resp += "\n🔬 **Estudios Clínicos recientes:**\n"
                    for tipo, fecha, resultado, estado in contexto["estudios"]:
                        resp += f"  * **{tipo}** ({fecha}) - Estado: {estado} | Resultado: {resultado}\n"

                if contexto["vacunas"]:
                    resp += "\n💉 **Historial de Vacunación:**\n"
                    for fecha, nombre_vac in contexto["vacunas"]:
                        resp += f"  * **{nombre_vac}** ({fecha})\n"

                return resp
                
        # Responder sobre Consultas/Historial
        elif coincide_categoria(keywords_consultas):
            if contexto["consultas"]:
                resp = f"🏥 Aquí están las consultas médicas recientes de **{nombre_pet}**:\n"
                for fecha, sintomas, diag in contexto["consultas"]:
                    resp += f"- **{fecha}**: Motivo/Síntomas: *{sintomas}* | Diagnóstico: *{diag}*\n"
                return resp
            else:
                return f"🏥 No encontré consultas médicas registradas para **{nombre_pet}**."

        # Saludos y respuestas generales
        if any(x in msg for x in ["hola", "buenas", "buen dia", "buenas tardes"]):
            return "🩺 Hola, Doctor/a. Soy su asistente clínico de BioPet Manager. Puede consultarme el estado rápido de cualquier mascota de la clínica escribiendo su nombre (ej: *'Ver estado de Luna'* o *'Simba'*)."
        else:
            return (
                "🩺 Como asistente virtual profesional, puedo ayudarle a buscar datos de pacientes en tiempo real.\n\n"
                "Para obtener un resumen clínico instantáneo, por favor mencione el **nombre de la mascota** en su consulta (ej: *'¿Cómo está Simba?'*)."
            )
