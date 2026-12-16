"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Thông báo ngắn ở cuối màn hình, đọc được bởi trình đọc màn hình (aria-live). */
export function useToast() {
  const [msg, setMsg] = useState<string | null>(null);
  const t = useRef<ReturnType<typeof setTimeout> | null>(null);
  const show = useCallback((m: string) => {
    setMsg(m);
    if (t.current) clearTimeout(t.current);
    t.current = setTimeout(() => setMsg(null), 3500);
  }, []);
  useEffect(() => () => {
    if (t.current) clearTimeout(t.current);
  }, []);
  const node = (
    <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-24 z-50 flex justify-center px-4">
      {msg && (
        <div className="pointer-events-auto rounded-lg bg-fg px-4 py-2 text-sm text-surface shadow-lg">{msg}</div>
      )}
    </div>
  );
  return { show, node };
}
