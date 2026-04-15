import { useEffect, useMemo, useState } from "react";
import type { EChartsOption } from "echarts";
import ReactECharts from "echarts-for-react";

import {
  API_BASE,
  CorrelationResponse,
  Dataset,
  ExportResponse,
  PipelineConfig,
  PreviewResponse,
  Project,
  ProjectDetails,
  ReportChartImage,
  ReportPdfResponse,
  SegmentResponse,
  TrendResponse,
  analyzeCorrelations,
  analyzeSegments,
  analyzeTrends,
  createProject,
  deleteDataset,
  deleteProject,
  defaultPipelineConfig,
  exportSegments,
  exportReportPdf,
  getProject,
  listProjects,
  patchDataset,
  patchProject,
  previewPipeline,
  saveVersion,
  uploadDatasets
} from "./lib/api";

type Language = "pl" | "en";

type UploadDraft = {
  file: File;
  alias: string;
  color: string;
};

type PlotLayout = "grid" | "stacked";
type BusyProgress = {
  detail: string;
  step: number;
  total: number;
};

type CleaningFilterConfigKey =
  | "clean_filter_physiological_range"
  | "clean_filter_zscore"
  | "clean_filter_jump"
  | "clean_filter_iqr"
  | "clean_filter_butterworth";

const SCIENTIFIC_PALETTE = ["#003049", "#0077b6", "#0a9396", "#94d2bd", "#ee9b00", "#bb3e03", "#9b2226"] as const;
const AUTO_PREVIEW_STEPS = new Set(["import", "clean", "scale"]);
const MAX_MANUAL_SEGMENT_K = 20;

const STEPS = [
  { key: "import", pl: "Import", en: "Import" },
  { key: "clean", pl: "Czyszczenie", en: "Cleaning" },
  { key: "scale", pl: "Skalowanie", en: "Scaling" },
  { key: "analysis", pl: "Analiza", en: "Analysis" }
] as const;

const LABELS = {
  pl: {
    title: "GSR Interactive Analyzer",
    subtitle: "Interaktywny analizator GSR",
    dashboardTitle: "Dashboard projektów",
    dashboardSubtitle: "Utwórz nowy projekt albo wybierz istniejący, aby kontynuować analizę.",
    createProject: "Nowy projekt",
    projectName: "Nazwa projektu",
    projectDescription: "Opis",
    projectList: "Projekty",
    createdAt: "Utworzono",
    updatedAt: "Aktualizacja",
    noProjects: "Brak zapisanych projektów. Utwórz pierwszy projekt, aby zacząć.",
    noDescription: "Brak opisu",
    openProject: "Otwórz",
    deleteProject: "Usuń projekt",
    deleteSignal: "Usuń sygnał",
    editSignalName: "Edytuj nazwę",
    deleteAction: "Usuń",
    saveAction: "Zapisz",
    cancelAction: "Anuluj",
    clickToEdit: "Kliknij nazwę, aby edytować",
    deleteProjectConfirm: "Czy na pewno usunąć projekt?",
    deleteSignalConfirm: "Czy na pewno usunąć sygnał?",
    backToDashboard: "Wróć do dashboardu",
    files: "Pliki CSV",
    upload: "Wgraj do projektu",
    alias: "Alias",
    datasetsInProject: "Sygnały w projekcie",
    runPreview: "Odśwież podgląd",
    applySettings: "Zastosuj ustawienia",
    saveVersion: "Zapisz wersję",
    autosaveSaving: "Autozapis: zapisywanie...",
    autosaveSaved: "Autozapis: zapisano",
    autosaveError: "Autozapis: błąd",
    selectedSignals: "Porównywane sygnały",
    runSegmentation: "Uruchom segmentację",
    runCorrelations: "Policz korelacje",
    runTrends: "Policz trendy",
    runExport: "Eksportuj CSV segmentów",
    runPdfReport: "Generuj raport PDF",
    applyScaling: "Zastosuj skalowanie",
    undoScaling: "Cofnij skalowanie",
    scalingStepHint: "Po włączeniu skalowania segmentacja działa na skali względnej (0..1).",
    downsampleFactor: "Interwał downsamplingu (s)",
    scaleDownsampleHint:
      "Interwał downsamplingu definiuje próbkowanie czasowe: 1 s = 1 Hz, 2 s = co 2 sekundy itd. Pozwala redukować liczbę punktów do analizy przez wielokrotności sekundy przy zachowaniu trendu sygnału.",
    overlayTitle: "Nałożenie sygnałów",
    cleanControls: "Panel czyszczenia",
    scaleControls: "Panel skalowania",
    analysisControls: "Panel analizy",
    cleanedSignalsTitle: "Sygnały po czyszczeniu",
    scaledSignalsTitle: "Sygnały po skalowaniu",
    rawSignalsTitle: "Sygnały RAW (import)",
    medianKernel: "Rozmiar okna (próbki)",
    medianFilterTitle: "Filtr medianowy",
    cleanFiltersTitle: "Filtry czyszczenia",
    cleanFiltersHint:
      "Filtry działają na etapie usuwania artefaktów przed interpolacją. Odznaczenie wyłącza dany warunek detekcji.",
    filterPhysioTitle: "Zakres fizjologiczny",
    filterPhysioDescription: "Odrzuca wartości poza typowym zakresem GSR (0.5-20 uS).",
    filterPhysioHint: "Chroni przed wartościami niefizjologicznymi wynikającymi np. z błędu pomiaru lub awarii sensora.",
    filterZscoreTitle: "Odchylenie Z-score",
    filterZscoreDescription: "Odrzuca punkty statystycznie odstające względem całego sygnału.",
    filterZscoreHint: "Im większa odchyłka od średniej (w SD), tym większa szansa, że punkt jest artefaktem.",
    filterJumpTitle: "Nagłe skoki",
    filterJumpDescription: "Odrzuca próbki z nienaturalnie dużą zmianą między kolejnymi punktami.",
    filterJumpHint: "Pomaga usuwać ostre skoki amplitudy, typowe dla ruchu elektrody lub zakłóceń chwilowych.",
    filterIqrTitle: "Zakres kwartylowy (IQR)",
    filterIqrDescription: "Odrzuca punkty poza zakresem kwartylowym [Q1-1.5*IQR, Q3+1.5*IQR].",
    filterIqrHint: "Filtrowanie IQR jest odporne na rozkłady nienormalne i dobrze wyłapuje ogony rozkładu.",
    filterButterworthTitle: "Filtr Butterwortha",
    filterButterworthDescription: "Wygładza sygnał filtrem dolnoprzepustowym po interpolacji braków.",
    filterButterworthHint: "Usuwa wysokoczęstotliwościowy szum i zostawia wolniejsze zmiany sygnału GSR.",
    scalingModeTitle: "Skalowanie",
    segmentationSettingsTitle: "Segmentacja",
    segmentWindow: "Okno (s)",
    segmentKOverride: "Liczba segmentów k",
    segmentKOverrideAuto: "auto",
    segmentKPerSignal: "Ręczne k per sygnał",
    segmentKPerSignalHint:
      "Każdy sygnał może mieć własne ręczne k. Wartość 0 oznacza auto (elbow) dla danego sygnału.",
    segmentKOverrideHint:
      "Wartość 0 = auto (elbow). Wartość >0 wymusza ręczne k dla wszystkich sygnałów, niezależnie od automatycznego wyboru.",
    analysisRequiresScaling: "Włącz skalowanie w kroku Skalowanie, aby uruchomić segmentację i analizę segmentową.",
    relativeTimeLabel: "rel.",
    medianKernelHint:
      "Rozmiar okna filtra (w próbkach). Wartość 0 wyłącza filtr. Mała wartość (np. 3–11) zachowuje detale, ale słabiej redukuje szum. Duża wartość (np. 51–201) mocno wygładza sygnał. Używane są wyłącznie wartości nieparzyste — parzyste są automatycznie zaokrąglane w górę.",
    rangeStepHint:
      "Zakres czasu (w minutach) wyznacza fragment nagrania do analizy. Po imporcie sygnały są synchronizowane do wspólnego okna. Suwaki pozwalają zawęzić ten zakres, np. aby pominąć fazę rozgrzewki lub zakłócenia na końcu nagrania.",
    analysisStepHint:
      "Segmentacja dzieli każdy sygnał na jednorodne fragmenty algorytmem ruptures (Window + RBF). Optymalne k jest wybierane metodą elbow i weryfikowane kryterium BIC. Breakpointy z poszczególnych sygnałów są klastrowane — wspólne granice wskazują momenty zmian u wielu osób jednocześnie.",
    timeWindow: "Zakres czasu",
    visibleSignalsHint: "Zaznaczone sygnały będą przetwarzane i widoczne na wykresach. Odznaczenie sygnału wyklucza go z czyszczenia, skalowania i dalszej analizy.",
    scalingSignalsHint: "Zaznaczone sygnały przejdą normalizację Min-Max do zakresu 0–1 i będą porównywalne na wspólnym wykresie. Niezaznaczone sygnały zostaną pominięte.",
    analysisSignalsHint: "Wybrane sygnały wchodzą do algorytmu segmentacji (ruptures) i dalszych analiz: korelacji Spearmana, trendów liniowych i eksportu CSV. Odznaczenie wyklucza sygnał z obliczeń.",
    includedSignal: "W analizie",
    skippedSignal: "Pominięty",
    scalingActive: "Aktywne",
    scalingInactive: "Wyłączone",
    infoAriaLabel: "Więcej informacji",
    rangeFrom: "Od (min)",
    rangeTo: "Do (min)",
    busy: "Trwa obliczanie...",
    busyPreparing: "Przygotowanie żądania",
    busyComputing: "Liczenie etapu",
    busyFinishing: "Finalizacja odpowiedzi",
    progressLabel: "Postęp",
    pendingApplyNotice: "Masz niezastosowane zmiany ustawień. Kliknij „Zastosuj ustawienia” w panelu po lewej.",
    importRawHint: "Surowe dane GSR (przewodność skórna w µS) odczytane z plików CSV. Oś X to oryginalny czas nagrania. Przejdź do Czyszczenia, aby zsynchronizować sygnały, usunąć artefakty i zastosować filtrację.",
    nothingYet: "Brak wyników dla tego kroku.",
    next: "Dalej",
    back: "Wstecz",
    create: "Utwórz",
    loadError: "Błąd",
    chooseFiles: "Wybierz pliki",
    segmentList: "Wykryte segmenty",
    segmentType: "Typ",
    segmentShared: "Wspólny",
    segmentIndividual: "Indywidualny",
    segmentContributors: "Aliasy",
    signalSegmentationTitle: "Segmentacja per sygnał",
    signalSegmentsTableTitle: "Segmenty sygnału",
    signalPreviewChart: "Sygnał z segmentami",
    segmentPreviewTitle: "Wykres segmentu",
    signalCostDropChart: "Spadek kosztu",
    signalBicChart: "Wykres BIC",
    signalBestK: "Wybrane k",
    signalElbowK: "elbow",
    signalBicK: "BIC",
    runFullAnalysis: "Automatyczna analiza",
    download: "Pobierz CSV",
    downloadPdf: "Pobierz PDF",
    cleanStepHint: "Filtr medianowy (medfilt) działa jako okno przesuwne: dla każdej próbki zastępuje wartość medianą z okna o podanej szerokości. Skutecznie usuwa szpilki i impulsy zakłóceniowe, zachowując ogólny kształt sygnału.",
    cleaningSummaryTitle: "Podsumowanie odrzuceń",
    cleaningSummaryHint:
      "Podsumowanie pokazuje wpływ czyszczenia na liczbę punktów: artefakty, zakres czasu i efekt downsamplingu dla wykresów analitycznych.",
    cleaningSummarySignal: "Sygnał",
    cleaningSummaryArtifacts: "Artefakty odrzucone",
    cleaningSummaryOutsideRange: "Poza zakresem czasu",
    cleaningSummaryInChart: "Punkty na wykresie clean",
    cleaningSummaryTotal: "Suma",
    cleaningSummaryDownsample: "Downsampling (wspólny)",
    cleaningSummaryDropped: "pominięto",
    signalColor: "Kolor",
    cleanedViewHint: "Sygnał po usunięciu artefaktów (outlierów, skoków), interpolacji liniowej, filtrze dolnoprzepustowym Butterwortha i opcjonalnym filtrze medianowym. Oś X to czas względny (minuty) od momentu synchronizacji.",
    scaledViewHint: "Sygnał po normalizacji Min-Max do zakresu 0–1. Pozwala porównywać nagrania o różnych bazowych poziomach przewodności skórnej na wspólnej skali.",
    collapseSection: "Zwiń",
    expandSection: "Rozwiń",
    consensusChartTitle: "Konsensus grupowy (intensywność zmian)",
    consensusLabel: "Konsensus",
    segmentListHint: "Tabela wykrytych segmentów po klastrowaniu breakpointów ze wszystkich sygnałów. Typ 'Wspólny' = granica z ≥2 sygnałów, 'Indywidualny' = z jednego.",
    signalSegmentationHint: "Diagnostyka per sygnał: wykres z granicami segmentów, spadek kosztu (cost drop) i BIC. Punkt przegięcia na wykresie kosztu (elbow) wskazuje optymalną liczbę segmentów k. BIC penalizuje zbyt dużą liczbę breakpointów.",
    consensusHint: "Intensywność zmian GSR obliczona jako różnica średnich i odchyleń standardowych w ruchomym oknie. Krzywa konsensusu = maksimum z wszystkich sygnałów. Szczyty = momenty największej grupowej reaktywności.",
    correlationsHint: "Macierz korelacji Spearmana (rangowej) między sygnałami — globalnie i per segment. Wartość +1 = zgodny wzrost/spadek, -1 = odwrotny przebieg, 0 = brak zależności monotonicznej.",
    trendsHint: "Mapa cieplna nachylenia regresji liniowej (slope) dopasowanej do każdego sygnału w każdym segmencie. Wartość dodatnia = wzrost poziomu GSR, ujemna = spadek. Pozwala ocenić kierunek zmian w poszczególnych odcinkach.",
    exportHint: "Eksportuje statystyki opisowe (count, mean, std, min, Q25, Q50, Q75, max) wartości sygnału w wybranych segmentach do pliku CSV. Przydatne do dalszej analizy w R lub SPSS.",
    segmentWindowHint: "Szerokość okna segmentacji (w sekundach) — minimalna długość segmentu i parametr okna algorytmu ruptures. Mniejsza wartość wykrywa krótsze zmiany, większa łączy drobne wahania w dłuższe fragmenty.",
    segmentKOverrideControlHint:
      "Wybór ręcznego k przydaje się, gdy minimum kosztu/BIC wypada dla większej liczby segmentów niż punkt elbow."
  },
  en: {
    title: "GSR Interactive Analyzer",
    subtitle: "Interactive GSR analyzer",
    dashboardTitle: "Project Dashboard",
    dashboardSubtitle: "Create a new project or open an existing one to continue.",
    createProject: "New project",
    projectName: "Project name",
    projectDescription: "Description",
    projectList: "Projects",
    createdAt: "Created",
    updatedAt: "Updated",
    noProjects: "No saved projects yet. Create one to get started.",
    noDescription: "No description",
    openProject: "Open",
    deleteProject: "Delete project",
    deleteSignal: "Delete signal",
    editSignalName: "Edit name",
    deleteAction: "Delete",
    saveAction: "Save",
    cancelAction: "Cancel",
    clickToEdit: "Click name to edit",
    deleteProjectConfirm: "Are you sure you want to delete this project?",
    deleteSignalConfirm: "Are you sure you want to delete this signal?",
    backToDashboard: "Back to dashboard",
    files: "CSV files",
    upload: "Upload to project",
    alias: "Alias",
    datasetsInProject: "Datasets in project",
    runPreview: "Refresh preview",
    applySettings: "Apply settings",
    saveVersion: "Save version",
    autosaveSaving: "Autosave: saving...",
    autosaveSaved: "Autosave: saved",
    autosaveError: "Autosave: error",
    selectedSignals: "Compared signals",
    runSegmentation: "Run segmentation",
    runCorrelations: "Compute correlations",
    runTrends: "Compute trends",
    runExport: "Export segment CSV",
    runPdfReport: "Generate PDF report",
    applyScaling: "Apply scaling",
    undoScaling: "Undo scaling",
    scalingStepHint: "When scaling is enabled, segmentation runs on relative scale (0..1).",
    downsampleFactor: "Downsampling interval (s)",
    scaleDownsampleHint:
      "Downsampling interval defines time-based sampling: 1 s = 1 Hz, 2 s = every 2 seconds, etc. It reduces points used for analysis via second multiples while preserving the signal trend.",
    overlayTitle: "Signal overlay",
    cleanControls: "Cleaning controls",
    scaleControls: "Scaling controls",
    analysisControls: "Analysis controls",
    cleanedSignalsTitle: "Cleaned signals",
    scaledSignalsTitle: "Scaled signals",
    rawSignalsTitle: "RAW signals (import)",
    medianKernel: "Window size (samples)",
    medianFilterTitle: "Median filter",
    cleanFiltersTitle: "Cleaning filters",
    cleanFiltersHint:
      "Filters run in the artifact-removal stage before interpolation. Unchecking disables a specific detection condition.",
    filterPhysioTitle: "Physiological range",
    filterPhysioDescription: "Rejects values outside the typical GSR range (0.5-20 uS).",
    filterPhysioHint: "Protects against non-physiological values caused by measurement glitches or sensor issues.",
    filterZscoreTitle: "Z-score deviation",
    filterZscoreDescription: "Rejects points that are statistical outliers against the full signal.",
    filterZscoreHint: "The farther from the mean (in SD units), the more likely a point is an artifact.",
    filterJumpTitle: "Abrupt jumps",
    filterJumpDescription: "Rejects samples with unnaturally large changes between consecutive points.",
    filterJumpHint: "Helps remove sudden spikes typically caused by electrode movement or transient interference.",
    filterIqrTitle: "Interquartile range (IQR)",
    filterIqrDescription: "Rejects points outside [Q1-1.5*IQR, Q3+1.5*IQR].",
    filterIqrHint: "IQR filtering is robust for non-normal distributions and catches heavy-tail points well.",
    filterButterworthTitle: "Butterworth filter",
    filterButterworthDescription: "Smooths the signal with a low-pass filter after interpolation.",
    filterButterworthHint: "Removes high-frequency noise and keeps slower GSR signal dynamics.",
    scalingModeTitle: "Scaling",
    segmentationSettingsTitle: "Segmentation",
    segmentWindow: "Window (s)",
    segmentKOverride: "Segment count k",
    segmentKOverrideAuto: "auto",
    segmentKPerSignal: "Manual k per signal",
    segmentKPerSignalHint:
      "Each signal can have its own manual k. Value 0 means auto (elbow) for that signal.",
    segmentKOverrideHint:
      "Value 0 = auto (elbow). Value >0 forces manual k for all signals regardless of automatic selection.",
    analysisRequiresScaling: "Enable scaling in the Scaling step to run segmentation and segment-based analysis.",
    relativeTimeLabel: "rel.",
    medianKernelHint:
      "Filter window size (in samples). 0 disables the filter. Small values (e.g. 3–11) preserve details but reduce noise less. Large values (e.g. 51–201) smooth more aggressively. Only odd values are used — even values are rounded up automatically.",
    rangeStepHint:
      "Time range (in minutes) defines which part of the recording is analyzed. After import, signals are synchronized to a common window. Use the sliders to narrow the range, e.g. to skip warm-up or end-of-session noise.",
    analysisStepHint:
      "Segmentation divides each signal into homogeneous segments using the ruptures algorithm (Window + RBF model). Optimal k is selected via the elbow method and verified with BIC. Breakpoints from individual signals are clustered — shared boundaries indicate moments of simultaneous change across participants.",
    timeWindow: "Time window",
    visibleSignalsHint: "Checked signals will be processed and visible in the charts. Unchecking a signal excludes it from cleaning, scaling, and downstream analysis.",
    scalingSignalsHint: "Checked signals are normalized to 0–1 range using Min-Max scaling and become comparable on a shared chart. Unchecked signals are excluded from charts and further analysis.",
    analysisSignalsHint: "Selected signals are fed into the segmentation algorithm (ruptures) and all downstream analyses: Spearman correlations, linear trends, and CSV export. Unchecking excludes from calculations.",
    includedSignal: "Included",
    skippedSignal: "Skipped",
    scalingActive: "Enabled",
    scalingInactive: "Disabled",
    infoAriaLabel: "More information",
    rangeFrom: "From (min)",
    rangeTo: "To (min)",
    busy: "Processing...",
    busyPreparing: "Preparing request",
    busyComputing: "Computing stage",
    busyFinishing: "Finalizing response",
    progressLabel: "Progress",
    pendingApplyNotice: "You have unapplied setting changes. Click 'Apply settings' in the left panel.",
    importRawHint: "Raw GSR data (skin conductance in µS) read directly from CSV files. X-axis shows the original recording time. Proceed to Cleaning to synchronize signals, remove artifacts, and apply filtering.",
    nothingYet: "No results for this step yet.",
    next: "Next",
    back: "Back",
    create: "Create",
    loadError: "Error",
    chooseFiles: "Choose files",
    segmentList: "Detected segments",
    segmentType: "Type",
    segmentShared: "Shared",
    segmentIndividual: "Individual",
    segmentContributors: "Aliases",
    signalSegmentationTitle: "Per-signal segmentation",
    signalSegmentsTableTitle: "Signal segments",
    signalPreviewChart: "Signal with segments",
    segmentPreviewTitle: "Segment chart",
    signalCostDropChart: "Cost drop",
    signalBicChart: "BIC chart",
    signalBestK: "Selected k",
    signalElbowK: "elbow",
    signalBicK: "BIC",
    runFullAnalysis: "Automatic analysis",
    download: "Download CSV",
    downloadPdf: "Download PDF",
    cleanStepHint: "The median filter (medfilt) works as a sliding window: for each sample, it replaces the value with the median of the surrounding window. Effectively removes spikes and impulse noise while preserving the overall signal shape.",
    cleaningSummaryTitle: "Cleaning summary",
    cleaningSummaryHint:
      "This summary shows how cleaning affects point counts: rejected artifacts, time-window exclusions, and downsampling impact for analysis charts.",
    cleaningSummarySignal: "Signal",
    cleaningSummaryArtifacts: "Rejected artifacts",
    cleaningSummaryOutsideRange: "Outside time range",
    cleaningSummaryInChart: "Points on clean chart",
    cleaningSummaryTotal: "Total",
    cleaningSummaryDownsample: "Downsampling (shared)",
    cleaningSummaryDropped: "dropped",
    signalColor: "Color",
    cleanedViewHint: "Signal after artifact removal (outliers, jumps), linear interpolation, Butterworth low-pass filter, and optional median filter. X-axis is relative time (minutes) from synchronization.",
    scaledViewHint: "Signal after Min-Max normalization to 0–1 range. Allows comparing recordings with different baseline skin conductance levels on a shared scale.",
    collapseSection: "Collapse",
    expandSection: "Expand",
    consensusChartTitle: "Group consensus (change intensity)",
    consensusLabel: "Consensus",
    segmentListHint: "Table of detected segments after clustering breakpoints from all signals. 'Shared' = boundary from ≥2 signals, 'Individual' = from a single signal.",
    signalSegmentationHint: "Per-signal diagnostics: signal chart with segment boundaries, cost drop, and BIC plots. The elbow point on the cost chart indicates the optimal number of segments k. BIC penalizes too many breakpoints.",
    consensusHint: "GSR change intensity computed as the difference of means and standard deviations in a sliding window. Consensus curve = maximum across all signals. Peaks = moments of highest group reactivity.",
    correlationsHint: "Spearman rank correlation matrix between signals — globally and per segment. +1 = concordant increase/decrease, -1 = opposite trend, 0 = no monotonic relationship.",
    trendsHint: "Heatmap of linear regression slope fitted to each signal in each segment. Positive = GSR level increase, negative = decrease. Helps assess the direction of changes in each time segment.",
    exportHint: "Exports descriptive statistics (count, mean, std, min, Q25, Q50, Q75, max) of signal values in selected segments to a CSV file. Useful for further statistical analysis in R or SPSS.",
    segmentWindowHint: "Segmentation window width (in seconds) — minimum segment length and ruptures algorithm window parameter. Smaller values detect shorter changes, larger values merge minor fluctuations into longer segments.",
    segmentKOverrideControlHint:
      "Manual k is useful when cost/BIC minimum suggests more segments than the elbow point."
  }
} as const;

