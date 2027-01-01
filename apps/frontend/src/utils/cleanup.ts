import type { PageData } from "../types";
import type { DocumentEditsDTO } from "../api/types";
import { getPageEdits } from "./documentEdits";
import { stripHtmlTags } from "./textUtils";

/** What the quick cleanup removes. A line goes if any enabled rule matches it. */
export interface CleanupSettings {
  /** Lines for which layout analysis found no label */
  unlabelled: boolean;
  /** Lines read with less confidence than `minConfidence` */
  lowConfidence: boolean;
  /** Whole percent */
  minConfidence: number;
  scope: "page" | "document";
}

export interface CleanupLine {
  pageNumber: number;
  sourceIndex: number;
  text: string;
  /** Whole percent, as shown elsewhere in the editor */
  confidence: number;
  unlabelled: boolean;
}

const STORAGE_KEY = "cleanup";
const DEFAULTS: CleanupSettings = {
  unlabelled: true,
  lowConfidence: true,
  minConfidence: 50,
  scope: "document",
};

export const loadCleanupSettings = (): CleanupSettings => {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}") };
  } catch {
    return DEFAULTS;
  }
};

export const saveCleanupSettings = (settings: CleanupSettings) =>
  localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));

/** Lines the cleanup would delete. Lines the user has corrected are kept. */
export const findCleanupLines = (
  pages: PageData[],
  edits: DocumentEditsDTO,
  settings: CleanupSettings,
): CleanupLine[] =>
  pages.flatMap((page) => {
    const pageNumber = page.page_number ?? 1;
    const corrected = getPageEdits(edits, pageNumber).lines;
    return page.layout.text_lines
      .filter((line) => corrected[line.source_index] === undefined)
      .map((line) => ({
        pageNumber,
        sourceIndex: line.source_index,
        text: stripHtmlTags(line.text),
        confidence: Math.round((line.confidence ?? 0) * 100),
        unlabelled: !line.layout_labels?.length,
      }))
      .filter(
        (line) =>
          (settings.unlabelled && line.unlabelled) ||
          (settings.lowConfidence && line.confidence < settings.minConfidence),
      );
  });
