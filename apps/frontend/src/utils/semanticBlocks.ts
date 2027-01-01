import type { PageData, TextLine } from "../types";
import { mergeHyphenatedLineBreaks } from "./exportUtils";

export type SemanticKind =
  | "heading"
  | "paragraph"
  | "listItem"
  | "footnote"
  | "caption"
  /** Tables and contents: every line stays on its own */
  | "lines"
  /** Tells where a page starts; only when page marks are kept */
  | "pageStart";

export interface SemanticBlock {
  kind: SemanticKind;
  pageNumber: number;
  /** May contain the formatting tags OCR writes (<b>, <i>, <sup>); empty for pageStart */
  text: string;
}

export interface SemanticOptions {
  /** Join words split with a hyphen at the end of a line */
  mergeHyphens: boolean;
  /** Leave out page headers, footers and numbers, and let paragraphs run across pages */
  dropPageMarks: boolean;
}

/** Surya's labels, and the spelling of older versions */
const KINDS: Record<string, SemanticKind> = {
  SectionHeader: "heading",
  "Section-header": "heading",
  Title: "heading",
  ListItem: "listItem",
  "List-item": "listItem",
  List: "listItem",
  Footnote: "footnote",
  Caption: "caption",
  Table: "lines",
  TableOfContents: "lines",
  "Table-of-contents": "lines",
};
const PAGE_MARK_LABELS = ["PageHeader", "PageFooter", "Page-header", "Page-footer"];

const labelOf = (line: TextLine) => line.layout_labels?.[0];

/** "7", "- 7 -", "Sayfa 7" or "Page 7" and nothing else */
const PAGE_NUMBER = /^[^\p{L}\p{N}]*(?:(?:sayfa|page)\s*)?\d{1,4}[^\p{L}\p{N}]*$/iu;

/** Layout analysis often misses a page number; at the page's edge a bare number is one. */
const isPageMark = (line: TextLine, pageHeight: number): boolean => {
  if (PAGE_MARK_LABELS.includes(labelOf(line) ?? "")) return true;
  const [, top, , bottom] = line.bbox;
  const atEdge = pageHeight > 0 && (bottom < pageHeight * 0.12 || top > pageHeight * 0.85);
  return atEdge && PAGE_NUMBER.test(line.text.replace(/<[^>]*>/g, "").trim());
};

/**
 * Groups lines into the page's layout blocks, in reading order. The first
 * block has position 0, and so do lines without a label: each of those becomes
 * a group of its own, after the block of the labelled line closest to it.
 */
const groupByBlock = (lines: TextLine[]): TextLine[][] => {
  const top = (line: TextLine) => line.bbox[1];
  const labelled = lines.filter(labelOf);
  const groups = new Map<number, TextLine[][]>();
  for (const line of [...labelled].sort((a, b) => top(a) - top(b))) {
    const position = line.position ?? 0;
    const group = groups.get(position);
    if (group) group[0].push(line);
    else groups.set(position, [[line]]);
  }
  for (const line of lines.filter((l) => !labelOf(l)).sort((a, b) => top(a) - top(b))) {
    const distance = (other: TextLine) => Math.abs(top(other) - top(line));
    const closest = labelled.reduce<TextLine | undefined>(
      (best, other) => (best && distance(best) <= distance(other) ? best : other),
      undefined,
    );
    const position = closest?.position ?? 0;
    groups.set(position, [...(groups.get(position) ?? []), [line]]);
  }
  return [...groups].sort(([a], [b]) => a - b).flatMap(([, blocks]) => blocks);
};

/**
 * Whether a paragraph goes on in the next one. Within a page only a split word
 * says so; across pages a sentence that has not ended does too.
 */
const continues = (text: string, next: string, samePage: boolean): boolean => {
  const end = text.replace(/<[^>]*>/g, "").trimEnd();
  const start = next.replace(/<[^>]*>/g, "").trimStart();
  if (!/^\p{Ll}/u.test(start)) return false;
  return /\p{L}-$/u.test(end) || (!samePage && /[\p{L}\p{N},]$/u.test(end));
};

/**
 * Turns pages into headings, paragraphs and so on, in reading order.
 * Hidden lines must have been left out of the pages already.
 */
export const buildSemanticBlocks = (
  pages: PageData[],
  { mergeHyphens, dropPageMarks }: SemanticOptions,
): SemanticBlock[] => {
  // While building, the lines of a block are still separated by newlines
  const blocks: SemanticBlock[] = [];
  // Footnotes and captions can interrupt a paragraph, so they don't count
  let last: SemanticBlock | undefined;
  let previousPage: number | undefined;

  for (const page of pages) {
    const pageNumber = page.page_number ?? 1;
    // Pages may have been skipped at upload: nothing goes on across the gap
    if (previousPage !== undefined && pageNumber !== previousPage + 1) last = undefined;
    previousPage = pageNumber;
    if (!dropPageMarks) {
      last = { kind: "pageStart", pageNumber, text: "" };
      blocks.push(last);
    }

    const lines = page.layout.text_lines.filter(
      (line) =>
        line.text.trim() && !(dropPageMarks && isPageMark(line, page.layout.height)),
    );
    for (const group of groupByBlock(lines)) {
      const text = group
        .map((line) => line.text.trim())
        .join("\n")
        // Formatting that goes on in the next line: one run
        .replace(/<\/([bi])>\n<\1>/g, "\n");
      const kind = KINDS[labelOf(group[0]) ?? ""] ?? "paragraph";
      // Ornaments between scenes ("* * *") are often labelled as headings
      const isOrnament = kind === "heading" && !/[\p{L}\p{N}]/u.test(text.replace(/<[^>]*>/g, ""));
      const block: SemanticBlock = { kind: isOrnament ? "paragraph" : kind, pageNumber, text };
      if (
        block.kind === "paragraph" &&
        last?.kind === "paragraph" &&
        continues(last.text, block.text, last.pageNumber === pageNumber)
      ) {
        last.text += `\n${block.text}`;
        // What follows on this page is not a continuation of the page before
        last.pageNumber = pageNumber;
      } else {
        blocks.push(block);
        if (kind !== "footnote" && kind !== "caption") last = block;
      }
    }
  }

  return blocks.map((block) => ({
    ...block,
    text:
      block.kind === "lines"
        ? block.text
        : mergeHyphens
          ? mergeHyphenatedLineBreaks(block.text)
          : block.text.replace(/\n/g, " "),
  }));
};
