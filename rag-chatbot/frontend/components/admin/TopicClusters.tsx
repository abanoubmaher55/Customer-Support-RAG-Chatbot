"use client";

import Link from "next/link";
import { useMemo, useState, type PointerEvent } from "react";
import { formatCount, formatPercent } from "../../lib/format";
import type { TopicCluster, TopicClusterReport, TopicPoint } from "../../lib/types";
import { useElementWidth } from "../../lib/useElementWidth";
import { Card, DataTable } from "./Card";
import { StatusBadge } from "./StatusBadge";

/* ------------------------------------------------------------------ headline */

/** "34% of customer questions this week are about Shipping delays" as the page's lead. */
export function TopicInsight({ report, compact = false }: { report: TopicClusterReport | undefined; compact?: boolean }) {
  const top = report?.topics[0];
  if (!report || report.status !== "ok" || !top || !report.insight) return null;
  const delta = top.previous_share === null ? null : Math.round((top.share - top.previous_share) * 100);

  return (
    <section
      aria-label="Top question topic"
      className="col-span-full flex animate-fade-up flex-wrap items-center gap-x-6 gap-y-4 rounded-[28px] border-[1.5px] border-accent bg-surface px-[22px] py-5"
    >
      <span className="tabular font-display text-[46px] font-extrabold leading-none text-ink">
        {Math.round(top.share * 100)}
        <span className="text-accent">%</span>
      </span>
      <div className="min-w-0 flex-1 basis-64">
        <p className="text-xs font-semibold uppercase tracking-[0.14em] text-accent-text">Most common topic</p>
        <p className="mt-1 text-[15px] leading-6 text-ink">{report.insight}</p>
        {delta !== null && Math.abs(delta) >= 1 ? (
          <p className="mt-1 flex items-center gap-1.5 text-[13px] text-muted">
            <TrendGlyph delta={delta} />
            {Math.abs(delta)} {Math.abs(delta) === 1 ? "point" : "points"} {delta > 0 ? "more" : "less"} than the previous period
          </p>
        ) : null}
      </div>
      {compact ? (
        <Link
          href="/admin/analytics"
          className="group inline-flex h-10 items-center gap-1 rounded-full border border-line px-4 text-[13px] font-semibold text-ink transition-colors hover:border-accent"
        >
          Explore topics
          <span aria-hidden="true" className="transition-transform duration-200 group-hover:translate-x-1">
            →
          </span>
        </Link>
      ) : null}
    </section>
  );
}

/* ------------------------------------------------------------------ main card */

export function TopicClustersCard({ report, dimmed }: { report: TopicClusterReport | undefined; dimmed: boolean }) {
  const [selected, setSelected] = useState(0);

  if (!report || report.status !== "ok" || report.topics.length === 0) {
    return (
      <Card title="Discovered topics" subtitle="Grouped automatically by meaning" dimmed={dimmed}>
        <EmptyTopics report={report} />
      </Card>
    );
  }

  const topic = report.topics.find((item) => item.id === selected) ?? report.topics[0];

  return (
    <Card
      title="Discovered topics"
      subtitle={`${report.topics.length} recurring problems found in ${formatCount(report.embedded_count)} questions`}
      dimmed={dimmed}
      table={
        <DataTable
          columns={[
            { label: "Topic" },
            { label: "Questions", align: "right" },
            { label: "Share", align: "right" },
            { label: "Previous", align: "right" },
            { label: "Answered", align: "right" },
          ]}
          rows={report.topics.map((item) => [
            item.label,
            formatCount(item.count),
            formatPercent(item.share),
            item.previous_share === null ? "–" : formatPercent(item.previous_share),
            formatPercent(item.answered_rate),
          ])}
        />
      }
    >
      <div className="grid gap-6 min-[1000px]:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <TopicMap report={report} selected={topic.id} onSelect={setSelected} />
        <div className="flex min-w-0 flex-col gap-5">
          <TopicList topics={report.topics} selected={topic.id} onSelect={setSelected} />
          <TopicDetail key={topic.id} topic={topic} />
        </div>
      </div>
      <MethodNote report={report} />
    </Card>
  );
}

