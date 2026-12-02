"use client";

import { useState } from "react";
import { useAnalytics } from "../../../components/admin/AnalyticsProvider";
import { Card, DataTable } from "../../../components/admin/Card";
import { HourlyChart } from "../../../components/admin/HourlyChart";
import { LoadingState } from "../../../components/admin/LoadingState";
import { RankedBars } from "../../../components/admin/RankedBars";
import { StatusBadge } from "../../../components/admin/StatusBadge";
import { formatCount, formatHour, formatPercent, formatRelative } from "../../../lib/format";
import type { FrequentQuestion } from "../../../lib/types";

export default function AnalyticsPage() {
  const { data, loading, days } = useAnalytics();
  const [query, setQuery] = useState("");

  if (!data) {
    return <LoadingState />;
  }

  const needle = query.trim().toLowerCase();
  const questions = needle
    ? data.top_questions.filter((item) => item.question.toLowerCase().includes(needle))
    : data.top_questions;
  const maxCount = Math.max(1, ...data.top_questions.map((item) => item.count));
  const totalTopics = data.topics.reduce((sum, topic) => sum + topic.count, 0);
  const peakHour = data.hourly.indexOf(Math.max(...data.hourly));

  return (
    <div className="space-y-4">
      <Card
        title="Most frequent questions"
        subtitle={`Ranked by how often they were asked in the last ${days} days`}
        dimmed={loading}
      >
        <label className="relative mb-4 block max-w-sm">
          <span className="sr-only">Filter questions</span>
          <SearchIcon />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Filter questions"
            className="w-full rounded-full border border-line bg-canvas py-2 pl-9 pr-4 text-sm outline-none transition-[border-color,box-shadow] placeholder:text-muted focus:border-[#d8d4c8] focus:bg-white focus:shadow-[0_4px_16px_rgba(28,25,21,0.06)]"
          />
        </label>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-ink-2">
                <th scope="col" className="w-10 py-2 font-medium">#</th>
                <th scope="col" className="py-2 font-medium">Question</th>
                <th scope="col" className="w-[28%] py-2 font-medium">Times asked</th>
                <th scope="col" className="py-2 font-medium">Answered</th>
                <th scope="col" className="py-2 text-right font-medium">Last asked</th>
              </tr>
            </thead>
            <tbody>
              {questions.map((item, index) => (
                <QuestionRow
                  key={item.question}
                  item={item}
                  rank={data.top_questions.indexOf(item) + 1}
                  max={maxCount}
                  delay={index * 40}
                />
              ))}
            </tbody>
          </table>
          {questions.length === 0 ? (
            <p className="animate-fade-in py-8 text-center text-sm text-muted">No questions match “{query}”.</p>
          ) : null}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card
          title="Knowledge gaps"
          subtitle="Questions the assistant couldn't back with a document"
          delay={80}
          dimmed={loading}
        >
          {data.unanswered_questions.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted">No gaps in this range.</p>
          ) : (
            <ul className="space-y-2">
              {data.unanswered_questions.slice(0, 6).map((item, index) => (
                <li
                  key={item.question}
                  className="flex animate-fade-up items-center justify-between gap-3 rounded-2xl border border-line px-3 py-2.5 transition-colors hover:bg-canvas"
                  style={{ animationDelay: `${120 + index * 50}ms` }}
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm text-ink">{item.question}</p>
                    <p className="mt-0.5 text-xs text-muted">
                      Answered {formatPercent(item.answered_rate)} of the time · {formatRelative(item.last_asked)}
                    </p>
                  </div>
                  <span className="tabular shrink-0 rounded-full bg-canvas px-2.5 py-1 text-xs font-medium text-ink">
                    {formatCount(item.count)} missed
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-xs leading-5 text-muted">
            Indexing documents that cover these topics should raise the answer rate.
          </p>
        </Card>

        <Card
          title="Topics"
          subtitle="Share of questions by subject"
          delay={140}
          dimmed={loading}
          table={
            <DataTable
              columns={[{ label: "Topic" }, { label: "Questions", align: "right" }, { label: "Share", align: "right" }]}
              rows={data.topics.map((topic) => [
                topic.topic,
                formatCount(topic.count),
                formatPercent(topic.count / Math.max(1, totalTopics)),
              ])}
            />
          }
        >
          <RankedBars
            unit="questions"
            rows={data.topics.map((topic) => ({
              label: topic.topic,
              value: topic.count,
              detail: formatPercent(topic.count / Math.max(1, totalTopics)),
            }))}
          />
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card
          title="Activity by hour"
          subtitle={`Busiest around ${formatHour(peakHour)}`}
          className="lg:col-span-2"
          delay={200}
          dimmed={loading}
          table={
            <DataTable
              columns={[{ label: "Hour" }, { label: "Questions", align: "right" }]}
              rows={data.hourly.map((value, hour) => [`${formatHour(hour)}–${formatHour((hour + 1) % 24)}`, formatCount(value)])}
            />
          }
        >
          <HourlyChart values={data.hourly} />
        </Card>

        <Card title="Most cited documents" subtitle="Sources used in answers" delay={260} dimmed={loading}>
          <RankedBars
            unit="citations"
            rows={data.top_sources.map((source) => ({ label: source.filename, value: source.citations }))}
          />
        </Card>
      </div>
    </div>
  );
}

function QuestionRow({ item, rank, max, delay }: { item: FrequentQuestion; rank: number; max: number; delay: number }) {
  const status = item.answered_rate >= 0.8 ? "good" : item.answered_rate >= 0.5 ? "warning" : "serious";

  return (
    <tr
      className="group animate-fade-in border-b border-line/60 transition-colors last:border-0 hover:bg-canvas"
      style={{ animationDelay: `${delay}ms` }}
    >
      <td className="tabular py-2.5 text-ink-2">{rank}</td>
      <td className="max-w-0 truncate py-2.5 pr-4 text-ink">{item.question}</td>
      <td className="py-2.5 pr-4">
        <div className="flex items-center gap-2">
          <div className="h-2.5 flex-1">
            <div
              className="h-full origin-left animate-grow-x rounded-r-[4px] bg-series-1"
              style={{ width: `${(item.count / max) * 100}%`, animationDelay: `${150 + delay}ms` }}
            />
          </div>
          <span className="tabular w-10 shrink-0 text-right text-xs font-medium">{formatCount(item.count)}</span>
        </div>
      </td>
      <td className="py-2.5 pr-4">
        <StatusBadge status={status} label={formatPercent(item.answered_rate)} />
      </td>
      <td className="tabular whitespace-nowrap py-2.5 text-right text-ink-2">{formatRelative(item.last_asked)}</td>
    </tr>
  );
}

function SearchIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
      className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted"
    >
      <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.4" />
      <path d="M10.5 10.5L13.5 13.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}
