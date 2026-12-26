# 🏛️ CivicDuty

**Community-powered civic reporting platform** that enables residents to document, verify, and surface real-world issues in their living environments in a way that is safe, evidence-based, and resistant to abuse.

## 🌟 Features

### For residents
- Report an issue with photos or video, GPS location and a landmark
- Reports are saved on the device first and upload when there is a connection
- Follow progress, including notes from staff
- Confirm other people's reports, or flag them as inaccurate, duplicate or abusive

### For staff
- See every report, filter by status and category, and move it from submitted to resolved with a note
- Dashboard of open and resolved reports
- Export reports as PDF, CSV or JSON
- Manage users: roles, bans and search (admins only)

### Not built yet
- Verification codes are created but never sent by email or SMS
- Password reset, rate limiting and push notifications
- Separate data per estate: everyone on one installation shares the same reports

## 🏗️ Architecture

- `frontend/`: Angular 17 progressive web app. Drafts and unsent reports live in IndexedDB.
- `backend/`: FastAPI with async SQLAlchemy and Alembic migrations.
- PostgreSQL for data, and any S3-compatible store for media. Browsers upload straight to it with signed links.

## 🚀 Quick Start

### Prerequisites
- Docker & Docker Compose
- Node.js 20+ (for development)
- Python 3.11 (for development)

### Using Docker (Recommended)

```bash
cp .env.example .env    # then set SECRET_KEY
docker compose up -d

# Create the first admin account (asks for a password)
docker compose exec backend python -m app.cli create-admin you@example.com
```

The app is at http://localhost, the API docs at http://localhost:8000/api/v1/docs and the MinIO console at http://localhost:9001.

### Manual Development Setup

#### Backend
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# Settings come from the environment or a .env file. See app/core/config.py
export POSTGRES_SERVER=localhost POSTGRES_USER=civicduty POSTGRES_PASSWORD=civicduty_password
export SECRET_KEY=any-fixed-value

alembic upgrade head
uvicorn app.main:app --reload
```

After changing a model, run `alembic revision --autogenerate -m "what changed"`.

#### Frontend
```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm start

# Build for production
npm run build
```

## 📱 PWA Installation

CivicDuty is a Progressive Web App that can be installed on any device:

1. **Desktop (Chrome/Edge)**: Click the install icon in the address bar
2. **Android**: Tap "Add to Home Screen" in the browser menu
3. **iOS**: Tap Share → "Add to Home Screen"

## 🧪 Testing

The backend tests need PostgreSQL with an empty database named `civicduty_test`. S3 is simulated.

```bash
cd backend && pytest
cd frontend && npm run build    # type-checks every screen
```
