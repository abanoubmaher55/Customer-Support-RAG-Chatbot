"use client";

import type { ChatMessage } from "../../lib/chatHistory";
import type { Source } from "../../lib/types";
import { LogoMark } from "../Logo";

/** One question and its answer (or its pending/error state). */
export type ExchangeData = {
  question: ChatMessage;
  answer: ChatMessage | null;
  pending: boolean;
};

type ExchangeProps = {
  exchange: ExchangeData;
  onRetry?: () => void;
  onFeedback?: (value: "up" | "down") => void;
};

/** Earlier messages, and every message in list mode: question bubble, answer card, sources. */
export function ListExchange({ exchange, onRetry, onFeedback }: ExchangeProps) {
  const sources = exchange.answer?.sources ?? [];
  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex justify-end">
        <p className="max-w-[80%] origin-bottom-right animate-bubble-in whitespace-pre-wrap rounded-[22px] bg-surface-2 px-4 py-2.5 text-[15px] leading-6 text-ink">
          {exchange.question.content}
        </p>
      </div>
      <AnswerCard exchange={exchange} onRetry={onRetry} onFeedback={onFeedback} showQuestion={false} />
      {sources.length > 0 ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {sources.map((source, index) => (
            <SourceCard key={sourceKey(source, index)} source={source} index={index} delay={140 + index * 60} />
          ))}
        </div>
      ) : null}
    </div>
  );
}

// Corner slots for up to four sources on the map: top-left, top-right, bottom-left, bottom-right.
const SLOTS = [
  { cell: "min-[900px]:col-start-1 min-[900px]:row-start-1 min-[900px]:justify-self-start", line: "M50 50L17 18" },
  { cell: "min-[900px]:col-start-3 min-[900px]:row-start-1 min-[900px]:justify-self-end", line: "M50 50L83 18" },
  { cell: "min-[900px]:col-start-1 min-[900px]:row-start-3 min-[900px]:justify-self-start", line: "M50 50L18 84" },
  { cell: "min-[900px]:col-start-3 min-[900px]:row-start-3 min-[900px]:justify-self-end", line: "M50 50L82 84" },
];

/**
 * The latest answer in map mode: the answer card in the centre with its
 * sources in the corners, joined by lines. Below 900px it stacks like list mode.
 */
