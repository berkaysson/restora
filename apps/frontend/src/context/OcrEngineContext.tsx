import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import type { OcrEngineStatusDTO } from "../api/types";
import { RealtimeService } from "../services/realtime.service";

const RECONNECT_DELAY_MS = 3000;

const OcrEngineContext = createContext<OcrEngineStatusDTO | null>(null);

/** Live state of OCR and its engines; null while the backend is unreachable. */
// eslint-disable-next-line react-refresh/only-export-components
export const useOcrEngineStatus = () => useContext(OcrEngineContext);

/** Listens to the backend; reconnects by itself when that restarts. */
export const OcrEngineProvider = ({ children }: { children: ReactNode }) => {
  const [status, setStatus] = useState<OcrEngineStatusDTO | null>(null);

  useEffect(() => {
    let socket: WebSocket;
    let retry: ReturnType<typeof setTimeout>;
    let disposed = false;

    const connect = () => {
      socket = RealtimeService.openEngineStatusStream();
      socket.onmessage = (event) => {
        if (!disposed) setStatus(JSON.parse(event.data));
      };
      socket.onclose = () => {
        if (disposed) return;
        setStatus(null);
        retry = setTimeout(connect, RECONNECT_DELAY_MS);
      };
    };
    connect();

    return () => {
      disposed = true;
      clearTimeout(retry);
      socket.close();
    };
  }, []);

  return (
    <OcrEngineContext.Provider value={status}>
      {children}
    </OcrEngineContext.Provider>
  );
};
