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
import { PreOcrDialog } from "./modals/PreOcrDialog";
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

  const { data, pageNumbers, clearAnalysis } = useAnalysis();
  const { handleUpload, handleOpenFile, cancelProcessing } = useFileProcessing();
  const { handleExportPdf } = usePdfExport();
  /** Picked file whose settings are being asked; not uploaded yet */
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [isExportDialogOpen, setIsExportDialogOpen] = useState(false);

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
        onSelectFile={setPendingFile}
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

      {pendingFile && (
        <PreOcrDialog
          file={pendingFile}
          onClose={() => setPendingFile(null)}
          onConfirm={(settings) => {
            setPendingFile(null);
            handleUpload(pendingFile, settings);
          }}
        />
      )}

      {data && isExportDialogOpen && (
        <PdfExportDialog
          isOpen={isExportDialogOpen}
          onClose={() => setIsExportDialogOpen(false)}
          onExport={handleExportPdf}
          pageNumbers={pageNumbers}
        />
      )}
    </div>
  );
};
