import type { OcrEngineOptionDTO } from "../api/types";
import { currentMessages, type Messages } from "../i18n";
import { EnginesService } from "../services/engines.service";

/** Can a document be given to it? While it downloads, the document waits. */
export const isUsable = ({ state }: OcrEngineOptionDTO): boolean =>
  state === "installed" || state === "installing";

/** Name and description of an engine in plain words. */
export const describeEngine = (engine: OcrEngineOptionDTO, t: Messages) => {
  if (engine.id === "fast") return { name: t.engines.fast, hint: t.engines.fastHint };
  return {
    name: t.engines.accurate,
    // Needs a graphics card it knows.
    hint: engine.recommended ? t.engines.accurateHint : t.engines.accurateSlowHint,
  };
};

/** e.g. "3.9 GB" or "221 MB" */
export const formatSize = (bytes: number, t: Messages): string => {
  const [value, unit, digits] =
    bytes >= 1e9 ? [bytes / 1e9, "GB", 1] : [bytes / 1e6, "MB", 0];
  const number = value.toLocaleString(t.locale, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return `${number} ${unit}`;
};

/** Starts the download; returns whether the backend accepted it. */
export const installEngines = async (engines: string[]): Promise<boolean> => {
  try {
    await EnginesService.install(engines);
    return true;
  } catch {
    alert(currentMessages().engines.installFailed);
    return false;
  }
};
