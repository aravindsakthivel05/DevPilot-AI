"""Index, retrieval, context, generation and review failures remain separate."""

import pytest

from backend.qa_diagnosis import attribute_failures


def case():
    return {
        "id": "case",
        "answerable": True,
        "evidence": [{"id": "e1"}],
        "details": [{"id": "d1", "evidence_ids": ["e1"]}],
    }


def trace(*, indexed=True, retrieved=True, selected=True, read=True, context=True):
    return {
        "case_id": "case",
        "evidence": [
            {
                "evidence_id": "e1",
                "stages": {
                    "indexed": indexed,
                    "retrieved": retrieved,
                    "selected": selected,
                    "read": read,
                    "context": context,
                },
                "last_exclusion_reason": "test_gap",
            }
        ],
    }


@pytest.mark.parametrize(
    ("flags", "stage"),
    [
        ({"indexed": False}, "indexing"),
        ({"retrieved": False}, "retrieval"),
        ({"selected": False}, "source_selection"),
        ({"context": False}, "source_selection"),
        ({}, "generation"),
    ],
)
def test_earliest_failure_stage_is_observed_independently(flags, stage):
    result = attribute_failures(
        case(), trace(**flags), {"required_detail_coverage": [False], "unsupported_claims": []}
    )
    assert result["earliest_observed_stage"] == stage


def test_accepted_wrong_condition_implicates_generation_and_review():
    result = attribute_failures(
        case(),
        trace(),
        {
            "required_detail_coverage": [True],
            "unsupported_claims": ["Claim applies without its required predicate"],
        },
    )
    assert result["contributing_stages"] == ["generation", "claim_review"]


def test_historical_coarse_links_do_not_falsely_blame_generation():
    labelled = case()
    labelled["details"][0]["link_precision"] = "case_level_historical"
    result = attribute_failures(
        labelled, trace(), {"required_detail_coverage": [False], "unsupported_claims": []}
    )
    assert result["contributing_stages"] == []
    assert result["unknown"][0]["reason"] == "historical_case_level_source_links"
