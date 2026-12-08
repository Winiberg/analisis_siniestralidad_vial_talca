import os
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.cluster import KMeans

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")


def normalizar_interseccion(df):
    c1 = df["Calle_Uno"].fillna("").astype(str).str.strip()
    c2 = df["Calle_Dos"].fillna("").astype(str).str.strip()
    tiene_cruce = (c2 != "") & (c2.str.upper() != "NAN") & (c2 != "0")
    return [
        " & ".join(sorted([a, b])) if ok else a
        for a, b, ok in zip(c1, c2, tiene_cruce)
    ]


def main():
    df = pd.read_csv(os.path.join(DATA_DIR, "talca_con_clusters.csv"), low_memory=False)
    K_OPT = 4

    # 1. Persistencia Espacial Intertemporal (2020-2022 -> 2025) con Línea Base
    train = df[df["AÑO"].isin([2020, 2021, 2022])].copy()
    test = df[df["AÑO"] == 2025].copy()

    X_tr = train[["UTM_X", "UTM_Y"]].values
    X_te = test[["UTM_X", "UTM_Y"]].values
    isa_te = test["PUNTAJE_SEVERIDAD"].values

    km_hist = KMeans(n_clusters=K_OPT, random_state=42, n_init=20).fit(X_tr)
    dist_hist = np.linalg.norm(X_te[:, None, :] - km_hist.cluster_centers_[None, :, :], axis=2).min(axis=1)

    km_oraculo = KMeans(n_clusters=K_OPT, random_state=42, n_init=20).fit(X_te)
    dist_oraculo = np.linalg.norm(X_te[:, None, :] - km_oraculo.cluster_centers_[None, :, :], axis=2).min(axis=1)

    rng = np.random.default_rng(42)
    radios = [650, 850, 1000, 1200]
    filas_temp = []

    for r in radios:
        cap_sin = (dist_hist <= r).mean() * 100
        cap_isa = (isa_te[dist_hist <= r].sum() / isa_te.sum()) * 100
        cap_oraculo = (dist_oraculo <= r).mean() * 100

        nulos = []
        for _ in range(300):
            c_azar = X_tr[rng.choice(len(X_tr), K_OPT, replace=False)]
            d_azar = np.linalg.norm(X_te[:, None, :] - c_azar[None, :, :], axis=2).min(axis=1)
            nulos.append((d_azar <= r).mean() * 100)

        filas_temp.append({
            "Radio_Cobertura_m": r,
            "Siniestros_2025_Capturados_%": round(cap_sin, 1),
            "ISA_2025_Capturado_%": round(cap_isa, 1),
            "Linea_Base_Azar_Media_%": round(float(np.mean(nulos)), 1),
            "Linea_Base_Azar_P95_%": round(float(np.percentile(nulos, 95)), 1),
            "Cota_Superior_2025_%": round(cap_oraculo, 1),
        })

    df_temp = pd.DataFrame(filas_temp)
    df_temp.to_csv(os.path.join(DATA_DIR, "validacion_temporal_2025.csv"), index=False)

    # 2. Sensibilidad de Ponderadores ISA en las 4 Macrozonas
    df["ISA_Base_10_5_3_1"] = df["PUNTAJE_SEVERIDAD"]
    df["ISA_Severo_20_10_3_1"] = 20 * df["FALLECIDOS"] + 10 * df["GRAVES"] + 3 * df["MENOS_GRAV"] + 1 * df["LEVES"]
    df["ISA_Ampliado_12_6_3_1"] = 12 * df["FALLECIDOS"] + 6 * df["GRAVES"] + 3 * df["MENOS_GRAV"] + 1 * df["LEVES"]
    df["Frecuencia_1_1_1_1"] = 1

    agg_sens = df.groupby("NOMBRE_ZONA", as_index=False).agg(
        ISA_Base=("ISA_Base_10_5_3_1", "sum"),
        ISA_Severo=("ISA_Severo_20_10_3_1", "sum"),
        ISA_Ampliado=("ISA_Ampliado_12_6_3_1", "sum"),
        Frecuencia=("Frecuencia_1_1_1_1", "sum"),
    )

    agg_sens["Rank_Base_10_5_3_1"] = agg_sens["ISA_Base"].rank(ascending=False, method="min").astype(int)
    agg_sens["Rank_Severo_20_10_3_1"] = agg_sens["ISA_Severo"].rank(ascending=False, method="min").astype(int)
    agg_sens["Rank_Ampliado_12_6_3_1"] = agg_sens["ISA_Ampliado"].rank(ascending=False, method="min").astype(int)
    agg_sens["Rank_Frecuencia_Pura"] = agg_sens["Frecuencia"].rank(ascending=False, method="min").astype(int)
    agg_sens = agg_sens.sort_values("Rank_Base_10_5_3_1")
    agg_sens.to_csv(os.path.join(DATA_DIR, "sensibilidad_pesos_isa.csv"), index=False)

    rho_sev, _ = spearmanr(agg_sens["Rank_Base_10_5_3_1"], agg_sens["Rank_Severo_20_10_3_1"])
    rho_freq, _ = spearmanr(agg_sens["Rank_Base_10_5_3_1"], agg_sens["Rank_Frecuencia_Pura"])
    print(f"Spearman Severo: {rho_sev:.4f} | Spearman Frecuencia: {rho_freq:.4f}")

    # 3. Ranking de Intersecciones Normalizado (sin duplicados invertidos)
    df["INTERSECCION"] = normalizar_interseccion(df)
    top_inter = (
        df.groupby(["INTERSECCION", "NOMBRE_ZONA"], as_index=False)
        .agg(
            Siniestros=("INTERSECCION", "size"),
            Fallecidos=("FALLECIDOS", "sum"),
            Graves=("GRAVES", "sum"),
            Severidad_ISA=("PUNTAJE_SEVERIDAD", "sum"),
        )
        .sort_values(by=["Severidad_ISA", "Siniestros"], ascending=False)
        .reset_index(drop=True)
    )
    top_inter.insert(0, "Ranking", range(1, len(top_inter) + 1))
    top_inter.to_csv(os.path.join(DATA_DIR, "top_intersecciones_talca.csv"), index=False)
    print("Validación temporal, sensibilidad e intersecciones actualizadas con éxito.")


if __name__ == "__main__":
    main()