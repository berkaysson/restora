import { useState } from "react";
import { CheckCircle2, Download, RotateCw, Trash2, X } from "lucide-react";
import { isAxiosError } from "axios";
import type { OcrEngineOptionDTO } from "../../api/types";
import { useMessages } from "../../i18n";
import { EnginesService } from "../../services/engines.service";
import { describeEngine, formatSize, installEngines } from "../../utils/ocrEngines";

interface EngineSettingsDialogProps {
  engines: OcrEngineOptionDTO[];
  onClose: () => void;
}

/** Install or remove engines at any time. */
export const EngineSettingsDialog = ({ engines, onClose }: EngineSettingsDialogProps) => {
  const t = useMessages();

  return (
    <div className="modal modal-open" role="dialog" aria-labelledby="engine-settings-title">
      <div className="relative w-11/12 max-w-lg modal-box">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 btn btn-sm btn-circle btn-ghost"
          aria-label={t.close}
        >
          <X className="w-4 h-4" />
        </button>
        <h3 id="engine-settings-title" className="text-lg font-bold">
          {t.engines.settingsTitle}
        </h3>
        <p className="mt-1 mb-5 text-sm text-base-content/60">{t.engines.settingsHint}</p>

        <div className="space-y-3">
          {engines.map((engine) => (
            <EngineRow key={engine.id} engine={engine} />
          ))}
        </div>
      </div>
      <div className="modal-backdrop">
        <button onClick={onClose}>{t.close}</button>
      </div>
    </div>
  );
};

const EngineRow = ({ engine }: { engine: OcrEngineOptionDTO }) => {
  const t = useMessages();
  const { name, hint } = describeEngine(engine, t);
  const [busy, setBusy] = useState(false);

  const install = async () => {
    setBusy(true);
    await installEngines([engine.id]);
    setBusy(false);
  };

  const remove = async () => {
    const question =
      engine.state === "installing"
        ? t.engines.confirmStop(name)
        : t.engines.confirmRemove(name);
    if (!confirm(question)) return;
    setBusy(true);
    try {
      await EnginesService.remove(engine.id);
    } catch (error) {
      const reading = isAxiosError(error) && error.response?.status === 409;
      alert(reading ? t.engines.inUse : t.engines.removeFailed);
    } finally {
      setBusy(false);
    }
  };

  const spinner = <span className="loading loading-spinner loading-xs" />;

  return (
    <div className="p-4 border rounded-xl border-base-content/10">
      <div className="flex items-center gap-3">
        <div className="flex-1">
          <div className="flex items-center gap-2 font-semibold">
            {name}
            {engine.state === "installed" && (
              <span className="flex items-center gap-1 text-xs font-normal text-success">
                <CheckCircle2 className="w-3.5 h-3.5" />
                {t.engines.installed}
              </span>
            )}
          </div>
          <p className="mt-1 text-sm text-base-content/70">{hint}</p>
        </div>

        {(engine.state === "absent" || engine.state === "failed") && (
          <button onClick={install} disabled={busy} className="btn btn-sm btn-primary">
            {busy ? (
              spinner
            ) : engine.state === "failed" ? (
              <RotateCw className="w-4 h-4" />
            ) : (
              <Download className="w-4 h-4" />
            )}
            {engine.state === "failed"
              ? t.engines.retry
              : t.engines.download(formatSize(engine.download_size, t))}
          </button>
        )}
        {engine.state === "installed" && engine.removable && (
          <button
            onClick={remove}
            disabled={busy}
            className="btn btn-sm btn-ghost text-error"
          >
            {busy ? spinner : <Trash2 className="w-4 h-4" />}
            {t.engines.remove}
          </button>
        )}
        {engine.state === "installing" && engine.removable && (
          <button onClick={remove} disabled={busy} className="btn btn-sm btn-ghost">
            {busy && spinner}
            {t.cancel}
          </button>
        )}
        {engine.state === "removing" && (
          <span className="flex items-center gap-2 text-sm text-base-content/60">
            {spinner}
            {t.engines.removing}
          </span>
        )}
      </div>

      {engine.state === "installing" && (
        <div className="flex items-center gap-3 mt-3 text-xs text-base-content/60">
          <progress
            className="flex-1 progress progress-primary"
            value={engine.progress ?? undefined}
            max={100}
          />
          {engine.progress === null ? t.engines.preparing : t.percent(engine.progress)}
        </div>
      )}
      {engine.state === "failed" && (
        <p className="mt-2 text-sm text-error" title={engine.error_detail ?? undefined}>
          {t.engines.errors[engine.error ?? "other"]}
        </p>
      )}
    </div>
  );
};
