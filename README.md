# GSR Interactive Analyzer

Web application for uploading eSense GSR (Galvanic Skin Response) CSV files, running the analysis pipeline, and exploring synchronized signals, segmentation, and derived statistics.

The repository is organized around the `app/` directory (backend API, frontend UI, Docker Compose, scripts, and persistent storage).

---

## Prerequisites

- **Recommended:** [Docker](https://docs.docker.com/get-docker/) with Docker Compose v2  
- **Optional (local dev without Docker):** Python 3.11+, Node.js 20+ (or compatible with the versions in the Docker images)

---

## Run the application (Docker)

From the **repository root**:

```bash
docker compose -f app/docker-compose.yml up --build
```

On first start, the API and frontend run with **live reload**: `app/backend/app` and `app/frontend` are mounted into the containers, so code changes apply without rebuilding images (unless you change dependencies or Dockerfiles).

After startup:

| Service    | URL |
| ---------- | --- |
| Frontend   | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Health     | http://localhost:8000/health |

### Environment (Compose)

The stack uses the following defaults (see `app/docker-compose.yml`):

- `DATABASE_URL` — SQLite database under the mounted storage volume  
- `STORAGE_ROOT` — `/app/storage` in the container (mapped to `app/storage` on the host)  
- `CORS_ORIGINS` — `http://localhost:5173` and `http://127.0.0.1:5173`  
- `MAX_UPLOAD_MB` — upload size limit (default `100`)  
- `VITE_API_URL` — browser-facing API base URL for the frontend (default `http://localhost:8000`)

Stop the stack with `Ctrl+C` or:

```bash
docker compose -f app/docker-compose.yml down
```

---

## Run locally without Docker

Use this when you prefer native Python/Node tooling.

**1. Backend** (from `app/backend`):

```bash
cd app/backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export DATABASE_URL="sqlite:///$(pwd)/../storage/gsr.db"
export STORAGE_ROOT="$(pwd)/../storage"
mkdir -p ../storage
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**2. Frontend** (separate terminal, from `app/frontend`):

```bash
cd app/frontend
npm install
export VITE_API_URL=http://localhost:8000
npm run dev
```

Open http://localhost:5173. Ensure `CORS_ORIGINS` on the backend includes your frontend origin if you use a non-default host or port.

---

## Production / deployment hints

- Example environment variables: `app/.env.prod.example`  
- Frontend production image: `app/frontend/Dockerfile.prod`  
- Adjust `CORS_ORIGINS`, `VITE_API_URL`, and bind addresses to match your domain and reverse proxy.

---

## Tests

### Backend

From the **repository root**:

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

### Docker smoke test

```bash
./app/scripts/smoke_compose.sh
```

---

## Repository layout

```text
.
├── app
│   ├── backend/          # FastAPI app, pipeline, tests
│   ├── frontend/         # Vite + React UI
│   ├── scripts/          # e.g. smoke_compose.sh
│   ├── storage/          # SQLite + uploaded files (created at runtime)
│   └── docker-compose.yml
├── PIPELINE.md           # Standalone technical pipeline description; see “Processing pipeline” below
└── README.md
```

---

## Processing pipeline

This section describes the GSR analysis pipeline implemented in `app/backend/app/pipeline.py` (`run_pipeline`). Behavior is driven by `PipelineConfig` (`app/backend/app/schemas.py`): thresholds, optional steps, downsampling, and manual breakpoint counts can be tuned per project or per dataset alias.

**Inputs:** one or more eSense CSV files (up to **7** parallel datasets), each identified by a string **alias**.

**Outputs:** time-aligned signals, artifact-cleaned series, a merged/downsampled frame, per-alias and consensus change curves, breakpoint clusters, **segments** with time bounds and quality metadata, plus data for correlations, trends, and export statistics (see API layer).

### Stage 1 — Load and parse

For each alias, the corresponding CSV is parsed and validated. The parser produces a dataframe with an absolute **timestamp** and skin conductance in **microsiemens (µS)**. A parse error fails the whole run.

### Stage 2 — Time synchronization

To compare devices, the pipeline computes the **overlap** of all recordings:

- **Start:** latest first sample across datasets (max of minima).  
- **End:** earliest last sample across datasets (min of maxima).

If intervals overlap, each series is clipped to the shared window (strict absolute-time sync). If they do not overlap (e.g. recordings from different sessions), the pipeline falls back to relative-time alignment: each series keeps its full range and time is converted to **relative minutes** from that series' first sample.

### Stage 3 — Artifact detection and repair

Per dataset, multi-criteria artifact detection runs (each rule can be toggled in config):

| Rule | Idea |
| ---- | ---- |
| Physiological range | Samples outside **0.5–20.0 µS** flagged as non-physiological. |
| Z-score | Samples farther than **3.5σ** from the mean. |
| Jumps | Step between consecutive samples exceeds mean(|Δ|) + **3.5σ** of |Δ|. |
| IQR | Samples outside **[Q1 − 1.5·IQR, Q3 + 1.5·IQR]**. |

Flagged samples become **NaN**, then **linear interpolation**; if that fails at edges, **forward/backfill**; fallback **median** of the signal.

### Stage 4 — Filtering

After cleaning, optional filtering:

- **Butterworth** low-pass, **4th order**, cutoff **0.05 Hz**, assumed **5 Hz** sampling, applied with `filtfilt` (zero-phase). Only if the series is long enough.  
- **Median filter** with configurable window (impulse suppression).

### Stage 5 — Analysis time window

Optional user window (minutes) on the already synchronized signal discards samples outside it. Rejected points are reported as `outside_time_window_points` (separate from artifact counts).

### Stage 6 — Amplitude scaling

If enabled, each dataset is **Min–Max scaled to [0, 1]** independently so different absolute conductance levels are comparable (e.g. multiple participants).

### Stage 7 — Merge multi-person data

All series are merged on **relative time** using **`merge_asof`**: for each reference timestamp, the nearest sample per other alias is taken within a **tolerance** derived from each series’ median sampling step. Unmatched points are dropped.

### Stage 8 — Downsampling

The merged frame is reduced for cheaper segmentation:

- **Interval mode (default):** group by fixed **time buckets** (seconds); values averaged within each bucket — uniform time spacing.  
- **Legacy factor mode:** keep every *n*-th sample when only `downsample_factor` is set (no interval in config).

An **equivalent downsampling factor** is reported for downstream breakpoint width logic.

### Stage 9 — Change intensity curve (per alias)

For each point, left and right windows are compared: mean and standard deviation on each side. **Intensity** = |Δmean| + ½|Δstd|. Curves are normalized (e.g. to the **95th percentile**) and smoothed with a **Gaussian** whose width ties to the configured segment width.

### Stage 10 — Per-alias breakpoints (`ruptures`)

Per alias, on the downsampled signal: **`ruptures`** **Window** cost with **RBF**, testing breakpoint counts **k = 1 … 20**. For each *k*, **cost** and **BIC** are computed. By default, the chosen *k* comes from an **elbow** on the cost curve; optional manual *k* can override it per alias or globally. BIC is retained for diagnostics/reporting. Output: breakpoint **indices** in the decimated grid.

### Stage 11 — Consensus curve and peaks

**Consensus** = element-wise **maximum** across all alias intensity curves (moments where at least one participant changes sharply). Smoothed again with Gaussian.

**Peak detection** on consensus uses minimum distance (from segment width), height (**60th percentile**), and prominence (**35%** of the **75th percentile**). Peaks support **diagnostics** for boundary quality; they do not directly define segment borders.

### Stage 12 — Cluster breakpoints

All alias breakpoints are clustered: two points belong to one cluster if their **time distance** ≤ configured tolerance (default tied to segment width). Per cluster: center index, contributing aliases, **support** = fraction of aliases agreeing.

### Stage 13 — Filter clusters

Clusters are filtered by **minimum spacing** between boundaries and from signal ends so segments retain usable length.

### Stage 14 — Boundary quality labels

Each accepted cluster gets a quality class:

- **strong_shared** — ≥2 aliases and support **≥ 0.66**  
- **moderate_shared** — ≥2 aliases, or support **≥ 0.5**, or local consensus Z-score **≥ 0.5**  
- **weak_or_individual** — single-alias or weak consensus context  

Diagnostics include local Z-score on consensus, nearest peak indices/values left/right, and valley depths.

### Stage 15 — Build segments

Accepted boundaries yield **segments**: order index, start/end timestamps and relative minutes, indices in the decimated frame, and metadata for the **closing** boundary quality.

### Post-pipeline analytics (API)

- **Correlations:** Spearman matrix globally and per segment.  
- **Trends:** linear slope per segment per alias.  
- **Export stats:** count, mean, std, min, Q1, median, Q3, max for selected segments/aliases.

### Intermediate states in `PipelineResult`

| Key | Meaning |
| --- | ------- |
| `raw` | After parse |
| `synced` | After time sync |
| `clean` | After artifacts + filters |
| `scaled` | After optional scaling + analysis window |
| `merged_scaled` | Merged full-resolution frame |
| `merged_decimated` | After downsampling (segmentation input) |

For the same material as a standalone document, see [PIPELINE.md](PIPELINE.md).
