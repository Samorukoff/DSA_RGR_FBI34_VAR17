import json
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"


def request(path, data=None):
    headers = {"Content-Type": "application/json", "X-Role": "author", "X-Actor": "smoke"}
    body = json.dumps(data).encode() if data is not None else None
    with urlopen(Request(BASE + path, data=body, headers=headers), timeout=5) as response:
        return response.status, json.load(response)


def main():
    for _ in range(30):
        try:
            status, health = request("/health")
            if status == 200 and health == {"status": "ok", "db": "ok"}:
                break
        except (URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(2)
    else:
        raise RuntimeError("API is not healthy")

    status, article = request("/api/v1/articles", {"title": "Smoke test", "content": "Test"})
    assert status == 201 and article["status"] == "under_review"
    status, article = request(f"/api/v1/articles/{article['id']}/actions/recall", {})
    assert status == 200 and article["status"] == "recalled_by_author"
    print("Smoke test passed")


if __name__ == "__main__":
    main()
