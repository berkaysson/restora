/**
 * @fileoverview Analysis Context for OCR data state management.
 *
 * Provides global state for storing and manipulating OCR analysis results,
 * including text line highlighting and layout label filtering.
 *
 * @module context/AnalysisContext
 */

import {
  createContext,
  useContext,
  useState,
  useMemo,
  useCallback,
  useEffect,
  useRef,
  type ReactNode,
} from "react";
import type { TextLine } from "../types";
import type { PageData } from "../types";
import type { DocumentEditsDTO, PageEditsDTO } from "../api/types";
import { EditsService } from "../services/edits.service";
import { useLayout } from "./LayoutContext";
import type { CleanupLine } from "../utils/cleanup";
import { stripHtmlTags } from "../utils/textUtils";
import {
  NO_EDITS,
  applyPageEdits,
  changeDeletedLines,
  changePageEdits,
  getPageEdits,
} from "../utils/documentEdits";

/**
 * Shape of the Analysis context value.
 */
interface AnalysisContextType {
  /** The page being viewed with the user's edits applied, null if no document loaded */
  data: PageData | null;
  /** Show a document: its pages as OCR read them, and the user's edits */
  loadDocument: (pages: PageData[], edits: DocumentEditsDTO) => void;
  /** Index of currently highlighted text line (for hover sync) */
  highlightIndex: number | null;
  /** Set the highlighted line index */
  setHighlightIndex: (index: number | null) => void;
  /** Index of the currently highlighted layout block */
  highlightedBlockIndex: number | null;
  /** Set the highlighted layout block index */
  setHighlightedBlockIndex: (index: number | null) => void;
  /** Layout labels currently hidden from view */
  hiddenLabels: string[];
  /** Toggle visibility of a specific layout label */
  toggleLabel: (label: string) => void;
  /** Clear all analysis data and reset state */
  clearAnalysis: () => void;
  /** Index of the text line currently being edited, null if not editing */
  editingIndex: number | null;
  /** Set the editing line index */
  setEditingIndex: (index: number | null) => void;
  /** Update the text content of a specific line */
  updateTextLine: (index: number, newText: string) => void;
  /** Delete a text line completely */
  deleteTextLine: (index: number) => void;
  /** The user's edits; what is shown is the OCR result with these applied */
  edits: DocumentEditsDTO;
  /** Delete the lines a cleanup found, on any page */
  deleteLines: (lines: CleanupLine[]) => void;
  /** How many lines of the last cleanup are still deleted */
  cleanedLineCount: number;
  /** Bring back the lines the last cleanup deleted */
  undoCleanup: () => void;
  /** How many lines of the current page are deleted */
  deletedLineCount: number;
  /** Bring back the line of the current page that was deleted last */
  restoreLastDeletedLine: () => void;
  /** Whether the text of the current page differs from what OCR read */
  isPageEdited: boolean;
  /** Undo all corrections and deletions on the current page; hidden labels stay */
  resetPage: () => void;
  /** All pages with the user's edits applied */
  allPages: PageData[];
  /** Index of the currently selected text line */
  selectedIndex: number | null;
  /** Set the selected line index */
  setSelectedIndex: (index: number | null) => void;
  /** Layout labels hidden globally across all pages */
  globalHiddenLabels: string[];
  /** Toggle global visibility of a specific layout label */
  toggleGlobalLabel: (label: string) => void;
  /** All unique labels across all pages */
  allLabels: string[];
  /** Numbers of the document's pages in the source file, ascending; may skip */
  pageNumbers: number[];
  /** All pages as OCR read them, without edits */
  originalPages: PageData[];
  /** Hidden labels per page (page number -> label array) */
  pageHiddenLabels: Record<number, string[]>;
  /** Reset all label filters (local and global) */
  resetFilters: () => void;
  /** Average confidence score (0-1) for all text lines in the current page */
  averageConfidence: number;
}

const AnalysisContext = createContext<AnalysisContextType | undefined>(
  undefined,
);

/**
 * Provider component for OCR analysis state.
 *
 * Wraps the application to provide access to OCR data, highlighting state,
 * and layout label filtering throughout the component tree.
 *
 * @param children - Child components to wrap
 *
 * @example
 * ```tsx
 * <AnalysisProvider>
 *   <App />
 * </AnalysisProvider>
 * ```
 */
