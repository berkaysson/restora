import { BaseService } from "./base.service";
import { ENDPOINTS } from "../api/endpoints";

/**
 * Service for installing and removing OCR engines.
 * The list itself and the progress come with the engine status stream.
 */
export class EnginesService extends BaseService {
  /** Starts downloading; also tries a failed engine again. */
  public static async install(engines: string[]): Promise<void> {
    await this.post(ENDPOINTS.ENGINES.INSTALL, { engines });
  }

  /** Resolves once the engine is deleted (up to several GB, so no timeout). */
  public static async remove(engine: string): Promise<void> {
    await this.delete(ENDPOINTS.ENGINES.BY_ID(engine), { timeout: 0 });
  }
}
