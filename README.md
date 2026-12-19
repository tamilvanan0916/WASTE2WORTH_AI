# WASTE2WORTH AI

**AI-Powered Industrial Waste-to-Resource Exchange**  
*One Industry's Waste. Another Industry's Resource.*

> **Project Attribution:** Developed by **Team NEXA** for hackathon participation. WASTE2WORTH AI is an independent team project and is not an official product of any external corporate entity.

---

## Problem Statement

Industrial manufacturing, thermal power plants, steelworks, foundries, chemical facilities, and agro-processing plants generate massive volumes of reusable by-products—such as fly ash, blast furnace slag, rice husk ash, polymer regrind, foundry silica sand, and mineral aggregates. Meanwhile, nearby industries purchase expensive virgin raw materials for cement, bricks, packaging, castings, and boiler steam due to fragmented supply discovery, lack of technical compatibility matching, unquantified haulage economics, and limited carbon diversion tracking.

## Proposed Solution

**WASTE2WORTH AI** is an intelligent B2B industrial symbiosis platform that connects **Waste Generators** with **Resource Seekers** through:

- **Explainable AI Material Matching**: Ranks live MySQL waste inventory against material requirements using weighted multi-criteria scoring and Scikit-learn TF-IDF similarity.
- **Transparent Cost & Savings Modeling**: Calculates estimated road haulage expenses (`Distance × Quantity × Transport Rate`) and net savings against virgin/conventional procurement benchmarks.
- **Audited Environmental Impact Tracking**: Strictly separates potential projected landfill diversion from verified CO₂e reductions logged upon exchange completion.

---

## Key Features

- **Authentication & Role-Based Access Control (RBAC)**: Registration, login, logout, Werkzeug password hashing, HTTP-only session cookies, and role permissions (`waste_generator`, `resource_seeker`, `admin`).
- **Industry & Material Requirement Management**: Plant registration/update with city coordinate lookup, duplicate `(industry_name, city)` conflict protection, and full Material Requirement CRUD.
- **Waste Registration & Industrial Marketplace**: Sectioned CRUD + search, category, location, min/max tonnage, quality grade, and sort filters with category visual banners.
- **Public Contact Privacy Masking**: Facility contact names, emails, phones, and street addresses are masked on public marketplace/directory responses until a user signs in.
- **Explainable AI Compatibility Engine**:
  - Material Compatibility: **30%**
  - Quality Compatibility: **20%**
  - Material Property & Budget Suitability: **20%**
  - Quantity Suitability: **15%**
  - Location Proximity: **15%**
  *(Note: Uses an explainable weighted + TF-IDF scoring engine while historical labeled exchange feedback accumulates.)*
- **4-Stage Exchange Workflow**: Strict state-machine progression (`Requested → Accepted → In Progress → Completed`, plus `Rejected` / `Cancelled`) that updates waste inventory and writes verified `impact_records`.
- **Operations & Impact Dashboards**: Live MySQL KPIs and Chart.js bar, line, and doughnut visualizations across categories, availability, exchange trajectory, and emissions reductions.

---

## Technology Stack

- **Frontend**: HTML5, CSS3, JavaScript (ES6+), Bootstrap 5.3, Bootstrap Icons, Chart.js 4.4
- **Backend**: Python 3.12, Flask 3, Flask-Cors, Werkzeug Security
- **AI / Data Processing**: Scikit-learn (TF-IDF + cosine similarity), Pandas, NumPy
- **Database**: MySQL 8.0 (`mysql-connector-python` with connection pooling & parameterized SQL)
- **Testing**: `pytest`

---

## System Architecture

```text
WASTE2WORTH_AI/
├── frontend/
│   ├── index.html
│   ├── style.css
│   ├── script.js
│   └── pages/
│       ├── dashboard.html
│       ├── waste_registration.html
│       ├── industry_registration.html
│       ├── marketplace.html
│       ├── matching_results.html
│       ├── impact_dashboard.html
│       └── profile.html
├── backend/
│   ├── app.py
│   ├── auth_utils.py
│   ├── database.py
│   ├── routes/
│   │   ├── auth_routes.py
│   │   ├── dashboard_routes.py
│   │   ├── industry_routes.py
│   │   ├── matching_routes.py
│   │   └── waste_routes.py
│   └── services/
│       ├── cost_calculator.py
│       ├── impact_calculator.py
│       ├── matching_engine.py
│       └── validation.py
├── database/
│   ├── schema.sql
│   └── seed_data.sql
├── data/
│   └── sample_data.csv
├── tests/
│   ├── test_api.py
│   ├── test_calculators.py
│   └── test_matching.py
├── .env.example
├── .gitignore
├── requirements.txt
├── DEVELOPMENT_STATUS.md
└── README.md
```

---

## Installation & Database Setup (Windows PowerShell)

### 1. Create and Activate Virtual Environment

```powershell
cd WASTE2WORTH_AI
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 3. Configure Environment Variables

```powershell
Copy-Item .env.example .env
```

Edit `.env` to configure your local MySQL credentials (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME=waste2worth_db`) and a strong `SECRET_KEY`. **Never commit `.env` to Git.**

### 4. Initialize MySQL Database (`waste2worth_db`)

Ensure MySQL 8.0+ is running on `127.0.0.1:3306`, then apply the schema and load the demonstration seed dataset:

```powershell
python -m backend.database --init
```

*(Alternatively, execute [database/schema.sql](database/schema.sql) followed by [database/seed_data.sql](database/seed_data.sql) via MySQL CLI or Workbench. The Flask app also auto-initializes missing tables on startup.)*

---

## Application Startup

```powershell
python backend/app.py
```

Open **http://127.0.0.1:5000** in your browser.

---

## Demo Workflow & Test Accounts

> **Disclaimer:** Seeded industries, waste streams, and transactions are demonstration sample records for evaluating the platform, not verified real-world entities.

| Role | Email | Password |
| :--- | :--- | :--- |
| **Waste Generator** | `generator@waste2worth.demo` | `Demo@1234` |
| **Resource Seeker** | `seeker@waste2worth.demo` | `Demo@1234` |
| **Administrator** | `admin@waste2worth.demo` | `Admin@1234` |

### Recommended Demo Flow
1. **Sign In as Waste Generator** (one-click demo button) &rarr; inspect **Waste Registration** and **Dashboard** KPIs.
2. **Sign In as Resource Seeker** &rarr; open **Industry & Needs** to register or inspect a material requirement &rarr; click **AI Match**.
3. **Inspect Top 3 AI Recommendations** &rarr; review weighted score breakdown, road distance, transport cost, net savings, and CO₂e estimate &rarr; click **Request Exchange**.
4. **Return to Waste Generator Dashboard** &rarr; **Accept** &rarr; **Start Transit** &rarr; **Mark Completed**.
5. **Open Impact Analytics** &rarr; observe verified waste diversion, CO₂e reduction, and savings update in real time from MySQL.

---

## Automated Testing

```powershell
python -B -m pytest -v
```

Covers MySQL schema/seed checks, authentication & RBAC, IDOR protections, public contact masking, calculator formulas, deterministic AI matching ranking, and the end-to-end 11-step user journey.

---

## Team NEXA

- **Team Name**: Team NEXA
- **Project**: WASTE2WORTH AI — AI-Powered Industrial Waste-to-Resource Exchange
- **Repository Lead**: TAMILVANAN G (`tamilvanan0916@gmail.com`)
