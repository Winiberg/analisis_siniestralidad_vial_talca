import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.spatial import ConvexHull
from sklearn.cluster import KMeans

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")


def main():
    df = pd.read_csv(os.path.join(DATA_DIR, "talca_con_clusters.csv"), low_memory=False)
    X_utm = df[["UTM_X", "UTM_Y"]].values
    coords_latlon = df[["longitud", "Latitud"]].values

    candidatos = [3, 4, 5, 7]
    paleta = ["#D32F2F", "#1565C0", "#2E7D32", "#E65100", "#6A1B9A", "#00838F", "#455A64"]

    fig, axes = plt.subplots(2, 2, figsize=(13, 10))
    axes = axes.flatten()

    for ax, k in zip(axes, candidatos):
        if k == 4:
            labels = df["CLUSTER_ID"].values
        else:
            labels = KMeans(n_clusters=k, random_state=42, n_init=20).fit_predict(X_utm)

        for cid in range(k):
            mask = labels == cid
            pts = coords_latlon[mask]
            color = paleta[cid % len(paleta)]
            ax.scatter(pts[:, 0], pts[:, 1], s=6, alpha=0.35, color=color)

            if len(pts) >= 3:
                hull = ConvexHull(pts)
                hull_pts = np.append(hull.vertices, hull.vertices[0])
                ax.plot(pts[hull_pts, 0], pts[hull_pts, 1], color=color, linewidth=1.6)
                ax.fill(pts[hull_pts, 0], pts[hull_pts, 1], color=color, alpha=0.08)

        titulo = f"K = {k} (Seleccionado — Óptimo Estadístico)" if k == 4 else f"K = {k} (Alternativa evaluada)"
        ax.set_title(titulo, fontweight="bold" if k == 4 else "normal")
        ax.set_xlabel("Longitud")
        ax.set_ylabel("Latitud")
        ax.grid(alpha=0.25)

    plt.tight_layout()
    plt.savefig(os.path.join(DATA_DIR, "exploracion_visual_clusters.png"), dpi=200)
    plt.close()
    print("Figura 2 (exploracion_visual_clusters.png) regenerada en UTM 19S destacando K=4.")


if __name__ == "__main__":
    main()