import smtplib
from email.message import EmailMessage
import streamlit as st
import logging

def enviar_alerta_email(correo_destino: str, asunto: str, mensaje_html: str) -> bool:
    """
    Envía un correo electrónico utilizando el servidor SMTP de Gmail.
    
    Args:
        correo_destino (str): La dirección de email del cliente.
        asunto (str): El asunto del correo.
        mensaje_html (str): El contenido del mensaje (soporta formato HTML).
        
    Returns:
        bool: True si se envió correctamente, False en caso de error.
    """
    try:
        # Credenciales leídas de .streamlit/secrets.toml (no se suben al repositorio)
        email_sender = st.secrets["EMAIL_SENDER"]
        email_password = st.secrets["EMAIL_PASSWORD"]

        msg = EmailMessage()
        msg['Subject'] = asunto
        msg['From'] = email_sender
        msg['To'] = correo_destino
        msg.set_content("Tu cliente de correo no soporta HTML.")
        msg.add_alternative(mensaje_html, subtype='html')

        # Conexión segura con el servidor SMTP de Gmail
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
            smtp.login(email_sender, email_password)
            smtp.send_message(msg)

        logging.info(f"Correo electrónico enviado exitosamente a {correo_destino}")
        return True
        
    except Exception as e:
        logging.error(f"Error enviando correo: {str(e)}")
        # Muestra el error en Streamlit para facilitar el diagnóstico temporalmente
        st.error(f"Fallo al enviar correo: {str(e)}")
        return False
