import React, { useEffect, useState } from "react";
import { isAxiosError, isCancel } from "axios";
import { FileText, Settings2, Upload, X } from "lucide-react";
import { OcrActionService } from "../../services/ocr-action.service";
import { parsePageSelection } from "../../utils/pageSelection";
import type { OcrEngineOptionDTO } from "../../api/types";
import type { PreOcrSettings } from "../../types";
import { useMessages } from "../../i18n";
import { EngineChoiceSection } from "./EngineChoiceSection";
import { PageSelectionSection } from "./PageSelectionSection";

interface PreOcrDialogProps {
  file: File;
  /** Engines that can read it; with one there is nothing to ask */
  engines: OcrEngineOptionDTO[];
  /** Engine of the last document */
  lastEngine: string | null;
  onClose: () => void;
  onConfirm: (settings: PreOcrSettings) => void;
}

/**
 * Asks how a file should be processed before it is uploaded.
 * Each setting is a section of its own; add new ones next to the page selection.
 */
export const PreOcrDialog: React.FC<PreOcrDialogProps> = ({
  file,
  engines,
  lastEngine,
  onClose,
  onConfirm,
}) => {
  const t = useMessages();
  const [totalPages, setTotalPages] = useState<number | null>(null);
  const [error, setError] = useState<"unreadable" | "unreachable" | null>(null);
  const [mode, setMode] = useState<"all" | "some">("all");
  const [text, setText] = useState("");
  const [chosenEngine, setChosenEngine] = useState(lastEngine);
  // The list can change while the dialog is open.
  const engine = (engines.find((e) => e.id === chosenEngine) ?? engines[0])?.id;

  useEffect(() => {
    const request = new AbortController();
    OcrActionService.inspectDocument(file, { signal: request.signal })
      .then((res) => setTotalPages(res.data.page_count))
      .catch((e) => {
        if (isCancel(e)) return;
        setError(isAxiosError(e) && e.response?.status === 400 ? "unreadable" : "unreachable");
      });
    return () => request.abort();
  }, [file]);

  const selection = parsePageSelection(text, totalPages ?? 0);
  const selectedCount =
    mode === "all" ? totalPages : selection.ok ? selection.pageCount : null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedCount === null) return;
    onConfirm({ engine, pages: mode === "all" ? undefined : text });
  };

  return (
    <div
      className="modal modal-open"
      role="dialog"
      aria-modal="true"
      aria-labelledby="pre-ocr-title"
      onKeyDown={(e) => e.key === "Escape" && onClose()}
    >
      <form onSubmit={handleSubmit} className="relative w-11/12 max-w-md modal-box">
        <button
          type="button"
          onClick={onClose}
          className="absolute top-4 right-4 btn btn-sm btn-circle btn-ghost"
          aria-label={t.close}
        >
          <X className="w-4 h-4" />
        </button>

        <h3 id="pre-ocr-title" className="flex items-center gap-2 mb-6 text-lg font-bold">
          <Settings2 className="w-5 h-5 text-primary" />
          {t.preOcr.title}
        </h3>

        <div className="space-y-6">
          <div className="flex items-center gap-3 p-3 rounded-lg bg-base-200">
            <FileText className="w-4 h-4 text-primary shrink-0" />
            <span className="flex-1 font-medium truncate" title={file.name}>
              {file.name}
            </span>
            {totalPages !== null && (
              <span className="text-sm text-base-content/70 shrink-0">
                {totalPages === 1 ? t.files.singlePage : t.files.pages(totalPages)}
              </span>
            )}
          </div>

          {error ? (
            <div role="alert" className="text-sm alert alert-error alert-soft">
              {t.preOcr[error]}
            </div>
          ) : totalPages === null ? (
            <div className="flex items-center gap-3 text-sm text-base-content/70">
              <span className="loading loading-spinner loading-sm text-primary" />
              {t.preOcr.reading}
            </div>
          ) : (
            <>
              {engines.length > 1 && (
                <EngineChoiceSection
                  engines={engines}
                  value={engine}
                  onChange={setChosenEngine}
                />
              )}
              <PageSelectionSection
                totalPages={totalPages}
                mode={mode}
                onModeChange={setMode}
                text={text}
                onTextChange={setText}
                selection={selection}
              />
            </>
          )}

          <div className="flex justify-end gap-2">
            <button type="button" onClick={onClose} className="btn btn-ghost">
              {t.cancel}
            </button>
            <button type="submit" className="btn btn-primary" disabled={selectedCount === null}>
              <Upload className="w-4 h-4" />
              {selectedCount === null ? t.header.upload : t.preOcr.upload(selectedCount)}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
};
