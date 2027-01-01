import { useOcrEngineStatus } from "../../context/OcrEngineContext";
import { describeEngine, installEngines } from "../../utils/ocrEngines";
import { useMessages } from "../../i18n";

/** One line for each engine that is being installed or could not be. */
export const OcrDownloadNotice = () => {
  const t = useMessages();
  const engines = useOcrEngineStatus()?.engines ?? [];

  return engines.map((engine) => {
    const { name } = describeEngine(engine, t);
    if (engine.state === "installing") {
      return (
        <div
          key={engine.id}
          role="status"
          className="flex items-center gap-4 px-4 py-2 text-sm border-b border-base-300 bg-info/10"
        >
          <span className="font-medium whitespace-nowrap">
            {t.engines.installing(name, engine.progress)}
          </span>
          <progress
            className="flex-1 progress progress-info"
            value={engine.progress ?? undefined}
            max={100}
          />
          <span className="hidden text-xs md:inline text-base-content/60">
            {t.engines.continuesHint}
          </span>
        </div>
      );
    }
    if (engine.state === "failed") {
      return (
        <div
          key={engine.id}
          role="alert"
          className="flex items-center gap-4 px-4 py-2 text-sm border-b border-base-300 bg-error/10"
        >
          <span className="font-medium" title={engine.error_detail ?? undefined}>
            {t.engines.failed(name)}
          </span>
          <span className="flex-1 text-base-content/70">{t.engines.errors[engine.error ?? "other"]}</span>
          <button
            onClick={() => installEngines([engine.id])}
            className="btn btn-xs btn-primary"
          >
            {t.engines.retry}
          </button>
        </div>
      );
    }
    return null;
  });
};
