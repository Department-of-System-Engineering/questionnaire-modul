# Questionnaire Module

Kérdőívek, válaszadások és eseménynaplók kezelésére szolgáló REST API modul FastAPI és PostgreSQL alapokon.

## Előfeltételek

- [Docker](https://www.docker.com/)

## Indítás és leállítás

1. **Konfigurációs fájlok, és a virtuális környezet** (a Backend mappában):

   **_Virtuális Környezet_**

   ```bash
   cd "C:\MK_MTFKF\Questionaire Module\questionnaire-modul\Backend"
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

   **_Konfigurációs Fájl_**

   ```bash
   Backend/.env
   DATABASE_URL=postgresql://kerdoiv_Admin:Admin123@localhost:5433/kerdoiv
   BASE_URL=http://localhost:8080
   ```

2. **Alkalmazás indítása** (a repó gyökérkönyvtárából):

   ```bash
   docker compose up -d --build
   ```

   _(Windows-on a `start-questionaire-module.bat` futtatásával is elindítható, ami automatikusan megnyitja a böngészőben a felületeket.)_

3. **Leállítás:**
   ```bash
   docker compose down
   ```
   _(Ha az adatbázist is alaphelyzetbe szeretnéd állítani az újbóli seedeléshez: `docker compose down -v`)_

## Elérhető felületek és URL-ek

- **Swagger UI (API dokumentáció):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc dokumentáció:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **Health check:** [http://localhost:8000/dev_tools/health](http://localhost:8000/dev_tools/health)
- **pgAdmin:** [http://localhost:8080](http://localhost:8080)
  - **Email:** `admin@kerdoiv.com`
  - **Jelszó:** `Admin123`
- **PostgreSQL (külső elérés):** `localhost:5433` (adatbázis: `kerdoiv_db`, felhasználó: `kerdoiv_user`, jelszó: `kerdoiv_pass`)

## Hitelesítés (API kulcs)

A `/dev_tools/health` kivételével minden végpont hitelesítést igényel az **`X-API-Key`** HTTP fejlécben.

A `Database/seed.sql` által előre betöltött aktív teszt kulcsok:

- `dummyhash123` (`test-client`)
- `dummyhash456` (`unity-client`)

## Főbb API végpontok

- `GET /questionnaires` – Elérhető kérdőívek listázása
- `POST /responses/{questionnaire_id}` – Új kérdőív-kitöltés indítása
- `GET /responses?group_ref={group_ref}` – Csoporthoz tartozó válaszok lekérdezése
- `GET /responses/{id}` – Válaszadás státuszának lekérdezése
- `GET /responses/{id}/answers` – Rögzített válaszok lekérdezése
- `POST /responses/{id}/abort` – Kitöltés megszakítása
- `GET /responses/{id}/events` – Kitöltés eseménynaplójának lekérdezése
- `GET /dev_tools/health` – Alkalmazás és adatbázis állapotának ellenőrzése
