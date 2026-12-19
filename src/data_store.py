from pathlib import Path
import pandas as pd

from src.config import MOVIES_CSV_PATH


class DataStore:

    def __init__(self, path: Path = MOVIES_CSV_PATH):
        self.path = path

    def save(self, df: pd.DataFrame) -> None:
        """Saves the movie DataFrame to a CSV file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(self.path, index=False, encoding="utf-8-sig")
        print(f"✔ {len(df)} movies saved to {self.path}.")

    def load(self) -> pd.DataFrame:
        """Loads the movie DataFrame from a CSV file."""
        if not self.path.exists():
            raise FileNotFoundError(f"File not found: {self.path}")

        df = pd.read_csv(self.path, encoding="utf-8-sig")
        df["imdb_score"] = pd.to_numeric(df["imdb_score"], errors="coerce")
        df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
        print(f"✔ {len(df)} movies loaded from {self.path}.")
        return df
