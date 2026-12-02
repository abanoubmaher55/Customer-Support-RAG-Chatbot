"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { getAnalytics, getIndexStatus } from "../../lib/api";
import { buildSampleAnalytics } from "../../lib/sampleAnalytics";
import type { AnalyticsResponse, IndexStatusResponse } from "../../lib/types";

export const RANGE_OPTIONS = [7, 30, 90] as const;
export type RangeDays = (typeof RANGE_OPTIONS)[number];

type AnalyticsState = {
  days: RangeDays;
  setDays: (days: RangeDays) => void;
  /** Last loaded data; kept on screen while a refetch runs. */
  data: AnalyticsResponse | null;
  /** "live" when the backend served it, "sample" when it is placeholder data. */
  source: "live" | "sample" | null;
  loading: boolean;
  indexStatus: IndexStatusResponse | null;
  refresh: () => void;
};

const AnalyticsContext = createContext<AnalyticsState | null>(null);

export function AnalyticsProvider({ children }: { children: ReactNode }) {
  const [days, setDays] = useState<RangeDays>(30);
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [source, setSource] = useState<AnalyticsState["source"]>(null);
  const [loading, setLoading] = useState(true);
  const [indexStatus, setIndexStatus] = useState<IndexStatusResponse | null>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);

    getAnalytics(days, controller.signal)
      .then((result) => {
        setData(result);
        setSource("live");
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setData(buildSampleAnalytics(days));
        setSource("sample");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    getIndexStatus(controller.signal)
      .then(setIndexStatus)
      .catch(() => {
        if (!controller.signal.aborted) setIndexStatus(null);
      });

    return () => controller.abort();
  }, [days, nonce]);

  const refresh = useCallback(() => setNonce((value) => value + 1), []);

  return (
    <AnalyticsContext.Provider
      value={{ days, setDays, data, source, loading, indexStatus, refresh }}
    >
      {children}
    </AnalyticsContext.Provider>
  );
}

export function useAnalytics() {
  const value = useContext(AnalyticsContext);
  if (!value) {
    throw new Error("useAnalytics must be used inside <AnalyticsProvider>.");
  }
  return value;
}
