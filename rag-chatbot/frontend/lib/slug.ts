/** "Acme Corp!" -> "acme-corp", the form company slugs take (lowercase words joined by single hyphens). */
export function slugify(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export const SLUG_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

/** Company chats live at /{slug}, so these top-level paths can't be company slugs. Keep in sync with the backend. */
export const RESERVED_SLUGS = new Set(["admin", "super-admin", "c", "api", "404", "500"]);
