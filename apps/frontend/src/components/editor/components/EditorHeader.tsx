import React, { useState } from "react";
import {
  Layers,
  FileText,
  AlignLeft,
  LayoutTemplate,
  Gauge,
  RotateCcw,
  Eye,
  EyeOff,
  Undo2,
  Eraser,
} from "lucide-react";
import { useAnalysis } from "../../../context/AnalysisContext";
import { useEditor } from "../../../context/EditorContext";
import { useMessages } from "../../../i18n";
import { SaveStatus } from "./SaveStatus";
import { CleanupDialog } from "../../modals/CleanupDialog";

export type EditorViewMode = "text-lines" | "layout-blocks" | "confidence";

interface EditorHeaderProps {
  availableLabels: string[];
  hiddenLabels: string[];
  onToggleLabel: (label: string) => void;
  allLabels: string[];
  globalHiddenLabels: string[];
  onToggleGlobalLabel: (label: string) => void;
  onResetFilters: () => void;
  viewMode: EditorViewMode;
  onViewModeChange: (mode: EditorViewMode) => void;
}

/**
 * Header component with zoom controls and label filters
 */
export const EditorHeader: React.FC<EditorHeaderProps> = ({
  availableLabels,
  hiddenLabels,
  onToggleLabel,
  allLabels,
  globalHiddenLabels,
  onToggleGlobalLabel,
  onResetFilters,
  viewMode,
  onViewModeChange,
}) => {
  const { showLayoutDetails, setShowLayoutDetails } = useEditor();
  const { deletedLineCount, restoreLastDeletedLine, isPageEdited, resetPage } = useAnalysis();
  const [isCleanupOpen, setIsCleanupOpen] = useState(false);
  const t = useMessages();
  return (
    <div className="sticky top-0 z-20 flex flex-col gap-1 p-2 border-b shadow-sm border-base-content/5 bg-base-100">
      <div className="flex flex-wrap items-center justify-between gap-1">
        <div className="flex items-center gap-2">
          {/* View Mode Toggle */}
          <div className="p-1 join bg-base-200/50">
            <button
              onClick={() => onViewModeChange("text-lines")}
              className={`join-item btn btn-xs h-8 px-3 transition-all duration-200 ${
                viewMode === "text-lines"
                  ? "btn-primary shadow-lg scale-105 z-10"
                  : "btn-ghost text-base-content/50 hover:text-base-content/80"
              }`}
              title={t.editor.textViewTitle}
            >
              <AlignLeft size={14} />
              <span className="hidden sm:inline">{t.editor.textView}</span>
            </button>
            <button
              onClick={() => onViewModeChange("layout-blocks")}
              className={`join-item btn btn-xs h-8 px-3 transition-all duration-200 ${
                viewMode === "layout-blocks"
                  ? "btn-secondary shadow-lg scale-105 z-10"
                  : "btn-ghost text-base-content/50 hover:text-base-content/80"
              }`}
              title={t.editor.layoutViewTitle}
            >
              <LayoutTemplate size={14} />
              <span className="hidden sm:inline">{t.editor.layoutView}</span>
            </button>
            <button
              onClick={() => onViewModeChange("confidence")}
              className={`join-item btn btn-xs h-8 px-3 transition-all duration-200 ${
                viewMode === "confidence"
                  ? "btn-warning shadow-lg scale-105 z-10"
                  : "btn-ghost text-base-content/50 hover:text-base-content/80"
              }`}
              title={t.editor.confidenceViewTitle}
            >
              <Gauge size={14} />
              <span className="hidden sm:inline">{t.editor.confidenceView}</span>
            </button>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1 ml-auto">
          <button
            onClick={() => setIsCleanupOpen(true)}
            className="btn btn-ghost btn-xs"
            title={t.cleanup.openTitle}
          >
            <Eraser size={14} />
            {t.cleanup.open}
          </button>
          {deletedLineCount > 0 && (
            <button
              onClick={restoreLastDeletedLine}
              className="btn btn-ghost btn-xs"
              title={t.editor.restoreLineTitle}
            >
              <Undo2 size={14} />
              {t.editor.restoreLine(deletedLineCount)}
            </button>
          )}
          {isPageEdited && (
            <button
              onClick={() => confirm(t.editor.confirmResetPage) && resetPage()}
              className="btn btn-ghost btn-xs"
              title={t.editor.resetPageTitle}
            >
              <RotateCcw size={14} />
              {t.editor.resetPage}
            </button>
          )}
          <SaveStatus />
        </div>
      </div>
      {isCleanupOpen && <CleanupDialog onClose={() => setIsCleanupOpen(false)} />}

      {/* Labels Management Accordion */}
      {(allLabels.length > 0 || availableLabels.length > 0 || viewMode === "layout-blocks") && (
        <details className="overflow-hidden border rounded-lg collapse collapse-arrow bg-base-200/30 border-base-content/5 group">
          <summary className="flex items-center min-h-0 gap-3 px-3 py-2 text-xs font-black transition-colors cursor-pointer collapse-title hover:bg-base-content/5">
            <Layers size={16} className="text-secondary" />
            <span className="tracking-tight uppercase">
              {t.editor.labels}
            </span>

            {(hiddenLabels.length > 0 || globalHiddenLabels.length > 0) && (
              <button
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  onResetFilters();
                }}
                className="z-30 btn btn-ghost btn-xs btn-square text-secondary tooltip tooltip-left"
                data-tip={t.editor.resetLabels}
              >
                <RotateCcw size={14} strokeWidth={3} />
              </button>
            )}
          </summary>
          <div className="collapse-content pb-2! px-2! flex flex-col gap-2 mt-1">
            {/* View Settings section */}
            {viewMode === "layout-blocks" && (
              <div className="flex flex-wrap items-center gap-2 px-2 py-1.5 rounded-lg bg-base-200/50 border border-base-content/5">
                <div className="flex items-center gap-1.5 mr-2">
                  <Layers size={14} className="text-secondary" />
                  <span className="text-[11px] font-bold uppercase tracking-wider text-secondary">
                    {t.editor.viewSettings}
                  </span>
                </div>
                <div
                  className="flex items-center gap-2 px-2 py-1 transition-all rounded-lg cursor-pointer bg-secondary/5 hover:bg-secondary/10 group/toggle"
                  onClick={() => setShowLayoutDetails(!showLayoutDetails)}
                  title={
                    showLayoutDetails
                      ? t.editor.hideReadingOrder
                      : t.editor.showReadingOrder
                  }
                >
                  <div
                    className={`w-8 h-4 rounded-full relative transition-colors duration-300 ${
                      showLayoutDetails ? "bg-secondary" : "bg-base-content/20"
                    }`}
                  >
                    <div
                      className="absolute top-0.5 w-3 h-3 rounded-full bg-white transition-all duration-300 shadow-sm"
                      style={{ left: showLayoutDetails ? "18px" : "2px" }}
                    />
                  </div>
                  <div className="flex items-center gap-1.5">
                    {showLayoutDetails ? (
                      <Eye size={12} className="text-secondary" />
                    ) : (
                      <EyeOff size={12} className="text-base-content/40" />
                    )}
                    <span
                      className={`text-[10px] font-black uppercase tracking-widest transition-colors ${
                        showLayoutDetails
                          ? "text-secondary"
                          : "text-base-content/40"
                      }`}
                    >
                      {t.editor.readingOrder}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {/* Global section toggle — all pages */}
            {allLabels.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 px-2 py-1.5 rounded-lg bg-base-200/60 border border-base-content/5">
                <div className="flex items-center gap-1.5 mr-2">
                  <Layers size={14} className="text-secondary" />
                  <span className="text-[11px] font-bold uppercase tracking-wider text-secondary">
                    {t.editor.allPages}
                  </span>
                </div>
                {allLabels.map((label) => {
                  const isHidden = globalHiddenLabels.includes(label);
                  return (
                    <button
                      key={`global-${label}`}
                      onClick={() => onToggleGlobalLabel(label)}
                      className={`btn btn-xs normal-case ${
                        isHidden
                          ? "btn-ghost text-base-content/40 line-through bg-base-300 border-base-content/10"
                          : "btn-secondary text-secondary-content border-0"
                      }`}
                      title={
                        isHidden
                          ? t.editor.showOnAllPages(label)
                          : t.editor.hideOnAllPages(label)
                      }
                    >
                      {label}
                    </button>
                  );
                })}
              </div>
            )}

            {/* Per-page section toggle */}
            {availableLabels.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 px-2 py-1.5 rounded-lg bg-base-200/40 border border-base-content/5">
                <div className="flex items-center gap-1.5 mr-2">
                  <FileText size={14} className="text-primary" />
                  <span className="text-[11px] font-bold uppercase tracking-wider text-primary">
                    {t.editor.thisPage}
                  </span>
                </div>{" "}
                {availableLabels.map((label) => {
                  const isHidden = hiddenLabels.includes(label);
                  return (
                    <button
                      key={label}
                      onClick={() => onToggleLabel(label)}
                      className={`btn btn-xs normal-case border-0 ${
                        isHidden
                          ? "btn-ghost text-base-content/40 line-through bg-base-300"
                          : "btn-primary text-primary-content"
                      }`}
                      title={isHidden ? t.editor.show : t.editor.hide}
                    >
                      {label}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </details>
      )}
    </div>
  );
};
