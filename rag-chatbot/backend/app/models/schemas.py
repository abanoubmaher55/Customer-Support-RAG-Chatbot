from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message": "How can I return a product?",
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
            }
        }
    )

    message: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="User question for the RAG chatbot.",
    )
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
