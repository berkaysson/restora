import { useOcrEngineStatus } from "../../hooks/useOcrEngineStatus";

/** Explains why no page is processed yet while the OCR models are loading. */
export const WaitingForOcr = () => {
  const status = useOcrEngineStatus();

  if (status?.state !== "starting") return null;
  return (
    <p className="text-xs text-left text-info">
      OCR modelleri hazırlanıyor. Belgeniz sırada, hazır olunca kendiliğinden
      başlayacak.
    </p>
  );
};
