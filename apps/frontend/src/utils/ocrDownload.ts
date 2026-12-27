import type { OcrEngineStatusDTO } from "../api/types";
import type { Messages } from "../i18n";

/** What is happening while the OCR engine is in the "downloading" state. */
export const describeOcrDownload = (
  { download, progress }: OcrEngineStatusDTO,
  t: Messages,
): string => {
  if (download === "models") return t.ocr.downloadingModels(progress);
  // The archive is checked and unpacked after the last byte.
  if (progress === 100) return t.ocr.installingEngine;
  return t.ocr.downloadingEngine(progress);
};
