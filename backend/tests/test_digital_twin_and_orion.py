import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app
from backend.app.services.policy_engine import PolicyDecision, PolicyEngine


@pytest.mark.asyncio
async def test_digital_twin_topology_and_blast_radius():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.get("/api/servers/self")

        # 1. Fetch Topology Graph
        topo_res = await client.get("/api/digital-twin/topology")
        assert topo_res.status_code == 200
        topo_data = topo_res.json()
        assert "nodes" in topo_data
        assert "edges" in topo_data
        assert len(topo_data["nodes"]) > 0

        # 2. Test Blast Radius on first node
        first_node_id = topo_data["nodes"][0]["id"]
        blast_res = await client.get(f"/api/digital-twin/blast-radius/{first_node_id}")
        assert blast_res.status_code == 200
        blast_data = blast_res.json()
        assert "blast_radius_score" in blast_data
        assert "total_impacted_components" in blast_data


@pytest.mark.asyncio
async def test_recommendations_and_approval_workflow():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        rec_res = await client.get("/api/recommendations")
        assert rec_res.status_code == 200
        recs = rec_res.json()
        assert isinstance(recs, list)

        if recs:
            rec_id = recs[0]["id"]
            appr_res = await client.post(f"/api/recommendations/{rec_id}/approve?approver=lead-sre")
            assert appr_res.status_code == 200
            appr_data = appr_res.json()
            assert appr_data["status"] == "VERIFIED"
            assert appr_data["approved_by"] == "lead-sre"


@pytest.mark.asyncio
async def test_what_if_simulator():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        sim_res = await client.get("/api/simulate?traffic_delta_percent=50")
        assert sim_res.status_code == 200
        sim_data = sim_res.json()
        assert sim_data["mode"] == "SIMULATION / ESTIMATE"
        assert "projected" in sim_data
        assert "risk_assessment" in sim_data


@pytest.mark.asyncio
async def test_orion_intelligence_investigation():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Test Orion investigation endpoint
        payload = {"query": "Why is the server experiencing elevated load?"}
        orion_res = await client.post("/api/orion/investigate", json=payload)
        assert orion_res.status_code == 200
        orion_data = orion_res.json()
        assert orion_data["engine"] == "Orion Intelligence"
        assert "observed_facts" in orion_data
        assert "predictions" in orion_data
        assert "hypotheses" in orion_data
        assert "recommended_investigations" in orion_data
        assert orion_data["grounding_status"] == "VERIFIED_INFRASTRUCTURE_CONTEXT"

        # Test Orion status endpoint
        status_res = await client.get("/api/orion/status")
        assert status_res.status_code == 200
        status_data = status_res.json()
        assert status_data["status"] == "OPERATIONAL"
        assert "llm_backend" in status_data


def test_policy_engine_guardrails():
    # 1. Block forbidden operations
    res_drop = PolicyEngine.evaluate_action("DROP_DATABASE", "main_db")
    assert res_drop["decision"] == PolicyDecision.BLOCKED.value
    assert res_drop["is_executable"] is False

    # 2. Production action without human approval requires approval
    res_prod = PolicyEngine.evaluate_action(
        "THROTTLE_OR_RESTART_PROCESS",
        "PID 421",
        environment="production",
        has_human_approval=False
    )
    assert res_prod["decision"] == PolicyDecision.APPROVAL_REQUIRED.value
    assert res_prod["is_executable"] is False

    # 3. Production action with human approval is allowed
    res_prod_ok = PolicyEngine.evaluate_action(
        "THROTTLE_OR_RESTART_PROCESS",
        "PID 421",
        environment="production",
        has_human_approval=True
    )
    assert res_prod_ok["decision"] == PolicyDecision.ALLOWED_AUTOMATIC.value
    assert res_prod_ok["is_executable"] is True
