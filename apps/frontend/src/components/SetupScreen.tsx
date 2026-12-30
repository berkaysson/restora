import { useState } from "react";
import { Download } from "lucide-react";
import type { OcrEngineStatusDTO, OcrSetupDTO } from "../api/types";
import { OcrActionService } from "../services/ocr-action.service";
import { useMessages, type Messages } from "../i18n";
import { LanguageSwitch } from "./header/LanguageSwitch";

/** The status stream looks once a second; until then the button stays busy. */
const STATUS_DELAY_MS = 1500;

interface SetupScreenProps {
  status: OcrEngineStatusDTO;
  setup: OcrSetupDTO;
}

/** What is happening once the user has agreed. */
const describeStep = (status: OcrEngineStatusDTO, t: Messages): string => {
  if (status.download === "models") return t.setup.downloadingModels;
  if (status.download !== "engine") return t.setup.preparing;
  // The archive is checked and unpacked after its last byte.
  return status.progress === 100
    ? t.setup.unpackingEngine
    : t.setup.downloadingEngine;
};

/** First start: asks before the OCR engine and models are downloaded, then shows how far it is. */
export const SetupScreen = ({ status, setup }: SetupScreenProps) => {
  const t = useMessages();
  const [isSending, setIsSending] = useState(false);

  const gigabytes = (bytes: number) =>
    (bytes / 1e9).toLocaleString(t.locale, {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
  const percent = Math.floor((100 * setup.done_bytes) / setup.total_bytes);
  const isWaiting = status.state === "setup_required";

  const approve = async () => {
    setIsSending(true);
    try {
      await OcrActionService.approveSetup();
      await new Promise((resolve) => setTimeout(resolve, STATUS_DELAY_MS));
    } catch {
      // Logged by the API client; the button works again.
    } finally {
      setIsSending(false);
    }
  };

  const facts = [
    [t.setup.downloadSize, t.setup.gigabytes(gigabytes(setup.total_bytes))],
    [t.setup.diskSpace, t.setup.gigabytes(gigabytes(setup.disk_bytes))],
    [t.setup.runsOn, setup.gpu ? t.setup.gpu : t.setup.cpu],
  ];

  return (
    <div className="flex items-center justify-center h-screen p-8 bg-base-200 text-base-content">
      <div className="fixed top-4 right-4">
        <LanguageSwitch />
      </div>
      <main className="w-full max-w-xl shadow-xl card bg-base-100">
        <div className="gap-4 card-body">
          <h1 className="text-2xl card-title">
            {isWaiting ? t.setup.title : t.setup.installing}
          </h1>
          {isWaiting ? (
            <>
              <p className="grow-0">{t.setup.intro}</p>
              <dl className="grid grid-cols-2 p-4 text-sm gap-y-2 rounded-box bg-base-200">
                {facts.map(([label, value]) => (
                  <div key={label} className="contents">
                    <dt className="text-base-content/70">{label}</dt>
                    <dd className="font-medium text-right">{value}</dd>
                  </div>
                ))}
              </dl>
              {setup.error && (
                <div role="alert" className="alert alert-error">
                  <div>
                    <p>{t.setup.errors[setup.error]}</p>
                    {setup.error_detail && (
                      <p className="mt-1 text-xs break-all opacity-70">
                        {setup.error_detail}
                      </p>
                    )}
                  </div>
                </div>
              )}
              {percent > 0 && (
                <p className="text-sm grow-0 text-base-content/70">
                  {t.setup.resumeHint(percent)}
                </p>
              )}
              <div className="justify-end card-actions">
                <button
                  className="btn btn-primary"
                  onClick={approve}
                  disabled={isSending}
                >
                  {isSending ? (
                    <span className="loading loading-spinner loading-sm" />
                  ) : (
                    <Download className="w-4 h-4" />
                  )}
                  {setup.error
                    ? t.setup.retry
                    : percent > 0
                      ? t.setup.resume
                      : t.setup.install}
                </button>
              </div>
            </>
          ) : (
            <>
              <div className="flex items-baseline justify-between">
                <span role="status">{describeStep(status, t)}</span>
                <span className="text-3xl font-bold tabular-nums">
                  {t.percent(percent)}
                </span>
              </div>
              <progress
                className="w-full progress progress-primary"
                value={percent}
                max={100}
              />
              <p className="text-sm grow-0 tabular-nums text-base-content/70">
                {t.setup.amount(
                  gigabytes(setup.done_bytes),
                  gigabytes(setup.total_bytes),
                )}
              </p>
              <p className="text-sm grow-0 text-base-content/70">
                {t.setup.keepOpen}
              </p>
            </>
          )}
        </div>
      </main>
    </div>
  );
};
