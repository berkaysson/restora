import { useOcrEngineStatus } from "../../hooks/useOcrEngineStatus";
import { describeOcrDownload } from "../../utils/ocrDownload";

/** Explains why no page is processed yet while OCR is downloaded or loading. */
export const WaitingForOcr = () => {
  const status = useOcrEngineStatus();

  if (status?.state !== "starting" && status?.state !== "downloading") return null;
  return (
    <p className="text-xs text-left text-info">
      {status.state === "downloading"
        ? `${describeOcrDownload(status)}.`
        : "OCR modelleri hazırlanıyor."}{" "}
      Belgeniz sırada, hazır olunca kendiliğinden
      başlayacak.
    </p>
  );
};
