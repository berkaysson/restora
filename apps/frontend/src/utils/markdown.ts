import type { SemanticBlock } from "./semanticBlocks";

const TAGS: Record<string, string> = {
  "<b>": "**",
  "</b>": "**",
  "<i>": "*",
  "</i>": "*",
  "<sup>": "<sup>",
  "</sup>": "</sup>",
};

/** OCR text as Markdown: its bold and italic kept, everything else literal. */
const inline = (text: string): string =>
  text
    .replace(/<br\s*\/?>/gi, " ")
    .split(/(<[^<>]*>)/)
    .map((part) =>
      /^<[^<>]*>$/.test(part) ? (TAGS[part.toLowerCase()] ?? "") : part.replace(/[\\`*_<[\]]/g, "\\$&"),
    )
    .join("")
    .trim();

/** Keeps text such as "- Merhaba" or "1915. yıl" from becoming a list or a heading. */
const literalStart = (text: string): string =>
  text.replace(/^([#>+=~-]|\d+(?=[.)](\s|$)))/, (start) =>
    /^\d/.test(start) ? `${start}\\` : `\\${start}`,
  );

const BULLET = /^[•●▪◦·*–—-]\s+/;

export const toMarkdown = (
  blocks: SemanticBlock[],
  pageSeparator: (page: number) => string,
): string => {
  let markdown = "";
  let previous: SemanticBlock | undefined;
  for (const block of blocks) {
    let text: string;
    switch (block.kind) {
      case "pageStart":
        text = literalStart(pageSeparator(block.pageNumber));
        break;
      case "heading":
        text = `## ${inline(block.text.replace(/<\/?b>/g, ""))}`;
        break;
      case "listItem": {
        const item = block.text.replace(BULLET, "");
        text = /^\d+[.)]\s/.test(item) ? inline(item) : `- ${literalStart(inline(item))}`;
        break;
      }
      case "lines":
        text = block.text
          .split("\n")
          .map((line) => literalStart(inline(line)))
          .join("  \n");
        break;
      default:
        text = literalStart(inline(block.text));
    }
    const sameList = previous?.kind === "listItem" && block.kind === "listItem";
    markdown += (previous ? (sameList ? "\n" : "\n\n") : "") + text;
    previous = block;
  }
  return markdown ? `${markdown}\n` : "";
};
