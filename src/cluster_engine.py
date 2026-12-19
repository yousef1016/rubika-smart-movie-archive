import pandas as pd
import matplotlib.pyplot as plt
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from src.config import CLUSTER_PLOT_PATH, MASTERPIECE_MIN_SCORE
from src.crawler import Movie


class ClusterEngine:

    def __init__(self, n_clusters: int = 3):
        self.n_clusters = n_clusters
        self.label_map: dict = {}
        self._scaler = StandardScaler()
        self._model = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)

    # ─── Clustering ──────────────────────────────────────────────────

    def fit(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()

        # Keep only rows that have both IMDb score and release year
        valid = df.dropna(subset=["imdb_score", "year"])

        if len(valid) < self.n_clusters:
            raise ValueError("Not enough valid data for clustering.")

        # Normalize features
        X = self._scaler.fit_transform(valid[["imdb_score", "year"]])

        # Run K-Means clustering
        labels = self._model.fit_predict(X)
        df.loc[valid.index, "cluster_label"] = labels

        # Rank clusters by average IMDb score
        means = (
            df.groupby("cluster_label")["imdb_score"]
            .mean()
            .sort_values(ascending=False)
        )
        self.label_map = {
            int(means.index[0]): "masterpiece",
            int(means.index[1]): "average",
            int(means.index[2]): "weak",
        }
        df["cluster_name"] = df["cluster_label"].map(self.label_map)
        return df

    # ─── Masterpiece Selection ───────────────────────────────────────

    def get_masterpieces(
        self,
        df: pd.DataFrame,
        min_score: float = MASTERPIECE_MIN_SCORE,
    ) -> list:
        mask = (df["cluster_name"] == "masterpiece") & (
            df["imdb_score"] >= min_score
        )
        top = df[mask].sort_values("imdb_score", ascending=False)
        return [
            Movie(
                title=row["title"],
                year=row["year"],
                imdb_score=row["imdb_score"],
                genre=row.get("genre"),
                post_url=row["post_url"],
                scraped_at=row["scraped_at"],
                cluster_label=int(row["cluster_label"]),
                cluster_name=row["cluster_name"],
            )
            for _, row in top.iterrows()
        ]

    # ─── Visualization ───────────────────────────────────────────────

    def plot_clusters(self, df: pd.DataFrame, show: bool = True) -> None:
        fig, axes = plt.subplots(1, 2, figsize=(14, 5))
        fig.suptitle("Movie Cluster Analysis", fontsize=14, fontweight="bold")

        color_map = {
            "masterpiece": "#1D9E75",
            "average": "#378ADD",
            "weak": "#E24B4A",
        }

        # Plot 1 — Scatter: IMDb Score vs. Year
        ax1 = axes[0]
        for cluster_name, group in df.groupby("cluster_name"):
            ax1.scatter(
                group["year"],
                group["imdb_score"],
                label=cluster_name,
                color=color_map.get(cluster_name, "gray"),
                alpha=0.7,
                edgecolors="none",
                s=60,
            )
        ax1.set_xlabel("Year")
        ax1.set_ylabel("IMDb Score")
        ax1.set_title("Films by Cluster")
        ax1.legend()
        ax1.grid(True, linestyle="--", alpha=0.4)

        # Plot 2 — Film count per cluster
        ax2 = axes[1]
        counts = df["cluster_name"].value_counts()
        bar_colors = [color_map.get(name, "gray") for name in counts.index]
        counts.plot(kind="barh", ax=ax2, color=bar_colors, edgecolor="none")
        ax2.set_xlabel("Number of Films")
        ax2.set_title("Films per Cluster")
        ax2.invert_yaxis()
        ax2.grid(True, axis="x", linestyle="--", alpha=0.4)

        CLUSTER_PLOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        plt.tight_layout()
        plt.savefig(CLUSTER_PLOT_PATH, dpi=150, bbox_inches="tight")
        if show:
            plt.show(block=False)
            plt.pause(2)
        plt.close()
        print(f"✔ Graph saved to {CLUSTER_PLOT_PATH}.")
