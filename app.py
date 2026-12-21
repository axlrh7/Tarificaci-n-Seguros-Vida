# ============================================================
# PROYECTO ACTUARIAL
# COTIZADOR DE SEGUROS DE VIDA - MVP
# ============================================================

import os
from datetime import date

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

# ============================================================
# 1. CONFIGURACION
# ============================================================

st.set_page_config(
    page_title="Cálculo de primas de seguros de Vida",
    layout="wide"
)

st.title("Cálculo de primas de seguros de Vida")
st.caption("Cotizador actuarial | Tabla PASEM2019_General_2ndo.orden (Resolución 17/12/2020)")

st.divider()


# ============================================================
# 2. CARGA DE TABLA DE MORTALIDAD
# ============================================================

ARCHIVO_POR_DEFECTO = "Anexos Resoluci¢n de 17 de diciembre de 2020.xlsx"
HOJA_TABLA = "Anexo 1.2 y Anexo 1.3"


@st.cache_data
def cargar_tabla_mortalidad(origen):
    """Lee la tabla PASEM2019 en tanto por mil y la convierte a tanto por uno."""
    df_raw = pd.read_excel(origen, sheet_name=HOJA_TABLA, header=None)
    # Los datos empiezan en la fila índice 8 (edad 0) hasta el final (edad 120)
    tabla = df_raw.iloc[8:, [0, 1, 2]].copy()
    tabla.columns = ["edad", "qx_Mujeres_1000", "qx_Hombres_1000"]
    tabla = tabla.dropna(subset=["edad"])
    tabla["edad"] = tabla["edad"].astype(int)
    tabla["qx_Mujeres"] = pd.to_numeric(tabla["qx_Mujeres_1000"]) / 1000.0
    tabla["qx_Hombres"] = pd.to_numeric(tabla["qx_Hombres_1000"]) / 1000.0
    tabla = tabla.set_index("edad").sort_index()
    return tabla


with st.sidebar:
    st.header("Tabla de mortalidad")
    if os.path.exists(ARCHIVO_POR_DEFECTO):
        tabla_mortalidad = cargar_tabla_mortalidad(ARCHIVO_POR_DEFECTO)
        st.success("Tabla PASEM2019 cargada automáticamente.")
    else:
        archivo_subido = st.file_uploader(
            "Sube el archivo Excel de tablas de mortalidad",
            type=["xlsx", "xls"]
        )
        if archivo_subido is not None:
            tabla_mortalidad = cargar_tabla_mortalidad(archivo_subido)
            st.success("Tabla cargada correctamente.")
        else:
            st.warning("Sube el Excel de la Resolución de 17 de diciembre de 2020 para calcular primas.")
            st.stop()

    with st.expander("Ver vista previa de la tabla (qx)"):
        st.dataframe(tabla_mortalidad[["qx_Mujeres_1000", "qx_Hombres_1000"]].head(15))


# ============================================================
# 3. FUNCIONES ACTUARIALES AUXILIARES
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


def calcular_primas(
    edad_inicial,
    duracion,
    capital,
    interes_tecnico,
    sexo,
    tipo_de_pago,
    tabla_qx,
    producto="Vida Entera"
):
    """Calcula el cuadro anual de prima natural, prima nivelada y factores actuariales."""
    col_qx = "qx_Mujeres" if sexo == "Mujeres" else "qx_Hombres"
    edad_max = int(tabla_qx.index.max())

    if producto == "Vida Entera":
        # Vida entera hasta la edad límite de la tabla (o limitada por duración si se desea comparar)
        n = min(duracion, edad_max - edad_inicial + 1)
    else:
        n = min(duracion, edad_max - edad_inicial + 1)

    v = 1.0 / (1.0 + interes_tecnico)

    edades = []
    qx_vals = []
    t_px_vals = []
    prima_natural_vals = []
    va_prestacion_vals = []
    va_renta_vals = []

    t_px = 1.0
    for t in range(n):
        edad_t = edad_inicial + t
        qx = float(tabla_qx.loc[edad_t, col_qx])

        # Prima natural anual (riesgo del año t)
        if tipo_de_pago == "Prepagable":
            p_nat = capital * qx * v
            va_renta = t_px * (v ** t)
        else:
            p_nat = capital * qx
            va_renta = t_px * (v ** (t + 1))

        # Valor actual actuarial de la prestación (asumiendo pago al final del año de fallecimiento)
        va_prest = capital * t_px * qx * (v ** (t + 1))

        edades.append(edad_t)
        qx_vals.append(qx)
        t_px_vals.append(t_px)
        prima_natural_vals.append(p_nat)
        va_prestacion_vals.append(va_prest)
        va_renta_vals.append(va_renta)

        # Actualizar supervivencia para el siguiente año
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
        "Diferencia (Nivelada - Natural)": [prima_nivelada - p for p in prima_natural_vals]
    })

    return df_resultado, prima_nivelada, suma_prest


