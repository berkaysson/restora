import { isAxiosError } from "axios";
import { BaseService } from "./base.service";
import { ENDPOINTS } from "../api/endpoints";
import type { DocumentEditsDTO } from "../api/types";

export type SaveStatus = "saved" | "saving" | "failed";

const RETRY_DELAY = 3000;

/**
 * Loads and saves the user's edits of a document.
 *
 * Saves run one at a time, so an older state can never overwrite a newer one.
 * While one runs, only the latest state of each document waits. A failed save
 * is retried until it succeeds.
 */
export class EditsService extends BaseService {
  /** Document id → latest state the backend does not have yet */
  private static unsaved = new Map<string, DocumentEditsDTO>();
  private static running = false;
  private static status: SaveStatus = "saved";
  private static listeners = new Set<() => void>();

  public static async load(jobId: string): Promise<DocumentEditsDTO> {
    const unsaved = this.unsaved.get(jobId);
    if (unsaved) return unsaved;
    return (await this.get<DocumentEditsDTO>(ENDPOINTS.DOCUMENTS.EDITS(jobId))).data;
  }

  public static save(jobId: string, edits: DocumentEditsDTO): void {
    this.unsaved.set(jobId, edits);
    void this.run();
  }

  public static getStatus = (): SaveStatus => this.status;

  /** For useSyncExternalStore */
  public static subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  private static setStatus(status: SaveStatus) {
    if (this.status === status) return;
    this.status = status;
    this.listeners.forEach((listener) => listener());
  }

  private static async run() {
    if (this.running) return;
    this.running = true;
    while (this.unsaved.size > 0) {
      const [jobId, edits] = this.unsaved.entries().next().value!;
      // While retrying, keep telling the user that the last save failed
      if (this.status !== "failed") this.setStatus("saving");
      try {
        await this.put(ENDPOINTS.DOCUMENTS.EDITS(jobId), edits);
      } catch (error) {
        const documentIsGone = isAxiosError(error) && error.response?.status === 404;
        if (!documentIsGone) {
          this.setStatus("failed");
          await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY));
          continue;
        }
      }
      // Unless it changed again meanwhile
      if (this.unsaved.get(jobId) === edits) this.unsaved.delete(jobId);
    }
    this.running = false;
    this.setStatus("saved");
  }
}

// The browser asks before closing the page while something is not saved
window.addEventListener("beforeunload", (event) => {
  if (EditsService.getStatus() !== "saved") event.preventDefault();
});
