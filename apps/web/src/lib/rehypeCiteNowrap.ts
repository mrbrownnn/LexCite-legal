// Plugin rehype: gom từ đứng trước, chip trích dẫn [n] liền nhau và dấu câu ngay sau chúng vào một <span> không xuống dòng,
// để dấu "." / "," không bị rơi xuống đầu dòng riêng sau chip (chip là inline-flex nên trình duyệt được
// phép ngắt dòng ngay sau nó).
import { CITE_HREF_PREFIX } from "./citations";

type HNode = {
  type: string;
  tagName?: string;
  value?: string;
  properties?: Record<string, unknown>;
  children?: HNode[];
};

const PUNCT = /^[.,;:!?)\]}…”’»]+/u;

function isCite(n: HNode | undefined): boolean {
  return (
    !!n &&
    n.type === "element" &&
    n.tagName === "a" &&
    typeof n.properties?.href === "string" &&
    (n.properties.href as string).startsWith(CITE_HREF_PREFIX)
  );
}

function wrapChildren(children: HNode[]): HNode[] {
  const out: HNode[] = [];
  for (let i = 0; i < children.length; ) {
    if (!isCite(children[i])) {
      out.push(children[i]);
      i++;
      continue;
    }
    const group: HNode[] = [];
    // Từ cuối cùng ngay trước chip đi cùng chip ("months [2]."), để chip không đứng một mình đầu dòng.
    const prev = out[out.length - 1];
    if (prev?.type === "text" && typeof prev.value === "string") {
      const m = /(\S+\s*)$/u.exec(prev.value);
      if (m && m[1].trim().length <= 24) {
        const head = prev.value.slice(0, prev.value.length - m[1].length);
        if (head) out[out.length - 1] = { type: "text", value: head };
        else out.pop();
        group.push({ type: "text", value: m[1] });
      }
    }
    while (i < children.length && isCite(children[i])) group.push(children[i++]);
    const next = children[i];
    if (next?.type === "text" && typeof next.value === "string") {
      const m = PUNCT.exec(next.value);
      if (m) {
        group.push({ type: "text", value: m[0] });
        const rest = next.value.slice(m[0].length);
        if (rest) children[i] = { type: "text", value: rest };
        else i++;
      }
    }
    out.push({ type: "element", tagName: "span", properties: { className: ["cite-group"] }, children: group });
  }
  return out;
}

function walk(node: HNode): void {
  if (!node.children) return;
  for (const c of node.children) walk(c);
  if (node.children.some(isCite)) node.children = wrapChildren(node.children);
}

export function rehypeCiteNowrap() {
  return (tree: HNode) => walk(tree);
}
