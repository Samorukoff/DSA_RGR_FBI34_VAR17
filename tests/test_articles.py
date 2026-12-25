from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app

BASE = "/api/v1/articles"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as client:
        yield client


def headers(role):
    return {"X-Role": role, "X-Actor": role}


def create(client, author="author"):
    response = client.post(
        BASE,
        headers={"X-Role": "author", "X-Actor": author},
        json={"title": "Test article", "content": "Article text"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def action(client, article, name, role, data=None, expected=200):
    response = client.post(
        f"{BASE}/{article['id']}/actions/{name}",
        headers=headers(role),
        json=data or {},
    )
    assert response.status_code == expected, response.text
    return response.json()


def review(client, article, **changes):
    data = {
        "originality": 85,
        "ai_content": 0,
        "topic_matches": True,
        "revision_required": False,
    }
    data.update(changes)
    return action(client, article, "review", "editor", data)


def start_checking(client):
    article = create(client)
    review(client, article)
    return action(client, article, "send_for_check", "system")


def history(client, article):
    response = client.get(f"{BASE}/{article['id']}/history")
    assert response.status_code == 200
    return response.json()


def test_create_and_list(client):
    author = str(uuid4())
    article = create(client, author)
    assert article["status"] == "under_review"
    assert client.get(f"{BASE}/{article['id']}").json() == article
    result = client.get(BASE, params={
        "author": author, "status": ["under_review", "checking"],
        "limit": 1, "offset": 0,
    }).json()
    assert result["total"] == 1
    assert result["items"] == [article]
    entry = history(client, article)[0]
    assert entry["action"] == "create"
    assert entry["from_status"] is None
    assert entry["to_status"] == "under_review"


def test_invalid_actions(client):
    article = create(client)
    action(client, article, "approve", "editor", expected=409)
    action(client, article, "review", "author", expected=403)
    action(client, article, "send_for_check", "system", expected=422)
    action(client, article, "review", "editor", {"originality": 101}, expected=422)
    assert len(history(client, article)) == 1
    assert client.get(f"{BASE}/{uuid4()}").status_code == 404
    assert client.get(BASE, params={"limit": 101}).status_code == 422


@pytest.mark.parametrize("first,second", [
    ("text_check", "legal_check"), ("legal_check", "text_check"),
])
def test_publication(client, first, second):
    article = start_checking(client)
    checks = {
        "text_check": ("proofreader", {"proofreading_result": "approved"}),
        "legal_check": ("lawyer", {"legal_result": "approved"}),
    }
    actions = client.get(f"{BASE}/{article['id']}/actions", headers=headers("system"))
    assert "send_for_approval" in actions.json()["actions"]
    for index, name in enumerate((first, second)):
        role, data = checks[name]
        article = action(client, article, name, role, data)
        assert article["status"] == "checking"
        if index == 0:
            action(client, article, "send_for_approval", "system", expected=422)
    article = action(client, article, "send_for_approval", "system")
    assert article["status"] == "awaiting_approval"
    article = action(client, article, "approve", "editor")
    assert article["status"] == "approved"
    assert action(client, article, "publish", "system")["status"] == "published"
    assert client.get(f"{BASE}/{article['id']}/actions", headers=headers("author")).json() == {"actions": []}


@pytest.mark.parametrize("changes,reason", [
    ({"originality": 84}, "Оригинальность менее 85 %"),
    ({"ai_content": 1}, "Доля ИИ-контента превышает 0 %"),
    ({"topic_matches": False}, "Статья не соответствует тематике издания"),
])
def test_reject_criteria(client, changes, reason):
    article = create(client)
    review(client, article, **changes)
    result = action(client, article, "reject_by_criteria", "system")
    assert result["status"] == "rejected"
    assert history(client, article)[-1]["comment"] == reason


def test_revision_limit(client):
    article = create(client)
    for count in range(1, 4):
        review(client, article, revision_required=True, comment="Fix text")
        article = action(client, article, "return_for_revision", "system")
        assert article["revision_count"] == count
        assert history(client, article)[-1]["comment"] == "Fix text"
        article = action(client, article, "resubmit", "author", {"new_content": f"Version {count + 1}"})
        assert article["status"] == "under_review"
        assert article["version"] == count + 1
        assert article["review_completed"] is False
        assert article["originality"] is None
    review(client, article, revision_required=True, comment="Fix again")
    action(client, article, "return_for_revision", "system", expected=422)
    assert action(client, article, "reject_limit", "system")["status"] == "rejected"


def test_revision_limit_after_checking(client):
    article = create(client)
    for count in range(4):
        review(client, article)
        article = action(client, article, "send_for_check", "system")
        action(client, article, "text_check", "proofreader", {
            "proofreading_result": "revision", "comment": "Fix spelling",
        })
        action(client, article, "legal_check", "lawyer", {
            "legal_result": "revision", "comment": "Fix legal remarks",
        })
        if count < 3:
            article = action(client, article, "return_for_revision", "system")
            assert article["status"] == "returned_for_revision"
            assert article["revision_count"] == count + 1
            article = action(client, article, "resubmit", "author", {
                "new_content": f"Version {count + 2}",
            })
        else:
            action(client, article, "return_for_revision", "system", expected=422)
            article = action(client, article, "reject_limit", "system")
            assert article["status"] == "rejected"
            assert article["revision_count"] == 3


def test_legal_rejection(client):
    article = start_checking(client)
    action(client, article, "legal_check", "lawyer", {
        "legal_result": "rejected", "comment": "Legal violation",
    })
    action(client, article, "reject_legal", "system", expected=422)
    action(client, article, "text_check", "proofreader", {"proofreading_result": "approved"})
    assert action(client, article, "reject_legal", "system")["status"] == "rejected"
    assert "Legal violation" in history(client, article)[-1]["comment"]


def test_return_after_checking(client):
    article = start_checking(client)
    action(client, article, "text_check", "proofreader", {"proofreading_result": "revision"}, expected=422)
    action(client, article, "text_check", "proofreader", {
        "proofreading_result": "revision", "comment": "Fix spelling",
    })
    action(client, article, "legal_check", "lawyer", {"legal_result": "approved"})
    assert action(client, article, "return_for_revision", "system")["status"] == "returned_for_revision"
    assert history(client, article)[-1]["comment"] == "Fix spelling"
    assert action(client, article, "expire_revision", "system")["status"] == "expired"


def test_recall(client):
    article = create(client)
    assert action(client, article, "recall", "author")["status"] == "recalled_by_author"
    action(client, article, "resubmit", "author", {"new_content": "New"}, expected=409)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}

def test_empty_title(client):
    response = client.post(
        BASE,
        headers=headers("author"),
        json={"title": "", "content": "Text"},
    )
    assert response.status_code == 422
