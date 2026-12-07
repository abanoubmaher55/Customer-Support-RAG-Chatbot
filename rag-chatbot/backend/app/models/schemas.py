from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message": "How can I return a product?",
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "company_id": "demo-company",
            }
        }
    )

    message: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="User question for the RAG chatbot.",
    )
    company_id: str = Field(..., min_length=1, max_length=128, description="Temporary tenant identifier; replace with authenticated company context.")
    session_id: str | None = Field(
        default=None,
        max_length=128,
        description="Optional conversation session identifier.",
    )

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message must not be empty or whitespace-only.")
        return cleaned

    @field_validator("company_id")
    @classmethod
    def validate_company_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("company_id must not be empty.")
        return cleaned

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class Source(BaseModel):
    filename: str = Field(..., min_length=1, description="Original uploaded document filename.")
    page: int | None = Field(
        default=None,
        ge=1,
        description="1-based page number for PDFs, or None for text files.",
    )
    snippet: str = Field(..., description="Short excerpt from the retrieved chunk.")


class ChatResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "answer": "You can return eligible items within 14 days of delivery.",
                "sources": [
                    {
                        "filename": "policy.pdf",
                        "page": 2,
                        "snippet": "Customers may return unused products within 14 days...",
                    }
                ],
            }
        }
    )

    answer: str = Field(..., description="Generated answer grounded in retrieved documents.")
    sources: list[Source] = Field(
        default_factory=list,
        description="Source document excerpts used to generate the answer.",
    )


class IndexResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "ok",
                "indexed_count": 2,
                "filenames": ["policy.pdf", "faq.txt"],
            }
        }
    )

    status: str = Field(..., description="Operation status (e.g., 'ok').")
    indexed_count: int = Field(..., ge=0, description="Number of successfully indexed files.")
    filenames: list[str] = Field(
        default_factory=list,
        description="Names of the indexed files.",
    )


class IndexStatusResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "total_documents": 12,
                "total_chunks": 148,
            }
        }
    )

    total_documents: int = Field(..., ge=0, description="Total number of indexed documents.")
    total_chunks: int = Field(..., ge=0, description="Total number of stored text chunks.")


class IndexedDocument(BaseModel):
    filename: str = Field(..., description="Original uploaded document filename.")
    chunks: int = Field(..., ge=0, description="Number of stored chunks for this document.")
    pages: int | None = Field(
        default=None,
        ge=1,
        description="Number of distinct PDF pages with text, or None for text files.",
    )


class IndexDocumentsResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "documents": [
                    {"filename": "policy.pdf", "chunks": 42, "pages": 6},
                    {"filename": "faq.txt", "chunks": 9, "pages": None},
                ]
            }
        }
    )

    documents: list[IndexedDocument] = Field(
        default_factory=list,
        description="Indexed documents, sorted by filename.",
    )


class DeleteDocumentResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"status": "ok", "filename": "policy.pdf", "deleted_chunks": 42}
        }
    )

    status: str = Field(..., description="Operation status (e.g., 'ok').")
    filename: str = Field(..., description="The removed document.")
    deleted_chunks: int = Field(..., ge=0, description="Number of deleted chunks.")


class DeleteIndexResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "ok",
                "deleted_chunks": 148,
            }
        }
    )

    status: str = Field(..., description="Operation status (e.g., 'ok').")
    deleted_chunks: int = Field(..., ge=0, description="Number of deleted chunks.")


# ---------------------------------------------------------------- admin analytics
# Mirrors frontend/lib/types.ts (AnalyticsResponse). A question counts as
# "answered" when the reply cited at least one source.


class AnalyticsSummary(BaseModel):
    total_questions: int
    total_conversations: int
    answered_questions: int
    avg_response_ms: float


class DailyCount(BaseModel):
    date: str = Field(..., description="Local date, YYYY-MM-DD.")
    questions: int
    unanswered: int


class FrequentQuestion(BaseModel):
    question: str
    count: int
    answered_rate: float = Field(..., ge=0, le=1)
    last_asked: str = Field(..., description="ISO-8601 timestamp (UTC).")


class TopicCount(BaseModel):
    topic: str
    count: int


class SourceUsage(BaseModel):
    filename: str
    citations: int


class RecentQuestion(BaseModel):
    question: str
    asked_at: str
    answered: bool
    response_ms: float


class TopicPoint(BaseModel):
    x: float = Field(..., ge=0, le=1)
    y: float = Field(..., ge=0, le=1)
    topic_id: int = Field(..., description="-1 when the question fits no topic (HDBSCAN noise).")
    question: str


class TopicCluster(BaseModel):
    id: int
    label: str
    keywords: list[str]
    count: int
    share: float = Field(..., ge=0, le=1, description="Share of the range's clustered + unclustered questions.")
    previous_share: float | None = Field(
        default=None, description="Share of the previous equal-length period that fell into this topic."
    )
    answered_rate: float = Field(..., ge=0, le=1)
    examples: list[str] = Field(..., description="Questions closest to the topic centre.")
    centroid: TopicPoint


class TopicClusterReport(BaseModel):
    status: str = Field(..., description="'ok', 'not_enough_data' or 'unavailable'.")
    method: str = Field(..., description="'hdbscan', 'kmeans' or 'none'.")
    label_source: str = Field(..., description="'llm', 'keywords' or 'mixed'.")
    message: str | None = None
    insight: str | None = Field(default=None, description="One-sentence headline for the dashboard.")
    question_count: int
    embedded_count: int
    noise_count: int
    params: dict[str, float | int | str] = Field(default_factory=dict)
    topics: list[TopicCluster] = Field(default_factory=list)
    points: list[TopicPoint] = Field(default_factory=list)
    generated_at: str


class AnalyticsResponse(BaseModel):
    range_days: int
    summary: AnalyticsSummary
    daily: list[DailyCount]
    hourly: list[int] = Field(..., min_length=24, max_length=24)
    top_questions: list[FrequentQuestion]
    unanswered_questions: list[FrequentQuestion]
    topics: list[TopicCount]
    top_sources: list[SourceUsage]
    recent_questions: list[RecentQuestion]
    topic_clusters: TopicClusterReport


class DeleteDemoResponse(BaseModel):
    status: str
    deleted_questions: int
