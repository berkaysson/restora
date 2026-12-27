import { useSyncExternalStore } from "react";
import { MESSAGES, type Messages } from "./messages";

export type { Messages };
export type Language = keyof typeof MESSAGES;

export const LANGUAGES = Object.keys(MESSAGES) as Language[];

const STORAGE_KEY = "language";
const listeners = new Set<() => void>();

const isLanguage = (value: string | null): value is Language =>
  LANGUAGES.some((known) => known === value);

const saved = localStorage.getItem(STORAGE_KEY);
let language: Language = isLanguage(saved) ? saved : "en";
document.documentElement.lang = language;

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

/** Switches the interface to a language and remembers it for the next start. */
export const setLanguage = (next: Language): void => {
  language = next;
  localStorage.setItem(STORAGE_KEY, next);
  document.documentElement.lang = next;
  listeners.forEach((listener) => listener());
};

/** The chosen language; the component re-renders when it changes. */
export const useLanguage = (): Language =>
  useSyncExternalStore(subscribe, () => language);

/** Texts for a component; it re-renders when the language changes. */
export const useMessages = (): Messages => MESSAGES[useLanguage()];

/**
 * Texts in the language chosen right now, for callbacks. Work such as OCR can
 * outlast a language change, so read them when they are shown, not before.
 */
export const currentMessages = (): Messages => MESSAGES[language];
