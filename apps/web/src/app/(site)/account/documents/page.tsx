"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { FileUp, FileText, Trash2 } from "lucide-react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { PrivateDocument } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { formatDate } from "@/lib/format";

const ACCEPT = [".txt", ".md", ".html", ".htm", ".pdf", ".docx"];
const MAX_BYTES = 10 * 1024 * 1024;

export default function DocumentsPage() {
  const { me } = useAuth();
  const { data, error, setData } = useApiData<PrivateDocument[]>("/documents");
  const [drag, setDrag] = useState(false);
  const [uploading, setUploading] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error" | "warning"; text: React.ReactNode } | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const limit = me?.entitlements.private_docs ?? 0;
  const count = data?.length ?? 0;
  const allowed = limit > 0;

  async function upload(files: FileList | File[]) {
    setMsg(null);
    for (const file of Array.from(files)) {
      const ext = "." + (file.name.split(".").pop() || "").toLowerCase();
      if (!ACCEPT.includes(ext)) {
        setMsg({ tone: "error", text: `“${file.name}” không đúng định dạng. Hỗ trợ: ${ACCEPT.join(", ")}.` });
        continue;
      }
      if (file.size > MAX_BYTES) {
        setMsg({ tone: "error", text: `“${file.name}” lớn hơn 10 MB.` });
        continue;
      }
      setUploading(file.name);
      try {
        const fd = new FormData();
        fd.append("file", file);
        const r = await api.post<{ doc_id: string; title: string; chunks: number }>("/documents", fd);
        setData((d) => [{ ...r, created_at: new Date().toISOString() }, ...(d ?? [])]);
        setMsg({ tone: "success", text: `Đã tải lên “${r.title}” (${r.chunks} đoạn).` });
      } catch (e) {
        if (e instanceof ApiError && (e.code === "plan_required" || e.status === 403)) {
          setMsg({
            tone: "warning",
            text: (
              <>
                {e.message}{" "}
                <Link href="/pricing" className="link font-medium">
                  Nâng cấp gói
                </Link>
              </>
            ),
          });
          break;
        }
        setMsg({ tone: "error", text: errorMessage(e) });
      } finally {
        setUploading(null);
      }
    }
  }

  async function remove(id: string) {
    if (!window.confirm("Xóa tài liệu này? Câu trả lời sau này sẽ không dùng tài liệu này nữa.")) return;
    try {
      await api.del(`/documents/${id}`);
      setData((d) => d?.filter((x) => x.doc_id !== id) ?? d);
    } catch (e) {
      setMsg({ tone: "error", text: errorMessage(e) });
    }
  }

  return (
    <>
      <PageTitle sub="Tải lên hợp đồng, nội quy, quy chế… để mình trả lời dựa trên cả tài liệu riêng của bạn. Chỉ bạn (và tổ chức của bạn) thấy được.">
        Tài liệu riêng
      </PageTitle>
      {!allowed && me && (
        <Alert tone="warning">
          Gói hiện tại chưa hỗ trợ tài liệu riêng.{" "}
          <Link href="/pricing" className="link font-medium">
            Nâng cấp lên Pro
          </Link>{" "}
          để sử dụng.
        </Alert>
      )}
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <Section title="Tải lên" description={allowed ? `Đã dùng ${count}/${limit} tài liệu. Tối đa 10 MB mỗi tệp.` : undefined}>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (allowed) setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            if (allowed && e.dataTransfer.files.length) void upload(e.dataTransfer.files);
          }}
          className={`flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
            drag ? "border-brand bg-brand-soft" : "border-line"
          } ${allowed ? "" : "opacity-60"}`}
        >
          <FileUp className="h-8 w-8 text-fg-muted" aria-hidden />
          {uploading ? (
            <Spinner label={`Đang tải lên và xử lý “${uploading}”…`} />
          ) : (
            <>
              <p className="text-sm">Kéo thả tệp vào đây, hoặc</p>
              <button className="btn-secondary" disabled={!allowed || count >= limit} onClick={() => inputRef.current?.click()}>
                Chọn tệp từ máy
              </button>
              <p className="text-xs text-fg-muted">Hỗ trợ: TXT, MD, HTML, PDF, DOCX</p>
            </>
          )}
          <input
            ref={inputRef}
            type="file"
            className="sr-only"
            accept={ACCEPT.join(",")}
            multiple
            aria-label="Chọn tệp tài liệu để tải lên"
            onChange={(e) => {
              if (e.target.files?.length) void upload(e.target.files);
              e.target.value = "";
            }}
          />
        </div>
      </Section>
      <Section title="Tài liệu của bạn">
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data?.length === 0 && <p className="text-sm text-fg-muted">Chưa có tài liệu nào.</p>}
        {data && data.length > 0 && (
          <ul className="divide-y divide-line">
            {data.map((d) => (
              <li key={d.doc_id} className="flex items-center justify-between gap-3 py-3">
                <div className="flex min-w-0 items-center gap-3">
                  <FileText className="h-5 w-5 shrink-0 text-fg-muted" aria-hidden />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{d.title}</p>
                    <p className="text-xs text-fg-muted">
                      {d.chunks} đoạn · tải lên {formatDate(d.created_at)}
                    </p>
                  </div>
                </div>
                <button className="btn-icon" aria-label={`Xóa ${d.title}`} onClick={() => void remove(d.doc_id)}>
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}
