import React, { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useLayout } from "../../context/LayoutContext";
import { useAnalysis } from "../../context/AnalysisContext";
import { useMessages } from "../../i18n";

export const PageNavigator: React.FC = () => {
  const t = useMessages();
  const { currentPage, setCurrentPage } = useLayout();
  const { pageNumbers } = useAnalysis();
  /** What is being typed; null while the current page is shown. */
  const [draft, setDraft] = useState<string | null>(null);

  if (pageNumbers.length <= 1) return null;

  // Only some pages of the file may be here, so numbers can skip (5, 7, 10).
  const previousPage = pageNumbers.filter((page) => page < currentPage).at(-1);
  const nextPage = pageNumbers.find((page) => page > currentPage);
  const lastPage = pageNumbers[pageNumbers.length - 1];
  const hasEveryPage = lastPage === pageNumbers.length;

  const goTo = (page: number | undefined) => {
    setDraft(null);
    if (page !== undefined) setCurrentPage(page);
  };

  const handleType = (text: string) => {
    setDraft(text);
    const page = parseInt(text);
    if (pageNumbers.includes(page)) setCurrentPage(page);
  };

  /** A typed page that is not here opens the closest one. */
  const handleBlur = () => {
    const typed = parseInt(draft ?? "");
    if (isNaN(typed)) return goTo(undefined);
    goTo(
      pageNumbers.reduce((closest, page) =>
        Math.abs(page - typed) < Math.abs(closest - typed) ? page : closest,
      ),
    );
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.currentTarget.blur();
    } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      goTo(e.key === "ArrowUp" ? nextPage : previousPage);
    }
  };

  return (
    <div className="flex items-center gap-0.5 p-1 bg-base-300/90 backdrop-blur-xl border border-white/10 shadow-2xl rounded-2xl h-9 ring-1 ring-black/20">
      <button
        onClick={() => goTo(previousPage)}
        disabled={previousPage === undefined}
        className="btn btn-ghost btn-xs btn-circle h-7 w-7 min-h-0 hover:bg-base-200/50 text-base-content/70 disabled:bg-transparent disabled:opacity-20"
        title={t.navigation.previousPage}
      >
        <ChevronLeft size={16} />
      </button>

      <div className="flex items-center px-1 gap-1 h-full select-none">
        <input
          type="number"
          min={pageNumbers[0]}
          max={lastPage}
          value={draft ?? currentPage}
          onChange={(e) => handleType(e.target.value)}
          onBlur={handleBlur}
          onKeyDown={handleKeyDown}
          onFocus={(e) => e.target.select()}
          className="w-8 p-0 text-center bg-transparent border-0 focus:ring-0 focus:outline-none font-semibold text-sm text-primary appearance-none [-moz-appearance:textfield] [&::-webkit-inner-spin-button]:m-0 [&::-webkit-inner-spin-button]:appearance-none"
        />
        <span
          className="text-sm text-base-content/40 font-medium select-none whitespace-nowrap"
          title={hasEveryPage ? undefined : t.navigation.selectedPages(pageNumbers.length)}
        >
          {hasEveryPage
            ? `/ ${lastPage}`
            : `(${pageNumbers.indexOf(currentPage) + 1} / ${pageNumbers.length})`}
        </span>
      </div>

      <button
        onClick={() => goTo(nextPage)}
        disabled={nextPage === undefined}
        className="btn btn-ghost btn-xs btn-circle h-7 w-7 min-h-0 hover:bg-base-200/50 text-base-content/70 disabled:bg-transparent disabled:opacity-20"
        title={t.navigation.nextPage}
      >
        <ChevronRight size={16} />
      </button>
    </div>
  );
};
