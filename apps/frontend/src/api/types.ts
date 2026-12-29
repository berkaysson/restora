// Document Status Types
export type DocumentStatus = "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";

export interface OCRResultDTO {
  text: string;
  confidence: number;
  processing_time: number;
}

export interface LayoutBlock {
  [key: string]: unknown;
}

export interface LayoutLine {
  [key: string]: unknown;
}

export interface LayoutDataDTO {
  width: number;
  height: number;
  blocks: LayoutBlock[];
  lines: LayoutLine[];
}

export interface PageDTO {
  document_id: string;
  page_number: number;
  status: DocumentStatus | string;
  image_path?: string;
  ocr_result?: OCRResultDTO;
  layout_data?: LayoutDataDTO;
  error_message?: string;
}

export interface DocumentDTO {
  id: string;
  filename: string;
  total_pages: number;
  file_path: string;
  status: DocumentStatus | string;
  processed_pages: number;
  pages: PageDTO[];
  created_at: string;
  updated_at: string;
}

/** Edits of one page; lines are indexes into the page's original OCR lines */
export interface PageEditsDTO {
  /** Line index → corrected text */
  lines: Record<number, string>;
  /** In the order they were deleted */
  deleted_lines: number[];
  hidden_labels: string[];
}

/** Everything the user changed in a document, apart from the OCR result */
export interface DocumentEditsDTO {
  /** Labels hidden on all pages */
  hidden_labels: string[];
  /** Page number → edits; pages without edits are left out */
  pages: Record<number, PageEditsDTO>;
}

/** What is known about a file before it is uploaded */
export interface DocumentInfoDTO {
  page_count: number;
}

/** State of the OCR engine; device fields are null unless it is ready */
export interface OcrEngineStatusDTO {
  state: "downloading" | "starting" | "ready" | "stopped";
  /** While downloading: the OCR program or its models, and whole percent done */
  download: "engine" | "models" | null;
  progress: number | null;
  accelerator: "cpu" | "gpu" | null;
  device_name: string | null;
}
