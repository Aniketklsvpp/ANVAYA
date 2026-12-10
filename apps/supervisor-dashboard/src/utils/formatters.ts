export type SupportedUiLanguage = "en" | "hi" | "kn" | "hinglish" | "kanglish";

const LANGUAGE_LABELS: Record<string, string> = {
  en: "English",
  hi: "हिन्दी (Hindi)",
  kn: "ಕನ್ನಡ (Kannada)",
  hinglish: "Hinglish",
  kanglish: "Kanglish",
};

export function formatLanguageLabel(code: string | undefined | null): string {
  if (!code) return "English";
  return LANGUAGE_LABELS[code.trim().toLowerCase()] ?? code;
}

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function formatShortId(raw: string | undefined | null, fallback = "—"): string {
  if (!raw) return fallback;
  const trimmed = raw.trim();
  if (UUID_PATTERN.test(trimmed)) {
    return `${trimmed.slice(0, 8)}…`;
  }
  return trimmed;
}

export function formatTimestampLabel(raw: string | undefined | null): string {
  if (!raw) return "—";
  const trimmed = raw.trim();
  if (/^\d{2}:\d{2}(:\d{2})?$/.test(trimmed)) {
    return trimmed;
  }
  const parsed = Date.parse(trimmed);
  if (Number.isNaN(parsed)) {
    return trimmed;
  }
  return new Date(parsed).toLocaleString([], {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatStageLabel(stage: string): string {
  return stage.replace(/_/g, " ");
}
