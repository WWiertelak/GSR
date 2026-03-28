# GSR Interactive Analyzer

Repo zostało uporządkowane do dwóch głównych katalogów:

- `app/` - kod i runtime aplikacji (backend, frontend, compose, skrypty, storage)
- `manual/` - materiały analityczne/manualne (dane CSV, notebooki, eksporty HTML, narzędzia EDA)

## Struktura

```text
.
├── app
│   ├── backend
│   ├── frontend
│   ├── scripts
│   ├── storage
│   └── docker-compose.yml
├── manual
│   ├── data*
│   ├── eda*.ipynb
│   ├── eda*.html
│   ├── ruptures_explanation.*
│   └── utils.py
└── README.md
```

## Uruchomienie aplikacji

```bash
docker compose -f app/docker-compose.yml up --build
```

Po pierwszym starcie frontend i backend działają w trybie live reload (kod z `app/frontend` i `app/backend/app` jest podmontowany do kontenerów), więc zmiany w plikach powinny odświeżać się od razu bez ponownego budowania obrazu.

Po starcie:

- Frontend: http://localhost:5173
- Backend API: http://localhost:8000
- API health: http://localhost:8000/health

## Deploy produkcyjny

W repo jest też lekki wariant produkcyjny pod Mikrusa:

- `app/docker-compose.prod.yml` - produkcyjny compose bez dev reload
- `app/.env.prod.example` - przykładowe zmienne środowiskowe
- `DEPLOY_MIKRUS.md` - instrukcja krok po kroku dla Mikrusa i Cloudflare Tunnel

## Testy

### Backend

```bash
PYTHONPATH=app/backend python3 -m pytest -q app/backend/tests
```

### Frontend

```bash
cd app/frontend
npm install
npm run test -- --run
npm run build
```

### Smoke test Docker

```bash
./app/scripts/smoke_compose.sh
```

## Notatki do manual/EDA

Notebooki i dane zostały przeniesione do `manual/`. Najwygodniej uruchamiać je z katalogu `manual/`, żeby zachować relatywne ścieżki do `data*` i `utils.py`.
