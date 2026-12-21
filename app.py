# ============================================================
# PROYECTO ACTUARIAL
# COTIZADOR DE SEGUROS DE VIDA - MVP (FLUJO EN 4 PASOS)
# ============================================================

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
st.caption("Cotizador actuarial | Flujo paso a paso")

st.divider()


# ============================================================
# 2. FUNCIONES ACTUARIALES AUXILIARES
# ============================================================

def cumpleanos_en_anio(fecha_nacimiento, anio):
    try:
        return fecha_nacimiento.replace(year=anio)
    except ValueError:
        # Tratamiento de nacimientos el 29 de febrero
        return date(anio, 2, 28)


def calcular_edad_actuarial(fecha_nacimiento, fecha_efecto):
    edad = fecha_efecto.year - fecha_nacimiento.year
    ultimo_cumpleanos = cumpleanos_en_anio(fecha_nacimiento, fecha_efecto.year)

    if ultimo_cumpleanos > fecha_efecto:
        edad -= 1

    siguiente_cumpleanos = cumpleanos_en_anio(fecha_nacimiento, fecha_efecto.year + 1)
    dias_desde = (fecha_efecto - ultimo_cumpleanos).days
    dias_hasta = (siguiente_cumpleanos - fecha_efecto).days

    # Redondeo al cumpleaños más próximo (en caso de empate se conserva la edad cumplida)
    if dias_hasta < dias_desde:
        edad += 1

    return edad


@st.cache_data
def cargar_tabla_mortalidad(archivo_excel):
    """
    Lee el Anexo 1.2 (PASEM2019_General_2ndo.orden) del Excel de la Resolución de 17/12/2020.
    Los datos están en tanto por mil (‰) y se convierten a tanto por uno.
    """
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

        # Prima natural anual (riesgo del año t)
        if tipo_de_pago == "Prepagable":
            p_nat = capital * qx * v
            va_renta = t_px * (v ** t)
        else:
            p_nat = capital * qx
            va_renta = t_px * (v ** (t + 1))

        # Valor actual actuarial de la prestación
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


# ============================================================
# 3. ALMACENAMIENTO EN SESION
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
    "modalidad_pago",
    "tipo_de_pago"
]

if "polizas" not in st.session_state:
    st.session_state.polizas = pd.DataFrame(columns=columnas)

if "tabla_mortalidad" not in st.session_state:
    st.session_state.tabla_mortalidad = None


# ============================================================
# PASO 1: PEDIR DATOS BIOMETRICOS Y DEL SEGURO + GUARDAR
# ============================================================

st.header("Paso 1: Datos biométricos y del seguro")

with st.form("formulario_biometrico"):
    st.subheader("01. Datos biométricos del asegurado")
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
            "Duración del seguro (años)",
            list(range(1, 71)),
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
        modalidad_pago = st.selectbox("Modalidad de pago", ["Anual", "Mensual"])

    tipo_de_pago = st.selectbox("Tipo de Pago", ["Prepagable", "Postpagable"])

    edad_actuarial = calcular_edad_actuarial(fecha_nacimiento, fecha_efecto)

    st.divider()
    col9, col10, col11 = st.columns(3)
    col9.metric("Edad actuarial", f"{edad_actuarial} años")
    col10.metric("Edad Cobertura", f"{edad_cobertura} años")
    col11.metric("Duración", f"{duracion} años")

    enviar = st.form_submit_button(
        "Guardar póliza",
        type="primary",
        use_container_width=True
    )

# Validación y guardado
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
        st.success("Póliza guardada correctamente.")


# ============================================================
# PASO 2: VER Y GESTIONAR POLIZAS GUARDADAS
# ============================================================

st.divider()
st.header("Paso 2: Pólizas guardadas")

if not st.session_state.polizas.empty:
    st.dataframe(
        st.session_state.polizas,
        use_container_width=True,
        hide_index=True
    )

    col_del1, col_del2 = st.columns([3, 1])
    with col_del1:
        indice_eliminar = st.selectbox(
            "Selecciona una póliza para eliminar",
            st.session_state.polizas.index,
            format_func=lambda x: f"Póliza {x + 1} - {st.session_state.polizas.loc[x, 'sexo']}, {st.session_state.polizas.loc[x, 'edad_actuarial']} años"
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
    st.info("Todavía no hay pólizas guardadas. Completa el Paso 1 para continuar.")


# ============================================================
# PASO 3: SUBIR TABLA DE MORTALIDAD
# ============================================================

st.divider()
st.header("Paso 3: Subir tablas de mortalidad")

archivo_subido = st.file_uploader(
    "Sube el archivo Excel de tablas de mortalidad (PASEM2019)",
    type=["xlsx", "xls"]
)

if archivo_subido is not None:
    try:
        st.session_state.tabla_mortalidad = cargar_tabla_mortalidad(archivo_subido)
        st.success("Tabla de mortalidad cargada correctamente.")
        with st.expander("Vista previa de la tabla cargada"):
            st.dataframe(
                st.session_state.tabla_mortalidad[["qx_Mujeres_1000", "qx_Hombres_1000"]].head(15)
            )
    except Exception as e:
        st.error(f"Error al leer el archivo Excel: {e}")


# ============================================================
# PASO 4: CALCULO DE PRIMAS Y GRAFICAS
# ============================================================

st.divider()
st.header("Paso 4: Cálculo de prima natural y prima nivelada")

if st.session_state.polizas.empty:
    st.warning("Primero guarda al menos una póliza en el Paso 1.")
elif st.session_state.tabla_mortalidad is None:
    st.warning("Sube el archivo Excel de mortalidad en el Paso 3 para poder calcular.")
else:
    col_c1, col_c2 = st.columns(2)
    with col_c1:
        indice_calcular = st.selectbox(
            "Selecciona la póliza a tarificar",
            st.session_state.polizas.index,
            format_func=lambda x: (
                f"Póliza {x + 1} | {st.session_state.polizas.loc[x, 'producto']} | "
                f"{st.session_state.polizas.loc[x, 'sexo']} | "
                f"{st.session_state.polizas.loc[x, 'edad_actuarial']} años | "
                f"{st.session_state.polizas.loc[x, 'capital_asegurado']:,.0f} €"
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

        m1, m2, m3 = st.columns(3)
        m1.metric(
            f"Prima Nivelada ({etiqueta_modal})",
            f"{prima_niv_anual / factor_modal:,.2f} €"
        )
        m2.metric(
            f"Prima Natural Año 1 ({etiqueta_modal})",
            f"{df_evolucion.loc[0, 'Prima Natural (€)'] / factor_modal:,.2f} €"
        )
        m3.metric("Prima Única Neta", f"{prima_unica:,.2f} €")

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
            label="Excedente (reserva)"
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
            f"Póliza {indice_calcular + 1}: Prima Natural vs Nivelada ({etiqueta_modal.capitalize()}) | "
            f"{poliza['sexo']}, {poliza['edad_actuarial']} años, i={interes_tecnico_pct:.2f}%"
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

st.caption("Life Insurance Analytics | Proyecto actuarial | MVP")