# ============================================================
# 4. ALMACENAMIENTO DE SOLICITUDES
# ============================================================

columnas = [
    "producto",
    "sexo",
    "fecha_nacimiento",
    "edad_actuarial",
    "fecha_efecto",
    "duracion",
    "edad_cobertura",
    "capital_asegurado",
    "interes_tecnico",
    "modalidad_pago",
    "tipo_de_pago",
    "prima_nivelada_anual",
    "prima_natural_anio1"
]

if "polizas" not in st.session_state:
    st.session_state.polizas = pd.DataFrame(columns=columnas)


# ============================================================
# 5. FORMULARIO DE COTIZACION
# ============================================================

st.header("Nueva tarificación")

with st.form("formulario"):
    # BLOQUE A: DATOS DEL ASEGURADO
    st.subheader("01. Datos del asegurado")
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

    # BLOQUE B: CARACTERISTICAS DEL SEGURO
    st.subheader("02. Características del seguro")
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
            "Duración / Horizonte de análisis (años)",
            list(range(1, 71)),
            index=19
        )
    with col7:
        interes_tecnico_pct = st.number_input(
            "Interés técnico anual (%)",
            min_value=0.0,
            max_value=10.0,
            value=2.0,
            step=0.25,
            format="%.2f"
        )
    with col8:
        modalidad_pago = st.selectbox("Modalidad de pago", ["Anual", "Mensual"])

    col_a, col_b, _ = st.columns([1, 1, 2])
    with col_a:
        tipo_de_pago = st.selectbox("Tipo de Pago", ["Prepagable", "Postpagable"])
    with col_b:
        edad_cobertura = st.number_input(
            "Edad Cobertura",
            min_value=18,
            max_value=100,
            value=60,
            step=1,
            format="%d"
        )

    edad_actuarial = calcular_edad_actuarial(fecha_nacimiento, fecha_efecto)

    st.divider()
    st.subheader("03. Resumen actuarial")
    col9, col10, col11 = st.columns(3)
    col9.metric("Edad actuarial", f"{edad_actuarial} años")
    col10.metric("Edad Cobertura", f"{edad_cobertura} años")
    col11.metric("Horizonte", f"{duracion} años")

    st.divider()
    enviar = st.form_submit_button(
        "Calcular y guardar póliza",
        type="primary",
        use_container_width=True
    )


# ============================================================
# 6. VALIDACION, CALCULO Y GRAFICAS
# ============================================================

interes_tecnico = interes_tecnico_pct / 100.0

