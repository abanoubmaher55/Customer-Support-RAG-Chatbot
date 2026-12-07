export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://localhost:8000";

/** Where customers open a company's chat; admins copy links that start here. */
export const CLIENT_APP_URL =
  process.env.NEXT_PUBLIC_CLIENT_APP_URL?.replace(/\/+$/, "") || "http://localhost:3000";

/** The customer chat link for a company, e.g. http://localhost:3000/c/acme */
export function chatLinkFor(slug: string) {
  return `${CLIENT_APP_URL}/c/${slug}`;
}
