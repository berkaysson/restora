import { LANGUAGES, setLanguage, useLanguage, useMessages } from "../../i18n";

/** Chooses the language of the interface. */
export const LanguageSwitch = () => {
  const t = useMessages();
  const language = useLanguage();

  return (
    <div role="group" aria-label={t.header.language} className="join">
      {LANGUAGES.map((option) => (
        <button
          key={option}
          onClick={() => setLanguage(option)}
          className={`join-item btn btn-xs uppercase ${
            option === language ? "btn-primary" : "btn-ghost"
          }`}
          lang={option}
          title={{ en: "English", tr: "Türkçe" }[option]}
          aria-pressed={option === language}
        >
          {option}
        </button>
      ))}
    </div>
  );
};
