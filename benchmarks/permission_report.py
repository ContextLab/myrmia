"""Offline replay of the active-delivery experiment."""

from benchmarks import assignment_report, route_report as shared, permission_trial as study
from benchmarks.work_order.protocol import decode

HEAD = "6bdf19ce9aa060c38c69553a45f839f56f82ca91"
STAMP = "902b73d6b61f36dd2ed2adbcf242d0f84bdfbfe3b0a05bdbc6e354f1cecf7a94"
PAGE = study.ROOT / "walkthrough.html"
rows = study.rows
render = shared.render


def record():
    return decode(PAGE.read_text().split(assignment_report.START, 1)[1].split("</script>", 1)[0])


def assemble():
    return shared.assemble_pairs(
        study.questions(study.ROOT),
        study.BASE,
        study.OUT,
        study.compare,
        extra=("drafts",),
        score=study.score,
    )


def verify(data):
    return shared.verify_pairs(data, STAMP, HEAD, study.ROOT, study, study)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    data = record()
    print(verify(data), "calls")
    assert PAGE.read_text() == render(data)
    shared.summarize(data, ("p", "w", ""))
