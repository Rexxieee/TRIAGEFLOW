"""Idempotent Knowledge Base SOP seeder for TriageFlow.

Reads Markdown SOP files from `backend/data/sops/` and ingests them via the
running FastAPI Knowledge Base API (`POST /api/v1/kb/ingest`).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

DEFAULT_API_URL = "http://localhost:8000"
DEFAULT_SOPS_DIR = Path(__file__).resolve().parent.parent / "data" / "sops"


def extract_title(markdown_text: str, fallback_path: Path) -> str:
    """Extract the first Markdown H1 heading or fall back to a formatted filename."""
    for line in markdown_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped[2:].strip()
            if title:
                return title
    stem = fallback_path.stem.lstrip("0123456789_- ")
    return stem.replace("_", " ").replace("-", " ").title()


def load_sop_files(sops_dir: Path) -> list[tuple[Path, str, str]]:
    """Return sorted `(path, doc_title, content)` tuples for all Markdown files in `sops_dir`."""
    if not sops_dir.exists() or not sops_dir.is_dir():
        raise FileNotFoundError(f"SOP directory not found: {sops_dir}")

    files = sorted(sops_dir.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"No .md SOP files found in: {sops_dir}")

    loaded: list[tuple[Path, str, str]] = []
    for path in files:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            continue
        title = extract_title(content, path)
        loaded.append((path, title, content))
    return loaded


def seed_knowledge_base(
    *,
    api_url: str = DEFAULT_API_URL,
    sops_dir: Path = DEFAULT_SOPS_DIR,
    force: bool = False,
) -> list[dict[str, object]]:
    """Seed all Markdown SOP files into TriageFlow via HTTP API."""
    base_url = api_url.rstrip("/")
    sops = load_sop_files(sops_dir)
    results: list[dict[str, object]] = []

    with httpx.Client(timeout=60.0) as client:
        existing_res = client.get(f"{base_url}/api/v1/kb/documents")
        existing_res.raise_for_status()
        existing_docs = existing_res.json().get("documents", [])
        existing_by_title: dict[str, list[dict[str, object]]] = {}
        for doc in existing_docs:
            title = str(doc["doc_title"])
            existing_by_title.setdefault(title, []).append(doc)

        for path, title, content in sops:
            matches = existing_by_title.get(title, [])

            if matches and not force:
                existing_chunks = sum(int(m.get("chunk_count", 0)) for m in matches)
                results.append(
                    {
                        "file": path.name,
                        "doc_title": title,
                        "action": "skipped",
                        "chunk_count": existing_chunks,
                    }
                )
                continue

            action = "ingested"
            if matches and force:
                for doc in matches:
                    del_res = client.delete(
                        f"{base_url}/api/v1/kb/documents/{doc['doc_id']}"
                    )
                    del_res.raise_for_status()
                action = "re-ingested"

            ingest_res = client.post(
                f"{base_url}/api/v1/kb/ingest",
                json={
                    "doc_title": title,
                    "content": content,
                    "metadata": {
                        "source_file": path.name,
                        "seed_pack": "triageflow-sops-v1",
                    },
                },
            )
            ingest_res.raise_for_status()
            payload = ingest_res.json()
            results.append(
                {
                    "file": path.name,
                    "doc_title": title,
                    "action": action,
                    "chunk_count": int(payload["chunk_count"]),
                }
            )

    return results


def print_summary(results: list[dict[str, object]], api_url: str) -> None:
    """Print a clean ASCII summary table of seeded SOP documents."""
    print(f"\nTriageFlow KB Seeder -> {api_url.rstrip('/')}")
    print("-" * 96)
    print(f"{'File':<40} {'Action':<12} {'Chunks':>6}  {'Document Title'}")
    print("-" * 96)
    total_chunks = 0
    ingested_count = 0
    skipped_count = 0
    for row in results:
        chunks = int(row["chunk_count"])
        total_chunks += chunks
        action = str(row["action"])
        if action == "skipped":
            skipped_count += 1
        else:
            ingested_count += 1
        print(
            f"{str(row['file']):<40} {action:<12} {chunks:>6}  {str(row['doc_title'])}"
        )
    print("-" * 96)
    print(
        f"Total SOPs: {len(results)} | Ingested/Updated: {ingested_count} | "
        f"Skipped: {skipped_count} | Total Chunks: {total_chunks}\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Idempotently seed TriageFlow Knowledge Base SOPs via FastAPI."
    )
    parser.add_argument(
        "--api-url",
        default=DEFAULT_API_URL,
        help=f"Base URL of TriageFlow backend API (default: {DEFAULT_API_URL})",
    )
    parser.add_argument(
        "--sops-dir",
        type=Path,
        default=DEFAULT_SOPS_DIR,
        help="Directory containing Markdown SOP files",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Delete and re-ingest documents whose title already exists in the KB",
    )
    args = parser.parse_args()

    try:
        results = seed_knowledge_base(
            api_url=args.api_url,
            sops_dir=args.sops_dir,
            force=args.force,
        )
    except httpx.HTTPError as exc:
        print(f"ERROR: Failed communicating with {args.api_url}: {exc}", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print_summary(results, args.api_url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
