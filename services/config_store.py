# -*- coding: utf-8 -*-
"""配置持久化：SQLite 存储 + JSON 导入导出（原子写）"""
import json
import os
import sqlite3
import tempfile

from logger.app_logger import get_app_logger

_TABLES = ("cameras", "servers", "tasks")


class ConfigStore:
    """集中数据层：cameras / servers / tasks 三张实体表 + settings 键值表

    实体表结构为 (id TEXT PRIMARY KEY, data TEXT-JSON)，
    模型字段变更无需迁移表结构，向后兼容（缺失字段走 dataclass 默认值）。
    """

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._init_tables()
        self.log = get_app_logger()

    def _init_tables(self):
        cur = self._conn.cursor()
        for t in _TABLES:
            cur.execute(
                f"CREATE TABLE IF NOT EXISTS {t} "
                f"(id TEXT PRIMARY KEY, data TEXT NOT NULL)")
        cur.execute("CREATE TABLE IF NOT EXISTS settings "
                    "(key TEXT PRIMARY KEY, value TEXT)")
        self._conn.commit()

    # ---------- 实体 CRUD ----------
    def upsert(self, table: str, item_id: str, data: dict):
        assert table in _TABLES
        self._conn.execute(
            f"INSERT INTO {table}(id, data) VALUES(?, ?) "
            f"ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (item_id, json.dumps(data, ensure_ascii=False)))
        self._conn.commit()

    def delete(self, table: str, item_id: str):
        assert table in _TABLES
        self._conn.execute(f"DELETE FROM {table} WHERE id=?", (item_id,))
        self._conn.commit()

    def load_all(self, table: str) -> list:
        assert table in _TABLES
        rows = self._conn.execute(f"SELECT data FROM {table}").fetchall()
        result = []
        for (data,) in rows:
            try:
                result.append(json.loads(data))
            except json.JSONDecodeError:
                self.log.warning("配置记录解析失败，已跳过 (%s)", table)
        return result

    # ---------- 设置项 ----------
    def get_setting(self, key: str, default: str = "") -> str:
        row = self._conn.execute(
            "SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row and row[0] is not None else default

    def set_setting(self, key: str, value: str):
        self._conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)))
        self._conn.commit()

    def all_settings(self) -> dict:
        rows = self._conn.execute("SELECT key, value FROM settings").fetchall()
        return {k: v for k, v in rows}

    # ---------- 导入导出 ----------
    def export_json(self, path: str) -> bool:
        """全量配置导出为 JSON（原子写，防止半途损坏）"""
        payload = {
            "version": 1,
            "cameras": self.load_all("cameras"),
            "servers": self.load_all("servers"),
            "tasks": self.load_all("tasks"),
            "settings": self.all_settings(),
        }
        try:
            d = os.path.dirname(os.path.abspath(path)) or "."
            fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            self.log.info("配置已导出到 %s", path)
            return True
        except OSError as e:
            self.log.error("配置导出失败: %s", e)
            return False

    def import_json(self, path: str) -> dict:
        """从 JSON 导入配置（按 id 覆盖合并），返回导入数量统计"""
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        counts = {}
        for table in _TABLES:
            items = payload.get(table) or []
            n = 0
            for item in items:
                if isinstance(item, dict) and item.get("id"):
                    self.upsert(table, item["id"], item)
                    n += 1
            counts[table] = n
        for k, v in (payload.get("settings") or {}).items():
            self.set_setting(k, v)
        self.log.info("配置导入完成: %s", counts)
        return counts

    def close(self):
        try:
            self._conn.close()
        except sqlite3.Error:
            pass
