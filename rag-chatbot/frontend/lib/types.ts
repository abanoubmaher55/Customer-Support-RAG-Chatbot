export type ChatRequest = {
  message: string;
  session_id?: string | null;
};

export type Source = {
  filename: string;
  page: number | null;
  snippet: string;
};

export type ChatResponse = {
  answer: string;
  sources: Source[];
};

export type IndexResponse = {
  status: string;
  indexed_count: number;
  filenames: string[];
};

export type IndexStatusResponse = {
  total_documents: number;
  total_chunks: number;
};

export type DeleteIndexResponse = {
  status: string;
  deleted_chunks: number;
};
