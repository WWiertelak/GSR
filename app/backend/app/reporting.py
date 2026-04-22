from __future__ import annotations

import base64
import io
import re
from pathlib import Path
from typing import Any

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
except ModuleNotFoundError:  # pragma: no cover - depends on runtime image
    colors = None
    A4 = None
    ParagraphStyle = None
    getSampleStyleSheet = None
    cm = None
    pdfmetrics = None
    TTFont = None
    Image = None
    PageBreak = None
    Paragraph = None
    SimpleDocTemplate = None
    Spacer = None
    Table = None
    TableStyle = None

FONT_NAME = "DejaVuSans"
FONT_NAME_BOLD = "DejaVuSans-Bold"
FONT_SIZE_TABLE = 8

# Chart title prefixes sent by the frontend
STAGE_IMPORT = "01 Import"
# Cleaning / scaling / analysis prefixes accept both PL and EN (frontend sends language-specific prefix)
STAGE_CLEANING_PL = "02 Czyszczenie"
STAGE_CLEANING_EN = "02 Cleaning"
STAGE_SCALING_PL = "03 Skalowanie"
STAGE_SCALING_EN = "03 Scaling"
STAGE_ANALYSIS_PL = "04 Analiza"
STAGE_ANALYSIS_EN = "04 Analysis"

# ─── Translations ─────────────────────────────────────────────────────────────

