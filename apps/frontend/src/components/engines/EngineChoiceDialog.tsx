import { useState } from "react";
import { FileText, Play } from "lucide-react";
import type { OcrEngineOptionDTO } from "../../api/types";
import { useMessages } from "../../i18n";
import { describeEngine } from "../../utils/ocrEngines";

interface EngineChoiceDialogProps {
  filename: string;
  engines: OcrEngineOptionDTO[];
  /** The last choice. */
  selected: string | null;
  onStart: (engine: string) => void;
  onCancel: () => void;
}

/** Asks with which engine to read the document that was just picked. */
export const EngineChoiceDialog = ({
  filename,
  engines,
  selected,
  onStart,
  onCancel,
}: EngineChoiceDialogProps) => {
  const t = useMessages();
  const [choice, setChoice] = useState(
    () => (engines.find((e) => e.id === selected) ?? engines[0]).id,
  );

  return (
    <div className="modal modal-open" role="dialog" aria-labelledby="engine-choice-title">
      <div className="w-11/12 max-w-md modal-box">
        <h3 id="engine-choice-title" className="text-lg font-bold">
          {t.engines.choiceTitle}
        </h3>
        <p className="flex items-center gap-2 mt-1 mb-5 text-sm text-base-content/60">
          <FileText className="w-4 h-4 shrink-0" />
          <span className="truncate" title={filename}>
            {filename}
          </span>
        </p>

        <div className="space-y-3">
          {engines.map((engine) => {
            const { name, hint } = describeEngine(engine, t);
            return (
              <label
                key={engine.id}
                className={`flex items-start gap-4 p-4 border-2 rounded-xl cursor-pointer transition-colors ${
                  choice === engine.id
                    ? "border-primary bg-primary/5"
                    : "border-base-content/10 hover:border-primary/40"
                }`}
              >
                <input
                  type="radio"
                  name="engine"
                  className="mt-0.5 radio radio-primary"
                  checked={choice === engine.id}
                  onChange={() => setChoice(engine.id)}
                />
                <span className="flex-1">
                  <span className="font-semibold">{name}</span>
                  <span className="block mt-1 text-sm text-base-content/70">{hint}</span>
                  {engine.state === "installing" && (
                    <span className="block mt-1 text-sm text-info">
                      {t.engines.startsAfterDownload}
                    </span>
                  )}
                </span>
              </label>
            );
          })}
        </div>

        <div className="modal-action">
          <button onClick={onCancel} className="btn btn-ghost">
            {t.cancel}
          </button>
          <button onClick={() => onStart(choice)} className="btn btn-primary" autoFocus>
            <Play className="w-4 h-4" />
            {t.engines.start}
          </button>
        </div>
      </div>
    </div>
  );
};
