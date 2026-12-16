import streamlit as st
import psycopg2
import pandas as pd
import notificaciones

if not hasattr(pd, '_original_read_sql_query'):
    pd._original_read_sql_query = pd.read_sql_query

@st.dialog("Visor de Imágenes Médicas", width="large")
def show_image_modal(img_bytes):
    st.image(img_bytes, use_container_width=True)

def _patched_read_sql_query(sql, con, **kwargs):
    df = pd._original_read_sql_query(sql, con, **kwargs)
    import re
    words = re.findall(r'\b[a-zA-Z_]+\b', sql)
    case_map = {w.lower(): w for w in words}
    case_map.update({
        'idmascota': 'IDMascota', 'mascota': 'mascota', 'day': 'day', 'due\u00f1o': 'Due\u00f1o', 'due\xc3\xb1o': 'Due\u00f1o', 'due\ufffd': 'Due\u00f1o', 'dueño': 'Dueño', 'due\xf1o': 'Dueño', 'nombre': 'Nombre', 'raza': 'Raza', 
        'fechanacimiento': 'FechaNacimiento', 'idcliente': 'IDCliente',
        'idveterinario': 'IDVeterinario', 'especie': 'Especie',
        'tipo': 'Tipo', 'idturno': 'IDTurno', 'fecha': 'Fecha',
        'hora': 'Hora', 'estado': 'Estado', 'motivo': 'Motivo',
        'nombrecompleto': 'NombreCompleto', 'idconsulta': 'IDConsulta',
        'diagnostico': 'Diagnostico', 'sintomas': 'Sintomas',
        'idestudio': 'IDEstudio', 'tipoestudio': 'TipoEstudio',
        'fechaprogramada': 'FechaProgramada', 'resultado': 'Resultado',
        'idmedicina': 'IDMedicina', 'nombremedicina': 'NombreMedicina',
        'dosis': 'Dosis', 'frecuencia': 'Frecuencia', 'duracion': 'Duracion',
        'idsexo': 'IDSexo', 'descripcion': 'Descripcion',
        'idtipo': 'IDTipo', 'peso_actual': 'Peso_Actual',
        'peso_kg': 'Peso_KG', 'nombrevacuna': 'NombreVacuna'
    })
    df.columns = [case_map.get(col, col) for col in df.columns]
    return df

pd.read_sql_query = _patched_read_sql_query

from datetime import datetime, timedelta
import calendar
import altair as alt

# 1. Configuración de la pestaña del navegador
st.set_page_config(page_title="BioPet Manager", layout="wide", initial_sidebar_state="expanded")

# ─── DATABASE HELPER ───────────────────────────────────────────────────────────
def get_db():
    conn = psycopg2.connect(st.secrets["DATABASE_URL"])
    conn.autocommit = True
    try:
        # Aseguramos que Chispa (ID 92) tenga recordatorios pendientes futuros para la presentación
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM Recordatorio WHERE IDMascota = 92 AND Estado = 'Pendiente' AND FechaHora >= CURRENT_DATE")
        count = cursor.fetchone()[0]
        if count == 0:
            cursor.execute("SELECT MAX(IDRecordatorio) FROM Recordatorio")
            max_id = cursor.fetchone()[0] or 0
            
            # Recordatorio de antibiótico (en 2 días)
            fecha_med = (datetime.now() + timedelta(days=2)).strftime('%Y-%m-%d 08:00:00')
            cursor.execute("""
                INSERT INTO Recordatorio (IDRecordatorio, IDMascota, Tipo, FechaHora, Estado)
                VALUES (%s, 92, 'Medicación (Antibiótico (Metronidazol))', %s, 'Pendiente')
            """, (max_id + 1, fecha_med))
            
            # Recordatorio de control médico (en 5 días)
            fecha_control = (datetime.now() + timedelta(days=5)).strftime('%Y-%m-%d 09:30:00')
            cursor.execute("""
                INSERT INTO Recordatorio (IDRecordatorio, IDMascota, Tipo, FechaHora, Estado)
                VALUES (%s, 92, 'Control Médico', %s, 'Pendiente')
            """, (max_id + 2, fecha_control))
            conn.commit()
    except Exception:
        pass
    return conn

# ─── MEMORIA DE SESIÓN ─────────────────────────────────────────────────────────
if 'rol' not in st.session_state:
    st.session_state.rol = None  # "cliente", "veterinario" o None
if 'cliente_logueado' not in st.session_state:
    st.session_state.cliente_logueado = False
if 'cliente_id' not in st.session_state:
    st.session_state.cliente_id = None
if 'cliente_nombre' not in st.session_state:
    st.session_state.cliente_nombre = ""
if 'cliente_dni' not in st.session_state:
    st.session_state.cliente_dni = ""
if 'cliente_telefono' not in st.session_state:
    st.session_state.cliente_telefono = ""
if 'selected_pet_id' not in st.session_state:
    st.session_state.selected_pet_id = None
if 'adding_pet' not in st.session_state:
    st.session_state.adding_pet = False

for k, v in [
    ('vet_logueado', False), ('vet_id', 1), ('vet_view', 'home'), ('show_form', False),
    ('vet_nombre', ''), ('cal_mode', 'Mes'), ('cal_selected_date', datetime.now().date()),
    ('crm_selected_id', None), ('active_consultation', None),
    ('current_medications', [{"med": "", "dosis": "", "freq": "", "dur": ""}]),
    ('header_search_query', '')
]:
    if k not in st.session_state:
        st.session_state[k] = v

if 'turnos_db' not in st.session_state:
    st.session_state.turnos_db = [
        {"hora":"08:00","dueño":"Carlos Paz",   "mascota":"Luna",  "razon":"Vacunación",    "notas":"Refuerzo anual",  "estado":"Pendiente"},
        {"hora":"09:30","dueño":"Sofia Ruiz",   "mascota":"Mochi", "razon":"Control",       "notas":"Operación cadera","estado":"Confirmado"},
        {"hora":"10:30","dueño":"Maria Luz",    "mascota":"Simba", "razon":"Control",       "notas":"Post-operatorio", "estado":"Confirmado"},
        {"hora":"12:00","dueño":"Tomas Bravo",  "mascota":"Thor",  "razon":"Urgencia",      "notas":"Fractura pata",   "estado":"Pendiente"},
        {"hora":"14:00","dueño":"Laura Gómez",  "mascota":"Frida", "razon":"Vacunación",    "notas":"Primera dosis",   "estado":"Pendiente"},
        {"hora":"16:00","dueño":"Juan Doe",     "mascota":"Pedro", "razon":"Consulta",      "notas":"Dolor de panza",  "estado":"Pendiente"},
    ]


# ─── UTILIDADES ────────────────────────────────────────────────────────────────
import base64
import os

