"""Stored-source reads preserve lexical uncertainty, provenance and every bound."""

import pytest

from backend import db
from backend.languages.registry import analyze_repository
from backend.rag.composition_reads import recover_composition


def store(repo, files):
    rid = repo["id"]
    analysis = analyze_repository(rid, files)
    with db.connection() as connection:
        connection.executemany(
            "INSERT INTO files(repo_id,path,content,language) VALUES (?,?,?,?)",
            [(rid, path, source, "python") for path, source in files.items()],
        )
        connection.executemany(
            "INSERT INTO symbols(id,repo_id,path,name,qualified,kind,start_line,end_line,source,docstring,parent_id,file_id,language,signature,role) VALUES (:id,:repo_id,:path,:name,:qualified,:kind,:start_line,:end_line,:source,:docstring,:parent_id,:file_id,:language,:signature,:role)",
            analysis.symbols,
        )
    return {s["name"]: s for s in analysis.symbols if s["kind"] == "function"}


def no_search(*args, **kwargs):
    return [], None, False


@pytest.mark.parametrize("annotation", ["", ": object"])
def test_declared_composition_follows_relative_imports_and_argument_order(repo, annotation):
    files = {
        "pkg/__init__.py": "",
        "pkg/main.py": f"from .compose import pipe\nfrom . import hooks\nDEFAULT{annotation} = pipe(hooks.first, hooks.second)\ndef caller():\n    return DEFAULT\n",
        "pkg/compose.py": "def pipe(*funcs):\n    def run(value):\n        for func in funcs:\n            value = func(value)\n        return value\n    return run\n",
        "pkg/hooks.py": "raise RuntimeError('must not execute target code')\ndef first(value):\n    return value + 1\ndef second(value):\n    return value * 2\n",
    }
    symbols = store(repo, files)
    found, trace = recover_composition(
        repo["id"], "How does DEFAULT work?", [symbols["caller"]], no_search, max_search_calls=0
    )
    assert {r["name"] for r in found} >= {"caller", "DEFAULT", "pipe", "first", "second"}
    declared = next(r for r in found if r["name"] == "DEFAULT")
    assert declared["source"] == files["pkg/main.py"].splitlines()[2]
    assert declared["start_line"] == declared["end_line"] == 3
    assert declared["composition_calls"][0]["arguments"] == [
        {"position": 0, "expression": "hooks.first"},
        {"position": 1, "expression": "hooks.second"},
    ]
    assert all(r["snapshot"] == repo["fingerprint"] for r in found)
    assert all(not r.get("runtime_execution_proven") for r in found)
    assert all(r["composition_hop"] <= 2 for r in found)
    assert trace["used_source_tokens"] <= 6000


@pytest.mark.parametrize(
    "source,reason",
    [
        ("from helpers import helper\ndef caller(helper):\n    return helper(1)\n", "parameter"),
        (
            "from helpers import helper\nhelper = unknown\ndef caller():\n    return helper(1)\n",
            "rebound_or_multiple_bindings",
        ),
        (
            "if enabled:\n    from helpers import helper\ndef caller():\n    return helper(1)\n",
            "conditional",
        ),
        ("def caller(obj):\n    return obj.helper(1)\n", "dynamic_attribute_dispatch"),
        (
            "from helpers import helper\ndef caller():\n    result = helper(1)\n    helper = unknown\n    return result\n",
            "local_used_before_binding",
        ),
    ],
)
def test_shadowing_rebinding_and_dynamic_calls_do_not_resolve(repo, source, reason):
    symbols = store(
        repo, {"main.py": source, "helpers.py": "def helper(value):\n    return value\n"}
    )
    found, trace = recover_composition(
        repo["id"], "Explain caller", [symbols["caller"]], no_search, max_search_calls=0
    )
    assert not any(r["path"] == "helpers.py" for r in found)
    assert reason in {r["reason"] for r in trace["ambiguous_identifiers"]}


def test_nested_assignments_record_unexpanded_hops(repo):
    symbols = store(
        repo,
        {
            "main.py": "def wrap(value):\n    return value\nBASE = 1\nMID = wrap(BASE)\nTOP = wrap(MID)\ndef caller():\n    return TOP\n"
        },
    )
    found, trace = recover_composition(
        repo["id"], "Explain caller", [symbols["caller"]], no_search, max_search_calls=0
    )
    assert {r["name"] for r in found} >= {"TOP", "MID"}
    assert not any(r["name"] == "BASE" for r in found)
    assert any(r["reason"] == "hop_budget" and r["reference"] == "BASE" for r in trace["omissions"])


