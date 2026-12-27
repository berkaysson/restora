import { Cpu, Download, Gpu, Unplug } from "lucide-react";
import { useOcrEngineStatus } from "../../hooks/useOcrEngineStatus";
import { describeOcrDownload } from "../../utils/ocrDownload";
import { useMessages } from "../../i18n";

/** Shows whether OCR runs on the CPU or a GPU, as reported by the OCR engine. */
export const EngineBadge = () => {
  const t = useMessages();
  const status = useOcrEngineStatus();

  if (!status) {
    return (
      <span className="badge badge-sm badge-ghost" title={t.ocr.disconnectedTitle}>
        <Unplug className="w-3 h-3" />
        {t.ocr.disconnected}
      </span>
    );
  }
  if (status.state === "downloading") {
    return (
      <span className="badge badge-sm badge-info" title={describeOcrDownload(status, t)}>
        <Download className="w-3 h-3" />
        {t.ocr.downloading(status.progress)}
      </span>
    );
  }
  if (status.state === "starting") {
    return (
      <span className="badge badge-sm badge-info" title={t.ocr.startingTitle}>
        <span className="loading loading-spinner w-3 h-3" />
        {t.ocr.starting}
      </span>
    );
  }
  if (status.state === "stopped") {
    return (
      <span
        className="badge badge-sm badge-error"
        title={t.ocr.stoppedTitle}
      >
        {t.ocr.stopped}
      </span>
    );
  }
  if (status.accelerator === "gpu") {
    return (
      <span className="badge badge-sm badge-success" title={t.ocr.gpuTitle}>
        <Gpu className="w-3 h-3" />
        GPU{status.device_name && ` · ${status.device_name}`}
      </span>
    );
  }
  if (status.accelerator === "cpu") {
    return (
      <span className="badge badge-sm badge-warning" title={t.ocr.cpuTitle}>
        <Cpu className="w-3 h-3" />
        CPU
      </span>
    );
  }
  return <span className="badge badge-sm badge-ghost">{t.ocr.unknownDevice}</span>;
};
