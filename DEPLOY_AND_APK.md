# Come pubblicare tabacchIO online gratis e scaricare l'APK

Questa guida ti permette in 3 passaggi di avere **tabacchIO** online (funzionante in 4G/5G ovunque a Roma e in Italia) e di scaricare il file **`tabacchIO.apk`** pronto da installare sul tuo telefono Android, **senza installare Android Studio sul PC**.

---

## Passo 1 — Carica il progetto su GitHub

1. Crea un nuovo repository su [GitHub](https://github.com/new) chiamato `tabacchIO`.
2. Dal terminale PowerShell sul tuo PC esegui:

```powershell
cd C:\Users\dicar\.gemini\antigravity\scratch\tabacchIO
git init
git add .
git commit -m "Prima versione tabacchIO (web + PWA + Android APK)"
git branch -M main
git remote add origin https://github.com/TUO_USERNAME/tabacchIO.git
git push -u origin main
```

---

## Passo 2 — Pubblica gratis il backend su Render (5 minuti)

1. Vai su [render.com](https://render.com) e accedi con GitHub.
2. Clicca **New +** → **Blueprint** (oppure **Web Service** → seleziona il repo `tabacchIO`).
3. Render riconoscerà automaticamente [render.yaml](render.yaml) e [Dockerfile](Dockerfile).
4. Attendi ~2 minuti: otterrai il tuo URL pubblico, ad esempio:
   `https://tabacchio.onrender.com`
5. *(Opzionale — database permanente)*: se vuoi che le segnalazioni sopravvivano ai riavvii del piano gratuito di Render, crea un database gratuito su [Supabase](https://supabase.com) o [Neon](https://neon.tech) e incolla la connection string nella variabile d'ambiente `DATABASE_URL` su Render.

> **Bonus PWA immediato:** appena il sito è online, puoi già aprirlo da Chrome sul telefono e cliccare **Menu → Aggiungi a schermata Home / Installa app** per usarla subito a schermo intero!

---

## Passo 3 — Genera e scarica `tabacchIO.apk` da GitHub Actions

1. Nel tuo repository GitHub vai nella scheda **Actions**.
2. Seleziona il workflow **Build tabacchIO Android APK**.
3. Clicca **Run workflow**, inserisci il tuo URL di Render (es. `https://tabacchio.onrender.com`) nel campo `app_url` e premi **Run workflow**.
4. Dopo ~2 minuti apri il run completato e in fondo, sotto **Artifacts**, scarica **`tabacchIO-apk`**.
5. Estrai lo zip, copia **`tabacchIO.apk`** sul tuo telefono Android e aprilo per installarlo (se richiesto, abilita *"Installa app sconosciute"*).

### Funzioni native incluse nell'APK
- **GPS reale del telefono**: gestisce nativamente il permesso posizione Android e lo passa a tabacchIO.
- **Google Maps & Street View nativi**: cliccando *"Google Maps"* o *"Street View"* si apre direttamente l'app nativa di Google Maps sul telefono.
- **Chiamate rapide**: cliccando il numero di telefono di un tabaccaio si apre il dialer del telefono.
- **Icona e tema nativi** con il nuovo logo **tabacchIO**.
