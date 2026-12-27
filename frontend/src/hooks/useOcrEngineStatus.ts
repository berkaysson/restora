import { useEffect, useState } from "react";
import type { OcrEngineStatusDTO } from "../api/types";
import { RealtimeService } from "../services/realtime.service";

const RECONNECT_DELAY_MS = 3000;

/**
 * Live OCR engine status; null while the backend is unreachable.
 * Reconnects by itself, so it recovers when the backend restarts.
 */
export const useOcrEngineStatus = (): OcrEngineStatusDTO | null => {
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

  return status;
};
