export interface ExportOptions {
  startPage: number;
  endPage: number;
  format: "layout-pdf" | "semantic-pdf" | "markdown";
  /** Export the user's edits; otherwise what OCR read */
  includeChanges: boolean;
  /** Not for layout-pdf */
  mergeHyphens: boolean;
  /** Not for layout-pdf */
  dropPageMarks: boolean;
}

/**
 * Resolves hyphenated word breaks at satır sonu (line ends) inside a text block.
 * Reconnects words split by line breaks while preserving mid-line compound words
 * and parenthetical thought dashes.
 */
export const mergeHyphenatedLineBreaks = (textWithNewlines: string): string => {
  // Scenario 3: Harf + Tire + (Optional Spaces) + Line End + (Optional Spaces) + Harf
  const cleanedText = textWithNewlines.replace(/(?<=\p{L})-\s*\r?\n\s*(?=\p{L})/gu, "");
  // Replace remaining newlines with space to form a continuous paragraph
  return cleanedText.replace(/\r?\n/g, " ");
};
