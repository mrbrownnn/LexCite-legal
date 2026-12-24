import { describe, expect, it } from "vitest";
import { tidyAnswer } from "./answerText";

describe("tidyAnswer", () => {
  it("drops the legacy 'based on Vietnamese legal texts' sentence", () => {
    const md =
      "Maternity leave is 6 months [1].\n\n" +
      "This answer is based on Vietnamese legal texts, and the English wording is an unofficial explanation.";
    expect(tidyAnswer(md)).toBe("Maternity leave is 6 months [1].");
  });

  it("keeps other sentences that mention Vietnamese legal texts", () => {
    const md = "The Labour Code is one of the Vietnamese legal texts that apply [1].";
    expect(tidyAnswer(md)).toBe(md);
  });

  it("removes leading zeros before units", () => {
    expect(tidyAnswer("Leave is 06 months, or 07 months for a second child [1].")).toBe(
      "Leave is 6 months, or 7 months for a second child [1].",
    );
    expect(tidyAnswer("- thêm 01 tháng cho mỗi con [2].")).toBe("- thêm 1 tháng cho mỗi con [2].");
    expect(tidyAnswer("at least 04 months of leave")).toBe("at least 4 months of leave");
  });

  it("leaves verbatim quotes, document numbers and dates alone", () => {
    const quoted = "The law says “nghỉ thai sản trước và sau khi sinh con là 06 tháng” [1].";
    expect(tidyAnswer(quoted)).toBe(quoted);
    expect(tidyAnswer('It reads "06 tháng" [1].')).toBe('It reads "06 tháng" [1].');
    const nums = "Labour Code No. 45/2019/QH14, effective 01/01/2021, 05 days";
    expect(tidyAnswer(nums)).toBe("Labour Code No. 45/2019/QH14, effective 01/01/2021, 5 days");
    expect(tidyAnswer("> là 06 tháng")).toBe("> là 06 tháng");
    expect(tidyAnswer("`06 months`")).toBe("`06 months`");
  });

  it("does not touch numbers that are not counts of a unit", () => {
    expect(tidyAnswer("Decree 05 and room 07")).toBe("Decree 05 and room 07");
    expect(tidyAnswer("10 months")).toBe("10 months");
  });
});
