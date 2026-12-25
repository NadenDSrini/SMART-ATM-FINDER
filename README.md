# Smart ATM Cash Tracker

A Flask web application that filters nearby ATMs within a 10 km radius by bank name and required cash amount, displaying matching locations on an interactive map.

## Tech Stack
- **Backend:** Python, Flask, SQLite
- **Data & Geospatial:** Pandas, Geopy (Geodesic distance), Folium

## Run Locally
```bash
git clone [https://github.com/NadenDSrini/smart-atm-cash-tracker.git](https://github.com/NadenDSrini/smart-atm-cash-tracker.git)
cd smart-atm-cash-tracker
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py