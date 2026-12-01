from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User question for the RAG chatbot.")
    session_id: str | None = Field(default=None, description="Optional conversation session identifier.")


class Source(BaseModel):
    filename: str = Field(..., description="Original uploaded document filename.")
    page: int | None = Field(default=None, description="1-based page number for PDFs, or None for text files.")
    snippet: str = Field(..., description="Short excerpt from the retrieved chunk.")


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source] = Field(default_factory=list)


class IndexResponse(BaseModel):
    status: str
    indexed_count: int
    filenames: list[str]


class IndexStatusResponse(BaseModel):
    total_documents: int
    total_chunks: int


class DeleteIndexResponse(BaseModel):
    status: str
    deleted_chunks: int
