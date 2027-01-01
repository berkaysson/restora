import { FileList } from "./FileList";
import { Header } from "./header/Header";
import { LoadingOverlay } from "./ui/LoadingOverlay";
import { OcrDownloadNotice } from "./ui/OcrDownloadNotice";
import { ImagePreview } from "./preview/ImagePreview";
import { TextEditor } from "./editor/TextEditor";
import { LogPanel } from "./logs/LogPanel";
import { useLayout } from "../context/LayoutContext";
import { useAnalysis } from "../context/AnalysisContext";
import { useFileProcessing } from "../hooks/useFileProcessing";
import { usePdfExport } from "../hooks/usePdfExport";
import { PdfExportDialog } from "./modals/PdfExportDialog";
import { EngineChoiceDialog } from "./engines/EngineChoiceDialog";
import { EngineSettingsDialog } from "./engines/EngineSettingsDialog";
import { EngineSetupDialog } from "./engines/EngineSetupDialog";
import { useOcrEngineStatus } from "../context/OcrEngineContext";
import { isUsable } from "../utils/ocrEngines";
import { PanelTopOpen } from "lucide-react";
import { useState } from "react";
import { useMessages } from "../i18n";

export const MainLayout = () => {
  const t = useMessages();
  const {
    leftPanelWidth,
    isFileListOpen,
    setIsFileListOpen,
    isOverlayOpen,
    setIsOverlayOpen,
    loading,
    loadingMessage,
    progress,
    processedPages,
    totalPages,
    containerRef,
    startResizing,
    isHeaderCompact,
    setIsHeaderCompact,
  } = useLayout();

  const { data, clearAnalysis } = useAnalysis();
  const { handleUpload, handleOpenFile, cancelProcessing } = useFileProcessing();
  const { handleExportPdf } = usePdfExport();
  const [isExportDialogOpen, setIsExportDialogOpen] = useState(false);

  const ocr = useOcrEngineStatus();
  const engines = ocr?.engines ?? [];
  const usableEngines = engines.filter(isUsable);
  const nothingInstalled =
    engines.length > 0 && engines.every((engine) => engine.state === "absent");
  const [setupPostponed, setSetupPostponed] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  /** Picked, but not uploaded until the user says how to read it. */
  const [pendingFile, setPendingFile] = useState<File | null>(null);

  const handlePickFile = (file: File) => {
    if (nothingInstalled) setSetupPostponed(false);
    else if (engines.length > 0 && usableEngines.length === 0) setIsSettingsOpen(true);
    else if (usableEngines.length > 1) setPendingFile(file);
    else handleUpload(file, usableEngines[0]?.id);
  };

  const handleOpenExportDialog = () => {
    setIsExportDialogOpen(true);
  };

  return (
    <div className="flex flex-col h-screen font-sans text-base-content bg-base-100 selection:bg-primary/30">
      <FileList
        isOpen={isFileListOpen}
        onClose={() => setIsFileListOpen(false)}
        onSelect={handleOpenFile}
      />

      <Header
        loading={loading}
        data={data}
        onOpenFileList={() => setIsFileListOpen(true)}
        onUpload={handlePickFile}
        onOpenSettings={() => setIsSettingsOpen(true)}
        onClear={clearAnalysis}
      />

      <OcrDownloadNotice />

      {isHeaderCompact && (
        <button
          onClick={() => setIsHeaderCompact(false)}
          className="fixed top-2 left-2 z-60 btn btn-sm btn-circle btn-primary shadow-lg hover:scale-110 transition-all duration-200"
          title={t.header.show}
        >
          <PanelTopOpen className="w-4 h-4" />
        </button>
      )}

      <div className="relative flex flex-1 overflow-hidden" ref={containerRef}>
        <LoadingOverlay
          isOpen={isOverlayOpen}
          loading={loading}
          message={loadingMessage}
          progress={progress}
          processedPages={processedPages}
          totalPages={totalPages}
          onClose={() => setIsOverlayOpen(false)}
          onCancel={cancelProcessing}
        />

        {/* Left Panel: Visual Analysis */}
        <div
          style={{ width: `${leftPanelWidth}%` }}
          className="h-full relative shrink-0 transition-[width] duration-75 ease-out will-change-[width]"
        >
          <ImagePreview />
        </div>

        {/* Resizer Handle */}
        <div
          className="w-1.5 h-full cursor-col-resize bg-base-200 hover:bg-primary/50 active:bg-primary z-40 transition-colors flex flex-col justify-center items-center shadow-sm select-none shrink-0"
          onMouseDown={startResizing}
        >
          <div className="w-0.5 h-8 bg-base-content/20 rounded-full" />
        </div>

        {/* Right Panel: Content Editor */}
        <div
          className="h-full relative shrink-0 bg-base-100 transition-[width] duration-75 ease-out will-change-[width]"
          style={{ width: `calc(100% - ${leftPanelWidth}% - 6px)` }}
        >
          <TextEditor />
        </div>
      </div>

      <LogPanel
        onOpenOverlay={() => setIsOverlayOpen(true)}
        showOverlayButton={!!data || loading}
        showExportButton={!!data && !loading}
        onExportPdf={handleOpenExportDialog}
      />

      {nothingInstalled && !setupPostponed && !isSettingsOpen && (
        <EngineSetupDialog engines={engines} onClose={() => setSetupPostponed(true)} />
      )}
      {isSettingsOpen && (
        <EngineSettingsDialog
          engines={engines}
          onClose={() => {
            // Whoever removed everything here should not be asked right away.
            setSetupPostponed(true);
            setIsSettingsOpen(false);
          }}
        />
      )}
      {pendingFile && usableEngines.length > 0 && (
        <EngineChoiceDialog
          filename={pendingFile.name}
          engines={usableEngines}
          selected={ocr?.selected ?? null}
          onStart={(engine) => {
            setPendingFile(null);
            handleUpload(pendingFile, engine);
          }}
          onCancel={() => setPendingFile(null)}
        />
      )}

      {data && isExportDialogOpen && (
        <PdfExportDialog
          isOpen={isExportDialogOpen}
          onClose={() => setIsExportDialogOpen(false)}
          onExport={handleExportPdf}
          totalPages={totalPages}
        />
      )}
    </div>
  );
};
