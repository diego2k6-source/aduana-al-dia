"""Repo-as-database. data/ is committed by GitHub Actions after every run, which also
keeps the repository "active" so scheduled workflows are never auto-disabled.

No subscriber or personal data is ever written here (that lives in Cloudflare D1).
"""

from __future__ import annotations

import json
from pathlib import Path

MAX_ITEMS = 2000


def _read(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    tmp.replace(path)


class Store:
    def __init__(self, data_dir: Path):
        self.dir = data_dir
        self.items_path = data_dir / "items.json"
        self.state_path = data_dir / "state.json"
        self.hts_path = data_dir / "hts_snapshot.json"
        self.items: list[dict] = _read(self.items_path, [])
        self.state: dict = _read(self.state_path, {})
        self.hts_snapshot: dict = _read(self.hts_path, {})
        self._index = {item["id"]: item for item in self.items}

    def has(self, item_id: str) -> bool:
        return item_id in self._index

    def get(self, item_id: str) -> dict | None:
        return self._index.get(item_id)

    def add(self, item: dict) -> None:
        self.items.append(item)
        self._index[item["id"]] = item

    def by_status(self, status: str) -> list[dict]:
        return [i for i in self.items if i.get("status") == status]

    def save(self) -> None:
        self.items.sort(key=lambda i: (i.get("published") or "", i.get("ingested_at") or ""), reverse=True)
        if len(self.items) > MAX_ITEMS:
            overflow = self.items[MAX_ITEMS:]
            self.items = self.items[:MAX_ITEMS]
            archive_path = self.dir / "archive.json"
            archive = _read(archive_path, [])
            archive.extend(overflow)
            _write(archive_path, archive)
        _write(self.items_path, self.items)
        _write(self.state_path, self.state)
        _write(self.hts_path, self.hts_snapshot)
