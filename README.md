# 🏛️ CivicDuty

**Reporting for managed estates.** Tenants, guards and contractors report maintenance and incidents, managers see them through, and anyone can send a confidential tip-off. Built first for business and industrial estates.

## 🌟 Features

- **Estates are separate.** Every report, person and setting belongs to one estate. A managing agent can belong to several and switch between them.
- **Joining is by invitation.** A manager creates a single-use link that carries a role and, if it applies, a unit.
- **Maintenance and incidents.** Photos or video, a zone, unit, landmark or GPS point, priority, assignment and a history of every change. Members can say "affects me too".
- **Works offline.** Reports are saved on the device first and sent when there is a connection.
- **Tip-offs without an account.** Sent from the estate's tip-off link and followed up with a case code.
- **Oversight.** Numbers for the estate, PDF and CSV exports, and a log of administrative actions.

### Who sees what

| Role | Maintenance | Incidents | Can change |
| --- | --- | --- | --- |
| Member (tenant, owner, resident) | All, without the reporter's name | Their own | Their own photos |
| Guard | All | All | Status of incidents, and of anything assigned to them |
| Contractor | Assigned to them, or their own | Assigned to them, or their own | Status of what is assigned to them |
| Manager | All | All | Everything in the estate |
| Director or trustee | All | All | Nothing, but can export |

The rules are in `backend/app/services/report_service.py`.

### How tip-offs are protected

- They are in their own tables, so no report list, export or count can include one.
- Only managers and directors who were chosen to read tip-offs can open them, and each opening is logged.
- The sender can exclude any manager or director. That person never sees the tip-off, even if they are chosen to read tip-offs later, and it is left out of their activity log.
- No account, device or internet address is stored. Only a hash of the case code is kept, so a lost code cannot be recovered.
- The app and the bundled nginx do not log requests for tip-offs. **If you put another proxy, load balancer or CDN in front, switch off its logging for `/api/v1/tip-offs/`, `/tip-off/` and `/case` too.**

### Not built yet

- Emails and notifications: managers copy invitation links and send them themselves
- Password reset and rate limiting
- Response deadlines, contractor links without an account, and automatic deletion of old records

## 🏗️ Architecture

- `frontend/`: Angular 17 progressive web app. Unsent reports live in IndexedDB.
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

# Create the platform admin, who adds estates (asks for a password)
docker compose exec backend python -m app.cli create-admin you@example.com
```

Sign in, add an estate, and open the manager's invitation link in another browser.

If you ran a version from before estates existed, its database cannot be upgraded. `docker compose down -v` deletes it so that you can start again.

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
