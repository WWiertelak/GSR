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

const SCIENTIFIC_PALETTE = ["#003049", "#0077b6", "#0a9396", "#94d2bd", "#ee9b00", "#bb3e03", "#9b2226"] as const;
const AUTO_PREVIEW_STEPS = new Set(["clean", "scale"]);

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
    saveVersion: "Zapisz wersję",
    autosaveSaving: "Autozapis: zapisywanie...",
    autosaveSaved: "Autozapis: zapisano",
    autosaveError: "Autozapis: błąd",
    selectedSignals: "Porównywane sygnały",
    runSegmentation: "Uruchom segmentację",
    runCorrelations: "Policz korelacje",
    runTrends: "Policz trendy",
    runExport: "Eksportuj CSV segmentów",
    applyScaling: "Zastosuj skalowanie",
    undoScaling: "Cofnij skalowanie",
    scalingStepHint: "Po włączeniu skalowania segmentacja działa na skali względnej (0..1).",
    downsampleFactor: "Downsampling",
    scaleDownsampleHint:
      "Downsampling jest aktywny tylko gdy skalowanie jest włączone. Przy wyłączonym skalowaniu analiza używa pełnej rozdzielczości.",
    overlayTitle: "Nałożenie sygnałów",
    cleanControls: "Panel czyszczenia",
    scaleControls: "Panel skalowania",
    analysisControls: "Panel analizy",
    cleanedSignalsTitle: "Sygnały po czyszczeniu",
    scaledSignalsTitle: "Sygnały po skalowaniu",
    medianKernel: "Siła filtru medianowego (okno)",
    medianFilterTitle: "Filtr medianowy",
    scalingModeTitle: "Skalowanie",
    segmentationSettingsTitle: "Segmentacja",
    segmentWindow: "Window",
    segmentPenalty: "Pen",
    analysisRequiresScaling: "Włącz skalowanie w kroku Skalowanie, aby uruchomić segmentację i analizę segmentową.",
    relativeTimeLabel: "rel.",
    medianKernelHint:
      "0 wyłącza filtr. Mniejsza wartość zachowuje więcej detali, większa mocniej wygładza szpilki i szum. Dla aktywnego filtra używane są wartości nieparzyste.",
    rangeStepHint:
      "Najpierw ustaw zakres czasu po synchronizacji sygnałów. Potem dostrajasz filtr medianowy.",
    analysisStepHint:
      "W tym kroku uruchamiasz segmentację i dalszą analizę na danych przygotowanych w czyszczeniu.",
    timeWindow: "Zakres czasu",
    visibleSignalsHint: "Wybierz sygnały, które mają być widoczne na wykresach czyszczenia.",
    scalingSignalsHint: "Wybierz sygnały, które mają być porównywane po skalowaniu.",
    analysisSignalsHint: "Wybierz sygnały, które mają wejść do segmentacji i dalszej analizy.",
    includedSignal: "W analizie",
    skippedSignal: "Pominięty",
    scalingActive: "Aktywne",
    scalingInactive: "Wyłączone",
    infoAriaLabel: "Więcej informacji",
    rangeFrom: "Od (min)",
    rangeTo: "Do (min)",
    busy: "Trwa obliczanie...",
    nothingYet: "Brak wyników dla tego kroku.",
    next: "Dalej",
    back: "Wstecz",
    create: "Utwórz",
    loadError: "Błąd",
    chooseFiles: "Wybierz pliki",
    segmentList: "Wykryte segmenty",
    download: "Pobierz CSV",
    cleanStepHint: "W tym kroku stosowany jest filtr medianowy (medfilt).",
    signalColor: "Kolor",
    autoPreviewHint: "Podgląd odświeża się automatycznie po zmianie parametrów."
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
    saveVersion: "Save version",
    autosaveSaving: "Autosave: saving...",
    autosaveSaved: "Autosave: saved",
    autosaveError: "Autosave: error",
    selectedSignals: "Compared signals",
    runSegmentation: "Run segmentation",
    runCorrelations: "Compute correlations",
    runTrends: "Compute trends",
    runExport: "Export segment CSV",
    applyScaling: "Apply scaling",
    undoScaling: "Undo scaling",
    scalingStepHint: "When scaling is enabled, segmentation runs on relative scale (0..1).",
    downsampleFactor: "Downsampling",
    scaleDownsampleHint:
      "Downsampling is active only when scaling is enabled. With scaling off, analysis uses full resolution.",
    overlayTitle: "Signal overlay",
    cleanControls: "Cleaning controls",
    scaleControls: "Scaling controls",
    analysisControls: "Analysis controls",
    cleanedSignalsTitle: "Cleaned signals",
    scaledSignalsTitle: "Scaled signals",
    medianKernel: "Median filter strength (window)",
    medianFilterTitle: "Median filter",
    scalingModeTitle: "Scaling",
    segmentationSettingsTitle: "Segmentation",
    segmentWindow: "Window",
    segmentPenalty: "Pen",
    analysisRequiresScaling: "Enable scaling in the Scaling step to run segmentation and segment-based analysis.",
    relativeTimeLabel: "rel.",
    medianKernelHint:
      "0 disables the filter. Smaller values keep more details, larger values smooth spikes and noise more strongly. When enabled, odd values are used.",
    rangeStepHint:
      "Set the time range first after synchronization, then tune median filtering.",
    analysisStepHint:
      "This step runs segmentation and downstream analysis on data prepared in cleaning.",
    timeWindow: "Time window",
    visibleSignalsHint: "Choose the signals that should stay visible in the cleaning charts.",
    scalingSignalsHint: "Choose the signals that should be compared in the scaling charts.",
    analysisSignalsHint: "Choose the signals that should be included in segmentation and downstream analysis.",
    includedSignal: "Included",
    skippedSignal: "Skipped",
    scalingActive: "Enabled",
    scalingInactive: "Disabled",
    infoAriaLabel: "More information",
    rangeFrom: "From (min)",
    rangeTo: "To (min)",
    busy: "Processing...",
    nothingYet: "No results for this step yet.",
    next: "Next",
    back: "Back",
    create: "Create",
    loadError: "Error",
    chooseFiles: "Choose files",
    segmentList: "Detected segments",
    download: "Download CSV",
    cleanStepHint: "This step applies median filtering (medfilt).",
    signalColor: "Color",
    autoPreviewHint: "Preview refreshes automatically when parameters change."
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