/* ------------------------------------------------------------------ map */

const MAP_HEIGHT = 340;
const PAD = 18;
const MAX_MAP_LABELS = 8;

function TopicMap({
  report,
  selected,
  onSelect,
}: {
  report: TopicClusterReport;
  selected: number;
  onSelect: (id: number) => void;
}) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<TopicPoint | null>(null);
  const innerW = Math.max(0, width - PAD * 2);
  const innerH = MAP_HEIGHT - PAD * 2;
  const px = (point: { x: number }) => PAD + point.x * innerW;
  const py = (point: { y: number }) => PAD + point.y * innerH;
  const labelFor = useMemo(() => new Map(report.topics.map((topic) => [topic.id, topic.label])), [report.topics]);

  // Selected topic draws last so its marks sit on top.
  const ordered = useMemo(
    () => [...report.points].sort((a, b) => Number(a.topic_id === selected) - Number(b.topic_id === selected)),
    [report.points, selected],
  );
  const labels = placeLabels(report.topics.slice(0, MAX_MAP_LABELS), px, py, width);

  function onPointerMove(event: PointerEvent<SVGRectElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - rect.left + PAD;
    const y = event.clientY - rect.top + PAD;
    let best: TopicPoint | null = null;
    let bestDistance = 14 * 14; // hit radius bigger than the mark
    for (const point of report.points) {
      const dx = px(point) - x;
      const dy = py(point) - y;
      const distance = dx * dx + dy * dy;
      if (distance < bestDistance) {
        best = point;
        bestDistance = distance;
      }
    }
    setHover(best);
  }

  return (
    <div ref={ref} className="relative w-full select-none">
      <svg
        width={width}
        height={MAP_HEIGHT}
        role="img"
        aria-label={`Map of ${report.points.length} questions grouped into ${report.topics.length} topics. Similar questions sit close together.`}
        className="block rounded-[22px] bg-bg"
      >
        {ordered.map((point, index) => {
          const isSelected = point.topic_id === selected;
          const isNoise = point.topic_id < 0;
          return (
            <circle
              key={index}
              cx={px(point)}
              cy={py(point)}
              r={isSelected ? 4.5 : 3}
              fill={isNoise ? "none" : isSelected ? "var(--color-accent)" : "var(--color-muted)"}
              fillOpacity={isSelected ? 1 : 0.4}
              stroke={isNoise ? "var(--color-muted)" : isSelected ? "var(--color-surface)" : "none"}
              strokeOpacity={isNoise ? 0.5 : 1}
              strokeWidth={isSelected ? 1.5 : 1}
              className="transition-[r,fill] duration-200"
            />
          );
        })}
        {hover ? (
          <circle cx={px(hover)} cy={py(hover)} r="7" fill="none" stroke="var(--color-ink)" strokeWidth="1.5" pointerEvents="none" />
        ) : null}
        <rect
          x={PAD}
          y={PAD}
          width={innerW}
          height={innerH}
          fill="transparent"
          onPointerMove={onPointerMove}
          onPointerLeave={() => setHover(null)}
          onClick={() => hover && hover.topic_id >= 0 && onSelect(hover.topic_id)}
          className={hover && hover.topic_id >= 0 ? "cursor-pointer" : undefined}
        />
      </svg>

      {/* Direct labels at topic centres: identity never rests on colour alone. */}
      {labels.map(({ topic, left, top }) => (
        <button
          key={topic.id}
          type="button"
          onClick={() => onSelect(topic.id)}
          aria-pressed={topic.id === selected}
          className={`absolute max-w-[46%] -translate-x-1/2 -translate-y-1/2 truncate rounded-full border px-2.5 py-1 text-xs font-semibold transition-colors duration-200 ${
            topic.id === selected
              ? "z-10 border-ink bg-ink text-bg"
              : "border-line bg-surface text-ink hover:border-accent"
          }`}
          style={{ left, top }}
        >
          {topic.label}
        </button>
      ))}

      {hover ? (
        <div
          className="pointer-events-none absolute z-20 max-w-64 rounded-xl border border-line bg-surface px-3 py-2 text-xs shadow-[0_8px_24px_rgb(0_0_0/0.16)]"
          style={{
            left: Math.min(Math.max(px(hover), 8), Math.max(8, width - 264)),
            top: py(hover) > MAP_HEIGHT / 2 ? py(hover) - 76 : py(hover) + 14,
          }}
        >
          <p className="line-clamp-2 text-ink">&ldquo;{hover.question}&rdquo;</p>
          <p className="mt-1 text-muted">{hover.topic_id >= 0 ? labelFor.get(hover.topic_id) : "No clear topic"}</p>
        </div>
      ) : null}

      <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-accent" /> Selected topic
        </span>
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="h-2 w-2 rounded-full bg-muted/40" /> Other topics
        </span>
        {report.noise_count > 0 ? (
          <span className="flex items-center gap-1.5">
            <span aria-hidden="true" className="h-2 w-2 rounded-full border border-muted/60" /> No clear topic
          </span>
        ) : null}
        <span className="ml-auto">Closer dots = similar questions</span>
      </p>
    </div>
  );
}

