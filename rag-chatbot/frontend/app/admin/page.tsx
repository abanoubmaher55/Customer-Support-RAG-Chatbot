"use client";

import Link from "next/link";
import { useAnalytics } from "../../components/admin/AnalyticsProvider";
import { Card, DataTable, Legend } from "../../components/admin/Card";
import { LoadingState } from "../../components/admin/LoadingState";
import { RankedBars } from "../../components/admin/RankedBars";
import { StatTile } from "../../components/admin/StatTile";
import { StatusBadge } from "../../components/admin/StatusBadge";
import { TrendChart } from "../../components/admin/TrendChart";
import {
  formatCount,
  formatDuration,
  formatPercent,
  formatRelative,
  formatShortDate,
} from "../../lib/format";

export default function DashboardPage() {
  const { data, loading, days, indexStatus } = useAnalytics();

  if (!data) {
    return <LoadingState />;
  }

  const { summary, daily } = data;
  const answerRate = summary.total_questions ? summary.answered_questions / summary.total_questions : 0;
  const unanswered = summary.total_questions - summary.answered_questions;
  const dates = daily.map((day) => day.date);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile
          label="Questions asked"
          value={formatCount(summary.total_questions)}
          note={`Last ${days} days`}
          trend={daily.slice(-14).map((day) => day.questions)}
          dimmed={loading}
        />
        <StatTile
          label="Conversations"
          value={formatCount(summary.total_conversations)}
          note={`${(summary.total_questions / Math.max(1, summary.total_conversations)).toFixed(1)} questions each`}
          delay={60}
          dimmed={loading}
        />
        <StatTile
          label="Answer rate"
          value={formatPercent(answerRate)}
          note={`${formatCount(unanswered)} without a source`}
          delay={120}
          dimmed={loading}
        />
        <StatTile
          label="Avg. response time"
          value={formatDuration(summary.avg_response_ms)}
          note="Retrieval + generation"
          delay={180}
          dimmed={loading}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card
          title="Questions per day"
          subtitle={`Last ${days} days`}
          className="lg:col-span-2"
          delay={220}
          dimmed={loading}
          legend={
            <Legend
              items={[
                { label: "Questions", color: "var(--color-series-1)" },
                { label: "Unanswered", color: "var(--color-series-2)" },
              ]}
            />
          }
          table={
            <DataTable
              columns={[{ label: "Date" }, { label: "Questions", align: "right" }, { label: "Unanswered", align: "right" }]}
              rows={[...daily].reverse().map((day) => [formatShortDate(day.date), formatCount(day.questions), formatCount(day.unanswered)])}
            />
          }
        >
          <TrendChart
            dates={dates}
            series={[
              { key: "questions", label: "Questions", color: "var(--color-series-1)", values: daily.map((d) => d.questions), area: true },
              { key: "unanswered", label: "Unanswered", color: "var(--color-series-2)", values: daily.map((d) => d.unanswered) },
            ]}
          />
        </Card>

        <Card title="Knowledge base" subtitle="Indexed content" delay={280} dimmed={loading}>
          <dl className="grid grid-cols-2 gap-3">
            <div className="rounded-2xl bg-canvas p-3">
              <dt className="text-xs text-ink-2">Documents</dt>
              <dd className="mt-1 text-2xl font-semibold tracking-tight">
                {indexStatus ? formatCount(indexStatus.total_documents) : "—"}
              </dd>
            </div>
            <div className="rounded-2xl bg-canvas p-3">
              <dt className="text-xs text-ink-2">Chunks</dt>
              <dd className="mt-1 text-2xl font-semibold tracking-tight">
                {indexStatus ? formatCount(indexStatus.total_chunks) : "—"}
              </dd>
            </div>
          </dl>
          {!indexStatus ? (
            <p className="mt-2 text-xs text-muted">
              <code>GET /index/status</code> isn&apos;t available yet.
            </p>
          ) : null}
          <h3 className="mb-3 mt-5 text-xs font-medium text-ink-2">Most cited documents</h3>
          <RankedBars
            unit="citations"
            rows={data.top_sources.slice(0, 4).map((source) => ({ label: source.filename, value: source.citations }))}
          />
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Top questions" subtitle="Most asked in this range" delay={340} dimmed={loading}>
          <RankedBars
            unit="asks"
            rows={data.top_questions.slice(0, 5).map((item) => ({ label: item.question, value: item.count }))}
          />
          <Link
            href="/admin/analytics"
            className="group mt-5 inline-flex items-center gap-1 text-sm font-medium text-ink"
          >
            Full analysis
            <span aria-hidden="true" className="transition-transform duration-200 group-hover:translate-x-1">
              →
            </span>
          </Link>
        </Card>

        <Card title="Recent questions" subtitle="Latest activity" className="lg:col-span-2" delay={400} dimmed={loading}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs text-ink-2">
                  <th scope="col" className="py-2 font-medium">Question</th>
                  <th scope="col" className="py-2 font-medium">Result</th>
                  <th scope="col" className="py-2 text-right font-medium">Response</th>
                  <th scope="col" className="py-2 text-right font-medium">When</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_questions.map((item, index) => (
                  <tr
                    key={`${item.asked_at}-${index}`}
                    className="animate-fade-in border-b border-line/60 transition-colors last:border-0 hover:bg-canvas"
                    style={{ animationDelay: `${450 + index * 40}ms` }}
                  >
                    <td className="max-w-0 truncate py-2.5 pr-4 text-ink">{item.question}</td>
                    <td className="py-2.5 pr-4">
                      {item.answered ? (
                        <StatusBadge status="good" label="Answered" />
                      ) : (
                        <StatusBadge status="serious" label="No source" />
                      )}
                    </td>
                    <td className="tabular py-2.5 text-right text-ink-2">{formatDuration(item.response_ms)}</td>
                    <td className="tabular whitespace-nowrap py-2.5 pl-4 text-right text-ink-2">
                      {formatRelative(item.asked_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
