import { CompanyChat } from "../../../components/CompanyChat";

export default async function CompanyChatPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  // Slugs are lowercase on the server, so /c/Acme opens the same chat as /c/acme.
  return <CompanyChat slug={slug.toLowerCase()} />;
}
