import type { PageData, TextLine } from "../types";
import type { DocumentEditsDTO, PageEditsDTO } from "../api/types";

/**
 * The user's edits are kept apart from the OCR result. What the editor shows
 * and exports is always "original page + edits"; lines are identified by their
 * index in the original page (`TextLine.source_index`).
 */

export const NO_EDITS: DocumentEditsDTO = { hidden_labels: [], pages: {} };
const NO_PAGE_EDITS: PageEditsDTO = { lines: {}, deleted_lines: [], hidden_labels: [] };

export const getPageEdits = (edits: DocumentEditsDTO, pageNumber: number): PageEditsDTO =>
  edits.pages[pageNumber] ?? NO_PAGE_EDITS;

/** Returns `edits` with one page changed; a page left without edits is dropped. */
export const changePageEdits = (
  edits: DocumentEditsDTO,
  pageNumber: number,
  change: Partial<PageEditsDTO>,
): DocumentEditsDTO => {
  const page = { ...getPageEdits(edits, pageNumber), ...change };
  const pages = { ...edits.pages };
  if (
    Object.keys(page.lines).length === 0 &&
    page.deleted_lines.length === 0 &&
    page.hidden_labels.length === 0
  ) {
    delete pages[pageNumber];
  } else {
    pages[pageNumber] = page;
  }
  return { ...edits, pages };
};

/** Marks lines of any pages as deleted, or brings them back. */
export const changeDeletedLines = (
  edits: DocumentEditsDTO,
  lines: { pageNumber: number; sourceIndex: number }[],
  deleted: boolean,
): DocumentEditsDTO => {
  const byPage = new Map<number, number[]>();
  for (const { pageNumber, sourceIndex } of lines) {
    byPage.set(pageNumber, [...(byPage.get(pageNumber) ?? []), sourceIndex]);
  }
  return [...byPage].reduce((next, [pageNumber, indexes]) => {
    const others = getPageEdits(next, pageNumber).deleted_lines.filter(
      (index) => !indexes.includes(index),
    );
    return changePageEdits(next, pageNumber, {
      deleted_lines: deleted ? [...others, ...indexes] : others,
    });
  }, edits);
};

/** Last result per original page, so that a page only changes when its lines do. */
const editedPages = new WeakMap<
  PageData,
  { lines: PageEditsDTO["lines"]; deleted: number[]; page: PageData }
>();

/** The page as the user sees it: corrected lines, without the deleted ones. */
export const applyPageEdits = (page: PageData, edits: DocumentEditsDTO): PageData => {
  const { lines, deleted_lines: deleted } = getPageEdits(edits, page.page_number ?? 1);
  if (Object.keys(lines).length === 0 && deleted.length === 0) return page;

  const last = editedPages.get(page);
  if (last && last.lines === lines && last.deleted === deleted) return last.page;

  const text_lines = page.layout.text_lines
    .filter((line) => !deleted.includes(line.source_index))
    .map((line): TextLine => {
      const text = lines[line.source_index];
      return text === undefined ? line : { ...line, text };
    });
  const edited = { ...page, layout: { ...page.layout, text_lines } };
  editedPages.set(page, { lines, deleted, page: edited });
  return edited;
};
