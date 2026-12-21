# ============================================================
# PROYECTO ACTUARIAL
# COTIZADOR DE SEGUROS DE VIDA - VERSION PROFESIONAL
# ============================================================

from datetime import date

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import streamlit as st

# ============================================================
# 1. CONFIGURACION DE PAGINA Y ESTILOS CSS
# ============================================================

st.set_page_config(
    page_title="Life Insurance Analytics | Tarificador Actuarial",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>
    /* Tipografía y fondo suave en métricas */
    div[data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-left: 4px solid #1e3a8a;
        padding: 14px 18px;
        border-radius: 8px;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.85rem;
        font-weight: 600;
        color: #475569;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.55rem;
        font-weight: 700;
        color: #0f172a;
    }

    /* Encabezado principal */
    .hero-header {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
        color: white;
        padding: 1.4rem 1.8rem;
        border-radius: 10px;
        margin-bottom: 1.2rem;
    }
    .hero-header h1 {
        color: white;
        font-size: 1.8rem;
        font-weight: 700;
        margin: 0;
        padding: 0;
    }
    .hero-header p {
        color: #cbd5e1;
        font-size: 0.95rem;
        margin: 0.35rem 0 0 0;
    }
    .footer-note {
        text-align: center;
        color: #94a3b8;
        font-size: 0.8rem;
        padding-top: 1.5rem;
        border-top: 1px solid #e2e8f0;
        margin-top: 2rem;
    }
</style>
""", unsafe_allow_html=True)

# Encabezado corporativo
st.markdown("""
<div class="hero-header">
    <h1>Life Insurance Analytics</h1>
    <p>Tarificador Actuarial de Seguros de Vida &nbsp;|&nbsp; Base técnica: PASEM2019_General_2ndo.orden (Resolución 17/12/2020)</p>
</div>
""", unsafe_allow_html=True)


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


@st.cache_data
def cargar_tabla_mortalidad(archivo_excel):
    """Lee el Anexo 1.2 (PASEM2019) en tanto por mil (‰) y lo convierte a tanto por uno."""
    df_raw = pd.read_excel(archivo_excel, sheet_name="Anexo 1.2 y Anexo 1.3", header=None)
    tabla = df_raw.iloc[8:, [0, 1, 2]].copy()
    tabla.columns = ["edad", "qx_Mujeres_1000", "qx_Hombres_1000"]
    tabla = tabla.dropna(subset=["edad"])
    tabla["edad"] = tabla["edad"].astype(int)
    tabla["qx_Mujeres"] = pd.to_numeric(tabla["qx_Mujeres_1000"]) / 1000.0
    tabla["qx_Hombres"] = pd.to_numeric(tabla["qx_Hombres_1000"]) / 1000.0
    tabla = tabla.set_index("edad").sort_index()
    return tabla


def aplicar_recargo_seguridad(tabla_base, recargo_pct):
    """Aplica el recargo de seguridad porcentual a las qx, acotando el máximo a 1.0 (1000 ‰)."""
    factor = 1.0 + (recargo_pct / 100.0)
    tabla = tabla_base.copy()
    tabla["qx_Mujeres"] = (tabla["qx_Mujeres"] * factor).clip(upper=1.0)
    tabla["qx_Hombres"] = (tabla["qx_Hombres"] * factor).clip(upper=1.0)
    tabla["qx_Mujeres_1000"] = tabla["qx_Mujeres"] * 1000.0
    tabla["qx_Hombres_1000"] = tabla["qx_Hombres"] * 1000.0
    return tabla


def calcular_primas(
    edad_inicial,
    duracion,
    capital,
    interes_tecnico,
    sexo,
    tipo_de_pago,
    tabla_qx
):
    """Calcula prima natural, prima nivelada, reserva matemática y cuadro de evolución anual."""
    col_qx = "qx_Mujeres" if sexo == "Mujeres" else "qx_Hombres"
    edad_max = int(tabla_qx.index.max())
    n = min(int(duracion), edad_max - int(edad_inicial) + 1)
    v = 1.0 / (1.0 + interes_tecnico)

    edades, qx_vals, t_px_vals = [], [], []
    prima_natural_vals, va_prestacion_vals, va_renta_vals = [], [], []

    t_px = 1.0
    for t in range(n):
        edad_t = int(edad_inicial) + t
        qx = float(tabla_qx.loc[edad_t, col_qx])

        if tipo_de_pago == "Prepagable":
            p_nat = capital * qx * v
            va_renta = t_px * (v ** t)
        else:
            p_nat = capital * qx
            va_renta = t_px * (v ** (t + 1))

        va_prest = capital * t_px * qx * (v ** (t + 1))

        edades.append(edad_t)
        qx_vals.append(qx)
        t_px_vals.append(t_px)
        prima_natural_vals.append(p_nat)
        va_prestacion_vals.append(va_prest)
        va_renta_vals.append(va_renta)

        t_px *= (1.0 - qx)

    suma_prest = sum(va_prestacion_vals)
    suma_renta = sum(va_renta_vals)
    prima_nivelada = suma_prest / suma_renta if suma_renta > 0 else 0.0

    # Cálculo de la Reserva Matemática (V_t) al final de cada año t
    reservas_vals = []
    reserva_actual = 0.0
    for t in range(n):
        qx = qx_vals[t]
        px = 1.0 - qx

        if tipo_de_pago == "Prepagable":
            fondo = (reserva_actual + prima_nivelada) * (1.0 + interes_tecnico)
        else:
            fondo = reserva_actual * (1.0 + interes_tecnico) + prima_nivelada

        reserva_fin = (fondo - qx * capital) / px if px > 0 else 0.0
        reserva_actual = max(reserva_fin, 0.0)
        reservas_vals.append(reserva_actual)

    df_resultado = pd.DataFrame({
        "Año póliza (t)": np.arange(1, n + 1),
        "Edad": edades,
        "qx (‰)": np.array(qx_vals) * 1000.0,
        "tpx (supervivencia)": t_px_vals,
        "Prima Natural (€)": prima_natural_vals,
        "Prima Nivelada (€)": [prima_nivelada] * n,
        "Diferencia (Nivelada - Natural)": [prima_nivelada - p for p in prima_natural_vals],
        "Reserva Matemática (€)": reservas_vals,
    })

    return df_resultado, prima_nivelada, suma_prest


def formato_euro(valor):
    return f"{valor:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def generar_grafica_primas(
    df_evolucion, poliza, factor_modal, etiqueta_modal, interes_pct, recargo_pct, num_poliza
):
    plt.rcParams["font.family"] = "sans-serif"
    fig, ax = plt.subplots(figsize=(10.5, 4.8), dpi=120)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#fcfdff")

    edades = df_evolucion["Edad"]
    p_nat = df_evolucion["Prima Natural (€)"] / factor_modal
    p_niv = df_evolucion["Prima Nivelada (€)"] / factor_modal

    ax.plot(
        edades, p_nat,
        label="Prima Natural (riesgo anual)",
        color="#dc2626", linewidth=2.3, marker="o", markersize=3.5
    )
    ax.plot(
        edades, p_niv,
        label="Prima Nivelada (constante)",
        color="#1d4ed8", linewidth=2.3, linestyle="--"
    )
    ax.fill_between(
        edades, p_nat, p_niv,
        where=(p_niv >= p_nat),
        color="#10b981", alpha=0.14, label="Excedente (ahorro / reserva)"
    )
    ax.fill_between(
        edades, p_nat, p_niv,
        where=(p_niv < p_nat),
        color="#ef4444", alpha=0.12, label="Déficit financiado con reserva"
    )

    ax.set_title(
        f"Evolución de Primas ({etiqueta_modal.capitalize()}) — Póliza #{num_poliza}\n"
        f"{poliza['producto']} | {poliza['sexo']} | Edad inicial: {poliza['edad_actuarial']} años | "
        f"Capital: {formato_euro(poliza['capital_asegurado'])} | i = {interes_pct:.2f}% | Recargo = {recargo_pct:.2f}%",
        fontsize=10.5, fontweight="bold", color="#0f172a", pad=12
    )
    ax.set_xlabel("Edad del asegurado (años)", fontsize=10, color="#334155", labelpad=8)
    ax.set_ylabel(f"Importe {etiqueta_modal} (€)", fontsize=10, color="#334155", labelpad=8)

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, pos: f"{x:,.0f} €"))
    ax.grid(True, linestyle="--", linewidth=0.6, color="#cbd5e1", alpha=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94a3b8")
    ax.spines["bottom"].set_color("#94a3b8")

    ax.legend(
        frameon=True, facecolor="white", edgecolor="#e2e8f0",
        fontsize=9, loc="upper left"
    )
    plt.tight_layout()
    return fig


def generar_grafica_reserva(df_evolucion, poliza, num_poliza):
    """Gráfico adicional (Pestaña 4): Evolución de la Reserva Matemática (Vt)."""
    plt.rcParams["font.family"] = "sans-serif"
    fig, ax = plt.subplots(figsize=(10.5, 4.2), dpi=120)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#fcfdff")

    edades = df_evolucion["Edad"]
    reserva = df_evolucion["Reserva Matemática (€)"]

    ax.plot(
        edades, reserva,
        color="#0f766e", linewidth=2.5, marker="o", markersize=3.5,
        label="Reserva Matemática ($V_t$)"
    )
    ax.fill_between(edades, 0, reserva, color="#14b8a6", alpha=0.16)

    ax.set_title(
        f"Evolución de la Reserva Matemática — Póliza #{num_poliza}\n"
        f"Fondo acumulado para financiar el riesgo futuro ({poliza['producto']}, {poliza['sexo']})",
        fontsize=10.5, fontweight="bold", color="#0f172a", pad=12
    )
    ax.set_xlabel("Edad del asegurado (años)", fontsize=10, color="#334155", labelpad=8)
    ax.set_ylabel("Reserva acumulada (€)", fontsize=10, color="#334155", labelpad=8)

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, pos: f"{x:,.0f} €"))
    ax.grid(True, linestyle="--", linewidth=0.6, color="#cbd5e1", alpha=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94a3b8")
    ax.spines["bottom"].set_color("#94a3b8")
    ax.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=9, loc="upper right")
    plt.tight_layout()
    return fig


def generar_grafica_comparativa(
    df_a, df_b, etiqueta_a, etiqueta_b, interes_pct, recargo_pct, eje_x="Edad"
):
    plt.rcParams["font.family"] = "sans-serif"
    fig, ax = plt.subplots(figsize=(10.5, 5.0), dpi=120)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#fcfdff")

    ax.plot(
        df_a[eje_x], df_a["Prima Natural (€)"],
        label=f"{etiqueta_a} — Prima Natural",
        color="#1d4ed8", linewidth=2.2, marker="o", markersize=3
    )
    ax.plot(
        df_a[eje_x], df_a["Prima Nivelada (€)"],
        label=f"{etiqueta_a} — Prima Nivelada",
        color="#1d4ed8", linewidth=2.0, linestyle="--", alpha=0.8
    )

    ax.plot(
        df_b[eje_x], df_b["Prima Natural (€)"],
        label=f"{etiqueta_b} — Prima Natural",
        color="#dc2626", linewidth=2.2, marker="s", markersize=3
    )
    ax.plot(
        df_b[eje_x], df_b["Prima Nivelada (€)"],
        label=f"{etiqueta_b} — Prima Nivelada",
        color="#dc2626", linewidth=2.0, linestyle="--", alpha=0.8
    )

    titulo_eje = "Edad del asegurado (años)" if eje_x == "Edad" else "Año de póliza (t)"
    ax.set_title(
        f"Comparativa Anual de Primas — {etiqueta_a} vs {etiqueta_b}\n"
        f"i = {interes_pct:.2f}% | Recargo de seguridad = {recargo_pct:.2f}%",
        fontsize=11, fontweight="bold", color="#0f172a", pad=12
    )
    ax.set_xlabel(titulo_eje, fontsize=10, color="#334155", labelpad=8)
    ax.set_ylabel("Prima anual (€)", fontsize=10, color="#334155", labelpad=8)

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, pos: f"{x:,.0f} €"))
    ax.grid(True, linestyle="--", linewidth=0.6, color="#cbd5e1", alpha=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94a3b8")
    ax.spines["bottom"].set_color("#94a3b8")

    ax.legend(
        frameon=True, facecolor="white", edgecolor="#e2e8f0",
        fontsize=9, loc="upper left"
    )
    plt.tight_layout()
    return fig


def generar_grafica_supervivencia(df_a, df_b, etiqueta_a, etiqueta_b, eje_x="Edad"):
    """Gráfico adicional (Pestaña 5): Comparativa de Curvas de Supervivencia (tpx)."""
    plt.rcParams["font.family"] = "sans-serif"
    fig, ax = plt.subplots(figsize=(10.5, 4.2), dpi=120)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#fcfdff")

    ax.plot(
        df_a[eje_x], df_a["tpx (supervivencia)"] * 100.0,
        color="#1d4ed8", linewidth=2.4, marker="o", markersize=3,
        label=f"{etiqueta_a} — Supervivencia (%)"
    )
    ax.plot(
        df_b[eje_x], df_b["tpx (supervivencia)"] * 100.0,
        color="#dc2626", linewidth=2.4, marker="s", markersize=3,
        label=f"{etiqueta_b} — Supervivencia (%)"
    )

    titulo_eje = "Edad del asegurado (años)" if eje_x == "Edad" else "Año de póliza (t)"
    ax.set_title(
        f"Curva de Supervivencia Acumulada ($_{{t}}p_x$) — {etiqueta_a} vs {etiqueta_b}",
        fontsize=11, fontweight="bold", color="#0f172a", pad=12
    )
    ax.set_xlabel(titulo_eje, fontsize=10, color="#334155", labelpad=8)
    ax.set_ylabel("Probabilidad de supervivencia (%)", fontsize=10, color="#334155", labelpad=8)
    ax.set_ylim(0, 105)

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, pos: f"{x:.0f}%"))
    ax.grid(True, linestyle="--", linewidth=0.6, color="#cbd5e1", alpha=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94a3b8")
    ax.spines["bottom"].set_color("#94a3b8")
    ax.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=9, loc="lower left")
    plt.tight_layout()
    return fig


# ============================================================
# 3. ALMACENAMIENTO EN SESION
# ============================================================

columnas = [
    "producto", "sexo", "fecha_nacimiento", "edad_actuarial",
    "fecha_efecto", "duracion", "edad_cobertura", "capital_asegurado",
    "modalidad_pago", "tipo_de_pago"
]

if "polizas" not in st.session_state:
    st.session_state.polizas = pd.DataFrame(columns=columnas)

if "tabla_mortalidad_base" not in st.session_state:
    st.session_state.tabla_mortalidad_base = None

if "tabla_mortalidad" not in st.session_state:
    st.session_state.tabla_mortalidad = None

if "recargo_seguridad" not in st.session_state:
    st.session_state.recargo_seguridad = 0.0


# ============================================================
# 4. INTERFAZ PRINCIPAL POR PESTANAS
# ============================================================

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "1. Datos Biométricos",
    "2. Pólizas Guardadas",
    "3. Tabla de Mortalidad",
    "4. Tarificación y Gráficas",
    "5. Comparativa de Pólizas"
])


# ------------------------------------------------------------
# TAB 1: FORMULARIO BIOMETRICO
# ------------------------------------------------------------
with tab1:
    st.subheader("Alta de nueva póliza")
    st.caption("Introduce los datos biométricos del asegurado y las condiciones técnicas del contrato.")

    with st.form("formulario_biometrico", border=True):
        st.markdown("##### 01. Datos biométricos")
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
            sexo = st.selectbox("Sexo", ["Mujeres", "Hombres"])
        with col4:
            producto = st.selectbox("Producto", ["Vida Entera", "Temporal"])

        st.divider()
        st.markdown("##### 02. Características del seguro")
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
                "Duración / Horizonte (años)",
                list(range(1, 71)),
                index=19
            )
        with col7:
            edad_cobertura = st.number_input(
                "Edad de cobertura",
                min_value=18,
                max_value=100,
                value=60,
                step=1,
                format="%d"
            )
        with col8:
            modalidad_pago = st.selectbox("Modalidad de pago", ["Anual", "Mensual"])

        tipo_de_pago = st.radio(
            "Tipo de pago",
            ["Prepagable", "Postpagable"],
            horizontal=True
        )

        edad_actuarial = calcular_edad_actuarial(fecha_nacimiento, fecha_efecto)

        st.divider()
        r1, r2, r3 = st.columns(3)
        r1.metric("Edad actuarial", f"{edad_actuarial} años")
        r2.metric("Edad de cobertura", f"{edad_cobertura} años")
        r3.metric("Duración", f"{duracion} años")

        enviar = st.form_submit_button(
            "Guardar póliza en cartera",
            type="primary",
            use_container_width=True
        )

    if enviar:
        if fecha_nacimiento >= fecha_efecto:
            st.error("La fecha de nacimiento debe ser anterior a la fecha de efecto.")
        elif edad_actuarial < 18:
            st.error("La edad actuarial mínima permitida es de 18 años.")
        elif edad_actuarial > 80:
            st.error("La edad actuarial máxima provisional es de 80 años.")
        elif capital_asegurado < 1000:
            st.error("El capital mínimo asegurado es de 1.000 €.")
        else:
            nueva_poliza = {
                "producto": producto,
                "sexo": sexo,
                "fecha_nacimiento": fecha_nacimiento,
                "edad_actuarial": edad_actuarial,
                "fecha_efecto": fecha_efecto,
                "duracion": duracion,
                "edad_cobertura": edad_cobertura,
                "capital_asegurado": capital_asegurado,
                "modalidad_pago": modalidad_pago,
                "tipo_de_pago": tipo_de_pago
            }
            st.session_state.polizas = pd.concat(
                [st.session_state.polizas, pd.DataFrame([nueva_poliza])],
                ignore_index=True
            )
            st.success("Póliza guardada correctamente. Puedes revisarla en la pestaña '2. Pólizas Guardadas'.")


# ------------------------------------------------------------
# TAB 2: CARTERA DE POLIZAS
# ------------------------------------------------------------
with tab2:
    st.subheader("Cartera de pólizas registradas")

    if not st.session_state.polizas.empty:
        df_vista = st.session_state.polizas.copy()
        df_vista.index = df_vista.index + 1
        df_vista.index.name = "Nº Póliza"

        st.dataframe(
            df_vista.style.format({"capital_asegurado": "{:,.2f} €"}),
            use_container_width=True
        )

        st.divider()
        col_del1, col_del2 = st.columns([3, 1])
        with col_del1:
            indice_eliminar = st.selectbox(
                "Selecciona una póliza para eliminar",
                st.session_state.polizas.index,
                format_func=lambda x: (
                    f"Póliza #{x + 1} · {st.session_state.polizas.loc[x, 'producto']} · "
                    f"{st.session_state.polizas.loc[x, 'sexo']} · "
                    f"{st.session_state.polizas.loc[x, 'edad_actuarial']} años"
                )
            )
        with col_del2:
            st.write("")
            st.write("")
            if st.button("Eliminar póliza", use_container_width=True):
                st.session_state.polizas = (
                    st.session_state.polizas
                    .drop(index=indice_eliminar)
                    .reset_index(drop=True)
                )
                st.success("Póliza eliminada correctamente.")
                st.rerun()
    else:
        st.info("No hay pólizas registradas todavía. Completa el formulario en la pestaña '1. Datos Biométricos'.")


# ------------------------------------------------------------
# TAB 3: CARGA DE TABLA DE MORTALIDAD + RECARGO DE SEGURIDAD
# ------------------------------------------------------------
with tab3:
    st.subheader("Carga de tablas de mortalidad")
    st.caption("Sube el archivo Excel oficial con la hoja 'Anexo 1.2 y Anexo 1.3' (PASEM2019_General_2ndo.orden).")

    col_up, col_rec = st.columns([2, 1])
    with col_up:
        archivo_subido = st.file_uploader(
            "Seleccionar archivo Excel (.xlsx / .xls)",
            type=["xlsx", "xls"]
        )
    with col_rec:
        recargo_seguridad = st.number_input(
            "Recargo de seguridad (%)",
            min_value=0.0,
            max_value=100.0,
            value=st.session_state.recargo_seguridad,
            step=1.0,
            format="%.2f",
            help="Incremento porcentual aplicado a qx: qx_recargada = min(qx × (1 + recargo), 1)."
        )
        st.session_state.recargo_seguridad = recargo_seguridad

    if archivo_subido is not None:
        try:
            st.session_state.tabla_mortalidad_base = cargar_tabla_mortalidad(archivo_subido)
            st.success(f"Archivo '{archivo_subido.name}' cargado y procesado correctamente.")
        except Exception as e:
            st.error(f"Error al leer el archivo Excel: {e}")

    if st.session_state.tabla_mortalidad_base is not None:
        st.session_state.tabla_mortalidad = aplicar_recargo_seguridad(
            st.session_state.tabla_mortalidad_base,
            st.session_state.recargo_seguridad
        )

        m_rec1, m_rec2 = st.columns(2)
        m_rec1.metric("Recargo de seguridad aplicado", f"{st.session_state.recargo_seguridad:.2f} %")
        m_rec2.metric("Factor multiplicador qx", f"{1.0 + st.session_state.recargo_seguridad / 100.0:.4f}")

        tabla_prev = pd.DataFrame({
            "qx Mujeres base (‰)": st.session_state.tabla_mortalidad_base["qx_Mujeres_1000"],
            "qx Mujeres recargada (‰)": st.session_state.tabla_mortalidad["qx_Mujeres_1000"],
            "qx Hombres base (‰)": st.session_state.tabla_mortalidad_base["qx_Hombres_1000"],
            "qx Hombres recargada (‰)": st.session_state.tabla_mortalidad["qx_Hombres_1000"],
        })

        st.markdown("##### Vista previa (primeras 20 edades)")
        st.dataframe(
            tabla_prev.head(20).style.format("{:.6f}"),
            use_container_width=True
        )


# ------------------------------------------------------------
# TAB 4: CALCULO Y VISUALIZACION INDIVIDUAL
# ------------------------------------------------------------
with tab4:
    st.subheader("Cálculo de Prima Natural, Prima Nivelada y Reserva Matemática")

    if st.session_state.polizas.empty:
        st.warning("Primero guarda al menos una póliza en la pestaña '1. Datos Biométricos'.")
    elif st.session_state.tabla_mortalidad is None:
        st.warning("Sube el archivo Excel de mortalidad en la pestaña '3. Tabla de Mortalidad'.")
    else:
        col_c1, col_c2 = st.columns([2, 1])
        with col_c1:
            indice_calcular = st.selectbox(
                "Selecciona la póliza a tarificar",
                st.session_state.polizas.index,
                format_func=lambda x: (
                    f"Póliza #{x + 1} | {st.session_state.polizas.loc[x, 'producto']} | "
                    f"{st.session_state.polizas.loc[x, 'sexo']} | "
                    f"{st.session_state.polizas.loc[x, 'edad_actuarial']} años | "
                    f"{formato_euro(st.session_state.polizas.loc[x, 'capital_asegurado'])}"
                )
            )
        with col_c2:
            interes_tecnico_pct = st.number_input(
                "Interés técnico anual (%)",
                min_value=0.0,
                max_value=10.0,
                value=2.0,
                step=0.25,
                format="%.2f",
                key="interes_individual"
            )

        if st.button("Calcular primas y generar gráficas", type="primary", use_container_width=True):
            poliza = st.session_state.polizas.loc[indice_calcular]

            df_evolucion, prima_niv_anual, prima_unica = calcular_primas(
                edad_inicial=poliza["edad_actuarial"],
                duracion=poliza["duracion"],
                capital=poliza["capital_asegurado"],
                interes_tecnico=interes_tecnico_pct / 100.0,
                sexo=poliza["sexo"],
                tipo_de_pago=poliza["tipo_de_pago"],
                tabla_qx=st.session_state.tabla_mortalidad
            )

            factor_modal = 12.0 if poliza["modalidad_pago"] == "Mensual" else 1.0
            etiqueta_modal = "mensual" if poliza["modalidad_pago"] == "Mensual" else "anual"

            st.divider()
            m1, m2, m3 = st.columns(3)
            m1.metric(
                f"Prima Nivelada ({etiqueta_modal})",
                formato_euro(prima_niv_anual / factor_modal)
            )
            m2.metric(
                f"Prima Natural Año 1 ({etiqueta_modal})",
                formato_euro(df_evolucion.loc[0, "Prima Natural (€)"] / factor_modal)
            )
            m3.metric(
                "Prima Única Neta",
                formato_euro(prima_unica)
            )

            fig = generar_grafica_primas(
                df_evolucion, poliza, factor_modal,
                etiqueta_modal, interes_tecnico_pct,
                st.session_state.recargo_seguridad, indice_calcular + 1
            )
            st.pyplot(fig)

            fig_reserva = generar_grafica_reserva(df_evolucion, poliza, indice_calcular + 1)
            st.pyplot(fig_reserva)

            csv_datos = df_evolucion.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Descargar cuadro actuarial (CSV)",
                data=csv_datos,
                file_name=f"tarificacion_poliza_{indice_calcular + 1}.csv",
                mime="text/csv"
            )

            with st.expander("Ver cuadro actuarial año a año"):
                st.dataframe(
                    df_evolucion.style.format({
                        "qx (‰)": "{:.4f}",
                        "tpx (supervivencia)": "{:.6f}",
                        "Prima Natural (€)": "{:,.2f} €",
                        "Prima Nivelada (€)": "{:,.2f} €",
                        "Diferencia (Nivelada - Natural)": "{:,.2f} €",
                        "Reserva Matemática (€)": "{:,.2f} €",
                    }),
                    use_container_width=True,
                    hide_index=True
                )


# ------------------------------------------------------------
# TAB 5: COMPARATIVA DE DOS POLIZAS
# ------------------------------------------------------------
with tab5:
    st.subheader("Comparativa actuarial entre dos pólizas")
    st.caption("Selecciona dos pólizas de tu cartera para comparar sus condiciones técnicas, primas, evolución temporal y curvas de supervivencia.")

    if len(st.session_state.polizas) < 2:
        st.warning("Necesitas guardar al menos 2 pólizas en la pestaña '1. Datos Biométricos' para realizar una comparativa.")
    elif st.session_state.tabla_mortalidad is None:
        st.warning("Sube el archivo Excel de mortalidad en la pestaña '3. Tabla de Mortalidad' para realizar los cálculos.")
    else:
        col_sel1, col_sel2, col_sel3, col_sel4 = st.columns([2, 2, 1, 1])
        with col_sel1:
            idx_a = st.selectbox(
                "Póliza A",
                st.session_state.polizas.index,
                index=0,
                format_func=lambda x: (
                    f"Póliza #{x + 1} | {st.session_state.polizas.loc[x, 'sexo']} | "
                    f"{st.session_state.polizas.loc[x, 'edad_actuarial']} años | "
                    f"{formato_euro(st.session_state.polizas.loc[x, 'capital_asegurado'])}"
                ),
                key="comp_poliza_a"
            )
        with col_sel2:
            idx_b = st.selectbox(
                "Póliza B",
                st.session_state.polizas.index,
                index=1,
                format_func=lambda x: (
                    f"Póliza #{x + 1} | {st.session_state.polizas.loc[x, 'sexo']} | "
                    f"{st.session_state.polizas.loc[x, 'edad_actuarial']} años | "
                    f"{formato_euro(st.session_state.polizas.loc[x, 'capital_asegurado'])}"
                ),
                key="comp_poliza_b"
            )
        with col_sel3:
            interes_comp_pct = st.number_input(
                "Interés técnico (%)",
                min_value=0.0,
                max_value=10.0,
                value=2.0,
                step=0.25,
                format="%.2f",
                key="interes_comparativa"
            )
        with col_sel4:
            eje_comp = st.selectbox("Eje X gráfica", ["Edad", "Año póliza (t)"])

        if idx_a == idx_b:
            st.info("Has seleccionado la misma póliza en ambos campos. Elige dos distintas para ver diferencias.")

        if st.button("Generar comparativa", type="primary", use_container_width=True):
            pol_a = st.session_state.polizas.loc[idx_a]
            pol_b = st.session_state.polizas.loc[idx_b]

            df_a, p_niv_a, p_unica_a = calcular_primas(
                edad_inicial=pol_a["edad_actuarial"],
                duracion=pol_a["duracion"],
                capital=pol_a["capital_asegurado"],
                interes_tecnico=interes_comp_pct / 100.0,
                sexo=pol_a["sexo"],
                tipo_de_pago=pol_a["tipo_de_pago"],
                tabla_qx=st.session_state.tabla_mortalidad
            )
            df_b, p_niv_b, p_unica_b = calcular_primas(
                edad_inicial=pol_b["edad_actuarial"],
                duracion=pol_b["duracion"],
                capital=pol_b["capital_asegurado"],
                interes_tecnico=interes_comp_pct / 100.0,
                sexo=pol_b["sexo"],
                tipo_de_pago=pol_b["tipo_de_pago"],
                tabla_qx=st.session_state.tabla_mortalidad
            )

            etiqueta_a = f"Póliza #{idx_a + 1}"
            etiqueta_b = f"Póliza #{idx_b + 1}"

            st.divider()
            c1, c2, c3 = st.columns(3)
            c1.metric(
                f"Diferencia Prima Nivelada ({etiqueta_a} - {etiqueta_b})",
                formato_euro(p_niv_a - p_niv_b)
            )
            c2.metric(
                "Diferencia Prima Natural Año 1",
                formato_euro(df_a.loc[0, "Prima Natural (€)"] - df_b.loc[0, "Prima Natural (€)"])
            )
            c3.metric(
                "Diferencia Prima Única Neta",
                formato_euro(p_unica_a - p_unica_b)
            )

            tabla_comp = pd.DataFrame({
                "Concepto": [
                    "Producto",
                    "Sexo",
                    "Edad actuarial inicial",
                    "Duración (años)",
                    "Capital asegurado",
                    "Tipo de pago",
                    "Recargo de seguridad",
                    "Prima Nivelada Anual",
                    "Prima Natural Año 1",
                    "Prima Única Neta"
                ],
                etiqueta_a: [
                    pol_a["producto"],
                    pol_a["sexo"],
                    f"{pol_a['edad_actuarial']} años",
                    f"{pol_a['duracion']} años",
                    formato_euro(pol_a["capital_asegurado"]),
                    pol_a["tipo_de_pago"],
                    f"{st.session_state.recargo_seguridad:.2f} %",
                    formato_euro(p_niv_a),
                    formato_euro(df_a.loc[0, "Prima Natural (€)"]),
                    formato_euro(p_unica_a)
                ],
                etiqueta_b: [
                    pol_b["producto"],
                    pol_b["sexo"],
                    f"{pol_b['edad_actuarial']} años",
                    f"{pol_b['duracion']} años",
                    formato_euro(pol_b["capital_asegurado"]),
                    pol_b["tipo_de_pago"],
                    f"{st.session_state.recargo_seguridad:.2f} %",
                    formato_euro(p_niv_b),
                    formato_euro(df_b.loc[0, "Prima Natural (€)"]),
                    formato_euro(p_unica_b)
                ]
            })

            st.markdown("##### Resumen comparativo")
            st.dataframe(tabla_comp, use_container_width=True, hide_index=True)

            fig_comp = generar_grafica_comparativa(
                df_a, df_b, etiqueta_a, etiqueta_b,
                interes_comp_pct, st.session_state.recargo_seguridad,
                eje_x=eje_comp
            )
            st.pyplot(fig_comp)

            fig_sup = generar_grafica_supervivencia(
                df_a, df_b, etiqueta_a, etiqueta_b, eje_x=eje_comp
            )
            st.pyplot(fig_sup)

# Pie de página
st.markdown(
    '<div class="footer-note">Life Insurance Analytics &nbsp;|&nbsp; Proyecto Actuarial &nbsp;|&nbsp; PASEM2019</div>',
    unsafe_allow_html=True
)
