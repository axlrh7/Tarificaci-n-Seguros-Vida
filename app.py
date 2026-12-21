# ============================================================
# PROYECTO ACTUARIAL - COTIZADOR DE SEGUROS DE VIDA (MVP)
# ============================================================

import streamlit as st
import pandas as pd
from datetime import date
from io import BytesIO

# ============================================================
# 1. CONFIGURACION DE LA PAGINA
# ============================================================

st.set_page_config(
    page_title="Cotizador Actuarial - Vida",
    page_icon="📊",
    layout="wide"
)

# Estilo personalizado sutil para mejorar la jerarquía visual en ambos modos (Claro/Oscuro)
st.markdown("""
    <style>
        .block-container {
            padding-top: 2rem;
            padding-bottom: 2rem;
        }
        div.stMetric {
            background-color: rgba(128, 128, 128, 0.05);
            border: 1px solid rgba(128, 128, 128, 0.2);
            padding: 15px;
            border-radius: 10px;
        }
    </style>
""", unsafe_allow_html=True)

st.title("📊 Cotizador Actuarial de Seguros de Vida")
st.caption("MVP Desarrollado para el Máster Actuarial | Gestión de Pólizas y Primas Técnicas")

st.divider()

# ============================================================
# 2. FUNCIONES ACTUARIALES AUXILIARES
# ============================================================

def cumpleanos_en_anio(fecha_nacimiento, anio):
    try:
        return fecha_nacimiento.replace(year=anio)
    except ValueError:
        return date(anio, 2, 28)

def calcular_edad_actuarial(fecha_nacimiento, fecha_efecto):
    edad = fecha_efecto.year - fecha_nacimiento.year
    ultimo_cumpleanos = cumpleanos_en_anio(fecha_nacimiento, fecha_efecto.year)

    if ultimo_cumpleanos > fecha_efecto:
        edad -= 1

    siguiente_cumpleanos = cumpleanos_en_anio(fecha_nacimiento, fecha_efecto.year + 1)
    dias_desde = (fecha_efecto - ultimo_cumpleanos).days
    dias_hasta = (siguiente_cumpleanos - fecha_efecto).days

    if dias_hasta < dias_desde:
        edad += 1

    return edad

def calcular_prima_mvp(edad_actuarial, capital_asegurado, duracion):
    """
    Función simplificada para la exposición en vivo (Tarifa técnica base).
    """
    tasa_mortalidad_aprox = 0.002 + (max(0, edad_actuarial - 20) * 0.0008)
    prima_anual = capital_asegurado * tasa_mortalidad_aprox
    return round(prima_anual, 2)

# ============================================================
# 3. ALMACENAMIENTO DE SOLICITUDES EN SESSION STATE
# ============================================================

columnas = [
    "producto",
    "fecha_nacimiento",
    "edad_actuarial",
    "fecha_efecto",
    "duracion",
    "edad_cobertura",
    "capital_asegurado",
    "modalidad_pago",
    "tipo_de_pago",
    "prima_estimada"
]

if "polizas" not in st.session_state:
    st.session_state.polizas = pd.DataFrame(columns=columnas)

# ============================================================
# 4. FORMULARIO DE COTIZACION (DISEÑO EN BLOQUES)
# ============================================================

st.markdown("### 📝 Nueva Tarificación")

with st.form("formulario"):

    # Bloque 1: Datos Personales
    with st.container():
        st.markdown("##### 👤 01. Datos del Asegurado")
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            fecha_nacimiento = st.date_input(
                "Fecha de nacimiento",
                value=date(1990, 1, 1),
                min_value=date(1900, 1, 1),
                max_value=date.today(),
                format="DD/MM/YYYY"
            )

        with col2:
            fecha_efecto = st.date_input(
                "Fecha de efecto",
                value=date.today(),
                min_value=date.today(),
                format="DD/MM/YYYY"
            )

        with col3:
            producto = st.selectbox(
                "Producto",
                ["Vida Entera", "Temporal Renovable"]
            )
            
        with col4:
            tipo_de_pago = st.selectbox(
                "Tipo de Pago",
                ["Prepagable", "Postpagable"]
            )

    st.markdown("---")

    # Bloque 2: Características del Seguro
    with st.container():
        st.markdown("##### 🛡️ 02. Características del Seguro")
        col5, col6, col7, col8 = st.columns(4)
        
        with col5:
            capital_asegurado = st.number_input(
                "Capital asegurado (€)",
                min_value=1000.0,
                max_value=10000000.0,
                value=100000.0,
                step=5000.0,
                format="%.2f"
            )
        
        with col6:
            duracion = st.selectbox(
                "Duración del seguro (años)",
                list(range(1, 41)),
                index=19
            )
        
        with col7:
            edad_cobertura = st.number_input(
                "Edad Cobertura",
                min_value=18,
                max_value=100,
                value=60,
                step=1,
                format="%d"
            )
        
        with col8:
            modalidad_pago = st.selectbox(
                "Modalidad de pago",
                ["Anual", "Mensual"]
            )

    # Cálculo en tiempo real para vista previa
    edad_actuarial = calcular_edad_actuarial(fecha_nacimiento, fecha_efecto)
    prima_preview = calcular_prima_mvp(edad_actuarial, capital_asegurado, duracion)

    st.markdown("---")

    # Bloque 3: Resumen Actuarial Preliminar
    st.markdown("##### 📐 03. Resumen Actuarial Preliminar")
    c9, c10, c11, c12 = st.columns(4)

    c9.metric("Edad Actuarial", f"{edad_actuarial} años")
    c10.metric("Edad Cobertura", f"{edad_cobertura} años")
    c11.metric("Duración", f"{duracion} años")
    c12.metric("Prima Estimada", f"€ {prima_preview:,.2f}")

    st.markdown("<br>", unsafe_allow_html=True)

    enviar = st.form_submit_button(
        "💾 Guardar Póliza en el Sistema",
        type="primary",
        use_container_width=True
    )

