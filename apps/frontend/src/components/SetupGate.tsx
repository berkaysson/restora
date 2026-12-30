import { useState, type ReactNode } from "react";
import { isDesktop } from "../api/client";
import type { OcrEngineStatusDTO } from "../api/types";
import { useOcrEngineStatus } from "../hooks/useOcrEngineStatus";
import { SetupScreen } from "./SetupScreen";
import { StartupScreen } from "./StartupScreen";

/** Shows the app once OCR has been set up; before that, the setup. */
export const SetupGate = ({ children }: { children: ReactNode }) => {
  const status = useOcrEngineStatus();
  // A lost connection (null) must not switch screens.
  const [known, setKnown] = useState<OcrEngineStatusDTO | null>(null);
  if (status && status !== known) setKnown(status);

  if (known?.setup) return <SetupScreen status={known} setup={known.setup} />;
  if (!known && isDesktop()) return <StartupScreen />;
  return children;
};
