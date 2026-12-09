import { Loading } from "../Loading";

/** First-load placeholder only; refetches keep the previous render dimmed. */
export function LoadingState() {
  return (
    <div className="rounded-[28px] border border-line bg-surface">
      <Loading label="Loading analytics…" className="min-h-[420px]" />
    </div>
  );
}
