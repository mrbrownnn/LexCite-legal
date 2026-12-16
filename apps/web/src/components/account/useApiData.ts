"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError, errorMessage } from "@/lib/api";

/** Tải dữ liệu GET đơn giản kèm trạng thái lỗi/tải lại. */
export function useApiData<T>(path: string | null, query?: Record<string, string | number | undefined>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | Error | null>(null);
  const [version, setVersion] = useState(0);
  const qs = JSON.stringify(query ?? {});

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    api
      .get<T>(path, { query: JSON.parse(qs) })
      .then((d) => {
        if (cancelled) return;
        setData(d);
        setError(null);
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e : new Error(errorMessage(e)));
      });
    return () => {
      cancelled = true;
    };
  }, [path, qs, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { data, setData, error, reload, loading: data === null && error === null };
}
