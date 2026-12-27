import { useEffect, useState } from "react";
import { X, Trash2, FileText, Calendar } from "lucide-react";

import type { UploadJob } from "../types";
import { OcrActionService } from "../services/ocr-action.service";
import { currentMessages, useMessages } from "../i18n";

interface FileListProps {
  isOpen: boolean;
  onClose: () => void;
  onSelect: (jobId: string) => void;
}

export function FileList({ isOpen, onClose, onSelect }: FileListProps) {
  const t = useMessages();
  const [jobs, setJobs] = useState<UploadJob[]>([]);
  const [loading, setLoading] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [bulkDeleting, setBulkDeleting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      fetchFiles();
      setSelectedIds(new Set()); // Reset selection on open
    }
  }, [isOpen]);

  const fetchFiles = async () => {
    setLoading(true);
    try {
      const res = await OcrActionService.listUploads();
      const mappedJobs: UploadJob[] = res.data.map((doc) => ({
        id: doc.id,
        upload_date: doc.created_at,
        original_file: doc.file_path,
        processed_files: doc.pages?.map((p) => p.image_path).filter((path): path is string => Boolean(path)) || [],
        filename: doc.filename,
        total_pages: doc.total_pages,
        type: doc.total_pages > 1 ? "pdf" : "single_page",
      }));
      setJobs(mappedJobs);
    } catch (error) {
      console.error("Error fetching files:", error);
    } finally {
      setLoading(false);
    }
  };

  const toggleSelect = (jobId: string) => {
    const newSelected = new Set(selectedIds);
    if (newSelected.has(jobId)) {
      newSelected.delete(jobId);
    } else {
      newSelected.add(jobId);
    }
    setSelectedIds(newSelected);
  };

  const toggleSelectAll = () => {
    if (selectedIds.size === jobs.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(jobs.map((j) => j.id)));
    }
  };

  const deleteJobApi = async (jobId: string) => {
    await OcrActionService.deleteUpload(jobId);
  };

  const handleDelete = async (jobId: string) => {
    if (!confirm(t.files.confirmDelete)) return;
    setDeleting(jobId);
    try {
      await deleteJobApi(jobId);
      setJobs((prev) => prev.filter((j) => j.id !== jobId));
      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(jobId);
        return next;
      });
    } catch (error) {
      console.error("Error deleting job:", error);
      alert(currentMessages().files.deleteFailed);
    } finally {
      setDeleting(null);
    }
  };

  const handleBulkDelete = async () => {
    if (selectedIds.size === 0) return;
    if (!confirm(t.files.confirmDeleteSelected(selectedIds.size))) return;

    setBulkDeleting(true);
    const idsToDelete = Array.from(selectedIds);

    try {
      // Loop through and delete sequentially or parallel
      // Sequential might be better for UI feedback if we wanted per-item status,
      // but Promise.all is faster. User said "loop the processes", usually means sequential or just "do it".
      // Let's do parallel for speed, or sequential if we want to update the list one by one.
      // Updating list one by one looks cooler/more responsive.

      for (const id of idsToDelete) {
        try {
          // Visual feedback: set specific deleting state?
          // For now, global bulkDeleting covers the disabled state.
          await deleteJobApi(id);
          setJobs((prev) => prev.filter((j) => j.id !== id));
          setSelectedIds((prev) => {
            const next = new Set(prev);
            next.delete(id);
            return next;
          });
        } catch (error) {
          console.error(`Failed to delete job ${id}`, error);
          // Continue deleting others? Yes.
        }
      }
    } catch (error) {
      console.error("Error in bulk delete:", error);
      alert(currentMessages().files.deleteSelectedFailed);
    } finally {
      setBulkDeleting(false);
    }
  };

  const getFileName = (job: UploadJob) => {
    return (
      job.filename || job.original_file.split("/").pop() || job.original_file
    );
  };

  if (!isOpen) return null;

  return (
    <dialog className={`modal ${isOpen ? "modal-open" : ""}`}>
      <div className="w-11/12 max-w-5xl border modal-box bg-base-200 border-base-content/10">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <h3 className="text-lg font-bold text-base-content">
              {t.files.title}
            </h3>
            {jobs.length > 0 && (
              <div className="flex items-center gap-2">
                <input
                  type="checkbox"
                  className="checkbox checkbox-xs"
                  checked={selectedIds.size === jobs.length && jobs.length > 0}
                  ref={(input) => {
                    if (input) {
                      input.indeterminate =
                        selectedIds.size > 0 && selectedIds.size < jobs.length;
                    }
                  }}
                  onChange={toggleSelectAll}
                />
              </div>
            )}
          </div>

          <div className="flex items-center gap-2">
            {selectedIds.size > 0 && (
              <button
                onClick={handleBulkDelete}
                disabled={bulkDeleting}
                className="gap-2 text-white btn btn-sm btn-error"
              >
                {bulkDeleting ? (
                  <span className="loading loading-spinner loading-xs"></span>
                ) : (
                  <Trash2 className="w-4 h-4" />
                )}
                {t.files.deleteSelected(selectedIds.size)}
              </button>
            )}
            <button
              onClick={onClose}
              className="btn btn-sm btn-circle btn-ghost"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div className="max-h-[60vh] overflow-y-auto custom-scrollbar">
          {loading ? (
            <div className="flex justify-center p-8">
              <span className="loading loading-spinner loading-md text-primary"></span>
            </div>
          ) : jobs.length === 0 ? (
            <div className="py-8 text-center text-base-content/50">
              {t.files.empty}
            </div>
          ) : (
            <ul className="space-y-2">
              {jobs.map((job) => (
                <li
                  key={job.id}
                  className={`flex items-center justify-between p-3 transition-colors border rounded-lg bg-base-100 border-base-content/5 hover:border-primary/30 group ${
                    selectedIds.has(job.id)
                      ? "border-primary/50 bg-primary/5"
                      : ""
                  }`}
                >
                  <div className="flex flex-col flex-1 gap-1 overflow-hidden">
                    <div className="flex items-center gap-3">
                      <input
                        type="checkbox"
                        className="checkbox checkbox-sm checkbox-primary"
                        checked={selectedIds.has(job.id)}
                        onChange={() => toggleSelect(job.id)}
                      />
                      <FileText className="w-4 h-4 text-primary shrink-0" />
                      <span
                        className="text-sm font-medium truncate cursor-pointer text-base-content"
                        title={job.filename || job.original_file}
                        onClick={() => onSelect(job.id)}
                      >
                        {getFileName(job)}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 pl-8 text-xs text-base-content/50">
                      <Calendar className="w-3 h-3" />
                      <span>{new Date(job.upload_date).toLocaleString(t.locale)}</span>
                      {job.total_pages && job.total_pages > 1 && (
                        <span className="ml-2 badge badge-xs badge-ghost">
                          {t.files.pages(job.total_pages)}
                        </span>
                      )}
                      {job.type === "single_page" && (
                        <span className="ml-2 badge badge-xs badge-ghost">
                          {t.files.singlePage}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      onClick={() => onSelect(job.id)}
                      className="btn btn-xs btn-primary btn-outline"
                    >
                      {t.files.open}
                    </button>
                    <button
                      onClick={() => handleDelete(job.id)}
                      disabled={deleting === job.id || bulkDeleting}
                      className="btn btn-xs btn-ghost btn-square text-error"
                      title={t.files.delete}
                    >
                      {deleting === job.id ? (
                        <span className="loading loading-spinner loading-xs"></span>
                      ) : (
                        <Trash2 className="w-4 h-4" />
                      )}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
        <form method="dialog" className="modal-backdrop">
          <button onClick={onClose}>{t.close}</button>
        </form>
      </div>
      <form method="dialog" className="modal-backdrop">
        <button onClick={onClose}>{t.close}</button>
      </form>
    </dialog>
  );
}
