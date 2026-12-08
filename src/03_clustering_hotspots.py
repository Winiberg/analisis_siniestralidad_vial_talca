import os
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")


def latlon_a_utm19s(lat, lon):
    """Proyección cartográfica exacta WGS84 a UTM Zona 19 Sur (EPSG:32719) en metros."""
    a = 6378137.0
    f = 1 / 298.257223563
    e2 = 2 * f - f**2
    e_prime2 = e2 / (1 - e2)
    k0 = 0.9996
    lon0 = np.radians(-69.0)  # Meridiano central Zona 19

    lat_rad = np.radians(lat)
    lon_rad = np.radians(lon)

    N = a / np.sqrt(1 - e2 * np.sin(lat_rad) ** 2)
    T = np.tan(lat_rad) ** 2
    C = e_prime2 * np.cos(lat_rad) ** 2
    A = np.cos(lat_rad) * (lon_rad - lon0)

    M = a * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * lat_rad
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * np.sin(2 * lat_rad)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * np.sin(4 * lat_rad)
        - (35 * e2**3 / 3072) * np.sin(6 * lat_rad)
    )

    utm_x = 500000.0 + k0 * N * (
        A
        + (1 - T + C) * A**3 / 6
        + (5 - 18 * T + T**2 + 72 * C - 58 * e_prime2) * A**5 / 120
    )

    utm_y = 10000000.0 + k0 * (
        M
        + N
        * np.tan(lat_rad)
        * (
            A**2 / 2
            + (5 - T + 9 * C + 4 * C**2) * A**4 / 24
            + (61 - 58 * T + T**2 + 600 * C - 330 * e_prime2) * A**6 / 720
        )
    )
    return utm_x, utm_y


def etiquetar_macrozonas_cardinales(df_centroides):
    """
    Asigna etiquetas geográficas objetivas a los K=4 centroides según su posición
    relativa en coordenadas UTM 19S (Norte, Centro/Pericentro, Suroriente y Surponiente).
    """
    nombres = {}
    usados = set()

    # 1. El centroide más al norte (mayor UTM_Y)
    idx_norte = df_centroides["UTM_Y_CENTRO"].idxmax()
    nombres[idx_norte] = "Macrozona Norte / Acceso Lircay"
    usados.add(idx_norte)

    # 2. Entre los restantes, el más al este (mayor UTM_X) -> Suroriente / Las Rastras
    restantes = df_centroides.drop(index=list(usados))
    idx_oriente = restantes["UTM_X_CENTRO"].idxmax()
    nombres[idx_oriente] = "Macrozona Suroriente / Las Rastras"
    usados.add(idx_oriente)

    # 3. Entre los 2 restantes, el más al sur (menor UTM_Y) -> Surponiente / Av. Colín
    restantes = df_centroides.drop(index=list(usados))
    idx_surponiente = restantes["UTM_Y_CENTRO"].idxmin()
    nombres[idx_surponiente] = "Macrozona Surponiente / Av. Colín"
    usados.add(idx_surponiente)

    # 4. El centroide restante corresponde al eje céntrico consolidado
    restantes = df_centroides.drop(index=list(usados))
    idx_centro = restantes.index[0]
    nombres[idx_centro] = "Macrozona Centro / Casco Histórico"

    return df_centroides.index.map(nombres)


def main():
    ruta_entrada = os.path.join(DATA_DIR, "talca_limpio_final.csv")
    df = pd.read_csv(ruta_entrada, low_memory=False)

    # Proyección métrica UTM 19S
    utm_x, utm_y = latlon_a_utm19s(df["Latitud"].values, df["longitud"].values)
    df["UTM_X"] = utm_x
    df["UTM_Y"] = utm_y

    # Agrupamiento K-Means con K = 4 (óptimo estadístico en UTM 19S)
    K_OPTIMO = 4
    X_utm = df[["UTM_X", "UTM_Y"]].values
    modelo = KMeans(n_clusters=K_OPTIMO, random_state=42, n_init=20)
    df["CLUSTER_ID"] = modelo.fit_predict(X_utm)

    # Calcular métricas y distancias al centroide asignado
    centroides_utm = modelo.cluster_centers_
    distancias_m = np.linalg.norm(X_utm - centroides_utm[df["CLUSTER_ID"].values], axis=1)
    df["DISTANCIA_CENTROIDE_M"] = distancias_m

    resumen = (
        df.groupby("CLUSTER_ID", as_index=False)
        .agg(
            LATITUD_CENTRO=("Latitud", "mean"),
            LONGITUD_CENTRO=("longitud", "mean"),
            UTM_X_CENTRO=("UTM_X", "mean"),
            UTM_Y_CENTRO=("UTM_Y", "mean"),
            RADIO_MEDIANO_M=("DISTANCIA_CENTROIDE_M", "median"),
            RADIO_P90_M=("DISTANCIA_CENTROIDE_M", lambda s: np.percentile(s, 90)),
            TOTAL_SINIESTROS=("CLUSTER_ID", "size"),
            TOTAL_FALLECIDOS=("FALLECIDOS", "sum"),
            TOTAL_GRAVES=("GRAVES", "sum"),
            TOTAL_MENOS_GRAV=("MENOS_GRAV", "sum"),
            TOTAL_LEVES=("LEVES", "sum"),
            TOTAL_LESI=("TOTAL_LESI", "sum"),
            SEVERIDAD_ACUMULADA=("PUNTAJE_SEVERIDAD", "sum"),
        )
    )

    resumen["NOMBRE_ZONA"] = etiquetar_macrozonas_cardinales(resumen)
    resumen = resumen.sort_values(
        by=["SEVERIDAD_ACUMULADA", "TOTAL_SINIESTROS"], ascending=False
    ).reset_index(drop=True)
    resumen["RANKING_SEVERIDAD"] = range(1, len(resumen) + 1)

    # Unir etiquetas y ranking al dataset principal
    mapa_zona = resumen.set_index("CLUSTER_ID")["NOMBRE_ZONA"].to_dict()
    mapa_rank = resumen.set_index("CLUSTER_ID")["RANKING_SEVERIDAD"].to_dict()
    df["NOMBRE_ZONA"] = df["CLUSTER_ID"].map(mapa_zona)
    df["RANKING_SEVERIDAD"] = df["CLUSTER_ID"].map(mapa_rank)

    df.to_csv(os.path.join(DATA_DIR, "talca_con_clusters.csv"), index=False)
    resumen.to_csv(os.path.join(DATA_DIR, "hotspots_centroides.csv"), index=False)

    print("Partición K=4 generada con éxito:")
    print(resumen[["RANKING_SEVERIDAD", "NOMBRE_ZONA", "TOTAL_SINIESTROS", "SEVERIDAD_ACUMULADA", "RADIO_MEDIANO_M"]])


if __name__ == "__main__":
    main()