function toAlias(fileName: string): string {
  return fileName.replace(/\.[^.]+$/, "").replace(/[^a-zA-Z0-9_-]+/g, "_").slice(0, 60) || "signal";
}

function clampRange(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function normalizeMedianKernel(value: number): number {
  if (!Number.isFinite(value)) {
    return 0;
  }
  const rounded = Math.round(value);
  const clamped = clampRange(rounded, 0, 401);
  if (clamped === 0) {
    return 0;
  }
  if (clamped % 2 !== 0) {
    return clamped;
  }
  return clamped === 401 ? 399 : clamped + 1;
}

function normalizeDownsampleIntervalSeconds(value: number): number {
  if (!Number.isFinite(value)) {
    return 1;
  }
  return Math.max(1, Math.min(120, Math.round(value)));
}

function normalizeSegmentKOverride(value: number | null | undefined): number | null {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return null;
  }
  const rounded = Math.round(value);
  if (rounded <= 0) {
    return null;
  }
  return clampRange(rounded, 1, MAX_MANUAL_SEGMENT_K);
}

function normalizeSegmentKOverrides(overrides: Record<string, unknown> | null | undefined): Record<string, number> {
  if (!overrides || typeof overrides !== "object") {
    return {};
  }
  const normalized: Record<string, number> = {};
  for (const [alias, rawValue] of Object.entries(overrides)) {
    const numericValue = typeof rawValue === "number" ? rawValue : Number(rawValue);
    const normalizedValue = normalizeSegmentKOverride(numericValue);
    if (normalizedValue !== null) {
      normalized[alias] = normalizedValue;
    }
  }
  return normalized;
}

function formatDate(value: string, language: Language): string {
  const locale = language === "pl" ? "pl-PL" : "en-US";
  return new Intl.DateTimeFormat(locale, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  }).format(new Date(value));
}

function formatClockTime(value: string, language: Language): string {
  const plainTimeMatch = value.match(/^(\d{2}:\d{2}:\d{2})(?::\d{1,6})?$/);
  if (plainTimeMatch) {
    return plainTimeMatch[1];
  }

  const parsed = new Date(value);
  if (!Number.isNaN(parsed.getTime())) {
    const locale = language === "pl" ? "pl-PL" : "en-US";
    return new Intl.DateTimeFormat(locale, {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false
    }).format(parsed);
  }

  return value.replace(/^(.+?)(?:[:.,]\d{1,6})$/, "$1");
}