export function AnalysisProvider({ children }: { children: ReactNode }) {
  const { currentPage } = useLayout();
  const [highlightIndex, setHighlightIndex] = useState<number | null>(null);
  const [highlightedBlockIndex, setHighlightedBlockIndex] = useState<
    number | null
  >(null);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [originalPages, setOriginalPages] = useState<PageData[]>([]);
  const [edits, setEdits] = useState<DocumentEditsDTO>(NO_EDITS);
  const [lastCleanup, setLastCleanup] = useState<CleanupLine[]>([]);
  /** What the backend already has: the edits as they were loaded */
  const loadedEdits = useRef<DocumentEditsDTO>(NO_EDITS);
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);

  const allPages = useMemo(
    () => originalPages.map((page) => applyPageEdits(page, edits)),
    [originalPages, edits],
  );
  const data = allPages.find((page) => page.page_number === currentPage) ?? null;

  const hiddenLabels = getPageEdits(edits, currentPage).hidden_labels;
  const globalHiddenLabels = edits.hidden_labels;
  const pageHiddenLabels = useMemo(
    () =>
      Object.fromEntries(
        Object.entries(edits.pages).map(([page, { hidden_labels }]) => [page, hidden_labels]),
      ) as Record<number, string[]>,
    [edits],
  );

  const loadDocument = useCallback((pages: PageData[], savedEdits: DocumentEditsDTO) => {
    loadedEdits.current = savedEdits;
    setOriginalPages(pages);
    setEdits(savedEdits);
    setLastCleanup([]);
    setHighlightIndex(null);
    setHighlightedBlockIndex(null);
    setEditingIndex(null);
    setSelectedIndex(null);
  }, []);

  // Every change is a finished one (a saved line, a click), so it is saved at once
  const jobId = originalPages[0]?.job_id;
  useEffect(() => {
    if (!jobId || edits === loadedEdits.current) return;
    EditsService.save(jobId, edits);
  }, [jobId, edits]);

  const toggleLabel = useCallback(
    (label: string) => {
      setEdits((prev) => {
        const current = getPageEdits(prev, currentPage).hidden_labels;
        return changePageEdits(prev, currentPage, {
          hidden_labels: current.includes(label)
            ? current.filter((l) => l !== label)
            : [...current, label],
        });
      });
    },
    [currentPage],
  );

  const toggleGlobalLabel = useCallback(
    (label: string) => {
      setEdits((prev) => {
        const hide = !prev.hidden_labels.includes(label);
        const without = (labels: string[]) => labels.filter((l) => l !== label);
        const toggled = (labels: string[]) =>
          hide ? [...without(labels), label] : without(labels);

        // Propagate to all pages
        return originalPages.reduce(
          (next, { page_number = 1 }) =>
            changePageEdits(next, page_number, {
              hidden_labels: toggled(getPageEdits(next, page_number).hidden_labels),
            }),
          { ...prev, hidden_labels: toggled(prev.hidden_labels) },
        );
      });
    },
    [originalPages],
  );

  // Compute all unique labels across all pages
  const allLabels = useMemo(() => {
    const labels = new Set<string>();
    // Use original pages to get all possible labels, as edits might remove them?
    // Actually better to use current allPages to reflect current state
    allPages.forEach((page) => {
      page.layout?.text_lines?.forEach((line: TextLine) => {
        line.layout_labels?.forEach((lbl: string) => labels.add(lbl));
      });
    });
    return Array.from(labels).sort();
  }, [allPages]);

  const pageNumbers = useMemo(
    () => allPages.map((page) => page.page_number ?? 1).sort((a, b) => a - b),
    [allPages],
  );

  const clearAnalysis = useCallback(() => loadDocument([], NO_EDITS), [loadDocument]);

  const resetFilters = useCallback(() => {
    setEdits((prev) =>
      Object.keys(prev.pages).reduce<DocumentEditsDTO>(
        (next, page) => changePageEdits(next, Number(page), { hidden_labels: [] }),
        { ...prev, hidden_labels: [] },
      ),
    );
  }, []);

  const updateTextLine = useCallback(
    (index: number, newText: string) => {
      const line = data?.layout?.text_lines[index];
      if (!line) return;
      const original = originalPages.find((p) => p.page_number === currentPage)?.layout
        .text_lines[line.source_index];

      setEdits((prev) => {
        const lines = { ...getPageEdits(prev, currentPage).lines };
        // Back to what OCR read (the editor shows it without tags): not an edit
        if (newText === stripHtmlTags(original?.text)) delete lines[line.source_index];
        else lines[line.source_index] = newText;
        return changePageEdits(prev, currentPage, { lines });
      });
    },
    [data, originalPages, currentPage],
  );

  const deleteTextLine = useCallback(
    (index: number) => {
      const line = data?.layout?.text_lines[index];
      if (!line) return;

      setEdits((prev) => {
        const deleted = getPageEdits(prev, currentPage).deleted_lines;
        if (deleted.includes(line.source_index)) return prev;
        return changePageEdits(prev, currentPage, {
          deleted_lines: [...deleted, line.source_index],
        });
      });
      // Lines after it move up: positions no longer point at the same line
      setEditingIndex(null);
      setSelectedIndex(null);
    },
    [data, currentPage],
  );

  const { lines: correctedLines, deleted_lines: deletedLines } = getPageEdits(edits, currentPage);
  const deletedLineCount = deletedLines.length;
  const isPageEdited = deletedLineCount > 0 || Object.keys(correctedLines).length > 0;

  const changeCurrentPage = useCallback(
    (change: (page: PageEditsDTO) => Partial<PageEditsDTO>) => {
      setEdits((prev) => changePageEdits(prev, currentPage, change(getPageEdits(prev, currentPage))));
      // Lines move: positions no longer point at the same line
      setEditingIndex(null);
      setSelectedIndex(null);
    },
    [currentPage],
  );

  const restoreLastDeletedLine = useCallback(
    () => changeCurrentPage((page) => ({ deleted_lines: page.deleted_lines.slice(0, -1) })),
    [changeCurrentPage],
  );

  const resetPage = useCallback(
    () => changeCurrentPage(() => ({ lines: {}, deleted_lines: [] })),
    [changeCurrentPage],
  );

  const deleteLines = useCallback((lines: CleanupLine[]) => {
    setEdits((prev) => changeDeletedLines(prev, lines, true));
    setLastCleanup(lines);
    setEditingIndex(null);
    setSelectedIndex(null);
  }, []);

  const undoCleanup = useCallback(() => {
    setEdits((prev) => changeDeletedLines(prev, lastCleanup, false));
    setLastCleanup([]);
    setEditingIndex(null);
    setSelectedIndex(null);
  }, [lastCleanup]);

  const cleanedLineCount = useMemo(
    () =>
      lastCleanup.filter((line) =>
        getPageEdits(edits, line.pageNumber).deleted_lines.includes(line.sourceIndex),
      ).length,
    [lastCleanup, edits],
  );

  const averageConfidence = useMemo(() => {
    if (!data?.layout?.text_lines || data.layout.text_lines.length === 0) {
      return 0;
    }
    const total = data.layout.text_lines.reduce(
      (acc, line) => acc + (line.confidence ?? 0),
      0,
    );
    return total / data.layout.text_lines.length;
  }, [data]);

  const value = useMemo(
    () => ({
      data,
      loadDocument,
      highlightIndex,
      setHighlightIndex,
      highlightedBlockIndex,
      setHighlightedBlockIndex,
      hiddenLabels,
      toggleLabel,
      clearAnalysis,
      editingIndex,
      setEditingIndex,
      updateTextLine,
      deleteTextLine,
      edits,
      deleteLines,
      cleanedLineCount,
      undoCleanup,
      deletedLineCount,
      restoreLastDeletedLine,
      isPageEdited,
      resetPage,
      allPages,
      selectedIndex,
      setSelectedIndex,
      globalHiddenLabels,
      toggleGlobalLabel,
      allLabels,
      pageNumbers,
      originalPages,
      pageHiddenLabels,
      resetFilters,
      averageConfidence,
    }),
    [
      data,
      loadDocument,
      highlightIndex,
      highlightedBlockIndex,
      hiddenLabels,
      toggleLabel,
      clearAnalysis,
      editingIndex,
      updateTextLine,
      deleteTextLine,
      edits,
      deleteLines,
      cleanedLineCount,
      undoCleanup,
      deletedLineCount,
      restoreLastDeletedLine,
      isPageEdited,
      resetPage,
      allPages,
      selectedIndex,
      globalHiddenLabels,
      toggleGlobalLabel,
      allLabels,
      pageNumbers,
      originalPages,
      pageHiddenLabels,
      resetFilters,
      averageConfidence,
    ],
  );

  return (
    <AnalysisContext.Provider value={value}>
      {children}
    </AnalysisContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAnalysis() {
  const context = useContext(AnalysisContext);
  if (context === undefined) {
    throw new Error("useAnalysis must be used within an AnalysisProvider");
  }
  return context;
}
