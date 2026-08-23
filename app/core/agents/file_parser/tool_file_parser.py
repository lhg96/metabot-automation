"""FILE_PARSER tool: reads uploaded request documents (PDF/TXT/MD) and mass-spectrometry
peak data (CSV/TSV/XLSX), returning extracted text + a statistical summary.
"""
import json
from pathlib import Path
from typing import Type

import pandas as pd
from langchain.tools import BaseTool
from pydantic import BaseModel

from app.core.session import create_user_session, setup_logger

logger = setup_logger(__name__)


class FileParserInput(BaseModel):
    """Input schema for FileParserTool - no input fields required
    (files are auto-discovered in the session input directory)."""
    pass


class FileParserTool(BaseTool):
    name: str = "FILE_PARSER"
    description: str = (
        "Parses the uploaded files of the current session: the unstructured analysis "
        "request document (PDF/TXT/MD, often written in Korean) and the mass-spectrometry "
        "peak table (CSV/TSV). Reads the document text and produces a statistical summary "
        "of the peak data (columns, row count, m/z range, retention-time range, top features). "
        "Returns everything as JSON so the request can be structured into the pipeline state."
    )
    args_schema: Type[BaseModel] = FileParserInput
    session_id: str = None
    folder_path: Path = None

    def __init__(self, session_id: str, **kwargs):
        super().__init__()
        self.session_id = session_id
        self.folder_path = create_user_session(session_id, input_dir=True)

    # ------------------------------------------------------------------ utils
    @staticmethod
    def _extract_pdf(path: Path) -> str:
        try:
            from pypdf import PdfReader
        except ImportError:
            return "[PDF extraction unavailable: install pypdf]"
        try:
            reader = PdfReader(str(path))
            pages = []
            for page in reader.pages[:20]:
                pages.append(page.extract_text() or "")
            return "\n".join(pages)[:30000]
        except Exception as exc:  # encrypted / malformed
            return f"[PDF read error: {exc}]"

    def _summarize_tabular(self, path: Path, suffix: str) -> dict:
        try:
            if suffix == ".xlsx":
                df = pd.read_excel(path)
            elif suffix == ".tsv":
                df = pd.read_csv(path, sep="\t")
            else:
                df = pd.read_csv(path)
        except Exception as exc:
            return {"path": str(path), "type": suffix, "error": str(exc)}

        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        summary = {
            "path": str(path),
            "type": "tabular",
            "n_rows": int(len(df)),
            "columns": [str(c) for c in df.columns],
            "numeric_columns": numeric_cols,
        }
        ranges = {}
        for col in numeric_cols[:8]:
            try:
                ranges[col] = {
                    "min": float(df[col].min()),
                    "max": float(df[col].max()),
                    "mean": float(df[col].mean()),
                }
            except Exception:
                continue
        summary["numeric_ranges"] = ranges
        summary["head"] = df.head(5).astype(str).to_dict(orient="records")
        return summary

    def _run(self) -> str:
        files = sorted(self.folder_path.iterdir()) if self.folder_path.exists() else []
        if not files:
            return json.dumps(
                {"documents": [], "datasets": [], "note": "No uploaded files found in session."},
                ensure_ascii=False,
            )

        docs, datasets = [], []
        for p in files:
            suffix = p.suffix.lower()
            if suffix == ".pdf":
                docs.append({"path": str(p), "type": "pdf", "text": self._extract_pdf(p)})
            elif suffix in (".txt", ".md", ".markdown"):
                text = p.read_text(encoding="utf-8", errors="replace")[:30000]
                docs.append({"path": str(p), "type": "text", "text": text})
            elif suffix in (".csv", ".tsv", ".xlsx"):
                datasets.append(self._summarize_tabular(p, suffix))
            else:
                docs.append({"path": str(p), "type": suffix or "unknown", "text": "[binary/unknown format]"})

        return json.dumps({"documents": docs, "datasets": datasets}, ensure_ascii=False, indent=2)