def test_source_tokens_search_and_time_limits_are_visible(repo):
    symbols = store(
        repo, {"main.py": "def helper():\n    return 1\ndef caller():\n    return helper()\n"}
    )
    args = (repo["id"], "Explain caller", [symbols["caller"]], no_search)
    found, trace = recover_composition(*args, max_sources=1, max_search_calls=0)
    assert len(found) == 1
    assert "source_count_budget" in {r["reason"] for r in trace["omissions"]}
    found, trace = recover_composition(*args, max_tokens=1, max_search_calls=0)
    assert not found and trace["used_source_tokens"] == 0
    assert trace["omissions"][0]["reason"] == "source_token_budget"
    calls = []

    def search(*args, **kwargs):
        calls.append(args[1])
        return [], None, False

    _, trace = recover_composition(
        repo["id"],
        "Compare caller and module.helper",
        [symbols["caller"]],
        search,
        max_search_calls=1,
    )
    assert len(calls) == trace["search_calls"] == 1
    ticks = iter([0, 0, 2, 2, 2, 2, 2, 2])
    _, trace = recover_composition(*args, clock=lambda: next(ticks, 2), max_search_calls=0)
    assert trace["wall_budget_exceeded"]
    assert "wall_time_budget" in {r["reason"] for r in trace["omissions"]}


def test_duplicate_module_paths_and_attribute_rebinding_remain_uncertain(repo):
    symbols = store(
        repo,
        {
            "main.py": "import helpers as h\nh.helper = replacement\ndef caller():\n    return h.helper()\n",
            "helpers.py": "def helper():\n    return 1\n",
            "vendor/helpers.py": "def helper():\n    return 2\n",
        },
    )
    found, trace = recover_composition(
        repo["id"], "Explain caller", [symbols["caller"]], no_search, max_search_calls=0
    )
    assert [r["name"] for r in found] == ["caller"]
    assert "attribute_rebinding" in {r["reason"] for r in trace["ambiguous_identifiers"]}


def test_absolute_import_without_alias_and_missing_relative_package(repo):
    symbols = store(
        repo,
        {
            "main.py": "import pkg.helpers\ndef caller():\n    return pkg.helpers.helper()\n",
            "pkg/__init__.py": "",
            "pkg/helpers.py": "def helper():\n    return 1\n",
            "loose/broken.py": "from ..pkg.helpers import helper\ndef broken():\n    return helper()\n",
        },
    )
    found, _ = recover_composition(
        repo["id"], "Explain caller", [symbols["caller"]], no_search, max_search_calls=0
    )
    assert any(r["name"] == "helper" for r in found)
    found, trace = recover_composition(
        repo["id"], "Explain broken", [symbols["broken"]], no_search, max_search_calls=0
    )
    assert not any(r["name"] == "helper" for r in found)
    assert "relative_package_unavailable" in {r["reason"] for r in trace["ambiguous_identifiers"]}


def test_question_named_assignment_does_not_depend_on_ranked_symbol_lookup(repo):
    symbols = store(
        repo,
        {
            "main.py": "def first(value):\n    return value\nDEFAULT = first\ndef unrelated():\n    return 1\n"
        },
    )
    found, trace = recover_composition(
        repo["id"], "Explain DEFAULT", [symbols["unrelated"]], no_search, max_search_calls=0
    )
    assert found[0]["name"] == "DEFAULT"
    assert any(r["name"] == "first" for r in found)
    assert trace["search_calls"] == 0


@pytest.mark.parametrize(
    "source",
    [
        "from helpers import helper\nmatch value:\n    case helper:\n        pass\ndef caller():\n    return helper()\n",
        "try:\n    from helpers import helper\nexcept* Exception:\n    pass\ndef caller():\n    return helper()\n",
    ],
)
def test_pattern_captures_and_exception_groups_preserve_binding_uncertainty(repo, source):
    symbols = store(repo, {"main.py": source, "helpers.py": "def helper():\n    return 1\n"})
    found, trace = recover_composition(
        repo["id"], "Explain caller", [symbols["caller"]], no_search, max_search_calls=0
    )
    assert not any(r["path"] == "helpers.py" for r in found)
    assert {r["reason"] for r in trace["ambiguous_identifiers"]} & {
        "conditional",
        "rebound_or_multiple_bindings",
    }
