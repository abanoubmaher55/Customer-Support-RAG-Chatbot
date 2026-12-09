from dataclasses import dataclass

import httpx

from app.ml.reranker import rerank_matches


@dataclass
class FakeDocument:
    page_content: str


class FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("POST", "https://api.cohere.com/v2/rerank")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("API error", request=request, response=response)

    def json(self) -> dict:
        return self._payload


class FakeHttpClient:
    def __init__(
        self,
        response: FakeResponse | None = None,
        error: Exception | None = None,
    ) -> None:
        self._response = response
        self._error = error

    def post(self, url: str, headers: dict, json: dict, timeout: float) -> FakeResponse:
        if self._error is not None:
            raise self._error
        assert self._response is not None
        return self._response


def test_rerank_matches_orders_by_api_relevance_score() -> None:
    matches = [
        (FakeDocument("Shipping takes 3 to 5 business days."), 0.80),
        (FakeDocument("Refunds are processed within 7 business days."), 0.70),
        (FakeDocument("Returns are allowed within 14 days."), 0.75),
    ]
    client = FakeHttpClient(
        FakeResponse(
            {
                "results": [
                    {"index": 1, "relevance_score": 0.94},
                    {"index": 2, "relevance_score": 0.42},
                ]
            }
        )
    )

    result = rerank_matches(
        "refund policy",
        matches,
        top_n=2,
        min_score=0.0,
        api_key="test-key",
        http_client=client,
    )

    assert len(result) == 2
    assert result[0][0].page_content == "Refunds are processed within 7 business days."
    assert result[0][1] == 0.94
    assert result[1][0].page_content == "Returns are allowed within 14 days."


def test_rerank_matches_applies_min_score_threshold() -> None:
    matches = [
        (FakeDocument("Relevant chunk"), 0.80),
        (FakeDocument("Weak chunk"), 0.60),
    ]
    client = FakeHttpClient(
        FakeResponse(
            {
                "results": [
                    {"index": 0, "relevance_score": 0.85},
                    {"index": 1, "relevance_score": 0.12},
                ]
            }
        )
    )

    result = rerank_matches(
        "query",
        matches,
        top_n=2,
        min_score=0.5,
        api_key="test-key",
        http_client=client,
    )

    assert len(result) == 1
    assert result[0][0].page_content == "Relevant chunk"


def test_rerank_matches_falls_back_on_missing_api_key() -> None:
    matches = [
        (FakeDocument("First"), 0.9),
        (FakeDocument("Second"), 0.8),
        (FakeDocument("Third"), 0.7),
    ]

    result = rerank_matches("query", matches, top_n=2, api_key="")

    assert [doc.page_content for doc, _ in result] == ["First", "Second"]


def test_rerank_matches_falls_back_on_http_error() -> None:
    matches = [
        (FakeDocument("First"), 0.9),
        (FakeDocument("Second"), 0.8),
    ]
    client = FakeHttpClient(FakeResponse({}, status_code=429))

    result = rerank_matches(
        "query",
        matches,
        top_n=1,
        api_key="test-key",
        http_client=client,
    )

    assert [doc.page_content for doc, _ in result] == ["First"]


def test_rerank_matches_handles_empty_input() -> None:
    assert rerank_matches("query", [], top_n=3, api_key="test-key") == []