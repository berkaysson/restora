import type { OcrEngineOptionDTO } from "../../api/types";
import { useMessages } from "../../i18n";
import { describeEngine } from "../../utils/ocrEngines";

interface EngineChoiceSectionProps {
  engines: OcrEngineOptionDTO[];
  value: string | undefined;
  onChange: (engine: string) => void;
}

/** Which engine reads the document. */
export const EngineChoiceSection = ({
  engines,
  value,
  onChange,
}: EngineChoiceSectionProps) => {
  const t = useMessages();

  return (
    <fieldset>
      <legend className="mb-2 font-medium">{t.engines.choiceTitle}</legend>
      <div className="space-y-2">
        {engines.map((engine) => {
          const { name, hint } = describeEngine(engine, t);
          return (
            <label
              key={engine.id}
              className={`flex items-start gap-3 p-3 border-2 rounded-xl cursor-pointer transition-colors ${
                value === engine.id
                  ? "border-primary bg-primary/5"
                  : "border-base-content/10 hover:border-primary/40"
              }`}
            >
              <input
                type="radio"
                name="engine"
                className="mt-0.5 radio radio-sm radio-primary"
                checked={value === engine.id}
                onChange={() => onChange(engine.id)}
              />
              <span className="flex-1 text-sm">
                <span className="font-semibold">{name}</span>
                <span className="block text-base-content/70">{hint}</span>
                {engine.state === "installing" && (
                  <span className="block text-info">{t.engines.startsAfterDownload}</span>
                )}
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
};
