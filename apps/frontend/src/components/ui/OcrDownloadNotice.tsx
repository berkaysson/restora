import { useOcrEngineStatus } from "../../hooks/useOcrEngineStatus";
import { describeOcrDownload } from "../../utils/ocrDownload";

/** Progress of the one-time download of the OCR engine and its models. */
export const OcrDownloadNotice = () => {
  const status = useOcrEngineStatus();

  if (status?.state !== "downloading") return null;
  return (
    <div
      role="status"
      className="flex items-center gap-4 px-4 py-2 text-sm border-b border-base-300 bg-info/10"
    >
      <span className="font-medium whitespace-nowrap">
        {describeOcrDownload(status)}
      </span>
      <progress
        className="flex-1 progress progress-info"
        value={status.progress ?? 0}
        max={100}
      />
      <span className="text-xs text-base-content/60">
        Yalnızca ilk açılışta. Uygulamayı kapatırsanız kaldığı yerden devam eder.
      </span>
    </div>
  );
};
