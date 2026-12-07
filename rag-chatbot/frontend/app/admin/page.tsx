"use client";

import Link from "next/link";
import { useAnalytics } from "../../components/admin/AnalyticsProvider";
import { Card, DataTable, Legend } from "../../components/admin/Card";
import { DocumentsTile, KnowledgeCounts, UploadTile } from "../../components/admin/KnowledgeTiles";
import { LoadingState } from "../../components/admin/LoadingState";
import { RankedBars } from "../../components/admin/RankedBars";
import { StatTile } from "../../components/admin/StatTile";
import { StatusBadge } from "../../components/admin/StatusBadge";
import { TopicInsight } from "../../components/admin/TopicClusters";
import { TrendChart } from "../../components/admin/TrendChart";
import { formatCount, formatDuration, formatPercent, formatRelative, formatShortDate } from "../../lib/format";
import type { AnalyticsResponse } from "../../lib/types";

export default function OverviewPage() {
  const { data, loading, days } = useAnalytics();

  return (
    <div className="grid grid-cols-1 gap-3.5 min-[560px]:grid-cols-2 min-[900px]:grid-cols-4">
      {/* Live knowledge-base tiles (GET /index/documents). */}
      <KnowledgeCounts linkTo="/admin/knowledge" />
      <UploadTile className="min-[560px]:col-span-2" />

      {!data ? (
        <div className="col-span-full">
          <LoadingState />
        </div>
      ) : (
        <Activity data={data} loading={loading} days={days} />
      )}
    </div>
  );
}

function Activity({ data, loading, days }: { data: AnalyticsResponse; loading: boolean; days: number }) {
  const { summary, daily } = data;
  const answerRate = summary.total_questions ? summary.answered_questions / summary.total_questions : 0;
  const unanswered = summary.total_questions - summary.answered_questions;
  const dates = daily.map((day) => day.date);

  return (
    <>
      <TopicInsight report={data.topic_clusters} compact />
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

      <Card
        title="Questions per day"
        subtitle={`Last ${days} days`}
        className="col-span-full min-[900px]:col-span-2"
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

      <Card title="Top questions" subtitle="Most asked in this range" className="col-span-full min-[900px]:col-span-2" delay={280} dimmed={loading}>
        <RankedBars
          unit="asks"
          rows={data.top_questions.slice(0, 5).map((item) => ({ label: item.question, value: item.count }))}
        />
        <Link href="/admin/analytics" className="group mt-5 inline-flex items-center gap-1 text-sm font-semibold text-accent-text">
          Full analysis
          <span aria-hidden="true" className="transition-transform duration-200 group-hover:translate-x-1">
            →
          </span>
        </Link>
      </Card>

      <Card title="Recent questions" subtitle="Latest activity · open one to read its conversation" className="col-span-full min-[900px]:col-span-3" delay={340} dimmed={loading}>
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
                  className="animate-fade-in border-b border-line/60 transition-colors last:border-0 hover:bg-surface-2"
                  style={{ animationDelay: `${400 + index * 40}ms` }}
                >
                  <td className="max-w-0 truncate py-2.5 pr-4 text-ink">
                    {item.conversation_id ? (
                      <Link
                        href={`/admin/conversations?id=${encodeURIComponent(item.conversation_id)}`}
                        title="Open the full conversation"
                        className="underline-offset-4 hover:text-accent-text hover:underline"
                      >
                        {item.question}
                      </Link>
                    ) : (
                      item.question
                    )}
                  </td>
                  <td className="py-2.5 pr-4">
                    {item.answered ? (
                      <StatusBadge status="good" label="Answered" />
                    ) : (
                      <StatusBadge status="serious" label="No source" />
                    )}
                  </td>
                  <td className="tabular py-2.5 text-right text-ink-2">{formatDuration(item.response_ms)}</td>
                  <td className="tabular whitespace-nowrap py-2.5 pl-4 text-right text-ink-2">{formatRelative(item.asked_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <DocumentsTile className="col-span-full min-[900px]:col-span-1" limit={6} />
    </>
  );
}
