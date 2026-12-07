"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, getAnalytics } from "../../lib/api";
import { buildSampleAnalytics } from "../../lib/sampleAnalytics";
import type { AnalyticsResponse } from "../../lib/types";

export const RANGE_OPTIONS = [7, 30, 90] as const;
export type RangeDays = (typeof RANGE_OPTIONS)[number];

type AnalyticsState = {
  days: RangeDays;
  setDays: (days: RangeDays) => void;
  /** Last loaded data; kept on screen while a refetch runs. */
  data: AnalyticsResponse | null;
  /** "live" when the backend served it, "sample" when it is placeholder data. */
  source: "live" | "sample" | null;
  /** Why sample data is showing: the endpoint is missing, or the request failed. */
  sampleReason: string | null;
  loading: boolean;
  refresh: () => void;
};

const AnalyticsContext = createContext<AnalyticsState | null>(null);

export function AnalyticsProvider({ children }: { children: ReactNode }) {
  const [days, setDays] = useState<RangeDays>(30);
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [source, setSource] = useState<AnalyticsState["source"]>(null);
  const [sampleReason, setSampleReason] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);

    getAnalytics(days, controller.signal)
      .then((result) => {
        setData(result);
        setSource("live");
        setSampleReason(null);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        // Session expired and couldn't refresh: the admin is being signed out, so show nothing.
        if (error instanceof ApiError && error.status === 401) return;
        setData(buildSampleAnalytics(days));
        setSource("sample");
        setSampleReason(
          error instanceof ApiError && error.status === 404
            ? "The backend doesn't serve GET /admin/analytics."
            : `Live analytics couldn't load: ${error instanceof Error ? error.message : "unknown error"}`,
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [days, nonce]);

  const refresh = useCallback(() => setNonce((value) => value + 1), []);

  return (
    <AnalyticsContext.Provider value={{ days, setDays, data, source, sampleReason, loading, refresh }}>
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
