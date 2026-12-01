class IndexService:
    """Document indexing service. Implemented by Person 1."""

    def index_files(self, files: list[tuple[str, bytes]]) -> tuple[int, list[str]]:
        """Parse, chunk, embed, and store uploaded files.

        Args:
            files: List of (filename, raw_bytes) pairs.

        Returns:
            A tuple of (indexed_count, indexed_filenames).
        """
        raise NotImplementedError("IndexService.index_files is not implemented yet.")

    def get_collection_stats(self) -> dict[str, int]:
        """Return {'total_documents': int, 'total_chunks': int} for the shared collection."""
        raise NotImplementedError("IndexService.get_collection_stats is not implemented yet.")

    def clear_index(self) -> int:
        """Delete all indexed chunks and return the number of deleted chunks."""
        raise NotImplementedError("IndexService.clear_index is not implemented yet.")
