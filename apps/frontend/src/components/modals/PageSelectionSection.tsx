import React from "react";
import type { PageSelection } from "../../utils/pageSelection";
import { useMessages, type Messages } from "../../i18n";

/** Ranges written out in the summary; the rest are only counted. */
const MAX_LISTED_RANGES = 5;

interface PageSelectionSectionProps {
  totalPages: number;
  mode: "all" | "some";
  onModeChange: (mode: "all" | "some") => void;
  text: string;
  onTextChange: (text: string) => void;
  selection: PageSelection;
}

const describe = (
  selection: PageSelection,
  text: string,
  totalPages: number,
  t: Messages["preOcr"],
): string => {
  if (!selection.ok) {
    if (text.trim() === "") return t.typePages;
    switch (selection.reason) {
      case "incomplete":
        return t.incomplete;
      case "outside":
        return t.outside(selection.entry, totalPages);
      case "backwards":
        return t.backwards(selection.entry);
      case "invalid":
        return selection.entry === "" ? t.emptyEntry : t.invalid(selection.entry);
    }
  }
  const listed = selection.ranges
    .slice(0, MAX_LISTED_RANGES)
    .map(([first, last]) => (first === last ? `${first}` : `${first}-${last}`))
    .join(", ");
  const more = selection.ranges.length - MAX_LISTED_RANGES;
  return `${t.summary(selection.pageCount, totalPages)} · ${listed}${more > 0 ? ` ${t.moreRanges(more)}` : ""}`;
};

/** Lets the user choose which pages of the document are processed. */
export const PageSelectionSection: React.FC<PageSelectionSectionProps> = ({
  totalPages,
  mode,
  onModeChange,
  text,
  onTextChange,
  selection,
}) => {
  const t = useMessages().preOcr;
  const isWrong = !selection.ok && selection.reason !== "incomplete";

  if (totalPages === 1) {
    return <p className="text-sm text-base-content/60">{t.singlePage}</p>;
  }

  return (
    <fieldset>
      <legend className="mb-2 font-medium">{t.pages}</legend>
      {(["all", "some"] as const).map((option) => (
        <label key={option} className="flex items-center gap-3 py-1.5 cursor-pointer">
          <input
            type="radio"
            name="page-selection"
            className="radio radio-primary radio-sm"
            checked={mode === option}
            onChange={() => onModeChange(option)}
          />
          {option === "all" ? t.allPages : t.somePages}
        </label>
      ))}

      {mode === "some" && (
        <div className="mt-2 space-y-3">
          <input
            type="text"
            autoFocus
            autoComplete="off"
            spellCheck={false}
            value={text}
            onChange={(e) => onTextChange(e.target.value)}
            placeholder="1-5,7,10-*"
            aria-label={t.somePages}
            aria-invalid={isWrong}
            aria-describedby="page-selection-status"
            className={`w-full input ${isWrong ? "input-error" : "input-primary"}`}
          />
          <div id="page-selection-status" aria-live="polite" className="text-sm wrap-anywhere">
            <p className={isWrong ? "text-error" : "text-base-content/70"}>
              {describe(selection, text, totalPages, t)}
            </p>
            {selection.ok && selection.hasRepeats && (
              <p className="text-base-content/70">{t.repeats}</p>
            )}
          </div>

          {/* Where the selected pages are in the document */}
          <div aria-hidden="true">
            <div className="relative h-2.5 overflow-hidden rounded-full bg-base-300">
              {selection.ok &&
                selection.ranges.map(([first, last]) => (
                  <div
                    key={first}
                    className="absolute inset-y-0 bg-primary min-w-[3px]"
                    style={{
                      // Keeps the 3px of a last page inside the bar
                      left: `min(${((first - 1) / totalPages) * 100}%, 100% - 3px)`,
                      width: `${((last - first + 1) / totalPages) * 100}%`,
                    }}
                  />
                ))}
            </div>
            <div className="flex justify-between mt-1 text-xs text-base-content/60">
              <span>1</span>
              <span>{totalPages}</span>
            </div>
          </div>

          <div className="p-3 text-xs leading-relaxed rounded-lg bg-base-200">
            <p className="font-medium">{t.helpTitle}</p>
            <ul>
              <li><code className="font-bold">1-5</code> {t.helpRange}</li>
              <li><code className="font-bold">7</code> {t.helpPage}</li>
              <li><code className="font-bold">10-*</code> {t.helpToEnd}</li>
            </ul>
            <p>{t.helpCombine}</p>
          </div>
        </div>
      )}
    </fieldset>
  );
};
