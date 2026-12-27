import { toWebSocketUrl } from "../api/client";
import { ENDPOINTS } from "../api/endpoints";

/**
 * Service for the backend's WebSocket streams.
 * Callers attach their own handlers (onopen, onmessage, ...) to the returned socket.
 */
export class RealtimeService {
  /** Live backend log stream */
  public static openLogStream(): WebSocket {
    return new WebSocket(toWebSocketUrl(ENDPOINTS.WS.LOGS));
  }

  /** OCR engine status (CPU/GPU): sent on connect and on every change */
  public static openEngineStatusStream(): WebSocket {
    return new WebSocket(toWebSocketUrl(ENDPOINTS.WS.ENGINE));
  }

  /**
   * Page progress events of one job (page_started, page_completed, page_failed)
   * @param jobId The job identifier
   */
  public static openProgressStream(jobId: string): WebSocket {
    return new WebSocket(toWebSocketUrl(ENDPOINTS.WS.PROGRESS(jobId)));
  }
}
