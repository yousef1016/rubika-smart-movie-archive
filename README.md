# 🎬 Rubika Smart Movie Archive

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Selenium](https://img.shields.io/badge/Selenium-4.x-43B02A?logo=selenium&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-KMeans-F7931E?logo=scikit-learn&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/GUI-CustomTkinter-1F6AA5)
![License](https://img.shields.io/badge/License-MIT-green)

**Rubika Smart Movie Archive** is a modular Python desktop application that automates movie discovery from Rubika channels, applies **K-Means clustering** to identify top-rated "masterpiece" films, visualizes the results, and broadcasts curated Persian movie recommendations to selected contacts or your contact list.

---

## ✨ Key Features

- **Automated Channel Crawler (`Selenium` + `BeautifulSoup`)**: Scrolls through Rubika movie channels, parses captions (title, release year, IMDb score, genre, post URL), filters malformed posts, and deduplicates entries in real time.
- **Unsupervised ML Clustering (`scikit-learn`)**: Standardizes movie features (`imdb_score`, `year`) with `StandardScaler` and groups films into **Masterpiece**, **Average**, and **Weak** tiers via `KMeans`.
- **Visual Analytics (`Matplotlib`)**: Generates a side-by-side scatter plot (IMDb Score vs. Release Year) and cluster distribution bar chart.
- **Persistent Browser Sessions**: Reuses a local Chrome profile so you only authenticate once via OTP.
- **Automated Broadcaster**: Formats a clean Persian recommendation list and sends it either to a comma-separated list of Rubika IDs or across all valid contacts, with full delivery logging.
- **Modern Desktop GUI (`CustomTkinter`)**: Dark-mode interface with non-blocking background threads, a thread-safe live console, an offline CSV mode, and a **Data Health Dashboard**.

---

## 📊 Sample Output

Running the clustering pipeline generates `output/cluster_analysis.png`:

![Movie Cluster Analysis](assets/cluster_analysis.png)

---

## 🏗️ Architecture

```mermaid
flowchart LR
    A[CustomTkinter GUI\nsrc/gui.py] --> B[SessionManager\nsrc/session_manager.py]
    B --> C[RubikaCrawler\nsrc/crawler.py]
    C --> D[DataStore CSV\nsrc/data_store.py]
    D --> E[ClusterEngine\nsrc/cluster_engine.py]
    E --> F[Cluster Plot\noutput/cluster_analysis.png]
    E --> G[Broadcaster\nsrc/broadcaster.py]
    B --> G
```

---

## 📁 Project Structure

```text
rubika-smart-movie-archive/
├── main.py                    # Application entry point
├── requirements.txt           # Python dependencies
├── .gitignore                 # Excludes binaries, chrome_profile, and personal logs
├── LICENSE                    # MIT License
├── README.md                  # Project documentation
├── src/
│   ├── __init__.py
│   ├── config.py              # Centralized paths & constants
│   ├── gui.py                 # CustomTkinter desktop UI & dashboard
│   ├── session_manager.py     # Selenium ChromeDriver & Rubika login handler
│   ├── crawler.py             # Channel scraper & caption parser
│   ├── cluster_engine.py      # K-Means clustering & Matplotlib charts
│   ├── broadcaster.py         # Targeted & bulk Rubika message sender
│   └── data_store.py          # CSV persistence layer
├── data/
│   └── movies.csv             # Sample dataset (enables instant Offline Mode)
├── assets/
│   └── cluster_analysis.png   # Sample clustering visualization
└── docs/
    └── project-guide-fa.pdf   # Original Persian user guide
```

---

## 🚀 Getting Started

### Prerequisites

- **Python 3.10+**
- **Google Chrome** installed on your machine

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yousef1016/rubika-smart-movie-archive.git
   cd rubika-smart-movie-archive
   ```

2. **Create and activate a virtual environment**
   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .venv\Scripts\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **ChromeDriver Setup**
   - By default, Selenium 4 automatically manages ChromeDriver.
   - If you are on a restricted network where automatic driver downloads are blocked, download the `chromedriver.exe` matching your Chrome version and place it in the project root directory. The application will detect and use it automatically.

---

## 🖥️ Usage

Launch the desktop application from the repository root:

```bash
python main.py
```

1. **Crawl a Channel**: Enter a Rubika channel URL (e.g. `https://m.rubika.ir/Movie69`), set the number of posts to collect, and click **Start New Crawl**. On first run, sign in to Rubika inside the opened Chrome window; your session will be saved locally in `chrome_profile/`.
2. **Offline Mode (No Login Required)**: Click **Load Offline Data (CSV)** to immediately cluster and visualize the included sample dataset (`data/movies.csv`).
3. **Broadcast Recommendations**:
   - **Send to ID List**: Enter comma-separated Rubika IDs and click **Send to ID List**.
   - **Broadcast (All Contacts)**: Scans your contacts menu, filters out system/bot chats, and sends the curated list.
4. **Monitor Metrics**: Switch to the **Data Health Dashboard** tab to inspect crawler quality metrics, cluster averages, and broadcast delivery counts.

### Generated Runtime Files

When you run the application, the following files/folders are created automatically (and excluded from Git via `.gitignore` to protect your privacy and keep the repository lightweight):

- `data/send_log.csv` — Automatically created on your first broadcast. Logs every delivery attempt with columns: `recipient_id`, `movie_title`, `sent_at`, `status` (`sent` / `failed`), and `mode` (`list` / `bulk`). The **Data Health Dashboard** reads this file on startup and after each broadcast.
- `output/cluster_analysis.png` — Automatically generated after crawling or loading offline data, showing the latest K-Means scatter plot and cluster count chart.
- `chrome_profile/` — Local Chrome user profile storing your Rubika login session so you do not need to re-enter an OTP code on every run.

---

## 👥 Authors

Developed as a final project for **Fundamentals of Computer Programming** at **Iran University of Science and Technology (IUST)** under Dr. Tayebeh Rafiei.

- **Mohammad Matin Fallahi**
- **Mohammad Yousef Zare**

> 📖 A detailed Persian walkthrough is also available in [`docs/project-guide-fa.pdf`](docs/project-guide-fa.pdf).

---

## ⚠️ Disclaimer

This project was created strictly for educational and portfolio purposes. Please use automated browsing and messaging responsibly and in accordance with the target platform's terms of service.
