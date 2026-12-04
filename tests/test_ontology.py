from conftest import wait_repo

from backend import db, ontology
from backend.indexing import rebuild
from backend.rag.pipeline import generation_context


def test_ontology_snapshot_projection_and_bound_evidence(client, repo):
    root = f"/api/repositories/{repo['id']}"
    overview = client.get(f"{root}/ontology").json()
    assert overview["available"] and overview["snapshot"] == repo["fingerprint"]
    assert "parcel" in {group["id"] for group in overview["groups"]}
    graph = client.get(f"{root}/ontology", params={"group": "parcel"}).json()
    named = {(node["kind"], node["name"]): node["id"] for node in graph["nodes"]}
    assert ("entry_point", "shipping_quote") in named
    assert ("field", "destination") in named
    checks = [edge for edge in graph["edges"] if edge["kind"] == "checks"]
    assert any(
        edge["target"] == named[("field", "destination")]
        and (edge["path"], edge["start_line"]) == ("parcel/models.py", 12)
        for edge in checks
    )
    receiver = next(edge for edge in graph["edges"] if edge["kind"] == "annotated_receiver_call")
    assert (receiver["basis"], receiver["path"], receiver["start_line"]) == (
        "type annotation",
        "parcel/pricing.py",
        11,
    )
    question = {
        "question": "How does shipping_quote validate destination?",
        "use_model": False,
        "limit": 1,
    }
    baseline = client.post(f"{root}/ask", json=question).json()
    enhanced = client.post(f"{root}/ask", json={**question, "use_ontology": True}).json()
    assert "ontology" not in baseline
    trace = enhanced["ontology"]
    assert trace["digest"] == graph["digest"]
    assert trace["paths"]
    assert set(entry["symbol_id"] for entry in trace["paths"]) <= set(
        e["id"] for e in enhanced["evidence"]
    )
    focus = client.get(
        f"{root}/ontology", params={"edges": ",".join(trace["paths"][0]["edges"])}
    ).json()
    assert focus["edges"] and focus["nodes"]
    rebuild(repo["id"])
    assert client.get(f"{root}/ontology").json()["digest"] == overview["digest"]


def test_existing_snapshot_backfill_and_missing_snapshot_scope(client, repo):
    root = f"/api/repositories/{repo['id']}/ontology"
    original = client.get(root).json()["digest"]
    with db.connection() as connection:
        connection.execute("DELETE FROM ontology_versions WHERE repo_id=?", (repo["id"],))
    assert client.get(root).json() == {"available": False}
    assert client.post(root, json={}).json()["digest"] == original
    assert client.get("/api/repositories/foreign/ontology").status_code == 404
    assert ontology.load(repo["id"])["snapshot"] == repo["fingerprint"]


def test_named_constructor_retrieves_resolved_exception_guard(client, tmp_path):
    source = tmp_path / "environment"
    source.mkdir()
    (source / "implementation.py").write_text(
        "class UnsupportedImplementation(ValueError):\n"
        "    pass\n\n"
        "class Implementation:\n"
        "    @classmethod\n"
        "    def parse(cls, name, gil_disabled=False):\n"
        '        if gil_disabled and name != "cpython":\n'
        '            raise UnsupportedImplementation("Only CPython supports GIL disabled mode")\n'
        "        return cls()\n"
    )
    (source / "ecology.py").write_text(
        "from implementation import Implementation\n\n"
        "class Platform:\n"
        "    @classmethod\n"
        "    def parse(cls, platform):\n"
        "        return platform\n\n"
        "class EnvSpec:\n"
        "    @classmethod\n"
        "    def from_spec(cls, platform=None, implementation=None, gil_disabled=False):\n"
        "        return (Platform.parse(platform) if platform else None,\n"
        "                Implementation.parse(implementation, gil_disabled=gil_disabled)\n"
        "                if implementation else None)\n"
    )
    response = client.post("/api/repositories", json={"source": str(source)})
    repo = wait_repo(client, response.json()["id"])
    assert repo["status"] == "ready", repo
    route = f"/api/repositories/{repo['id']}/ask"
    question = "How does EnvSpec.from_spec convert platform and implementation when gil_disabled=True for pypy?"
    request = {"question": question, "use_model": False, "limit": 1}
    baseline = client.post(route, json=request).json()["evidence"]
    assert [row["name"] for row in baseline] == ["from_spec"]
    result = client.post(route, json={**request, "use_ontology": True}).json()
    packed = generation_context(repo["id"], question, result["evidence"])
    witness = next(row for row in packed if row["qualified"].endswith("Implementation.parse"))
    assert witness["ontology_witness"]
    assert {7, 8} <= set(witness["source_line_numbers"])
    assert 'gil_disabled and name != "cpython"' in witness["source"]
    assert (
        'raise UnsupportedImplementation("Only CPython supports GIL disabled mode")'
        in witness["source"]
    )
