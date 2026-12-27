import { useOcrEngineStatus } from "../../hooks/useOcrEngineStatus";
import { describeOcrDownload } from "../../utils/ocrDownload";
import { useMessages } from "../../i18n";

/** Explains why no page is processed yet while OCR is downloaded or loading. */
export const WaitingForOcr = () => {
  const t = useMessages();
  const status = useOcrEngineStatus();

  if (status?.state !== "starting" && status?.state !== "downloading") return null;
  return (
    <p className="text-xs text-left text-info">
      {status.state === "downloading"
        ? describeOcrDownload(status, t)
        : t.ocr.preparingModels}
      . {t.ocr.waiting}
    </p>
  );
};
