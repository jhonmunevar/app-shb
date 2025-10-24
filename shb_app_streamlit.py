import os
import json
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Smart Health Billing — Demo", layout="wide")
# === LOGO Y ENCABEZADO ===
from PIL import Image

# Carga el logo (debe estar en la misma carpeta o en /assets/)
logo_path = "assets/logo-smart-health-billing.png"  # Ajusta la ruta si lo tienes en otra carpeta
if os.path.exists(logo_path):
    logo = Image.open(logo_path)
    col_logo, col_title = st.columns([1, 4])
    with col_logo:
        st.image(logo, width=100)
    with col_title:
        st.markdown("""
            <h1 style='font-size: 32px; color: #1E3A8A; margin-bottom: 0;'>Smart Health Billing</h1>
            <p style='color: #047857; font-weight: 500; margin-top: -8px;'>Automatización y facturación clínica inteligente</p>
        """, unsafe_allow_html=True)
else:
    st.title("Smart Health Billing — Demo")

@st.cache_data
def load_data():
    # Intenta cargar el CSV generado por el notebook
    candidates = [
        "facturacion_interna_gold_comp.csv",        # nombre del demo 500
        "facturacion_interna_gold_aut.csv",         # versiones previas
        "facturacion_interna_gold.csv"
    ]
    for path in candidates:
        if os.path.exists(path):
            df = pd.read_csv(path)
            break
    else:
        st.error("No se encontró un CSV generado por el demo. Exporta el CSV desde el notebook y colócalo junto a este .py")
        st.stop()

    # Parseos y tipos
    # fecha_hora si existe
    if "fecha_hora" in df.columns:
        df["fecha_hora"] = pd.to_datetime(df["fecha_hora"], errors="coerce")
        df["fecha"] = df["fecha_hora"].dt.date
    elif "fecha" in df.columns:
        df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce").dt.date

    # Normaliza autorizado
    if "autorizado" in df.columns:
        df["autorizado"] = df["autorizado"].fillna("N/A").astype(str)
    else:
        df["autorizado"] = "N/A"

    # Normaliza requiere_autorizacion
    if "requiere_autorizacion" in df.columns:
        # Convierte cualquier cosa "truthy" a bool estricto
        df["requiere_autorizacion"] = df["requiere_autorizacion"].astype(str).str.lower().isin(["true", "1", "sí", "si"])
    else:
        df["requiere_autorizacion"] = False

    # Asegura numéricos
    for col in ["valor_base_evento", "valor_final_evento", "uplift_abs", "uplift_pct", "cantidad", "valor_unitario"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Completa columnas clave
    for col in ["tipo_servicio", "eps", "contrato", "cups", "cums"]:
        if col not in df.columns:
            df[col] = np.nan

    return df

df = load_data()

# ===== Sidebar filtros =====
st.sidebar.header("Filtros")

# EPS
eps_opts = sorted([x for x in df["eps"].dropna().astype(str).unique()])
eps_sel = st.sidebar.multiselect("EPS", eps_opts, default=eps_opts or None)

# Tipo de servicio
tipo_opts = sorted([x for x in df["tipo_servicio"].dropna().astype(str).unique()])
tipo_sel = st.sidebar.multiselect("Tipo de servicio", tipo_opts, default=tipo_opts or None)

# Autorizado (arreglo del error aquí)
order_map = {"Sí": 0, "No": 1, "N/A": 2}
aut_opts = sorted(df["autorizado"].fillna("N/A").astype(str).unique(), key=lambda x: order_map.get(x, 99))
aut_sel = st.sidebar.multiselect("Autorizado", aut_opts, default=aut_opts)

# Rango de fechas (si hay fecha)
if "fecha" in df.columns and df["fecha"].notna().any():
    min_f = df["fecha"].min()
    max_f = df["fecha"].max()
    f_ini, f_fin = st.sidebar.date_input("Rango de fechas", (min_f, max_f))
else:
    f_ini = f_fin = None

# Aplicar filtros
f = df.copy()
if eps_sel:
    f = f[f["eps"].astype(str).isin(eps_sel)]
if tipo_sel:
    f = f[f["tipo_servicio"].astype(str).isin(tipo_sel)]
if aut_sel:
    f = f[f["autorizado"].astype(str).isin(aut_sel)]
if f_ini and f_fin and "fecha" in f.columns:
    f = f[(f["fecha"] >= f_ini) & (f["fecha"] <= f_fin)]

# ===== Encabezado =====
st.title("Smart Health Billing — Demo (Base vs Final)")

st.caption(
    "Comparativa del **valor base** vs **valor final facturado** por evento. "
    "Se respetan autorizaciones y se elige el mejor escenario permitido por contrato."
)

# ===== KPIs =====
col1, col2, col3, col4 = st.columns(4)
base_total = float(f["valor_base_evento"].sum()) if "valor_base_evento" in f.columns else 0.0
final_total = float(f["valor_final_evento"].sum()) if "valor_final_evento" in f.columns else 0.0
uplift_total = final_total - base_total
uplift_pct_global = (final_total / base_total - 1) * 100 if base_total > 0 else 0

with col1:
    st.metric("Eventos", f"{len(f):,}")
with col2:
    st.metric("Valor base total", f"$ {int(base_total):,}")
with col3:
    st.metric("Valor final total", f"$ {int(final_total):,}")
with col4:
    st.metric("Uplift total", f"$ {int(uplift_total):,}", f"{uplift_pct_global:.1f}%")

st.divider()

# ===== Gráfico: Dispersión Base vs Final =====
if {"valor_base_evento", "valor_final_evento"}.issubset(f.columns):
    sample = f.sample(min(3000, len(f)), random_state=1) if len(f) > 3000 else f
    fig_scatter = px.scatter(
        sample,
        x="valor_base_evento",
        y="valor_final_evento",
        color="tipo_servicio",
        hover_data=["id_evento", "cups", "cums", "autorizado"] if {"id_evento"}.issubset(sample.columns) else None,
        title="Base vs Final por evento"
    )
    st.plotly_chart(fig_scatter, use_container_width=True)
else:
    st.info("No hay columnas de valor base/final para graficar.")

# ===== Gráfico: Histograma uplift % =====
if "uplift_pct" in f.columns and f["uplift_pct"].notna().any():
    ev = f[f["uplift_pct"].notna()].copy()
    ev = ev[(ev["uplift_pct"] > -50) & (ev["uplift_pct"] < 200)]
    fig_hist = px.histogram(ev, x="uplift_pct", nbins=40, title="Distribución de uplift % por evento")
    fig_hist.update_layout(xaxis_title="Uplift %", yaxis_title="Eventos")
    st.plotly_chart(fig_hist, use_container_width=True)

# ===== Barras por EPS =====
if {"eps", "uplift_abs", "valor_final_evento"}.issubset(f.columns):
    kpi_eps = f.groupby("eps").agg(
        uplift_total=("uplift_abs", "sum"),
        valor_final=("valor_final_evento", "sum")
    ).reset_index()
    fig_eps = px.bar(kpi_eps, x="eps", y=["uplift_total", "valor_final"], barmode="group",
                     title="Uplift total y Valor final por EPS")
    st.plotly_chart(fig_eps, use_container_width=True)

# ===== Barras por tipo de servicio =====
if {"tipo_servicio", "uplift_pct"}.issubset(f.columns):
    kpi_tipo = f.groupby("tipo_servicio")["uplift_pct"].mean().reset_index().dropna()
    fig_tipo = px.bar(kpi_tipo, x="tipo_servicio", y="uplift_pct", title="Uplift % promedio por tipo de servicio")
    fig_tipo.update_layout(yaxis_title="Uplift % promedio")
    st.plotly_chart(fig_tipo, use_container_width=True)

# ===== Tabla de eventos (muestra) =====
st.subheader("Eventos (muestra)")
cols_show = [c for c in ["fecha_hora","id_evento","id_paciente","paciente","eps","tipo_servicio","cups","cums",
                         "valor_base_evento","valor_final_evento","uplift_abs","uplift_pct","requiere_autorizacion","autorizado"]
             if c in f.columns]
st.dataframe(f[cols_show].head(200))

# ===== Alertas =====
st.subheader("Alertas (si tu dataset las trae)")
if "tipo" in f.columns:
    # Ya es un DF de alertas (si cargaste df_alertas). Si no, ignora.
    pass
else:
    # Intentamos construir alertas simples desde f
    alertas = []
    if {"tipo_servicio", "cums"}.issubset(f.columns):
        for _, r in f[(f["tipo_servicio"]=="Medicamento") & (f["cums"].isna())].head(100).iterrows():
            alertas.append({"tipo":"SIN_CUMS","id_evento":r.get("id_evento"),"id_paciente":r.get("id_paciente"),"detalle":r.get("descripcion")})
    if {"tipo_servicio", "cups"}.issubset(f.columns):
        for _, r in f[(f["tipo_servicio"].isin(["Procedimiento","Quirúrgico"])) & (f["cups"].isna())].head(100).iterrows():
            alertas.append({"tipo":"SIN_CUPS","id_evento":r.get("id_evento"),"id_paciente":r.get("id_paciente"),"detalle":r.get("descripcion")})
    if {"valor_base_evento"}.issubset(f.columns):
        for _, r in f[f["valor_base_evento"].isna()].head(100).iterrows():
            ref = r.get("cups") or r.get("cums") or r.get("cod_interno")
            alertas.append({"tipo":"SIN_TARIFA","id_evento":r.get("id_evento"),"id_paciente":r.get("id_paciente"),"detalle":f"{r.get('contrato')} - {ref}"})
    if {"valor_final_evento"}.issubset(f.columns):
        p5, p95 = f["valor_final_evento"].quantile([0.05, 0.95])
        for _, r in f.head(1000).iterrows():
            v = r.get("valor_final_evento")
            if pd.notna(v):
                if v < p5:
                    alertas.append({"tipo":"GLOSA_POTENCIAL","id_evento":r.get("id_evento"),"id_paciente":r.get("id_paciente"),"detalle":"Valor bajo (p5)"})
                elif v > p95:
                    alertas.append({"tipo":"GLOSA_POTENCIAL","id_evento":r.get("id_evento"),"id_paciente":r.get("id_paciente"),"detalle":"Valor alto (p95)"})
    if {"requiere_autorizacion","autorizado"}.issubset(f.columns):
        for _, r in f[(f["requiere_autorizacion"]==True) & (f["autorizado"]=="No")].head(200).iterrows():
            alertas.append({"tipo":"NO_AUTORIZADO","id_evento":r.get("id_evento"),"id_paciente":r.get("id_paciente"),"detalle":r.get("descripcion")})

    if len(alertas)==0:
        st.success("Sin alertas para los filtros actuales.")
    else:
        alertas_df = pd.DataFrame(alertas)
        st.dataframe(alertas_df)

st.caption("© Smart Health Billing — Demo")
st.markdown("""
    <style>
        [data-testid="stAppViewContainer"]::before {
            content: "";
            position: fixed;
            top: 50px;
            right: 20px;
            width: 80px;
            height: 80px;
            background: url('https://raw.githubusercontent.com/jhonmunevar/smart-health-billing/main/assets/logo-smart-health-billing.png') no-repeat center center;
            background-size: contain;
            opacity: 0.95;
            z-index: 9999;
        }
    </style>
""", unsafe_allow_html=True)
