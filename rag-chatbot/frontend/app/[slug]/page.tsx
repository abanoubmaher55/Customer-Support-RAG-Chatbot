import { notFound } from "next/navigation";
import { CompanyChat } from "../../components/CompanyChat";
import { RESERVED_SLUGS, SLUG_PATTERN } from "../../lib/slug";

export default async function CompanyChatPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  // Slugs are lowercase on the server, so /Acme opens the same chat as /acme.
  const normalized = slug.toLowerCase();
  // Top-level paths are shared with the app's own routes; those are never company chats.
  if (!SLUG_PATTERN.test(normalized) || RESERVED_SLUGS.has(normalized)) notFound();
  return <CompanyChat slug={normalized} />;
}
