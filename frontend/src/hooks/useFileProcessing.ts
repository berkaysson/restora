/* eslint-disable @typescript-eslint/no-explicit-any */
/**
 * @fileoverview File processing hook for document upload and OCR.
 *
 * Provides functions for uploading new documents and reprocessing
 * existing ones through the OCR backend.
 *
 * @module hooks/useFileProcessing
 */

import { useCallback, useEffect, useState, useRef } from "react";
import { useLayout } from "../context/LayoutContext";
import { useAnalysis } from "../context/AnalysisContext";
import { useLogs } from "../context/LogContext";
import { fixTurkishHyphens } from "../utils/textUtils";
import type { PageData } from "../types";
import { DocumentsQueryService } from "../services/documents-query.service";
import { OcrActionService } from "../services/ocr-action.service";
import { RealtimeService } from "../services/realtime.service";

/**
 * Hook for handling file uploads and OCR processing.
 *
 * Manages the complete file processing lifecycle including:
 * - File upload with progress tracking
 * - Backend communication via the services layer
 * - Response parsing and state updates
 * - Error handling and user feedback
 *
 * @returns Object containing file handling functions
 *
 * @example
 * ```tsx
 * const { handleUpload, handleOpenFile } = useFileProcessing();
 *
 * // For file input element
 * <input type="file" onChange={handleUpload} accept=".pdf,.jpg,.png" />
 *
 * // For reopening existing job
 * <button onClick={() => handleOpenFile(job.id)}>Open</button>
 * ```
 */
