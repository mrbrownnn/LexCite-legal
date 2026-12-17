import { LegalDoc } from "@/components/legal/LegalDoc";
import { metaTitle } from "@/lib/i18n/server";

export const generateMetadata = metaTitle("terms.metaTitle");

export default function TermsPage() {
  return (
    <LegalDoc
      title="footer.terms"
      sections={[
        { title: "terms.s1.title", p: "terms.s1.p" },
        { title: "terms.s2.title", p: "terms.s2.p" },
        { title: "terms.s3.title", items: ["terms.s3.i1", "terms.s3.i2"] },
        { title: "terms.s4.title", items: ["terms.s4.i1", "terms.s4.i2"] },
        { title: "terms.s5.title", p: "terms.s5.p" },
        { title: "terms.s6.title", p: "terms.s6.p" },
        { title: "terms.s7.title", p: "terms.s7.p" },
      ]}
    />
  );
}