@st.cache_data
def get_logo_b64():
    logo_path = os.path.join(os.path.dirname(__file__), "logo.png")
    try:
        with open(logo_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    except:
        return ""

def badge(estado):
    cls = {"Pendiente":"badge-pending","Confirmado":"badge-confirm","Rechazado":"badge-rejected","Urgencia":"badge-urgent"}.get(estado,"badge-pending")
    dot = {"Pendiente":"🟡","Confirmado":"🟢","Rechazado":"🔴","Urgencia":"🔴"}.get(estado,"⚪")
    return f'<span class="badge {cls}">{dot} {estado}</span>'

def pet_emoji(raza):
    r = str(raza).lower()
    if any(x in r for x in ['gato','siames','cat','persa']): return "🐱"
    if any(x in r for x in ['ave','canario','loro']): return "🦜"
    if any(x in r for x in ['conejo']): return "🐰"
    if any(x in r for x in ['cobayo','hamster']): return "🐹"
    return "🐶"

now = datetime.now()
dias_es = ["Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"]
meses_es = ["Enero","Febrero","Marzo","Abril","Mayo","Junio","Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"]
fecha_str = f"{dias_es[now.weekday()]}, {now.day} de {meses_es[now.month-1]} {now.year}"


# ─── ESTILOS CSS UNIFICADOS (MEGA CSS) ─────────────────────────────────────────
def inject_css():
    st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
*, *::before, *::after { box-sizing: border-box; }
.stApp { background: #F5F7FA !important; font-family: 'Inter', sans-serif !important; }
#MainMenu, header, footer { visibility: hidden; }

.block-container { padding: 0 !important; max-width: 100% !important; }
[data-testid="collapsedControl"] { display: none !important; }
[data-testid="stSidebarCollapseButton"] { display: none !important; }
button[aria-label="Collapse sidebar"] { display: none !important; }
button[title="Collapse sidebar"] { display: none !important; }
[data-testid="stSidebar"] > div:first-child > div:first-child > button { display: none !important; }
.st-emotion-cache-10oheav { display: none !important; } /* Streamlit generic collapse button class wrapper */
svg[title="Collapse sidebar"] { display: none !important; }


[data-testid="stSidebar"] { background: #ffffff !important; border-right: 1px solid #EAEEF2 !important; padding: 0 !important; min-width: 260px !important; max-width: 260px !important; }
[data-testid="stSidebar"] > div:first-child { padding: 0 !important; }
[data-testid="stSidebar"] .stButton > button { background: transparent !important; border: none !important; border-radius: 12px !important; color: #6B7280 !important; text-align: left !important; width: 100% !important; padding: 10px 16px !important; font-weight: 500 !important; font-size: 0.9em !important; transition: all 0.15s ease !important; margin: 1px 0 !important; }
[data-testid="stSidebar"] .stButton > button:hover { background: #F0F9FF !important; color: #22C7D6 !important; }

.stButton > button { background: #F5F7FA !important; color: #374151 !important; border: 1px solid #E5E7EB !important; border-radius: 10px !important; padding: 8px 16px !important; font-weight: 500 !important; font-size: 0.88em !important; transition: all 0.15s ease !important; }
.stButton > button:hover { background: #EFF6FF !important; border-color: #22C7D6 !important; color: #0B1F33 !important; }

input, textarea, [data-baseweb="input"], [data-baseweb="textarea"] { background: #ffffff !important; border: 1px solid #E5E7EB !important; border-radius: 10px !important; color: #374151 !important; font-family: 'Inter', sans-serif !important; }
div[data-baseweb="select"] > div { background: #ffffff !important; border: 1px solid #E5E7EB !important; border-radius: 10px !important; color: #374151 !important; }
div[role="listbox"], ul[role="listbox"] { background: #ffffff !important; color: #374151 !important; border: 1px solid #E5E7EB !important; border-radius: 10px !important; }
li[role="option"]:hover { background: #F0F9FF !important; color: #22C7D6 !important; }

/* Custom Radio Menu Items for Sidebar */
div[role="radiogroup"] { gap: 0 !important; }
div[role="radiogroup"] > label {
    padding: 12px 16px !important;
    margin-bottom: 6px !important;
    border-radius: 10px !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    transition: all 0.2s ease !important;
    cursor: pointer !important;
}
div[role="radiogroup"] > label:hover {
    background: #F4F9F8 !important;
    transform: translateX(3px) !important;
}
/* Ocultar el circulo rojo */
div[role="radiogroup"] > label > div:first-child {
    display: none !important;
}
div[role="radiogroup"] > label p {
    font-size: 1.05em !important;
    font-weight: 500 !important;
    color: #4A7A73 !important;
    margin: 0 !important;
}
/* Estado Activo */
div[role="radiogroup"] > label:has(input:checked) {
    background: #DFF0ED !important;
    border-left: 5px solid #1B4F4A !important;
    padding-left: 11px !important;
}
div[role="radiogroup"] > label:has(input:checked) p {
    font-weight: 700 !important;
    color: #1B4F4A !important;
}


div[data-testid="stExpander"] { border: 1px solid #E2E8F0 !important; border-radius: 12px !important; background: white !important; overflow: hidden !important; box-shadow: 0 1px 3px rgba(0,0,0,0.05) !important; margin-bottom: 12px !important; }
div[data-testid="stExpander"] summary { background: #F8FAFC !important; color: #0F172A !important; padding: 12px 16px !important; border-bottom: 1px solid #E2E8F0 !important; }
div[data-testid="stExpander"] summary:hover { background: #F1F5F9 !important; color: #0F172A !important; }
div[data-testid="stExpander"] summary p { font-weight: 700 !important; color: #0F172A !important; margin: 0 !important; font-size: 1.05em !important; }
p, span, div, label, li, td, th, strong, h1, h2, h3, h4 { color: #374151; font-family: 'Inter', sans-serif; }

.sidebar-brand { padding: 28px 24px 20px; border-bottom: 1px solid #F3F4F6; }
.brand-logo { display: flex; align-items: center; gap: 10px; margin-bottom: 20px; }
.brand-icon { width: 38px; height: 38px; background: linear-gradient(135deg, #22C7D6, #6C4CF1); border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: 1.2em; }
.brand-name { font-size: 1em; font-weight: 700; color: #0B1F33; }
.vet-profile { display: flex; align-items: center; gap: 12px; }
.vet-avatar { width: 42px; height: 42px; background: linear-gradient(135deg, #22C7D6 0%, #6C4CF1 100%); border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 1.1em; font-weight: 700; }
.vet-info { display: flex; flex-direction: column; }
.vet-name { font-size: 0.88em; font-weight: 600; color: #0B1F33; }
.vet-role { font-size: 0.75em; color: #9CA3AF; }

.nav-section { padding: 16px 16px 8px; }
.nav-label { font-size: 0.7em; font-weight: 600; color: #9CA3AF; letter-spacing: 0.08em; text-transform: uppercase; padding: 0 8px; margin-bottom: 6px; }
.nav-item { display: flex; align-items: center; gap: 10px; padding: 9px 12px; border-radius: 10px; color: #6B7280; font-size: 0.88em; font-weight: 500; cursor: pointer; transition: all 0.15s; margin-bottom: 2px; }
.nav-item:hover { background: #F0F9FF; color: #22C7D6; }
.nav-item.active { background: linear-gradient(135deg, #E0F7FA, #EDE9FE); color: #0B1F33; font-weight: 600; }
.nav-icon { font-size: 1.1em; width: 22px; text-align: center; }
section[data-testid="stSidebar"] button[kind="secondary"] { background: transparent !important; border: none !important; justify-content: flex-start !important; text-align: left !important; color: #4B5563 !important; font-weight: 500 !important; font-size: 1.05em !important; transition: all 0.2s !important; padding: 8px 12px !important; border-radius: 8px !important; box-shadow: none !important; }
section[data-testid="stSidebar"] button[kind="secondary"] p { font-size: 1em !important; }
section[data-testid="stSidebar"] button[kind="secondary"]:hover { background: #F0F9FF !important; color: #22C7D6 !important; transform: translateX(4px); }
section[data-testid="stSidebar"] button[kind="primary"] { background: #DFF0ED !important; border: none !important; border-left: 5px solid #1B4F4A !important; justify-content: flex-start !important; text-align: left !important; color: #1B4F4A !important; font-weight: 700 !important; font-size: 1.05em !important; transition: none !important; padding: 8px 12px 8px 7px !important; border-radius: 8px !important; box-shadow: none !important; }
section[data-testid="stSidebar"] button[kind="primary"] p { font-size: 1em !important; font-weight: 700 !important; color: #1B4F4A !important; }
section[data-testid="stSidebar"] hr { margin: 16px 0; border-top: 1px solid #F3F4F6; }

/* Popover / Selectbox */
div[data-baseweb="popover"] { background-color: white !important; border: 1px solid #E5E7EB !important; border-radius: 12px !important; overflow: hidden !important; }
div[data-baseweb="popover"] ul { background-color: white !important; padding: 0 !important; }
div[data-baseweb="popover"] li { color: #0B1F33 !important; padding: 10px 16px !important; border-bottom: 1px solid #F9FAFB !important; }
div[data-baseweb="popover"] li:hover { background-color: #F0F9FF !important; }

/* Botones Globales */
button[kind="primary"] { background-color: #22C7D6 !important; color: white !important; border: none !important; border-radius: 8px !important; font-weight: 600 !important; }
button[kind="primary"]:hover { background-color: #1FB3C1 !important; color: white !important; }

/* Custom HTML Tables */
.custom-html-table { width: 100%; border-collapse: collapse; background: white; border-radius: 12px; overflow: hidden; border: 1px solid #F3F4F6; margin-bottom: 16px; }
.custom-html-table th { background-color: #FAFBFC; color: #6B7280; font-weight: 600; font-size: 0.8em; text-transform: uppercase; letter-spacing: 0.05em; padding: 12px 16px; text-align: left; border-bottom: 1px solid #EAEEF2; }
.custom-html-table td { padding: 14px 16px; font-size: 0.88em; color: #374151; border-bottom: 1px solid #F9FAFB; vertical-align: middle; }
.custom-html-table tr:hover td { background-color: #F0F9FF; }
.custom-html-table tr:last-child td { border-bottom: none; }

.main-content { padding: 32px 36px; }
.topbar { display: flex; align-items: center; justify-content: space-between; margin-bottom: 32px; }
.topbar-left h2 { font-size: 1.5em; font-weight: 700; color: #0B1F33; margin: 0; }
.topbar-left p  { font-size: 0.85em; color: #9CA3AF; margin: 2px 0 0; }
.topbar-right   { display: flex; align-items: center; gap: 12px; }
.search-bar { display: flex; align-items: center; gap: 8px; background: white; border: 1px solid #E5E7EB; border-radius: 12px; padding: 8px 14px; font-size: 0.85em; color: #9CA3AF; min-width: 220px; }
.notif-btn { width: 38px; height: 38px; background: white; border: 1px solid #E5E7EB; border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: 1em; cursor: pointer; position: relative; }
.notif-dot { position: absolute; top: 7px; right: 8px; width: 7px; height: 7px; background: #EF4444; border-radius: 50%; }
.profile-chip { display: flex; align-items: center; gap: 8px; background: white; border: 1px solid #E5E7EB; border-radius: 12px; padding: 6px 12px 6px 8px; cursor: pointer; }
.profile-chip-avatar { width: 28px; height: 28px; background: linear-gradient(135deg, #22C7D6, #6C4CF1); border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 0.75em; font-weight: 700; color: white; }
.profile-chip-name { font-size: 0.82em; font-weight: 600; color: #374151; }

.hero-card { background: linear-gradient(135deg, #0B1F33 0%, #1a3a5c 60%, #0B1F33 100%); border-radius: 24px; padding: 36px 40px; position: relative; overflow: hidden; margin-bottom: 28px; }
.hero-card::before { content: ''; position: absolute; top: -60px; right: -40px; width: 280px; height: 280px; background: radial-gradient(circle, rgba(34,199,214,0.18), transparent 70%); border-radius: 50%; }
.hero-card::after { content: ''; position: absolute; bottom: -80px; right: 120px; width: 200px; height: 200px; background: radial-gradient(circle, rgba(108,76,241,0.15), transparent 70%); border-radius: 50%; }
.hero-badge { display: inline-flex; align-items: center; gap: 6px; background: rgba(34,199,214,0.15); border: 1px solid rgba(34,199,214,0.3); border-radius: 20px; padding: 4px 12px; font-size: 0.75em; color: #22C7D6 !important; font-weight: 500; margin-bottom: 14px; }
.hero-title { font-size: 1.9em !important; font-weight: 800 !important; color: white !important; margin: 0 0 8px !important; line-height: 1.2; }
.hero-sub { font-size: 0.92em !important; color: #94A3B8 !important; margin: 0 0 24px !important; max-width: 440px; }
.hero-cta { display: inline-flex; align-items: center; gap: 8px; background: #22C7D6; color: white !important; border-radius: 12px; padding: 10px 20px; font-size: 0.88em; font-weight: 600; text-decoration: none; transition: all 0.2s; }

.metrics-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 18px; margin-bottom: 28px; }
.metric-card { background: white; border-radius: 20px; border: 1px solid #F3F4F6; padding: 24px; position: relative; overflow: hidden; transition: transform 0.2s, box-shadow 0.2s; }
.metric-card:hover { transform: translateY(-2px); box-shadow: 0 8px 24px rgba(0,0,0,0.08); }
.metric-icon { width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 1.3em; margin-bottom: 14px; }
.m-teal   { background: linear-gradient(135deg,#E0F7FA,#B2EBF2); }
.m-violet { background: linear-gradient(135deg,#EDE9FE,#DDD6FE); }
.m-green  { background: linear-gradient(135deg,#D1FAE5,#A7F3D0); }
.m-red    { background: linear-gradient(135deg,#FEE2E2,#FECACA); }
.metric-num { font-size: 2.2em !important; font-weight: 800 !important; color: #0B1F33 !important; line-height: 1; margin-bottom: 4px; }
.metric-label { font-size: 0.82em !important; color: #6B7280 !important; font-weight: 500; margin-bottom: 12px; }
.metric-change { display: inline-flex; align-items: center; gap: 4px; font-size: 0.75em; font-weight: 600; border-radius: 6px; padding: 2px 8px; }
.change-up   { background: #D1FAE5; color: #059669 !important; }
.change-down { background: #FEE2E2; color: #DC2626 !important; }
.change-neu  { background: #F3F4F6; color: #6B7280 !important; }

.two-col { display: grid; grid-template-columns: 1.6fr 1fr; gap: 22px; margin-bottom: 28px; }
.section-card { background: white; border-radius: 20px; border: 1px solid #F3F4F6; padding: 24px; margin-bottom: 24px; }
.section-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
.section-title { font-size: 1em !important; font-weight: 700 !important; color: #0B1F33 !important; }
.section-action { font-size: 0.78em; color: #22C7D6 !important; font-weight: 600; cursor: pointer; }

.appt-table { width: 100%; border-collapse: collapse; }
.appt-head th { text-align: left; padding: 8px 12px; font-size: 0.75em; font-weight: 600; color: #9CA3AF !important; text-transform: uppercase; letter-spacing: 0.05em; border-bottom: 1px solid #F3F4F6; }
.appt-row td { padding: 12px 12px; font-size: 0.85em; color: #374151 !important; border-bottom: 1px solid #F9FAFB; vertical-align: middle; }
.appt-row:hover td { background: #FAFBFD; }
.badge { display: inline-flex; align-items: center; gap: 4px; padding: 3px 10px; border-radius: 20px; font-size: 0.75em; font-weight: 600; }
.badge-pending  { background:#FFF7ED; color:#D97706 !important; }
.badge-confirm  { background:#D1FAE5; color:#059669 !important; }
.badge-rejected { background:#FEE2E2; color:#DC2626 !important; }
.badge-urgent   { background:#FEE2E2; color:#DC2626 !important; }

.mini-cal { width: 100%; }
.mini-cal-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px; }
.mini-cal-title { font-size: 0.9em !important; font-weight: 700 !important; color: #0B1F33 !important; }
.mini-cal-nav { font-size: 0.8em; color: #9CA3AF; cursor: pointer; }
.mini-cal-grid { display: grid; grid-template-columns: repeat(7,1fr); gap: 2px; }
.cal-day-head { text-align: center; font-size: 0.68em; font-weight: 600; color: #9CA3AF !important; padding: 4px 0; }
.cal-day { aspect-ratio: 1; display: flex; align-items: center; justify-content: center; font-size: 0.78em; border-radius: 8px; cursor: pointer; color: #374151 !important; transition: all 0.1s; }
.cal-day:hover { background: #F0F9FF; color: #22C7D6 !important; }
.cal-day.today { background: #22C7D6 !important; color: white !important; font-weight: 700; }
.cal-day.has-appt { position: relative; font-weight: 600; }
.cal-day.has-appt::after { content: ''; position: absolute; bottom: 3px; width: 4px; height: 4px; background: #22C7D6; border-radius: 50%; }
.cal-day.other-month { color: #D1D5DB !important; }

.notif-item { display: flex; align-items: flex-start; gap: 12px; padding: 12px; border-radius: 12px; border: 1px solid #F3F4F6; margin-bottom: 8px; transition: all 0.15s; }
.notif-item:hover { border-color: #E0F7FA; background: #F0FDFF; }
.notif-dot-c { width: 36px; height: 36px; border-radius: 10px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; font-size: 1em; }
.notif-teal   { background: #E0F7FA; }
.notif-violet { background: #EDE9FE; }
.notif-red    { background: #FEE2E2; }
.notif-text   { flex: 1; }
.notif-title  { font-size: 0.85em !important; font-weight: 600 !important; color: #0B1F33 !important; margin-bottom: 2px; }
.notif-sub    { font-size: 0.74em !important; color: #9CA3AF !important; }
.notif-time   { font-size: 0.72em !important; color: #D1D5DB !important; white-space: nowrap; }

.patients-row { display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; }
.patient-card { background: white; border-radius: 18px; border: 1px solid #F3F4F6; padding: 20px 16px; text-align: center; transition: all 0.2s; }
.patient-card:hover { transform: translateY(-3px); box-shadow: 0 8px 24px rgba(0,0,0,0.08); border-color: #E0F7FA; }
.patient-avatar { width: 56px; height: 56px; border-radius: 50%; background: linear-gradient(135deg, #E0F7FA, #EDE9FE); margin: 0 auto 12px; display: flex; align-items: center; justify-content: center; font-size: 1.6em; border: 2px solid #F3F4F6; }
.patient-name { font-size: 0.88em !important; font-weight: 700 !important; color: #0B1F33 !important; margin-bottom: 2px; }
.patient-breed { font-size: 0.74em !important; color: #9CA3AF !important; margin-bottom: 6px; }
.patient-tag { display: inline-block; padding: 2px 8px; background: #F0F9FF; border-radius: 6px; font-size: 0.7em !important; color: #22C7D6 !important; font-weight: 500; }

.full-cal-wrap { background: white; border-radius: 20px; border: 1px solid #F3F4F6; overflow: hidden; }
.full-cal-header-row { display: grid; grid-template-columns: repeat(7,1fr); background: #FAFBFC; border-bottom: 1px solid #F3F4F6; }
.full-cal-dow { text-align: center; padding: 12px; font-size: 0.78em; font-weight: 600; color: #9CA3AF !important; }
.full-cal-grid { display: grid; grid-template-columns: repeat(7,1fr); }
.full-cal-cell { min-height: 60px; border-right: 0.5px solid #F3F4F6; border-bottom: 0.5px solid #F3F4F6; padding: 5px 7px; background: white; cursor: pointer; transition: background 0.15s; }
.full-cal-cell:hover { background: #FAFBFD; }
.full-cal-day-num { font-size: 0.88em; font-weight: 600; color: #374151 !important; text-align: right; margin-bottom: 4px; }
.full-cal-today .full-cal-day-num { background: #22C7D6; color: white !important; border-radius: 50%; width: 26px; height: 26px; line-height: 26px; text-align: center; display: inline-flex; align-items: center; justify-content: center; float: right; }
.full-cal-cell.out-month { background: #FAFBFC; }
.full-cal-cell.out-month .full-cal-day-num { color: #D1D5DB !important; }
.cal-appt-pill { display: flex; align-items: center; gap: 4px; font-size: 0.7em; color: #374151 !important; background: #F0F9FF; border-radius: 6px; padding: 2px 6px; margin-bottom: 2px; overflow: hidden; white-space: nowrap; border-left: 3px solid #22C7D6; }

.agenda-header { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }
.time-label { width: 56px; text-align: right; font-size: 0.78em; font-weight: 500; color: #9CA3AF !important; flex-shrink: 0; }
.agenda-line { flex: 1; height: 1px; background: #F3F4F6; }
.agenda-card { display: flex; align-items: center; gap: 12px; background: linear-gradient(135deg, #F0F9FF, #EDE9FE); border-radius: 12px; padding: 12px 16px; margin-bottom: 8px; border-left: 4px solid #22C7D6; }
.agenda-card.urgent { border-left-color: #EF4444; background: linear-gradient(135deg,#FFF0F0,#FEE2E2); }
.agenda-card.done   { border-left-color: #10B981; background: linear-gradient(135deg,#F0FDF4,#D1FAE5); opacity: 0.8; }

.patient-list-card { background: white; border-radius: 16px; border: 1px solid #F3F4F6; padding: 16px 20px; margin-bottom: 10px; display: flex; align-items: center; gap: 16px; transition: all 0.15s; cursor: pointer; }
.patient-list-card:hover { border-color: #22C7D6; box-shadow: 0 4px 16px rgba(34,199,214,0.08); }

.cons-stat-card { background: linear-gradient(135deg,#E0F7FA,#EDE9FE); border-radius: 16px; padding: 20px; text-align: center; }
.cons-stat-num { font-size: 1.8em !important; font-weight: 800 !important; color: #0B1F33 !important; }
.cons-stat-label { font-size: 0.78em !important; color: #6B7280 !important; }

::-webkit-scrollbar { width: 6px; }
::-webkit-scrollbar-track { background: #F9FAFB; }
::-webkit-scrollbar-thumb { background: #E5E7EB; border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: #22C7D6; }

.patient-crm-card { background: #ffffff !important; border: 1px solid #EAEEF2 !important; border-radius: 12px !important; padding: 12px 16px !important; margin-bottom: 8px !important; display: flex !important; align-items: center !important; gap: 12px !important; transition: all 0.15s !important; }
.patient-crm-card:hover { border-color: #22C7D6 !important; box-shadow: 0 4px 12px rgba(34,199,214,0.06) !important; }
.crm-avatar { width: 42px; height: 42px; background: linear-gradient(135deg,#E0F7FA,#EDE9FE); border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 1.3em; }
.crm-pet-name { font-size: 0.92em; font-weight: 700; color: #0B1F33; }
.crm-pet-sub { font-size: 0.76em; color: #6B7280; }

.crm-detail-sheet { background: #ffffff !important; border: 1px solid #EAEEF2 !important; border-radius: 16px !important; padding: 24px !important; box-shadow: 0 4px 20px rgba(0,0,0,0.02) !important; }
.crm-detail-header { display: flex !important; align-items: center !important; gap: 16px !important; }
.crm-detail-avatar { width: 64px; height: 64px; background: linear-gradient(135deg,#E0F7FA,#EDE9FE); border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 2em; }
.crm-detail-grid { display: grid !important; grid-template-columns: 1fr 1fr !important; gap: 12px 24px !important; }
.crm-detail-item { font-size: 0.85em !important; color: #4B5563 !important; }

.timeline-wrap { padding: 12px 16px !important; background: white !important; border-radius: 12px !important; border: 1px solid #EAEEF2 !important; }
.timeline-item { position: relative !important; padding-left: 20px !important; border-left: 2px solid #E5E7EB !important; margin-bottom: 16px !important; }
.timeline-item:last-child { border-left: none !important; }
.timeline-dot { position: absolute !important; left: -6px !important; top: 4px !important; width: 10px; height: 10px; background: #22C7D6 !important; border-radius: 50% !important; }
.timeline-date { font-size: 0.85em !important; font-weight: 700 !important; color: #475569 !important; margin-bottom: 4px !important; }
.timeline-desc { font-size: 0.9em !important; color: #1E293B !important; margin-top: 4px !important; }

/* Corrección para asegurar legibilidad en el chat de Streamlit */
/* Mensajes del asistente: forzar texto oscuro para contraste en fondo claro */
div[data-testid="stChatMessage"]:has([data-testid*="Assistant"]) [data-testid="stChatMessageContent"] * {
    color: #333333 !important;
}
div[data-testid="stChatMessage"]:has([data-testid*="Assistant"]) [data-testid="stChatMessageContent"] li {
    color: #333333 !important;
}
/* Quitar el bloque negro de fondo del contenedor inferior de Streamlit */
div[data-testid="stBottomBlockContainer"], div[data-testid="stBottom"] {
    background-color: transparent !important;
}

/* Estilo general para las burbujas de mensaje */
div[data-testid="stChatMessage"] {
    padding: 12px 16px !important;
    margin-bottom: 12px !important;
    box-shadow: 0 2px 8px rgba(0,0,0,0.02) !important;
}

/* Burbujas del asistente (izquierdo): fondo blanco y borde fino */
div[data-testid="stChatMessage"]:has([data-testid*="Assistant"]) {
    background-color: #FFFFFF !important;
    border: 1px solid #E5E7EB !important;
    border-radius: 16px 16px 16px 4px !important;
}
div[data-testid="stChatMessage"]:has([data-testid*="Assistant"]) [data-testid="stChatMessageContent"] * {
    color: #333333 !important;
}
div[data-testid="stChatMessage"]:has([data-testid*="Assistant"]) [data-testid="stChatMessageContent"] li {
    color: #333333 !important;
}

/* Burbujas del usuario (derecho): fondo verde menta suave a juego con la app */
div[data-testid="stChatMessage"]:has([data-testid*="User"]) {
    background-color: #DFF0ED !important;
    border: 1px solid #B8E0D2 !important;
    border-radius: 16px 16px 4px 16px !important;
}
div[data-testid="stChatMessage"]:has([data-testid*="User"]) [data-testid="stChatMessageContent"] * {
    color: #1B4F4A !important;
}

/* Estilización premium de la barra de chat de Streamlit (st.chat_input) */
div[data-testid="stChatInput"] {
    border: 1px solid #E2E8F0 !important;
    border-radius: 14px !important;
    background-color: #FFFFFF !important;
    box-shadow: 0 4px 12px rgba(0,0,0,0.04) !important;
    padding: 6px 12px !important;
}

/* Forzar transparencia, quitar bordes y sombras de TODOS los elementos hijos del chat input */
div[data-testid="stChatInput"] * {
    background-color: transparent !important;
    border: none !important;
    box-shadow: none !important;
}

/* Caja de texto (textarea) para ingresar la consulta en color oscuro legible */
div[data-testid="stChatInput"] textarea {
    color: #0B1F33 !important; /* Letra oscura legible sobre el fondo blanco */
    font-family: 'Inter', sans-serif !important;
    font-size: 0.95em !important;
}

/* Placeholder del chat */
div[data-testid="stChatInput"] textarea::placeholder {
    color: #9CA3AF !important;
    opacity: 1 !important;
}

/* Borde y sombra al enfocar el chat */
div[data-testid="stChatInput"]:focus-within {
    border-color: #22C7D6 !important;
    box-shadow: 0 0 0 2px rgba(34, 199, 214, 0.2) !important;
}

/* Forzar color del botón enviar */
div[data-testid="stChatInput"] button {
    color: #22C7D6 !important;
}

/* --- FORZAR VISIBILIDAD DE LA FLECHA DE LA BARRA LATERAL --- */
[data-testid="collapsedControl"] {
    display: flex !important;
    opacity: 1 !important;
    visibility: visible !important;
    background-color: #22C7D6 !important;
    border-radius: 50% !important;
    box-shadow: 0 4px 12px rgba(0,0,0,0.3) !important;
    z-index: 999999 !important;
    top: 20px !important;
    left: 20px !important;
    width: 40px !important;
    height: 40px !important;
    justify-content: center !important;
    align-items: center !important;
}
[data-testid="collapsedControl"] svg {
    fill: white !important;
    color: white !important;
    width: 24px !important;
    height: 24px !important;
}


/* --- ULTIMATE SIDEBAR FORCE OPEN CSS --- */
section[data-testid="stSidebar"] {
    display: flex !important;
    width: 20rem !important;
    min-width: 20rem !important;
    max-width: 20rem !important;
    transform: none !important;
    visibility: visible !important;
    opacity: 1 !important;
    margin-left: 0 !important;
}
[data-testid="stSidebarContent"] {
    display: flex !important;
    width: 100% !important;
}
/* Ocultar el boton de colapsar porque ahora forzamos a que este abierta siempre */
[data-testid="collapsedControl"] {
    display: none !important;
}

</style>
    """, unsafe_allow_html=True)


# ─── PANTALLA DE LOGIN UNIFICADA ───────────────────────────────────────────────
def page_login():
    st.markdown("<div class='main-content'>", unsafe_allow_html=True)
    st.markdown("<h1 style='text-align: center; color: #0B1F33; font-weight:800; font-size:2.5em;'>🐾 BioPet Manager</h1>", unsafe_allow_html=True)
    st.markdown("<h3 style='text-align: center; color: #6B7280; margin-bottom:40px;'>Tu Portal de Salud Animal</h3>", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1.5, 2.5, 1.5])
    with col2:
        tab_login, tab_registro = st.tabs(["🔐 Iniciar Sesión", "📝 Registrar Nuevo Cliente"])
        
        with tab_login:
            st.markdown("<h4 style='margin-bottom:16px;'>Ingreso de Usuarios</h4>", unsafe_allow_html=True)
            opcion_rol = st.selectbox("Selecciona tu rol:", ["Cliente", "Veterinario"])
            
            if opcion_rol == "Cliente":
                with st.form("login_cliente_form"):
                    dni_input = st.text_input("Tu DNI (ej: 31.132.165)", value="45.515.284")
                    pass_input = st.text_input("Contraseña (para pruebas usa: 1234)", type="password")
                    submit_cliente = st.form_submit_button("Entrar a mi cuenta", use_container_width=True)
            
                if submit_cliente:
                    dni_limpio = dni_input.replace(".", "").replace("-", "").strip()
                    pass_limpio = pass_input.strip()
                    
                    if not dni_limpio or not pass_limpio:
                        st.error("❌ Por favor ingresa tanto tu DNI como tu contraseña.")
                    else:
                        conexion = get_db()
                        cursor = conexion.cursor()
                        cursor.execute("SELECT IDCliente, Nombres, Apellidos, DNI, Password, TelefonoMovil FROM Cliente")
                        clientes = cursor.fetchall()
                        conexion.close()
                        
                        usuario_encontrado = None
                        for cli in clientes:
                            db_dni_limpio = cli[3].replace(".", "").replace("-", "").strip() if cli[3] else ""
                            if db_dni_limpio == dni_limpio and cli[4].strip() == pass_limpio:
                                usuario_encontrado = cli
                                break
                            
                        if usuario_encontrado:
                            st.session_state.rol = "cliente"
                            st.session_state.cliente_logueado = True
                            st.session_state.cliente_id = usuario_encontrado[0] 
                            st.session_state.cliente_nombre = f"{usuario_encontrado[1]} {usuario_encontrado[2]}"
                            st.session_state.cliente_dni = usuario_encontrado[3]
                            st.session_state.cliente_telefono = usuario_encontrado[5]
                            st.success(f"¡Bienvenido, {usuario_encontrado[1]}!")
                            st.rerun() 
                        else:
                            st.error("❌ DNI o contraseña incorrectos.")
            else:
                db = get_db()
                vets_df = pd.read_sql_query("SELECT IDVeterinario, NombreCompleto FROM Veterinario ORDER BY NombreCompleto", db)
                db.close()
                vets_list = vets_df.to_dict('records')
                with st.form("login_vet_form"):
                    selected_vet = st.selectbox("Seleccione su perfil de Veterinario:", options=vets_list, format_func=lambda x: x['NombreCompleto'])
                    p = st.text_input("Password (Cualquier clave para demo)", type="password")
                    submit_vet = st.form_submit_button("Ingresar como Veterinario", use_container_width=True)
            
                if submit_vet:
                    st.session_state.rol = "veterinario"
                    st.session_state.vet_logueado = True
                    st.session_state.vet_id = int(selected_vet['IDVeterinario'])
                    st.session_state.vet_nombre = selected_vet['NombreCompleto']
                    st.success(f"¡Bienvenido, Dr/a. {selected_vet['NombreCompleto']}!")
                    st.rerun()
                    
        with tab_registro:
            st.markdown("<h4 style='margin-bottom:16px;'>Ficha de Nuevo Cliente</h4>", unsafe_allow_html=True)
            with st.form("registro_cliente"):
                nuevo_dni = st.text_input("DNI (xx.xxx.xxx)")
                nuevo_nombres = st.text_input("Nombres")
                nuevo_apellidos = st.text_input("Apellidos")
                nuevo_correo = st.text_input("Correo")
                nuevo_pass = st.text_input("Contraseña", type="password")
                nuevo_tel = st.text_input("Teléfono")
                nueva_dir = st.text_input("Dirección")
                submit_registro = st.form_submit_button("Crear Cuenta", use_container_width=True)
                
                if submit_registro:
                    if not (nuevo_dni and nuevo_nombres and nuevo_apellidos and nuevo_correo and nuevo_pass):
                        st.warning("⚠️ Por favor completa los campos obligatorios.")
                    else:
                        conexion = get_db()
                        cursor = conexion.cursor()
                        cursor.execute("SELECT MAX(IDCliente) FROM Cliente")
                        ultimo_id = cursor.fetchone()[0]
                        nuevo_id = 1 if ultimo_id is None else ultimo_id + 1
                        
                        cursor.execute("""
                            INSERT INTO Cliente (IDCliente, DNI, Nombres, Apellidos, Correo, Password, TelefonoMovil, Direccion) 
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """, (nuevo_id, nuevo_dni, nuevo_nombres, nuevo_apellidos, nuevo_correo, nuevo_pass, nuevo_tel, nueva_dir))
                        conexion.commit()
                        conexion.close()
                        st.success("✅ ¡Cuenta de cliente creada con éxito! Ahora puedes iniciar sesión en la solapa correspondiente.")
    st.markdown("</div>", unsafe_allow_html=True)


# ─── MÓDULOS DEL VETERINARIO ───────────────────────────────────────────────────

def render_sidebar():
    v = st.session_state.get('vet_nombre','Aridatha Anelay')
    vet_id = st.session_state.get('vet_id', 1)
    
    if v:
        parts = v.split()
        if len(parts) >= 2:
            initials = (parts[0][0] + parts[-1][0]).upper()
        else:
            initials = v[0].upper()
    else:
        initials = "V"
        
    db = get_db()
    spec_df = pd.read_sql_query("""
        SELECT DISTINCT e.NombreEspecialidad 
        FROM Especialidad e
        JOIN Veterinario_Especialidad ve ON e.IDEspecialidad = ve.IDEspecialidad
        WHERE ve.IDVeterinario = %s
    """, db, params=[vet_id])
    db.close()
    
    if not spec_df.empty:
        specs_list = spec_df['NombreEspecialidad'].tolist()
        specs_str = ", ".join(specs_list[:2])
        full_specs_str = ", ".join(specs_list)
    else:
        specs_str = "Médico/a Veterinario/a"
        full_specs_str = "Médico/a Veterinario/a"

    with st.sidebar:
        st.markdown(f"""
        <div class="sidebar-brand">
            <div class="brand-logo" style="justify-content: center; margin-bottom: 24px;">
                <img src="data:image/png;base64,{get_logo_b64()}" style="height: 100px; border-radius: 50%; box-shadow: 0 6px 16px rgba(0,0,0,0.1);">
            </div>
            <div class="vet-profile">
                <div class="vet-avatar">{initials}</div>
                <div class="vet-info">
                    <span class="vet-name">{v}</span>
                    <span class="vet-role" title="{full_specs_str}">{specs_str}</span>
                </div>
            </div>
        </div>
        <div class="nav-section">
            <div class="nav-label">Principal</div>
        </div>
        """, unsafe_allow_html=True)

        menu = [
            ("home",       "🏠", "Inicio"),
            ("calendario", "📅", "Calendario"),
            ("perfil",     "👤", "Mi Perfil"),
        ]
        vet_view = st.session_state.get('vet_view', 'home')
        for key, icon, label in menu:
            btn_type = "primary" if vet_view == key else "secondary"
            if st.button(f"{icon}  {label}", key=f"nav_{key}", use_container_width=True, type=btn_type):
                st.session_state.vet_view = key
                if key == "calendario":
                    from datetime import datetime
                    st.session_state.cal_selected_date = datetime.now().date()
                st.rerun()

        st.markdown("""
        <div class="nav-section" style="margin-top:24px;">
            <div class="nav-label">Clínica</div>
        </div>""", unsafe_allow_html=True)

        extra = [
            ("pacientes",  "👥", "Pacientes"),
            ("consultorio","🏥", "Consultorio"),
            ("vacunacion","💉","Vacunación"),
            ("estudios","🔬","Estudios"),
            ("asistente",  "💬", "Asistente Virtual")
        ]
        for key, icon, label in extra:
            btn_type = "primary" if vet_view == key else "secondary"
            if st.button(f"{icon}  {label}", key=f"nav_{key}", use_container_width=True, type=btn_type):
                if key == "pacientes":
                    st.session_state.crm_selected_id = None
                elif key == "consultorio":
                    st.session_state.selected_pet_id = None
                    st.session_state.crm_selected_id = None
                st.session_state.vet_view = key
                if key == "calendario":
                    from datetime import datetime
                    st.session_state.cal_selected_date = datetime.now().date()
                st.rerun()

        st.markdown("<div style='flex:1'></div>", unsafe_allow_html=True)
        st.markdown("<div style='position:absolute;bottom:0;left:0;right:0;padding:16px;border-top:1px solid #F3F4F6;'>", unsafe_allow_html=True)
        if st.button("🚪  Cerrar Sesión", key="logout_btn_vet", use_container_width=True):
            st.session_state.rol = None
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

def show_search_results():
    pass # Disabled by user request
#     if q:
#         st.markdown(f"""
#         <div style="background:white;border-radius:16px;border:1px solid #22C7D6;padding:20px;margin:16px 24px;box-shadow:0 8px 24px rgba(34,199,214,0.06);">
#             <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
#                 <span style="font-weight:700;color:#0B1F33;font-size:0.95em;">🔍 Resultados de búsqueda para "{q}"</span>
#                 <span style="font-size:0.75em;color:#9CA3AF;">Resultados Clínicos</span>
#             </div>
#         """, unsafe_allow_html=True)
#         
#         db = get_db()
#         pat_q = f"""
#             SELECT m.IDMascota, m.Nombre, m.Raza, c.Nombres as Dueño
#             FROM Mascota m JOIN Cliente c ON m.IDCliente = c.IDCliente
#             WHERE m.Nombre ILIKE '%{q}%' OR m.Raza ILIKE '%{q}%' OR c.Nombres ILIKE '%{q}%'
#             LIMIT 5
#         """
#         pat_df = pd.read_sql_query(pat_q, db)
#         db.close()
#         
#         if not pat_df.empty:
#             st.markdown("<p style='font-size:0.8em;color:#6B7280;margin:0 0 8px;'>🐾 PACIENTES ENCONTRADOS:</p>", unsafe_allow_html=True)
#             for _, p in pat_df.iterrows():
#                 em = pet_emoji(p['Raza'])
#                 c1, c2 = st.columns([5, 1.2])
#                 c1.markdown(f"""
#                 <div style="display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid #F3F4F6;">
#                     <div style="font-size:1.2em;width:32px;height:32px;border-radius:50%;background:#F3F4F6;display:flex;align-items:center;justify-content:center;">{em}</div>
#                     <div>
#                         <div style="font-size:0.88em;font-weight:700;color:#0B1F33;">{p['Nombre']}</div>
#                         <div style="font-size:0.76em;color:#6B7280;">{p['Raza']} · Dueño: {p['Dueño']}</div>
#                     </div>
#                 </div>""", unsafe_allow_html=True)
#                 if c2.button("Ver en CRM", key=f"srch_p_{p['IDMascota']}", use_container_width=True):
#                     st.session_state.crm_selected_id = p['IDMascota']
#                     st.session_state.vet_view = "pacientes"
#                     st.session_state.header_search_query = ""
#                     st.rerun()
#         else:
#             st.markdown("<p style='font-size:0.85em;color:#EF4444;'>No se encontraron mascotas o dueños coincidentes.</p>", unsafe_allow_html=True)
#             
#         st.markdown("</div>", unsafe_allow_html=True)
# 
def render_topbar(title="", subtitle="", show_search=False):
    # Safety check for corrupted state from previous bug
    if st.session_state.get('cal_mode') == 'Da':
        st.session_state.cal_mode = 'Día'
        
    icon = "📅 " if title == "Agenda" else "🐾 " if title == "Pacientes" else "👋 " if title == "Inicio" else ""
    
    if st.session_state.get('vet_view', 'home') != 'home':
        # Just a tiny arrow button
        if st.button("⬅️", help="Volver al Inicio"):
            st.session_state.vet_view = "home"
            st.rerun()

    st.markdown(f"""
    <div style="display:flex;flex-direction:column;gap:2px;padding:0 0 16px 0;">
        <h2 style="margin:0;color:#0B1F33;font-size:1.8em;font-weight:900;letter-spacing:-0.5px;">{icon}{title}</h2>
        <p style="margin:0;color:#6B7280;font-size:0.9em;font-weight:500;">{subtitle}</p>
    </div>
    """, unsafe_allow_html=True)

def page_home():
    show_search_results()
    v = st.session_state.get('vet_nombre', 'Aridatha Anelay')
    vet_id = st.session_state.get('vet_id', 1)
    first_name = v.split()[0] if v else "Colega"
    render_topbar(f"Hola, {first_name} 👋", fecha_str, show_search=False)

    st.markdown(f"""
    <div class="hero-card">
        <div class="hero-badge">✨ Panel Clínico Activo</div>
        <h1 class="hero-title">Bienvenida al panel<br>clínico profesional.</h1>
        <p class="hero-sub">Gestioná turnos, pacientes e historias clínicas desde un solo lugar. Todo lo que necesitás para brindar la mejor atención.</p>
    </div>
    """, unsafe_allow_html=True)
    
    today_str = now.strftime('%Y-%m-%d')
    db = get_db()
    turnos_hoy_df = pd.read_sql_query("""
        SELECT t.IDTurno, t.Hora, m.Nombre as mascota, c.Nombres as dueño, t.Motivo, t.Estado
        FROM Turno t
        JOIN Mascota m ON t.IDMascota = m.IDMascota
        JOIN Cliente c ON m.IDCliente = c.IDCliente
        WHERE t.IDVeterinario = %s AND t.Fecha = %s AND t.Estado != 'Cancelado'
        ORDER BY t.Hora ASC
    """, db, params=(vet_id, today_str))

    st.markdown("<div class='section-header' style='margin-left: 24px; margin-bottom: 12px; margin-top: -12px;'><span class='section-title'>📅 Tu Agenda de Hoy</span></div>", unsafe_allow_html=True)
    
    if turnos_hoy_df.empty:
        st.markdown("""<div style="margin-left: 24px; margin-bottom: 24px; padding: 16px; background: #F9FAFB; border: 1px dashed #D1D5DB; border-radius: 12px; color: #6B7280; font-size: 0.9em;">🌴 ¡Día libre! No tenés turnos programados para hoy.</div>""", unsafe_allow_html=True)
    else:
        html_agenda = '<div style="margin-left: 24px; margin-bottom: 24px; display: flex; gap: 12px; overflow-x: auto; padding-bottom: 12px;">'
        for _, t in turnos_hoy_df.iterrows():
            urgent = t['Motivo'] == 'Urgencia'
            done = t['Estado'] == 'Completado'
            bg = "#FEE2E2" if urgent else ("#F3F4F6" if done else "#E0F7FA")
            border = "#EF4444" if urgent else ("#D1D5DB" if done else "#22C7D6")
            opacity = "0.6" if done else "1"
            icon = "✅" if done else ("🚨" if urgent else "🐾")
            html_agenda += f"""<div style="min-width: 220px; background: {bg}; border-left: 4px solid {border}; border-radius: 8px; padding: 12px; opacity: {opacity}; flex-shrink: 0; box-shadow: 0 1px 3px rgba(0,0,0,0.05);">
<div style="font-weight: 800; color: #0B1F33; font-size: 0.95em; margin-bottom: 4px;">{t['Hora']}</div>
<div style="font-weight: 700; color: #0B1F33; font-size: 0.85em;">{icon} {t.get('mascota', t.get('Mascota', 'Mascota'))}</div>
<div style="font-size: 0.75em; color: #6B7280; margin-top: 2px;">{t.get('dueño', t.get('Dueño', 'Dueño'))} &middot; {t['Motivo']}</div>
</div>"""
        html_agenda += "</div>"
        st.markdown(html_agenda, unsafe_allow_html=True)

    db = get_db()
    # Métricas reales
    from datetime import datetime
    local_today = datetime.now().strftime('%Y-%m-%d')
    turnos_hoy = pd.read_sql_query("SELECT COUNT(*) as c FROM Turno WHERE IDVeterinario=%s AND Fecha=%s AND Estado!='Cancelado'", db, params=(vet_id, local_today)).iloc[0]['c']
    pacientes_at = pd.read_sql_query("SELECT COUNT(DISTINCT IDMascota) as c FROM Consulta WHERE IDVeterinario=%s", db, params=(vet_id,)).iloc[0]['c']
    vacunas_pend = pd.read_sql_query("SELECT COUNT(*) as c FROM Turno WHERE IDVeterinario=%s AND Motivo='Vacunación' AND Estado='Pendiente'", db, params=(vet_id,)).iloc[0]['c']
    urgencias = pd.read_sql_query("SELECT COUNT(*) as c FROM Turno WHERE IDVeterinario=%s AND Motivo='Urgencia' AND Estado='Pendiente'", db, params=(vet_id,)).iloc[0]['c']

    
    st.markdown(f"""
    <div class="metrics-row">
        <div class="metric-card"><div class="metric-icon m-teal">📅</div><div class="metric-num">{turnos_hoy}</div><div class="metric-label">Turnos de hoy</div></div>
        <div class="metric-card"><div class="metric-icon m-violet">🐾</div><div class="metric-num">{pacientes_at}</div><div class="metric-label">Pacientes históricos</div></div>
        <div class="metric-card"><div class="metric-icon m-green">💉</div><div class="metric-num">{vacunas_pend}</div><div class="metric-label">Vacunas pendientes</div></div>
        <div class="metric-card"><div class="metric-icon m-red">🚨</div><div class="metric-num">{urgencias}</div><div class="metric-label">Urgencias activas</div></div>
    </div>
    """, unsafe_allow_html=True)
    
    st.write("")
    is_urgencia_filtered = st.toggle("🚨 Filtrar turnos solo por urgencias")

    # Bandeja de Solicitudes Pendientes
    pend_turnos = pd.read_sql_query("""
        SELECT t.IDTurno, t.Fecha, t.Hora, m.Nombre as mascota, c.Nombres as dueño, t.Motivo
        FROM Turno t
        JOIN Mascota m ON t.IDMascota = m.IDMascota
        JOIN Cliente c ON m.IDCliente = c.IDCliente
        WHERE t.IDVeterinario=%s AND t.Estado='Pendiente'""" + (" AND t.Motivo='Urgencia'" if is_urgencia_filtered else "") + """
        ORDER BY t.Fecha ASC, t.Hora ASC
    """, db, params=(vet_id,))
    
    if not pend_turnos.empty:
        st.markdown('<div class="section-header" style="margin-top:16px; margin-bottom:12px;"><span class="section-title">📥 Solicitudes Pendientes de Confirmación</span></div>', unsafe_allow_html=True)
        
        st.markdown("""
        <div style="display:flex; padding: 12px 24px; background-color: white; border: 1px solid #F3F4F6; border-radius: 20px; font-size: 14px; font-weight: bold; color: #374151; margin-bottom: 8px;">
            <div style="flex:1.5;">Fecha/Hora</div>
            <div style="flex:1.5;">Paciente</div>
            <div style="flex:1.5;">Dueño</div>
            <div style="flex:2.5;">Motivo</div>
            <div style="flex:1.5; text-align:center;">Acción</div>
        </div>
        """, unsafe_allow_html=True)
        
        for idx, t in pend_turnos.iterrows():
            c1, c2, c3, c4, c5 = st.columns([1.5, 1.5, 1.5, 2.5, 1.5], vertical_alignment="center")
            mot_icon = "🚨" if t['Motivo'] == "Urgencia" else "🩺"
            
            c1.markdown(f"<strong style='color:#374151;'>{str(t['Fecha'])[-5:]} {t['Hora']}</strong>", unsafe_allow_html=True)
            c2.markdown(f"{mot_icon} <strong style='color:#374151;'>{t.get('mascota', t.get('Mascota', 'Mascota'))}</strong>", unsafe_allow_html=True)
            c3.markdown(f"<span style='color:#9CA3AF;'>{t.get('dueño', t.get('Dueño', 'Dueño'))}</span>", unsafe_allow_html=True)
            c4.markdown(f"<span style='color:#374151;'>{t['Motivo']}</span>", unsafe_allow_html=True)
            
            with c5:
                b1, b2 = st.columns(2)
                if b1.button("✅", key=f"conf_t_{t['IDTurno']}", help="Confirmar Turno", use_container_width=True):
                    db_w = get_db(); c_w = db_w.cursor(); c_w.execute("UPDATE Turno SET Estado='Confirmado' WHERE IDTurno=%s", (t['IDTurno'],)); db_w.commit(); db_w.close(); st.rerun()
                if b2.button("❌", key=f"rej_t_{t['IDTurno']}", help="Rechazar Turno", use_container_width=True):
                    db_w = get_db(); c_w = db_w.cursor(); c_w.execute("UPDATE Turno SET Estado='Rechazado' WHERE IDTurno=%s", (t['IDTurno'],)); db_w.commit(); db_w.close(); st.rerun()
            
            st.markdown("<hr style='margin: 8px 0; border: none; border-top: 1px solid #E5E7EB;'>", unsafe_allow_html=True)

    st.markdown("""
    <div class="section-header" style="margin-top:16px; margin-bottom:12px;"><span class="section-title">📋 Próximos Turnos (7 días)</span></div>""", unsafe_allow_html=True)

    # Turnos reales (próximos 7 días)
    prox_turnos = pd.read_sql_query("""
        SELECT t.Hora, m.Nombre as mascota, c.Nombres || ' ' || c.Apellidos as dueño, t.Motivo, t.Estado, t.Fecha
        FROM Turno t
        JOIN Mascota m ON t.IDMascota = m.IDMascota
        JOIN Cliente c ON m.IDCliente = c.IDCliente
        WHERE t.IDVeterinario=%s AND t.Fecha >= CURRENT_DATE AND t.Fecha <= CURRENT_DATE + interval '7 days'""" + (" AND t.Motivo='Urgencia'" if is_urgencia_filtered else "") + """
        ORDER BY t.Fecha ASC, t.Hora ASC
        LIMIT 5
    """, db, params=(vet_id,))

    rows_html = ""
    if prox_turnos.empty:
        rows_html = '<tr><td colspan="5" style="text-align:center;color:#9CA3AF;padding:20px;">No hay turnos próximos programados.</td></tr>'
    else:
        for idx, t in prox_turnos.iterrows():
            mot_icon = "🚨" if t['Motivo'] == "Urgencia" else "🩺"
            rows_html += f"""
            <tr class="appt-row"><td><strong>{str(t['Fecha'])[-5:]} {t['Hora']}</strong></td><td>{mot_icon} <strong>{t.get('mascota', t.get('Mascota', 'Mascota'))}</strong></td><td style="color:#9CA3AF">{t.get('dueño', t.get('Dueño', 'Dueño'))}</td><td>{t['Motivo']}</td><td>{badge(t['Estado'])}</td></tr>"""

    st.markdown(f"""
    <div style="margin-top:-12px;padding:0 24px 24px; background: white; border-radius: 0 0 20px 20px; border: 1px solid #F3F4F6; border-top: none; margin-bottom: 28px;">
    <table class="appt-table"><thead class="appt-head"><tr><th>Fecha/Hora</th><th>Paciente</th><th>Dueño</th><th>Motivo</th><th>Estado</th></tr></thead><tbody>{rows_html}</tbody></table>
    </div>""", unsafe_allow_html=True)

    st.markdown("""
    <div class="section-header" style="margin-top:22px; margin-bottom:14px;"><span class="section-title">🐾 Historial de Pacientes Recientes</span></div>""", unsafe_allow_html=True)

    hist_df = pd.read_sql_query("""
        SELECT m.IDMascota, m.Nombre, m.Raza, m.FechaNacimiento FROM Mascota m JOIN Consulta c ON m.IDMascota = c.IDMascota WHERE c.IDVeterinario = %s GROUP BY m.IDMascota, m.Nombre, m.Raza, m.FechaNacimiento ORDER BY MAX(c.Fecha) DESC LIMIT 5
    """, db, params=(vet_id,))
    db.close()

    if not hist_df.empty:
        h_cols = st.columns(5)
        for idx, p in enumerate(hist_df.to_dict('records')):
            with h_cols[idx]:
                em = pet_emoji(p['Raza'])
                try:
                    birth = datetime.strptime(str(p['FechaNacimiento'])[:10], '%Y-%m-%d')
                    edad = f"{now.year - birth.year} años"
                except:
                    edad = "—"
                st.markdown(f"""
                <div style="background: white; border-radius: 18px; border: 1px solid #F3F4F6; padding: 20px 16px; text-align: center; margin-bottom: 8px;">
                    <div style="width: 56px; height: 56px; border-radius: 50%; background: linear-gradient(135deg, #E0F7FA, #EDE9FE); margin: 0 auto 12px; display: flex; align-items: center; justify-content: center; font-size: 1.6em; border: 2px solid #F3F4F6;">{em}</div>
                    <div style="font-size: 0.88em; font-weight: 700; color: #0B1F33; margin-bottom: 2px; text-overflow: ellipsis; overflow: hidden; white-space: nowrap;">{p['Nombre']}</div>
                    <div style="font-size: 0.74em; color: #9CA3AF; margin-bottom: 6px; text-overflow: ellipsis; overflow: hidden; white-space: nowrap;">{p['Raza']} · {edad}</div>
                </div>
                """, unsafe_allow_html=True)
                if st.button("Ver Ficha", key=f"hist_p_{p['IDMascota']}", use_container_width=True):
                    st.session_state.crm_selected_id = int(p['IDMascota'])
                    st.session_state.vet_view = "pacientes"
                    st.rerun()
    else:
        st.info("No has atendido pacientes recientemente.")

def page_calendario():
    show_search_results()
    render_topbar("Agenda", "Vista de turnos y agenda integrada")
    vet_id = st.session_state.get('vet_id', 1)
    
    mode = st.session_state.cal_mode
    st.markdown("""
    <style>
    div.element-container:has(button[key^="cal_view_btn_"]) button[data-testid="baseButton-secondary"] { background-color: white !important; color: #0B1F33 !important; border: 1px solid #EAEEF2 !important; border-radius: 8px !important; padding: 6px 16px !important; font-weight: 500 !important; font-size: 0.88em !important; width: 100% !important; text-align: center !important; }
    div.element-container:has(button[key^="cal_view_btn_"]) button[data-testid="baseButton-secondary"]:hover { border-color: #22C7D6 !important; color: #22C7D6 !important; }
    div.element-container:has(button[key^="cal_view_btn_"]) button[data-testid="baseButton-primary"] { background-color: #E0F7FA !important; color: #00838F !important; border: 1px solid #22C7D6 !important; border-radius: 8px !important; padding: 6px 16px !important; font-weight: 700 !important; font-size: 0.88em !important; width: 100% !important; text-align: center !important; }
    </style>
    """, unsafe_allow_html=True)
    
    from dateutil.relativedelta import relativedelta
    sel_date = st.session_state.cal_selected_date
    mode = st.session_state.cal_mode

    meses = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
    mes_nombre = meses[sel_date.month - 1]
    titulo_fecha = f"{mes_nombre} {sel_date.year}" if mode == "Mes" else f"{sel_date.strftime('%d %b %Y')}"

    c_empty, c_title, c_date = st.columns([1, 4, 1], vertical_alignment="center")

    with c_title:
        st.markdown(f"<h2 style='text-align:center; color:#2E3A46; font-size:1.8em; margin: 0 0 12px 0;'>{titulo_fecha}</h2>", unsafe_allow_html=True)
        _, s1, s2, s3, _ = st.columns([1.5, 1, 1, 1, 1.5])
        if s1.button("mes", key="cal_view_mes", type="primary" if mode == "Mes" else "secondary"):
            st.session_state.cal_mode = "Mes"
            st.rerun()
        if s2.button("semana", key="cal_view_semana", type="primary" if mode == "Semana" else "secondary"):
            st.session_state.cal_mode = "Semana"
            st.rerun()
        if s3.button("día", key="cal_view_dia", type="primary" if mode == "Día" else "secondary"):
            st.session_state.cal_mode = "Día"
            st.rerun()

    with c_date:
        new_date = st.date_input("Ir a fecha", value=sel_date, label_visibility="collapsed")
        if new_date != sel_date:
            st.session_state.cal_selected_date = new_date
            st.rerun()
    
    db = get_db()
    
    if mode == "Mes":
        # Traer turnos del mes seleccionado
        y = sel_date.year
        m = sel_date.month
        turnos_mes = pd.read_sql_query("""
            SELECT t.Fecha, CAST(EXTRACT(DAY FROM t.Fecha) AS INTEGER) as day, t.Hora as Hora, m.Nombre as mascota, t.Motivo, t.Estado
            FROM Turno t
            JOIN Mascota m ON t.IDMascota = m.IDMascota
            WHERE t.IDVeterinario = %s AND TO_CHAR(t.Fecha, 'YYYY-MM') = %s
            ORDER BY t.Fecha ASC, t.Hora ASC
        """, db, params=(vet_id, f"{y:04d}-{m:02d}"))
        
        appts = {}
        for _, row in turnos_mes.iterrows():
            d = row['day']
            is_past = pd.to_datetime(row['Fecha']).date() < now.date()
            if row['Estado'] == 'Completado' or is_past:
                color = "#D1D5DB"
                bg_color = "#F3F4F6"
                lbl = f"<s style='color:#9CA3AF;'>{row['Hora']} — {row.get('mascota', row.get('Mascota', 'Mascota'))}</s>"
            elif row['Estado'] == 'Pendiente':
                color = "#F59E0B"
                bg_color = "#FEF3C7"
                lbl = f"<span style='color:#B45309; font-weight:600;'>{row['Hora']} — {row.get('mascota', row.get('Mascota', 'Mascota'))}</span>"
            else:
                color = "#EF4444" if row['Motivo'] == "Urgencia" else ("#10B981" if row['Motivo'] == "Vacunación" else "#22C7D6")
                bg_color = "#FEF2F2" if row['Motivo'] == "Urgencia" else ("#ECFDF5" if row['Motivo'] == "Vacunación" else "#F0FDFA")
                lbl = f"{row['Hora']} — {row.get('mascota', row.get('Mascota', 'Mascota'))}"
            
            if d not in appts: appts[d] = []
            appts[d].append((lbl, color, bg_color))
            
        dow = ["dom","lun","mar","mié","jue","vie","sáb"]
        cal_html = '<div class="full-cal-wrap"><div class="full-cal-header-row">'
        for d in dow: cal_html += f'<div class="full-cal-dow">{d}</div>'
        cal_html += '</div><div class="full-cal-grid">'
        for d in [26,27,28,29,30]: cal_html += f'<div class="full-cal-cell out-month"><div class="full-cal-day-num">{d}</div></div>'
        for day in range(1, 32):
            today_cls = "full-cal-today" if day == now.day and m == now.month and y == now.year else ""
            cal_html += f'<div class="full-cal-cell {today_cls}"><div class="full-cal-day-num">{day}</div>'
            for (lbl, color, bg_color) in appts.get(day, []): cal_html += f'<div class="cal-appt-pill" style="border-left-color:{color}; background-color:{bg_color};">• {lbl}</div>'
            cal_html += '</div>'
        for d in range(1,7): cal_html += f'<div class="full-cal-cell out-month"><div class="full-cal-day-num">{d}</div></div>'
        cal_html += '</div></div>'
        st.markdown(cal_html, unsafe_allow_html=True)
        
    elif mode == "Día":
        col_sch, col_r_sidebar = st.columns([2.2, 1])
        with col_sch:
            day_appts = pd.read_sql_query("""
                SELECT t.IDTurno, t.Hora, m.Nombre as mascota, c.Nombres as dueño, t.Motivo, t.Estado
                FROM Turno t
                JOIN Mascota m ON t.IDMascota = m.IDMascota
                JOIN Cliente c ON m.IDCliente = c.IDCliente
                WHERE t.IDVeterinario = %s AND t.Fecha = %s AND t.Estado != 'Cancelado'
                ORDER BY t.Hora ASC
            """, db, params=(vet_id, sel_date.strftime('%Y-%m-%d')))
            
            for hour in [f"{h:02d}:00" for h in range(8, 21)]:
                matched = day_appts[day_appts['Hora'].str.startswith(hour[:2])] if not day_appts.empty else pd.DataFrame()
                if not matched.empty:
                    for _, t in matched.iterrows():
                        urgent = t['Motivo'] == 'Urgencia'
                        is_past = sel_date < now.date()
                        done = t['Estado'] == 'Completado' or is_past
                        cls = "urgent" if urgent else ("done" if done else "")
                        text_style = "text-decoration: line-through; color: #9CA3AF;" if done else "color: #0B1F33;"
                        
                        # Si ya pasó pero no está explícitamente "Completado" en DB, le ponemos etiqueta de Completado en UI
                        estado_ui = "Completado" if done else t['Estado']
                        
                        st.markdown(f"""
                        <div class="agenda-card {cls}" style="margin-bottom:8px; opacity: {'0.6' if done else '1'};">
                            <div style="width:60px;font-weight:700;{text_style}">{t['Hora']}</div>
                            <div style="flex:1;">
                                <div style="font-weight:700;{text_style}">{'✅' if done else ('🚨' if urgent else '🐾')} {t.get('mascota', t.get('Mascota', 'Mascota'))}</div>
                                <div style="font-size:0.78em;color:#6B7280;{'text-decoration: line-through;' if done else ''}">{t.get('dueño', t.get('Dueño', 'Dueño'))} · {t['Motivo']}</div>
                            </div>
                            {badge(estado_ui)}
                        </div>""", unsafe_allow_html=True)
                        if t['Estado'] == 'Pendiente':
                            c_a, c_b = st.columns(2)
                            if c_a.button("Confirmar", key=f"conf_{t['IDTurno']}"):
                                db.execute("UPDATE Turno SET Estado='Confirmado' WHERE IDTurno=%s", (t['IDTurno'],))
                                db.commit(); st.success("Turno confirmado"); st.rerun()
                            if c_b.button("Rechazar", key=f"rej_{t['IDTurno']}"):
                                db.execute("UPDATE Turno SET Estado='Cancelado' WHERE IDTurno=%s", (t['IDTurno'],))
                                db.commit(); st.warning("Turno rechazado"); st.rerun()
                else:
                    st.markdown(f"""<div style="display:flex;align-items:center;padding:12px;border:1px dashed #EAEEF2;border-radius:8px;margin-bottom:8px;font-size:0.85em;color:#9CA3AF;"><div style="width:60px;font-weight:600;">{hour}</div><div>(Disponible)</div></div>""", unsafe_allow_html=True)
                    
        with col_r_sidebar:
            if not day_appts.empty:
                is_past_day = sel_date < now.date()
                if is_past_day:
                    completados = len(day_appts)
                    confirmados = 0
                    pendientes = 0
                else:
                    confirmados = len(day_appts[day_appts['Estado'] == 'Confirmado'])
                    pendientes = len(day_appts[day_appts['Estado'] == 'Pendiente'])
                    completados = len(day_appts[day_appts['Estado'] == 'Completado'])
            else:
                confirmados = 0
                pendientes = 0
                completados = 0
                
            st.markdown(f"""
            <div class="section-card" style="background:white;padding:20px;border-radius:12px;border:1px solid #EAEEF2;">
                <div style="font-weight:700;font-size:0.92em;color:#0B1F33;margin-bottom:12px;">Estadísticas del Día</div>
                <div class="cons-stat-card" style="margin-bottom:10px;padding:12px;"><div class="cons-stat-num" style="font-size:1.5em !important;">{confirmados}</div><div class="cons-stat-label">Confirmados</div></div>
                <div class="cons-stat-card" style="margin-bottom:10px;padding:12px;background:linear-gradient(135deg,#FFF7ED,#FEF3C7);"><div class="cons-stat-num" style="color:#D97706 !important;font-size:1.5em !important;">{pendientes}</div><div class="cons-stat-label">Pendientes</div></div>
                <div class="cons-stat-card" style="background:linear-gradient(135deg,#F3F4F6,#E5E7EB);padding:12px;"><div class="cons-stat-num" style="color:#6B7280 !important;font-size:1.5em !important;">{completados}</div><div class="cons-stat-label">Completados</div></div>
            </div>""", unsafe_allow_html=True)
            
    elif mode == "Semana":
        # Traer turnos de los próximos 7 días a partir de sel_date
        week_appts = pd.read_sql_query("""
            SELECT t.Fecha, t.Hora, m.Nombre as mascota, t.Motivo, t.Estado
            FROM Turno t
            JOIN Mascota m ON t.IDMascota = m.IDMascota
            WHERE t.IDVeterinario = %s AND t.Fecha >= %s AND t.Fecha < %s::DATE + interval '7 days' AND t.Estado != 'Cancelado'
            ORDER BY t.Fecha ASC, t.Hora ASC
        """, db, params=(vet_id, sel_date.strftime('%Y-%m-%d'), sel_date.strftime('%Y-%m-%d')))
        
        cols = st.columns(7)
        days = ["Día 1","Día 2","Día 3","Día 4","Día 5","Día 6","Día 7"] # Simplified headers
        for idx, col in enumerate(cols):
            with col:
                curr_date = sel_date + timedelta(days=idx)
                day_html = f"""<div style="background:#ffffff;border:1px solid #EAEEF2;border-radius:12px;padding:12px;text-align:center;min-height:300px;"><div style="font-weight:700;font-size:0.82em;color:#0B1F33;margin-bottom:12px;">{curr_date.strftime('%a %d')}</div>"""
                
                day_data = week_appts[week_appts['Fecha'].astype(str) == curr_date.strftime('%Y-%m-%d')] if not week_appts.empty else pd.DataFrame()
                if not day_data.empty:
                    for _, row in day_data.iterrows():
                        is_past = pd.to_datetime(row['Fecha']).date() < now.date()
                        if row['Estado'] == 'Completado' or is_past:
                            color_bg = "#F3F4F6"
                            color_border = "#D1D5DB"
                            content = f"<s style='color:#9CA3AF;'><b>{row['Hora']}</b> - {row.get('mascota', row.get('Mascota', 'Mascota'))}</s>"
                        else:
                            color_bg = "#FEE2E2" if row['Motivo'] == "Urgencia" else ("#E0F7FA" if row['Motivo'] == "Vacunación" else "#EDE9FE")
                            color_border = "#EF4444" if row['Motivo'] == "Urgencia" else ("#22C7D6" if row['Motivo'] == "Vacunación" else "#6C4CF1")
                            content = f"<b>{row['Hora']}</b> - {row.get('mascota', row.get('Mascota', 'Mascota'))}"
                            
                        day_html += f"<div style='background:{color_bg};border-left:3px solid {color_border};padding:4px 8px;border-radius:4px;font-size:0.7em;margin-bottom:6px;text-align:left;'>{content}</div>"
                else:
                    day_html += "<span style='font-size:0.75em;color:#9CA3AF;'>Sin turnos</span>"
                
                day_html += "</div>"
                st.markdown(day_html, unsafe_allow_html=True)
                
    elif mode == "Año":
        # Traer conteo de turnos por mes para el año actual
        year = sel_date.year
        turnos_ano = pd.read_sql_query("""
            SELECT EXTRACT(MONTH FROM  Fecha) as mes, COUNT(*) as c
            FROM Turno 
            WHERE IDVeterinario = %s AND EXTRACT(YEAR FROM Fecha) = %s AND Estado != 'Cancelado'
            GROUP BY EXTRACT(MONTH FROM  Fecha)
        """, db, params=(vet_id, str(year)))
        
        turnos_por_mes = {}
        if not turnos_ano.empty:
            for _, row in turnos_ano.iterrows():
                turnos_por_mes[int(row['mes'])] = row['c']

        cols_ano = st.columns(4)
        meses = ["Enero","Febrero","Marzo","Abril","Mayo","Junio","Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"]
        dias_por_mes = [31, 28 if year % 4 != 0 else 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
        
        for m_idx, m_name in enumerate(meses):
            mes_num = m_idx + 1
            with cols_ano[m_idx % 4]:
                cnt = turnos_por_mes.get(mes_num, 0)
                badge_html = f"<span style='background:#E0F7FA;color:#00838F;padding:2px 6px;border-radius:12px;font-size:0.85em;margin-left:8px;'>{cnt} Turnos</span>" if cnt > 0 else ""
                
                # Encabezado del mes
                html = (
                    f"<div style='background:white;border:1px solid #EAEEF2;border-radius:12px;padding:16px;margin-bottom:16px;box-shadow:0 2px 8px rgba(0,0,0,0.02);'>"
                    f"<div style='display:flex;justify-content:center;align-items:center;margin-bottom:12px;'>"
                    f"<div style='font-weight:800;font-size:0.95em;color:#0B1F33;'>{m_name}</div>"
                    f"{badge_html}"
                    f"</div>"
                    f"<div style='display:grid;grid-template-columns:repeat(7, 1fr);gap:4px;text-align:center;'>"
                    f"<div style='font-size:0.65em;color:#9CA3AF;font-weight:700;'>L</div>"
                    f"<div style='font-size:0.65em;color:#9CA3AF;font-weight:700;'>M</div>"
                    f"<div style='font-size:0.65em;color:#9CA3AF;font-weight:700;'>M</div>"
                    f"<div style='font-size:0.65em;color:#9CA3AF;font-weight:700;'>J</div>"
                    f"<div style='font-size:0.65em;color:#9CA3AF;font-weight:700;'>V</div>"
                    f"<div style='font-size:0.65em;color:#9CA3AF;font-weight:700;'>S</div>"
                    f"<div style='font-size:0.65em;color:#9CA3AF;font-weight:700;'>D</div>"
                )
                
                # Calcular el primer día del mes (0=Lunes, 6=Domingo)
                primer_dia = datetime(year, mes_num, 1).weekday()
                
                # Espacios vacíos antes del primer día
                for _ in range(primer_dia):
                    html += "<div></div>"
                    
                # Días del mes
                for dia in range(1, dias_por_mes[m_idx] + 1):
                    es_hoy = (year == now.year and mes_num == now.month and dia == now.day)
                    style_hoy = "background-color:#22C7D6;color:white;border-radius:50%;font-weight:700;" if es_hoy else "color:#4B5563;font-size:0.8em;"
                    html += f"<div style='padding:4px 0;{style_hoy}'>{dia}</div>"
                    
                html += "</div></div>"
                st.markdown(html, unsafe_allow_html=True)

    st.write("")
    db.close()

def page_pacientes():
    show_search_results()
    render_topbar("Pacientes", "CRM clínico y fichas de pacientes")
    
    
    
    selected_id = st.session_state.get('crm_selected_id', None)
    
    if selected_id:
        if st.button("🔙 Volver a la lista de pacientes", key="back_to_list", type="secondary"):
            st.session_state.crm_selected_id = None
            st.rerun()
            
        db = get_db()
        q_det = f"""SELECT m.IDMascota, m.Nombre, m.Raza, m.FechaNacimiento, m.Peso_Actual as Peso, m.Descripcion as Notas, t.Descripcion as Especie, c.Nombres as Dueño, c.TelefonoMovil as Tel, c.Direccion, c.Correo as Email FROM Mascota m JOIN Cliente c ON m.IDCliente = c.IDCliente LEFT JOIN TipoMascota t ON m.IDTipoMascota = t.IDTipoMascota WHERE m.IDMascota = {selected_id}"""
        det_df = pd.read_sql_query(q_det, db)
        
        if not det_df.empty:
            det = det_df.iloc[0]
            em = pet_emoji(det['Raza'])
            try: birth = datetime.strptime(str(det['FechaNacimiento'])[:10], '%Y-%m-%d'); edad = f"{now.year - birth.year} años"
            except: edad = "—"
            
            notas = str(det['Notas']) if pd.notna(det['Notas']) else 'Sin observaciones clínicas.'
            if 'ALERGIA SEVERA:' in notas:
                notas = notas.replace('ALERGIA SEVERA:', '<strong style="color: #DC2626; background-color: #FEE2E2; padding: 4px 8px; border-radius: 6px; font-style: normal; border: 1px solid #FECACA;">ALERGIA SEVERA:</strong>')
            
            st.markdown(f"""
            <div class="crm-detail-sheet" style="max-width:800px; margin: 24px auto;">
                <div class="crm-detail-header" style="margin-bottom:16px;">
                    <div class="crm-detail-avatar" style="width:80px;height:80px;font-size:2.5em;">{em}</div>
                    <div><h2 style="margin:0;color:#0B1F33;font-size:1.8em;font-weight:800;">{det['Nombre']}</h2><p style="margin:2px 0;color:#6B7280;font-size:1em;">{det['Raza']} · {edad}</p></div>
                </div>
                <hr style="border-top:1px solid #EAEEF2;margin:24px 0;border-bottom:none;">
                <div class="crm-detail-grid" style="grid-template-columns: repeat(2, 1fr); gap: 24px;">
                    <div class="crm-detail-item"><strong>Especie:</strong><br><span style="font-size:1.1em;color:#0B1F33;">{det['Especie']}</span></div>
                    <div class="crm-detail-item"><strong>Peso:</strong><br><span style="font-size:1.1em;color:#0B1F33;">{det['Peso'] or '—'} kg</span></div>
                    <div class="crm-detail-item"><strong>Dueño:</strong><br><span style="font-size:1.1em;color:#0B1F33;">{det['Dueño']}</span></div>
                    <div class="crm-detail-item"><strong>Teléfono:</strong><br><span style="font-size:1.1em;color:#0B1F33;">{det['Tel']}</span></div>
                    <div class="crm-detail-item" style="grid-column: span 2;"><strong>Dirección:</strong><br><span style="font-size:1.1em;color:#0B1F33;">{det['Direccion'] or '—'}</span></div>
                    <div class="crm-detail-item" style="grid-column: span 2;"><strong>Email:</strong><br><span style="font-size:1.1em;color:#0B1F33;">{det['Email'] or '—'}</span></div>
                    <div class="crm-detail-item" style="grid-column: span 2; background-color: #F9FAFB; padding: 12px; border-radius: 8px; border: 1px solid #E5E7EB;"><strong>Observaciones / Alertas Médicas:</strong><br><span style="font-size:1em;color:#374151;line-height:1.5;">{notas}</span></div>
                </div>
            </div>
            """, unsafe_allow_html=True)
            
            st.markdown("<h3 style='margin-top: 32px; margin-bottom: 16px; color: #0B1F33; font-weight: 800;'>Historial Médico del Paciente</h3>", unsafe_allow_html=True)
            
            df_c_vet = pd.read_sql_query("""
                SELECT c.Fecha, v.NombreCompleto as Veterinario, c.Sintomas, c.Diagnostico, 
                       (SELECT Motivo FROM Turno WHERE IDMascota = c.IDMascota AND Fecha = c.Fecha LIMIT 1) as MotivoTurno,
                       (SELECT NombreMedicina || ' (' || Dosis || ', ' || Frecuencia || ' por ' || Duracion || ')' 
                        FROM Medicacion_Activa WHERE IDConsulta = c.IDConsulta LIMIT 1) as Receta,
                       (SELECT TipoEstudio FROM Estudio_Clinico e JOIN Consulta c2 ON e.IDConsulta = c2.IDConsulta WHERE (e.IDConsulta = c.IDConsulta) OR (c2.IDMascota = c.IDMascota AND e.FechaProgramada = c.Fecha) LIMIT 1) as Estudio,
                       (SELECT Estado FROM Estudio_Clinico e JOIN Consulta c2 ON e.IDConsulta = c2.IDConsulta WHERE (e.IDConsulta = c.IDConsulta) OR (c2.IDMascota = c.IDMascota AND e.FechaProgramada = c.Fecha) LIMIT 1) as Estudio_Estado,
                       (SELECT Resultado FROM Estudio_Clinico e JOIN Consulta c2 ON e.IDConsulta = c2.IDConsulta WHERE (e.IDConsulta = c.IDConsulta) OR (c2.IDMascota = c.IDMascota AND e.FechaProgramada = c.Fecha) LIMIT 1) as Estudio_Resultado
                FROM Consulta c 
                LEFT JOIN Veterinario v ON c.IDVeterinario = v.IDVeterinario 
                WHERE c.IDMascota = %s
                ORDER BY c.Fecha DESC
            """, db, params=(selected_id,))
            
            df_v_vet = pd.read_sql_query("SELECT v.Fecha, v.NombreVacuna, vet.NombreCompleto as Veterinario FROM Vacunacion v JOIN Veterinario vet ON v.IDVeterinario = vet.IDVeterinario WHERE v.IDMascota = %s ORDER BY v.Fecha DESC", db, params=(selected_id,))
            
            df_e_vet = pd.read_sql_query("SELECT e.TipoEstudio, e.FechaProgramada, e.Resultado, e.Estado, e.ImagenEstudio FROM Estudio_Clinico e JOIN Consulta c ON e.IDConsulta = c.IDConsulta WHERE c.IDMascota = %s ORDER BY e.FechaProgramada DESC", db, params=(selected_id,))
            
            with st.expander("🩺 Historial de Consultas", expanded=True):
                now_date_str = pd.to_datetime('today').strftime('%Y-%m-%d')
                df_t_futuros = pd.read_sql_query("""
                    SELECT t.Fecha, v.NombreCompleto as Veterinario, 'A la espera del paciente' as Sintomas, 'Pendiente de evaluación' as Diagnostico, 
                           t.Motivo as MotivoTurno, NULL as Receta, NULL as Estudio
                    FROM Turno t
                    LEFT JOIN Veterinario v ON t.IDVeterinario = v.IDVeterinario
                    WHERE t.IDMascota = %s AND t.Fecha > %s AND t.Estado != 'Cancelado'
                      AND NOT EXISTS (SELECT 1 FROM Consulta c WHERE c.IDMascota = t.IDMascota AND c.Fecha = t.Fecha)
                """, db, params=(selected_id, now_date_str))
                
                if df_c_vet.empty and df_t_futuros.empty: st.info("No hay consultas registradas para este paciente.")
                else:
                    timeline_html = '<div class="timeline-wrap">\n'
                    now_date = pd.to_datetime('today').normalize()
                    if not df_c_vet.empty:
                        df_c_vet['FechaDT'] = pd.to_datetime(df_c_vet['Fecha'])
                        pasados = df_c_vet[df_c_vet['FechaDT'] <= now_date]
                        futuros_c = df_c_vet[df_c_vet['FechaDT'] > now_date]
                    else:
                        pasados = pd.DataFrame()
                        futuros_c = pd.DataFrame()
                    
                    df_t_futuros['FechaDT'] = pd.to_datetime(df_t_futuros['Fecha'])
                    futuros = pd.concat([futuros_c, df_t_futuros]).sort_values(by='FechaDT') if not df_t_futuros.empty else futuros_c
                    
                    def render_c(df_sub, title):
                        if df_sub.empty: return ""
                        html = f'<h4 style="color:#0B1F33; margin-top:16px;">{title}</h4><div class="timeline-wrap">\n'
                        for idx, r in df_sub.iterrows():
                            motivo_str = f"Motivo: {r['MotivoTurno']} | " if pd.notna(r['MotivoTurno']) else ""
                            receta_str = f'<div style="margin-top:8px; color:#10B981; font-weight:700; font-size:0.95em;">💊 Recetado: {r["Receta"]}</div>' if pd.notna(r.get("Receta")) and str(r.get("Receta")) != 'None' else '<div style="margin-top:8px; color:#64748B; font-weight:500; font-size:0.9em;">Sin medicación recetada.</div>'
                            est_val = r.get('Estudio') if 'Estudio' in r else r.get('estudio')
                            est_estado = r.get('Estudio_Estado')
                            est_res = r.get('Estudio_Resultado')
                            diag_final = r["Diagnostico"]
                            
                            if est_val and str(est_val) != 'nan' and str(est_val) != 'None':
                                if est_estado == 'Completado' and est_res:
                                    if "Pendiente de resultados del estudio" in str(diag_final):
                                        diag_final = str(diag_final).replace("Pendiente de resultados del estudio.", f"Resultados del estudio recibidos.")
                                        diag_final = str(diag_final).replace("Pendiente de resultados del estudio", f"Resultados del estudio recibidos.")
                                    estudio_str = f'<div style="margin-top:8px; color:#3B82F6; font-weight:600; font-size:0.9em;">🔬 Estudio Realizado: {est_val}<br>📝 Resultado: {est_res}</div>'
                                else:
                                    # Only show "Estudio Solicitado" for past consultations, not in the future timeline
                                    if title == "Pasados":
                                        estudio_str = f'<div style="margin-top:8px; color:#3B82F6; font-weight:600; font-size:0.9em;">🔬 Estudio Solicitado: {est_val}</div>'
                                    else:
                                        estudio_str = ''
                            else:
                                estudio_str = ''
                                
                            html += f'<div class="timeline-item"><div class="timeline-dot"></div><div class="timeline-date">{r["Fecha"]} - {motivo_str}Atendido por Dr/a. {r["Veterinario"]}</div><div class="section-title" style="margin:4px 0;">🩺 Diagnóstico: {diag_final}</div><div class="timeline-desc">Síntomas: {r["Sintomas"]}</div>{receta_str}{estudio_str}</div>\n'
                        html += '</div>\n'
                        return html
                        
                    timeline_html = render_c(pasados, "Pasados") + render_c(futuros, "Programados / Futuros")
                    st.markdown(timeline_html, unsafe_allow_html=True)
            with st.expander("🔬 Estudios Clínicos", expanded=False):
                if df_e_vet.empty: st.info("No hay estudios clínicos registrados.")
                else: 
                    now_date = pd.to_datetime('today').normalize()
                    df_e_vet['FechaDT'] = pd.to_datetime(df_e_vet['FechaProgramada'])
                    pasados = df_e_vet[df_e_vet['FechaDT'] <= now_date]
                    futuros = df_e_vet[df_e_vet['FechaDT'] > now_date]
                    
                    def render_e(df_sub, title):
                        if df_sub.empty: return
                        st.markdown(f'<h4 style="color:#0B1F33; margin-top:16px;">{title}</h4>', unsafe_allow_html=True)
                        for idx, r in df_sub.iterrows():
                            estado_color = "🟢" if r['Estado'] == "Completado" else "🟡"
                            st.markdown(f"""
                            <div class="section-card" style="border-left: 4px solid #22C7D6; margin-bottom: 8px;">
                                <div style="display:flex; justify-content:space-between; margin-bottom: 8px;">
                                    <div class="section-title" style="color:#0B1F33;">{estado_color} {r['TipoEstudio']}</div>
                                    <div style="color:#6B7280; font-size:0.85em;">📅 {r['FechaProgramada'] if pd.notna(r['FechaProgramada']) and str(r['FechaProgramada']).lower() not in ['nan', 'none'] else 'Sin especificar'}</div>
                                </div>
                                <div style="color:#4B5563; font-size:0.9em; background:#F9FAFB; padding:10px; border-radius:8px; border:1px solid #EAEEF2; margin-bottom: 8px;">
                                    <strong>Resultado:</strong> {r['Resultado'] if r['Resultado'] else 'Pendiente de resultados'}
                                </div>
                            """, unsafe_allow_html=True)
                            
                            if pd.notna(r.get('ImagenEstudio')) and r['ImagenEstudio']:
                                import base64
                                img_bytes = base64.b64decode(r['ImagenEstudio'])
                                
                                st.image(img_bytes, width=140)
                                
                                c1, c2, c3, _ = st.columns([1.2, 1.2, 1.2, 6])
                                if c1.button("🔍 Abrir", key=f"btn_open_vet_{idx}", use_container_width=True):
                                    show_image_modal(img_bytes)
                                c2.download_button("💾 Descargar", data=img_bytes, file_name=f"estudio_{r['TipoEstudio']}.png", mime="image/png", use_container_width=True, key=f"dl_vet_{idx}")
                                b64_str = base64.b64encode(img_bytes).decode()
                                html_print = f"""
                                <script>
                                function printImg_{idx}() {{
                                    var win = window.open('');
                                    win.document.write('<html><head><title>Imprimir Estudio</title></head><body style="margin:0;display:flex;justify-content:center;align-items:center;"><img src="data:image/png;base64,{b64_str}" style="max-width:100%; max-height:100vh;" onload="window.print(); window.close();" /></body></html>');
                                    win.document.close();
                                }}
                                </script>
                                <button onclick="printImg_{idx}()" style="width: 100%; padding: 0.35rem 0.75rem; background-color: white; color: #31333F; border: 1px solid rgba(49, 51, 63, 0.2); border-radius: 0.5rem; cursor: pointer; font-size: 14px; font-family: sans-serif; transition: border-color 0.2s, color 0.2s;">
                                    🖨️ Imprimir
                                </button>
                                <style>button:hover {{ border-color: #22C7D6; color: #22C7D6; }}</style>
                                """
                                with c3:
                                    st.components.v1.html(html_print, height=45)
                                    
                            st.markdown("</div>", unsafe_allow_html=True)
                            
                    render_e(pasados, "Pasados")
                    render_e(futuros, "Programados / Futuros")
            
            with st.expander("💉 Historial de Vacunación", expanded=False):
                if df_v_vet.empty: st.info("No hay vacunas registradas para este paciente.")
                else:
                    for idx, r in df_v_vet.iterrows():
                        st.markdown(f"""
                        <div class=\"section-card\" style=\"border-left: 4px solid #10B981; margin-bottom: 8px; padding: 12px; background: white; border-radius: 8px; border: 1px solid #EAEEF2;\">
                            <div style=\"display:flex; justify-content:space-between;\">
                                <div class=\"section-title\" style=\"color:#0B1F33; font-weight:700;\">{r['NombreVacuna']}</div>
                                <div style=\"color:#6B7280; font-size:0.85em;\">{str(r['Fecha'])[:10]}</div>
                            </div>
                            <div style=\"color:#4B5563; font-size:0.9em; margin-top:4px;\">
                                <strong>Aplicada por:</strong> {r['Veterinario']}
                            </div>
                        </div>""", unsafe_allow_html=True)
            st.markdown("<hr style='border-top:1px solid #EAEEF2;margin:24px 0;'>", unsafe_allow_html=True)
            
            col_btn1, col_btn2, _ = st.columns([2,2,4])
            if col_btn1.button("📜 Iniciar Consulta", key="crm_historia_btn", use_container_width=True, type="primary"):
                st.session_state.selected_pet_id = selected_id
                st.session_state.vet_view = "consultorio"
                st.session_state.active_consultation = selected_id
                db.close()
                st.rerun()
        db.close()

    else:
        vet_id = st.session_state.get('vet_id', 1)
        db = get_db()
        q = f"""
        SELECT DISTINCT m.IDMascota, m.Nombre, m.Raza, m.FechaNacimiento, m.Peso_Actual as Peso, t.Descripcion as Especie, c.Nombres as Dueño, c.TelefonoMovil as Tel
        FROM Mascota m
        JOIN Cliente c ON m.IDCliente = c.IDCliente
        LEFT JOIN TipoMascota t ON m.IDTipoMascota = t.IDTipoMascota
        WHERE m.IDMascota IN (
            SELECT IDMascota FROM Turno WHERE IDVeterinario = {vet_id}
            UNION
            SELECT IDMascota FROM Consulta WHERE IDVeterinario = {vet_id}
            UNION
            SELECT IDMascota FROM Vacunacion WHERE IDVeterinario = {vet_id}
        )
        """
        df = pd.read_sql_query(q, db)
        db.close()

        options = [""]
        options_map = {}
        for _, p in df.iterrows():
            due = p.get('dueño', p.get('Dueño', p.get('Due\ufffdo', '')))
            opt_str = f"{p['Nombre']} ({p.get('Raza', '')}) - Dueño: {due}"
            options.append(opt_str)
            options_map[opt_str] = p['IDMascota']

        search_opt = st.selectbox("🔍 Buscar paciente (escribe para filtrar automáticamente):", options=options, index=0)
        if search_opt:
            st.session_state.crm_selected_id = options_map[search_opt]
            st.rerun()
        
        st.markdown(f"<div style='font-size:0.8em;color:#9CA3AF;margin-bottom:16px;'>{len(df)} pacientes en tu red</div>", unsafe_allow_html=True)
        if df.empty:
            st.info("No se encontraron pacientes.")
        else:
            cols = st.columns(3)
            for idx, p in df.iterrows():
                pid = int(p['IDMascota'])
                em = pet_emoji(p['Raza'])
                try: birth = datetime.strptime(str(p['FechaNacimiento'])[:10], '%Y-%m-%d'); edad = f"{now.year - birth.year} años"
                except: edad = "—"
                with cols[idx % 3]:
                    st.markdown(f"""
                    <div class="patient-crm-card" style="margin-bottom:12px; height:100%;">
                        <div class="crm-avatar">{em}</div>
                        <div style="flex:1;"><div class="crm-pet-name">{p['Nombre']}</div><div class="crm-pet-sub">{p['Raza']} · {edad}<br>Dueño: {p['Dueño']}</div></div>
                    </div>
                    """, unsafe_allow_html=True)
                    if st.button("👁️ Ver ficha", key=f"crm_card_btn_{pid}", use_container_width=True):
                        st.session_state.crm_selected_id = pid
                        st.rerun()

def page_consultorio():
    render_topbar("Consultorio", "Registro de consultas y evolución clínica")
    db = get_db()
    vet_id = st.session_state.get('vet_id', 1)
    
    # Traer solo pacientes que tienen turnos pendientes o confirmados hoy, o todos
    q = """SELECT m.IDMascota, m.Nombre, m.Raza, m.Descripcion 
           FROM Mascota m 
           ORDER BY m.Nombre"""
    names_df = pd.read_sql_query(q, db)
    
    if names_df.empty:
        st.warning("No hay pacientes registrados en el sistema.")
        db.close()
        return

    default = None
    if st.session_state.get('selected_pet_id'):
        match = names_df[names_df['IDMascota'] == st.session_state.selected_pet_id]
        if not match.empty: default = int(match.index[0])
    elif st.session_state.get('crm_selected_id'):
        match = names_df[names_df['IDMascota'] == st.session_state.crm_selected_id]
        if not match.empty: default = int(match.index[0])
        
    sel_idx = st.selectbox("Seleccionar paciente para consulta:", options=names_df.index.tolist(), index=default, format_func=lambda i: f"{pet_emoji(names_df.loc[i,'Raza'])}  {names_df.loc[i,'Nombre']} - {names_df.loc[i,'Raza']}", placeholder="Elegí un paciente para comenzar...")
    
    if sel_idx is None:
        st.markdown("""<div style="margin-top: 32px; padding: 32px; text-align: center; background: #F9FAFB; border: 1px dashed #D1D5DB; border-radius: 12px; color: #6B7280;">
        <span style="font-size: 2em;">🐶</span><br><br>
        <strong>Ningún paciente seleccionado</strong><br>
        Buscá y seleccioná un paciente en el menú desplegable de arriba para cargar su historia clínica y comenzar la consulta.
        </div>""", unsafe_allow_html=True)
        db.close()
        return
    pet_id   = int(names_df.loc[sel_idx,'IDMascota'])
    pet_name = names_df.loc[sel_idx,'Nombre']
    pet_raza = names_df.loc[sel_idx,'Raza']
    pet_desc = names_df.loc[sel_idx,'Descripcion']

    # Obtener peso anterior si existe
    peso_ant = pd.read_sql_query("SELECT Peso_KG FROM Seguimiento_Peso WHERE IDMascota=%s ORDER BY Fecha DESC LIMIT 1", db, params=(pet_id,))
    peso_def = float(peso_ant.iloc[0]['Peso_KG']) if not peso_ant.empty else 10.0

    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:14px;background:white;border-radius:16px;border:1px solid #F3F4F6;padding:20px 24px;margin:16px 0;">
        <div style="width:56px;height:56px;border-radius:50%;background:linear-gradient(135deg,#E0F7FA,#EDE9FE);display:flex;align-items:center;justify-content:center;font-size:1.8em;">{pet_emoji(pet_raza)}</div>
        <div><div style="font-size:1.1em;font-weight:700;color:#0B1F33;">{pet_name}</div><div style="font-size:0.82em;color:#9CA3AF;">{pet_raza} • En atención ahora</div></div>
        <span class="badge badge-confirm" style="margin-left:auto;">🩺 Consultorio activo</span>
    </div>""", unsafe_allow_html=True)

    # BANNER DE ALERTA CLÍNICA DE PRE-CONSULTA (Si tiene descripción cargada)
    if pet_desc and pet_desc.strip():
        st.markdown(f"""
        <div style="background-color: #FFF3CD; border-left: 6px solid #FFC107; padding: 16px; border-radius: 8px; margin-bottom: 20px; color: #856404; font-family: sans-serif;">
            <strong style="font-size: 1.1em;">⚠️ ALERTA AL ABRIR LA FICHA (Pre-Consulta)</strong><br>
            <span style="font-size: 0.95em;">{pet_desc}</span>
        </div>
        """, unsafe_allow_html=True)
    
    with st.form("cons_form"):
        st.markdown("#### 📝 Registrar Evolución Clínica")
        cc1, cc2, cc3, cc4 = st.columns(4)
        peso = cc1.number_input("Peso (kg)", value=None, placeholder=f"Ej: {peso_def}", step=0.1)
        altura = cc2.number_input("Altura (cm)", value=None, placeholder="Ej: 45.0", step=0.5)
        temp = cc3.number_input("Temperatura (°C)", value=None, placeholder="Ej: 38.5", step=0.1)
        frec = cc4.text_input("Frec. Cardíaca (bpm)", placeholder="Ej: 110")
        
        estado_gral = st.selectbox("Estado General", ["Bueno","Regular","Reservado","Crítico"], index=None, placeholder="Seleccionar estado...")
        c_symp, c_diag = st.columns(2)
        sintomas = c_symp.text_area("Síntomas reportados", height=100)
        diagnostico = c_diag.text_area("Diagnóstico clínico", height=100)
        obs = st.text_area("Observaciones / Notas adicionales", height=80)
        
        st.markdown("---")
        with st.expander("💊 Recetar Medicación (Opcional)"):
            st.info("Completá todos los campos si deseás recetar medicación. Esta aparecerá en la app del cliente.")
            rm1, rm2 = st.columns(2)
            med_nombre = rm1.text_input("Nombre del Medicamento")
            med_dosis = rm2.text_input("Dosis (Ej: 1 pastilla)")
            med_frec = rm1.text_input("Frecuencia (Ej: Cada 12 horas)")
            med_dur = rm2.number_input("Duración en días", min_value=1, value=7, step=1)
            
        with st.expander(" 🔬 Recetar Estudio Clínico (Opcional)"):
            st.info("Solicitá un estudio para que se le realice al paciente. Quedará pendiente en la sección de Estudios y se agendará un Turno para su realización.")
            estudio_tipo = st.selectbox("Tipo de Estudio", ["", "Análisis de sangre", "Ecografía abdominal", "Ecografía", "Placa Torácica", "Perfil geriátrico", "Raspado cutáneo", "Ecocardiograma", "Otro"])
            estudio_otro = st.text_input("Especificar (si seleccionó 'Otro'):")
            cc_e1, cc_e2 = st.columns(2)
            estudio_fecha = cc_e1.date_input("Fecha programada para el estudio", value=None)
            estudio_hora = cc_e2.text_input("Hora del turno (HH:MM):", value="10:00")
            
        
        
        sf1, sf2, _ = st.columns([1.5, 1, 3.5])
        submit = sf1.form_submit_button("✅ Guardar Historia Clínica", type="primary")
        if sf2.form_submit_button("🖨️ Imprimir", type="secondary"): st.info("Función de impresión próximamente.")
        
        if submit:
            if not diagnostico or not sintomas:
                st.error("⚠️ Es obligatorio ingresar síntomas y diagnóstico.")
            else:
                cursor = db.cursor()
                
                # Insertar Consulta
                cursor.execute("SELECT MAX(IDConsulta) FROM Consulta")
                max_c = cursor.fetchone()[0]
                next_c = 1 if max_c is None else max_c + 1
                
                fecha_hoy = datetime.now().strftime('%Y-%m-%d')
                
                # Combinar obs
                estado_str = estado_gral if estado_gral else "No especificado"
                temp_str = f"Temp: {temp}°C" if temp is not None else "Temp: N/A"
                frec_str = f"Frec: {frec}" if frec else "Frec: N/A"
                notas_completas = f"[{estado_str}] {temp_str}, {frec_str} | {obs}"
                
                diagnostico_final = f"{diagnostico}\n\nObservaciones/Signos Vitales: {notas_completas}"
                cursor.execute("""
                    INSERT INTO Consulta (IDConsulta, IDMascota, IDVeterinario, Fecha, Sintomas, Diagnostico)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (next_c, pet_id, vet_id, fecha_hoy, sintomas, diagnostico_final))
                
                # Insertar Seguimiento Peso si se ingresó uno
                if peso is not None:
                    cursor.execute("SELECT MAX(IDPeso) FROM Seguimiento_Peso")
                    max_p = cursor.fetchone()[0]
                    next_p = 1 if max_p is None else max_p + 1
                    cursor.execute("INSERT INTO Seguimiento_Peso (IDPeso, IDMascota, Fecha, Peso_KG) VALUES (%s, %s, %s, %s)", (next_p, pet_id, fecha_hoy, peso))
                
                # Si hay medicación
                if med_nombre.strip() and med_dosis.strip() and med_frec.strip():
                    cursor.execute("SELECT MAX(IDMedicacion) FROM Medicacion_Activa")
                    max_m = cursor.fetchone()[0]
                    next_m = 1 if max_m is None else max_m + 1
                    cursor.execute("""
                        INSERT INTO Medicacion_Activa (IDMedicacion, IDMascota, IDConsulta, NombreMedicina, Dosis, Frecuencia, Duracion)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, (next_m, pet_id, next_c, med_nombre.strip(), med_dosis.strip(), med_frec.strip(), med_dur))
                    
                    # Generar un solo recordatorio por el total de la duración para que la app del cliente lo levante (como hicimos antes)
                    cursor.execute("SELECT MAX(IDRecordatorio) FROM Recordatorio")
                    max_r = cursor.fetchone()[0]
                    next_r = 1 if max_r is None else max_r + 1
                    for dia in range(int(med_dur)):
                        f_recordatorio = (datetime.now() + timedelta(days=dia)).strftime('%Y-%m-%d')
                        estado_rec = 'Pendiente' if dia > 0 else 'Completado'
                        cursor.execute("""
                            INSERT INTO Recordatorio (IDRecordatorio, IDMascota, IDMedicacion, Tipo, FechaHora, Estado)
                            VALUES (%s, %s, %s, %s, %s, %s)
                        """, (next_r + dia, pet_id, next_m, f"Medicación ({med_nombre.strip()})", f_recordatorio, estado_rec))
                        
                # Si hay estudio recetado
                tipo_final = estudio_otro.strip() if estudio_tipo == "Otro" else estudio_tipo
                if tipo_final:
                    f_est = str(estudio_fecha) if estudio_fecha else fecha_hoy
                    
                    # 1. Crear Consulta Futura
                    cursor.execute("SELECT MAX(IDConsulta) FROM Consulta")
                    max_c_futuro = cursor.fetchone()[0]
                    next_c_futuro = 1 if max_c_futuro is None else max_c_futuro + 1
                    cursor.execute("""
                    INSERT INTO Consulta (IDConsulta, IDMascota, IDVeterinario, Fecha, Sintomas, Diagnostico)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """, (next_c_futuro, pet_id, vet_id, f_est, f"Asistir a realizar estudio: {tipo_final}", "Pendiente de resultados del estudio."))

                    # 2. Insertar Estudio_Clinico vinculado a la Consulta Futura
                    cursor.execute("SELECT MAX(IDEstudio) FROM Estudio_Clinico")
                    max_e = cursor.fetchone()[0]
                    next_e = 1 if max_e is None else max_e + 1
                    cursor.execute("""
                    INSERT INTO Estudio_Clinico (IDEstudio, IDConsulta, TipoEstudio, FechaProgramada, Resultado, Estado)
                    VALUES (%s, %s, %s, %s, %s, 'Pendiente')
                    """, (next_e, next_c, tipo_final, f_est, None))
                    
                    # Agendar automáticamente en el calendario (Turno)
                    cursor.execute("SELECT MAX(IDTurno) FROM Turno")
                    max_t = cursor.fetchone()[0]
                    next_t = 1 if max_t is None else max_t + 1
                    cursor.execute("""
                        INSERT INTO Turno (IDTurno, IDMascota, IDVeterinario, Fecha, Hora, Motivo, Estado)
                        VALUES (%s, %s, %s, %s, %s, %s, 'Confirmado')
                    """, (next_t, pet_id, vet_id, f_est, str(estudio_hora)[:5], f"Estudio Clínico: {tipo_final}"))
                        
                db.commit()
                st.success(f"🎉 ¡Historia clínica de {pet_name} actualizada correctamente y vinculada con el cliente!")
                st.session_state.selected_pet_id = None
                st.session_state.crm_selected_id = pet_id
    db.close()

def page_vacunacion():
    show_search_results()
    st.markdown("""<h2 style="color:#0B1F33; font-weight:800; font-size:1.8em; margin-top:20px; margin-bottom:5px; border:none; padding:0;">Gestión de Vacunación</h2><div style="width:240px; height:4px; background-color:#B8C29E; margin-bottom:28px;"></div>""", unsafe_allow_html=True)
    vet_id = st.session_state.get('vet_id', 1)
    t1, t2 = st.tabs(["📋 Consultas Pendientes", "📜 Historial de Vacunas"])
    with t1:
        db = get_db()
        q_pend = f"""SELECT t.IDTurno, t.IDMascota, t.Fecha, t.Hora, m.Nombre as Mascota, m.Raza, c.Nombres as Dueño FROM Turno t JOIN Mascota m ON t.IDMascota = m.IDMascota JOIN Cliente c ON m.IDCliente = c.IDCliente WHERE t.Motivo = 'Vacunación' AND t.Estado = 'Pendiente' AND t.IDVeterinario = {vet_id} ORDER BY t.Fecha ASC, t.Hora ASC"""
        df_pend = pd.read_sql_query(q_pend, db)
        db.close()
        
        if df_pend.empty: st.info("No hay consultas de vacunación pendientes.")
        else:
            for idx, r in df_pend.iterrows():
                col_main, _ = st.columns([1.3, 1])
                with col_main:
                    st.markdown(f"""
                    <div style="background: #F0FDFA; border-radius: 12px; border: 1px solid #CCFBF1; padding: 16px; margin-bottom: 12px; box-shadow: 0 2px 4px rgba(0,0,0,0.02);">
                        <span style="font-weight: 700; color: #0B1F33; font-size: 1.05em;">{r['Mascota']}</span> · <span style="font-size: 0.85em; color: #6B7280;">{r['Raza']}</span>
                        <div style="font-size: 0.85em; color: #4B5563; margin-top: 4px;"><b>Dueño:</b> {r['Dueño']} | <b>Fecha/Hora:</b> {r['Fecha']} a las {r['Hora']}</div>
                    </div>
                    """, unsafe_allow_html=True)
                    vac_col, btn_confirm, btn_reject = st.columns([2.5, 1, 1])
                    vac_input = vac_col.text_input("Vacuna a aplicar", key=f"vac_name_{r['IDTurno']}", placeholder="Ej. Antirrábica, Séxtuple")
                    if btn_confirm.button("✅ Confirmar", key=f"btn_conf_{r['IDTurno']}", use_container_width=True):
                        if not vac_input.strip(): st.warning("Por favor, ingresa el tipo de vacuna antes de confirmar.")
                        else:
                            try:
                                db = get_db()
                                c = db.cursor()
                                c.execute("UPDATE Turno SET Estado = 'Confirmado' WHERE IDTurno = %s", (r['IDTurno'],))
                                vet_id = st.session_state.get('vet_id', 1)
                                c.execute("INSERT INTO Vacunacion (IDMascota, IDVeterinario, Fecha, NombreVacuna) VALUES (%s, %s, %s, %s)", (r['IDMascota'], vet_id, datetime.now().strftime("%Y-%m-%d"), vac_input.strip()))
                                db.commit()
                                db.close()
                                st.success(f"¡Vacuna '{vac_input.strip()}' registrada con éxito para {r['Mascota']}!"); st.rerun()
                            except Exception as e: st.error(f"Error al guardar: {e}")
                    if btn_reject.button("❌ Rechazar", key=f"btn_rej_{r['IDTurno']}", use_container_width=True):
                        try:
                            db = get_db(); c = db.cursor(); c.execute("UPDATE Turno SET Estado = 'Rechazado' WHERE IDTurno = %s", (r['IDTurno'],)); db.commit(); db.close()
                            st.warning(f"Consulta de vacunación rechazada para {r['Mascota']}."); st.rerun()
                        except Exception as e: st.error(f"Error al guardar: {e}")
                    st.markdown("<hr style='margin:16px 0; border-top: 1px dashed #EAEEF2;'>", unsafe_allow_html=True)
    with t2:
        db = get_db()
        q_hist = f"""SELECT v.IDVacunacion, m.Nombre as Mascota, c.Nombres as Dueño, v.Fecha, v.NombreVacuna, vet.NombreCompleto as Veterinario FROM Vacunacion v JOIN Mascota m ON v.IDMascota = m.IDMascota JOIN Cliente c ON m.IDCliente = c.IDCliente LEFT JOIN Veterinario vet ON v.IDVeterinario = vet.IDVeterinario WHERE v.IDVeterinario = {vet_id} ORDER BY v.Fecha DESC, v.IDVacunacion DESC LIMIT 50"""
        df_hist = pd.read_sql_query(q_hist, db)
        db.close()
        if df_hist.empty: st.info("No hay vacunas registradas en el historial.")
        else:
            table_html = "<table class='custom-html-table'><thead><tr><th>Fecha</th><th>Paciente</th><th>Dueño</th><th>Vacuna Aplicada</th><th>Veterinario/a</th></tr></thead><tbody>"
            for _, r in df_hist.iterrows():
                table_html += f"<tr><td>{r['Fecha']}</td><td><strong>{r['Mascota']}</strong></td><td>{r['Dueño']}</td><td>{r['NombreVacuna']}</td><td>{r['Veterinario'] or '—'}</td></tr>"
            table_html += "</tbody></table>"
            st.markdown(table_html, unsafe_allow_html=True)

def page_estudios():
    show_search_results()
    st.markdown("""<h2 style="color:#0B1F33; font-weight:800; font-size:1.8em; margin-top:20px; margin-bottom:5px; border:none; padding:0;">Gestión de Estudios Clínicos</h2><div style="width:240px; height:4px; background-color:#22C7D6; margin-bottom:28px;"></div>""", unsafe_allow_html=True)
    vet_id = st.session_state.get('vet_id', 1)
    
    t1, t2 = st.tabs(["📋 Estudios Pendientes", "📜 Historial de Estudios"])
    
    with t1:
        db = get_db()
        q_pend = f"""SELECT ec.IDEstudio, ec.TipoEstudio, ec.FechaProgramada, m.Nombre as Mascota, m.Raza, c.Nombres as Dueño, ec.IDConsulta FROM Estudio_Clinico ec JOIN Consulta con ON ec.IDConsulta = con.IDConsulta JOIN Mascota m ON con.IDMascota = m.IDMascota JOIN Cliente c ON m.IDCliente = c.IDCliente WHERE ec.Estado IN ('Pendiente', 'En proceso') AND con.IDVeterinario = {vet_id} ORDER BY ec.IDEstudio ASC"""
        df_pend = pd.read_sql_query(q_pend, db)
        db.close()
        if df_pend.empty: st.info("No hay estudios clínicos pendientes solicitados por vos.")
        else:
            for idx, r in df_pend.iterrows():
                col_main, _ = st.columns([1.3, 1])
                with col_main:
                    st.markdown(f"""
                    <div style="background: #EFF6FF; border-radius: 12px; border: 1px solid #DBEAFE; padding: 16px; margin-bottom: 12px; box-shadow: 0 2px 4px rgba(0,0,0,0.02);">
                        <span style="font-weight: 700; color: #0B1F33; font-size: 1.05em;">{r['Mascota']}</span> · <span style="font-size: 0.85em; color: #6B7280;">{r['Raza']}</span>
                        <div style="font-size: 0.85em; color: #4B5563; margin-top: 4px;"><b>Estudio Solicitado:</b> {r['TipoEstudio']} | <b>Fecha Programada:</b> {r['FechaProgramada']} | <b>Dueño:</b> {r['Dueño']}</div>
                    </div>
                    """, unsafe_allow_html=True)
                    res_input = st.text_area("Resultado / Conclusión del estudio", key=f"est_res_{r['IDEstudio']}", placeholder="Ingresá los resultados o tu conclusión del estudio aquí...", height=70)
                    res_file = st.file_uploader("Adjuntar informe / foto (Opcional)", type=['png', 'jpg', 'jpeg', 'pdf'], key=f"est_file_{r['IDEstudio']}")
                    btn_col1, btn_col2 = st.columns(2)
                    if btn_col1.button(" Confirmar y Guardar", key=f"btn_est_conf_{r['IDEstudio']}", use_container_width=True):
                        if not res_input.strip(): st.warning("Por favor, ingresá los resultados antes de completar el estudio.")
                        else:
                            import base64
                            file_data = None
                            if res_file is not None:
                                file_data = base64.b64encode(res_file.read()).decode('utf-8')
                            try:
                                db = get_db(); c = db.cursor()
                                if file_data:
                                    c.execute("UPDATE Estudio_Clinico SET Estado = 'Completado', Resultado = %s, ImagenEstudio = %s WHERE IDEstudio = %s", (res_input.strip(), file_data, r['IDEstudio']))
                                else:
                                    c.execute("UPDATE Estudio_Clinico SET Estado = 'Completado', Resultado = %s WHERE IDEstudio = %s", (res_input.strip(), r['IDEstudio']))
                                db.commit(); db.close()
                                st.success(f"Estudio de {r['TipoEstudio']} para {r['Mascota']} completado con éxito!"); st.rerun()
                            except Exception as e: st.error(f"Error al guardar: {e}")
                    if btn_col2.button("❌ Rechazar", key=f"btn_est_rej_{r['IDEstudio']}", use_container_width=True):
                        try:
                            db = get_db(); c = db.cursor(); c.execute("UPDATE Estudio_Clinico SET Estado = 'Rechazado' WHERE IDEstudio = %s", (r['IDEstudio'],)); db.commit(); db.close()
                            st.warning(f"Estudio de {r['TipoEstudio']} rechazado para {r['Mascota']}."); st.rerun()
                        except Exception as e: st.error(f"Error al guardar: {e}")
                    st.markdown("<hr style='margin:16px 0; border-top: 1px dashed #EAEEF2;'>", unsafe_allow_html=True)
                    
    with t2:
        db = get_db()
        q_hist = f"""SELECT ec.IDEstudio, m.Nombre as Mascota, c.Nombres as Dueño, ec.TipoEstudio, ec.Resultado FROM Estudio_Clinico ec JOIN Consulta con ON ec.IDConsulta = con.IDConsulta JOIN Mascota m ON con.IDMascota = m.IDMascota JOIN Cliente c ON m.IDCliente = c.IDCliente WHERE ec.Estado = 'Completado' AND con.IDVeterinario = {vet_id} ORDER BY ec.IDEstudio DESC LIMIT 50"""
        df_hist = pd.read_sql_query(q_hist, db)
        db.close()
        if df_hist.empty: st.info("No hay estudios clínicos completados en tu historial.")
        else:
            table_html = "<table class='custom-html-table'><thead><tr><th>Tipo de Estudio</th><th>Paciente</th><th>Dueño</th><th>Resultados/Conclusión</th></tr></thead><tbody>"
            for _, r in df_hist.iterrows():
                table_html += f"<tr><td>{r['TipoEstudio']}</td><td><strong>{r['Mascota']}</strong></td><td>{r['Dueño']}</td><td>{r['Resultado']}</td></tr>"
            table_html += "</tbody></table>"
            st.markdown(table_html, unsafe_allow_html=True)

def page_asistente_vet():
    show_search_results()
    st.markdown("""<h2 style="color:#0B1F33; font-weight:800; font-size:1.8em; margin-top:20px; margin-bottom:5px; border:none; padding:0;">Asistente Virtual 💬</h2><div style="width:240px; height:4px; background-color:#22C7D6; margin-bottom:28px;"></div>""", unsafe_allow_html=True)
    st.markdown("<p style='color: #6B7280; font-size: 0.95em; margin-bottom: 20px;'>Pregúntele al asistente sobre el historial de cualquier mascota ingresando su nombre. Toda la conversación quedará registrada en MongoDB.</p>", unsafe_allow_html=True)
    
    # Inicializar el ChatbotManager
    from asistente import ChatbotManager
    chatbot = ChatbotManager(mongo_uri=st.secrets.get("MONGO_URI", ""), sqlite_db_path=st.secrets["DATABASE_URL"], api_key=st.secrets.get("GEMINI_API_KEY"))
    
    # Cargar el historial desde MongoDB (o inicializarlo en sesión si MongoDB no está activo)
    vet_id = st.session_state.vet_id
    if 'chat_messages_vet' not in st.session_state:
        historial_db = chatbot.obtener_historial_vet(vet_id)
        if historial_db:
            st.session_state.chat_messages_vet = [{"role": msg["remitente"], "content": msg["contenido"]} for msg in historial_db]
        else:
            st.session_state.chat_messages_vet = [
                {"role": "assistant", "content": f"🩺 ¡Bienvenido, Dr/a. {st.session_state.vet_nombre}! Soy su asistente clínico de BioPet Manager. ¿Sobre qué mascota desea consultar hoy?"}
            ]
            
    # Renderizar los mensajes del chat
    for message in st.session_state.chat_messages_vet:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            
    # Entrada de texto del chat
    if prompt := st.chat_input("Escribe tu consulta aquí..."):
        # 1. Mostrar mensaje del usuario
        with st.chat_message("user"):
            st.markdown(prompt)
        st.session_state.chat_messages_vet.append({"role": "user", "content": prompt})
        chatbot.guardar_mensaje_vet(vet_id, "user", prompt)
        
        # 2. Generar respuesta
        respuesta = chatbot.generar_respuesta_vet(prompt, vet_id)
        
        # 3. Mostrar respuesta del asistente
        with st.chat_message("assistant"):
            st.markdown(respuesta)
        st.session_state.chat_messages_vet.append({"role": "assistant", "content": respuesta})
        chatbot.guardar_mensaje_vet(vet_id, "assistant", respuesta)

def page_perfil():
    show_search_results()
    st.markdown("""<h2 style="color:#0B1F33; font-weight:800; font-size:1.8em; margin-top:20px; margin-bottom:5px; border:none; padding:0;">Perfil del Veterinario</h2><div style="width:240px; height:4px; background-color:#22C7D6; margin-bottom:28px;"></div>""", unsafe_allow_html=True)
    vet_id = st.session_state.get('vet_id', 1)
    db = get_db()
    c = db.cursor()
    c.execute("SELECT NombreCompleto, TelefonoContacto FROM Veterinario WHERE IDVeterinario = %s", (vet_id,))
    row = c.fetchone()
    if not row:
        st.error("No se pudo cargar el perfil del veterinario."); db.close(); return
    nombre_actual, tel_actual = row[0], row[1]
    c.execute("SELECT IDEspecialidad, NombreEspecialidad FROM Especialidad ORDER BY NombreEspecialidad")
    all_specs = c.fetchall()
    c.execute("SELECT e.IDEspecialidad, e.NombreEspecialidad FROM Especialidad e JOIN Veterinario_Especialidad ve ON e.IDEspecialidad = ve.IDEspecialidad WHERE ve.IDVeterinario = %s", (vet_id,))
    current_specs = c.fetchall()
    db.close()
    
    st.markdown("""
    <style>
    span[data-baseweb="tag"] { background-color: #E0F7FA !important; border: 1px solid #22C7D6 !important; border-radius: 4px !important; padding-left: 8px !important; }
    span[data-baseweb="tag"] * { color: #00838F !important; }
    span[data-baseweb="tag"] span[aria-hidden="true"] { display: none !important; }
    span[data-baseweb="tag"] div { display: none !important; }
    button[data-testid="baseButton-primary"] { background-color: #22C7D6 !important; color: white !important; border: none !important; border-radius: 8px !important; font-weight: 600 !important; padding: 6px 16px !important; }
    </style>
    <div style="background-color: #F9FAFB; border: 1px solid #E5E7EB; border-radius: 8px; padding: 24px; margin-bottom: 24px;">
    """, unsafe_allow_html=True)

    new_nombre = st.text_input("Nombre Completo", value=nombre_actual, key="perfil_nombre")
    new_tel = st.text_input("Teléfono de Contacto", value=tel_actual or "", key="perfil_tel")
    
    seen_names = set(); unique_specs = []
    for s in all_specs:
        if s[1] not in seen_names: seen_names.add(s[1]); unique_specs.append({"id": s[0], "name": s[1]})
    
    current_spec_names = {s[1] for s in current_specs}
    default_options = [o for o in unique_specs if o["name"] in current_spec_names]
    selected_specs = st.multiselect("Especialidades", options=unique_specs, default=default_options, format_func=lambda x: x["name"], key="perfil_specs_ms")
    
    name_changed = new_nombre.strip() != nombre_actual
    tel_changed = new_tel.strip() != (tel_actual or "")
    selected_spec_names = {s["name"] for s in selected_specs}
    specs_changed = selected_spec_names != current_spec_names
    
    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
    
    if name_changed or tel_changed or specs_changed:
        if st.button("Guardar Cambios", type="primary"):
            if not new_nombre.strip(): 
                st.error("El nombre completo no puede estar vacío.")
            else:
                try:
                    db = get_db(); c = db.cursor()
                    c.execute("UPDATE Veterinario SET NombreCompleto = %s, TelefonoContacto = %s WHERE IDVeterinario = %s", (new_nombre.strip(), new_tel.strip(), vet_id))
                    c.execute("DELETE FROM Veterinario_Especialidad WHERE IDVeterinario = %s", (vet_id,))
                    for s in selected_specs: 
                        c.execute("INSERT INTO Veterinario_Especialidad (IDVeterinario, IDEspecialidad) VALUES (%s, %s)", (vet_id, s["id"]))
                    db.commit(); db.close()
                    st.session_state.vet_nombre = new_nombre.strip()
                    st.rerun()
                except Exception as e: 
                    st.error(f"Error al actualizar el perfil: {e}")

    st.markdown("</div>", unsafe_allow_html=True)


# ─── ROUTER PRINCIPAL ──────────────────────────────────────────────────────────

inject_css()

if st.session_state.rol is None:
    page_login()

elif st.session_state.rol == "veterinario":
    render_sidebar()
    st.markdown("<div class='main-content'>", unsafe_allow_html=True)
    v = st.session_state.vet_view
    if   v == "home":       page_home()
    elif v == "calendario": page_calendario()
    elif v == "pacientes":  page_pacientes()
    elif v == "consultorio":page_consultorio()
    elif v == "perfil":     page_perfil()
    elif v == "vacunacion": page_vacunacion()
    elif v == "estudios":   page_estudios()
    elif v == "asistente":  page_asistente_vet()
    else:
        render_topbar(v.capitalize(), "Sección en construcción")
        st.markdown("""<div style="text-align:center;padding:80px;color:#9CA3AF;"><div style="font-size:3em;margin-bottom:16px;">🚧</div><h3 style="color:#374151;">Sección en desarrollo</h3><p>Esta funcionalidad estará disponible próximamente.</p></div>""", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

elif st.session_state.rol == "cliente":
    # --- AUTO-COMPLETAR RECORDATORIOS PASADOS ---
    try:
        db = get_db()
        c = db.cursor()
        c.execute("UPDATE Recordatorio SET Estado = 'Completado' WHERE Estado = 'Pendiente' AND FechaHora::DATE < CURRENT_DATE")
        db.commit()
        db.close()
    except Exception as e:
        pass

    # ----------------- VISTA INDIVIDUAL DE MASCOTA (FICHA CLÍNICA) -----------------
    
    if st.session_state.selected_pet_id is not None:
        
        st.markdown("<div class='main-content'>", unsafe_allow_html=True)
        pet_id = st.session_state.selected_pet_id
        
        conexion = get_db()
        pet_df = pd.read_sql_query("""
            SELECT m.Nombre, m.Raza, m.FechaNacimiento, m.Descripcion,
                   s.Descripcion as Sexo, t.Descripcion as Tipo,
                   COALESCE((SELECT CAST(Peso_KG AS TEXT) FROM Seguimiento_Peso WHERE IDMascota = m.IDMascota ORDER BY Fecha DESC LIMIT 1), 'Sin datos') as Peso_Actual
            FROM Mascota m
            LEFT JOIN Sexo s ON m.IDSexo = s.IDSexo
            LEFT JOIN TipoMascota t ON m.IDTipoMascota = t.IDTipoMascota
            WHERE m.IDMascota = %s
        """, conexion, params=(pet_id,))
        
        if not pet_df.empty:
            pet = pet_df.iloc[0]
            
            

            with st.sidebar:
                st.markdown(f'''
                <div class="sidebar-brand" style="text-align: center; padding-bottom: 10px;">
                    <div class="brand-logo" style="justify-content: center; margin-bottom: 16px;">
                        <img src="data:image/png;base64,{get_logo_b64()}" style="height: 90px; border-radius: 50%; box-shadow: 0 6px 16px rgba(0,0,0,0.1);">
                    </div>
                    <div style="font-size:0.85em; font-weight: 700; color:#4B5563;">Portal del Cliente</div>
                </div>
                ''', unsafe_allow_html=True)
                
                st.markdown("<div class='nav-section'><div class='nav-label' style='font-weight:700; color:#64748B; font-size:0.85em; text-transform:uppercase; margin-bottom:12px;'>Ficha Clínica</div></div>", unsafe_allow_html=True)
                secciones = ["Información General", "Recordatorios", "Historial Clínico", "Estudios", "Evolución Física", "Turnos", "Asistente Virtual 💬"]
                seccion_pet = st.radio("Navegación", secciones, label_visibility="collapsed")
                
                st.markdown("<hr style='border:1px solid #EAEEF2;'>", unsafe_allow_html=True)
                if st.button("⬅️ Volver al Dashboard", use_container_width=True):
                    st.session_state.selected_pet_id = None
                    st.session_state.pop('chat_messages', None)
                    st.session_state.pop('chat_pet_id', None)
                    st.rerun()
                
                st.markdown("<div style='flex:1'></div>", unsafe_allow_html=True)
                st.markdown("<div style='position:absolute;bottom:0;left:0;right:0;padding:16px;border-top:1px solid #EAEEF2;'>", unsafe_allow_html=True)
                if st.button("🚪 Cerrar Sesión", key="logout_btn_cliente_pet", use_container_width=True):
                    st.session_state.rol = None; st.session_state.cliente_logueado = False; st.rerun()
                st.markdown("</div>", unsafe_allow_html=True)
            
            st.markdown('''<style>
            .stTabs [data-baseweb="tab-panel"] {
                padding: 1.5rem 2rem !important;
                background-color: #ffffff;
                border-radius: 12px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.03);
            }
            </style>''', unsafe_allow_html=True)
                
            try:
                birth = datetime.strptime(str(pet['FechaNacimiento'])[:10], '%Y-%m-%d')
                age_years = datetime.now().year - birth.year
                edad_str = f"{age_years} años"
            except:
                edad_str = pet['FechaNacimiento']

            if seccion_pet == "Información General":
                raza_str = str(pet['Raza']).lower()
                especie_str = str(pet['Tipo']).lower() if 'Tipo' in pet else 'perro'
                if 'gato' in especie_str or 'feli' in especie_str: img_url = "https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?auto=format&fit=crop&w=200&q=80"
                else: img_url = "https://images.unsplash.com/photo-1552053831-71594a27632d?auto=format&fit=crop&w=200&q=80"
                
                st.markdown(f"""
                <div style="display: flex; flex-direction: column; align-items: center; margin-top: 30px; margin-bottom: 40px;">
                    <div style="width:240px; height:240px; border-radius:50%; background-image:url('{img_url}'); background-size:cover; background-position:center; border:8px solid #E0F7FA; box-shadow:0 12px 32px rgba(0,0,0,0.1);"></div>
                    <h1 style="margin-top: 24px; color: #0B1F33; font-weight: 800; font-size: 3.5em;">{pet['Nombre']}</h1>
                </div>
                """, unsafe_allow_html=True)
                
                c1, c2, c3 = st.columns([1, 2, 1])
                with c2:
                    st.markdown(f"""
                    <div class="section-card" style="padding: 40px; font-size: 1.15em; line-height: 2;">
                        <div style="display:flex; justify-content:space-between; border-bottom:1px solid #EAEEF2; padding-bottom:16px; margin-bottom:16px;">
                            <span style="color:#9CA3AF; font-weight:600; text-transform:uppercase; font-size:0.85em; letter-spacing:1px;">Especie</span>
                            <strong style="color:#0B1F33;">{pet['Tipo']}</strong>
                        </div>
                        <div style="display:flex; justify-content:space-between; border-bottom:1px solid #EAEEF2; padding-bottom:16px; margin-bottom:16px;">
                            <span style="color:#9CA3AF; font-weight:600; text-transform:uppercase; font-size:0.85em; letter-spacing:1px;">Raza</span>
                            <strong style="color:#0B1F33;">{pet['Raza']}</strong>
                        </div>
                        <div style="display:flex; justify-content:space-between; border-bottom:1px solid #EAEEF2; padding-bottom:16px; margin-bottom:16px;">
                            <span style="color:#9CA3AF; font-weight:600; text-transform:uppercase; font-size:0.85em; letter-spacing:1px;">Sexo</span>
                            <strong style="color:#0B1F33;">{pet['Sexo']}</strong>
                        </div>
                        <div style="display:flex; justify-content:space-between; border-bottom:1px solid #EAEEF2; padding-bottom:16px; margin-bottom:16px;">
                            <span style="color:#9CA3AF; font-weight:600; text-transform:uppercase; font-size:0.85em; letter-spacing:1px;">Edad</span>
                            <strong style="color:#0B1F33;">{edad_str}</strong>
                        </div>
                        <div style="display:flex; justify-content:space-between; border-bottom:1px solid #EAEEF2; padding-bottom:16px; margin-bottom:16px;">
                            <span style="color:#9CA3AF; font-weight:600; text-transform:uppercase; font-size:0.85em; letter-spacing:1px;">Peso Actual</span>
                            <strong style="color:#0B1F33;">{pet['Peso_Actual']} kg</strong>
                        </div>
                        <div style="margin-top: 32px;">
                            <span style="color:#9CA3AF; font-weight:600; text-transform:uppercase; font-size:0.85em; letter-spacing:1px; display:block; margin-bottom:12px;">Descripción y Notas Adicionales</span>
                            <div style="background:#F9FAFB; padding:20px; border-radius:16px; color:#4B5563; font-style:italic; border:1px solid #EAEEF2;">
                                \"{pet['Descripcion'].replace('ALERGIA SEVERA:', '<strong style=\'color: #DC2626; background-color: #FEE2E2; padding: 4px 8px; border-radius: 6px; font-style: normal; border: 1px solid #FECACA;\'>ALERGIA SEVERA:</strong>')}\"
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
            
            elif seccion_pet == "Recordatorios":
                st.markdown("<h2 style='font-weight:800; color:#0B1F33;'>Calendario de Cuidados y Recordatorios</h2>", unsafe_allow_html=True)

                # Render Pending Reminders Banner
                df_all_rec = pd.read_sql_query("""
                    SELECT r.Tipo, r.FechaHora, m.Frecuencia 
                    FROM Recordatorio r
                    LEFT JOIN Medicacion_Activa m ON r.IDMedicacion = m.IDMedicacion
                    WHERE r.IDMascota = %s AND r.Estado = 'Pendiente' 
                    ORDER BY r.FechaHora ASC
                """, conexion, params=(pet_id,))
                if df_all_rec.empty:
                    st.markdown('''
                        <div style="background: linear-gradient(135deg, #F0FDF4 0%, #D1FAE5 100%); border-radius: 16px; padding: 24px; text-align: center; margin-bottom: 24px; border: 1px solid #A7F3D0; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.1);">
                            <div style="font-size: 2.5em; margin-bottom: 8px;">✨</div>
                            <h3 style="color: #065F46; font-weight: 800; margin: 0; font-size: 1.3em;">¡Todo al día!</h3>
                            <p style="color: #047857; margin: 8px 0 0 0; font-size: 0.95em;">No tiene ningún recordatorio ni tarea pendiente.</p>
                        </div>
                    ''', unsafe_allow_html=True)
                else:
                    st.markdown("<h4 style='color:#374151; font-weight:700; margin-bottom:12px; font-size: 1.1em;'>🔔 Próximos Eventos Pendientes</h4>", unsafe_allow_html=True)
                    df_all_rec['Tipo_Group'] = df_all_rec['Tipo'].apply(lambda x: x.split(' - ')[0] + ')' if ' - ' in x else x)
                    
                    # Group by Type and get first Frecuencia
                    grouped_rec = df_all_rec.groupby('Tipo_Group').agg(count=('Tipo_Group', 'size'), Frecuencia=('Frecuencia', 'first')).reset_index()
                    for _, row_rec in grouped_rec.iterrows():
                        frec_str = str(row_rec['Frecuencia']).lower()
                        dosis_por_dia = 1
                        if "cada " in frec_str and " hora" in frec_str:
                            import re
                            nums = re.findall(r'\d+', frec_str)
                            if nums and int(nums[0]) > 0: dosis_por_dia = 24 // int(nums[0])
                            
                        total_dosis = row_rec['count'] * dosis_por_dia
                        dosis_str = f"Quedan {total_dosis} dosis" if total_dosis > 1 else "1 dosis pendiente"
                        st.markdown(f'''
                        <div style="background: white; border-radius: 12px; padding: 12px 16px; border-left: 4px solid #22C7D6; border-top: 1px solid #EAEEF2; border-right: 1px solid #EAEEF2; border-bottom: 1px solid #EAEEF2; margin-bottom: 8px; display:flex; justify-content:space-between; align-items:center;">
                            <span style="font-weight: 600; color: #0B1F33; font-size: 0.95em;">{row_rec['Tipo_Group']}</span>
                            <span style="background: #F3F4F6; color: #4B5563; padding: 4px 10px; border-radius: 8px; font-size: 0.8em; font-weight: 600;">{dosis_str}</span>
                        </div>
                        ''', unsafe_allow_html=True)
                    st.markdown("<div style='margin-bottom: 24px;'></div>", unsafe_allow_html=True)
                df_rec = pd.read_sql_query("SELECT IDRecordatorio, Tipo, FechaHora, Estado FROM Recordatorio WHERE IDMascota = %s AND Tipo LIKE 'Medicación%%' ORDER BY FechaHora ASC", conexion, params=(pet_id,))
                
                # Obtener Turnos (Futuros) y Consultas (Pasadas) para el calendario
                df_turnos = pd.read_sql_query("SELECT Fecha, Motivo, Estado FROM Turno WHERE IDMascota = %s AND Estado != 'Cancelado'", conexion, params=(pet_id,))
                df_consultas = pd.read_sql_query("SELECT Fecha, Sintomas FROM Consulta WHERE IDMascota = %s", conexion, params=(pet_id,))
                df_estudios = pd.read_sql_query("SELECT e.FechaProgramada as Fecha, e.TipoEstudio, e.Estado FROM Estudio_Clinico e JOIN Consulta c ON e.IDConsulta = c.IDConsulta WHERE c.IDMascota = %s", conexion, params=(pet_id,))
                
                with st.expander(" 📅 Desplegar Calendario Clínico", expanded=False):
                        if 'cal_month' not in st.session_state: st.session_state.cal_month = now.month
                        if 'cal_year' not in st.session_state: st.session_state.cal_year = now.year
                        
                        col_mes, col_ano = st.columns(2)
                        
                        meses_opciones = {1:'Enero', 2:'Febrero', 3:'Marzo', 4:'Abril', 5:'Mayo', 6:'Junio', 7:'Julio', 8:'Agosto', 9:'Septiembre', 10:'Octubre', 11:'Noviembre', 12:'Diciembre'}
                        mes_inverso = {v: k for k, v in meses_opciones.items()}
                        
                        m_sel = col_mes.selectbox("Mes", options=list(meses_opciones.values()), index=st.session_state.cal_month - 1)
                        y_sel = col_ano.selectbox("Año", options=list(range(2020, 2031)), index=list(range(2020, 2031)).index(st.session_state.cal_year))
                        
                        st.session_state.cal_month = mes_inverso[m_sel]
                        st.session_state.cal_year = y_sel
                        
                        t_month = st.session_state.cal_month
                        t_year = st.session_state.cal_year
                        t_month_name = meses_opciones[t_month]
                        
                        st.markdown(f"<div style='background:#0B1F33; color:white; padding:8px; border-radius:8px; text-align:center; font-weight:600; font-size:1em;'>{t_month_name} {t_year}</div>", unsafe_allow_html=True)
                        
                        import calendar
                        num_days = calendar.monthrange(t_year, t_month)[1]
                        
                        cal_html = f"""
                        <div class="full-cal-wrap" style="box-shadow:0 8px 24px rgba(0,0,0,0.06); border:1px solid #EAEEF2; margin-top: 15px;">
                            <div class="full-cal-header-row">
                                <div class="full-cal-dow">Lun</div><div class="full-cal-dow">Mar</div><div class="full-cal-dow">Mi</div><div class="full-cal-dow">Jue</div><div class="full-cal-dow">Vie</div><div class="full-cal-dow">Sáb</div><div class="full-cal-dow">Dom</div>
                            </div>
                            <div class="full-cal-grid" style="font-size:0.8em; min-height: 250px;">
                        """
                        
                        first_day_weekday = calendar.weekday(t_year, t_month, 1)
                        for _ in range(first_day_weekday):
                            cal_html += '<div class="full-cal-cell out-month"></div>'
                            
                        current_date = datetime.now().date()
                        for i in range(1, num_days + 1):
                            day_events = []
                            current_iter_date = datetime(t_year, t_month, i).date()
                            
                            # Consultas (Pasadas o Hoy) - Si ya pasó, es consulta
                            if current_iter_date <= current_date:
                                for _, c_row in df_consultas.iterrows():
                                    try:
                                        dt = datetime.strptime(str(c_row['Fecha'])[:10], '%Y-%m-%d')
                                        if dt.year == t_year and dt.month == t_month and dt.day == i:
                                            motivo = c_row['Sintomas'] if pd.notna(c_row['Sintomas']) else "General"
                                            if motivo == "Registro Automtico (Saneamiento)":
                                                motivo = "General"
                                            ev_str = f"🩺 Consulta: {motivo}"
                                            day_events.append((ev_str[:25] + ('...' if len(ev_str) > 25 else ''), 'consulta', True))
                                    except: pass
                                
                            # Turnos (Futuros) - Si es futuro, es turno
                            if current_iter_date > current_date:
                                for _, t_row in df_turnos.iterrows():
                                    try:
                                        dt = datetime.strptime(str(t_row['Fecha'])[:10], '%Y-%m-%d')
                                        if dt.year == t_year and dt.month == t_month and dt.day == i:
                                            ev_str = f"📅 Turno: {t_row['Motivo']}"
                                            day_events.append((ev_str[:25] + ('...' if len(ev_str) > 25 else ''), 'turno', t_row['Estado'] == 'Completado'))
                                    except: pass
                            
                                
                            # Estudios
                            if current_iter_date <= current_date:
                                for _, e_row in df_estudios.iterrows():
                                    try:
                                        dt = datetime.strptime(str(e_row['Fecha'])[:10], '%Y-%m-%d')
                                        if dt.year == t_year and dt.month == t_month and dt.day == i:
                                            ev_str = f"🔬 Estudio: {e_row['TipoEstudio']}"
                                            day_events.append((ev_str[:25] + ('...' if len(ev_str) > 25 else ''), 'estudio', e_row['Estado'] == 'Completado'))
                                    except: pass
                            
                            # Medicaciones
                            for idx, r in df_rec.iterrows():
                                if r['Estado'] == 'Pendiente' or r['Estado'] == 'Completado':
                                    try:
                                        dt = datetime.strptime(str(r['FechaHora'])[:10], '%Y-%m-%d')
                                        if dt.year == t_year and dt.month == t_month and dt.day == i:
                                            t = r['Tipo']
                                            if "Medicacin (" in t or "Medicación (" in t:
                                                t_short = t.replace("Medicacin (", "").replace("Medicación (", "").split(' - ')[0].replace(")", "").strip()
                                            else:
                                                t_short = t.strip()
                                            ev_str = f"💊 Med: {t_short}"
                                            is_comp = (r['Estado'] == 'Completado')
                                            day_events.append((ev_str[:25] + ('...' if len(ev_str) > 25 else ''), 'med', is_comp))
                                    except: pass
                            
                            # Filter Consultas if there is an Estudio on the same day
                            has_estudio = any(e[1] == 'estudio' for e in day_events)
                            if has_estudio:
                                day_events = [e for e in day_events if e[1] != 'consulta']

                            is_today = (now.year == t_year and now.month == t_month and now.day == i)
                            day_num_html = f"<div style='font-size:0.8em; font-weight:700; color:#374151; text-align:right; margin-bottom:6px;'>{i}</div>"
                            if is_today:
                                day_num_html = f"<div style='font-size:0.8em; font-weight:800; color:white; background:#22C7D6; border-radius:50%; width:22px; height:22px; display:flex; align-items:center; justify-content:center; float:right; margin-bottom:6px;'>{i}</div><div style='clear:both;'></div>"
                                        
                            if day_events:
                                bg_clr = "#F8FAFC" if not is_today else "#F0F9FF"
                                events_html = ""
                                for ev_name, ev_type, is_c in day_events:
                                    if ev_type == 'med':
                                        icn = ""
                                        ev_bg = "#F3E8FF"
                                        ev_border = "#A855F7"
                                        ev_text = "#6B21A8"
                                    elif ev_type == 'consulta':
                                        icn = ""
                                        ev_bg = "#E0F2FE"
                                        ev_border = "#3B82F6"
                                        ev_text = "#1E3A8A"
                                    elif ev_type == 'estudio':
                                        icn = ""
                                        ev_bg = "#FEF3C7"
                                        ev_border = "#F59E0B"
                                        ev_text = "#B45309"
                                    else: # turno
                                        icn = ""
                                        ev_bg = "#E0F7FA"
                                        ev_border = "#06B6D4"
                                        ev_text = "#164E63"
                                        
                                    events_html += f'<div style="display:flex; align-items:center; gap:4px; font-size:0.75em; color:{ev_text}; background:{ev_bg}; border-radius:4px; padding:2px 6px; margin-bottom:4px; border-left:3px solid {ev_border}; overflow:hidden; white-space:nowrap; text-overflow:ellipsis;" title="{ev_name}">{icn} <span>{ev_name}</span></div>'
                                    
                                cal_html += f'<div class="full-cal-cell" style="background:{bg_clr}; border-right:1px solid #E5E7EB; border-bottom:1px solid #E5E7EB; min-height:85px; display:flex; flex-direction:column; padding:6px;">{day_num_html}{events_html}</div>'
                            else:
                                bg_clr = "#FFFFFF" if not is_today else "#F0F9FF"
                                cal_html += f'<div class="full-cal-cell" style="background:{bg_clr}; border-right:1px solid #E5E7EB; border-bottom:1px solid #E5E7EB; min-height:85px; padding:6px;">{day_num_html}</div>'
                                    
                        # Fill trailing empty cells
                        total_cells = first_day_weekday + num_days
                        trailing_cells = (7 - (total_cells % 7)) % 7
                        for _ in range(trailing_cells):
                            cal_html += '<div class="full-cal-cell out-month"></div>'
                            
                        cal_html += '</div></div>'
                        st.markdown(cal_html, unsafe_allow_html=True)
                    
            elif seccion_pet == "Historial Clínico":
                st.markdown("<h2 style='font-weight:800; color:#0B1F33;'>Diario Íntimo de Salud</h2>", unsafe_allow_html=True)
                query_hist = """
                SELECT c.Fecha, v.NombreCompleto as Veterinario, c.Sintomas, c.Diagnostico, 
                       (SELECT Motivo FROM Turno WHERE IDMascota = c.IDMascota AND Fecha = c.Fecha LIMIT 1) as MotivoTurno,
                       (SELECT NombreMedicina || ' (' || Dosis || ', ' || Frecuencia || ' por ' || Duracion || ')' 
                        FROM Medicacion_Activa WHERE IDConsulta = c.IDConsulta LIMIT 1) as Receta,
                       (SELECT TipoEstudio FROM Estudio_Clinico e JOIN Consulta c2 ON e.IDConsulta = c2.IDConsulta WHERE (e.IDConsulta = c.IDConsulta) OR (c2.IDMascota = c.IDMascota AND e.FechaProgramada = c.Fecha) LIMIT 1) as Estudio,
                       (SELECT Estado FROM Estudio_Clinico e JOIN Consulta c2 ON e.IDConsulta = c2.IDConsulta WHERE (e.IDConsulta = c.IDConsulta) OR (c2.IDMascota = c.IDMascota AND e.FechaProgramada = c.Fecha) LIMIT 1) as Estudio_Estado,
                       (SELECT Resultado FROM Estudio_Clinico e JOIN Consulta c2 ON e.IDConsulta = c2.IDConsulta WHERE (e.IDConsulta = c.IDConsulta) OR (c2.IDMascota = c.IDMascota AND e.FechaProgramada = c.Fecha) LIMIT 1) as Estudio_Resultado
                FROM Consulta c 
                LEFT JOIN Veterinario v ON c.IDVeterinario = v.IDVeterinario 
                WHERE c.IDMascota = %s
                ORDER BY c.Fecha DESC
                """
                df_c = pd.read_sql_query(query_hist, conexion, params=(pet_id,))
                
                query_est_hist = '''
                SELECT e.FechaProgramada as Fecha, 
                       v.NombreCompleto as Veterinario, 
                       '📅 Estudio Clínico Realizado' as Sintomas, 
                       e.TipoEstudio as Diagnostico, 
                       NULL as MotivoTurno, 
                       NULL as Receta, 
                       e.TipoEstudio as Estudio,
                       (SELECT Peso_KG FROM Seguimiento_Peso WHERE IDMascota = c.IDMascota AND Fecha = e.FechaProgramada LIMIT 1) as Peso
                FROM Estudio_Clinico e
                JOIN Consulta c ON e.IDConsulta = c.IDConsulta
                LEFT JOIN Veterinario v ON c.IDVeterinario = v.IDVeterinario
                WHERE c.IDMascota = %s AND e.Resultado IS NOT NULL AND TRIM(e.Resultado) != ''
                '''
                df_e_hist = pd.read_sql_query(query_est_hist, conexion, params=(pet_id,))
                
                query_peso_hist = '''
                SELECT p.Fecha,
                       NULL as Veterinario,
                       'Control de Peso' as Sintomas,
                       'Chequeo General' as Diagnostico,
                       NULL as MotivoTurno,
                       NULL as Receta,
                       NULL as Estudio,
                       p.Peso_KG as Peso
                FROM Seguimiento_Peso p
                WHERE p.IDMascota = %s
                  AND p.Fecha NOT IN (SELECT Fecha FROM Consulta WHERE IDMascota = p.IDMascota)
                  AND p.Fecha NOT IN (SELECT e.FechaProgramada FROM Estudio_Clinico e JOIN Consulta c ON e.IDConsulta = c.IDConsulta WHERE c.IDMascota = p.IDMascota)
                '''
                df_peso_hist = pd.read_sql_query(query_peso_hist, conexion, params=(pet_id,))
                
                df_c = pd.concat([df_c, df_e_hist, df_peso_hist], ignore_index=True)
                
                # Saneamiento logic: Drop dummy consults if an Estudio is on the same day, else format nicely
                estudio_dates = df_c[df_c['Sintomas'] == '📅 Cita para Estudio Clínico']['Fecha'].tolist()
                is_saneamiento = df_c['Sintomas'].str.contains('Saneamiento', na=False)
                to_drop = is_saneamiento & df_c['Fecha'].isin(estudio_dates)
                df_c = df_c[~to_drop]
                
                # Format the remaining Saneamiento rows nicely
                df_c.loc[is_saneamiento & ~to_drop, 'Sintomas'] = 'Control de Peso'
                df_c.loc[is_saneamiento & ~to_drop, 'Diagnostico'] = 'Chequeo General'
                
                df_c['Fecha'] = pd.to_datetime(df_c['Fecha'])
                df_c = df_c.sort_values(by='Fecha', ascending=False).reset_index(drop=True)
                df_c['Fecha'] = df_c['Fecha'].dt.strftime('%Y-%m-%d')
                
                df_m = pd.read_sql_query("""
                SELECT m.NombreMedicina as Medicamento, m.Dosis, m.Frecuencia, m.Duracion 
                FROM Medicacion_Activa m 
                JOIN Consulta c ON m.IDConsulta = c.IDConsulta
                WHERE m.IDMascota = %s AND (m.Duracion ILIKE '%%permanente%%' OR m.Duracion ILIKE '%%continua%%' OR c.Fecha + (COALESCE(NULLIF(regexp_replace(m.Duracion, '\\D', '', 'g'), ''), '0')::INTEGER || ' days')::interval >= CURRENT_DATE)
            """, conexion, params=(pet_id,))
                df_v = pd.read_sql_query("SELECT v.Fecha, v.NombreVacuna, vet.NombreCompleto as Veterinario FROM Vacunacion v JOIN Veterinario vet ON v.IDVeterinario = vet.IDVeterinario WHERE v.IDMascota = %s ORDER BY v.Fecha DESC", conexion, params=(pet_id,))
                
                with st.expander("💊 Medicación Activa Actual", expanded=True):
                    if df_m.empty:
                        st.info("No hay medicación activa en este momento.")
                    else:
                        for idx, r in df_m.iterrows():
                            st.markdown(f"""
                            <div class="section-card" style="border-left: 4px solid #6C4CF1; display:flex; justify-content:space-between; align-items:center; margin-bottom: 8px;">
                                <div>
                                    <div class="section-title" style="color:#0B1F33;">{r['Medicamento']}</div>
                                    <div style="color:#6B7280; font-size:0.85em;">Dosis: {r['Dosis']} | Frecuencia: {r['Frecuencia']}</div>
                                </div>
                                <div style="color:#6C4CF1; font-weight:700; font-size:0.9em; background:#EDE9FE; padding:4px 12px; border-radius:12px;">{r['Duracion']}</div>
                            </div>""", unsafe_allow_html=True)
                            
                with st.expander("🩺 Historial de Consultas", expanded=False):
                    # Filter out future mock dates
                    df_c['Fecha_dt'] = pd.to_datetime(df_c['Fecha'], format='mixed', errors='coerce')
                    df_c = df_c[df_c['Fecha_dt'] <= pd.to_datetime('today')].copy()
                    
                    if df_c.empty: st.info("No hay consultas registradas para esta mascota.")
                    else:
                        timeline_html = '<div class="timeline-wrap">\n'
                        for idx, r in df_c.iterrows():
                            motivo_str = f"Motivo: {r['MotivoTurno']} | " if pd.notna(r['MotivoTurno']) else ""
                            receta_str = f'<div style="margin-top:8px; color:#10B981; font-weight:700; font-size:0.95em;">💊 Recetado: {r["Receta"]}</div>' if pd.notna(r["Receta"]) else '<div style="margin-top:8px; color:#64748B; font-weight:500; font-size:0.9em;">Sin medicación recetada.</div>'
                            
                            est_val = r.get('Estudio') if 'Estudio' in r else r.get('estudio')
                            est_estado = r.get('Estudio_Estado')
                            est_res = r.get('Estudio_Resultado')
                            diag_final = r["Diagnostico"]
                            
                            if est_val and str(est_val) != 'nan' and str(est_val) != 'None':
                                if est_estado == 'Completado' and est_res:
                                    if "Pendiente de resultados del estudio" in str(diag_final):
                                        diag_final = str(diag_final).replace("Pendiente de resultados del estudio.", f"Resultados del estudio recibidos.")
                                        diag_final = str(diag_final).replace("Pendiente de resultados del estudio", f"Resultados del estudio recibidos.")
                                    estudio_str = f'<div style="margin-top:8px; color:#3B82F6; font-weight:600; font-size:0.9em;">🔬 Estudio Realizado: {est_val}<br>📝 Resultado: {est_res}</div>'
                                else:
                                    estudio_str = f'<div style="margin-top:8px; color:#3B82F6; font-weight:600; font-size:0.9em;">🔬 Estudio Solicitado: {est_val}</div>'
                            else:
                                estudio_str = ''
                                
                            timeline_html += f'<div class="timeline-item"><div class="timeline-dot"></div><div class="timeline-date">{r["Fecha"]} - {motivo_str}Atendido por Dr/a. {r["Veterinario"]}</div><div class="section-title" style="margin:4px 0;">🩺 Diagnóstico: {diag_final}</div><div class="timeline-desc">Síntomas: {r["Sintomas"]}</div>{receta_str}{estudio_str}</div>\n'
                        timeline_html += '</div>\n'
                        st.markdown(timeline_html, unsafe_allow_html=True)
                with st.expander("💉 Libreta de Vacunación", expanded=False):
                    if df_v.empty: st.info("No hay registros de vacunación.")
                    else:
                        for idx, r in df_v.iterrows():
                            st.markdown(f"""
                            <div class="section-card" style="border-left: 4px solid #10B981; display:flex; justify-content:space-between; align-items:center; margin-bottom: 8px;">
                                <div>
                                    <div class="section-title" style="color:#0B1F33; font-size: 1.05em;">{r['NombreVacuna']}</div>
                                    <div style="color:#6B7280; font-size:0.85em;">Aplicada por: Dr/a. {r['Veterinario']}</div>
                                </div>
                                <div style="color:#10B981; font-weight:700; font-size:0.95em; background:#F0FDF4; border: 1px solid #10B981; padding:6px 14px; border-radius:12px;">📅 {r['Fecha']}</div>
                            </div>""", unsafe_allow_html=True)
                            
            elif seccion_pet == "Estudios":
                st.markdown("<h2 style='font-weight:800; color:#0B1F33;'>Estudios y Laboratorio</h2>", unsafe_allow_html=True)
                df_e = pd.read_sql_query("SELECT e.TipoEstudio, e.FechaProgramada as Fecha, e.Resultado, e.Estado, e.ImagenEstudio FROM Estudio_Clinico e JOIN Consulta c ON e.IDConsulta = c.IDConsulta WHERE c.IDMascota = %s AND e.Estado = 'Completado' AND e.Resultado IS NOT NULL AND TRIM(e.Resultado) != '' ORDER BY e.FechaProgramada DESC", conexion, params=(pet_id,))
                if df_e.empty: st.info("No hay estudios clínicos completados.")
                else: 
                    for idx, r in df_e.iterrows():
                        fecha_str = r['Fecha'] if pd.notna(r['Fecha']) and str(r['Fecha']).lower() not in ['nan', 'none'] else "Fecha no especificada"
                        with st.expander(f"🟠 {r['TipoEstudio']} - {fecha_str}"):
                            st.markdown(f'''
                            <div style="background:#FFFBEB; padding:16px; border-radius:12px; border-left:4px solid #F59E0B; margin-bottom:12px; border-top:1px solid #FEF3C7; border-right:1px solid #FEF3C7; border-bottom:1px solid #FEF3C7;">
                                <strong style="color:#B45309; display:block; margin-bottom:8px; font-size:1.05em;">📝 Resultado e Informe Clínico</strong>
                                <div style="color:#4B5563; line-height:1.6; font-style:italic;">{r['Resultado']}</div>
                            </div>
                            ''', unsafe_allow_html=True)
                            if pd.notna(r['ImagenEstudio']) and r['ImagenEstudio']:
                                st.markdown("<strong style='color:#0B1F33; margin-top:16px; margin-bottom:12px; display:block; font-size:1.05em;'>📸 Imagen Adjunta:</strong>", unsafe_allow_html=True)
                                import base64
                                img_bytes = base64.b64decode(r['ImagenEstudio'])
                                
                                st.image(img_bytes, width=140)
                                
                                c1, c2, c3, _ = st.columns([1.2, 1.2, 1.2, 6])
                                if c1.button("🔍 Abrir", key=f"btn_open_cli_{idx}", use_container_width=True):
                                    show_image_modal(img_bytes)
                                c2.download_button("💾 Descargar", data=img_bytes, file_name=f"estudio_{r['TipoEstudio']}.png", mime="image/png", use_container_width=True, key=f"dl_cli_{idx}")
                                b64_str = base64.b64encode(img_bytes).decode()
                                html_print = f"""
                                <script>
                                function printImg_{idx}() {{
                                    var win = window.open('');
                                    win.document.write('<html><head><title>Imprimir Estudio</title></head><body style="margin:0;display:flex;justify-content:center;align-items:center;"><img src="data:image/png;base64,{b64_str}" style="max-width:100%; max-height:100vh;" onload="window.print(); window.close();" /></body></html>');
                                    win.document.close();
                                }}
                                </script>
                                <button onclick="printImg_{idx}()" style="width: 100%; padding: 0.35rem 0.75rem; background-color: white; color: #31333F; border: 1px solid rgba(49, 51, 63, 0.2); border-radius: 0.5rem; cursor: pointer; font-size: 14px; font-family: sans-serif; transition: border-color 0.2s, color 0.2s;">
                                    🖨️ Imprimir
                                </button>
                                <style>button:hover {{ border-color: #F59E0B; color: #F59E0B; }}</style>
                                """
                                with c3:
                                    st.components.v1.html(html_print, height=45)
            elif seccion_pet == "Evolución Física":
                st.markdown("<h2 style='font-weight:800; color:#0B1F33;'>Evolución Física (Peso)</h2>", unsafe_allow_html=True)
                df_p = pd.read_sql_query("SELECT Fecha, Peso_KG as \"Peso (kg)\", Notas_Dieta as Notas FROM Seguimiento_Peso WHERE IDMascota = %s ORDER BY Fecha ASC", conexion, params=(pet_id,))
                if df_p.empty: st.info("No hay registros de peso históricos.")
                else:
                    peso_actual = df_p.iloc[-1]['Peso (kg)']; fecha_actual = df_p.iloc[-1]['Fecha']
                    variacion = 0.0
                    if len(df_p) > 1: variacion = round(peso_actual - df_p.iloc[-2]['Peso (kg)'], 2)
                    
                    c1, c2, c3 = st.columns(3)
                    c1.markdown(f'<div class="metric-card" style="text-align:center;"><div class="metric-label">Peso Actual</div><div class="metric-num">{peso_actual} kg</div><span class="metric-change {"change-up" if variacion>0 else ("change-down" if variacion<0 else "change-neu")}">{variacion} kg</span></div>', unsafe_allow_html=True)
                    c2.markdown(f'<div class="metric-card" style="text-align:center;"><div class="metric-label">Último Pesaje</div><div class="metric-num" style="font-size:1.6em !important;">{fecha_actual}</div></div>', unsafe_allow_html=True)
                    c3.markdown(f'<div class="metric-card" style="text-align:center;"><div class="metric-label">Registros Históricos</div><div class="metric-num">{len(df_p)}</div></div>', unsafe_allow_html=True)
                    
                    st.markdown("<br>", unsafe_allow_html=True)
                    df_chart = df_p.copy()
                    df_chart['FechaFormateada'] = pd.to_datetime(df_chart['Fecha']).dt.strftime('%d/%m/%Y')
                    
                    chart = alt.Chart(df_chart).mark_line(
                        point=alt.OverlayMarkDef(color='#22C7D6', size=120, filled=True, opacity=1),
                        color='#22C7D6',
                        strokeWidth=4
                    ).encode(
                        x=alt.X('FechaFormateada:N', sort=None, title='Fecha de Medición', axis=alt.Axis(labelAngle=0, grid=True, gridColor="#D1D5DB", gridDash=[4,4], labelColor="#0B1F33", titleColor="#0B1F33")),
                        y=alt.Y('Peso (kg):Q', title='Kilogramos (kg)', scale=alt.Scale(zero=False), axis=alt.Axis(grid=True, gridColor="#D1D5DB", labelColor="#0B1F33", titleColor="#0B1F33")),
                        tooltip=[alt.Tooltip('FechaFormateada:N', title='Fecha'), alt.Tooltip('Peso (kg):Q', title='Peso'), 'Notas']
                    ).properties(height=350).configure(background='#F8FAFC').configure_axis(domainColor='#0B1F33', tickColor='#0B1F33')
                    st.altair_chart(chart, use_container_width=True, theme=None)
                    
            elif seccion_pet == "Turnos":
                st.markdown("<h2 style='font-weight:800; color:#0B1F33;'>Gestión de Turnos</h2>", unsafe_allow_html=True)
                df_t = pd.read_sql_query("SELECT t.Fecha, t.Hora, v.NombreCompleto as Veterinario, t.Motivo, t.Estado FROM Turno t LEFT JOIN Veterinario v ON t.IDVeterinario = v.IDVeterinario WHERE t.IDMascota = %s AND t.Fecha >= CURRENT_DATE ORDER BY t.Fecha ASC", conexion, params=(pet_id,))
                
                st.markdown("### Solicitar Nuevo Turno")
                with st.form("nuevo_turno_form"):
                    col1, col2 = st.columns(2)
                    with col1:
                        f_turno = st.date_input("Fecha Deseada")
                        horarios_vet = ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30", "12:00", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30", "17:00", "17:30", "18:00"]
                        h_turno_str = st.selectbox("Hora Deseada", horarios_vet)
                    with col2:
                        motivo = st.selectbox("Motivo del Turno", ["Consulta General", "Vacunación", "Control Médico", "Urgencia", "Estudios Clínicos"])
                        contacto = st.text_input("Teléfono de Contacto", value=st.session_state.cliente_telefono)
                    
                    sub_turno = st.form_submit_button("Confirmar Solicitud", use_container_width=True)
                    if sub_turno:
                        # Asignación automática de veterinario según el motivo
                        if motivo == "Vacunación": vet_id_db = 2
                        elif motivo == "Urgencia": vet_id_db = 3
                        elif motivo == "Estudios Clínicos": vet_id_db = 4
                        else: vet_id_db = 1 # Consulta General / Control Médico (Aridatha Anelay)
                        
                        cursor = conexion.cursor()
                        cursor.execute("SELECT MAX(IDTurno) FROM Turno")
                        max_t = cursor.fetchone()[0]
                        next_t = 1 if max_t is None else max_t + 1
                        cursor.execute("INSERT INTO Turno (IDTurno, IDMascota, IDVeterinario, Fecha, Hora, Motivo, Estado) VALUES (%s, %s, %s, %s, %s, %s, 'Pendiente')", (next_t, pet_id, vet_id_db, str(f_turno), h_turno_str, motivo))
                        conexion.commit()
                        st.success("✅ ¡Turno solicitado con éxito! Se ha derivado al especialista correspondiente."); st.rerun()
                        
                st.markdown("<hr style='border-top:1px solid #EAEEF2; margin: 32px 0;'>", unsafe_allow_html=True)
                st.markdown("### Mis Próximos Turnos")
                if df_t.empty: st.info("No hay turnos registrados para esta mascota.")
                else: 
                    for idx, r in df_t.iterrows():
                        est = r['Estado']
                        vet_str = "A confirmar" if est == "Pendiente" else r['Veterinario']
                        cls_bg = "#FEE2E2" if est == "Cancelado" else ("#D1FAE5" if est == "Atendido" else "#FFF7ED")
                        cls_tx = "#DC2626" if est == "Cancelado" else ("#059669" if est == "Atendido" else "#D97706")
                        st.markdown(f"""
                        <div class="section-card" style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
                            <div>
                                <div class="section-title">📅 {r['Fecha']} a las {r['Hora']} hs</div>
                                <div style="color:#6B7280; font-size:0.85em;">Motivo: {r['Motivo']} | 🩺 {vet_str}</div>
                            </div>
                            <div style="background:{cls_bg}; color:{cls_tx}; padding:4px 12px; border-radius:12px; font-weight:700; font-size:0.8em;">{est}</div>
                        </div>""", unsafe_allow_html=True)
            
            elif seccion_pet == "Asistente Virtual 💬":
                st.markdown("<h2 style='font-weight:800; color:#0B1F33;'>Asistente Virtual Inteligente</h2>", unsafe_allow_html=True)
                st.markdown("<p style='color: #6B7280; font-size: 0.9em; margin-bottom: 15px;'>Pregúntale al asistente sobre las vacunas, turnos, peso o medicación de tu mascota. Toda la conversación quedará registrada en MongoDB.</p>", unsafe_allow_html=True)
                
                # Inicializar el ChatbotManager
                from asistente import ChatbotManager
                chatbot = ChatbotManager(mongo_uri=st.secrets.get("MONGO_URI", ""), sqlite_db_path=st.secrets["DATABASE_URL"], api_key=st.secrets.get("GEMINI_API_KEY"))
                
                # Cargar el historial desde MongoDB (o inicializarlo en sesión si MongoDB no está activo)
                if 'chat_messages' not in st.session_state or st.session_state.get('chat_pet_id') != pet_id:
                    st.session_state.chat_pet_id = pet_id
                    historial_db = chatbot.obtener_historial(st.session_state.cliente_id, pet_id)
                    if historial_db:
                        st.session_state.chat_messages = [{"role": msg["remitente"], "content": msg["contenido"]} for msg in historial_db]
                    else:
                        st.session_state.chat_messages = [
                            {"role": "assistant", "content": f"¡Hola! Soy tu asistente de BioPet Manager. ¿En qué puedo ayudarte hoy respecto a la salud de {pet['Nombre']}?"}
                        ]
                
                # Renderizar los mensajes del chat
                for message in st.session_state.chat_messages:
                    with st.chat_message(message["role"]):
                        st.markdown(message["content"])
                
                # Entrada de texto del chat
                if prompt := st.chat_input("Escribe tu consulta aquí..."):
                    # 1. Mostrar mensaje del usuario
                    with st.chat_message("user"):
                        st.markdown(prompt)
                    st.session_state.chat_messages.append({"role": "user", "content": prompt})
                    chatbot.guardar_mensaje(st.session_state.cliente_id, pet_id, "user", prompt)
                    
                    # 2. Generar respuesta inteligente basada en contexto
                    respuesta = chatbot.generar_respuesta(prompt, pet_id)
                    
                    # 3. Mostrar respuesta del asistente
                    with st.chat_message("assistant"):
                        st.markdown(respuesta)
                    st.session_state.chat_messages.append({"role": "assistant", "content": respuesta})
                    chatbot.guardar_mensaje(st.session_state.cliente_id, pet_id, "assistant", respuesta)
            
            conexion.close()
            st.markdown("</div>", unsafe_allow_html=True)

# ----------------- DASHBOARD PRINCIPAL CLIENTE -----------------
    else:
        # Ocultar sidebar SOLO en el dashboard y agregar margen superior
        st.markdown('''
        <style>
            [data-testid="stSidebar"] { display: none !important; min-width: 0 !important; max-width: 0 !important; padding: 0 !important; border: none !important; }
            [data-testid="collapsedControl"] { display: none !important; }
[data-testid="stSidebarCollapseButton"] { display: none !important; }
button[title="Collapse sidebar"] { display: none !important; }
button[kind="header"] { display: none !important; }
            .block-container { padding: 3rem 4rem 2rem 4rem !important; } /* mini espacio blanco superior */
        </style>
        ''', unsafe_allow_html=True)
        
        # Botón Cerrar Sesión arriba a la derecha
        col1, col2 = st.columns([1, 0.15])
        with col2:
            if st.button("🚪 Cerrar Sesión", key="logout_btn_cliente", use_container_width=True):
                st.session_state.rol = None
                st.session_state.cliente_logueado = False
                st.rerun()
                
        st.markdown("<div class='main-content'>", unsafe_allow_html=True)
        st.markdown(f'''
            <div style="background: linear-gradient(135deg, #DFF0ED 0%, #B8E0D2 100%); border-radius: 24px; padding: 32px 40px; margin-bottom: 24px; box-shadow: 0 4px 20px rgba(0,0,0,0.05); position: relative; overflow: hidden;">
                <h1 style="color: #1B4F4A; margin: 0; font-size: 2.2em; font-weight: 800;">Bienvenido, {st.session_state.cliente_nombre.split()[0]} 👋</h1>
                <p style="color: #4A7A73; margin: 8px 0 0 0; font-size: 1.1em; font-weight: 500;">{fecha_str}</p>
            </div>
            ''', unsafe_allow_html=True)
        conexion = get_db()

        # Centro de Notificaciones
        col_title, col_btn_mail = st.columns([3, 1.5])
        with col_title:
            st.markdown("<div style='margin-bottom:24px; border-bottom:2px solid #E2E8F0; padding-bottom:12px;'><span style='color:#0F172A; font-size:1.4em; font-weight:800;'>🔔 Centro de Notificaciones</span></div>", unsafe_allow_html=True)
            
        query_recordatorios = "SELECT m.Nombre AS Mascota, r.Tipo, r.FechaHora FROM Recordatorio r JOIN Mascota m ON r.IDMascota = m.IDMascota WHERE m.IDCliente = %s AND r.Estado = 'Pendiente' AND r.FechaHora >= CURRENT_DATE ORDER BY r.FechaHora ASC"
        notif_df = pd.read_sql_query(query_recordatorios, conexion, params=(st.session_state.cliente_id,))
        
        with col_btn_mail:
            if not notif_df.empty:
                if st.button("📩 Enviarme recordatorios", use_container_width=True):
                    cursor = conexion.cursor()
                    cursor.execute("SELECT Correo FROM Cliente WHERE IDCliente = %s", (st.session_state.cliente_id,))
                    row_correo = cursor.fetchone()
                    if row_correo and row_correo[0]:
                        correo_cliente = row_correo[0]
                        from notificaciones import enviar_alerta_email
                        msg_html = "<h2>Tus Recordatorios Pendientes - BioPet Manager</h2><ul style='font-size: 16px;'>"
                        
                        # Agrupar recordatorios similares para no hacer spam (ej: pastillas por 7 días)
                        notif_df['Tipo_limpio'] = notif_df['Tipo'].apply(lambda x: x.split(' - ')[0] + ')' if ' - ' in x else x)
                        grouped = notif_df.groupby(['Mascota', 'Tipo_limpio']).agg({'FechaHora': 'min', 'Tipo_limpio': 'size'}).rename(columns={'Tipo_limpio': 'Dias'}).reset_index()
                        
                        for _, row in grouped.iterrows():
                            dur_str = f" (por {row['Dias']} días)" if row['Dias'] > 1 else ""
                            msg_html += f"<li><b>{row['Mascota']}</b>: {row['Tipo_limpio']}{dur_str} a partir del {row['FechaHora']}</li>"
                        msg_html += "</ul><p>¡Gracias por confiar en BioPet Manager!</p>"
                        
                        with st.spinner("Enviando correo..."):
                            if enviar_alerta_email(correo_cliente, "Tus Recordatorios de BioPet Manager", msg_html):
                                st.success(f"Enviado a {correo_cliente}")
                            else:
                                st.error("Fallo al enviar correo.")
                    else:
                        st.warning("No tienes un correo registrado en tu perfil.")

        if notif_df.empty:
            st.markdown("""
        <div style="text-align: center; padding: 32px 20px; color: #9CA3AF; background: #FFFFFF; border: 1px dashed #CBD5E1; border-radius: 16px;">
        <div style="font-size: 2.8em; margin-bottom: 8px;">🎉</div>
        <h3 style="color: #475569; margin: 0 0 4px 0; font-weight: 700; font-size: 1.15em;">¡Todo al día!</h3>
<p style="margin: 0; font-size: 0.9em; color: #64748B;">No tenés notificaciones ni recordatorios pendientes por ahora.</p>
</div>
        """, unsafe_allow_html=True)
        else:
            notif_df['Tipo'] = notif_df['Tipo'].apply(lambda x: x.split(' - ')[0] + ')' if ' - ' in x else x)
            grouped = notif_df.groupby(['Mascota', 'Tipo']).agg({'FechaHora': 'min', 'Tipo': 'size'}).rename(columns={'Tipo': 'Dias'}).reset_index()
            grouped = grouped.sort_values('FechaHora').head(4)
            n_cols = st.columns(2)
            for i, row in grouped.iterrows():
                tipo_str = row['Tipo'].replace('Medicación (', 'Medicación: ').replace(')', '').strip()
                is_med = "Medica" in tipo_str
                c_class = "notif-violet" if is_med else "notif-teal"
                icon = "💊" if is_med else "📅"
                dur_str = f" • Duración: {row['Dias']} días" if row['Dias'] > 1 else ""
                with n_cols[i % 2]:
                    st.markdown(f"""
<div class="notif-item" style="background:#FFFFFF; border:1px solid #E2E8F0; padding:16px; box-shadow:0 2px 8px rgba(0,0,0,0.04);">
    <div class="notif-dot-c {c_class}" style="font-size:1.2em;">{icon}</div>
    <div class="notif-text">
        <div class="notif-title" style="color:#0F172A; font-weight:700; font-size:1.05em; margin-bottom:4px;">{tipo_str} ({row['Mascota']})</div>
        <div class="notif-time" style="color:#64748B; font-size:0.9em; font-weight:500;">Inicia: {str(row['FechaHora'])[:10]}{dur_str}</div>
    </div>
</div>""", unsafe_allow_html=True)

        col_t2, col_btn = st.columns([4, 1])
        with col_t2: st.markdown("<div class='section-header' style='margin-top:20px;'><span class='section-title' style='font-size:1.3em !important;'>🐾 Mis Mascotas</span></div>", unsafe_allow_html=True)
        with col_btn:
            if st.button("➕ Añadir Mascota", use_container_width=True): st.session_state.adding_pet = not st.session_state.adding_pet; st.rerun()

        if st.session_state.adding_pet:
            st.markdown('<div class="section-card" style="border:1px solid #22C7D6;">', unsafe_allow_html=True)
            st.markdown("<h4 style='margin-top:0; color:#0B1F33;'>Registrar Nueva Mascota</h4>", unsafe_allow_html=True)
            with st.form("new_pet_form"):
                nombre_m = st.text_input("Nombre de la Mascota *")
                tipos_df = pd.read_sql_query("SELECT MIN(IDTipoMascota) as IDTipoMascota, Descripcion FROM TipoMascota GROUP BY Descripcion", conexion)
                sexos_df = pd.read_sql_query("SELECT MIN(IDSexo) as IDSexo, Descripcion FROM Sexo GROUP BY Descripcion", conexion)
                
                col1, col2 = st.columns(2)
                with col1:
                    tipo_sel = st.selectbox("Especie/Tipo:", tipos_df["Descripcion"].tolist())
                with col2:
                    sexo_sel = st.selectbox("Sexo:", sexos_df["Descripcion"].tolist())
                
                col3, col4 = st.columns(2)
                with col3:
                    raza_m = st.text_input("Raza", placeholder="Ej: Caniche, Siamés, Mestizo")
                with col4:
                    edad_m = st.number_input("Edad aproximada (Años)", min_value=0, max_value=40, value=0, step=1)
                
                desc_m = st.text_area("Descripción / Notas")
                
                if st.form_submit_button("Guardar Mascota", use_container_width=True):
                    if not nombre_m: st.error("El nombre es obligatorio.")
                    else:
                        nac_m = (datetime.now() - timedelta(days=edad_m*365)).date()
                        cursor = conexion.cursor()
                        cursor.execute("SELECT MAX(IDMascota) FROM Mascota")
                        max_id = cursor.fetchone()[0]; next_id = 1 if max_id is None else max_id + 1
                        tipo_id = int(tipos_df[tipos_df["Descripcion"] == tipo_sel].iloc[0]["IDTipoMascota"])
                        sexo_id = int(sexos_df[sexos_df["Descripcion"] == sexo_sel].iloc[0]["IDSexo"])
                        cursor.execute("INSERT INTO Mascota (IDMascota, IDCliente, IDTipoMascota, IDSexo, Nombre, FechaNacimiento, Raza, Descripcion) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", (next_id, st.session_state.cliente_id, tipo_id, sexo_id, nombre_m, str(nac_m), raza_m, desc_m))
                        conexion.commit(); st.success("✅ Mascota guardada con éxito!"); st.session_state.adding_pet = False; st.rerun()
            st.markdown('</div>', unsafe_allow_html=True)

        query_mascotas = f"SELECT IDMascota, Nombre, Raza, FechaNacimiento FROM Mascota WHERE IDCliente = {st.session_state.cliente_id}"
        mis_mascotas = pd.read_sql_query(query_mascotas, conexion)
        conexion.close()
        
        if mis_mascotas.empty: st.info("No tenés mascotas registradas. Haz clic en 'Añadir Mascota' para registrar una.")
        else:
            cols_mascotas = st.columns(4)
            for indice, fila in mis_mascotas.iterrows():
                with cols_mascotas[indice % 4]:
                    raza_str = str(fila['Raza']).lower()
                    especie_str = str(fila['Especie']).lower() if 'Especie' in fila else str(fila['Tipo']).lower() if 'Tipo' in fila else 'perro'
                    if 'gato' in especie_str or 'feli' in especie_str: img_url = "https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?auto=format&fit=crop&w=200&q=80"
                    else: img_url = "https://images.unsplash.com/photo-1552053831-71594a27632d?auto=format&fit=crop&w=200&q=80"
                    
                    with st.container(border=True):
                        st.markdown(f"""
                        <div style="display:flex; flex-direction:column; align-items:center; gap:12px; margin-bottom:12px;">
                            <div style="width:110px; height:110px; border-radius:50%; background-image:url('{img_url}'); background-size:cover; background-position:center; border:3px solid #E0F7FA; box-shadow:0 4px 10px rgba(0,0,0,0.05);"></div>
                            <div style="text-align:center;">
                                <div style="font-size:1.1em; font-weight:800; color:#0B1F33;">{fila['Nombre']}</div>
                                <div style="font-size:0.8em; color:#6B7280; margin-top:2px;">{fila['Raza']}</div>
                            </div>
                        </div>""", unsafe_allow_html=True)
                        if st.button("Ver Ficha Clínica 🐾", key=f"btn_ficha_{fila['IDMascota']}", use_container_width=True):
                            st.session_state.selected_pet_id = int(fila['IDMascota'])
                            st.session_state.pop('chat_messages', None)
                            st.session_state.pop('chat_pet_id', None)
                            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