function formatRelativeTime(minutes: number): string {
  if (!Number.isFinite(minutes)) {
    return "";
  }

  const totalSeconds = Math.max(0, Math.round(minutes * 60));
  const hours = Math.floor(totalSeconds / 3600);
  const mins = Math.floor((totalSeconds % 3600) / 60);
  const secs = totalSeconds % 60;

  if (hours > 0) {
    return `${hours}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

function formatCountWithPercent(value: number, total: number): string {
  const safeValue = Number.isFinite(value) ? Math.max(0, Math.round(value)) : 0;
  const safeTotal = Number.isFinite(total) ? Math.max(0, Math.round(total)) : 0;
  const percent = safeTotal > 0 ? ((safeValue / safeTotal) * 100).toFixed(1) : "0.0";
  return `${safeValue} (${percent}%)`;
}

function normalizeConfig(config?: Partial<PipelineConfig> | null): PipelineConfig {
  const merged = {
    ...defaultPipelineConfig(),
    ...config,
    signal_colors: config?.signal_colors ?? {},
    scaling_enabled: true
  };
  return {
    ...merged,
    segment_k_override: normalizeSegmentKOverride(merged.segment_k_override),
    segment_k_overrides: normalizeSegmentKOverrides(merged.segment_k_overrides as Record<string, unknown> | undefined)
  };
}

function colorByIndex(index: number): string {
  return SCIENTIFIC_PALETTE[index % SCIENTIFIC_PALETTE.length];
}

function InfoTip({ content, label }: { content: string; label: string }) {
  return (
    <span className="info-tip" tabIndex={0} aria-label={label}>
      <span className="info-tip-icon" aria-hidden="true">
        i
      </span>
      <span className="info-tip-bubble" role="tooltip">
        {content}
      </span>
    </span>
  );
}

export default function App() {
  const [language, setLanguage] = useState<Language>("pl");
  const t = LABELS[language];

  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProject, setActiveProject] = useState<ProjectDetails | null>(null);
  const [newProjectName, setNewProjectName] = useState("");
  const [newProjectDescription, setNewProjectDescription] = useState("");

  const [uploadDrafts, setUploadDrafts] = useState<UploadDraft[]>([]);
  const [selectedAliases, setSelectedAliases] = useState<string[]>([]);
  const [draftSelectedAliases, setDraftSelectedAliases] = useState<string[]>([]);

  const initialPipelineConfig = useMemo(() => normalizeConfig(defaultPipelineConfig()), []);
  const [config, setConfig] = useState<PipelineConfig>(initialPipelineConfig);
  const [draftConfig, setDraftConfig] = useState<PipelineConfig>(initialPipelineConfig);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [segments, setSegments] = useState<SegmentResponse | null>(null);
  const [correlations, setCorrelations] = useState<CorrelationResponse | null>(null);
  const [trends, setTrends] = useState<TrendResponse | null>(null);
  const [exportData, setExportData] = useState<ExportResponse | null>(null);
  const [reportData, setReportData] = useState<ReportPdfResponse | null>(null);
  const [selectedSegmentNumbers, setSelectedSegmentNumbers] = useState<number[]>([]);

  const [wizardStep, setWizardStep] = useState(0);
  const [busyLabel, setBusyLabel] = useState<string | null>(null);
  const [busyProgress, setBusyProgress] = useState<BusyProgress | null>(null);
  const [lastSegmentSignature, setLastSegmentSignature] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [autosaveState, setAutosaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [editingDatasetId, setEditingDatasetId] = useState<string | null>(null);
  const [editingDatasetAlias, setEditingDatasetAlias] = useState("");
  const [collapsedAnalysisSections, setCollapsedAnalysisSections] = useState<Record<string, boolean>>({});

  const minRange = 0;
  const maxRange = preview?.range.to ?? 100;

  const visibleRangeFrom = clampRange(draftConfig.time_range_from ?? minRange, minRange, maxRange);
  const visibleRangeTo = clampRange(draftConfig.time_range_to ?? maxRange, visibleRangeFrom, maxRange);
  const medianKernelSliderValue = normalizeMedianKernel(draftConfig.median_kernel);

  const refreshProjects = async () => {
    const loaded = await listProjects();
    setProjects(loaded);
  };

  const syncActiveProjectFromBackend = async (projectId: string) => {
    const details = await getProject(projectId);
    setActiveProject(details);
    const allowed = new Set(details.datasets.map((dataset) => dataset.alias));
    setSelectedAliases((previous) => Array.from(new Set(previous.filter((alias) => allowed.has(alias)))));
    setDraftSelectedAliases((previous) => Array.from(new Set(previous.filter((alias) => allowed.has(alias)))));
  };

  const resetDerivedResults = () => {
    setPreview(null);
    setSegments(null);
    setCorrelations(null);
    setTrends(null);
    setExportData(null);
    setReportData(null);
    setSelectedSegmentNumbers([]);
    setLastSegmentSignature(null);
  };

  const openProject = async (projectId: string) => {
    setError(null);
    const details = await getProject(projectId);
    const normalizedConfig = normalizeConfig(details.pipeline_config);
    setActiveProject(details);
    setConfig(normalizedConfig);
    setDraftConfig(normalizedConfig);
    const allAliases = details.datasets.map((dataset) => dataset.alias);
    setSelectedAliases(allAliases);
    setDraftSelectedAliases(allAliases);
    setUploadDrafts([]);
    resetDerivedResults();
    setWizardStep(0);
    setEditingDatasetId(null);
    setEditingDatasetAlias("");
  };

  const goToDashboard = () => {
    setActiveProject(null);
    setBusyLabel(null);
    setBusyProgress(null);
    setError(null);
    setEditingDatasetId(null);
    setEditingDatasetAlias("");
  };

  const refreshActiveProjectAfterDatasetChange = async (
    projectId: string,
    rename?: { from: string; to: string }
  ) => {
    const details = await getProject(projectId);
    const normalizedConfig = normalizeConfig(details.pipeline_config);
    setActiveProject(details);
    setConfig(normalizedConfig);
    setDraftConfig(normalizedConfig);
    setSelectedAliases((previous) => {
      const renamedAliases = rename
        ? previous.map((alias) => (alias === rename.from ? rename.to : alias))
        : previous;
      const allowed = new Set(details.datasets.map((dataset) => dataset.alias));
      return Array.from(new Set(renamedAliases.filter((alias) => allowed.has(alias))));
    });
    setDraftSelectedAliases((previous) => {
      const renamedAliases = rename
        ? previous.map((alias) => (alias === rename.from ? rename.to : alias))
        : previous;
      const allowed = new Set(details.datasets.map((dataset) => dataset.alias));
      return Array.from(new Set(renamedAliases.filter((alias) => allowed.has(alias))));
    });
    resetDerivedResults();
    setEditingDatasetId(null);
    setEditingDatasetAlias("");
  };

  useEffect(() => {
    refreshProjects().catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!activeProject) {
      return;
    }

    setAutosaveState("saving");
    const timeout = window.setTimeout(async () => {
      try {
        await patchProject(activeProject.id, { pipeline_config: config });
        await syncActiveProjectFromBackend(activeProject.id);
        await refreshProjects();
        setAutosaveState("saved");
      } catch {
        setAutosaveState("error");
      }
    }, 700);

    return () => window.clearTimeout(timeout);
  }, [activeProject?.id, config]);

  useEffect(() => {
    if (!segments) {
      return;
    }
    setSelectedSegmentNumbers(segments.segments.map((segment) => segment.segment_no));
  }, [segments]);

  const updateDraftConfig = (patch: Partial<PipelineConfig>) => {
    setDraftConfig((prev) => normalizeConfig({ ...prev, ...patch }));
  };

  const filteredAliases = useMemo(() => {
    if (!activeProject) {
      return [];
    }
    const allowed = new Set(activeProject.datasets.map((dataset) => dataset.alias));
    return selectedAliases.filter((alias) => allowed.has(alias));
  }, [activeProject, selectedAliases]);

  const filteredDraftAliases = useMemo(() => {
    if (!activeProject) {
      return [];
    }
    const allowed = new Set(activeProject.datasets.map((dataset) => dataset.alias));
    return draftSelectedAliases.filter((alias) => allowed.has(alias));
  }, [activeProject, draftSelectedAliases]);

  const applyConfigChanges = () => {
    const normalizedDraft = normalizeConfig(draftConfig);
    setDraftConfig(normalizedDraft);
    setConfig(normalizedDraft);
    setDraftSelectedAliases(filteredDraftAliases);
    setSelectedAliases(filteredDraftAliases);
  };

  const hasPendingConfigChanges = useMemo(() => {
    const configChanged = JSON.stringify(draftConfig) !== JSON.stringify(config);
    const appliedAliasesSignature = JSON.stringify([...filteredAliases].sort());
    const draftAliasesSignature = JSON.stringify([...filteredDraftAliases].sort());
    return configChanged || appliedAliasesSignature !== draftAliasesSignature;
  }, [config, draftConfig, filteredAliases, filteredDraftAliases]);

  const sortedProjects = useMemo(
    () =>
      [...projects].sort(
        (left, right) => new Date(right.updated_at).getTime() - new Date(left.updated_at).getTime()
      ),
    [projects]
  );

  const currentStep = STEPS[wizardStep]?.key;

  const signalColors = useMemo(() => normalizeConfig(draftConfig).signal_colors, [draftConfig]);
  const scalingEnabled = true;
  const totalSignalCount = activeProject?.datasets.length ?? 0;
  const focusedSidebarLayout = currentStep === "clean" || currentStep === "scale" || currentStep === "analysis";
  const scalePreviewTitle = scalingEnabled ? t.scaledSignalsTitle : t.cleanedSignalsTitle;
  const cleaningFilterControls: Array<{
    key: CleaningFilterConfigKey;
    title: string;
    description: string;
    hint: string;
  }> = [
    {
      key: "clean_filter_physiological_range",
      title: t.filterPhysioTitle,
      description: t.filterPhysioDescription,
      hint: t.filterPhysioHint,
    },
    {
      key: "clean_filter_zscore",
      title: t.filterZscoreTitle,
      description: t.filterZscoreDescription,
      hint: t.filterZscoreHint,
    },
    {
      key: "clean_filter_jump",
      title: t.filterJumpTitle,
      description: t.filterJumpDescription,
      hint: t.filterJumpHint,
    },
    {
      key: "clean_filter_iqr",
      title: t.filterIqrTitle,
      description: t.filterIqrDescription,
      hint: t.filterIqrHint,
    },
    {
      key: "clean_filter_butterworth",
      title: t.filterButterworthTitle,
      description: t.filterButterworthDescription,
      hint: t.filterButterworthHint,
    },
  ];
  const analysisActionsDisabled = Boolean(busyLabel);
  const analysisSignature = useMemo(
    () =>
      JSON.stringify({
        projectId: activeProject?.id ?? "",
        aliases: filteredAliases,
        config: {
          median_kernel: config.median_kernel,
          scaling_enabled: config.scaling_enabled,
          scaling_method: config.scaling_method,
          clean_filter_physiological_range: config.clean_filter_physiological_range,
          clean_filter_zscore: config.clean_filter_zscore,
          clean_filter_jump: config.clean_filter_jump,
          clean_filter_iqr: config.clean_filter_iqr,
          clean_filter_butterworth: config.clean_filter_butterworth,
          downsample_interval_seconds: config.downsample_interval_seconds,
          segment_width: config.segment_width,
          segment_k_override: config.segment_k_override,
          segment_k_overrides: config.segment_k_overrides,
          cluster_tolerance_seconds: config.cluster_tolerance_seconds,
          downsample_factor: config.downsample_factor,
          time_range_from: config.time_range_from,
          time_range_to: config.time_range_to
        }
      }),
    [
      activeProject?.id,
      config.clean_filter_butterworth,
      config.clean_filter_iqr,
      config.clean_filter_jump,
      config.clean_filter_physiological_range,
      config.clean_filter_zscore,
      config.cluster_tolerance_seconds,
      config.downsample_interval_seconds,
      config.downsample_factor,
      config.median_kernel,
      config.segment_k_override,
      config.segment_k_overrides,
      config.scaling_enabled,
      config.scaling_method,
      config.segment_width,
      config.time_range_from,
      config.time_range_to,
      filteredAliases
    ]
  );
  const mainPanelBusy = Boolean(activeProject && busyProgress);

  useEffect(() => {
    if (!activeProject) {
      return;
    }
    setSegments(null);
    setCorrelations(null);
    setTrends(null);
    setExportData(null);
    setReportData(null);
    setSelectedSegmentNumbers([]);
    setLastSegmentSignature(null);
  }, [activeProject?.id, analysisSignature]);

  const toggleSelectedAlias = (alias: string, checked: boolean) => {
    setDraftSelectedAliases((prev) => {
      if (checked) {
        return prev.includes(alias) ? prev : [...prev, alias];
      }
      return prev.filter((value) => value !== alias);
    });
  };

  const setBusyPhase = (detail: string, step: number, total = 3) => {
    setBusyProgress({ detail, step, total });
  };

  const toggleAnalysisSection = (sectionKey: string) => {
    setCollapsedAnalysisSections((prev) => ({ ...prev, [sectionKey]: !prev[sectionKey] }));
  };

  const isAnalysisSectionCollapsed = (sectionKey: string) => Boolean(collapsedAnalysisSections[sectionKey]);

  const createNewProject = async () => {
    if (!newProjectName.trim()) {
      return;
    }
    setError(null);
    setBusyLabel(t.createProject);
    try {
      const created = await createProject({
        name: newProjectName.trim(),
        description: newProjectDescription,
        ui_language: "pl,en"
      });
      await refreshProjects();
      await openProject(created.id);
      setNewProjectName("");
      setNewProjectDescription("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyLabel(null);
    }
  };

  const handleProjectDelete = async (project: Project) => {
    if (!window.confirm(t.deleteProjectConfirm)) {
      return;
    }
    setError(null);
    setBusyLabel(t.deleteProject);
    try {
      await deleteProject(project.id);
      await refreshProjects();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyLabel(null);
    }
  };

  const startDatasetRename = (dataset: Dataset) => {
    setEditingDatasetId(dataset.id);
    setEditingDatasetAlias(dataset.alias);
  };

  const cancelDatasetRename = () => {
    setEditingDatasetId(null);
    setEditingDatasetAlias("");
  };

  const commitDatasetRename = async (dataset: Dataset) => {
    if (!activeProject) {
      return;
    }
    const nextAlias = editingDatasetAlias.trim();
    if (!nextAlias || nextAlias === dataset.alias) {
      cancelDatasetRename();
      return;
    }
    setError(null);
    setBusyLabel(t.editSignalName);
    try {
      await patchDataset(activeProject.id, dataset.id, { alias: nextAlias });
      await refreshActiveProjectAfterDatasetChange(activeProject.id, { from: dataset.alias, to: nextAlias });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyLabel(null);
    }
  };

  const handleDatasetDelete = async (dataset: Dataset) => {
    if (!activeProject || !window.confirm(t.deleteSignalConfirm)) {
      return;
    }
    setError(null);
    setBusyLabel(t.deleteSignal);
    try {
      await deleteDataset(activeProject.id, dataset.id);
      await refreshActiveProjectAfterDatasetChange(activeProject.id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyLabel(null);
    }
  };

  useEffect(() => {
    if (!activeProject || filteredAliases.length === 0) {
      return;
    }
    if (!currentStep || !AUTO_PREVIEW_STEPS.has(currentStep)) {
      return;
    }

    const timeout = window.setTimeout(async () => {
      setError(null);
      setBusyLabel(t.runPreview);
      setBusyPhase(t.busyPreparing, 1);
      try {
        setBusyPhase(t.busyComputing, 2);
        const payload = await previewPipeline(activeProject.id, {
          config,
          dataset_aliases: filteredAliases
        });
        setPreview(payload);
        setBusyPhase(t.busyFinishing, 3);
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setBusyProgress(null);
        setBusyLabel(null);
      }
    }, 300);

    return () => window.clearTimeout(timeout);
  }, [
    activeProject?.id,
    config,
    currentStep,
    filteredAliases,
    t.busyComputing,
    t.busyFinishing,
    t.busyPreparing,
    t.runPreview
  ]);

  const runSegmentation = async (mode: "auto" | "manual" = "manual") => {
    if (!activeProject || filteredAliases.length === 0 || !scalingEnabled || hasPendingConfigChanges) {
      return;
    }
    setError(null);
    const totalSteps = mode === "auto" ? 5 : 3;
    setBusyLabel(mode === "auto" ? t.runFullAnalysis : t.runSegmentation);
    setBusyPhase(t.busyPreparing, 1, totalSteps);
    try {
      setBusyPhase(t.runSegmentation, 2, totalSteps);
      const segmentPayload = await analyzeSegments(activeProject.id, {
        config,
        dataset_aliases: filteredAliases
      });
      setSegments(segmentPayload);
      setLastSegmentSignature(analysisSignature);

      if (mode === "manual") {
        setCorrelations(null);
        setTrends(null);
        setExportData(null);
        setReportData(null);
        setBusyPhase(t.busyFinishing, 3, totalSteps);
        return;
      }

      setBusyPhase(t.runCorrelations, 3, totalSteps);
      const correlationPayload = await analyzeCorrelations(activeProject.id, {
        config,
        dataset_aliases: filteredAliases
      });
      setCorrelations(correlationPayload);

      setBusyPhase(t.runTrends, 4, totalSteps);
      const trendPayload = await analyzeTrends(activeProject.id, {
        config,
        dataset_aliases: filteredAliases
      });
      setTrends(trendPayload);

      setBusyPhase(t.busyFinishing, 5, totalSteps);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyProgress(null);
      setBusyLabel(null);
    }
  };

  useEffect(() => {
    if (
      !activeProject ||
      currentStep !== "analysis" ||
      analysisActionsDisabled ||
      hasPendingConfigChanges ||
      filteredAliases.length === 0
    ) {
      return;
    }
    if (lastSegmentSignature === analysisSignature) {
      return;
    }

    const timeout = window.setTimeout(() => {
      void runSegmentation("auto");
    }, 180);

    return () => window.clearTimeout(timeout);
  }, [
    activeProject?.id,
    analysisActionsDisabled,
    analysisSignature,
    currentStep,
    filteredAliases.length,
    hasPendingConfigChanges,
    lastSegmentSignature
  ]);

  const runCorrelations = async () => {
    if (!activeProject || filteredAliases.length === 0 || !scalingEnabled || hasPendingConfigChanges) {
      return;
    }
    setError(null);
    setBusyLabel(t.runCorrelations);
    setBusyPhase(t.busyPreparing, 1);
    try {
      setBusyPhase(t.busyComputing, 2);
      const payload = await analyzeCorrelations(activeProject.id, {
        config,
        dataset_aliases: filteredAliases
      });
      setCorrelations(payload);
      setBusyPhase(t.busyFinishing, 3);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyProgress(null);
      setBusyLabel(null);
    }
  };

  const runTrends = async () => {
    if (!activeProject || filteredAliases.length === 0 || !scalingEnabled || hasPendingConfigChanges) {
      return;
    }
    setError(null);
    setBusyLabel(t.runTrends);
    setBusyPhase(t.busyPreparing, 1);
    try {
      setBusyPhase(t.busyComputing, 2);
      const payload = await analyzeTrends(activeProject.id, {
        config,
        dataset_aliases: filteredAliases
      });
      setTrends(payload);
      setBusyPhase(t.busyFinishing, 3);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyProgress(null);
      setBusyLabel(null);
    }
  };

  const runExport = async () => {
    if (
      !activeProject ||
      filteredAliases.length === 0 ||
      selectedSegmentNumbers.length === 0 ||
      !scalingEnabled ||
      hasPendingConfigChanges
    ) {
      return;
    }
    setError(null);
    setBusyLabel(t.runExport);
    setBusyPhase(t.busyPreparing, 1);
    try {
      setBusyPhase(t.busyComputing, 2);
      const payload = await exportSegments(activeProject.id, {
        config,
        dataset_aliases: filteredAliases,
        segment_numbers: selectedSegmentNumbers
      });
      setExportData(payload);
      setBusyPhase(t.busyFinishing, 3);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyProgress(null);
      setBusyLabel(null);
    }
  };

  const collectChartImages = (stagePrefix?: string): ReportChartImage[] => {
    const sanitizeChartTitle = (rawTitle: string | undefined, fallback: string) => {
      if (!rawTitle) {
        return fallback;
      }
      const cleaned = rawTitle
        .replace(/\s+/g, " ")
        .replace(/Policz korelacje/gi, "")
        .replace(/Policz trendy/gi, "")
        .replace(/Macierz korelacji Spearmana[\s\S]*/gi, "")
        .replace(/Mapa cieplna nachylenia regresji liniowej[\s\S]*/gi, "")
        .trim();
      return cleaned.length > 0 ? cleaned : fallback;
    };

    const uniqueImages: ReportChartImage[] = [];
    const seen = new Set<string>();
    const canvases = Array.from(document.querySelectorAll<HTMLCanvasElement>(".plot-card canvas, .card canvas"));
    canvases.forEach((canvas, index) => {
      const dataUrl = canvas.toDataURL("image/png");
      if (!dataUrl || seen.has(dataUrl)) {
        return;
      }
      const heading = canvas
        .closest(".plot-card, .card")
        ?.querySelector<HTMLElement>(".section-heading-main, h2, h3, h4, .plot-title")
        ?.textContent?.trim();
      const baseTitle = sanitizeChartTitle(heading, `Chart ${index + 1}`);
      uniqueImages.push({
        title: stagePrefix ? `${stagePrefix} - ${baseTitle}` : baseTitle,
        data_url: dataUrl
      });
      seen.add(dataUrl);
    });
    return uniqueImages;
  };



  const waitForChartsToRender = async (ms = 300) => {
    await new Promise<void>((resolve) => window.requestAnimationFrame(() => resolve()));
    await new Promise<void>((resolve) => window.requestAnimationFrame(() => resolve()));
    await new Promise<void>((resolve) => window.setTimeout(() => resolve(), ms));
  };

  const collectChartsAcrossProjectTabs = async (): Promise<ReportChartImage[]> => {
    const originalStep = wizardStep;
    const originalCollapsed = collapsedAnalysisSections;
    const all: ReportChartImage[] = [];
    const seen = new Set<string>();
    const stepMeta: Array<{ index: number; prefix: string }> = [
      { index: 0, prefix: "01 Import" },
      { index: 1, prefix: language === "pl" ? "02 Czyszczenie" : "02 Cleaning" },
      { index: 2, prefix: language === "pl" ? "03 Skalowanie" : "03 Scaling" },
      { index: 3, prefix: language === "pl" ? "04 Analiza" : "04 Analysis" }
    ];

    for (const step of stepMeta) {
      if (step.index === 3) {
        // Expand all analysis sections first, then wait, then navigate
        setCollapsedAnalysisSections({});
        await waitForChartsToRender(150);
      }
      setWizardStep(step.index);
      await waitForChartsToRender(step.index === 3 ? 500 : 300);
      const charts = collectChartImages(step.prefix);
      charts.forEach((chart) => {
        if (seen.has(chart.data_url)) {
          return;
        }
        seen.add(chart.data_url);
        all.push(chart);
      });
    }
    setWizardStep(originalStep);
    setCollapsedAnalysisSections(originalCollapsed);
    return all;
  };

  const runExportPdf = async () => {
    if (!activeProject || filteredAliases.length === 0 || !scalingEnabled || hasPendingConfigChanges) {
      return;
    }
    setError(null);
    setBusyLabel(t.runPdfReport);
    setBusyPhase(t.busyPreparing, 1);
    try {
      setBusyPhase(t.busyComputing, 2);
      const chartImages = await collectChartsAcrossProjectTabs();
      const payload = await exportReportPdf(activeProject.id, {
        config,
        dataset_aliases: filteredAliases,
        segment_numbers: selectedSegmentNumbers,
        project_name: activeProject.name,
        project_description: activeProject.description,
        ui_language: language,
        generated_at: new Date().toISOString(),
        preview,
        segments,
        correlations,
        trends,
        chart_images: chartImages
      });
      setReportData(payload);
      setBusyPhase(t.busyFinishing, 3);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyProgress(null);
      setBusyLabel(null);
    }
  };

  const triggerManualSave = async () => {
    if (!activeProject) {
      return;
    }
    setError(null);
    setBusyLabel(t.saveVersion);
    try {
      await saveVersion(activeProject.id, "manual-save");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyLabel(null);
    }
  };

  const uploadFilesToProject = async () => {
    if (!activeProject || uploadDrafts.length === 0) {
      return;
    }
    setError(null);
    setBusyLabel(t.upload);
    setBusyPhase(t.busyPreparing, 1);

    try {
      setBusyPhase(t.busyComputing, 2);
      await uploadDatasets(
        activeProject.id,
        uploadDrafts.map((draft) => draft.file),
        uploadDrafts.map((draft) => draft.alias)
      );
      const uploadedColors = Object.fromEntries(uploadDrafts.map((draft) => [draft.alias, draft.color]));
      const nextConfig = normalizeConfig({
        ...draftConfig,
        signal_colors: {
          ...(draftConfig.signal_colors ?? {}),
          ...uploadedColors
        }
      });
      await patchProject(activeProject.id, { pipeline_config: nextConfig });
      setConfig(nextConfig);
      setDraftConfig(nextConfig);
      await openProject(activeProject.id);
      setBusyPhase(t.busyFinishing, 3);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyProgress(null);
      setBusyLabel(null);
    }
  };

  const autosaveLabel =
    autosaveState === "saving"
      ? t.autosaveSaving
      : autosaveState === "saved"
        ? t.autosaveSaved
        : autosaveState === "error"
          ? t.autosaveError
          : "";

  const renderProcessedPlots = (source: "clean" | "scaled", showOverlay: boolean, layout: PlotLayout = "grid") => {
    if (!preview) {
      return <p className="muted">{t.nothingYet}</p>;
    }

    const stackedLayout = layout === "stacked";
    const chartHeight = stackedLayout ? 290 : 250;
    const preparedDatasets = preview.datasets.map((dataset, index) => {
      const points = dataset[source].filter((point) => {
        if (typeof point.x !== "number") {
          return false;
        }
        return point.x >= visibleRangeFrom && point.x <= visibleRangeTo;
      });
      return {
        alias: dataset.alias,
        color: signalColors[dataset.alias] ?? colorByIndex(index),
        points
      };
    });

    const overlayOption: EChartsOption = {
      animation: false,
      backgroundColor: "#f8fcfb",
      tooltip: {
        trigger: "axis",
        valueFormatter: (value) => (typeof value === "number" ? value.toFixed(4) : "")
      },
      legend: { top: 8, textStyle: { color: "#486581" } },
      grid: { left: 54, right: 22, top: 58, bottom: 40 },
      xAxis: {
        type: "value",
        name: "min",
        min: visibleRangeFrom,
        max: visibleRangeTo,
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } },
        nameTextStyle: { color: "#486581", fontWeight: 500 }
      },
      yAxis: {
        type: "value",
        name: source === "scaled" ? "scaled" : "uS",
        scale: true,
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } },
        nameTextStyle: { color: "#486581", fontWeight: 500 }
      },
      series: preparedDatasets.map((dataset) => ({
        type: "line",
        name: dataset.alias,
        showSymbol: false,
        sampling: "none",
        lineStyle: { color: dataset.color, width: 2 },
        data: dataset.points.map((point) => [point.x as number, point.y])
      }))
    };

    return (
      <div className={stackedLayout ? "plot-grid plot-grid-compact signal-stack-grid" : "plot-grid"}>
        {preparedDatasets.map((dataset) => {
          const previewOption: EChartsOption = {
            animation: false,
            backgroundColor: "#f8fcfb",
            tooltip: {
              trigger: "axis",
              valueFormatter: (value) => (typeof value === "number" ? value.toFixed(4) : "")
            },
            grid: { left: 54, right: 22, top: 22, bottom: 40 },
            xAxis: {
              type: "value",
              name: "min",
              min: visibleRangeFrom,
              max: visibleRangeTo,
              axisLine: { lineStyle: { color: "#8ea8bb" } },
              axisLabel: { color: "#486581" },
              splitLine: { lineStyle: { color: "#dce8f0" } },
              nameTextStyle: { color: "#486581", fontWeight: 500 }
            },
            yAxis: {
              type: "value",
              name: source === "scaled" ? "scaled" : "uS",
              scale: true,
              axisLine: { lineStyle: { color: "#8ea8bb" } },
              axisLabel: { color: "#486581" },
              splitLine: { lineStyle: { color: "#dce8f0" } },
              nameTextStyle: { color: "#486581", fontWeight: 500 }
            },
            series: [
              {
                type: "line",
                showSymbol: false,
                sampling: "none",
                lineStyle: { color: dataset.color, width: 2.1 },
                data: dataset.points.map((point) => [point.x as number, point.y])
              }
            ]
          };

          return (
            <div className={stackedLayout ? "plot-card signal-stack-card" : "plot-card"} key={dataset.alias}>
              <h4>{dataset.alias}</h4>
              <ReactECharts
                option={previewOption}
                notMerge
                lazyUpdate
                style={{ width: "100%", height: chartHeight }}
              />
            </div>
          );
        })}
        {showOverlay && preparedDatasets.length > 1 && (
          <div className="plot-card overlay-span">
            <h4>{t.overlayTitle}</h4>
            <ReactECharts option={overlayOption} notMerge lazyUpdate style={{ width: "100%", height: 310 }} />
          </div>
        )}
      </div>
    );
  };

  const renderRawPlots = () => {
    if (!preview) {
      return <p className="muted">{t.nothingYet}</p>;
    }

    const preparedDatasets = preview.datasets.map((dataset, index) => ({
      alias: dataset.alias,
      color: signalColors[dataset.alias] ?? colorByIndex(index),
      points: dataset.raw
    }));

    const overlayOption: EChartsOption = {
      animation: false,
      backgroundColor: "#f8fcfb",
      tooltip: {
        trigger: "axis",
        valueFormatter: (value) => (typeof value === "number" ? value.toFixed(4) : "")
      },
      legend: { top: 8, textStyle: { color: "#486581" } },
      grid: { left: 58, right: 22, top: 58, bottom: 40 },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } }
      },
      yAxis: {
        type: "value",
        name: "uS",
        scale: true,
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } },
        nameTextStyle: { color: "#486581", fontWeight: 500 }
      },
      series: preparedDatasets.map((dataset) => ({
        type: "line",
        name: dataset.alias,
        showSymbol: false,
        sampling: "none",
        lineStyle: { color: dataset.color, width: 1.8 },
        data: dataset.points.map((point) => [point.x, point.y])
      }))
    };

    return (
      <div className="plot-grid plot-grid-compact signal-stack-grid">
        {preparedDatasets.map((dataset) => {
          const chartOption: EChartsOption = {
            animation: false,
            backgroundColor: "#f8fcfb",
            tooltip: {
              trigger: "axis",
              valueFormatter: (value) => (typeof value === "number" ? value.toFixed(4) : "")
            },
            grid: { left: 58, right: 22, top: 22, bottom: 40 },
            xAxis: {
              type: "time",
              axisLine: { lineStyle: { color: "#8ea8bb" } },
              axisLabel: { color: "#486581" },
              splitLine: { lineStyle: { color: "#dce8f0" } }
            },
            yAxis: {
              type: "value",
              name: "uS",
              scale: true,
              axisLine: { lineStyle: { color: "#8ea8bb" } },
              axisLabel: { color: "#486581" },
              splitLine: { lineStyle: { color: "#dce8f0" } },
              nameTextStyle: { color: "#486581", fontWeight: 500 }
            },
            series: [
              {
                type: "line",
                showSymbol: false,
                sampling: "none",
                lineStyle: { color: dataset.color, width: 1.9 },
                data: dataset.points.map((point) => [point.x, point.y])
              }
            ]
          };
          return (
            <div className="plot-card signal-stack-card" key={`raw-${dataset.alias}`}>
              <h4>{dataset.alias}</h4>
              <ReactECharts option={chartOption} notMerge lazyUpdate style={{ width: "100%", height: 285 }} />
            </div>
          );
        })}

        {preparedDatasets.length > 1 && (
          <div className="plot-card overlay-span">
            <h4>{t.overlayTitle}</h4>
            <ReactECharts option={overlayOption} notMerge lazyUpdate style={{ width: "100%", height: 320 }} />
          </div>
        )}
      </div>
    );
  };

  const renderCleaningSummary = () => {
    const summary = preview?.cleaning_summary;
    if (!summary || !Array.isArray(summary.per_alias) || summary.per_alias.length === 0) {
      return null;
    }

    return (
      <div className="cleaning-summary-card">
        <div className="clean-plots-header cleaning-summary-header">
          <div className="section-heading-main">
            <h4>{t.cleaningSummaryTitle}</h4>
            <InfoTip content={t.cleaningSummaryHint} label={t.infoAriaLabel} />
          </div>
        </div>

        <table className="cleaning-summary-table">
          <thead>
            <tr>
              <th>{t.cleaningSummarySignal}</th>
              <th>{t.cleaningSummaryArtifacts}</th>
              <th>{t.cleaningSummaryOutsideRange}</th>
              <th>{t.cleaningSummaryInChart}</th>
            </tr>
          </thead>
          <tbody>
            {summary.per_alias.map((entry) => (
              <tr key={`cleaning-summary-${entry.alias}`}>
                <td>{entry.alias}</td>
                <td>{formatCountWithPercent(entry.artifact_rejected_points, entry.synced_points)}</td>
                <td>{formatCountWithPercent(entry.outside_time_window_points, entry.synced_points)}</td>
                <td>{formatCountWithPercent(entry.in_time_window_points, entry.synced_points)}</td>
              </tr>
            ))}
            <tr className="cleaning-summary-total-row">
              <td>{t.cleaningSummaryTotal}</td>
              <td>{formatCountWithPercent(summary.totals.artifact_rejected_points, summary.totals.synced_points)}</td>
              <td>{formatCountWithPercent(summary.totals.outside_time_window_points, summary.totals.synced_points)}</td>
              <td>{formatCountWithPercent(summary.totals.in_time_window_points, summary.totals.synced_points)}</td>
            </tr>
          </tbody>
        </table>
      </div>
    );
  };

  const renderScaleDownsampleInfo = () => {
    const totals = preview?.cleaning_summary?.totals;
    if (!totals) {
      return null;
    }

    return (
      <div className="cleaning-summary-card downsample-stage-card">
        <div className="clean-plots-header cleaning-summary-header">
          <div className="section-heading-main">
            <h4>{t.cleaningSummaryDownsample}</h4>
            <InfoTip content={t.scaleDownsampleHint} label={t.infoAriaLabel} />
          </div>
        </div>
        <p className="cleaning-summary-downsample muted">
          {totals.merged_points_before_downsampling} {"->"} {totals.merged_points_after_downsampling} (
          {t.cleaningSummaryDropped} {totals.downsampled_points})
        </p>
      </div>
    );
  };

  const updateAliasSegmentKOverride = (alias: string, rawValue: number) => {
    const nextOverride = normalizeSegmentKOverride(rawValue);
    const nextOverrides = { ...(draftConfig.segment_k_overrides ?? {}) };
    if (nextOverride === null) {
      delete nextOverrides[alias];
    } else {
      nextOverrides[alias] = nextOverride;
    }
    updateDraftConfig({ segment_k_overrides: nextOverrides, segment_k_override: null });
  };

  const resolveAliasSegmentKOverride = (sourceConfig: PipelineConfig, alias: string): number =>
    normalizeSegmentKOverride(sourceConfig.segment_k_overrides?.[alias]) ??
    normalizeSegmentKOverride(sourceConfig.segment_k_override) ??
    0;

  const hasPendingAliasSegmentKOverride = (alias: string): boolean =>
    resolveAliasSegmentKOverride(draftConfig, alias) !== resolveAliasSegmentKOverride(config, alias);

  const renderSignalSelector = (layout: "chips" | "panel" = "chips") => {
    if (!activeProject) {
      return null;
    }

    const panelLayout = layout === "panel";

    return (
      <div className={panelLayout ? "signal-selector-list signal-selector-list-panel" : "signal-selector-list signal-selector-list-inline"}>
        {activeProject.datasets.map((dataset, index) => {
          const checked = filteredDraftAliases.includes(dataset.alias);
          const color = signalColors[dataset.alias] ?? colorByIndex(index);

          return (
            <label
              key={dataset.id}
              className={`signal-selector ${panelLayout ? "signal-selector-panel" : "signal-selector-chip"}${checked ? " is-selected" : ""}`}
            >
              <input
                className="signal-selector-input"
                type="checkbox"
                checked={checked}
                onChange={(event) => toggleSelectedAlias(dataset.alias, event.target.checked)}
              />
              <span className="signal-selector-swatch" style={{ backgroundColor: color }} aria-hidden="true" />
              <span className="signal-selector-body">
                <span className="signal-selector-title">{dataset.alias}</span>
                {panelLayout && (
                  <span className="signal-selector-caption">{checked ? t.includedSignal : t.skippedSignal}</span>
                )}
              </span>
              <span className="signal-selector-mark" aria-hidden="true" />
            </label>
          );
        })}
      </div>
    );
  };

  const renderTimeCell = (clockTime: string, relativeTime: number) => (
    <div className="segment-time-cell">
      <span className="segment-time-main">{formatClockTime(clockTime, language)}</span>
      <span className="segment-time-sub">
        {t.relativeTimeLabel} {formatRelativeTime(relativeTime)}
      </span>
    </div>
  );

  const renderRangeSummary = (startTime: string, endTime: string, startRelative: number, endRelative: number) => (
    <div className="segment-range-block">
      <span className="segment-time-main">
        {formatClockTime(startTime, language)} - {formatClockTime(endTime, language)}
      </span>
      <span className="segment-time-sub">
        {t.relativeTimeLabel} {formatRelativeTime(startRelative)} - {formatRelativeTime(endRelative)}
      </span>
    </div>
  );

  const buildHeatmapOption = (matrix: number[][], aliases: string[]): EChartsOption => ({
    animation: false,
    backgroundColor: "#f8fcfb",
    tooltip: {
      position: "top",
      formatter: (params) => {
        if (Array.isArray(params)) {
          return "";
        }
        const value = Array.isArray((params as { value?: unknown[] }).value)
          ? (params as { value: unknown[] }).value[2]
          : undefined;
        return typeof value === "number" ? value.toFixed(3) : "";
      }
    },
    grid: { left: 92, right: 20, top: 18, bottom: 88 },
    xAxis: {
      type: "category",
      data: aliases,
      axisLabel: { rotate: 20, color: "#486581" },
      axisLine: { lineStyle: { color: "#8ea8bb" } }
    },
    yAxis: {
      type: "category",
      data: aliases,
      axisLabel: { color: "#486581" },
      axisLine: { lineStyle: { color: "#8ea8bb" } }
    },
    visualMap: {
      min: -1,
      max: 1,
      calculable: true,
      orient: "horizontal",
      left: "center",
      bottom: 18,
      inRange: { color: ["#264653", "#8ecae6", "#f7fbff", "#f4a261", "#9b2226"] }
    },
    series: [
      {
        type: "heatmap",
        data: matrix.flatMap((row, rowIndex) => row.map((value, colIndex) => [colIndex, rowIndex, value])),
        label: {
          show: true,
          color: "#13315c",
          formatter: (params) =>
            Array.isArray(params.value) && typeof params.value[2] === "number" ? params.value[2].toFixed(2) : ""
        }
      }
    ]
  });

  const segmentChartOption = useMemo<EChartsOption | null>(() => {
    if (!segments) {
      return null;
    }

    const series: Array<Record<string, unknown>> = segments.traces.map((trace, index) => ({
      type: "line" as const,
      name: trace.alias,
      showSymbol: false,
      sampling: "none",
      lineStyle: { width: 2, color: signalColors[trace.alias] ?? colorByIndex(index) },
      data: trace.x.map((x, valueIndex) => [x, trace.y[valueIndex]])
    }));

    if (series.length > 0) {
      series[0] = {
        ...series[0],
        markLine: {
          silent: true,
          symbol: ["none", "none"],
          lineStyle: { color: "#9b2226", type: "dashed", width: 1 },
          data: segments.segments.map((segment) => ({ xAxis: segment.end_relative }))
        }
      };
    }

    return {
      animation: false,
      backgroundColor: "#f8fcfb",
      tooltip: {
        trigger: "axis",
        valueFormatter: (value) => (typeof value === "number" ? value.toFixed(4) : "")
      },
      legend: { top: 8, textStyle: { color: "#486581" } },
      grid: { left: 54, right: 22, top: 58, bottom: 40 },
      xAxis: {
        type: "value",
        name: "min",
        min: visibleRangeFrom,
        max: visibleRangeTo,
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } }
      },
      yAxis: {
        type: "value",
        name: scalingEnabled ? "scaled" : "uS",
        scale: true,
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } }
      },
      series
    };
  }, [scalingEnabled, segments, signalColors, visibleRangeFrom, visibleRangeTo]);

  const buildSegmentPreviewChartOption = (startRelative: number, endRelative: number): EChartsOption | null => {
    if (!segments) {
      return null;
    }

    const segmentDuration = Math.max(endRelative - startRelative, 0);
    const padding = segmentDuration > 0 ? Math.max(segmentDuration * 0.04, 0.03) : 0.05;
    const xMin = Math.max(minRange, startRelative - padding);
    const xMax = Math.min(maxRange, endRelative + padding);
    const series: Array<Record<string, unknown>> = [];

    segments.traces.forEach((trace, index) => {
      const data = trace.x
        .map((x, valueIndex) => [x, trace.y[valueIndex]])
        .filter(
          (point): point is [number, number] =>
            typeof point[0] === "number" &&
            typeof point[1] === "number" &&
            point[0] >= startRelative &&
            point[0] <= endRelative
        );

      if (data.length === 0) {
        return;
      }

      series.push({
        type: "line" as const,
        name: trace.alias,
        showSymbol: false,
        sampling: "none",
        lineStyle: { width: 2, color: signalColors[trace.alias] ?? colorByIndex(index) },
        data
      });
    });

    if (series.length === 0) {
      return null;
    }

    series[0] = {
      ...series[0],
      markLine: {
        silent: true,
        symbol: ["none", "none"],
        lineStyle: { color: "#9b2226", type: "dashed", width: 1 },
        data: [{ xAxis: startRelative }, { xAxis: endRelative }]
      }
    };

    return {
      animation: false,
      backgroundColor: "#f8fcfb",
      tooltip: {
        trigger: "axis",
        valueFormatter: (value) => (typeof value === "number" ? value.toFixed(4) : "")
      },
      legend: { top: 8, textStyle: { color: "#486581" } },
      grid: { left: 54, right: 22, top: 58, bottom: 40 },
      xAxis: {
        type: "value",
        name: "min",
        min: xMin,
        max: Math.max(xMin + 0.01, xMax),
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } }
      },
      yAxis: {
        type: "value",
        name: scalingEnabled ? "scaled" : "uS",
        scale: true,
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } }
      },
      series
    };
  };

  const trendHeatmapOption = useMemo<EChartsOption | null>(() => {
    if (!trends || trends.aliases.length === 0 || trends.segments.length === 0) {
      return null;
    }

    const values = trends.segments
      .flatMap((segment) => trends.aliases.map((alias) => Number(segment.trends[alias] ?? 0)))
      .filter((value) => Number.isFinite(value));
    const maxAbsValue = Math.max(...values.map((value) => Math.abs(value)), 0.001);

    return {
      animation: false,
      backgroundColor: "#f8fcfb",
      tooltip: {
        position: "top",
        formatter: (params) => {
          if (Array.isArray(params)) {
            return "";
          }

          const rawValue = Array.isArray((params as { value?: unknown[] }).value)
            ? (params as { value: unknown[] }).value
            : [];
          const aliasIndex = typeof rawValue[0] === "number" ? rawValue[0] : -1;
          const segmentIndex = typeof rawValue[1] === "number" ? rawValue[1] : -1;
          const trendValue = typeof rawValue[2] === "number" ? rawValue[2] : null;
          const segment = trends.segments[segmentIndex];
          const alias = trends.aliases[aliasIndex];

          if (!segment || !alias || trendValue === null) {
            return "";
          }

          return [
            alias,
            `Segment ${segment.segment_no}`,
            `${formatClockTime(segment.start_time, language)} - ${formatClockTime(segment.end_time, language)}`,
            `${t.relativeTimeLabel} ${formatRelativeTime(segment.start_relative)} - ${formatRelativeTime(segment.end_relative)}`,
            trendValue.toFixed(4)
          ].join("<br/>");
        }
      },
      grid: { left: 92, right: 20, top: 18, bottom: 88 },
      xAxis: {
        type: "category",
        data: trends.aliases,
        axisLabel: { rotate: 20, color: "#486581" },
        axisLine: { lineStyle: { color: "#8ea8bb" } }
      },
      yAxis: {
        type: "category",
        data: trends.segments.map((segment) => `S${segment.segment_no}`),
        axisLabel: { color: "#486581" },
        axisLine: { lineStyle: { color: "#8ea8bb" } }
      },
      visualMap: {
        min: -maxAbsValue,
        max: maxAbsValue,
        calculable: true,
        orient: "horizontal",
        left: "center",
        bottom: 18,
        inRange: { color: ["#264653", "#8ecae6", "#f7fbff", "#f4a261", "#9b2226"] }
      },
      series: [
        {
          type: "heatmap",
          data: trends.segments.flatMap((segment, rowIndex) =>
            trends.aliases.map((alias, colIndex) => [colIndex, rowIndex, Number(segment.trends[alias] ?? 0)])
          ),
          label: {
            show: true,
            color: "#13315c",
            formatter: (params) =>
              Array.isArray(params.value) && typeof params.value[2] === "number" ? params.value[2].toFixed(2) : ""
          }
        }
      ]
    };
  }, [language, t.relativeTimeLabel, trends]);

  const signalDiagnosticPanels = useMemo(() => {
    if (!segments || !Array.isArray(segments.signal_diagnostics) || segments.signal_diagnostics.length === 0) {
      return [];
    }

    return segments.signal_diagnostics.map((diagnostic, index) => {
      const color = signalColors[diagnostic.alias] ?? colorByIndex(index);
      const signalData = diagnostic.signal.x
        .map((x, valueIndex) => [x, diagnostic.signal.y[valueIndex]])
        .filter((point): point is [number, number] => typeof point[0] === "number" && typeof point[1] === "number");
      const fallbackBoundaries = diagnostic.segments
        .slice(0, -1)
        .map((segment) => Number(segment.end_relative))
        .filter((value) => Number.isFinite(value));
      const boundaryTimesRaw = Array.isArray(diagnostic.boundary_times) ? diagnostic.boundary_times : fallbackBoundaries;
      const boundaryTimes = boundaryTimesRaw
        .map((value) => Number(value))
        .filter((value) => Number.isFinite(value));

      const testedK = Array.isArray(diagnostic.tested_k) ? diagnostic.tested_k : [];
      const costPoints = testedK
        .map((k, valueIndex) => [Number(k), Number(diagnostic.costs[valueIndex])])
        .filter((point): point is [number, number] => Number.isFinite(point[0]) && Number.isFinite(point[1]));
      const bicPoints = testedK
        .map((k, valueIndex) => [Number(k), Number(diagnostic.bics[valueIndex])])
        .filter((point): point is [number, number] => Number.isFinite(point[0]) && Number.isFinite(point[1]));

      const kElbowRaw = Number(diagnostic.k_elbow);
      const kBicRaw = Number(diagnostic.k_bic);
      const selectedKRaw = Number(diagnostic.selected_k);
      const kElbow = Number.isFinite(kElbowRaw) ? kElbowRaw : 1;
      const kBic = Number.isFinite(kBicRaw) ? kBicRaw : 1;
      const selectedK = Number.isFinite(selectedKRaw) ? selectedKRaw : kElbow;
      const showSeparateSelectedOnCost = selectedK !== kElbow;
      const showSeparateSelectedOnBic = selectedK !== kBic;
      const costElbowLabel = showSeparateSelectedOnCost
        ? `${t.signalElbowK}: ${kElbow}`
        : `${t.signalElbowK}: ${kElbow} | ${t.signalBestK}: ${selectedK}`;
      const bicPrimaryLabel = showSeparateSelectedOnBic
        ? `${t.signalBicK}: ${kBic}`
        : `${t.signalBicK}: ${kBic} | ${t.signalBestK}: ${selectedK}`;

      const signalOption: EChartsOption = {
        animation: false,
        backgroundColor: "#f8fcfb",
        tooltip: {
          trigger: "axis",
          valueFormatter: (value) => (typeof value === "number" ? value.toFixed(4) : "")
        },
        grid: { left: 52, right: 22, top: 24, bottom: 40 },
        xAxis: {
          type: "value",
          name: "min",
          min: visibleRangeFrom,
          max: visibleRangeTo,
          axisLine: { lineStyle: { color: "#8ea8bb" } },
          axisLabel: { color: "#486581" },
          splitLine: { lineStyle: { color: "#dce8f0" } }
        },
        yAxis: {
          type: "value",
          name: scalingEnabled ? "scaled" : "uS",
          scale: true,
          axisLine: { lineStyle: { color: "#8ea8bb" } },
          axisLabel: { color: "#486581" },
          splitLine: { lineStyle: { color: "#dce8f0" } }
        },
        series: [
          {
            type: "line",
            showSymbol: false,
            sampling: "none",
            lineStyle: { width: 2, color },
            markLine: {
              silent: true,
              symbol: ["none", "none"],
              lineStyle: { color: "#9b2226", type: "dashed", width: 1 },
              data: boundaryTimes.map((point) => ({ xAxis: point }))
            },
            data: signalData
          }
        ]
      };

      const costOption: EChartsOption = {
        animation: false,
        backgroundColor: "#f8fcfb",
        tooltip: {
          trigger: "axis",
          valueFormatter: (value) => (typeof value === "number" ? value.toFixed(6) : "")
        },
        grid: { left: 52, right: 22, top: 24, bottom: 40 },
        xAxis: {
          type: "value",
          name: "k",
          min: 1,
          max: 20,
          axisLine: { lineStyle: { color: "#8ea8bb" } },
          axisLabel: { color: "#486581", formatter: (value: number) => `${Math.round(value)}` },
          splitLine: { lineStyle: { color: "#dce8f0" } }
        },
        yAxis: {
          type: "value",
          name: "cost",
          scale: true,
          axisLine: { lineStyle: { color: "#8ea8bb" } },
          axisLabel: { color: "#486581" },
          splitLine: { lineStyle: { color: "#dce8f0" } }
        },
        series: [
          {
            type: "line",
            showSymbol: true,
            symbolSize: 6,
            lineStyle: { width: 2, color: "#005f73" },
            itemStyle: { color: "#005f73" },
            markLine: {
              silent: true,
              symbol: ["none", "none"],
              data: [
                {
                  xAxis: kElbow,
                  lineStyle: { color: "#005f73", type: "dashed" as const, width: 1 },
                  label: { formatter: costElbowLabel }
                },
                ...(showSeparateSelectedOnCost
                  ? [
                      {
                        xAxis: selectedK,
                        lineStyle: { color: "#9b2226", type: "dashed" as const, width: 1.4 },
                        label: { formatter: `${t.signalBestK}: ${selectedK}` }
                      }
                    ]
                  : [])
              ]
            },
            data: costPoints
          }
        ]
      };

      const bicOption: EChartsOption = {
        animation: false,
        backgroundColor: "#f8fcfb",
        tooltip: {
          trigger: "axis",
          valueFormatter: (value) => (typeof value === "number" ? value.toFixed(6) : "")
        },
        grid: { left: 52, right: 22, top: 24, bottom: 40 },
        xAxis: {
          type: "value",
          name: "k",
          min: 1,
          max: 20,
          axisLine: { lineStyle: { color: "#8ea8bb" } },
          axisLabel: { color: "#486581", formatter: (value: number) => `${Math.round(value)}` },
          splitLine: { lineStyle: { color: "#dce8f0" } }
        },
        yAxis: {
          type: "value",
          name: "BIC",
          scale: true,
          axisLine: { lineStyle: { color: "#8ea8bb" } },
          axisLabel: { color: "#486581" },
          splitLine: { lineStyle: { color: "#dce8f0" } }
        },
        series: [
          {
            type: "line",
            showSymbol: true,
            symbolSize: 6,
            lineStyle: { width: 2, color: "#bb3e03" },
            itemStyle: { color: "#bb3e03" },
            markLine: {
              silent: true,
              symbol: ["none", "none"],
              data: [
                {
                  xAxis: kBic,
                  lineStyle: { color: "#bb3e03", type: "dashed" as const, width: 1 },
                  label: { formatter: bicPrimaryLabel }
                },
                ...(showSeparateSelectedOnBic
                  ? [
                      {
                        xAxis: selectedK,
                        lineStyle: { color: "#9b2226", type: "dashed" as const, width: 1.4 },
                        label: { formatter: `${t.signalBestK}: ${selectedK}` }
                      }
                    ]
                  : [])
              ]
            },
            data: bicPoints
          }
        ]
      };

      return {
        alias: diagnostic.alias,
        selectedK,
        kElbow,
        kBic,
        segments: diagnostic.segments,
        signalOption,
        costOption,
        bicOption,
      };
    });
  }, [scalingEnabled, segments, signalColors, t.signalBestK, t.signalBicK, t.signalElbowK, visibleRangeFrom, visibleRangeTo]);

  const consensusChartOption = useMemo<EChartsOption | null>(() => {
    if (!segments?.consensus_chart || segments.consensus_chart.x.length === 0) {
      return null;
    }
    const chart = segments.consensus_chart;

    const aliasSeriesList: Array<Record<string, unknown>> = chart.per_alias.map((entry, index) => ({
      type: "line" as const,
      name: entry.alias,
      showSymbol: false,
      sampling: "none",
      lineStyle: { width: 1.2, color: signalColors[entry.alias] ?? colorByIndex(index), opacity: 0.55 },
      data: chart.x.map((xVal, i) => [xVal, entry.y[i]])
    }));

    const consensusSeries: Record<string, unknown> = {
      type: "line" as const,
      name: t.consensusLabel,
      showSymbol: false,
      sampling: "none",
      z: 10,
      lineStyle: { width: 3.5, color: "#13315c" },
      markLine: chart.breakpoint_times.length > 0
        ? {
            silent: true,
            symbol: ["none", "none"],
            lineStyle: { color: "#9b2226", type: "dashed", width: 1 },
            data: chart.breakpoint_times.map((val) => ({ xAxis: val }))
          }
        : undefined,
      data: chart.x.map((xVal, i) => [xVal, chart.consensus[i]])
    };

    return {
      animation: false,
      backgroundColor: "#f8fcfb",
      tooltip: {
        trigger: "axis",
        valueFormatter: (value) => (typeof value === "number" ? value.toFixed(4) : "")
      },
      legend: { top: 8, textStyle: { color: "#486581" } },
      grid: { left: 54, right: 22, top: 58, bottom: 40 },
      xAxis: {
        type: "value",
        name: "min",
        min: visibleRangeFrom,
        max: visibleRangeTo,
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } }
      },
      yAxis: {
        type: "value",
        name: "intensity",
        scale: true,
        axisLine: { lineStyle: { color: "#8ea8bb" } },
        axisLabel: { color: "#486581" },
        splitLine: { lineStyle: { color: "#dce8f0" } }
      },
      series: [...aliasSeriesList, consensusSeries]
    };
  }, [segments, signalColors, t.consensusLabel, visibleRangeFrom, visibleRangeTo]);

  return (
    <div className="app-shell">
      <header className="hero">
        <div>
          <h1>{t.title}</h1>
          <p>{t.subtitle}</p>
        </div>
        <div className="lang-switch">
          <button className={language === "pl" ? "active" : ""} onClick={() => setLanguage("pl")}>PL</button>
          <button className={language === "en" ? "active" : ""} onClick={() => setLanguage("en")}>EN</button>
        </div>
      </header>

      {!activeProject ? (
        <main className="dashboard-layout">
          <section className="card dashboard-banner">
            <h2>{t.dashboardTitle}</h2>
            <p className="muted">{t.dashboardSubtitle}</p>
          </section>

          <section className="dashboard-grid">
            <section className="card">
              <h3>{t.createProject}</h3>
              <label>
                {t.projectName}
                <input value={newProjectName} onChange={(event) => setNewProjectName(event.target.value)} />
              </label>
              <label>
                {t.projectDescription}
                <textarea value={newProjectDescription} onChange={(event) => setNewProjectDescription(event.target.value)} />
              </label>
              <button onClick={createNewProject}>{t.create}</button>
            </section>

            <section className="card">
              <h3>{t.projectList}</h3>
              {sortedProjects.length === 0 ? (
                <p className="muted">{t.noProjects}</p>
              ) : (
                <ul className="project-list dashboard-project-list">
                  {sortedProjects.map((project) => (
                    <li key={project.id}>
                      <div className="project-row">
                        <div>
                          <h4>{project.name}</h4>
                          <p className="muted project-description">{project.description || t.noDescription}</p>
                          <div className="project-meta">
                            <span>
                              {t.createdAt}: {formatDate(project.created_at, language)}
                            </span>
                            <span>
                              {t.updatedAt}: {formatDate(project.updated_at, language)}
                            </span>
                          </div>
                        </div>
                        <div className="project-row-actions">
                          <button onClick={() => openProject(project.id)}>{t.openProject}</button>
                          <button className="danger-button" onClick={() => handleProjectDelete(project)}>
                            {t.deleteAction}
                          </button>
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </section>
        </main>
      ) : (
        <main className={focusedSidebarLayout ? "layout layout-clean" : "layout"}>
          <aside className="side-panel">
            <section className="card">
              <h3>{activeProject.name}</h3>
              <p className="muted project-description">{activeProject.description || t.noDescription}</p>
              <div className="project-meta">
                <span>
                  {t.createdAt}: {formatDate(activeProject.created_at, language)}
                </span>
                <span>
                  {t.updatedAt}: {formatDate(activeProject.updated_at, language)}
                </span>
              </div>
              <p className="muted">{autosaveLabel}</p>
              <div className="stack">
                <button onClick={triggerManualSave}>{t.saveVersion}</button>
                <button className="secondary-button" onClick={goToDashboard}>
                  {t.backToDashboard}
                </button>
              </div>
            </section>

            {currentStep === "clean" ? (
              <section className="card focus-controls-card">
                <div className="card-title-block">
                  <h3>{t.cleanControls}</h3>
                </div>

                <div className="stack">
                  <div className="control-group">
                    <div className="control-heading">
                      <div className="section-heading-main">
                        <h4>{t.selectedSignals}</h4>
                        <span className="selection-count">
                          {filteredDraftAliases.length}/{totalSignalCount}
                        </span>
                      </div>
                      <InfoTip content={t.visibleSignalsHint} label={t.infoAriaLabel} />
                    </div>
                    {renderSignalSelector("panel")}
                  </div>

                  <div className="control-group">
                    <div className="control-heading">
                      <h4>{t.timeWindow}</h4>
                      <InfoTip content={t.rangeStepHint} label={t.infoAriaLabel} />
                    </div>
                    <label className="slider-control">
                      <div className="slider-label-row">
                        <span>{t.rangeFrom}</span>
                        <strong className="control-value">{visibleRangeFrom.toFixed(2)}</strong>
                      </div>
                      <input
                        type="range"
                        min={minRange}
                        max={maxRange}
                        step={0.1}
                        value={visibleRangeFrom}
                        onChange={(event) => {
                          const next = clampRange(Number(event.target.value), minRange, visibleRangeTo);
                          updateDraftConfig({ time_range_from: next });
                        }}
                      />
                    </label>

                    <label className="slider-control">
                      <div className="slider-label-row">
                        <span>{t.rangeTo}</span>
                        <strong className="control-value">{visibleRangeTo.toFixed(2)}</strong>
                      </div>
                      <input
                        type="range"
                        min={minRange}
                        max={maxRange}
                        step={0.1}
                        value={visibleRangeTo}
                        onChange={(event) => {
                          const next = clampRange(Number(event.target.value), visibleRangeFrom, maxRange);
                          updateDraftConfig({ time_range_to: next });
                        }}
                      />
                    </label>
                  </div>

                  <div className="control-group">
                    <div className="control-heading">
                      <h4>{t.cleanFiltersTitle}</h4>
                      <InfoTip content={t.cleanFiltersHint} label={t.infoAriaLabel} />
                    </div>
                    <div className="clean-filter-list">
                      {cleaningFilterControls.map((filter) => {
                        const checked = Boolean(draftConfig[filter.key]);
                        const tooltipContent = `${filter.description} ${filter.hint}`.trim();
                        return (
                          <label className={`clean-filter-option${checked ? " is-enabled" : ""}`} key={filter.key}>
                            <input
                              className="clean-filter-checkbox"
                              type="checkbox"
                              checked={checked}
                              onChange={(event) =>
                                updateDraftConfig({ [filter.key]: event.target.checked } as Pick<PipelineConfig, CleaningFilterConfigKey>)
                              }
                            />
                            <span className="clean-filter-content">
                              <span className="clean-filter-title-row">
                                <span className="clean-filter-title">{filter.title}</span>
                                <InfoTip content={tooltipContent} label={t.infoAriaLabel} />
                              </span>
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  </div>

                  <div className="control-group">
                    <div className="control-heading">
                      <h4>{t.medianFilterTitle}</h4>
                      <InfoTip content={`${t.cleanStepHint} ${t.medianKernelHint}`} label={t.infoAriaLabel} />
                    </div>
                    <label>
                      <div className="slider-label-row">
                        <span>{t.medianKernel}</span>
                        <strong className="control-value">{medianKernelSliderValue}</strong>
                      </div>
                      <div className="range-input-row">
                        <input
                          type="range"
                          min={0}
                          max={401}
                          step={1}
                          value={medianKernelSliderValue}
                          onChange={(event) =>
                            updateDraftConfig({ median_kernel: normalizeMedianKernel(Number(event.target.value)) })
                          }
                        />
                        <input
                          className="range-value-input"
                          type="number"
                          min={0}
                          max={401}
                          step={1}
                          value={medianKernelSliderValue}
                          onChange={(event) =>
                            updateDraftConfig({ median_kernel: normalizeMedianKernel(Number(event.target.value)) })
                          }
                        />
                      </div>
                    </label>
                  </div>
                  <div className="control-apply-row">
                    <button onClick={applyConfigChanges} disabled={!hasPendingConfigChanges || analysisActionsDisabled}>
                      {t.applySettings}
                    </button>
                  </div>
                </div>
              </section>
            ) : currentStep === "scale" ? (
              <section className="card focus-controls-card">
                <div className="card-title-block">
                  <h3>{t.scaleControls}</h3>
                </div>

                <div className="stack">
                  <div className="control-group">
                    <div className="control-heading">
                      <div className="section-heading-main">
                        <h4>{t.selectedSignals}</h4>
                        <span className="selection-count">
                          {filteredDraftAliases.length}/{totalSignalCount}
                        </span>
                      </div>
                      <InfoTip content={t.scalingSignalsHint} label={t.infoAriaLabel} />
                    </div>
                    {renderSignalSelector("panel")}
                  </div>

                  <div className="control-group">
                    <div className="control-heading">
                      <h4>{t.downsampleFactor}</h4>
                      <InfoTip content={t.scaleDownsampleHint} label={t.infoAriaLabel} />
                    </div>
                    <label>
                      <div className="slider-label-row">
                        <span>{t.downsampleFactor}</span>
                        <strong className="control-value">{normalizeDownsampleIntervalSeconds(draftConfig.downsample_interval_seconds)}</strong>
                      </div>
                      <div className="range-input-row">
                        <input
                          type="range"
                          min={1}
                          max={120}
                          step={1}
                          value={normalizeDownsampleIntervalSeconds(draftConfig.downsample_interval_seconds)}
                          onChange={(event) =>
                            updateDraftConfig({ downsample_interval_seconds: normalizeDownsampleIntervalSeconds(Number(event.target.value)) })
                          }
                        />
                        <input
                          className="range-value-input"
                          type="number"
                          min={1}
                          max={120}
                          step={1}
                          value={normalizeDownsampleIntervalSeconds(draftConfig.downsample_interval_seconds)}
                          onChange={(event) =>
                            updateDraftConfig({ downsample_interval_seconds: normalizeDownsampleIntervalSeconds(Number(event.target.value)) })
                          }
                        />
                      </div>
                    </label>
                  </div>
                  <div className="control-apply-row">
                    <button onClick={applyConfigChanges} disabled={!hasPendingConfigChanges || analysisActionsDisabled}>
                      {t.applySettings}
                    </button>
                  </div>
                </div>
              </section>
            ) : currentStep === "analysis" ? (
              <section className="card focus-controls-card">
                <div className="card-title-block">
                  <h3>{t.analysisControls}</h3>
                </div>

                <div className="stack">
                  <div className="control-group">
                    <div className="control-heading">
                      <div className="section-heading-main">
                        <h4>{t.selectedSignals}</h4>
                        <span className="selection-count">
                          {filteredDraftAliases.length}/{totalSignalCount}
                        </span>
                      </div>
                      <InfoTip content={`${t.analysisSignalsHint} ${t.segmentKPerSignalHint}`} label={t.infoAriaLabel} />
                    </div>
                    {renderSignalSelector("panel")}
                  </div>

                  <div className="control-group">
                    <div className="control-heading">
                      <h4>{t.segmentationSettingsTitle}</h4>
                      <InfoTip content={t.segmentWindowHint} label={t.infoAriaLabel} />
                    </div>
                    <div className="stack">
                      <label className="slider-control">
                        <div className="slider-label-row">
                          <span>{t.segmentWindow}</span>
                          <strong className="control-value">{draftConfig.segment_width}</strong>
                        </div>
                        <input
                          type="number"
                          min={2}
                          step={1}
                          disabled={analysisActionsDisabled}
                          value={draftConfig.segment_width}
                          onChange={(event) => updateDraftConfig({ segment_width: Number(event.target.value) })}
                        />
                      </label>
                    </div>
                  </div>
                  <div className="control-apply-row">
                    <button onClick={applyConfigChanges} disabled={!hasPendingConfigChanges || analysisActionsDisabled}>
                      {t.applySettings}
                    </button>
                  </div>
                </div>
              </section>
            ) : (
              <section className="card">
                <h3>{t.datasetsInProject}</h3>
                <ul className="chips">
                  {activeProject.datasets.map((dataset, index) => (
                    <li key={dataset.id} className="dataset-chip">
                      <span
                        className="signal-dot"
                        style={{ backgroundColor: signalColors[dataset.alias] ?? colorByIndex(index) }}
                      />
                      <span>{dataset.alias}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </aside>

          <section
            key={activeProject?.id ?? "no-project"}
            className={`main-panel${mainPanelBusy ? " is-busy" : ""}`}
            aria-busy={mainPanelBusy}
          >
            {mainPanelBusy && busyProgress && (
              <div className="main-panel-overlay" role="status" aria-live="polite">
                <div className="main-panel-overlay-card">
                  <span className="overlay-spinner" aria-hidden="true" />
                  <h4>{busyLabel ?? t.busy}</h4>
                  <p>{busyProgress.detail}</p>
                  <div className="overlay-progress-track">
                    <span
                      className="overlay-progress-value"
                      style={{ width: `${Math.round((busyProgress.step / busyProgress.total) * 100)}%` }}
                    />
                  </div>
                  <small>
                    {t.progressLabel}: {busyProgress.step}/{busyProgress.total}
                  </small>
                </div>
              </div>
            )}
            <div className="stepper card">
              {STEPS.map((step, index) => (
                <button
                  key={step.key}
                  className={index === wizardStep ? "active" : ""}
                  onClick={() => setWizardStep(index)}
                >
                  {language === "pl" ? step.pl : step.en}
                </button>
              ))}
            </div>

            <div className="card">
              <h3>{language === "pl" ? STEPS[wizardStep].pl : STEPS[wizardStep].en}</h3>

              {currentStep === "import" && (
                <div className="stack">
                  <label className="file-picker">
                    {t.chooseFiles}
                    <input
                      type="file"
                      multiple
                      accept=".csv"
                      onChange={(event) => {
                        const files = Array.from(event.target.files ?? []);
                        setUploadDrafts(
                          files.map((file, index) => ({
                            file,
                            alias: toAlias(file.name),
                            color: colorByIndex(index)
                          }))
                        );
                      }}
                    />
                  </label>

                  {uploadDrafts.length > 0 && (
                    <table>
                      <thead>
                        <tr>
                          <th>{t.files}</th>
                          <th>{t.alias}</th>
                          <th>{t.signalColor}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {uploadDrafts.map((draft, index) => (
                          <tr key={draft.file.name}>
                            <td>{draft.file.name}</td>
                            <td>
                              <input
                                value={draft.alias}
                                onChange={(event) => {
                                  setUploadDrafts((prev) => {
                                    const copy = [...prev];
                                    copy[index] = { ...copy[index], alias: event.target.value };
                                    return copy;
                                  });
                                }}
                              />
                            </td>
                            <td>
                              <input
                                type="color"
                                value={draft.color}
                                onChange={(event) => {
                                  setUploadDrafts((prev) => {
                                    const copy = [...prev];
                                    copy[index] = { ...copy[index], color: event.target.value };
                                    return copy;
                                  });
                                }}
                              />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}

                  <button onClick={uploadFilesToProject} disabled={uploadDrafts.length === 0}>
                    {t.upload}
                  </button>

                  <h4>{t.datasetsInProject}</h4>
                  <ul className="chips">
                    {activeProject.datasets.map((dataset, index) => {
                      const color = signalColors[dataset.alias] ?? colorByIndex(index);
                      const isEditing = editingDatasetId === dataset.id;
                      return (
                        <li key={dataset.id} className="dataset-chip dataset-chip-import">
                          <span className="chip-color-picker" title={t.signalColor}>
                            <span className="signal-dot" style={{ backgroundColor: color }} />
                            <input
                              className="chip-color-picker-input"
                              type="color"
                              value={color}
                              aria-label={t.signalColor}
                              onChange={(event) => {
                                updateDraftConfig({
                                  signal_colors: {
                                    ...signalColors,
                                    [dataset.alias]: event.target.value
                                  }
                                });
                              }}
                            />
                          </span>
                          {isEditing ? (
                            <input
                              className="inline-alias-input"
                              value={editingDatasetAlias}
                              autoFocus
                              onChange={(event) => setEditingDatasetAlias(event.target.value)}
                              onKeyDown={(event) => {
                                if (event.key === "Enter") {
                                  event.preventDefault();
                                  void commitDatasetRename(dataset);
                                }
                                if (event.key === "Escape") {
                                  event.preventDefault();
                                  cancelDatasetRename();
                                }
                              }}
                            />
                          ) : (
                            <button
                              className="alias-edit-trigger"
                              type="button"
                              title={t.clickToEdit}
                              onClick={() => startDatasetRename(dataset)}
                            >
                              {dataset.alias}
                            </button>
                          )}
                          {isEditing ? (
                            <span className="chip-actions">
                              <button className="chip-action-button" onClick={() => void commitDatasetRename(dataset)}>
                                {t.saveAction}
                              </button>
                              <button className="chip-action-button" onClick={cancelDatasetRename}>
                                {t.cancelAction}
                              </button>
                            </span>
                          ) : (
                            <button
                              className="chip-action-delete-floating"
                              aria-label={t.deleteSignal}
                              title={t.deleteSignal}
                              onClick={() => void handleDatasetDelete(dataset)}
                            >
                              ✕
                            </button>
                          )}
                        </li>
                      );
                    })}
                  </ul>

                  {activeProject.datasets.length > 0 && (
                    <div className="stack">
                      <div className="clean-plots-header">
                        <div className="section-heading-main">
                          <h4>{t.rawSignalsTitle}</h4>
                          <InfoTip content={t.importRawHint} label={t.infoAriaLabel} />
                        </div>
                      </div>
                      {renderRawPlots()}
                    </div>
                  )}
                </div>
              )}

              {currentStep !== "import" && currentStep !== "clean" && currentStep !== "scale" && currentStep !== "analysis" && (
                <div className="stack">
                  <div className="section-heading-main">
                    <h4>{t.selectedSignals}</h4>
                    <span className="selection-count">
                      {filteredDraftAliases.length}/{totalSignalCount}
                    </span>
                  </div>
                  {renderSignalSelector()}
                </div>
              )}

              {currentStep === "clean" && (
                <div className="stack clean-step-content">
                  <div className="clean-plots-header">
                    <div className="section-heading-main">
                      <h4>{t.cleanedSignalsTitle}</h4>
                      <InfoTip content={t.cleanedViewHint} label={t.infoAriaLabel} />
                    </div>
                  </div>
                  {renderProcessedPlots("clean", false, "stacked")}
                  {renderCleaningSummary()}
                </div>
              )}

              {currentStep === "scale" && (
                <div className="stack clean-step-content">
                  <div className="clean-plots-header">
                    <div className="section-heading-main">
                      <h4>{scalePreviewTitle}</h4>
                      <InfoTip content={t.scaledViewHint} label={t.infoAriaLabel} />
                    </div>
                  </div>
                  {renderProcessedPlots(scalingEnabled ? "scaled" : "clean", true)}
                  {renderScaleDownsampleInfo()}
                </div>
              )}

              {currentStep === "analysis" && (
                <div className="stack">
                  <div className="section-heading-main">
                    <button onClick={() => void runSegmentation("manual")} disabled={analysisActionsDisabled || hasPendingConfigChanges}>
                      {t.runSegmentation}
                    </button>
                    <InfoTip content={t.analysisStepHint} label={t.infoAriaLabel} />
                  </div>
                  {hasPendingConfigChanges && (
                    <>
                      <p className="muted">{t.pendingApplyNotice}</p>
                      <div className="control-apply-row">
                        <button onClick={applyConfigChanges} disabled={analysisActionsDisabled}>
                          {t.applySettings}
                        </button>
                      </div>
                    </>
                  )}

                  {segments ? (
                    <>
                      {segmentChartOption && (
                        <ReactECharts option={segmentChartOption} notMerge lazyUpdate style={{ width: "100%", height: 380 }} />
                      )}
                      <div className="analysis-section">
                        <div className="analysis-section-header">
                          <div className="section-heading-main">
                            <h4>{t.segmentList}</h4>
                            <InfoTip content={t.segmentListHint} label={t.infoAriaLabel} />
                          </div>
                          <button
                            type="button"
                            className="analysis-section-toggle"
                            onClick={() => toggleAnalysisSection("detectedSegments")}
                          >
                            {isAnalysisSectionCollapsed("detectedSegments") ? t.expandSection : t.collapseSection}
                          </button>
                        </div>
                        {!isAnalysisSectionCollapsed("detectedSegments") && (
                          <table>
                            <thead>
                              <tr>
                                <th>#</th>
                                <th>from</th>
                                <th>to</th>
                                <th>{t.segmentType}</th>
                                <th>{t.segmentContributors}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {segments.segments.map((segment) => {
                                const reason = segment.segment_reason;
                                const contributors = Array.isArray(reason?.source_aliases) ? reason.source_aliases.join(", ") : "-";
                                const segmentType =
                                  Array.isArray(reason?.source_aliases) && reason.source_aliases.length > 1
                                    ? t.segmentShared
                                    : t.segmentIndividual;
                                return (
                                  <tr key={segment.segment_no}>
                                    <td>{segment.segment_no}</td>
                                    <td>{renderTimeCell(segment.start_time, segment.start_relative)}</td>
                                    <td>{renderTimeCell(segment.end_time, segment.end_relative)}</td>
                                    <td>{segmentType}</td>
                                    <td>{contributors}</td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        )}
                      </div>
                      {signalDiagnosticPanels.length > 0 && (
                        <div className="analysis-section stack">
                          <div className="analysis-section-header">
                            <div className="section-heading-main">
                              <h4>{t.signalSegmentationTitle}</h4>
                              <InfoTip content={t.signalSegmentationHint} label={t.infoAriaLabel} />
                            </div>
                            <button
                              type="button"
                              className="analysis-section-toggle"
                              onClick={() => toggleAnalysisSection("signalSegmentation")}
                            >
                              {isAnalysisSectionCollapsed("signalSegmentation") ? t.expandSection : t.collapseSection}
                            </button>
                          </div>
                          {!isAnalysisSectionCollapsed("signalSegmentation") && (
                            <div className="signal-diagnostic-grid">
                              {signalDiagnosticPanels.map((panel) => {
                                const aliasOverride = resolveAliasSegmentKOverride(draftConfig, panel.alias);
                                const aliasHasPendingOverride = hasPendingAliasSegmentKOverride(panel.alias);
                                return (
                                <div className="plot-card signal-diagnostic-card" key={`signal-diagnostic-${panel.alias}`}>
                                  <div className="signal-diagnostic-header">
                                    <h4>{panel.alias}</h4>
                                    <div className="signal-diagnostic-header-meta">
                                      <p className="muted">
                                        {t.signalBestK}: {panel.selectedK} | {t.signalElbowK}: {panel.kElbow} | {t.signalBicK}: {panel.kBic}
                                      </p>
                                      <div className="signal-diagnostic-k-control">
                                        <div className="slider-label-row">
                                          <span>{t.segmentKOverride}</span>
                                          <strong className="control-value">
                                            {aliasOverride > 0 ? aliasOverride : t.segmentKOverrideAuto}
                                          </strong>
                                        </div>
                                        <input
                                          type="range"
                                          min={0}
                                          max={MAX_MANUAL_SEGMENT_K}
                                          step={1}
                                          disabled={analysisActionsDisabled}
                                          value={aliasOverride}
                                          onChange={(event) => updateAliasSegmentKOverride(panel.alias, Number(event.target.value))}
                                        />
                                        <div className="signal-diagnostic-k-actions">
                                          <button
                                            type="button"
                                            className="inline-action-button"
                                            onClick={applyConfigChanges}
                                            disabled={analysisActionsDisabled || !aliasHasPendingOverride}
                                          >
                                            {t.applySettings}
                                          </button>
                                        </div>
                                      </div>
                                    </div>
                                  </div>
                                  <div className="signal-diagnostic-charts">
                                    <div className="signal-diagnostic-chart-card">
                                      <h5>{t.signalPreviewChart}</h5>
                                      <ReactECharts
                                        option={panel.signalOption}
                                        notMerge
                                        lazyUpdate
                                        style={{ width: "100%", height: 240 }}
                                      />
                                    </div>
                                    <div className="signal-diagnostic-chart-card">
                                      <h5>{t.signalCostDropChart}</h5>
                                      <ReactECharts
                                        option={panel.costOption}
                                        notMerge
                                        lazyUpdate
                                        style={{ width: "100%", height: 220 }}
                                      />
                                    </div>
                                    <div className="signal-diagnostic-chart-card">
                                      <h5>{t.signalBicChart}</h5>
                                      <ReactECharts
                                        option={panel.bicOption}
                                        notMerge
                                        lazyUpdate
                                        style={{ width: "100%", height: 220 }}
                                      />
                                    </div>
                                  </div>
                                  <h5>{t.signalSegmentsTableTitle}</h5>
                                  <table>
                                    <thead>
                                      <tr>
                                        <th>#</th>
                                        <th>from</th>
                                        <th>to</th>
                                      </tr>
                                    </thead>
                                    <tbody>
                                      {panel.segments.map((segment) => (
                                        <tr key={`${panel.alias}-segment-${segment.segment_no}`}>
                                          <td>{segment.segment_no}</td>
                                          <td>{renderTimeCell(segment.start_time, segment.start_relative)}</td>
                                          <td>{renderTimeCell(segment.end_time, segment.end_relative)}</td>
                                        </tr>
                                      ))}
                                    </tbody>
                                  </table>
                                </div>
                                );
                              })}
                            </div>
                          )}
                          {consensusChartOption && (
                            <div className="analysis-section">
                              <div className="analysis-section-header">
                                <div className="section-heading-main">
                                  <h4>{t.consensusChartTitle}</h4>
                                  <InfoTip content={t.consensusHint} label={t.infoAriaLabel} />
                                </div>
                                <button
                                  type="button"
                                  className="analysis-section-toggle"
                                  onClick={() => toggleAnalysisSection("consensusChart")}
                                >
                                  {isAnalysisSectionCollapsed("consensusChart") ? t.expandSection : t.collapseSection}
                                </button>
                              </div>
                              {!isAnalysisSectionCollapsed("consensusChart") && (
                                <ReactECharts
                                  option={consensusChartOption}
                                  notMerge
                                  lazyUpdate
                                  style={{ width: "100%", height: 340 }}
                                />
                              )}
                            </div>
                          )}
                        </div>
                      )}
                    </>
                  ) : (
                    <p className="muted">{t.nothingYet}</p>
                  )}

                  <div className="plot-card analysis-section">
                    <div className="analysis-section-header">
                      <div className="section-heading-main">
                        <button onClick={runCorrelations} disabled={analysisActionsDisabled || hasPendingConfigChanges}>
                          {t.runCorrelations}
                        </button>
                        <InfoTip content={t.correlationsHint} label={t.infoAriaLabel} />
                      </div>
                      <button
                        type="button"
                        className="analysis-section-toggle"
                        onClick={() => toggleAnalysisSection("correlations")}
                      >
                        {isAnalysisSectionCollapsed("correlations") ? t.expandSection : t.collapseSection}
                      </button>
                    </div>
                    {!isAnalysisSectionCollapsed("correlations") &&
                      (correlations ? (
                        <>
                          <ReactECharts
                            option={buildHeatmapOption(correlations.global_matrix, correlations.aliases)}
                            notMerge
                            lazyUpdate
                            style={{ width: "100%", height: 440 }}
                          />
                          {correlations.per_segment.map((segment) => {
                            const segmentPreviewOption = buildSegmentPreviewChartOption(
                              segment.start_relative,
                              segment.end_relative
                            );

                            return (
                              <div className="plot-card analysis-section" key={`corr-segment-${segment.segment_no}`}>
                                <h4>Segment {segment.segment_no}</h4>
                                {renderRangeSummary(
                                  segment.start_time,
                                  segment.end_time,
                                  segment.start_relative,
                                  segment.end_relative
                                )}
                                <ReactECharts
                                  option={buildHeatmapOption(segment.matrix, correlations.aliases)}
                                  notMerge
                                  lazyUpdate
                                  style={{ width: "100%", height: 360 }}
                                />
                                {segmentPreviewOption && (
                                  <div className="signal-diagnostic-chart-card">
                                    <h5>{t.segmentPreviewTitle}</h5>
                                    <ReactECharts
                                      option={segmentPreviewOption}
                                      notMerge
                                      lazyUpdate
                                      style={{ width: "100%", height: 240 }}
                                    />
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </>
                      ) : (
                        <p className="muted">{t.nothingYet}</p>
                      ))}
                  </div>

                  <div className="plot-card analysis-section">
                    <div className="analysis-section-header">
                      <div className="section-heading-main">
                        <button onClick={runTrends} disabled={analysisActionsDisabled || hasPendingConfigChanges}>
                          {t.runTrends}
                        </button>
                        <InfoTip content={t.trendsHint} label={t.infoAriaLabel} />
                      </div>
                      <button type="button" className="analysis-section-toggle" onClick={() => toggleAnalysisSection("trends")}>
                        {isAnalysisSectionCollapsed("trends") ? t.expandSection : t.collapseSection}
                      </button>
                    </div>
                    {!isAnalysisSectionCollapsed("trends") &&
                      (trends ? (
                        trendHeatmapOption ? (
                          <ReactECharts option={trendHeatmapOption} notMerge lazyUpdate style={{ width: "100%", height: 440 }} />
                        ) : (
                          <p className="muted">{t.nothingYet}</p>
                        )
                      ) : (
                        <p className="muted">{t.nothingYet}</p>
                      ))}
                  </div>

                  <div className="plot-card analysis-section">
                    <div className="analysis-section-header">
                      <div className="section-heading-main">
                        <button
                          onClick={runExport}
                          disabled={analysisActionsDisabled || hasPendingConfigChanges || selectedSegmentNumbers.length === 0}
                        >
                          {t.runExport}
                        </button>
                        <button onClick={runExportPdf} disabled={analysisActionsDisabled || hasPendingConfigChanges}>
                          {t.runPdfReport}
                        </button>
                        <InfoTip content={t.exportHint} label={t.infoAriaLabel} />
                      </div>
                      <button type="button" className="analysis-section-toggle" onClick={() => toggleAnalysisSection("export")}>
                        {isAnalysisSectionCollapsed("export") ? t.expandSection : t.collapseSection}
                      </button>
                    </div>
                    {!isAnalysisSectionCollapsed("export") && (
                      <>
                        {segments ? (
                          <div className="chips">
                            {segments.segments.map((segment) => {
                              const checked = selectedSegmentNumbers.includes(segment.segment_no);
                              return (
                                <label key={segment.segment_no} className="chip-input">
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={(event) => {
                                      setSelectedSegmentNumbers((prev) =>
                                        event.target.checked
                                          ? [...prev, segment.segment_no]
                                          : prev.filter((value) => value !== segment.segment_no)
                                      );
                                    }}
                                  />
                                  Segment {segment.segment_no}
                                </label>
                              );
                            })}
                          </div>
                        ) : (
                          <p className="muted">{language === "pl" ? "Najpierw uruchom segmentację." : "Run segmentation first."}</p>
                        )}

                        {exportData && (
                          <a className="download-link" href={`${API_BASE}${exportData.download_url}`} target="_blank" rel="noreferrer">
                            {t.download}: {exportData.filename} ({exportData.row_count})
                          </a>
                        )}
                        {reportData && (
                          <a className="download-link" href={`${API_BASE}${reportData.download_url}`} target="_blank" rel="noreferrer">
                            {t.downloadPdf}: {reportData.filename}
                          </a>
                        )}
                      </>
                    )}
                  </div>
                </div>
              )}

              <div className="wizard-footer">
                <button disabled={wizardStep === 0} onClick={() => setWizardStep((step) => Math.max(0, step - 1))}>
                  {t.back}
                </button>
                <button
                  disabled={wizardStep === STEPS.length - 1}
                  onClick={() => setWizardStep((step) => Math.min(STEPS.length - 1, step + 1))}
                >
                  {t.next}
                </button>
              </div>
            </div>
          </section>
        </main>
      )}

    </div>
  );
}
