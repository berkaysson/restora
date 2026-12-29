/** First and last page of a run of pages, both included. */
export type PageRange = [number, number];

export type PageSelection =
  | {
      ok: true;
      /** Ascending and merged, so its size follows the text, not the document */
      ranges: PageRange[];
      pageCount: number;
      /** Some pages were written more than once */
      hasRepeats: boolean;
    }
  | {
      ok: false;
      /** "incomplete": the end of the text still looks like it is being typed */
      reason: "incomplete" | "invalid" | "outside" | "backwards";
      /** The part of the text that is wrong */
      entry: string;
    };

const ENTRY = /^([0-9]{1,9})(?:\s*-\s*([0-9]{1,9}|\*))?$/;
const UNFINISHED_ENTRY = /^([0-9]{1,9}\s*-)?$/;

/**
 * Reads a selection such as `1-5,7,10-*`, where `*` is the last page.
 * The backend applies the same rules (`domain/value_objects/page_selection.py`).
 */
export const parsePageSelection = (text: string, totalPages: number): PageSelection => {
  const entries = text.split(",").map((entry) => entry.trim());
  const ranges: PageRange[] = [];

  for (const [index, entry] of entries.entries()) {
    const match = ENTRY.exec(entry);
    if (!match) {
      const isLast = index === entries.length - 1;
      const reason = isLast && UNFINISHED_ENTRY.test(entry) ? "incomplete" : "invalid";
      return { ok: false, reason, entry };
    }
    const first = Number(match[1]);
    const last = match[2] === "*" ? totalPages : Number(match[2] ?? first);
    if (first < 1 || Math.max(first, last) > totalPages) {
      return { ok: false, reason: "outside", entry };
    }
    if (first > last) return { ok: false, reason: "backwards", entry };
    ranges.push([first, last]);
  }

  ranges.sort((a, b) => a[0] - b[0]);
  const merged: PageRange[] = [];
  let hasRepeats = false;
  for (const [first, last] of ranges) {
    const previous = merged.at(-1);
    if (previous && first <= previous[1] + 1) {
      if (first <= previous[1]) hasRepeats = true;
      previous[1] = Math.max(previous[1], last);
    } else {
      merged.push([first, last]);
    }
  }

  const pageCount = merged.reduce((sum, [first, last]) => sum + last - first + 1, 0);
  return { ok: true, ranges: merged, pageCount, hasRepeats };
};
