"""Format-specific loading. Loaders parse and report parse problems; they never
decide whether anything they read is a risk."""

from app.loaders.registry import LoadedFile, load_file, supported_extensions

__all__ = ["LoadedFile", "load_file", "supported_extensions"]
