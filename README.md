# 📈 FinPulse

**Track every mutual fund in India, in real-time.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![GitHub](https://img.shields.io/badge/GitHub-FinPulse-181717?logo=github)](https://github.com/namanmodi2027-star/FinPulse)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## 🔍 What is FinPulse?

FinPulse is a real-time mutual fund data pipeline. It **fetches daily NAV data from [AMFI India](https://www.amfiindia.com/)**, cleans it, stores it, and serves it through a fast, lightweight dashboard.

## ✨ Features

| Feature | Description |
|---|---|
| 🔄 **Daily NAV auto-fetch** | Pulls the latest NAVs from AMFI every day |
| 🔎 **Smart search** | Find funds by name, AMC, or category |
| 📊 **Fund detail page** | Full NAV history with interactive charts |
| 🚀 **Top gainers / losers** | See the day's best and worst performers |
| 🧮 **SIP calculator** | Estimate returns on monthly investments |
| ⚖️ **Compare funds** | Side-by-side comparison of 2 funds |
| 📥 **Export to CSV** | Download fund data for offline analysis |

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| API | FastAPI |
| Database | SQLite → PostgreSQL (planned) |
| Frontend | HTML, CSS, JavaScript + Chart.js |
| Automation | GitHub Actions (daily sync) |

## 📁 Project Structure

```
FinPulse/
├── src/
│   ├── fetcher/    # Downloads & cleans NAV data from AMFI
│   ├── api/        # FastAPI app and endpoints
│   └── db/         # Database models & access layer
├── frontend/       # Dashboard (HTML/CSS/JS + Chart.js)
└── data/           # Local data files & SQLite database
```

## 🚀 Getting Started

```bash
# 1. Clone the repo
git clone https://github.com/namanmodi2027-star/FinPulse.git
cd FinPulse

# 2. Install dependencies
pip install -r requirements.txt

# 3. Fetch the latest NAV data
python -m src.fetcher

# 4. Start the API server
uvicorn src.api.main:app --reload
```

Then open **http://localhost:8000** in your browser.

## 🗺️ Roadmap

| Phase | Milestone | Status |
|---|---|---|
| 1️⃣ | NAV data pipeline | 🚧 In progress |
| 2️⃣ | Dashboard | ⏳ Planned |
| 3️⃣ | SIP calculator + Fund comparison | ⏳ Planned |
| 4️⃣ | Price & NAV alerts | ⏳ Planned |

## 👤 Author

**Naman Modi** · [github.com/namanmodi2027-star](https://github.com/namanmodi2027-star)

---

⭐ If you find FinPulse useful, consider giving it a star!
