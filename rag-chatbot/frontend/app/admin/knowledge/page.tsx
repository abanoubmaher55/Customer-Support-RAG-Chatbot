import { DocumentsTile, KnowledgeCounts, ResetTile, UploadTile } from "../../../components/admin/KnowledgeTiles";

export default function KnowledgePage() {
  return (
    <div className="grid grid-cols-1 gap-3.5 min-[560px]:grid-cols-2 min-[900px]:grid-cols-4">
      <KnowledgeCounts />
      <UploadTile className="min-[900px]:col-span-3" />
      <DocumentsTile className="col-span-full" />
      <div className="col-span-full">
        <ResetTile />
      </div>
    </div>
  );
}
