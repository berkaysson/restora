import { Cpu, Download, Gpu, Unplug } from "lucide-react";
import { useOcrEngineStatus } from "../../hooks/useOcrEngineStatus";
import { describeOcrDownload } from "../../utils/ocrDownload";

/** Shows whether OCR runs on the CPU or a GPU, as reported by the OCR engine. */
export const EngineBadge = () => {
  const status = useOcrEngineStatus();

  if (!status) {
    return (
      <span className="badge badge-sm badge-ghost" title="Backend'e bağlanılamıyor">
        <Unplug className="w-3 h-3" />
        Bağlantı yok
      </span>
    );
  }
  if (status.state === "downloading") {
    return (
      <span className="badge badge-sm badge-info" title={describeOcrDownload(status)}>
        <Download className="w-3 h-3" />
        OCR indiriliyor · %{status.progress}
      </span>
    );
  }
  if (status.state === "starting") {
    return (
      <span className="badge badge-sm badge-info" title="OCR modelleri yükleniyor">
        <span className="loading loading-spinner w-3 h-3" />
        OCR başlatılıyor
      </span>
    );
  }
  if (status.state === "stopped") {
    return (
      <span
        className="badge badge-sm badge-error"
        title="OCR motoru çalışmıyor; sonraki sayfada yeniden başlatılır"
      >
        OCR kapalı
      </span>
    );
  }
  if (status.accelerator === "gpu") {
    return (
      <span className="badge badge-sm badge-success" title="OCR ekran kartında çalışıyor">
        <Gpu className="w-3 h-3" />
        GPU{status.device_name && ` · ${status.device_name}`}
      </span>
    );
  }
  if (status.accelerator === "cpu") {
    return (
      <span className="badge badge-sm badge-warning" title="OCR işlemcide çalışıyor (yavaş)">
        <Cpu className="w-3 h-3" />
        CPU
      </span>
    );
  }
  return <span className="badge badge-sm badge-ghost">Cihaz bilinmiyor</span>;
};
