import React, { useState } from "react";
import { Download, X, Layers, BookOpen, FileCode } from "lucide-react";
import { DualRangeSlider } from "../ui/DualRangeSlider";
import { useMessages } from "../../i18n";
import type { ExportOptions } from "../../utils/exportUtils";

interface PdfExportDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onExport: (options: ExportOptions) => Promise<void>;
  /** Pages that can be exported, ascending; numbers may skip */
  pageNumbers: number[];
}

export const PdfExportDialog: React.FC<PdfExportDialogProps> = ({
  isOpen,
  onClose,
  onExport,
  pageNumbers,
}) => {
  const firstPage = pageNumbers[0];
  const lastPage = pageNumbers[pageNumbers.length - 1];
  const [range, setRange] = useState<[number, number]>([firstPage, lastPage]);
  const t = useMessages();
  const [startInput, setStartInput] = useState<string>(firstPage.toString());
  const [endInput, setEndInput] = useState<string>(lastPage.toString());
  const [includeChanges, setIncludeChanges] = useState(true);
  const [mergeHyphens, setMergeHyphens] = useState(true);
  const [dropPageMarks, setDropPageMarks] = useState(true);
  const [format, setFormat] = useState<ExportOptions["format"]>("layout-pdf");
  const [isLoading, setIsLoading] = useState(false);

  // State initializes on mount when dialog opens (controlled by key or conditional rendering in parent)

  const handleSliderChange = (newRange: [number, number]) => {
    if (isLoading) return;
    setRange(newRange);
    setStartInput(newRange[0].toString());
    setEndInput(newRange[1].toString());
  };

  const handleStartBlur = () => {
    if (isLoading) return;
    let val = parseInt(startInput);
    if (isNaN(val)) val = firstPage;
    val = Math.max(firstPage, Math.min(val, range[1]));
    setRange([val, range[1]]);
    setStartInput(val.toString());
  };

  const handleEndBlur = () => {
    if (isLoading) return;
    let val = parseInt(endInput);
    if (isNaN(val)) val = lastPage;
    val = Math.max(range[0], Math.min(val, lastPage));
    setRange([range[0], val]);
    setEndInput(val.toString());
  };

  const handleKeyDown = (
    e: React.KeyboardEvent<HTMLInputElement>,
    handler: () => void,
  ) => {
    if (e.key === "Enter") {
      handler();
    }
  };

  const pageCount = pageNumbers.filter(
    (page) => page >= range[0] && page <= range[1],
  ).length;

  if (!isOpen) return null;

  const handleExport = async () => {
    setIsLoading(true);
    await onExport({
      startPage: range[0],
      endPage: range[1],
      format,
      includeChanges,
      mergeHyphens,
      dropPageMarks,
    });
    setIsLoading(false);
    onClose();
  };

  return (
    <div className={`modal ${isOpen ? "modal-open" : ""}`}>
      <div className="relative w-11/12 max-w-md modal-box">
        <button
          onClick={onClose}
          disabled={isLoading}
          className="absolute top-4 right-4 btn btn-sm btn-circle btn-ghost disabled:bg-transparent disabled:text-base-content/20"
        >
          <X className="w-4 h-4" />
        </button>

        <h3 className="flex items-center gap-2 mb-6 text-lg font-bold">
          <Download className="w-5 h-5 text-primary" />
          {t.export.title}
        </h3>

        <div className="space-y-6">
          {/* Format Selector Tabs */}
          <div className="space-y-2">
            <label className="py-0 label">
              <span className="font-medium label-text">{t.export.format}</span>
            </label>
            <div className="flex w-full p-1 join bg-base-200/50">
              <button
                type="button"
                className={`join-item btn btn-xs h-8 flex-1 transition-all duration-200 ${
                  format === "layout-pdf"
                    ? "btn-primary shadow-lg scale-105 z-10"
                    : "btn-ghost text-base-content/50 hover:text-base-content/80"
                }`}
                onClick={() => !isLoading && setFormat("layout-pdf")}
                disabled={isLoading}
              >
                <Layers size={14} className="mr-1.5" />
                <span>{t.export.layoutPdf}</span>
              </button>
              <button
                type="button"
                className={`join-item btn btn-xs h-8 flex-1 transition-all duration-200 ${
                  format === "semantic-pdf"
                    ? "btn-primary shadow-lg scale-105 z-10"
                    : "btn-ghost text-base-content/50 hover:text-base-content/80"
                }`}
                onClick={() => !isLoading && setFormat("semantic-pdf")}
                disabled={isLoading}
              >
                <BookOpen size={14} className="mr-1.5" />
                <span>{t.export.semanticPdf}</span>
              </button>
              <button
                type="button"
                className={`join-item btn btn-xs h-8 flex-1 transition-all duration-200 ${
                  format === "markdown"
                    ? "btn-primary shadow-lg scale-105 z-10"
                    : "btn-ghost text-base-content/50 hover:text-base-content/80"
                }`}
                onClick={() => !isLoading && setFormat("markdown")}
                disabled={isLoading}
              >
                <FileCode size={14} className="mr-1.5" />
                <span>Markdown</span>
              </button>
            </div>
            <p className="text-xs text-base-content/60 leading-relaxed min-h-[32px] px-1">
              {format === "layout-pdf" && t.export.layoutPdfHint}
              {format === "semantic-pdf" && t.export.semanticPdfHint}
              {format === "markdown" && t.export.markdownHint}
            </p>
          </div>

          {/* Page Range Selectors */}
          <div className="flex items-center justify-between text-sm font-medium">
            <span>{t.export.from(range[0])}</span>
            <span>{t.export.to(range[1])}</span>
          </div>

          <div className="px-2">
            <DualRangeSlider
              min={firstPage}
              max={lastPage}
              value={range}
              onChange={handleSliderChange}
              disabled={isLoading}
            />
          </div>

          <div className="flex gap-4">
            <div className="w-full form-control">
              <label className="label">
                <span className="label-text">{t.export.firstPage}</span>
              </label>
              <input
                type="number"
                min={firstPage}
                max={range[1]}
                value={startInput}
                onChange={(e) => setStartInput(e.target.value)}
                onBlur={handleStartBlur}
                onKeyDown={(e) => handleKeyDown(e, handleStartBlur)}
                className="w-full input input-bordered"
                disabled={isLoading}
              />
            </div>
            <div className="w-full form-control">
              <label className="label">
                <span className="label-text">{t.export.lastPage}</span>
              </label>
              <input
                type="number"
                min={range[0]}
                max={lastPage}
                value={endInput}
                onChange={(e) => setEndInput(e.target.value)}
                onBlur={handleEndBlur}
                onKeyDown={(e) => handleKeyDown(e, handleEndBlur)}
                className="w-full input input-bordered"
                disabled={isLoading}
              />
            </div>
          </div>

          {/* Options Section */}
          <div className="pt-4 border-t border-base-content/10">
            <label className="flex items-center gap-3 pr-4 cursor-pointer label">
              <span className="flex-1 label-text">
                <span className="block font-medium">
                  {t.export.includeChanges}
                </span>
              </span>
              <input
                type="checkbox"
                className="toggle toggle-primary toggle-sm"
                checked={includeChanges}
                onChange={(e) => setIncludeChanges(e.target.checked)}
                disabled={isLoading}
              />
            </label>
            <span className="block text-xs text-base-content/60 mt-0.5">
              {t.export.includeChangesHint}
            </span>
          </div>

          {format !== "layout-pdf" && (
            <div className="pt-4 border-t border-base-content/10">
              <label className="flex items-center gap-3 pr-4 cursor-pointer label">
                <span className="flex-1 label-text">
                  <span className="block font-medium">{t.export.dropPageMarks}</span>
                </span>
                <input
                  type="checkbox"
                  className="toggle toggle-primary toggle-sm"
                  checked={dropPageMarks}
                  onChange={(e) => setDropPageMarks(e.target.checked)}
                  disabled={isLoading}
                />
              </label>
              <span className="block text-xs text-base-content/60 mt-0.5">
                {t.export.dropPageMarksHint}
              </span>
            </div>
          )}

          {format !== "layout-pdf" && (
            <div className="pt-4 border-t border-base-content/10">
              <label className="flex items-center gap-3 pr-4 cursor-pointer label">
                <span className="flex-1 label-text">
                  <span className="block font-medium">
                    {t.export.mergeHyphens}
                  </span>
                </span>
                <input
                  type="checkbox"
                  className="toggle toggle-primary toggle-sm"
                  checked={mergeHyphens}
                  onChange={(e) => setMergeHyphens(e.target.checked)}
                  disabled={isLoading}
                />
              </label>
              <span className="block text-xs text-base-content/60 mt-0.5">
                {t.export.mergeHyphensHint}
              </span>
            </div>
          )}

          <div className="flex justify-end gap-2 mt-6">
            <button
              onClick={onClose}
              className="btn btn-ghost"
              disabled={isLoading}
            >
              {t.cancel}
            </button>
            <button
              onClick={handleExport}
              className="btn btn-primary"
              disabled={isLoading || pageCount === 0}
            >
              {isLoading ? (
                <span className="loading loading-spinner loading-sm" />
              ) : (
                <Download className="w-4 h-4 mr-2" />
              )}
              {isLoading
                ? t.export.preparing
                : t.export.download(pageCount)}
            </button>
          </div>
        </div>
      </div>
      <form method="dialog" className="modal-backdrop">
        <button onClick={onClose}>{t.close}</button>
      </form>
    </div>
  );
};
