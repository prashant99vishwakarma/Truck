# Spotter — Weather-Aware Truck Routing

A full-stack **React + Django** dispatch and route-planning web application that helps truck drivers and dispatchers choose the safest, most time-efficient route based on forecasted weather along the route at each checkpoint's estimated arrival time (ETA), truck load weight rules, and travel time.

---

## Core Capabilities

- **3 Route Options**: Uses **OSRM** (`router.project-osrm.org`) with `alternatives=3` and corridor waypoint probing to generate 3 distinct highway route options.
- **ETA-Aware Checkpoint Weather Sampling**: Samples each route every **10, 25, or 50 miles**, computes the truck's estimated arrival time at every checkpoint using OSRM step/leg durations, and linearly interpolates **Open-Meteo** hourly forecasts (`wind_speed_10m`, `wind_gusts_10m`, `rain`, `snowfall`, `temperature_2m`) for each checkpoint's exact `(lat, lon, eta)`.
- **Weather Risk & Load Rules**:
  - **Wind**: `<25 mph` Low, `25–34` Moderate, `35–44` High, `45–54` Severe, `≥55 mph` No Travel
  - **Rain**: `<0.10 in/hr` Low, `0.10–0.25` Moderate, `0.25–0.50` High, `0.50–1.00` Severe, `>1.00` No Travel
  - **Snow**: `<0.5 in/hr` Low, `0.5–1.0` Moderate, `1.0–2.0` High, `2.0–3.0` Severe, `>3.0` No Travel
  - **Load Weight Escalations**:
    - `≥55 mph` → **No Travel** for any load
    - `45–54 mph` + `>30,000 lb` → **No Travel**
    - `35–44 mph` + `>40,000 lb` → **Severe**
- **Route Recommendation Priority**:
  1. Avoid **No Travel** miles
  2. Fewest **Severe** miles
  3. Fewest **High** miles
  4. Lowest weighted average risk score
  5. Shortest travel time
- **Interactive Map & 0–48h Corridor Heatmap**:
  - Built with **MapLibre GL JS** WebGL rendering for smooth 60fps pan/zoom and heatmap scrubbing.
  - Precomputes a 49-frame (`+0h` to `+48h`) weather matrix along the route corridor so scrubbing or animating the **0–48 hour forecast slider** runs with zero network lag.
  - Toggle heatmap metrics between **Load-Aware Risk**, **Wind (mph)**, **Rain (in/hr)**, and **Snow (in/hr)**.

---

## Project Structure

```text
weather-truck-routing/
├── backend/
│   ├── config/                 # Django settings, URLs, WSGI
│   ├── routing/
│   │   ├── services/
│   │   │   ├── geocoding.py    # Nominatim + Open-Meteo geocoding
│   │   │   ├── geometry.py     # Haversine, 10/25/50-mi sampling, ETA & corridor grid
│   │   │   ├── planner.py      # End-to-end route + weather + heatmap orchestrator
│   │   │   ├── risk.py         # Weather thresholds, load rules, route ranker
│   │   │   ├── routes_api.py   # OSRM 3-route generator
│   │   │   └── weather_api.py  # Batched Open-Meteo client & interpolation
│   │   ├── tests/              # Pytest unit + integration tests
│   │   ├── urls.py
│   │   └── views.py            # /api/health/, /api/geocode/, /api/routes/plan/
│   ├── manage.py
│   ├── pytest.ini
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── api/client.js
    │   ├── components/
    │   │   ├── ForecastSlider.jsx
    │   │   ├── LocationInput.jsx
    │   │   ├── RiskRulesModal.jsx
    │   │   ├── RouteCard.jsx
    │   │   └── RouteMap.jsx
    │   ├── utils/riskStyles.js
    │   ├── App.jsx
    │   ├── main.jsx
    │   └── styles.css
    ├── index.html
    ├── package.json
    └── vite.config.js
```

---

## Running Locally

### 1. Backend (Django)

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python manage.py runserver 8000
```

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

### Production Build (Single-Origin Django + WhiteNoise)

```bash
cd frontend && npm run build
cd ../backend && python manage.py collectstatic --noinput
gunicorn config.wsgi:application --bind 0.0.0.0:8000
```

### Deploy Full Stack on Render

This repository includes [render.yaml](render.yaml) and [build.sh](build.sh) for single-service deployment (Django serving the built React bundle via WhiteNoise):

1. Push the repository to GitHub.
2. In the Render dashboard, click **New + → Blueprint** (or **Web Service**), connect your GitHub repository, and deploy.
   - If creating a Web Service manually instead of Blueprint:
     - **Runtime**: Python 3
     - **Build Command**: `bash build.sh`
     - **Start Command**: `cd backend && gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120`
     - **Environment Variables**: `DJANGO_DEBUG=false`, `PYTHON_VERSION=3.12.8`, and `DJANGO_SECRET_KEY` (generated)

---

## Running Tests

```bash
# Backend tests (9 tests)
cd backend
.venv\Scripts\pytest -v

# Frontend tests (2 tests)
cd frontend
npm test
```

---

## API Reference

- `GET /api/health/` — Health check
- `GET /api/geocode/?q=<place>` — Location autocomplete suggestions
- `POST /api/routes/plan/` — Analyze 3 route options + 0–48h corridor heatmap
  ```json
  {
    "origin": "Chicago, IL",
    "destination": "Denver, CO",
    "departure_time": "2026-12-10T18:00:00Z",
    "load_weight_lb": 42000,
    "interval_miles": 25
  }
  ```
