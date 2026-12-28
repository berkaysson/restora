import { useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Eraser, Undo2, X } from "lucide-react";
import { useAnalysis } from "../../context/AnalysisContext";
import { useMessages } from "../../i18n";
import {
  findCleanupLines,
  loadCleanupSettings,
  saveCleanupSettings,
  type CleanupSettings,
} from "../../utils/cleanup";

/** Lines listed in the preview; the count above it is always complete */
const PREVIEW_LIMIT = 100;

/**
 * Chooses what the quick cleanup deletes, shows those lines, and deletes them.
 * The settings are remembered; the last cleanup can be undone.
 */
export const CleanupDialog = ({ onClose }: { onClose: () => void }) => {
  const t = useMessages();
  const { data, allPages, edits, deleteLines, cleanedLineCount, undoCleanup } = useAnalysis();
  const [settings, setSettings] = useState(loadCleanupSettings);

  const change = (changed: Partial<CleanupSettings>) => {
    const next = { ...settings, ...changed };
    setSettings(next);
    saveCleanupSettings(next);
  };

  const lines = useMemo(
    () =>
      findCleanupLines(
        settings.scope === "document" ? allPages : data ? [data] : [],
        edits,
        settings,
      ),
    [settings, allPages, data, edits],
  );

  // Outside the editor header, whose stacking order would put it under other panels
  return createPortal(
    <div
      className="modal modal-open"
      role="dialog"
      aria-modal="true"
      aria-labelledby="cleanup-title"
      onKeyDown={(e) => e.key === "Escape" && onClose()}
    >
      <div className="w-11/12 max-w-md modal-box">
        <button
          autoFocus
          onClick={onClose}
          className="absolute top-4 right-4 btn btn-sm btn-circle btn-ghost"
          aria-label={t.close}
        >
          <X className="w-4 h-4" />
        </button>
        <h3 id="cleanup-title" className="flex items-center gap-2 mb-4 text-lg font-bold">
          <Eraser className="w-5 h-5 text-primary" />
          {t.cleanup.title}
        </h3>

        <div className="space-y-4">
          <div className="w-full join">
            {(["page", "document"] as const).map((scope) => (
              <button
                key={scope}
                aria-pressed={settings.scope === scope}
                onClick={() => change({ scope })}
                className={`flex-1 join-item btn btn-sm ${settings.scope === scope ? "btn-primary" : ""}`}
              >
                {scope === "page" ? t.editor.thisPage : t.editor.allPages}
              </button>
            ))}
          </div>

          <div>
            <label className="flex items-center justify-between gap-3 text-sm font-medium cursor-pointer">
              {t.cleanup.unlabelled}
              <input
                type="checkbox"
                className="toggle toggle-primary toggle-sm"
                checked={settings.unlabelled}
                onChange={(e) => change({ unlabelled: e.target.checked })}
              />
            </label>
            <p className="text-xs text-base-content/60">{t.cleanup.unlabelledHint}</p>
          </div>

          <div>
            <label className="flex items-center justify-between gap-3 text-sm font-medium cursor-pointer">
              {t.cleanup.lowConfidence}
              <input
                type="checkbox"
                className="toggle toggle-primary toggle-sm"
                checked={settings.lowConfidence}
                onChange={(e) => change({ lowConfidence: e.target.checked })}
              />
            </label>
            <label className="flex items-center gap-3 mt-2 text-xs">
              <span className="w-28 shrink-0">{t.cleanup.below(settings.minConfidence)}</span>
              <input
                type="range"
                min={5}
                max={100}
                step={5}
                value={settings.minConfidence}
                disabled={!settings.lowConfidence}
                onChange={(e) => change({ minConfidence: Number(e.target.value) })}
                className="flex-1 range range-primary range-xs"
              />
            </label>
          </div>

          <div>
            <p className="text-sm font-medium" aria-live="polite">
              {t.cleanup.found(lines.length)}
            </p>
            {lines.length > 0 && (
              <ul className="mt-2 overflow-y-auto text-xs border divide-y rounded-lg max-h-48 border-base-content/10 divide-base-content/5">
                {lines.slice(0, PREVIEW_LIMIT).map((line) => (
                  <li
                    key={`${line.pageNumber}-${line.sourceIndex}`}
                    className="flex items-center gap-2 px-2 py-1"
                  >
                    <span className="flex-1 truncate" title={line.text}>
                      {line.text}
                    </span>
                    {line.unlabelled && (
                      <span className="badge badge-ghost badge-xs">{t.editor.noLabel}</span>
                    )}
                    <span className="text-base-content/60">
                      {t.cleanup.lineInfo(line.pageNumber, line.confidence)}
                    </span>
                  </li>
                ))}
                {lines.length > PREVIEW_LIMIT && (
                  <li className="px-2 py-1 text-base-content/60">
                    {t.cleanup.more(lines.length - PREVIEW_LIMIT)}
                  </li>
                )}
              </ul>
            )}
            <p className="mt-2 text-xs text-base-content/60">{t.cleanup.correctedKept}</p>
          </div>
        </div>

        <div className="modal-action">
          {cleanedLineCount > 0 && (
            <button onClick={undoCleanup} className="btn btn-ghost btn-sm">
              <Undo2 size={14} />
              {t.cleanup.undo(cleanedLineCount)}
            </button>
          )}
          <button
            onClick={() => deleteLines(lines)}
            disabled={lines.length === 0}
            className="btn btn-primary btn-sm"
          >
            <Eraser size={14} />
            {t.cleanup.clean(lines.length)}
          </button>
        </div>
      </div>
      <div className="modal-backdrop" onClick={onClose} />
    </div>,
    document.body,
  );
};
