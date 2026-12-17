# Barber booking project

A full-stack barber appointment platform for customers and the barber. Customers can browse services, choose an in-salon or home visit, select an available date and time, and manage their reservations. The barber uses a dedicated dashboard to manage bookings, services, and working-hour availability.

## Technology stack

| Area | Technology | Responsibility |
|---|---|---|
| Frontend | HTML5, CSS3, JavaScript | Customer website, booking interface, account modals, and barber dashboard |
| 3D experience | Three.js 0.170 | Interactive barber-chair scene and procedural visual materials |
| Typography | Google Fonts: Alexandria, Noto Sans Arabic, Tajawal | Interface typography and Arabic presentation |
| Application API | Python 3.12, FastAPI | ASGI application, HTTP endpoints, request validation, and response handling |
| Existing request handlers | aiohttp | Booking and account handlers adapted for the FastAPI application |
| Database | PostgreSQL, psycopg 3, psycopg pool | Persistent customer, service, booking, schedule, and account data |
| Notifications | Web Push API, pywebpush | Browser push subscriptions and appointment notifications |
| Hosting | Vercel Serverless Functions | Production hosting and deployment from the GitHub `main` branch |

## Main capabilities

### Customer website
- Browse barber services, durations, and prices.
- Choose an appointment at the salon or request a home visit.
- Select a date and an available time slot.
- Register or sign in to view reservations and booking updates.
- Review reservation history and cancel eligible bookings.
- Use the website in Arabic (RTL), French, or English.

### Barber dashboard
- View and manage customer bookings.
- Update booking status and send notes to customers.
- Manage services and their prices and durations.
- Review the monthly schedule, close full days, and block or reopen individual time slots.
- Receive browser push notifications for booking events.

## Application architecture

1. **Browser:** Vercel serves the homepage and static assets. `static/js/app.js` manages the interface and booking flow. `api.js` communicates with the backend, `i18n.js` handles language translations, `icons.js` provides interface icons, and `studio3d.js` builds the Three.js chair scene.
2. **FastAPI entry point:** The repository's `app.py` is the Vercel entry point. It loads the packaged application runtime and applies deployment-specific compatibility and asset updates before serving requests.
3. **Application adapter:** The extracted `application.py` exposes the FastAPI application and adapts incoming FastAPI requests and responses to the existing aiohttp handlers.
4. **Backend handlers:** `server.py` contains the booking, customer-account, barber-dashboard, schedule, and notification request handlers.
5. **Data layer:** `db.py` manages database connections, schema initialization, and persistent reads and writes through PostgreSQL.
6. **Notifications:** Browser subscriptions are handled by the application API; `pywebpush` delivers push messages to subscribed browsers.

## Repository layout

```text
.
├── app.py                 # Vercel FastAPI entry point
├── app-source/            # Encoded deployment bootstrap payload
├── source-parts/          # Encoded application source archive
├── pyproject.toml         # Python project and dependency configuration
├── requirements.txt       # Runtime dependencies
├── vercel.json            # Vercel function and region configuration
└── README.md
```

At deployment startup, the entry point decodes the bootstrap payload. The application source archive is then extracted into `/tmp/lumiere-barber-runtime`, where the backend modules and static frontend files are loaded. The encoded source layout is retained because the Vercel deployment currently depends on it.

## Deployment

The production project is connected to this repository and deploys from `main`. Vercel runs the FastAPI function in the `cdg1` region with a 30-second function duration limit.

Configure the following values in Vercel Project Settings rather than committing secrets:

- `DATABASE_URL`: pooled PostgreSQL connection string.
- `BARBER_ADMIN_PHONE`: barber dashboard account phone.
- `BARBER_ADMIN_EMAIL`: barber dashboard account email.
- `BARBER_ADMIN_NAME`: barber display name.
- `BARBER_ADMIN_PASSWORD`: strong dashboard password.

A temporary SQLite mode may be enabled for local or preview testing with `ALLOW_EPHEMERAL_DB=true`. It uses temporary storage and is not suitable for real production bookings. Production bookings require a persistent PostgreSQL database.

## Local development

Use Python 3.12 or newer:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

On Windows, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

Set the required environment variables before running the application locally. Do not commit database URLs, passwords, VAPID private keys, or other deployment credentials.
