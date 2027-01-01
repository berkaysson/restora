/**
 * API Endpoints configuration
 * Centralizes all endpoint paths to avoid hardcoding strings in services
 */
export const ENDPOINTS = {
  // Backend v2 endpoints
  DOCUMENTS: {
    BASE: "/api/v2/documents",
    GET_BY_ID: (jobId: string) => `/api/v2/documents/${jobId}`,
    GET_PAGES: (jobId: string) => `/api/v2/documents/${jobId}/pages`,
    GET_PAGE: (jobId: string, pageNumber: number) =>
      `/api/v2/documents/${jobId}/pages/${pageNumber}`,
    EDITS: (jobId: string) => `/api/v2/documents/${jobId}/edits`,
  },

  OCR: {
    INSPECT: "/api/v2/ocr/inspect",
    UPLOAD: "/api/v2/ocr/upload",
    LIST_UPLOADS: "/api/v2/ocr/list-uploads",
    DELETE_UPLOAD: (jobId: string) => `/api/v2/ocr/delete-upload/${jobId}`,
    PROCESS_EXISTING: (jobId: string) => `/api/v2/ocr/process-existing/${jobId}`,
    CANCEL: (jobId: string) => `/api/v2/ocr/cancel/${jobId}`,
  },

  ENGINES: {
    INSTALL: "/api/v2/engines/install",
    BY_ID: (engine: string) => `/api/v2/engines/${engine}`,
  },

  // WebSocket Endpoints
  WS: {
    LOGS: "/api/v2/ws/logs",
    ENGINE: "/api/v2/ws/engine",
    PROGRESS: (jobId: string) => `/api/v2/ws/progress/${jobId}`,
  },
};
