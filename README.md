# Lumière Barber

The complete existing application is bundled in `lumiere-source.zip` and loaded by the root FastAPI entry point.

- Hosting: Vercel, linked to this GitHub repository.
- UI: Three.js chair scene, improved procedural materials, desktop hover and mobile tap interaction.
- Languages: Arabic (RTL), French and English.
- API: FastAPI adapter over the existing Python booking handlers.
- Region: `cdg1`.

## Preview data warning

For the public preview only, `ALLOW_EPHEMERAL_DB=true` enables SQLite in `/tmp` so the interface and booking flow can be tested without connecting a database. Vercel function storage is temporary: bookings may disappear when an instance restarts and may not be shared between instances. Do not use this mode for real customer bookings.

For production bookings, a durable database is required. GitHub is source control, not a database, and this app refuses to use temporary SQLite in the production environment.

## Production environment

Set `DATABASE_URL` to a pooled PostgreSQL connection string and configure `BARBER_ADMIN_PHONE`, `BARBER_ADMIN_EMAIL`, `BARBER_ADMIN_NAME`, and a strong `BARBER_ADMIN_PASSWORD` (at least 12 characters). Keep all credentials in Vercel environment variables, never in this repository.

Demo users/bookings are disabled in the Vercel environment.
