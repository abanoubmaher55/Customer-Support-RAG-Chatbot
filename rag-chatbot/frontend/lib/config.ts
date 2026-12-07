export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://localhost:8000";

// Temporary tenant selector for the demo UI. Replace with the authenticated user's
// company ID once the team adds login; never trust a client-supplied ID in production.
export const COMPANY_ID = process.env.NEXT_PUBLIC_COMPANY_ID?.trim() || "demo-company";
