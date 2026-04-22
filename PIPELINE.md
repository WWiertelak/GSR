# GSR signal analysis pipeline — technical description

## Introduction

The pipeline processes electrodermal (GSR, Galvanic Skin Response) data from one or several recordings (up to **7** parallel datasets) and produces temporal signal segmentation together with diagnostics. Inputs are eSense CSV files. Behavior is controlled by `PipelineConfig`, which tunes each stage.

Implementation: `app/backend/app/pipeline.py`, main entry point `run_pipeline`.

---

## Stage 1 — Loading and parsing inputs

Each dataset is identified by an **alias** (logical name). For every alias the pipeline loads the matching eSense CSV. The parser validates file structure and returns a dataframe with an absolute **timestamp** and skin conductance in **microsiemens**. Parse errors abort processing for the whole project.

---

## Stage 2 — Time synchronization

To compare signals from different devices, the pipeline computes a **shared time window**:

- **Start:** the latest first sample across datasets (max of minima).
- **End:** the earliest last sample across datasets (min of maxima).

If datasets overlap in time, each series is clipped to the common window (strict absolute-time sync). If they do not overlap (for example recordings from different sessions), the pipeline falls back to relative-time alignment: each series keeps its full range and time is expressed as **relative minutes** from that series' first sample.

---

## Stage 3 — Artifact detection and removal

Each dataset is processed independently with multi-criteria artifact detection. Four anomaly types can be toggled in config:

- **Physiological range** — samples below **0.5 µS** or above **20.0 µS** are treated as non-physiological.
- **Z-score** — samples more than **3.5** standard deviations from the mean.
- **Jump detection** — consecutive differences above mean(|Δ|) plus **3.5σ** of |Δ|.
- **IQR rule** — samples outside **[Q1 − 1.5·IQR, Q3 + 1.5·IQR]**.

Flagged samples are set to **NaN**, then **linear interpolation**; if that fails (e.g. at edges), **forward/backward fill**; final fallback is the signal **median**.

---

## Stage 4 — Signal filtering

After artifact removal, optional filtering:

- **Butterworth** — 4th-order **low-pass**, cutoff **0.05 Hz**, nominal sampling **5 Hz**, applied with **zero-phase** (`filtfilt`). Enabled only for sufficiently long signals.
- **Median filter** — optional, configurable window; suppresses impulse noise.

---

## Stage 5 — Analysis time window

The user may define an extra window (minutes) on the already synchronized signal. Samples outside it are dropped. This is reported separately as `outside_time_window_points`, not merged into artifact counts.

---

## Stage 6 — Amplitude scaling

If enabled, each dataset is **Min–Max scaled to [0, 1]** independently so different absolute conductance levels are comparable—especially for multiple participants.

---

## Stage 7 — Merging multi-subject data

All datasets are merged on **relative time** using **`merge_asof`**: for each reference timestamp, the nearest sample from every other alias is taken within a **tolerance** estimated from each series’ median time step. Samples without a match within tolerance are dropped.

---

## Stage 8 — Downsampling

The merged frame is reduced to lower segmentation cost. Two modes:

- **Interval mode (default)** — fixed-width **time buckets** (seconds); values **averaged** per bucket; evenly spaced in time.
- **Legacy factor mode** — every *n*-th sample kept when only `downsample_factor` is set (no interval in config).

An **equivalent downsampling factor** is reported and used for segment-width calculations downstream.

---

## Stage 9 — Change intensity curve

Per dataset, a curve captures how much the signal **changes character** around each time point. For each sample, compare:

- mean and standard deviation in the **left** window,
- mean and standard deviation in the **right** window.

**Intensity** at a point = |Δmean| + ½|Δstd|. The curve is normalized (e.g. to the **95th percentile**) and smoothed with a **Gaussian** whose width depends on the configured segment width.

---

## Stage 10 — Segmentation breakpoints (per alias)

Per alias, the downsampled signal is analyzed with **`ruptures`**, **Window** model, **RBF** cost. Breakpoint counts **k = 1 … 20** are evaluated; for each *k*:

- **cost** — total model cost,
- **BIC** — Bayesian information criterion (penalizes too many segments).

By default, optimal *k* uses an **elbow** on the cost curve; manual *k* per alias or globally is allowed. **BIC** is still computed and exposed for diagnostics/reporting. Output: breakpoint **indices** in the decimated grid.

---

## Stage 11 — Consensus curve and peak detection

**Consensus** = element-wise **maximum** across all alias intensity curves (moments where at least one participant shows a sharp change). The consensus curve is smoothed again with a Gaussian.

**Peaks** on consensus use:

- minimum distance between peaks (from segment width),
- minimum height (**60th percentile** of the curve),
- minimum prominence (**35%** of the **75th percentile**).

Peaks do **not** define segment borders directly; they provide **diagnostic context** for boundary quality.

---

## Stage 12 — Clustering breakpoints

Breakpoints from all aliases are clustered: two points share a cluster if their **time distance** ≤ configured tolerance (default tied to segment width). Per cluster:

- centroid (boundary index),
- list of aliases that contributed,
- **support** — fraction of aliases agreeing.

---

## Stage 13 — Filtering clusters

Clusters are filtered by **minimum spacing** between boundaries. Boundaries too close to the previous one or to signal ends are rejected so each segment has a minimum useful length.

---

## Stage 14 — Boundary quality classification

Each accepted cluster gets one of three quality labels:

- **strong_shared** — at least **2** aliases and support **≥ 0.66**,
- **moderate_shared** — **2+** aliases, or support **≥ 0.5**, or local consensus Z-score **≥ 0.5**,
- **weak_or_individual** — single-dataset boundary without strong consensus context.

Diagnostics include local Z-score on consensus, nearest peak indices/values left and right, and valley depths on both sides.

---

## Stage 15 — Building segments

Accepted boundaries yield **segments** described by:

- sequence number,
- start/end **timestamps** (from data),
- relative start/end **minutes**,
- sample indices in the **decimated** frame,
- metadata for the **closing** boundary quality.

---

## Post-pipeline analytics

Three independent computations on the pipeline result:

- **Correlations** — Spearman matrix between all aliases, **global** (full recording) and **per segment**.
- **Trends** — linear regression slope per segment per alias (direction and rate of arousal change).
- **Statistics export** — for chosen segments and aliases: count, mean, std, min, Q1, median, Q3, max — ready for CSV or database export.

---

## Intermediate states in the result

The pipeline exposes data at each processing stage:

| Key | Description |
| --- | ----------- |
| `raw` | Right after parsing |
| `synced` | After sync to the common time window |
| `clean` | After artifact removal and filtering |
| `scaled` | After optional scaling and analysis window |
| `merged_scaled` | Merged frame at full resolution |
| `merged_decimated` | After downsampling — input to segmentation |
