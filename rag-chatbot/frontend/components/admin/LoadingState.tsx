/** First-load placeholder only; refetches keep the previous render dimmed. */
export function LoadingState() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading analytics">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[0, 1, 2, 3].map((index) => (
          <div key={index} className="h-[118px] animate-pulse rounded-3xl border border-line bg-white" />
        ))}
      </div>
      <div className="h-80 animate-pulse rounded-3xl border border-line bg-white" />
    </div>
  );
}
