import { useSyncExternalStore } from "react";
import { Check, CloudAlert, LoaderCircle } from "lucide-react";
import { EditsService } from "../../../services/edits.service";
import { useMessages } from "../../../i18n";

/** Tells whether the user's edits have reached the backend. */
export const SaveStatus = () => {
  const t = useMessages();
  const status = useSyncExternalStore(EditsService.subscribe, EditsService.getStatus);

  if (status === "failed") {
    return (
      <span role="alert" className="gap-1 badge badge-error badge-sm" title={t.editor.saveFailedHint}>
        <CloudAlert size={12} />
        {t.editor.saveFailed}
      </span>
    );
  }
  return (
    <span className="flex items-center gap-1 text-xs text-base-content/60">
      {status === "saving" ? (
        <LoaderCircle size={12} className="animate-spin" />
      ) : (
        <Check size={12} />
      )}
      {status === "saving" ? t.editor.saving : t.editor.saved}
    </span>
  );
};
