import type { AxiosRequestConfig, AxiosResponse } from "axios";
import { BaseService } from "./base.service";
import { ENDPOINTS } from "../api/endpoints";
import type { DocumentDTO, DocumentInfoDTO } from "../api/types";

/**
 * Service for handling OCR and document mutation operations
 * Maps to /ocr backend endpoints
 */
export class OcrActionService extends BaseService {
  /**
   * Read how many pages a file has; the backend stores nothing
   * @param file The file the user picked
   */
  public static async inspectDocument(
    file: File,
    config?: AxiosRequestConfig,
  ): Promise<AxiosResponse<DocumentInfoDTO>> {
    const data = new FormData();
    data.append("file", file);
    return this.post<DocumentInfoDTO>(ENDPOINTS.OCR.INSPECT, data, {
      timeout: 0, // as for uploadDocument
      ...config,
      headers: {
        "Content-Type": "multipart/form-data",
        ...config?.headers,
      },
    });
  }

  /**
   * Agree to download the OCR engine and its models (or try again).
   * The engine status stream reports the progress.
   */
  public static async approveSetup(): Promise<AxiosResponse<unknown>> {
    return this.post<unknown>(ENDPOINTS.OCR.SETUP);
  }

  /**
   * Upload and process a document
   * @param data FormData containing the file and, optionally, the pages to process
   */
  public static async uploadDocument(
    data: FormData,
    config?: AxiosRequestConfig,
  ): Promise<AxiosResponse<DocumentDTO>> {
    return this.post<DocumentDTO>(ENDPOINTS.OCR.UPLOAD, data, {
      // Büyük PDF'lerin yüklemesi istemcinin genel 60 sn zaman aşımını aşabilir
      timeout: 0,
      ...config,
      headers: {
        "Content-Type": "multipart/form-data",
        ...config?.headers,
      },
    });
  }

  /**
   * List all uploaded documents
   */
  public static async listUploads(
    config?: AxiosRequestConfig,
  ): Promise<AxiosResponse<DocumentDTO[]>> {
    return this.get<DocumentDTO[]>(ENDPOINTS.OCR.LIST_UPLOADS, config);
  }

  /**
   * Delete an uploaded document and its files
   * @param jobId The job identifier
   */
  public static async deleteUpload(
    jobId: string,
    config?: AxiosRequestConfig,
  ): Promise<AxiosResponse<{ status: string; message: string }>> {
    return this.delete<{ status: string; message: string }>(
      ENDPOINTS.OCR.DELETE_UPLOAD(jobId),
      config,
    );
  }

  /**
   * Reprocess an existing document
   * @param jobId The job identifier
   */
  public static async reprocessDocument(
    jobId: string,
    config?: AxiosRequestConfig,
  ): Promise<AxiosResponse<DocumentDTO>> {
    return this.post<DocumentDTO>(
      ENDPOINTS.OCR.PROCESS_EXISTING(jobId),
      undefined,
      config,
    );
  }

  /**
   * Cancel a document that is being processed (the backend also deletes it)
   * @param jobId The job identifier
   */
  public static async cancelDocument(
    jobId: string,
    config?: AxiosRequestConfig,
  ): Promise<AxiosResponse<unknown>> {
    return this.post<unknown>(ENDPOINTS.OCR.CANCEL(jobId), undefined, config);
  }
}
