import { LegalDoc } from "@/components/legal/LegalDoc";
import { metaTitle } from "@/lib/i18n/server";

export const generateMetadata = metaTitle("privacy.metaTitle");

export default function PrivacyPage() {
  return (
    <LegalDoc
      title="footer.privacy"
      sections={[
        { title: "privacy.s1.title", items: ["privacy.s1.i1", "privacy.s1.i2", "privacy.s1.i3"] },
        { title: "privacy.s2.title", items: ["privacy.s2.i1", "privacy.s2.i2", "privacy.s2.i3"] },
        { title: "privacy.s3.title", p: "privacy.s3.p" },
        { title: "privacy.s4.title", items: ["privacy.s4.i1", "privacy.s4.i2", "privacy.s4.i3"] },
        { title: "privacy.s5.title", p: "privacy.s5.p" },
        { title: "privacy.s6.title", p: "privacy.s6.p" },
      ]}
    />
  );
}
