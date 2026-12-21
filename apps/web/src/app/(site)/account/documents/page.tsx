"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { Check, FileUp, FileText, ShieldAlert, Trash2, X } from "lucide-react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { DocumentUploadResult, PrivateDocument } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { rich } from "@/lib/i18n/rich";

const ACCEPT = [".txt", ".md", ".html", ".htm", ".pdf", ".docx"];
const MAX_BYTES = 10 * 1024 * 1024;

export default function DocumentsPage() {
  const { me } = useAuth();
  const { data, error, setData } = useApiData<PrivateDocument[]>("/documents");
  const [drag, setDrag] = useState(false);
  const [uploading, setUploading] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error" | "warning"; text: React.ReactNode } | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const { t, fmt } = useI18n();
  const limit = me?.entitlements.private_docs ?? 0;
  const count = data?.length ?? 0;
  const allowed = limit > 0;
  const canReview = me?.org.role === "owner" || me?.org.role === "admin";

  async function upload(files: FileList | File[]) {
    setMsg(null);
    for (const file of Array.from(files)) {
      const ext = "." + (file.name.split(".").pop() || "").toLowerCase();
      if (!ACCEPT.includes(ext)) {
        setMsg({ tone: "error", text: t("documents.badType", { name: file.name, types: ACCEPT.join(", ") }) });
        continue;
      }
      if (file.size > MAX_BYTES) {
        setMsg({ tone: "error", text: t("documents.tooLarge", { name: file.name }) });
        continue;
      }
      setUploading(file.name);
      try {
        const fd = new FormData();
        fd.append("file", file);
        const r = await api.post<DocumentUploadResult>("/documents", fd);
        setData((d) => [{ ...r, created_at: new Date().toISOString() }, ...(d ?? [])]);
        if (r.warning) {
          // Tài liệu nghi chèn lệnh: chờ quản trị viên tổ chức duyệt trước khi được dùng để trả lời.
          setMsg({ tone: "warning", text: r.warning.message });
        } else {
          setMsg({ tone: "success", text: t("documents.uploaded", { title: r.title, chunks: r.chunks }) });
        }
      } catch (e) {
        if (e instanceof ApiError && (e.code === "plan_required" || e.status === 403)) {
          setMsg({
            tone: "warning",
            text: (
              <>
                {e.message}{" "}
                <Link href="/pricing" className="link font-medium">
                  {t("usage.upgrade")}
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
    if (!window.confirm(t("documents.confirmDelete"))) return;
    try {
      await api.del(`/documents/${id}`);
      setData((d) => d?.filter((x) => x.doc_id !== id) ?? d);
    } catch (e) {
      setMsg({ tone: "error", text: errorMessage(e) });
    }
  }

  async function review(doc: PrivateDocument, action: "approve" | "reject") {
    if (action === "approve" && !window.confirm(t("documents.approveConfirm"))) return;
    try {
      const r = await api.post<PrivateDocument>(`/documents/${doc.doc_id}/review`, { action });
      setData((d) => d?.map((x) => (x.doc_id === doc.doc_id ? { ...x, review_status: r.review_status } : x)) ?? d);
      setMsg({ tone: "success", text: t("documents.reviewed", { title: doc.title }) });
    } catch (e) {
      setMsg({ tone: "error", text: errorMessage(e) });
    }
  }

  return (
    <>
      <PageTitle sub={t("documents.sub")}>{t("account.nav.documents")}</PageTitle>
      {!allowed && me && (
        <Alert tone="warning">
          {rich(t("documents.planNotice"), {
            link: (c) => (
              <Link href="/pricing" className="link font-medium">
                {c}
              </Link>
            ),
          })}
        </Alert>
      )}
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <Section title={t("documents.upload")} description={allowed ? t("documents.quota", { count, limit }) : undefined}>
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
            <Spinner label={t("documents.uploading", { name: uploading })} />
          ) : (
            <>
              <p className="text-sm">{t("documents.drop")}</p>
              <button className="btn-secondary" disabled={!allowed || count >= limit} onClick={() => inputRef.current?.click()}>
                {t("documents.choose")}
              </button>
              <p className="text-xs text-fg-muted">{t("documents.supported")}</p>
            </>
          )}
          <input
            ref={inputRef}
            type="file"
            className="sr-only"
            accept={ACCEPT.join(",")}
            multiple
            aria-label={t("documents.inputLabel")}
            onChange={(e) => {
              if (e.target.files?.length) void upload(e.target.files);
              e.target.value = "";
            }}
          />
        </div>
      </Section>
      <Section title={t("documents.yours")}>
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data?.length === 0 && <p className="text-sm text-fg-muted">{t("documents.empty")}</p>}
        {data && data.length > 0 && (
          <ul className="divide-y divide-line">
            {data.map((d) => (
              <li key={d.doc_id} className="flex items-center justify-between gap-3 py-3">
                <div className="flex min-w-0 items-center gap-3">
                  <FileText className="h-5 w-5 shrink-0 text-fg-muted" aria-hidden />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">
                      {d.title}
                      {d.review_status && d.review_status !== "approved" && (
                        <span className="badge ml-2 bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-100">
                          <ShieldAlert className="h-3 w-3" aria-hidden />{" "}
                          {d.review_status === "pending" ? t("documents.status.pending") : t("documents.status.rejected")}
                        </span>
                      )}
                    </p>
                    <p className="text-xs text-fg-muted">
                      {t("documents.meta", { chunks: d.chunks, date: fmt.date(d.created_at) })}
                    </p>
                    {d.review_status === "pending" && <p className="text-xs text-fg-muted">{t("documents.pendingNote")}</p>}
                    {d.review_status === "rejected" && <p className="text-xs text-fg-muted">{t("documents.rejectedNote")}</p>}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  {canReview && d.review_status && d.review_status !== "approved" && (
                    <button className="btn-secondary" onClick={() => void review(d, "approve")}>
                      <Check className="h-4 w-4" aria-hidden /> {t("documents.approve")}
                    </button>
                  )}
                  {canReview && d.review_status === "pending" && (
                    <button className="btn-secondary" onClick={() => void review(d, "reject")}>
                      <X className="h-4 w-4" aria-hidden /> {t("documents.reject")}
                    </button>
                  )}
                  <button className="btn-icon" aria-label={t("documents.delete", { title: d.title })} onClick={() => void remove(d.doc_id)}>
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}
