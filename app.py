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
    initial_sidebar_state="expanded"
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

    /* Tarjetas del indicador de progreso */
    .step-card {
        padding: 10px 14px;
        border-radius: 8px;
        font-size: 0.88rem;
        font-weight: 600;
        text-align: center;
        border: 1px solid #e2e8f0;
    }
    .step-done {
        background-color: #ecfdf5;
        color: #065f46;
        border-color: #6ee7b7;
    }
    .step-pending {
        background-color: #f8fafc;
        color: #64748b;
        border-color: #cbd5e1;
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


def calcular_primas(
    edad_inicial,
    duracion,
    capital,
    interes_tecnico,
    sexo,
    tipo_de_pago,
    tabla_qx
):
    """Calcula prima natural, prima nivelada y cuadro de evolución anual."""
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

    df_resultado = pd.DataFrame({
        "Año póliza (t)": np.arange(1, n + 1),
        "Edad": edades,
        "qx (‰)": np.array(qx_vals) * 1000.0,
        "tpx (supervivencia)": t_px_vals,
        "Prima Natural (€)": prima_natural_vals,
        "Prima Nivelada (€)": [prima_nivelada] * n,
        "Diferencia (Nivelada - Natural)": [prima_nivelada - p for p in prima_natural_vals],
    })

    return df_resultado, prima_nivelada, suma_prest


def formato_euro(valor):
    return f"{valor:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def generar_grafica_primas(df_evolucion, poliza, factor_modal, etiqueta_modal, interes_pct, num_poliza):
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
        f"Capital: {formato_euro(poliza['capital_asegurado'])} | i = {interes_pct:.2f}%",
        fontsize=11, fontweight="bold", color="#0f172a", pad=12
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

if "tabla_mortalidad" not in st.session_state:
    st.session_state.tabla_mortalidad = None

if "ultimo_calculo" not in st.session_state:
    st.session_state.ultimo_calculo = False


# ============================================================
# 4. BARRA LATERAL Y PROGRESO DEL FLUJO
# ============================================================

n_polizas = len(st.session_state.polizas)
tabla_lista = st.session_state.tabla_mortalidad is not None

with st.sidebar:
    st.markdown("### Panel de control")
    st.metric("Pólizas registradas", f"{n_polizas}")
    st.metric("Tabla de mortalidad", "Cargada" if tabla_lista else "Pendiente")
    st.divider()
    st.markdown("**Flujo de trabajo**")
    st.markdown(
        "1. Registrar datos biométricos.\n"
        "2. Revisar o gestionar pólizas.\n"
        "3. Subir el Excel PASEM2019.\n"
        "4. Tarificar y exportar gráficas."
    )
    st.divider()
    st.caption("Proyecto Actuarial · MVP Profesional")

# Indicador horizontal de pasos
p1, p2, p3, p4 = st.columns(4)
with p1:
    clase = "step-done" if n_polizas > 0 else "step-pending"
    icono = "✓" if n_polizas > 0 else "1."
    st.markdown(f'<div class="step-card {clase}">{icono} Datos biométricos</div>', unsafe_allow_html=True)
with p2:
    clase = "step-done" if n_polizas > 0 else "step-pending"
    icono = "✓" if n_polizas > 0 else "2."
    st.markdown(f'<div class="step-card {clase}">{icono} Pólizas ({n_polizas})</div>', unsafe_allow_html=True)
with p3:
    clase = "step-done" if tabla_lista else "step-pending"
    icono = "✓" if tabla_lista else "3."
    st.markdown(f'<div class="step-card {clase}">{icono} Tabla mortalidad</div>', unsafe_allow_html=True)
with p4:
    clase = "step-done" if st.session_state.ultimo_calculo else "step-pending"
    icono = "✓" if st.session_state.ultimo_calculo else "4."
    st.markdown(f'<div class="step-card {clase}">{icono} Tarificación</div>', unsafe_allow_html=True)

st.write("")


# ============================================================
# 5. INTERFAZ PRINCIPAL POR PESTANAS
# ============================================================

tab1, tab2, tab3, tab4 = st.tabs([
    "1. Datos Biométricos",
    "2. Pólizas Guardadas",
    "3. Tabla de Mortalidad",
    "4. Tarificación y Gráficas"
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
# TAB 3: CARGA DE TABLA DE MORTALIDAD
# ------------------------------------------------------------
with tab3:
    st.subheader("Carga de tablas de mortalidad")
    st.caption("Sube el archivo Excel oficial con la hoja 'Anexo 1.2 y Anexo 1.3' (PASEM2019_General_2ndo.orden).")

    archivo_subido = st.file_uploader(
        "Seleccionar archivo Excel (.xlsx / .xls)",
        type=["xlsx", "xls"]
    )

    if archivo_subido is not None:
        try:
            st.session_state.tabla_mortalidad = cargar_tabla_mortalidad(archivo_subido)
            st.success(f"Archivo '{archivo_subido.name}' cargado y procesado correctamente.")
        except Exception as e:
            st.error(f"Error al leer el archivo Excel: {e}")

    if st.session_state.tabla_mortalidad is not None:
        tabla_prev = st.session_state.tabla_mortalidad[["qx_Mujeres_1000", "qx_Hombres_1000"]].copy()
        tabla_prev.columns = ["qx Mujeres (‰)", "qx Hombres (‰)"]

        st.markdown("##### Vista previa (primeras 20 edades)")
        st.dataframe(
            tabla_prev.head(20).style.format("{:.6f}"),
            use_container_width=True
        )


# ------------------------------------------------------------
# TAB 4: CALCULO Y VISUALIZACION
# ------------------------------------------------------------
with tab4:
    st.subheader("Cálculo de Prima Natural y Prima Nivelada")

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
                format="%.2f"
            )

        if st.button("Calcular primas y generar gráfica", type="primary", use_container_width=True):
            st.session_state.ultimo_calculo = True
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
                etiqueta_modal, interes_tecnico_pct, indice_calcular + 1
            )
            st.pyplot(fig)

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
                    }),
                    use_container_width=True,
                    hide_index=True
                )

# Pie de página
st.markdown(
    '<div class="footer-note">Life Insurance Analytics &nbsp;|&nbsp; Proyecto Actuarial &nbsp;|&nbsp; PASEM2019</div>',
    unsafe_allow_html=True
)
