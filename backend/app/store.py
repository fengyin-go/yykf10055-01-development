"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active = ContextVar("workbench_transaction", default=None)
        # 多模块写事务：一个连接、一次 BEGIN IMMEDIATE 同时持有多个模块的 JSON 快照，
        # 业务动作（如改派同时落改派凭据与运单改派标记）在同一事务内提交。
        self.multi_active = ContextVar("workbench_multi_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def edit(self, module):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records = self.read(db, module)
            token = self.active.set((db, module, records))
            try:
                yield records
                db.execute(
                    "UPDATE modules SET records=? WHERE name=?",
                    (json.dumps(records, ensure_ascii=False), module),
                )
            finally:
                self.active.reset(token)

    @contextmanager
    def edit_many(self, modules: list[str]):
        """跨模块写事务：所有模块的记录快照在同一个连接/事务中读出并在退出时统一落库。

        先执行 BEGIN IMMEDIATE 拿到写锁再读快照，因此并发请求会在锁上排队，
        后到者读到的是前者已提交的结果——名额检查与分配因此是原子的。
        """
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            snapshots = {module: self.read(db, module) for module in modules}
            token = self.multi_active.set((db, snapshots))
            try:
                yield snapshots
                for module, records in snapshots.items():
                    db.execute(
                        "UPDATE modules SET records=? WHERE name=?",
                        (json.dumps(records, ensure_ascii=False), module),
                    )
                db.commit()
            except Exception:
                db.rollback()
                raise
            finally:
                self.multi_active.reset(token)

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(SEED_ROWS)

    def rows(self, module):
        multi = self.multi_active.get()
        if multi is not None:
            db, snapshots = multi
            if module in snapshots:
                return snapshots[module]
            return self.read(db, module)
        active = self.active.get()
        if active:
            db, current, records = active
            return records if module == current else self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