/** Nudge centre labels apart so they don't stack (greedy, top to bottom). */
function placeLabels(
  topics: TopicCluster[],
  px: (point: { x: number }) => number,
  py: (point: { y: number }) => number,
  width: number,
) {
  const placed: { topic: TopicCluster; left: number; top: number }[] = [];
  const sorted = [...topics].sort((a, b) => a.centroid.y - b.centroid.y);
  for (const topic of sorted) {
    const left = Math.min(Math.max(px(topic.centroid), 70), Math.max(70, width - 70));
    let top = Math.min(Math.max(py(topic.centroid), 14), MAP_HEIGHT - 14);
    for (const other of placed) {
      if (Math.abs(other.left - left) < 130 && Math.abs(other.top - top) < 26) {
        top = Math.min(other.top + 26, MAP_HEIGHT - 14);
      }
    }
    placed.push({ topic, left, top });
  }
  return placed;
}

/* ------------------------------------------------------------------ list + detail */

function TopicList({ topics, selected, onSelect }: { topics: TopicCluster[]; selected: number; onSelect: (id: number) => void }) {
  const max = Math.max(...topics.map((topic) => topic.share), 0.01);
  return (
    <ol className="space-y-1" aria-label="Topics by share of questions">
      {topics.map((topic, index) => {
        const active = topic.id === selected;
        const delta = topic.previous_share === null ? null : Math.round((topic.share - topic.previous_share) * 100);
        return (
          <li key={topic.id} className="animate-fade-up" style={{ animationDelay: `${index * 40}ms` }}>
            <button
              type="button"
              onClick={() => onSelect(topic.id)}
              aria-pressed={active}
              className={`w-full rounded-2xl px-3 py-2.5 text-left transition-colors duration-200 ${
                active ? "bg-surface-2" : "hover:bg-surface-2/60"
              }`}
            >
              <span className="flex items-baseline justify-between gap-3 text-sm">
                <span className={`min-w-0 truncate ${active ? "font-semibold text-ink" : "text-ink"}`}>{topic.label}</span>
                <span className="tabular flex shrink-0 items-center gap-2 text-xs text-muted">
                  {delta !== null && Math.abs(delta) >= 1 ? (
                    <span className="flex items-center gap-0.5" title="Change in share vs the previous period">
                      <TrendGlyph delta={delta} />
                      {Math.abs(delta)} pts
                    </span>
                  ) : null}
                  <span>{formatCount(topic.count)}</span>
                </span>
              </span>
              <span className="mt-1.5 flex items-center gap-2">
                <span className="h-2 flex-1">
                  <span
                    className={`block h-full origin-left animate-grow-x rounded-r-[4px] transition-colors duration-200 ${
                      active ? "bg-accent" : "bg-line-strong"
                    }`}
                    style={{ width: `${Math.max((topic.share / max) * 100, 1)}%`, animationDelay: `${120 + index * 40}ms` }}
                  />
                </span>
                <span className="tabular w-10 shrink-0 text-right text-xs font-semibold text-ink">{formatPercent(topic.share)}</span>
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

function TopicDetail({ topic }: { topic: TopicCluster }) {
  const status = topic.answered_rate >= 0.8 ? "good" : topic.answered_rate >= 0.5 ? "warning" : "serious";
  return (
    <div className="animate-fade-in rounded-[22px] border border-line px-4 py-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-display text-[15px] font-bold text-ink">{topic.label}</h3>
        <StatusBadge status={status} label={`${formatPercent(topic.answered_rate)} answered from documents`} />
      </div>
      <ul className="mt-2.5 space-y-1.5" aria-label="Example questions">
        {topic.examples.map((example) => (
          <li key={example} className="text-[13px] leading-5 text-ink-2">
            &ldquo;{example}&rdquo;
          </li>
        ))}
      </ul>
      {topic.keywords.length > 0 ? (
        <p className="mt-3 flex flex-wrap gap-1.5" aria-label="Keywords">
          {topic.keywords.map((keyword) => (
            <span key={keyword} className="rounded-full bg-surface-2 px-2.5 py-0.5 text-xs text-ink-2">
              {keyword}
            </span>
          ))}
        </p>
      ) : null}
      {topic.answered_rate < 0.5 ? (
        <p className="mt-3 text-xs leading-5 text-muted">
          Most of these went unanswered. Adding a document that covers this topic should help.
        </p>
      ) : null}
    </div>
  );
}

function MethodNote({ report }: { report: TopicClusterReport }) {
  const method =
    report.method === "hdbscan"
      ? `UMAP (cosine, ${report.params.umap_n_components ?? 5}-D) → HDBSCAN`
      : `UMAP → K-Means (k = ${report.params.kmeans_k ?? report.topics.length}; ${String(report.params.fallback_reason ?? "HDBSCAN found too few topics").toLowerCase()})`;
  const labels = { llm: "named by Gemini", mixed: "partly named by Gemini", keywords: "named from keywords" }[report.label_source];
  return (
    <p className="mt-5 border-t border-line pt-3 text-xs leading-5 text-muted">
      {method} · {report.topics.length} topics, {labels}
      {report.noise_count > 0 ? ` · ${formatCount(report.noise_count)} questions without a clear topic` : ""}
      {report.embedded_count < report.question_count
        ? ` · ${formatCount(report.question_count - report.embedded_count)} not embedded yet`
        : ""}
    </p>
  );
}

function EmptyTopics({ report }: { report: TopicClusterReport | undefined }) {
  const message =
    report?.message ??
    (report ? "No topics found in this range." : "Topic clustering isn't available from this backend yet.");
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-10 text-center">
      <span aria-hidden="true" className="text-accent">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6">
          <circle cx="7" cy="8" r="2.5" />
          <circle cx="16.5" cy="7" r="2" />
          <circle cx="12" cy="16" r="3" />
        </svg>
      </span>
      <p className="max-w-md text-sm text-ink-2">{message}</p>
      {report?.status === "not_enough_data" ? (
        <p className="max-w-md text-xs text-muted">
          Topics are found automatically as customers ask questions. To try it now, run{" "}
          <code className="rounded bg-surface-2 px-1 py-0.5">python -m scripts.seed_demo_questions</code> in the backend.
        </p>
      ) : null}
    </div>
  );
}

function TrendGlyph({ delta }: { delta: number }) {
  return (
    <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" className={delta > 0 ? "text-accent-text" : "text-muted"}>
      <path d={delta > 0 ? "M5 1.5L9 8H1z" : "M5 8.5L1 2h8z"} fill="currentColor" />
    </svg>
  );
}
