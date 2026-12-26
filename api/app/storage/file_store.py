from pathlib import Path
import shutil


class FileStore:
    def __init__(self, markdown_dir: Path, assets_dir: Path) -> None:
        self.markdown_dir = markdown_dir
        self.assets_dir = assets_dir
        self.markdown_dir.mkdir(parents=True, exist_ok=True)
        self.assets_dir.mkdir(parents=True, exist_ok=True)

    def save_markdown(self, doc_id: str, markdown: str) -> Path:
        safe_id = self._safe_name(doc_id)
        path = self.markdown_dir / f"{safe_id}.md"
        path.write_text(markdown, encoding="utf-8")
        return path

    def read_markdown(self, markdown_path: str | Path) -> str:
        path = Path(markdown_path)
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def save_asset(self, doc_id: str, filename: str, data: bytes) -> Path:
        doc_dir = self.assets_dir / self._safe_name(doc_id)
        doc_dir.mkdir(parents=True, exist_ok=True)
        safe_file = self._safe_name(filename)
        path = doc_dir / safe_file
        path.write_bytes(data)
        return path

    def get_asset_path(self, doc_id: str, filename: str) -> Path | None:
        doc_dir = (self.assets_dir / self._safe_name(doc_id)).resolve()
        candidate = (doc_dir / self._safe_name(filename)).resolve()
        if not str(candidate).startswith(str(doc_dir)):
            return None
        if not candidate.exists() or not candidate.is_file():
            return None
        return candidate

    def delete_document_files(self, doc_id: str) -> None:
        safe_id = self._safe_name(doc_id)
        md_path = self.markdown_dir / f"{safe_id}.md"
        if md_path.exists():
            md_path.unlink()
        doc_dir = self.assets_dir / safe_id
        if doc_dir.exists() and doc_dir.is_dir():
            shutil.rmtree(doc_dir)

    @staticmethod
    def _safe_name(name: str) -> str:
        cleaned = Path(name).name.replace("..", "_")
        return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in cleaned)