export function useFileProcessing() {
  const {
    setLoading,
    setIsOverlayOpen,
    setLoadingMessage,
    setProgress,
    setIsFileListOpen,
    setProcessedPages,
    setTotalPages,
    currentPage,
    setCurrentPage,
  } = useLayout();

  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const socketRef = useRef<WebSocket | null>(null);

  const { setData, setHiddenLabels, setAllPages, allPages, setSelectedIndex, clearAnalysis } =
    useAnalysis();
  const { addLog, clearLogs } = useLogs();

  const fetchAllPages = useCallback(
    async (jobId: string) => {
      try {
        setLoadingMessage("Tüm sayfalar indiriliyor...");
        const res = await DocumentsQueryService.listPages(jobId);
        const pages = res.data;

        // Parse layout and fix text for all pages
        const processedPages: PageData[] = pages.map((page: any) => {
          const text = page.ocr_result?.text || "";
          const layoutRaw = page.layout_data || { lines: [], blocks: [] };

          const parsedLayout = {
            width: layoutRaw.width || 0,
            height: layoutRaw.height || 0,
            text_lines: layoutRaw.lines || [],
            layout_blocks: layoutRaw.blocks || [],
          };

          const fixedText = fixTurkishHyphens(text);

          return {
            status: "success",
            job_id: jobId,
            text: fixedText,
            layout: parsedLayout,
            clean_image: page.image_path ? page.image_path.replace(/\\/g, '/') : "",
            page_number: page.page_number,
          };
        });

        setAllPages(processedPages);
        setTotalPages(processedPages.length);
        setCurrentPage(1);

        // Set initial page data to page 1
        if (processedPages.length > 0) {
          const firstPage = processedPages.find(
            (p: PageData) => p.page_number === 1,
          );
          if (firstPage) {
            setHiddenLabels([]);
            setSelectedIndex(null);
            setData({
              status: "success",
              job_id: jobId,
              clean_image: firstPage.clean_image,
              text: firstPage.text,
              layout: firstPage.layout,
              typos: [],
              page_number: firstPage.page_number,
            });
          }
        }

        setLoading(false);
        setIsOverlayOpen(false);
        addLog(`Frontend: Loaded all pages for job ${jobId}`, "frontend");
      } catch (e) {
        console.error("Error fetching all pages", e);
        addLog(`Frontend: Error fetching all pages: ${e}`, "frontend");
        setLoading(false);
        setIsOverlayOpen(false);
        alert("Error loading document pages.");
      }
    },
    [
      addLog,
      setData,
      setHiddenLabels,
      setLoading,
      setIsOverlayOpen,
      setAllPages,
      setLoadingMessage,
      setTotalPages,
      setCurrentPage,
      setSelectedIndex,
    ],
  );

  // Update displayed data when currentPage changes
  useEffect(() => {
    if (currentPage > 0 && allPages.length > 0) {
      const pageData = allPages.find((p) => p.page_number === currentPage);
      if (pageData) {
        setSelectedIndex(null);
        setData({
          status: "success",
          job_id: pageData.job_id || "",
          clean_image: pageData.clean_image,
          text: pageData.text,
          layout: pageData.layout,
          typos: [],
          page_number: pageData.page_number,
        });
      }
    }
  }, [currentPage, allPages, setData, setHiddenLabels, setSelectedIndex]);

  // Check queue status periodically or rely on WS?
  // WS is better. We will connect specifically for the job.

  /**
   * Bir işin ilerleme akışını dinler; iş bitince tüm sayfaları yükler.
   *
   * İş, tüm sayfalar bittiğinde (başarılı ya da hatalı) biter. Hatalı sayfa
   * varsa sağlam sayfalar yine gösterilir ve kullanıcıya bildirilir; belge
   * listeden yeniden açılınca yalnızca eksik/hatalı sayfalar tekrar işlenir.
   *
   * Bağlantı açıldıktan sonra belgenin durumu bir kez sorgulanır: sayfalar
   * bağlantı kurulmadan bitmişse ilerleme mesajı hiç gelmez ve ekran
   * "0 / N"de takılırdı. Sunucu istemciyi bağlantıyı kabul ettiği anda abone
   * yaptığı için, bu sorgudan sonra biten her sayfa akıştan gelir.
   *
   * @param baseProgress İlerleme çubuğunun başladığı yüzde (yüklemede 30)
   */
  const watchProgress = useCallback(
    (jobId: string, baseProgress: number) => {
      const socket = RealtimeService.openProgressStream(jobId);
      socketRef.current = socket;
      let finished = false;

      const updateProgress = (processed: number, failed: number, total: number) => {
        setProcessedPages(processed);
        setTotalPages(total);
        const done = processed + failed;
        const work = total > 0 ? Math.round((done / total) * (100 - baseProgress)) : 0;
        setProgress(baseProgress + work);
      };

      const isDone = (status: string, processed: number, failed: number, total: number) =>
        status === "completed" || status === "failed" || processed + failed >= total;

      const finish = (failed: number) => {
        if (finished) return;
        finished = true;
        setProgress(100);
        addLog(
          failed > 0
            ? `Frontend: Job ${jobId} finished with ${failed} failed page(s)`
            : `Frontend: Job ${jobId} completed`,
          "system",
        );
        socket.close();
        if (socketRef.current === socket) socketRef.current = null;
        setActiveJobId(null);
        setTimeout(async () => {
          await fetchAllPages(jobId);
          if (failed > 0) {
            alert(
              `${failed} sayfa işlenemedi. Belgeyi "Dosyalar" listesinden yeniden açarak bu sayfaları tekrar deneyebilirsiniz.`,
            );
          }
        }, 500);
      };

      socket.onopen = async () => {
        addLog(`Frontend: Connected to progress stream for ${jobId}`, "system");
        try {
          const { data: doc } = await DocumentsQueryService.getDocument(jobId);
          if (finished) return;
          const failed = (doc.pages ?? []).filter((p) => p.status === "failed").length;
          updateProgress(doc.processed_pages, failed, doc.total_pages);
          if (isDone(doc.status, doc.processed_pages, failed, doc.total_pages)) {
            addLog(`Frontend: Job ${jobId} finished before the stream connected`, "system");
            finish(failed);
          }
        } catch (e) {
          // Akış yine çalışır; yalnızca kaçmış olabilecek bitiş görülemez
          addLog(`Frontend: Could not check status of job ${jobId}: ${e}`, "frontend");
        }
      };

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.event !== "page_completed" && data.event !== "page_failed") return;

          const failed: number = data.failed_pages ?? 0;
          updateProgress(data.processed_pages, failed, data.total_pages);

          if (data.event === "page_completed") {
            addLog(
              `Frontend: Page ${data.page_number}/${data.total_pages} processed`,
              "system",
            );
          } else {
            addLog(
              `Frontend: Page ${data.page_number} failed: ${data.error}`,
              "system",
            );
          }

          if (isDone(data.status, data.processed_pages, failed, data.total_pages)) {
            finish(failed);
          }
        } catch (e) {
          console.error("WS Parse Error", e);
        }
      };

      socket.onerror = (error) => {
        console.error("WS Error", error);
        addLog(`Frontend: WebSocket error`, "system");
        if (socketRef.current === socket) socketRef.current = null;
        setActiveJobId(null);
      };
    },
    [addLog, fetchAllPages, setProcessedPages, setTotalPages, setProgress, setActiveJobId],
  );

  const handleUpload = useCallback(
    async (e: React.ChangeEvent<HTMLInputElement>) => {
      if (!e.target.files?.[0]) return;
      setLoading(true);
      setIsOverlayOpen(true);
      setProgress(0);
      setLoadingMessage("Dosya yükleniyor...");

      const file = e.target.files[0];
      e.target.value = ""; // Reset input value to allow selecting same file again
      addLog(`Frontend: Started processing file ${file.name}`, "frontend");

      const formData = new FormData();
      formData.append("file", file);

      // Reset state for new upload
      clearLogs();
      setProcessedPages(0);
      setTotalPages(0);
      setProgress(0);
      setCurrentPage(1);
      setSelectedIndex(null);

      try {
        addLog(`Frontend: Sending upload request...`, "frontend");
        
        const res = await OcrActionService.uploadDocument(formData, {
          onUploadProgress: (progressEvent) => {
            const total = progressEvent.total || 1;
            const percentCompleted = Math.round(
              (progressEvent.loaded * 30) / total
            );
            // Limit to 30% for raw upload phase
            setProgress(percentCompleted);
          },
        });

        const doc = res.data;
        const jobId = doc.id;
        
        setTotalPages(doc.total_pages);
        setProcessedPages(doc.processed_pages);
        
        addLog(
          `Frontend: Upload complete. Job ID: ${jobId}. Connecting to WS...`,
          "frontend"
        );

        if (doc.status === "completed") {
          addLog(`Frontend: Job ${jobId} already completed.`, "system");
          setProgress(100);
          await fetchAllPages(jobId);
        } else {
          setActiveJobId(jobId);
          setLoadingMessage("AI Analizi yapılıyor...");
          
          watchProgress(jobId, 30);
        }
      } catch (err) {
        console.error(err);
        addLog(`Frontend: Error during upload - ${err}`, "frontend");
        alert(
          `Hata oluştu! ${err instanceof Error ? err.message : "Backend hatası"}`
        );
        setLoading(false);
        setActiveJobId(null);
      }
    },
    [
      setLoading,
      setIsOverlayOpen,
      setProgress,
      setLoadingMessage,
      addLog,
      setProcessedPages,
      setTotalPages,
      clearLogs,
      fetchAllPages,
      watchProgress,
      setCurrentPage,
      setSelectedIndex,
      setActiveJobId,
    ]
  );

  const handleOpenFile = useCallback(
    async (jobId: string) => {
      setLoading(true);
      setIsOverlayOpen(true);
      setIsFileListOpen(false);

      // Reset state for new job open
      clearLogs();
      setProcessedPages(0);
      setTotalPages(0);
      setProgress(0);
      setCurrentPage(1);
      setSelectedIndex(null);

      setLoadingMessage("Dosya açılıyor...");
      addLog(`Frontend: Opening existing job ${jobId}`, "frontend");

      try {
        // 1. Get current document status
        const statusRes = await DocumentsQueryService.getDocument(jobId);
        const doc = statusRes.data;

        setProcessedPages(doc.processed_pages);
        setTotalPages(doc.total_pages);
        
        if (doc.status === "completed") {
          // If already completed, load all pages
          await fetchAllPages(jobId);
          setProgress(100);
        } else {
          setActiveJobId(jobId);
          // If not completed, trigger reprocessing and listen via WebSocket progress
          const reprocessRes = await OcrActionService.reprocessDocument(jobId);
          
          if (reprocessRes.data.status === "completed") {
            await fetchAllPages(jobId);
            setProgress(100);
            setActiveJobId(null);
          } else {
            // Document is processing, open WS progress stream
            setLoadingMessage("AI Analizi yapılıyor...");
            watchProgress(jobId, 0);
          }
        }
      } catch (err) {
        console.error(err);
        addLog(`Frontend: Error opening job - ${err}`, "frontend");
        alert(`Hata: ${err instanceof Error ? err.message : "Bilinmeyen hata"}`);
        setLoading(false);
        setActiveJobId(null);
      }
    },
    [
      setLoading,
      setIsOverlayOpen,
      setIsFileListOpen,
      setProgress,
      setLoadingMessage,
      addLog,
      clearLogs,
      setProcessedPages,
      setTotalPages,
      fetchAllPages,
      watchProgress,
      setCurrentPage,
      setSelectedIndex,
      setActiveJobId,
    ]
  );

  const cancelProcessing = useCallback(async () => {
    if (!activeJobId) return;
    try {
      setLoadingMessage("İşlem iptal ediliyor...");
      addLog(`Frontend: Cancelling job ${activeJobId}...`, "frontend");
      
      await OcrActionService.cancelDocument(activeJobId);
      
      if (socketRef.current) {
        socketRef.current.close();
        socketRef.current = null;
      }
      
      addLog(`Frontend: Job ${activeJobId} successfully cancelled.`, "frontend");
      clearAnalysis();
      setActiveJobId(null);
      setLoading(false);
      setProgress(0);
      setIsOverlayOpen(false);
    } catch (err) {
      console.error("Cancel failed", err);
      addLog(`Frontend: Cancel failed - ${err}`, "frontend");
      alert("İptal işlemi başarısız oldu.");
      clearAnalysis();
      setActiveJobId(null);
      setLoading(false);
      setIsOverlayOpen(false);
    }
  }, [activeJobId, addLog, setLoading, setProgress, setIsOverlayOpen, setLoadingMessage, clearAnalysis]);

  return { handleUpload, handleOpenFile, fetchAllPages, cancelProcessing, activeJobId };
}
