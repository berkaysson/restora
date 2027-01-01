import { useState } from "react";
import { Download, Scan } from "lucide-react";
import type { OcrEngineOptionDTO } from "../../api/types";
import { useMessages } from "../../i18n";
import { describeEngine, formatSize, installEngines } from "../../utils/ocrEngines";

interface EngineSetupDialogProps {
  engines: OcrEngineOptionDTO[];
  onClose: () => void;
}

/** Shown when no engine is installed (first start): which ones to download. */
export const EngineSetupDialog = ({ engines, onClose }: EngineSetupDialogProps) => {
  const t = useMessages();
  const [chosen, setChosen] = useState(
    () => new Set<string>(engines.filter((e) => e.recommended).map((e) => e.id)),
  );
  const [starting, setStarting] = useState(false);

  const size = engines
    .filter((e) => chosen.has(e.id))
    .reduce((sum, e) => sum + e.download_size, 0);

  const toggle = (id: string) => {
    const next = new Set(chosen);
    if (!next.delete(id)) next.add(id);
    setChosen(next);
  };

  const start = async () => {
    setStarting(true);
    const accepted = await installEngines([...chosen]);
    setStarting(false);
    if (accepted) onClose();
  };

  return (
    <div className="modal modal-open" role="dialog" aria-labelledby="engine-setup-title">
      <div className="w-11/12 max-w-lg modal-box">
        <div className="flex flex-col items-center gap-3 mb-6 text-center">
          <div className="p-3 rounded-xl bg-primary/10 text-primary">
            <Scan className="w-7 h-7" />
          </div>
          <h3 id="engine-setup-title" className="text-xl font-bold">
            {t.engines.setupTitle}
          </h3>
          <p className="text-sm text-base-content/60">{t.engines.setupHint}</p>
        </div>

        <div className="space-y-3">
          {engines.map((engine) => {
            const { name, hint } = describeEngine(engine, t);
            return (
              <label
                key={engine.id}
                className={`flex items-start gap-4 p-4 border-2 rounded-xl cursor-pointer transition-colors ${
                  chosen.has(engine.id)
                    ? "border-primary bg-primary/5"
                    : "border-base-content/10 hover:border-primary/40"
                }`}
              >
                <input
                  type="checkbox"
                  className="mt-0.5 rounded-md checkbox checkbox-primary"
                  checked={chosen.has(engine.id)}
                  onChange={() => toggle(engine.id)}
                />
                <span className="flex-1">
                  <span className="flex items-center gap-2 font-semibold">
                    {name}
                    {engine.recommended && (
                      <span className="badge badge-sm badge-primary">
                        {t.engines.recommended}
                      </span>
                    )}
                    <span className="ml-auto text-xs font-normal text-base-content/60">
                      {formatSize(engine.download_size, t)}
                    </span>
                  </span>
                  <span className="block mt-1 text-sm text-base-content/70">{hint}</span>
                </span>
              </label>
            );
          })}
        </div>

        <button
          onClick={start}
          disabled={chosen.size === 0 || starting}
          className="w-full mt-6 btn btn-primary"
        >
          {starting ? (
            <span className="loading loading-spinner loading-sm" />
          ) : (
            <Download className="w-4 h-4" />
          )}
          {chosen.size === 0
            ? t.engines.chooseOne
            : t.engines.download(formatSize(size, t))}
        </button>
        <button onClick={onClose} className="w-full mt-2 btn btn-ghost btn-sm">
          {t.engines.later}
        </button>
      </div>
    </div>
  );
};