_TR: dict[str, dict[str, str]] = {
    "pl": {
        "report_title": "Raport analizy GSR",
        "field": "Pole",
        "value": "Wartość",
        "project": "Projekt",
        "description": "Opis",
        "generated_at": "Data generacji",
        "signals": "Sygnały",
        "selected_segments": "Wybrane segmenty",
        # import
        "import_heading": "Import",
        "alias": "Alias",
        "raw_points": "Pkt. RAW",
        # cleaning
        "cleaning_heading": "Czyszczenie",
        "cleaning_params": "Parametry czyszczenia",
        "median_kernel": "Filtr med. (okno)",
        "physio_range": "Zakres fizjol.",
        "zscore": "Z-score",
        "jumps": "Nagłe skoki",
        "iqr": "IQR",
        "butterworth": "Butterworth",
        "downsample_s": "Downsamp. (s)",
        "time_range_from_cfg": "Zakres od (ustawienia)",
        "time_range_to_cfg": "Zakres do (ustawienia)",
        "time_range_from_eff": "Zakres od (efektywny, min)",
        "time_range_to_eff": "Zakres do (efektywny, min)",
        "sync_heading": "Synchronizacja sygnałów",
        "start_raw": "Start RAW",
        "end_raw": "End RAW",
        "clean_points": "Pkt. CLEAN",
        "rejection_summary": "Podsumowanie odrzuceń",
        "synced": "Zsync.",
        "artifacts": "Artefakty",
        "outside_range": "Poza zakres.",
        "in_window": "W oknie",
        "metric": "Metryka",
        "synced_points_total": "Pkt. zsynchronizowane (suma)",
        "artifacts_total": "Artefakty odrzucone (suma)",
        "outside_range_total": "Poza zakresem czasu (suma)",
        "before_downsample": "Przed downsamplingiem",
        "after_downsample": "Po downsamplingu",
        "dropped_downsample": "Odrzucone przy downsampleingu",
        # scaling
        "scaling_heading": "Skalowanie",
        "scaling_params": "Parametry skalowania",
        "scaling_enabled": "Skalowanie aktywne",
        "scaling_method": "Metoda skalowania",
        "downsample_interval": "Interwał downsamp. (s)",
        "downsample_factor": "Współczynnik downsamp.",
        # analysis
        "analysis_heading": "Analiza",
        "detected_segments": "Wykryte segmenty",
        "no_seg": "Nr",
        "start": "Start",
        "end": "Koniec",
        "from_rel": "Od rel.(min)",
        "to_rel": "Do rel.(min)",
        "type": "Typ",
        "source_aliases": "Aliasy źr.",
        "seg_shared": "Wspólny",
        "seg_individual": "Indywid.",
        "signal_segments_heading": "Segmenty sygnału (per alias)",
        "no_segments": "Brak segmentów.",
        "spearman_heading": "Korelacje Spearmana",
        "global_matrix": "Macierz globalna",
        "per_segment_corr": "Korelacje per segment",
        "segment_label": "Segment",
        "trends_heading": "Trendy (slope regresji lin.)",
        "analysis_charts": "Wykresy analizy",
        # csv
        "csv_heading": "Dane eksportu CSV",
        "no_csv_rows": "Brak wierszy CSV.",
        "no_csv_cols": "Brak rozpoznanych kolumn.",
    },
    "en": {
        "report_title": "GSR Analysis Report",
        "field": "Field",
        "value": "Value",
        "project": "Project",
        "description": "Description",
        "generated_at": "Generated at",
        "signals": "Signals",
        "selected_segments": "Selected segments",
        # import
        "import_heading": "Import",
        "alias": "Alias",
        "raw_points": "RAW pts.",
        # cleaning
        "cleaning_heading": "Cleaning",
        "cleaning_params": "Cleaning parameters",
        "median_kernel": "Median filter (window)",
        "physio_range": "Physiological range",
        "zscore": "Z-score",
        "jumps": "Abrupt jumps",
        "iqr": "IQR",
        "butterworth": "Butterworth",
        "downsample_s": "Downsamp. (s)",
        "time_range_from_cfg": "Range from (settings)",
        "time_range_to_cfg": "Range to (settings)",
        "time_range_from_eff": "Range from (effective, min)",
        "time_range_to_eff": "Range to (effective, min)",
        "sync_heading": "Signal synchronization",
        "start_raw": "Start RAW",
        "end_raw": "End RAW",
        "clean_points": "CLEAN pts.",
        "rejection_summary": "Rejection summary",
        "synced": "Synced",
        "artifacts": "Artifacts",
        "outside_range": "Out of range",
        "in_window": "In window",
        "metric": "Metric",
        "synced_points_total": "Synced points (total)",
        "artifacts_total": "Rejected artifacts (total)",
        "outside_range_total": "Outside time range (total)",
        "before_downsample": "Before downsampling",
        "after_downsample": "After downsampling",
        "dropped_downsample": "Dropped by downsampling",
        # scaling
        "scaling_heading": "Scaling",
        "scaling_params": "Scaling parameters",
        "scaling_enabled": "Scaling enabled",
        "scaling_method": "Scaling method",
        "downsample_interval": "Downsampling interval (s)",
        "downsample_factor": "Downsampling factor",
        # analysis
        "analysis_heading": "Analysis",
        "detected_segments": "Detected segments",
        "no_seg": "No.",
        "start": "Start",
        "end": "End",
        "from_rel": "From rel.(min)",
        "to_rel": "To rel.(min)",
        "type": "Type",
        "source_aliases": "Src. aliases",
        "seg_shared": "Shared",
        "seg_individual": "Individual",
        "signal_segments_heading": "Per-signal segments",
        "no_segments": "No segments.",
        "spearman_heading": "Spearman correlations",
        "global_matrix": "Global matrix",
        "per_segment_corr": "Per-segment correlations",
        "segment_label": "Segment",
        "trends_heading": "Trends (linear regression slope)",
        "analysis_charts": "Analysis charts",
        # csv
        "csv_heading": "CSV export data",
        "no_csv_rows": "No CSV rows.",
        "no_csv_cols": "No recognized columns.",
    },
}


def _resolve_lang(payload: dict[str, Any]) -> str:
    """Return 'pl' or 'en' based on ui_language field in payload."""
    raw = payload.get("ui_language") or "pl"
    lang = str(raw).split(",")[0].strip().lower()
    return lang if lang in _TR else "pl"


def _tr(lang: str, key: str) -> str:
    return _TR.get(lang, _TR["pl"]).get(key, key)


