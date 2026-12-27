import type { OcrEngineStatusDTO } from "../api/types";

/** What is happening while the OCR engine is in the "downloading" state. */
export const describeOcrDownload = ({
  download,
  progress,
}: OcrEngineStatusDTO): string => {
  if (download === "models") return `OCR modelleri indiriliyor (%${progress})`;
  // The archive is checked and unpacked after the last byte.
  if (progress === 100) return "OCR motoru kuruluyor";
  return `OCR motoru indiriliyor (%${progress})`;
};
