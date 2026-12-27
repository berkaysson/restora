import { useMessages } from "../i18n";

interface StartupScreenProps {
  /** Why the backend could not start; unset while it is still starting. */
  error?: string;
}

/** Shown in the desktop app until the backend is ready. */
export const StartupScreen = ({ error }: StartupScreenProps) => {
  const t = useMessages();
  return (
    <div className="flex flex-col items-center justify-center h-screen gap-4 p-8 text-center bg-base-100 text-base-content">
      {error ? (
        <div role="alert" className="max-w-lg alert alert-error">
          <div>
            <h1 className="font-bold">{t.startup.failed}</h1>
            <p className="text-sm">
              {t.startup.failedHint}
            </p>
            <p className="mt-2 text-xs break-all opacity-70">{error}</p>
          </div>
        </div>
      ) : (
        <>
          <span className="loading loading-spinner loading-lg text-primary"></span>
          <h1 className="text-lg font-semibold">{t.startup.starting}</h1>
          <p className="text-sm text-base-content/60">
            {t.startup.startingHint}
          </p>
        </>
      )}
    </div>
  );
};
