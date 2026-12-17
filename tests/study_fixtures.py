"""Narrow mocks for legacy unit tests, separate from the T0 correctness suite.

Do not use these to generate a certification bundle. Existing documentation
replay tests use public records. The T0 suite uses generated examples only.
"""

from unittest.mock import patch


def archived_functions(test, names):
    allowed = frozenset(names.split())

    def check(name):
        if name not in allowed:
            raise AssertionError(f"Unexpected study operation {name}")

    mock = patch("benchmarks.study_gate.legacy_entry", check)
    mock.start()
    test.addCleanup(mock.stop)


CASCADE = "cascade.replay cascade.read_rows scale.batches scale.ordered_cases "

COMPLETE_HOTPOT = (
    "complete_hotpot.metadata complete_hotpot.cases complete_hotpot.direct "
    "complete_hotpot.hierarchy hotpot.sample score_complete_hotpot.report "
    "score_complete_hotpot.evaluate score_complete_hotpot.audit_reader hotpot_report.render "
    "hotpot_report.read_panel "
)

FRONTIER = "compute.read compute.chart prefilter.pending pilot.chart pilot.rescore pilot.prompts "

HOTPOT = "hotpot.predict "

HOTPOT_V2 = (
    "complete_hotpot.direct complete_hotpot.hierarchy hotpot_v2_runner.connect "
    "hotpot_v2_runner.initialize hotpot_v2_runner.execute hotpot_v2_runner.reservation "
    "hotpot_v2_runner.measurement hotpot_v2_runner.check_reservation "
    "hotpot_v2_runner.control_calls hotpot_v2_runner.verify_prediction "
    "hotpot_v2_runner.write_once hotpot_v2_runner.send hotpot_v2_runner.direct_result "
    "hotpot_v2_runner.span hotpot_v2_runner.hierarchy_result hotpot_v2_runner.audit_partial "
    "hotpot_v2_runner.Development hotpot_v2_runner.development hotpot_v2.verified_profile "
    "hotpot_v2.predictions hotpot_v2.score hotpot_v2_audit.review hotpot_v2_audit.load "
    "hotpot_v2_backend.commit_review "
)

MUSEUM = (
    "museum_chain.score museum_chain.grade museum_chain.mutation_tests "
    "museum_chain.validate_receipts museum_chain.tree_audit museum_chain.exchange_audit "
    "museum_chain.dispatch museum_chain.usage_receipt museum_chain.evaluate "
)

NEEDLES = "needles.summarize needles.index needles.trial "

OZ_EVIDENCE = (
    "oz_evidence.frozen_layout oz_evidence.measurements "
    "oz_evidence.inventory oz_evidence.write oz_evidence.completion_record oz_evidence.code "
    "oz_evidence.inspect_pdf oz_evidence.render oz_evidence.anchors oz_evidence.preregister oz_evidence.run "
    "oz_evidence.score oz_evidence.commit_usage oz_evidence.verified_usage "
    "oz_evidence.read_review oz_evidence.grade oz_evidence.readiness oz_evidence.delivery "
    "oz_evidence.sections hotpot_v2_backend.commit_review "
)

OZ_SCORES = "rescore_oz.replay "

PASSAGE = (
    "article_count.collect article_count.replay passage.retrieve passage.predict "
    "passage.respond hotpot.predict "
)

READING = "discovery.trial "

SCALE = "scale.ordered_cases scale.batches scale.trial "
