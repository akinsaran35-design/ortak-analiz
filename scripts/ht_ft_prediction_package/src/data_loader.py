"""
Data loader for football-data.co.uk last two seasons.
Downloads and caches CSV files with HT and FT scores.
"""
import os
import pandas as pd
import requests
from pathlib import Path
from typing import List, Optional
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Season codes for football-data.co.uk (last two full/ongoing as of late 2026)
SEASON_CODES = ["2526", "2627"]  # 2025/26 and 2026/27
LEAGUE_CODES = {
    "E0": "Premier League",
    "E1": "Championship",
    "SP1": "La Liga",
    "I1": "Serie A",
    "D1": "Bundesliga",
    "F1": "Ligue 1",
    "N1": "Eredivisie",
    "P1": "Primeira Liga",
    "B1": "Belgian Pro League",
    "T1": "Super Lig",
}

BASE_URL = "https://www.football-data.co.uk/mmz4281/{season}/{league}.csv"
CACHE_DIR = Path(__file__).parent.parent / "data"


def download_season_league(season: str, league: str, force: bool = False) -> Optional[Path]:
    """Download a single season-league CSV if not cached."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{league}_{season}.csv"
    if path.exists() and not force:
        logger.info(f"Using cached {path}")
        return path
    url = BASE_URL.format(season=season, league=league)
    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        path.write_bytes(resp.content)
        logger.info(f"Downloaded {url} -> {path}")
        return path
    except Exception as e:
        logger.warning(f"Failed to download {url}: {e}")
        return None


def load_matches(seasons: List[str] = None, leagues: List[str] = None, min_matches: int = 10) -> pd.DataFrame:
    """
    Load and clean matches from last two seasons.
    Returns DataFrame with standardized columns, sorted by date.
    """
    if seasons is None:
        seasons = SEASON_CODES
    if leagues is None:
        leagues = ["E0"]  # Default to Premier League for reliability; expand as needed

    frames = []
    for season in seasons:
        for league in leagues:
            path = download_season_league(season, league)
            if path is None or not path.exists():
                continue
            try:
                df = pd.read_csv(path, encoding="utf-8", on_bad_lines="skip")
                # Standardize column names (football-data uses mixed case)
                df.columns = [c.strip() for c in df.columns]
                rename = {
                    "HomeTeam": "home",
                    "AwayTeam": "away",
                    "FTHG": "ft_hg",
                    "FTAG": "ft_ag",
                    "HTHG": "ht_hg",
                    "HTAG": "ht_ag",
                    "Date": "date",
                }
                df = df.rename(columns={k: v for k, v in rename.items() if k in df.columns})
                required = ["home", "away", "ft_hg", "ft_ag", "ht_hg", "ht_ag", "date"]
                if not all(c in df.columns for c in required):
                    logger.warning(f"Missing columns in {path}")
                    continue
                df["season"] = season
                df["league"] = league
                df["date"] = pd.to_datetime(df["date"], dayfirst=True, errors="coerce")
                # Reject corrupt rows before integer conversion (never truncate decimals).
                import numpy as np
                score_cols = ["ft_hg", "ft_ag", "ht_hg", "ht_ag"]
                for col in score_cols:
                    df[col] = pd.to_numeric(df[col], errors="coerce")
                df = df.dropna(subset=["date", "home", "away"] + score_cols).copy()
                for col in ("home", "away"):
                    df[col] = df[col].astype(str).str.strip()
                scores = df[score_cols]
                valid = (np.isfinite(scores).all(axis=1)
                         & scores.ge(0).all(axis=1)
                         & scores.le(100).all(axis=1)
                         & scores.eq(np.floor(scores)).all(axis=1)
                         & df["ft_hg"].ge(df["ht_hg"])
                         & df["ft_ag"].ge(df["ht_ag"])
                         & df["home"].ne("") & df["away"].ne("")
                         & df["home"].ne(df["away"]))
                logger.info("Rejected %d inconsistent rows in %s", int((~valid).sum()), path)
                df = df.loc[valid].copy()
                df[score_cols] = df[score_cols].astype(int)
                # Derive second half goals
                df["sh_hg"] = df["ft_hg"] - df["ht_hg"]
                df["sh_ag"] = df["ft_ag"] - df["ht_ag"]
                frames.append(df[required + ["season", "league", "sh_hg", "sh_ag"]])
            except Exception as e:
                logger.warning(f"Error processing {path}: {e}")

    if not frames:
        raise RuntimeError("No match data could be loaded. Check network or league codes.")

    matches = pd.concat(frames, ignore_index=True)
    keys = ["date", "league", "home", "away"]
    score_cols = ["ft_hg", "ft_ag", "ht_hg", "ht_ag"]
    matches = matches.drop_duplicates(subset=keys + score_cols)
    # If valid sources disagree on the score of one fixture, exclude the fixture.
    conflicts = matches.duplicated(subset=keys, keep=False)
    logger.info("Excluded %d conflicting rows", int(conflicts.sum()))
    matches = matches.loc[~conflicts].sort_values(keys, kind="mergesort").reset_index(drop=True)
    if matches.empty:
        raise RuntimeError("No valid match scores remain after quality checks.")
    logger.info(f"Loaded {len(matches)} matches from {seasons} / {leagues}")
    return matches


if __name__ == "__main__":
    df = load_matches()
    print(df.head())
    print(f"Total matches: {len(df)}")
    print(f"Date range: {df['date'].min()} to {df['date'].max()}")
