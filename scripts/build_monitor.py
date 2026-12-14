"""Export verified evaluation summaries and paired decision examples for the UI."""
import json
from scripts.compare_phase19 import ROOT, panels, verify_files
from scripts.score_baseline import assess

DEST = ROOT / "frontend/src/evaluation.json"


def read(name):
    if name.startswith("adapter/"):
        return (ROOT / "models/quickcomm-qlora-phase19" / name.split("/")[1]).read_bytes()
    return (ROOT / "benchmarks/llm/phase19" / name).read_bytes()


def dashboard():
    report = verify_files(read)
    result = {}
    for name, rows in panels().items():
        stats = report["metrics"][name]
        panel = {}
        paired = {}
        for model in ("phase17", "phase19"):
            metrics = stats[model]
            panel[model] = dict(correct=metrics["correct_decisions"], f1=metrics["macro_f1"],
                                strict=metrics["counts"]["strict"], unwanted=metrics["wrong_engagement"],
                                grounded=metrics["counts"].get("grounded", 0), matrix=metrics["confusion"])
            paired[model] = [assess(row, item["output"])["predicted"] for row, item in
                             zip(rows, json.loads(read(f"{name}_{model}.json")), strict=True)]
        # Include only the synthetic requests that changed or were missed.
        examples = []
        for i, row in enumerate(rows):
            expected = json.loads(row[2]["content"])["decision"]
            old, new = paired["phase17"][i], paired["phase19"][i]
            if old == new == expected:
                continue
            user = json.loads(row[1]["content"])
            examples.append(dict(index=i, recipient=user["recipient"], post=user["post"],
                                 expected=expected, old=old, new=new))
        result[name] = dict(**panel, total=len(rows), required=stats["phase19"]["citations_required"],
                            examples=examples)
    return result


if __name__ == "__main__":
    DEST.write_text(json.dumps(dashboard(), indent=2, ensure_ascii=False) + "\n", encoding="utf8")
