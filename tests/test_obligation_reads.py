"""Cross-file read experiments retain provenance and enforce finite budgets."""

from backend import db
from backend.languages.registry import analyze_repository
from backend.rag.obligation_reads import recover_obligation_guided


def sources(repo_id):
    analysis = analyze_repository(
        repo_id,
        {
            "caller.py": "def caller(value):\n    return helper(value)",
            "helper.py": "def helper(value):\n    return value + 1",
            "other.py": "def helper(value):\n    return value - 1",
        },
    )
    with db.connection() as connection:
        connection.executemany(
            "INSERT INTO symbols(id,repo_id,path,name,qualified,kind,start_line,end_line,source,docstring,parent_id,file_id,language,signature,role) VALUES (:id,:repo_id,:path,:name,:qualified,:kind,:start_line,:end_line,:source,:docstring,:parent_id,:file_id,:language,:signature,:role)",
            analysis.symbols,
        )
    return {item["path"]: item for item in analysis.symbols if item["kind"] == "function"}


def test_cross_file_stored_edge_is_read_without_claiming_runtime_dispatch(repo):
    rid = repo["id"]
    symbols = sources(rid)
    with db.connection() as connection:
        connection.execute(
            "INSERT INTO edges(repo_id,source,target,kind,line,confidence,label) VALUES (?,?,?,?,?,?,?)",
            (
                rid,
                symbols["caller.py"]["id"],
                symbols["helper.py"]["id"],
                "calls",
                2,
                "exact",
                "helper",
            ),
        )
    found, trace = recover_obligation_guided(
        rid,
        "How does caller use helper and return its result?",
        [symbols["caller.py"]],
        lambda *_args, **_kwargs: ([], None, False),
        max_sources=2,
        max_hops=1,
        max_search_calls=0,
    )
    assert {item["path"] for item in found} == {"caller.py", "helper.py"}
    helper = next(item for item in found if item["path"] == "helper.py")
    assert helper["traversal"][0]["kind"] == "calls"
    assert "runtime dispatch not proven" in helper["reason"]
    assert trace["used_source_tokens"] <= trace["limits"]["source_tokens"]
    assert trace["search_calls"] == 0


def test_ambiguous_lexical_candidates_are_visible_but_not_promoted(repo):
    rid = repo["id"]
    symbols = sources(rid)

    def search(*_args, **_kwargs):
        return [symbols["helper.py"], symbols["other.py"]], None, False

    found, trace = recover_obligation_guided(
        rid,
        "Explain caller helper result",
        [symbols["caller.py"]],
        search,
        max_sources=3,
        max_hops=0,
        max_search_calls=1,
    )
    assert [item["path"] for item in found] == ["caller.py"]
    assert len(trace["ambiguous_identifiers"]) == 1
    assert len(trace["ambiguous_identifiers"][0]["candidate_ids"]) == 2


def test_source_budget_records_excluded_cross_file_helper(repo):
    rid = repo["id"]
    symbols = sources(rid)
    with db.connection() as connection:
        connection.execute(
            "INSERT INTO edges(repo_id,source,target,kind,line,confidence,label) VALUES (?,?,?,?,?,?,?)",
            (
                rid,
                symbols["caller.py"]["id"],
                symbols["helper.py"]["id"],
                "calls",
                2,
                "exact",
                "helper",
            ),
        )
    found, trace = recover_obligation_guided(
        rid,
        "What does caller return from helper?",
        [symbols["caller.py"]],
        lambda *_args, **_kwargs: ([], None, False),
        max_sources=1,
        max_hops=1,
        max_search_calls=0,
    )
    assert len(found) == 1
    assert trace["omitted_count"] >= 1
    assert trace["omissions"][0]["reason"] == "source_count_budget"
