# tabacchIO

Webapp full-stack mobile-first per individuare tabaccai e distributori automatici attivi in Italia, verificare se accettano carta/contactless e condividere aggiornamenti in tempo reale con la community.

## Avvio rapido in locale

```powershell
cd C:\Users\dicar\.gemini\antigravity\scratch\tabacchIO
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

Apri poi [http://localhost:8000](http://localhost:8000).

## Deploy in produzione (PostgreSQL / Supabase)

Imposta la variabile d'ambiente `DATABASE_URL` con la connection string PostgreSQL (es. Supabase, Neon, Railway o Render):

```bash
DATABASE_URL=postgresql://user:password@host:5432/postgres
```

Avvia con:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

## Test

```powershell
uv run pytest
```
