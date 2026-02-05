import pytest

from app.domains.guided_coding.models import (
    CodingTree,
    CodingTreeEdge,
    CodingTreeNode,
)
from app.scripts.build_coding_trees import build_mi_tree, build_femur_tree


async def _seed_mi_tree(session):
    """Seed the MI tree into the test database."""
    tree, nodes, edges = build_mi_tree()
    session.add(tree)
    for n in nodes:
        session.add(n)
    await session.flush()
    for e in edges:
        session.add(e)
    await session.commit()
    return tree


async def _seed_femur_tree(session):
    """Seed the femur tree into the test database."""
    tree, nodes, edges = build_femur_tree()
    session.add(tree)
    for n in nodes:
        session.add(n)
    await session.flush()
    for e in edges:
        session.add(e)
    await session.commit()
    return tree


@pytest.mark.asyncio
async def test_start_session(client, session):
    await _seed_mi_tree(session)

    response = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["tree_title"] == "Acute Myocardial Infarction"
    assert data["status"] == "active"
    assert data["step"] == 0
    assert data["completed"] is False
    assert data["question"] is not None
    assert data["question"]["question_text"] == "What type of myocardial infarction?"
    assert len(data["question"]["options"]) == 2


@pytest.mark.asyncio
async def test_start_session_not_found(client):
    response = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "Z99"},
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_answer_nstemi_reaches_terminal(client, session):
    await _seed_mi_tree(session)

    # Start session
    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    # Answer NSTEMI -> should reach terminal
    response = await client.post(
        f"/api/v1/coding/sessions/{session_id}/answer",
        json={"answer": "nstemi"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["completed"] is True
    assert data["terminal_result"]["code"] == "I21.4"
    assert data["status"] == "completed"


@pytest.mark.asyncio
async def test_answer_stemi_gets_next_question(client, session):
    await _seed_mi_tree(session)

    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    # Answer STEMI -> should get location question
    response = await client.post(
        f"/api/v1/coding/sessions/{session_id}/answer",
        json={"answer": "stemi"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["completed"] is False
    assert data["step"] == 1
    assert "coronary" in data["question"]["question_text"].lower() or "wall" in data["question"]["question_text"].lower()
    assert len(data["question"]["options"]) >= 3


@pytest.mark.asyncio
async def test_full_stemi_flow(client, session):
    await _seed_mi_tree(session)

    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    # STEMI -> anterior -> terminal
    await client.post(
        f"/api/v1/coding/sessions/{session_id}/answer",
        json={"answer": "stemi"},
    )
    response = await client.post(
        f"/api/v1/coding/sessions/{session_id}/answer",
        json={"answer": "anterior"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["completed"] is True
    assert data["terminal_result"]["code"] == "I21.09"


@pytest.mark.asyncio
async def test_back_navigation(client, session):
    await _seed_mi_tree(session)

    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    # Answer STEMI
    await client.post(
        f"/api/v1/coding/sessions/{session_id}/answer",
        json={"answer": "stemi"},
    )

    # Go back
    response = await client.post(
        f"/api/v1/coding/sessions/{session_id}/back",
    )

    assert response.status_code == 200
    data = response.json()
    assert data["step"] == 0
    assert data["question"]["question_text"] == "What type of myocardial infarction?"


@pytest.mark.asyncio
async def test_back_at_first_question_fails(client, session):
    await _seed_mi_tree(session)

    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    response = await client.post(
        f"/api/v1/coding/sessions/{session_id}/back",
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_invalid_answer_fails(client, session):
    await _seed_mi_tree(session)

    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    response = await client.post(
        f"/api/v1/coding/sessions/{session_id}/answer",
        json={"answer": "invalid_code"},
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_get_session_state(client, session):
    await _seed_mi_tree(session)

    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    response = await client.get(f"/api/v1/coding/sessions/{session_id}")

    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == session_id
    assert data["status"] == "active"


@pytest.mark.asyncio
async def test_abandon_session(client, session):
    await _seed_mi_tree(session)

    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    response = await client.delete(f"/api/v1/coding/sessions/{session_id}")
    assert response.status_code == 204

    # Verify abandoned
    get_resp = await client.get(f"/api/v1/coding/sessions/{session_id}")
    assert get_resp.json()["status"] == "abandoned"


@pytest.mark.asyncio
async def test_history_tracks_answers(client, session):
    await _seed_mi_tree(session)

    start = await client.post(
        "/api/v1/coding/sessions",
        json={"code_system": "ICD10CM", "entry_point": "I21"},
    )
    session_id = start.json()["session_id"]

    # Answer STEMI
    response = await client.post(
        f"/api/v1/coding/sessions/{session_id}/answer",
        json={"answer": "stemi"},
    )

    data = response.json()
    assert len(data["history"]) == 1
    assert data["history"][0]["answer"] == "STEMI (ST elevation)"


@pytest.mark.asyncio
async def test_session_not_found(client):
    import uuid

    fake_id = str(uuid.uuid4())
    response = await client.get(f"/api/v1/coding/sessions/{fake_id}")
    assert response.status_code == 404