export function MapExchange({ exchange, onRetry, onFeedback }: ExchangeProps) {
  const sources = exchange.answer?.sources ?? [];
  const placed = sources.slice(0, SLOTS.length);
  const extra = sources.slice(SLOTS.length);

  return (
    <div className="relative">
      <svg
        aria-hidden="true"
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        className="pointer-events-none absolute inset-0 hidden h-full w-full min-[900px]:block"
      >
        <ellipse cx="50" cy="50" rx="46" ry="40" fill="none" stroke="var(--color-line)" vectorEffect="non-scaling-stroke" className="animate-fade-in" />
        <ellipse cx="50" cy="50" rx="31" ry="27" fill="none" stroke="var(--color-line)" vectorEffect="non-scaling-stroke" className="animate-fade-in [animation-delay:120ms]" />
        {placed.map((source, index) => (
          <path
            key={sourceKey(source, index)}
            d={SLOTS[index].line}
            stroke="var(--color-accent)"
            strokeWidth="1.5"
            vectorEffect="non-scaling-stroke"
            pathLength={1}
            strokeDasharray="1"
            className="animate-draw"
            style={{ animationDelay: `${250 + index * 90}ms` }}
          />
        ))}
      </svg>

      <div className="relative flex flex-col gap-3.5 min-[900px]:grid min-[900px]:min-h-[500px] min-[900px]:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)_minmax(0,1fr)] min-[900px]:grid-rows-[auto_auto_auto] min-[900px]:items-center min-[900px]:gap-7">
        <div className="min-[900px]:col-start-2 min-[900px]:row-start-2">
          <AnswerCard exchange={exchange} onRetry={onRetry} onFeedback={onFeedback} showQuestion />
        </div>

        {placed.length > 0 ? (
          <p className="hidden animate-fade-in text-center text-[13px] text-muted [animation-delay:400ms] min-[900px]:col-start-2 min-[900px]:row-start-1 min-[900px]:block">
            X marks the best answer
          </p>
        ) : null}

        {placed.map((source, index) => (
          <div key={sourceKey(source, index)} className={`flex ${SLOTS[index].cell}`}>
            <SourceCard source={source} index={index} delay={200 + index * 90} narrow />
          </div>
        ))}

        {extra.length > 0 ? (
          <div className="grid gap-3 sm:grid-cols-2 min-[900px]:col-span-3 min-[900px]:row-start-4">
            {extra.map((source, index) => (
              <SourceCard key={sourceKey(source, index + SLOTS.length)} source={source} index={index + SLOTS.length} delay={560} />
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function AnswerCard({
  exchange,
  onRetry,
  onFeedback,
  showQuestion,
}: ExchangeProps & { showQuestion: boolean }) {
  const { question, answer, pending } = exchange;
  const failed = answer?.isError === true;
  const sources = answer?.sources ?? [];
  const documents = new Set(sources.map((source) => source.filename)).size;

  return (
    <article
      aria-busy={pending}
      className={`flex animate-fade-up flex-col gap-3 rounded-[32px] border-[1.5px] bg-surface px-7 py-6 transition-colors duration-300 ${
        failed ? "border-danger" : pending ? "border-line" : "border-accent"
      }`}
    >
      {showQuestion ? (
        <>
          <h2 className="font-display text-[19px] font-bold leading-[1.3] text-ink">{question.content}</h2>
          <hr className="border-line" />
        </>
      ) : null}

      {pending ? (
        <div role="status" aria-label="Finding the best answer" className="flex items-start gap-4 py-1">
          <LogoMark size={34} thinking />
          <div className="flex-1 space-y-2.5 pt-1" aria-hidden="true">
            {["w-11/12", "w-full", "w-2/3"].map((width, index) => (
              <div
                key={width}
                className={`h-3 animate-shimmer rounded-full bg-surface-2 ${width}`}
                style={{ animationDelay: `${index * 150}ms` }}
              />
            ))}
          </div>
        </div>
      ) : failed ? (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3">
          <p className="flex items-start gap-2 text-[15px] leading-6 text-danger">
            <WarningIcon />
            {answer?.content}
          </p>
          {onRetry ? (
            <button
              type="button"
              onClick={onRetry}
              className="h-10 rounded-full border border-line bg-surface-2 px-4 text-sm font-semibold text-ink transition-colors hover:border-line-strong"
            >
              Retry
            </button>
          ) : null}
        </div>
      ) : answer ? (
        <>
          <p className="whitespace-pre-wrap text-base leading-[1.65] text-ink">
            {answer.content}
            {sources.length > 0 ? (
              <span className="whitespace-nowrap">
                {sources.map((_, index) => (
                  <Cite key={index} n={index + 1} />
                ))}
              </span>
            ) : null}
          </p>
          <div className="flex flex-wrap items-center gap-2 text-[13px] text-muted">
            <span className="mr-1">
              {documents > 0
                ? `Answered from ${documents} ${documents === 1 ? "document" : "documents"}`
                : "No document matched this question"}
            </span>
            {onFeedback ? (
              <span role="group" aria-label="Was this answer helpful?" className="flex gap-2">
                <FeedbackButton active={answer.feedback === "up"} onClick={() => onFeedback("up")}>
                  Helpful
                </FeedbackButton>
                <FeedbackButton active={answer.feedback === "down"} onClick={() => onFeedback("down")}>
                  Not quite
                </FeedbackButton>
              </span>
            ) : null}
          </div>
        </>
      ) : null}
    </article>
  );
}

function FeedbackButton({ active, onClick, children }: { active: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={`min-h-[34px] rounded-full border px-3 text-[13px] transition-colors ${
        active
          ? "border-ink bg-ink font-semibold text-bg"
          : "border-line bg-surface-2 text-ink-2 hover:border-line-strong hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

function Cite({ n }: { n: number }) {
  return (
    <span
      aria-label={`source ${n}`}
      className="ml-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-accent px-1.5 align-[2px] text-[11px] font-extrabold text-on-accent"
    >
      {n}
    </span>
  );
}

function SourceCard({ source, index, delay, narrow = false }: { source: Source; index: number; delay: number; narrow?: boolean }) {
  return (
    <article
      className={`flex w-full animate-fade-up flex-col gap-1.5 rounded-[22px] border border-line bg-surface px-[18px] py-4 transition-colors hover:border-line-strong ${
        narrow ? "min-[900px]:max-w-[270px]" : ""
      }`}
      style={{ animationDelay: `${delay}ms` }}
    >
      <span className="text-[11px] font-bold uppercase tracking-[0.14em] text-accent-text">
        Source {index + 1}
        {source.page !== null ? ` · p.${source.page}` : ""}
      </span>
      <span className="break-words text-sm font-semibold text-ink">{source.filename}</span>
      <span className="line-clamp-3 text-[13px] leading-normal text-muted">&ldquo;{source.snippet}&rdquo;</span>
    </article>
  );
}

function sourceKey(source: Source, index: number) {
  return `${source.filename}-${source.page ?? "x"}-${index}`;
}

function WarningIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="mt-1 shrink-0">
      <path d="M8 2.5l6 10.5H2L8 2.5z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
      <path d="M8 6.5v3M8 11.3v.2" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}