def _register_fonts() -> None:
    if pdfmetrics is None or TTFont is None:
        raise RuntimeError("PDF rendering requires reportlab. Rebuild backend image.")
    candidates = [
        (FONT_NAME, "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        (FONT_NAME_BOLD, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for font_name, font_path in candidates:
        if font_name in pdfmetrics.getRegisteredFontNames():
            continue
        if not Path(font_path).exists():
            raise RuntimeError("Brak czcionki DejaVu. Przebuduj backend z nowym Dockerfile.")
        pdfmetrics.registerFont(TTFont(font_name, font_path))


def _decode_data_url(data_url: str) -> bytes | None:
    if not data_url.startswith("data:image"):
        return None
    parts = data_url.split(",", 1)
    if len(parts) != 2:
        return None
    try:
        return base64.b64decode(parts[1], validate=True)
    except (ValueError, base64.binascii.Error):
        return None


# ISO datetime: 2023-01-15T14:23:45.123456 → 14:23:45
_ISO_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T(\d{2}:\d{2}:\d{2})")


def _fmt(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        # Use up to 3 significant figures; avoids long decimals in narrow cells
        if value == 0.0:
            return "0"
        formatted = f"{value:.3g}"
        return formatted
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        # Shorten ISO datetime strings to HH:MM:SS
        m = _ISO_DATETIME_RE.match(value)
        if m:
            return m.group(1)
        return value
    if isinstance(value, list):
        if not value:
            return "[]"
        if len(value) <= 5:
            return ", ".join(_fmt(v) for v in value)
        return f"[{len(value)} items]"
    if isinstance(value, dict):
        if not value:
            return "{}"
        return ", ".join(f"{k}: {_fmt(v)}" for k, v in list(value.items())[:5])
    return str(value)


def _build_styles() -> dict[str, Any]:
    styles = getSampleStyleSheet()
    styles["Title"].fontName = FONT_NAME_BOLD
    styles["Heading1"].fontName = FONT_NAME_BOLD
    styles["Heading2"].fontName = FONT_NAME_BOLD
    styles["Heading3"].fontName = FONT_NAME_BOLD
    styles["BodyText"].fontName = FONT_NAME
    styles["BodyText"].fontSize = 10
    styles["BodyText"].leading = 13
    muted = ParagraphStyle(
        "Muted",
        parent=styles["BodyText"],
        textColor=colors.HexColor("#5f6c7b"),
    )
    cell_style = ParagraphStyle(
        "TableCell",
        fontName=FONT_NAME,
        fontSize=FONT_SIZE_TABLE,
        leading=FONT_SIZE_TABLE + 3,
        wordWrap="CJK",
    )
    cell_header_style = ParagraphStyle(
        "TableCellHeader",
        fontName=FONT_NAME_BOLD,
        fontSize=FONT_SIZE_TABLE,
        leading=FONT_SIZE_TABLE + 3,
        wordWrap="CJK",
    )
    return {"base": styles, "muted": muted, "cell": cell_style, "cell_header": cell_header_style}


def _cell(text: str, style: Any) -> Any:
    """Wrap a string in a Paragraph so ReportLab can word-wrap it inside a table cell."""
    return Paragraph(str(text), style)


def _table(story: list[Any], rows: list[list[Any]], widths: list[float], styles_dict: dict[str, Any] | None = None) -> None:
    """Render a table with word-wrapped cells and consistent styling."""
    cell_st = styles_dict["cell"] if styles_dict else None
    cell_hdr = styles_dict["cell_header"] if styles_dict else None

    # Wrap all cells in Paragraph for auto word-wrap (if styles provided)
    if cell_st is not None and cell_hdr is not None:
        wrapped: list[list[Any]] = []
        for row_idx, row in enumerate(rows):
            st = cell_hdr if row_idx == 0 else cell_st
            wrapped.append([_cell(_fmt(cell) if not isinstance(cell, str) else cell, st) for cell in row])
        rows = wrapped

    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf3ff")),
                ("FONTNAME", (0, 0), (-1, 0), FONT_NAME_BOLD),
                ("FONTSIZE", (0, 0), (-1, 0), FONT_SIZE_TABLE),
                ("FONTNAME", (0, 1), (-1, -1), FONT_NAME),
                ("FONTSIZE", (0, 1), (-1, -1), FONT_SIZE_TABLE),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#ccd6e5")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 0.35 * cm))


def _embed_charts(story: list[Any], base: Any, charts: list[dict[str, Any]]) -> None:
    for chart in charts:
        title = str(chart.get("title") or "Wykres")
        data_url = chart.get("data_url")
        if not isinstance(data_url, str):
            continue
        image_bytes = _decode_data_url(data_url)
        if not image_bytes:
            continue
        story.append(Paragraph(title, base["Heading3"]))
        img_buf = io.BytesIO(image_bytes)
        image = Image(img_buf)
        image._restrictSize(17.2 * cm, 22.0 * cm)
        story.append(image)
        story.append(Spacer(1, 0.4 * cm))


def _charts_for_stage(chart_images: list[Any], *stage_prefixes: str) -> list[dict[str, Any]]:
    """Return charts for the given stage(s) in their original DOM collection order."""
    result = []
    for chart in chart_images:
        if not isinstance(chart, dict):
            continue
        title = str(chart.get("title") or "")
        if any(title.startswith(p) for p in stage_prefixes):
            result.append(chart)
    return result


# ─── Section: IMPORT ─────────────────────────────────────────────────────────

def _section_import(story: list[Any], styles: dict[str, Any], payload: dict[str, Any], lang: str) -> None:
    base = styles["base"]
    story.append(PageBreak())
    story.append(Paragraph(_tr(lang, "import_heading"), base["Heading1"]))
    story.append(Spacer(1, 0.2 * cm))

    preview = payload.get("preview")
    datasets = preview.get("datasets") if isinstance(preview, dict) else []
    if isinstance(datasets, list) and datasets:
        rows = [[_tr(lang, "alias"), _tr(lang, "raw_points")]]
        for dataset in datasets:
            if not isinstance(dataset, dict):
                continue
            raw = dataset.get("raw") if isinstance(dataset.get("raw"), list) else []
            rows.append([_fmt(dataset.get("alias")), _fmt(len(raw))])
        _table(story, rows, [5.5 * cm, 3.5 * cm], styles)

    charts = _charts_for_stage(payload.get("chart_images") or [], STAGE_IMPORT)
    if charts:
        _embed_charts(story, base, charts)


# ─── Section: CZYSZCZENIE ─────────────────────────────────────────────────────

def _section_cleaning(story: list[Any], styles: dict[str, Any], payload: dict[str, Any], lang: str) -> None:
    base = styles["base"]
    story.append(PageBreak())
    story.append(Paragraph(_tr(lang, "cleaning_heading"), base["Heading1"]))
    story.append(Spacer(1, 0.2 * cm))

    preview = payload.get("preview")
    cfg = payload.get("config") or {}
    preview_range = preview.get("range") if isinstance(preview, dict) and isinstance(preview.get("range"), dict) else {}

    story.append(Paragraph(_tr(lang, "cleaning_params"), base["Heading2"]))
    mapping = [
        (_tr(lang, "median_kernel"), cfg.get("median_kernel")),
        (_tr(lang, "physio_range"), cfg.get("clean_filter_physiological_range")),
        (_tr(lang, "zscore"), cfg.get("clean_filter_zscore")),
        (_tr(lang, "jumps"), cfg.get("clean_filter_jump")),
        (_tr(lang, "iqr"), cfg.get("clean_filter_iqr")),
        (_tr(lang, "butterworth"), cfg.get("clean_filter_butterworth")),
        (_tr(lang, "downsample_s"), cfg.get("downsample_interval_seconds")),
        (_tr(lang, "time_range_from_cfg"), cfg.get("time_range_from")),
        (_tr(lang, "time_range_to_cfg"), cfg.get("time_range_to")),
        (_tr(lang, "time_range_from_eff"), preview_range.get("from")),
        (_tr(lang, "time_range_to_eff"), preview_range.get("to")),
    ]
    filter_rows = [[_tr(lang, "field"), _tr(lang, "value")], *[[label, _fmt(val)] for label, val in mapping]]
    _table(story, filter_rows, [9.0 * cm, 7.6 * cm], styles)

    story.append(Paragraph(_tr(lang, "sync_heading"), base["Heading2"]))
    sync_rows = [[
        _tr(lang, "alias"),
        _tr(lang, "start_raw"),
        _tr(lang, "end_raw"),
        _tr(lang, "raw_points"),
        _tr(lang, "clean_points"),
    ]]
    datasets = preview.get("datasets") if isinstance(preview, dict) else []
    for dataset in (datasets if isinstance(datasets, list) else []):
        if not isinstance(dataset, dict):
            continue
        raw = dataset.get("raw") if isinstance(dataset.get("raw"), list) else []
        clean = dataset.get("clean") if isinstance(dataset.get("clean"), list) else []
        start_raw = raw[0]["x"] if raw and isinstance(raw[0], dict) and "x" in raw[0] else "-"
        end_raw = raw[-1]["x"] if raw and isinstance(raw[-1], dict) and "x" in raw[-1] else "-"
        sync_rows.append([_fmt(dataset.get("alias")), _fmt(start_raw), _fmt(end_raw), _fmt(len(raw)), _fmt(len(clean))])
    _table(story, sync_rows, [3.2 * cm, 3.5 * cm, 3.5 * cm, 3.0 * cm, 3.4 * cm], styles)

    if isinstance(preview, dict) and isinstance(preview.get("cleaning_summary"), dict):
        story.append(Paragraph(_tr(lang, "rejection_summary"), base["Heading2"]))
        cleaning = preview["cleaning_summary"]
        per_alias = cleaning.get("per_alias") if isinstance(cleaning.get("per_alias"), list) else []
        if per_alias:
            alias_rows = [[
                _tr(lang, "alias"),
                _tr(lang, "synced"),
                _tr(lang, "artifacts"),
                _tr(lang, "outside_range"),
                _tr(lang, "in_window"),
            ]]
            for entry in per_alias:
                if not isinstance(entry, dict):
                    continue
                alias_rows.append([
                    _fmt(entry.get("alias")),
                    _fmt(entry.get("synced_points")),
                    _fmt(entry.get("artifact_rejected_points")),
                    _fmt(entry.get("outside_time_window_points")),
                    _fmt(entry.get("in_time_window_points")),
                ])
            _table(story, alias_rows, [3.8 * cm, 3.0 * cm, 3.0 * cm, 3.4 * cm, 3.4 * cm], styles)

        totals = cleaning.get("totals")
        if isinstance(totals, dict):
            total_rows = [
                [_tr(lang, "metric"), _tr(lang, "value")],
                [_tr(lang, "synced_points_total"), _fmt(totals.get("synced_points"))],
                [_tr(lang, "artifacts_total"), _fmt(totals.get("artifact_rejected_points"))],
                [_tr(lang, "outside_range_total"), _fmt(totals.get("outside_time_window_points"))],
                [_tr(lang, "before_downsample"), _fmt(totals.get("merged_points_before_downsampling"))],
                [_tr(lang, "after_downsample"), _fmt(totals.get("merged_points_after_downsampling"))],
                [_tr(lang, "dropped_downsample"), _fmt(totals.get("downsampled_points"))],
            ]
            _table(story, total_rows, [10.0 * cm, 6.6 * cm], styles)

    charts = _charts_for_stage(payload.get("chart_images") or [], STAGE_CLEANING_PL, STAGE_CLEANING_EN)
    if charts:
        _embed_charts(story, base, charts)


# ─── Section: SKALOWANIE ─────────────────────────────────────────────────────

def _section_scaling(story: list[Any], styles: dict[str, Any], payload: dict[str, Any], lang: str) -> None:
    base = styles["base"]
    story.append(PageBreak())
    story.append(Paragraph(_tr(lang, "scaling_heading"), base["Heading1"]))
    story.append(Spacer(1, 0.2 * cm))

    cfg = payload.get("config") or {}
    story.append(Paragraph(_tr(lang, "scaling_params"), base["Heading2"]))
    scale_rows = [
        [_tr(lang, "field"), _tr(lang, "value")],
        [_tr(lang, "scaling_enabled"), _fmt(cfg.get("scaling_enabled"))],
        [_tr(lang, "scaling_method"), _fmt(cfg.get("scaling_method"))],
        [_tr(lang, "downsample_interval"), _fmt(cfg.get("downsample_interval_seconds"))],
        [_tr(lang, "downsample_factor"), _fmt(cfg.get("downsample_factor"))],
    ]
    _table(story, scale_rows, [9.0 * cm, 7.6 * cm], styles)

    charts = _charts_for_stage(payload.get("chart_images") or [], STAGE_SCALING_PL, STAGE_SCALING_EN)
    if charts:
        _embed_charts(story, base, charts)


# ─── Section: ANALIZA ────────────────────────────────────────────────────────

def _section_analysis(story: list[Any], styles: dict[str, Any], payload: dict[str, Any], lang: str) -> None:
    base = styles["base"]
    story.append(PageBreak())
    story.append(Paragraph(_tr(lang, "analysis_heading"), base["Heading1"]))
    story.append(Spacer(1, 0.2 * cm))

    segments = payload.get("segments")
    correlations = payload.get("correlations")
    trends = payload.get("trends")

    # ── Wykryte segmenty ──────────────────────────────────────────────────────
    if isinstance(segments, dict) and isinstance(segments.get("segments"), list):
        story.append(Paragraph(_tr(lang, "detected_segments"), base["Heading2"]))
        seg_rows: list[list[str]] = [[
            _tr(lang, "no_seg"),
            _tr(lang, "start"),
            _tr(lang, "end"),
            _tr(lang, "from_rel"),
            _tr(lang, "to_rel"),
            _tr(lang, "type"),
            _tr(lang, "source_aliases"),
        ]]
        for segment in segments["segments"]:
            if not isinstance(segment, dict):
                continue
            reason = segment.get("segment_reason")
            source_aliases = reason.get("source_aliases") if isinstance(reason, dict) else []
            seg_type = _tr(lang, "seg_shared") if isinstance(source_aliases, list) and len(source_aliases) >= 2 else _tr(lang, "seg_individual")
            seg_rows.append([
                _fmt(segment.get("segment_no")),
                _fmt(segment.get("start_time")),
                _fmt(segment.get("end_time")),
                _fmt(segment.get("start_relative")),
                _fmt(segment.get("end_relative")),
                seg_type,
                _fmt(source_aliases if isinstance(source_aliases, list) else []),
            ])
        _table(story, seg_rows, [1.0 * cm, 2.8 * cm, 2.8 * cm, 2.4 * cm, 2.4 * cm, 2.2 * cm, 3.0 * cm], styles)

    # ── Segmentacja per sygnał ────────────────────────────────────────────────
    if isinstance(segments, dict) and isinstance(segments.get("signal_diagnostics"), list):
        story.append(Paragraph(_tr(lang, "signal_segments_heading"), base["Heading2"]))
        for diagnostic in segments["signal_diagnostics"]:
            if not isinstance(diagnostic, dict):
                continue
            alias = _fmt(diagnostic.get("alias"))
            selected_k = diagnostic.get("selected_k")
            k_elbow = diagnostic.get("k_elbow")
            k_bic = diagnostic.get("k_bic")
            story.append(Paragraph(
                f"{alias}  —  k: {_fmt(selected_k)}  |  elbow: {_fmt(k_elbow)}  |  BIC: {_fmt(k_bic)}",
                base["Heading3"],
            ))
            signal_segments = diagnostic.get("segments")
            if not isinstance(signal_segments, list) or not signal_segments:
                story.append(Paragraph(_tr(lang, "no_segments"), base["BodyText"]))
                story.append(Spacer(1, 0.15 * cm))
                continue
            rows: list[list[str]] = [[
                _tr(lang, "no_seg"),
                _tr(lang, "start"),
                _tr(lang, "end"),
                _tr(lang, "from_rel"),
                _tr(lang, "to_rel"),
            ]]
            for seg in signal_segments:
                if not isinstance(seg, dict):
                    continue
                rows.append([
                    _fmt(seg.get("segment_no")),
                    _fmt(seg.get("start_time")),
                    _fmt(seg.get("end_time")),
                    _fmt(seg.get("start_relative")),
                    _fmt(seg.get("end_relative")),
                ])
            _table(story, rows, [1.2 * cm, 4.0 * cm, 4.0 * cm, 3.0 * cm, 3.0 * cm], styles)

    # ── Korelacje ─────────────────────────────────────────────────────────────
    if isinstance(correlations, dict):
        story.append(Paragraph(_tr(lang, "spearman_heading"), base["Heading2"]))
        aliases = correlations.get("aliases") or []
        global_matrix = correlations.get("global_matrix")
        if isinstance(global_matrix, list) and isinstance(aliases, list) and aliases:
            story.append(Paragraph(_tr(lang, "global_matrix"), base["Heading3"]))
            corr_rows: list[list[str]] = [[""] + list(aliases)]
            for row_idx, alias in enumerate(aliases):
                row_vals = global_matrix[row_idx] if row_idx < len(global_matrix) else []
                corr_rows.append([alias] + [_fmt(v) for v in (row_vals if isinstance(row_vals, list) else [])])
            cell_w = min(2.5 * cm, 16.6 * cm / max(len(aliases) + 1, 1))
            _table(story, corr_rows, [cell_w for _ in range(len(aliases) + 1)], styles)

        per_segment = correlations.get("per_segment")
        if isinstance(per_segment, list) and per_segment:
            story.append(Paragraph(_tr(lang, "per_segment_corr"), base["Heading3"]))
            for seg_corr in per_segment:
                if not isinstance(seg_corr, dict):
                    continue
                story.append(Paragraph(
                    f"{_tr(lang, 'segment_label')} {_fmt(seg_corr.get('segment_no'))}  "
                    f"({_fmt(seg_corr.get('start_time'))} – {_fmt(seg_corr.get('end_time'))})",
                    base["BodyText"],
                ))
                matrix = seg_corr.get("matrix")
                if not isinstance(matrix, list) or not isinstance(aliases, list) or not aliases:
                    continue
                seg_rows_corr: list[list[str]] = [[""] + list(aliases)]
                for row_idx, alias in enumerate(aliases):
                    row_vals = matrix[row_idx] if row_idx < len(matrix) else []
                    seg_rows_corr.append([alias] + [_fmt(v) for v in (row_vals if isinstance(row_vals, list) else [])])
                cell_w = min(2.5 * cm, 16.6 * cm / max(len(aliases) + 1, 1))
                _table(story, seg_rows_corr, [cell_w for _ in range(len(aliases) + 1)], styles)

    # ── Trendy ────────────────────────────────────────────────────────────────
    if isinstance(trends, dict) and isinstance(trends.get("segments"), list):
        story.append(Paragraph(_tr(lang, "trends_heading"), base["Heading2"]))
        trend_aliases = trends.get("aliases") or []
        trend_rows: list[list[str]] = [[_tr(lang, "segment_label"), _tr(lang, "start"), _tr(lang, "end")] + list(trend_aliases)]
        for seg_trend in trends["segments"]:
            if not isinstance(seg_trend, dict):
                continue
            trend_vals = seg_trend.get("trends") if isinstance(seg_trend.get("trends"), dict) else {}
            trend_rows.append([
                _fmt(seg_trend.get("segment_no")),
                _fmt(seg_trend.get("start_time")),
                _fmt(seg_trend.get("end_time")),
                *[_fmt(trend_vals.get(a)) for a in trend_aliases],
            ])
        label_w = 1.4 * cm
        time_w = 3.0 * cm
        alias_w = max(1.5 * cm, (16.6 * cm - label_w - 2 * time_w) / max(len(trend_aliases), 1))
        _table(story, trend_rows, [label_w, time_w, time_w] + [alias_w for _ in trend_aliases], styles)

    # ── Wykresy z zakładki Analiza ────────────────────────────────────────────
    charts = _charts_for_stage(payload.get("chart_images") or [], STAGE_ANALYSIS_PL, STAGE_ANALYSIS_EN)
    if charts:
        story.append(Paragraph(_tr(lang, "analysis_charts"), base["Heading2"]))
        _embed_charts(story, base, charts)


# ─── Section: DANE CSV ───────────────────────────────────────────────────────

def _section_csv(story: list[Any], styles: dict[str, Any], payload: dict[str, Any], lang: str) -> None:
    base = styles["base"]
    story.append(PageBreak())
    story.append(Paragraph(_tr(lang, "csv_heading"), base["Heading1"]))
    story.append(Spacer(1, 0.2 * cm))

    csv_rows = payload.get("csv_rows")
    if not isinstance(csv_rows, list) or not csv_rows:
        story.append(Paragraph(_tr(lang, "no_csv_rows"), base["BodyText"]))
        return

    column_order: list[str] = []
    for row in csv_rows:
        if not isinstance(row, dict):
            continue
        for key in row.keys():
            if key not in column_order:
                column_order.append(key)
    if not column_order:
        story.append(Paragraph(_tr(lang, "no_csv_cols"), base["BodyText"]))
        return

    rows: list[list[str]] = [column_order]
    for row in csv_rows:
        if not isinstance(row, dict):
            continue
        rows.append([_fmt(row.get(col)) for col in column_order])

    col_w = max(1.4 * cm, 16.6 * cm / max(len(column_order), 1))
    _table(story, rows, [col_w for _ in column_order], styles)


# ─── Main entry point ────────────────────────────────────────────────────────

def render_report_pdf(output_path: Path, payload: dict[str, Any]) -> None:
    if getSampleStyleSheet is None or SimpleDocTemplate is None:
        raise RuntimeError("PDF rendering requires reportlab. Rebuild backend image.")
    _register_fonts()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _build_styles()
    base = styles["base"]
    lang = _resolve_lang(payload)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=1.2 * cm,
        leftMargin=1.2 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm,
        title=f"{_tr(lang, 'report_title')} {payload.get('project_name', '')}".strip(),
    )

    story: list[Any] = []

    # ── Strona tytułowa ───────────────────────────────────────────────────────
    story.append(Paragraph(_tr(lang, "report_title"), base["Title"]))
    story.append(Spacer(1, 0.3 * cm))
    _table(
        story,
        [
            [_tr(lang, "field"), _tr(lang, "value")],
            [_tr(lang, "project"), _fmt(payload.get("project_name"))],
            [_tr(lang, "description"), _fmt(payload.get("project_description"))],
            [_tr(lang, "generated_at"), _fmt(payload.get("generated_at"))],
            [_tr(lang, "signals"), _fmt(payload.get("dataset_aliases"))],
            [_tr(lang, "selected_segments"), _fmt(payload.get("segment_numbers"))],
        ],
        [5.0 * cm, 11.6 * cm],
        styles,
    )

    _section_import(story, styles, payload, lang)
    _section_cleaning(story, styles, payload, lang)
    _section_scaling(story, styles, payload, lang)
    _section_analysis(story, styles, payload, lang)
    _section_csv(story, styles, payload, lang)

    doc.build(story)