# ============================================================
# 5. VALIDACION Y REGISTRO
# ============================================================

if enviar:
    if fecha_nacimiento >= fecha_efecto:
        st.error("⚠️ La fecha de nacimiento debe ser anterior a la fecha de efecto.")
    elif edad_actuarial < 18:
        st.error("⚠️ La edad actuarial mínima permitida es de 18 años.")
    elif edad_actuarial > 80:
        st.error("⚠️ La edad actuarial máxima provisional es de 80 años.")
    elif capital_asegurado < 1000:
        st.error("⚠️ El capital mínimo asegurado es de 1.000 €.")
    else:
        nueva_poliza = {
            "producto": producto,
            "fecha_nacimiento": fecha_nacimiento,
            "edad_actuarial": edad_actuarial,
            "fecha_efecto": fecha_efecto,
            "duracion": duracion,
            "edad_cobertura": edad_cobertura,
            "capital_asegurado": capital_asegurado,
            "modalidad_pago": modalidad_pago,
            "tipo_de_pago": tipo_de_pago,
            "prima_estimada": prima_preview
        }

        st.session_state.polizas = pd.concat(
            [
                st.session_state.polizas,
                pd.DataFrame([nueva_poliza])
            ],
            ignore_index=True
        )

        st.success("✅ ¡Cotización registrada y guardada con éxito en la base de datos temporal!")

# ============================================================
# 6. GESTION DE POLIZAS Y EXPORTACION
# ============================================================

st.divider()

st.markdown("### 📂 Histórico de Solicitudes Registradas")

if not st.session_state.polizas.empty:
    st.dataframe(
        st.session_state.polizas,
        use_container_width=True,
        hide_index=True
    )

    # Contenedor para gestión (Eliminar y Exportar)
    col_acc1, col_acc2 = st.columns(2)

    with col_acc1:
        with st.container(border=True):
            st.markdown("##### 🗑️ Gestión de Registros")
            indice_eliminar = st.selectbox(
                "Selecciona la cotización a eliminar",
                st.session_state.polizas.index,
                format_func=lambda x: f"Cotización #{x + 1} | Edad: {st.session_state.polizas.loc[x, 'edad_actuarial']} años | Prima: € {st.session_state.polizas.loc[x, 'prima_estimada']:,.2f}"
            )

            if st.button("Eliminar Póliza Seleccionada", type="secondary", use_container_width=True):
                st.session_state.polizas = (
                    st.session_state.polizas
                    .drop(index=indice_eliminar)
                    .reset_index(drop=True)
                )
                st.success("Póliza eliminada correctamente.")
                st.rerun()

    with col_acc2:
        with st.container(border=True):
            st.markdown("##### 📊 Exportación de Datos")
            st.write("Descarga el histórico actual en formato Excel para auditorías o reportes.")
            
            buffer = BytesIO()
            with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                st.session_state.polizas.to_excel(writer, index=False, sheet_name='Polizas')
            
            st.download_button(
                label="📥 Descargar Histórico en Excel (.xlsx)",
                data=buffer.getvalue(),
                file_name="historico_cotizaciones_vida.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

else:
    st.info("ℹ️ Todavía no hay pólizas registradas. Rellena el formulario superior para generar la primera cotización.")

st.markdown("---")
st.caption("Life Insurance Analytics | Proyecto Actuarial - Máster | MVP Compatible con Modo Claro/Oscuro")
