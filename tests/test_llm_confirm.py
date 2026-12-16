import json
from datetime import date
from types import SimpleNamespace as NS

from core.graph.llm_confirm import ANSWER_SCHEMA, confirm_edges, select_edges
from core.models import Edge, EdgeType

BASE, AMEND, DECREE = "01/2090/QH99", "02/2094/QH99", "03/2091/NĐ-CP"


class FakeBatches:
    def __init__(self, answers: dict[str, dict | None]):
        self.answers = answers          # dst dự kiến -> câu trả lời JSON (None = lỗi)
        self.requests: list[dict] = []
        self.polls = 0

    def create(self, requests):
        self.requests = requests
        return NS(id="msgbatch_1", processing_status="in_progress")

    def retrieve(self, batch_id):
        self.polls += 1
        return NS(id=batch_id, processing_status="ended" if self.polls >= 2 else "in_progress")

    def results(self, batch_id):
        out = []
        for r in self.requests:
            prompt = r["params"]["messages"][0]["content"]
            key = next(k for k in self.answers if f"Nút đích dự kiến: {k}\n" in prompt)
            ans = self.answers[key]
            if ans is None:
                out.append(NS(custom_id=r["custom_id"], result=NS(type="errored", error={"type": "overloaded"})))
            else:
                msg = NS(content=[NS(type="text", text=json.dumps(ans, ensure_ascii=False))])
                out.append(NS(custom_id=r["custom_id"], result=NS(type="succeeded", message=msg)))
        return reversed(out)  # thứ tự bất kỳ


def fake_client(answers):
    return NS(messages=NS(batches=FakeBatches(answers)))


def test_confirm_edges(corpus):
    resolve = Edge(f"{AMEND}:D1:K2", "?Điều 4 của Luật Mẫu thử nghiệm", EdgeType.BAI_BO,
                   evidence="Bãi bỏ Điều 4 của Luật Mẫu thử nghiệm số 01/2090/QH99", confidence=0.3)
    reject = Edge(DECREE, "?một số điều", EdgeType.HUONG_DAN, evidence="hướng dẫn một số điều", confidence=0.6)
    bogus = Edge(DECREE, "?điều gì đó", EdgeType.HUONG_DAN, evidence="x", confidence=0.6)
    errored = Edge(DECREE, "?lỗi", EdgeType.HUONG_DAN, evidence="y", confidence=0.6)
    weak = Edge(DECREE, BASE, EdgeType.HUONG_DAN, evidence="hướng dẫn Luật Mẫu thử nghiệm", confidence=0.6)
    corpus.uncertain_edges = [resolve, reject, bogus, errored]
    corpus.add_edges([weak])
    assert len(select_edges(corpus)) == 5
    assert corpus.chunks_for_provision(f"{BASE}:D4", date(2095, 1, 1))

    client = fake_client({
        resolve.dst: {"confirmed": True, "target": f"{BASE}:D4", "reason": "bãi bỏ Điều 4"},
        reject.dst: {"confirmed": False, "target": "", "reason": "không rõ"},
        bogus.dst: {"confirmed": True, "target": "99/9999/XX:D1", "reason": "bịa"},
        errored.dst: None,
        BASE: {"confirmed": True, "target": f"{BASE}:D2:K2", "reason": "hướng dẫn khoản 2 Điều 2"},
    })
    report = confirm_edges(corpus, client, model="claude-haiku-5-5", poll_interval=0, sleep=lambda s: None)

    req = client.messages.batches.requests[0]["params"]
    assert req["model"] == "claude-haiku-5-5"
    assert req["output_config"]["format"] == {"type": "json_schema", "schema": ANSWER_SCHEMA}
    assert ANSWER_SCHEMA["additionalProperties"] is False
    assert report.submitted == 5 and report.batch_id == "msgbatch_1"
    assert report.resolved == 1
    assert {(e.src, e.dst) for e in report.confirmed} == {(f"{AMEND}:D1:K2", f"{BASE}:D4"), (DECREE, f"{BASE}:D2:K2")}
    assert [e.dst for e in report.rejected] == [reject.dst]
    assert len(report.errored) == 2  # id bịa không tồn tại + request lỗi

    assert (f"{AMEND}:D1:K2", f"{BASE}:D4", EdgeType.BAI_BO) in {(e.src, e.dst, e.type) for e in corpus.edges}
    assert all(e.method == "llm" for e in corpus.edges if e.dst == f"{BASE}:D4")
    assert weak not in corpus.edges
    assert {e.dst for e in corpus.uncertain_edges} == {bogus.dst, errored.dst}
    # Cạnh bãi bỏ mới được áp dụng hiệu lực ngay.
    assert not corpus.chunks_for_provision(f"{BASE}:D4", date(2095, 1, 1))
    assert corpus.chunks_for_provision(f"{BASE}:D4", date(2092, 1, 1))


def test_nothing_to_confirm(corpus):
    corpus.uncertain_edges = []
    corpus.edges = [e for e in corpus.edges if not (e.type == EdgeType.HUONG_DAN and e.confidence < 0.8)]
    report = confirm_edges(corpus, client=None)  # không tạo client khi không có gì để gửi
    assert report.submitted == 0
