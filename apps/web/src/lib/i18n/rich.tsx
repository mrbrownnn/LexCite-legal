import { Fragment, type ReactNode } from "react";

/**
 * Dựng chuỗi bản dịch có thẻ đơn giản `<b>…</b>`, `<link>…</link>` thành phần tử React (không lồng nhau).
 * Thẻ không có trong `tags` được hiện như chữ thường (không bao giờ chèn HTML thô).
 */
export function rich(text: string, tags: Record<string, (chunk: ReactNode) => ReactNode>): ReactNode {
  const out: ReactNode[] = [];
  const re = /<([a-z][a-z0-9]*)>([\s\S]*?)<\/\1>/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const render = tags[m[1]];
    out.push(<Fragment key={i++}>{render ? render(m[2]) : m[2]}</Fragment>);
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return <>{out}</>;
}
