"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, clearIndex, deleteDocument, indexDocuments, listDocuments } from "./api";
import type { IndexedDocument } from "./types";

export type UploadItem = {
  id: string;
  name: string;
  size: number;
  state: "queued" | "indexing" | "done" | "skipped" | "error";
  message?: string;
};

function errorMessage(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

let uploadCounter = 0;

/**
 * The indexed documents in ChromaDB, plus the actions that change them.
 * Every action re-reads GET /index/documents so the list matches the backend.
 */
export function useKnowledgeBase({ enabled = true }: { enabled?: boolean } = {}) {
  const [documents, setDocuments] = useState<IndexedDocument[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const [removing, setRemoving] = useState<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setLoading(true);
    try {
      const result = await listDocuments(controller.signal);
      setDocuments(result.documents);
      setError(null);
    } catch (err) {
      if (controller.signal.aborted) return;
      setError(errorMessage(err, "Couldn't load the indexed documents."));
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (enabled) void refresh();
    return () => controllerRef.current?.abort();
  }, [enabled, refresh]);

  const patchUpload = (id: string, patch: Partial<UploadItem>) =>
    setUploads((current) => current.map((item) => (item.id === id ? { ...item, ...patch } : item)));

  /** Uploads one file per request so each file reports its own result. */
  const upload = useCallback(
    async (files: File[]) => {
      if (files.length === 0) return;
      const items: UploadItem[] = files.map((file) => ({
        id: `upload-${++uploadCounter}`,
        name: file.name,
        size: file.size,
        state: "queued",
      }));
      setUploads((current) => [...items, ...current.filter((item) => item.state !== "done" && item.state !== "skipped")]);

      for (const [index, file] of files.entries()) {
        const item = items[index];
        patchUpload(item.id, { state: "indexing" });
        try {
          const result = await indexDocuments([file]);
          patchUpload(item.id, result.indexed_count > 0 ? { state: "done" } : { state: "skipped", message: "Already indexed, unchanged" });
        } catch (err) {
          patchUpload(item.id, { state: "error", message: errorMessage(err, "Indexing failed.") });
        }
        await refresh();
      }
    },
    [refresh],
  );

  const dismissUpload = useCallback((id: string) => {
    setUploads((current) => current.filter((item) => item.id !== id));
  }, []);

  /** Resolves to an error message, or null on success. */
  const remove = useCallback(
    async (filename: string): Promise<string | null> => {
      setRemoving(filename);
      try {
        await deleteDocument(filename);
        setDocuments((current) => current?.filter((doc) => doc.filename !== filename) ?? current);
        return null;
      } catch (err) {
        return errorMessage(err, `Couldn't remove ${filename}.`);
      } finally {
        setRemoving(null);
        void refresh();
      }
    },
    [refresh],
  );

  const clearAll = useCallback(async (): Promise<string | null> => {
    try {
      await clearIndex();
      setDocuments([]);
      return null;
    } catch (err) {
      return errorMessage(err, "Couldn't clear the index.");
    } finally {
      void refresh();
    }
  }, [refresh]);

  const totalChunks = documents?.reduce((sum, doc) => sum + doc.chunks, 0) ?? 0;

  return {
    documents,
    totalChunks,
    loading,
    error,
    uploads,
    removing,
    refresh,
    upload,
    dismissUpload,
    remove,
    clearAll,
  };
}

export type KnowledgeBase = ReturnType<typeof useKnowledgeBase>;