if edad_actuarial >= 18 and edad_actuarial <= 80 and fecha_nacimiento < fecha_efecto:
    df_evolucion, prima_niv_anual, prima_unica = calcular_primas(
        edad_inicial=edad_actuarial,
        duracion=duracion,
        capital=capital_asegurado,
        interes_tecnico=interes_tecnico,
        sexo=sexo,
        tipo_de_pago=tipo_de_pago,
        tabla_qx=tabla_mortalidad,
        producto=producto
    )

    factor_modal = 12.0 if modalidad_pago == "Mensual" else 1.0
    etiqueta_modal = "mensual" if modalidad_pago == "Mensual" else "anual"

    st.divider()
    st.header("Comparativa: Prima Natural vs. Prima Nivelada")

    m1, m2, m3 = st.columns(3)
    m1.metric(
        f"Prima Nivelada ({etiqueta_modal})",
        f"{prima_niv_anual / factor_modal:,.2f} €"
    )
    m2.metric(
        f"Prima Natural Año 1 ({etiqueta_modal})",
        f"{df_evolucion.loc[0, 'Prima Natural (€)'] / factor_modal:,.2f} €"
    )
    m3.metric(
        "Prima Única Neta",
        f"{prima_unica:,.2f} €"
    )

    # Gráfica con Matplotlib
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(
        df_evolucion["Edad"],
        df_evolucion["Prima Natural (€)"] / factor_modal,
        label="Prima Natural",
        color="#d9534f",
        linewidth=2.2,
        marker="o",
        markersize=3
    )
    ax.plot(
        df_evolucion["Edad"],
        df_evolucion["Prima Nivelada (€)"] / factor_modal,
        label="Prima Nivelada",
        color="#0275d8",
        linewidth=2.2,
        linestyle="--"
    )
    ax.fill_between(
        df_evolucion["Edad"],
        df_evolucion["Prima Natural (€)"] / factor_modal,
        df_evolucion["Prima Nivelada (€)"] / factor_modal,
        where=(df_evolucion["Prima Nivelada (€)"] >= df_evolucion["Prima Natural (€)"]),
        color="#5cb85c",
        alpha=0.18,
        label="Excedente (ahorro / reserva)"
    )
    ax.fill_between(
        df_evolucion["Edad"],
        df_evolucion["Prima Natural (€)"] / factor_modal,
        df_evolucion["Prima Nivelada (€)"] / factor_modal,
        where=(df_evolucion["Prima Nivelada (€)"] < df_evolucion["Prima Natural (€)"]),
        color="#d9534f",
        alpha=0.15,
        label="Déficit financiado con reserva"
    )

    ax.set_title(
        f"Evolución de Primas ({etiqueta_modal.capitalize()}) | {sexo}, edad {edad_actuarial}, "
        f"capital {capital_asegurado:,.0f} €, i={interes_tecnico_pct:.2f}%"
    )
    ax.set_xlabel("Edad del asegurado (años)")
    ax.set_ylabel(f"Prima {etiqueta_modal} (€)")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend()
    plt.tight_layout()

    st.pyplot(fig)

    with st.expander("Ver tabla año a año"):
        st.dataframe(
            df_evolucion.style.format({
                "qx (‰)": "{:.4f}",
                "tpx (supervivencia)": "{:.6f}",
                "Prima Natural (€)": "{:,.2f}",
                "Prima Nivelada (€)": "{:,.2f}",
                "Diferencia (Nivelada - Natural)": "{:,.2f}",
            }),
            use_container_width=True,
            hide_index=True
        )

    if enviar:
        nueva_poliza = {
            "producto": producto,
            "sexo": sexo,
            "fecha_nacimiento": fecha_nacimiento,
            "edad_actuarial": edad_actuarial,
            "fecha_efecto": fecha_efecto,
            "duracion": duracion,
            "edad_cobertura": edad_cobertura,
            "capital_asegurado": capital_asegurado,
            "interes_tecnico": interes_tecnico_pct,
            "modalidad_pago": modalidad_pago,
            "tipo_de_pago": tipo_de_pago,
            "prima_nivelada_anual": round(prima_niv_anual, 2),
            "prima_natural_anio1": round(float(df_evolucion.loc[0, "Prima Natural (€)"]), 2)
        }
        st.session_state.polizas = pd.concat(
            [st.session_state.polizas, pd.DataFrame([nueva_poliza])],
            ignore_index=True
        )
        st.success("Cotización registrada correctamente.")
elif enviar:
    if fecha_nacimiento >= fecha_efecto:
        st.error("La fecha de nacimiento debe ser anterior a la fecha de efecto.")
    elif edad_actuarial < 18:
        st.error("La edad actuarial mínima permitida es de 18 años.")
    elif edad_actuarial > 80:
        st.error("La edad actuarial máxima provisional es de 80 años.")


# ============================================================
# 7. GESTION DE POLIZAS
# ============================================================

st.divider()
st.header("Solicitudes registradas")

if not st.session_state.polizas.empty:
    st.subheader("Histórico de pólizas")
    st.dataframe(
        st.session_state.polizas,
        use_container_width=True,
        hide_index=True
    )

    st.divider()
    st.subheader("Eliminar póliza")

    indice_eliminar = st.selectbox(
        "Selecciona la cotización",
        st.session_state.polizas.index,
        format_func=lambda x: f"Cotización {x + 1}"
    )

    if st.button("Eliminar Póliza"):
        st.session_state.polizas = (
            st.session_state.polizas
            .drop(index=indice_eliminar)
            .reset_index(drop=True)
        )
        st.success("Póliza eliminada correctamente.")
        st.rerun()
else:
    st.info("Todavía no hay pólizas registradas.")

st.caption("Life Insurance Analytics | Proyecto actuarial | MVP")