function normalizeConfig(config?: Partial<PipelineConfig> | null): PipelineConfig {
  return {
    ...defaultPipelineConfig(),
    ...config,
    signal_colors: config?.signal_colors ?? {},
    scaling_enabled: config?.scaling_enabled ?? false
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

  const [config, setConfig] = useState<PipelineConfig>(normalizeConfig(defaultPipelineConfig()));
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [segments, setSegments] = useState<SegmentResponse | null>(null);
  const [correlations, setCorrelations] = useState<CorrelationResponse | null>(null);
  const [trends, setTrends] = useState<TrendResponse | null>(null);
  const [exportData, setExportData] = useState<ExportResponse | null>(null);
  const [selectedSegmentNumbers, setSelectedSegmentNumbers] = useState<number[]>([]);

  const [wizardStep, setWizardStep] = useState(0);
  const [busyLabel, setBusyLabel] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [autosaveState, setAutosaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [editingDatasetId, setEditingDatasetId] = useState<string | null>(null);
  const [editingDatasetAlias, setEditingDatasetAlias] = useState("");

  const minRange = 0;
  const maxRange = preview?.range.to ?? 100;

  const visibleRangeFrom = clampRange(config.time_range_from ?? minRange, minRange, maxRange);
  const visibleRangeTo = clampRange(config.time_range_to ?? maxRange, visibleRangeFrom, maxRange);
  const medianKernelSliderValue = normalizeMedianKernel(config.median_kernel);

  const refreshProjects = async () => {
    const loaded = await listProjects();
    setProjects(loaded);
  };

  const resetDerivedResults = () => {
    setPreview(null);
    setSegments(null);
    setCorrelations(null);
    setTrends(null);
    setExportData(null);
    setSelectedSegmentNumbers([]);
  };

  const openProject = async (projectId: string) => {
    setError(null);
    const details = await getProject(projectId);
    setActiveProject(details);
    setConfig(normalizeConfig(details.pipeline_config));
    setSelectedAliases(details.datasets.map((dataset) => dataset.alias));
    setUploadDrafts([]);
    resetDerivedResults();
    setWizardStep(0);
    setEditingDatasetId(null);
    setEditingDatasetAlias("");
  };

  const goToDashboard = () => {
    setActiveProject(null);
    setBusyLabel(null);
    setError(null);
    setEditingDatasetId(null);
    setEditingDatasetAlias("");
  };

  const refreshActiveProjectAfterDatasetChange = async (
    projectId: string,
    rename?: { from: string; to: string }
  ) => {
    const details = await getProject(projectId);
    setActiveProject(details);
    setConfig(normalizeConfig(details.pipeline_config));
    setSelectedAliases((previous) => {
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

  const updateConfig = (patch: Partial<PipelineConfig>) => {
    setConfig((prev) => normalizeConfig({ ...prev, ...patch }));
  };

  const filteredAliases = useMemo(() => {
    if (!activeProject) {
      return [];
    }
    const allowed = new Set(activeProject.datasets.map((dataset) => dataset.alias));
    return selectedAliases.filter((alias) => allowed.has(alias));
  }, [activeProject, selectedAliases]);

  const sortedProjects = useMemo(
    () =>
      [...projects].sort(
        (left, right) => new Date(right.updated_at).getTime() - new Date(left.updated_at).getTime()
      ),
    [projects]
  );

  const currentStep = STEPS[wizardStep]?.key;

  const signalColors = useMemo(() => normalizeConfig(config).signal_colors, [config]);
  const scalingEnabled = Boolean(config.scaling_enabled);
  const totalSignalCount = activeProject?.datasets.length ?? 0;
  const focusedSidebarLayout = currentStep === "clean" || currentStep === "scale" || currentStep === "analysis";
  const scalePreviewTitle = scalingEnabled ? t.scaledSignalsTitle : t.cleanedSignalsTitle;
  const analysisActionsDisabled = !scalingEnabled;

  const toggleSelectedAlias = (alias: string, checked: boolean) => {
    setSelectedAliases((prev) => {
      if (checked) {
        return prev.includes(alias) ? prev : [...prev, alias];
      }
      return prev.filter((value) => value !== alias);
    });
  };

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
      try {
        const payload = await previewPipeline(activeProject.id, {
          config,
          dataset_aliases: filteredAliases
        });
        setPreview(payload);
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setBusyLabel(null);
      }
    }, 300);

    return () => window.clearTimeout(timeout);
  }, [activeProject?.id, config, currentStep, filteredAliases, t.runPreview]);

  const runSegmentation = async () => {
    if (!activeProject || filteredAliases.length === 0 || !scalingEnabled) {
      return;
    }
    setError(null);
    setBusyLabel(t.runSegmentation);
    try {
      const payload = await analyzeSegments(activeProject.id, {
        config,
        dataset_aliases: filteredAliases
      });
      setSegments(payload);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyLabel(null);
    }
  };

  const runCorrelations = async () => {
    if (!activeProject || filteredAliases.length === 0 || !scalingEnabled) {
      return;
    }
    setError(null);
    setBusyLabel(t.runCorrelations);
    try {
      const payload = await analyzeCorrelations(activeProject.id, {
        config,
        dataset_aliases: filteredAliases
      });
      setCorrelations(payload);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyLabel(null);
    }
  };

  const runTrends = async () => {
    if (!activeProject || filteredAliases.length === 0 || !scalingEnabled) {
      return;
    }
    setError(null);
    setBusyLabel(t.runTrends);
    try {
      const payload = await analyzeTrends(activeProject.id, {
        config,
        dataset_aliases: filteredAliases
      });
      setTrends(payload);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusyLabel(null);
    }
  };

  const runExport = async () => {
    if (!activeProject || filteredAliases.length === 0 || selectedSegmentNumbers.length === 0 || !scalingEnabled) {
      return;
    }
    setError(null);
    setBusyLabel(t.runExport);
    try {
      const payload = await exportSegments(activeProject.id, {
        config,
        dataset_aliases: filteredAliases,
        segment_numbers: selectedSegmentNumbers
      });
      setExportData(payload);
    } catch (err) {
      setError((err as Error).message);
    } finally {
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

    try {
      await uploadDatasets(
        activeProject.id,
        uploadDrafts.map((draft) => draft.file),
        uploadDrafts.map((draft) => draft.alias)
      );
      const uploadedColors = Object.fromEntries(uploadDrafts.map((draft) => [draft.alias, draft.color]));
      const nextConfig = normalizeConfig({
        ...config,
        signal_colors: {
          ...signalColors,
          ...uploadedColors
        }
      });
      await patchProject(activeProject.id, { pipeline_config: nextConfig });
      setConfig(nextConfig);
      await openProject(activeProject.id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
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

  const renderSignalSelector = (layout: "chips" | "panel" = "chips") => {
    if (!activeProject) {
      return null;
    }

    const panelLayout = layout === "panel";

    return (
      <div className={panelLayout ? "signal-selector-list signal-selector-list-panel" : "signal-selector-list signal-selector-list-inline"}>
        {activeProject.datasets.map((dataset, index) => {
          const checked = filteredAliases.includes(dataset.alias);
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
                          {filteredAliases.length}/{totalSignalCount}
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
                          updateConfig({ time_range_from: next });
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
                          updateConfig({ time_range_to: next });
                        }}
                      />
                    </label>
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
                            updateConfig({ median_kernel: normalizeMedianKernel(Number(event.target.value)) })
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
                            updateConfig({ median_kernel: normalizeMedianKernel(Number(event.target.value)) })
                          }
                        />
                      </div>
                    </label>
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
                          {filteredAliases.length}/{totalSignalCount}
                        </span>
                      </div>
                      <InfoTip content={t.scalingSignalsHint} label={t.infoAriaLabel} />
                    </div>
                    {renderSignalSelector("panel")}
                  </div>

                  <div className="control-group">
                    <div className="control-heading">
                      <h4>{t.scalingModeTitle}</h4>
                      <InfoTip content={t.scalingStepHint} label={t.infoAriaLabel} />
                    </div>
                    <div className="control-action-stack">
                      <span className={`state-badge${scalingEnabled ? " is-active" : ""}`}>
                        {scalingEnabled ? t.scalingActive : t.scalingInactive}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          updateConfig({
                            scaling_enabled: !scalingEnabled
                          })
                        }
                      >
                        {scalingEnabled ? t.undoScaling : t.applyScaling}
                      </button>
                    </div>
                  </div>

                  <div className="control-group">
                    <div className="control-heading">
                      <h4>{t.downsampleFactor}</h4>
                      <InfoTip content={t.scaleDownsampleHint} label={t.infoAriaLabel} />
                    </div>
                    <label>
                      <div className="slider-label-row">
                        <span>{t.downsampleFactor}</span>
                        <strong className="control-value">{Math.max(1, config.downsample_factor)}</strong>
                      </div>
                      <div className="range-input-row">
                        <input
                          type="range"
                          min={1}
                          max={30}
                          step={1}
                          disabled={!scalingEnabled}
                          value={Math.max(1, config.downsample_factor)}
                          onChange={(event) => updateConfig({ downsample_factor: Number(event.target.value) })}
                        />
                        <input
                          className="range-value-input"
                          type="number"
                          min={1}
                          max={30}
                          step={1}
                          disabled={!scalingEnabled}
                          value={Math.max(1, config.downsample_factor)}
                          onChange={(event) => updateConfig({ downsample_factor: Number(event.target.value) })}
                        />
                      </div>
                    </label>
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
                          {filteredAliases.length}/{totalSignalCount}
                        </span>
                      </div>
                      <InfoTip content={t.analysisSignalsHint} label={t.infoAriaLabel} />
                    </div>
                    {renderSignalSelector("panel")}
                  </div>

                  <div className="control-group">
                    <div className="control-heading">
                      <h4>{t.segmentationSettingsTitle}</h4>
                      <InfoTip content={t.analysisStepHint} label={t.infoAriaLabel} />
                    </div>
                    <div className="stack">
                      <label className="slider-control">
                        <div className="slider-label-row">
                          <span>{t.segmentWindow}</span>
                          <strong className="control-value">{config.segment_width}</strong>
                        </div>
                        <input
                          type="number"
                          min={2}
                          step={1}
                          disabled={analysisActionsDisabled}
                          value={config.segment_width}
                          onChange={(event) => updateConfig({ segment_width: Number(event.target.value) })}
                        />
                      </label>
                      <label className="slider-control">
                        <div className="slider-label-row">
                          <span>{t.segmentPenalty}</span>
                          <strong className="control-value">{config.segment_pen.toFixed(1)}</strong>
                        </div>
                        <input
                          type="number"
                          min={0}
                          step={0.1}
                          disabled={analysisActionsDisabled}
                          value={config.segment_pen}
                          onChange={(event) => updateConfig({ segment_pen: Number(event.target.value) })}
                        />
                      </label>
                      {analysisActionsDisabled && <p className="parameter-hint">{t.analysisRequiresScaling}</p>}
                    </div>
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

          <section className="main-panel">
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
                                updateConfig({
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
                </div>
              )}

              {currentStep !== "import" && currentStep !== "clean" && currentStep !== "scale" && currentStep !== "analysis" && (
                <div className="stack">
                  <div className="section-heading-main">
                    <h4>{t.selectedSignals}</h4>
                    <span className="selection-count">
                      {filteredAliases.length}/{totalSignalCount}
                    </span>
                  </div>
                  {renderSignalSelector()}
                </div>
              )}

              {currentStep === "clean" && (
                <div className="stack clean-step-content">
                  <div className="clean-plots-header">
                    <div>
                      <h4>{t.cleanedSignalsTitle}</h4>
                      <p className="muted">{t.autoPreviewHint}</p>
                    </div>
                  </div>
                  {renderProcessedPlots("clean", false, "stacked")}
                </div>
              )}

              {currentStep === "scale" && (
                <div className="stack clean-step-content">
                  <div className="clean-plots-header">
                    <div>
                      <h4>{scalePreviewTitle}</h4>
                      <p className="muted">{t.autoPreviewHint}</p>
                    </div>
                  </div>
                  {renderProcessedPlots(scalingEnabled ? "scaled" : "clean", true)}
                </div>
              )}

              {currentStep === "analysis" && (
                <div className="stack">
                  <p className="muted">{t.analysisStepHint}</p>

                  {!scalingEnabled && <p className="parameter-hint">{t.analysisRequiresScaling}</p>}

                  <button onClick={runSegmentation} disabled={analysisActionsDisabled}>
                    {t.runSegmentation}
                  </button>

                  {segments ? (
                    <>
                      {segmentChartOption && (
                        <ReactECharts option={segmentChartOption} notMerge lazyUpdate style={{ width: "100%", height: 380 }} />
                      )}
                      <h4>{t.segmentList}</h4>
                      <table>
                        <thead>
                          <tr>
                            <th>#</th>
                            <th>from</th>
                            <th>to</th>
                          </tr>
                        </thead>
                        <tbody>
                          {segments.segments.map((segment) => (
                            <tr key={segment.segment_no}>
                              <td>{segment.segment_no}</td>
                              <td>{renderTimeCell(segment.start_time, segment.start_relative)}</td>
                              <td>{renderTimeCell(segment.end_time, segment.end_relative)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </>
                  ) : (
                    <p className="muted">{t.nothingYet}</p>
                  )}

                  <div className="plot-card">
                    <button onClick={runCorrelations} disabled={analysisActionsDisabled}>
                      {t.runCorrelations}
                    </button>
                    {correlations ? (
                      <>
                        <ReactECharts
                          option={buildHeatmapOption(correlations.global_matrix, correlations.aliases)}
                          notMerge
                          lazyUpdate
                          style={{ width: "100%", height: 440 }}
                        />
                        {correlations.per_segment.map((segment) => (
                          <div className="plot-card" key={`corr-segment-${segment.segment_no}`}>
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
                          </div>
                        ))}
                      </>
                    ) : (
                      <p className="muted">{t.nothingYet}</p>
                    )}
                  </div>

                  <div className="plot-card">
                    <button onClick={runTrends} disabled={analysisActionsDisabled}>
                      {t.runTrends}
                    </button>
                    {trends ? (
                      <table>
                        <thead>
                          <tr>
                            <th>segment</th>
                            <th>range</th>
                            {trends.aliases.map((alias) => (
                              <th key={alias}>{alias}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {trends.segments.map((segment) => (
                            <tr key={segment.segment_no}>
                              <td>{segment.segment_no}</td>
                              <td>{renderRangeSummary(segment.start_time, segment.end_time, segment.start_relative, segment.end_relative)}</td>
                              {trends.aliases.map((alias) => (
                                <td key={`${segment.segment_no}-${alias}`}>{segment.trends[alias].toFixed(4)}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <p className="muted">{t.nothingYet}</p>
                    )}
                  </div>

                  <div className="plot-card">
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

                    <button onClick={runExport} disabled={analysisActionsDisabled || selectedSegmentNumbers.length === 0}>
                      {t.runExport}
                    </button>

                    {exportData && (
                      <a className="download-link" href={`${API_BASE}${exportData.download_url}`} target="_blank" rel="noreferrer">
                        {t.download}: {exportData.filename} ({exportData.row_count})
                      </a>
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

      {(busyLabel || error) && (
        <footer className="status-bar">
          {busyLabel ? `${t.busy} ${busyLabel}` : null}
          {error ? ` ${t.loadError}: ${error}` : null}
        </footer>
      )}
    </div>
  );
}
