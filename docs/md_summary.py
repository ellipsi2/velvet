"""Rewrites the summary tables (## 요약) of md_comparison.md from its rows, after rows change status.
Run: python docs/md_summary.py"""
import collections, os, re

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "md_comparison.md")
KINDS = ("의상 고유", "범용", "결과만 맞춤", "제외")
STAGES = ("1", "2", "3", "4", "5", "후", "—")
STATES = ("만듦", "일부", "다름", "없음", "제외")


def main():
    text = open(PATH, encoding="utf-8").read()
    rows = []
    for line in text.split("\n"):
        c = [x.strip() for x in line.split("|")]
        if len(c) > 7 and c[1].startswith("[") and c[3] in KINDS and c[4] in STAGES and c[5] in STATES:
            rows.append((c[3], c[4], c[5]))
    state = collections.Counter(r[2] for r in rows)
    kind_stage = collections.Counter((r[0], r[1]) for r in rows)
    stage_state = collections.Counter((r[1], r[2]) for r in rows if r[0] != "제외")
    out = ["## 요약", "", "상태별:", "", "| 상태 | 개수 |", "|---|---|"]
    out += ["| %s | %d |" % (s, state[s]) for s in STATES] + ["| 합계 | %d |" % len(rows), "", "구분 × 단계 (개수):", ""]
    out += ["| 구분 | " + " | ".join(STAGES) + " | 합계 |", "|" + "---|" * (len(STAGES) + 2)]
    out += ["| %s | %s | %d |" % (k, " | ".join(str(kind_stage[k, g]) for g in STAGES), sum(kind_stage[k, g] for g in STAGES)) for k in KINDS]
    out += ["", "단계별 상태 (의상 고유 + 범용 + 결과만 맞춤):", "", "| 단계 | " + " | ".join(STATES) + " |", "|" + "---|" * (len(STATES) + 1)]
    out += ["| %s | %s |" % (g, " | ".join(str(stage_state[g, s]) for s in STATES)) for g in STAGES]
    new, n = re.subn(r"## 요약\n.*?(?=\n## )", "\n".join(out) + "\n", text, count=1, flags=re.S)
    assert n == 1
    open(PATH, "w", encoding="utf-8", newline="\n").write(new)
    print("%d rows; stage 1: %s" % (len(rows), {s: stage_state["1", s] for s in STATES}))


if __name__ == "__main__":
    main()
