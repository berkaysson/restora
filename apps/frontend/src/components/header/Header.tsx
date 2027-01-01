import React, { useEffect, useState } from "react";
import {
  Scan,
  FolderOpen,
  Upload,
  Trash2,
  Moon,
  Sun,
  PanelTopClose,
  Settings,
} from "lucide-react";
import type { PageData } from "../../types";
import { useLayout } from "../../context/LayoutContext";
import { useAnalysis } from "../../context/AnalysisContext";
import { useMessages } from "../../i18n";
import { LanguageSwitch } from "./LanguageSwitch";

interface HeaderProps {
  loading: boolean;
  data: PageData | null;
  onOpenFileList: () => void;
  onSelectFile: (file: File) => void;
  onOpenSettings: () => void;
  onClear: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  loading,
  data,
  onOpenFileList,
  onSelectFile,
  onOpenSettings,
  onClear,
}) => {
  const { setCurrentPage, isHeaderCompact, setIsHeaderCompact } = useLayout();
  const t = useMessages();
  const { setSelectedIndex } = useAnalysis();

  const handleClear = () => {
    setCurrentPage(1);
    setSelectedIndex(null);
    onClear();
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // Reset input value to allow selecting same file again
    if (file) onSelectFile(file);
  };

  const [theme, setTheme] = useState(
    () => localStorage.getItem("theme") || "nord",
  );

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("theme", theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "nord" ? "sunset" : "nord"));
  };

  return (
    <header
      className={`sticky top-0 z-50 w-full border-b shadow-sm backdrop-blur-md bg-base-100/80 border-base-content/10 transition-all duration-300 ease-in-out ${
        isHeaderCompact ? "h-0 border-none overflow-hidden" : "h-16"
      }`}
    >
      <div
        className={`container flex items-center justify-between h-full px-4 mx-auto max-w-7xl md:px-6 transition-opacity duration-200 ${
          isHeaderCompact ? "opacity-0 pointer-events-none" : "opacity-100"
        }`}
      >
        {/* Logo Section */}
        <div className="flex items-center gap-3 cursor-default select-none group">
          <button
            onClick={() => setIsHeaderCompact(true)}
            className="btn btn-sm btn-circle btn-ghost text-base-content/60 hover:text-base-content hover:bg-base-content/10"
            title={t.header.hide}
            aria-label={t.header.hide}
          >
            <PanelTopClose className="w-4 h-4" />
          </button>
          <div className="flex items-center justify-center p-2 transition-colors rounded-xl bg-primary/10 text-primary group-hover:bg-primary/20">
            <Scan className="w-6 h-6" />
          </div>
          <div className="flex flex-col leading-none">
            <h1 className="text-xl font-bold tracking-tight text-transparent bg-linear-to-r from-primary to-secondary bg-clip-text">
              Restora
            </h1>
          </div>
        </div>

        {/* Actions Section */}
        <div className="flex items-center gap-2 md:gap-3">
          {/* Main Actions */}
          <div className="flex items-center gap-1 pr-1 md:pr-4 md:border-r md:gap-2 border-base-content/10">
            {data && (
              <button
                onClick={handleClear}
                disabled={loading}
                className="hidden btn btn-sm btn-ghost text-error/80 hover:bg-error/10 hover:text-error md:flex"
                title={t.header.clearTitle}
              >
                <Trash2 className="w-4 h-4" />
                <span className="hidden lg:inline">{t.header.clear}</span>
              </button>
            )}

            <button
              onClick={onOpenFileList}
              disabled={loading}
              className="btn btn-sm btn-ghost text-base-content/70 hover:text-base-content"
              title={t.header.filesTitle}
            >
              <FolderOpen className="w-4 h-4" />
              <span className="hidden sm:inline">{t.header.files}</span>
            </button>

            <label
              className={`btn btn-sm btn-primary shadow-sm gap-2 ${
                loading ? "btn-disabled" : ""
              }`}
            >
              {loading ? (
                <span className="loading loading-spinner loading-xs"></span>
              ) : (
                <Upload className="w-4 h-4" />
              )}
              <span className="hidden sm:inline">
                {loading ? t.header.uploading : t.header.upload}
              </span>
              <input
                type="file"
                onChange={handleFileChange}
                className="hidden"
                accept="image/*,.pdf"
                disabled={loading}
              />
            </label>
          </div>

          <div className="flex items-center gap-1">
            <LanguageSwitch />

            <button
              onClick={onOpenSettings}
              className="btn btn-sm btn-circle btn-ghost text-base-content/60 hover:text-base-content hover:bg-base-content/10"
              title={t.engines.settingsTitle}
              aria-label={t.engines.settingsTitle}
            >
              <Settings className="w-4 h-4" />
            </button>

            {/* Theme Toggle */}
            <button
              onClick={toggleTheme}
              className="btn btn-sm btn-circle btn-ghost text-base-content/60 hover:text-base-content hover:bg-base-content/10"
              title={theme === "nord" ? t.header.darkMode : t.header.lightMode}
              aria-label={theme === "nord" ? t.header.darkMode : t.header.lightMode}
            >
              {theme === "nord" ? (
                <Moon className="w-4 h-4" />
              ) : (
                <Sun className="w-4 h-4" />
              )}
            </button>
          </div>

          {/* Mobile Clear Button (only shown on small screens if data exists) */}
          {data && (
            <button
              onClick={handleClear}
              disabled={loading}
              className="flex btn btn-sm btn-square btn-ghost text-error/80 hover:bg-error/10 hover:text-error md:hidden"
              title={t.header.clearTitle}
            >
              <Trash2 className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
