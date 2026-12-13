"""Local stand-ins for Azure Storage (Table, Queue, Blob).

In production these are the azure-data-tables, azure-storage-queue and
azure-storage-blob SDK clients. Locally they are backed by a SQLite file and a
folder under state/, with method names kept close to the real SDKs so code moves
over with minimal change.

    Azure                         Local stand-in
    TableClient                   TableClient   (rows keyed by PartitionKey + RowKey)
    QueueClient                   QueueClient   (at-least-once delivery, dequeue_count, poison queue)
    BlobServiceClient container   BlobContainer (files under state/blobs/<container>/)
"""
import json
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path

STATE = Path(__file__).resolve().parents[1] / "state"
DB = STATE / "azure_local.db"


class ResourceNotFoundError(Exception):
    """Raised like azure.core.exceptions.ResourceNotFoundError."""


def _con():
    STATE.mkdir(exist_ok=True)
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE IF NOT EXISTS tables (tbl TEXT, pk TEXT, rk TEXT, body TEXT, PRIMARY KEY (tbl, pk, rk));
        CREATE TABLE IF NOT EXISTS queue (id TEXT PRIMARY KEY, q TEXT, content TEXT, dequeue_count INTEGER,
                                          seq INTEGER);
    """)
    return con


# ------------------------------------------------------------------ Table storage
class TableClient:
    def __init__(self, table_name):
        self.table_name = table_name

    def upsert_entity(self, entity):
        pk, rk = str(entity["PartitionKey"]), str(entity["RowKey"])
        with _con() as con:
            con.execute("INSERT OR REPLACE INTO tables VALUES (?,?,?,?)",
                        (self.table_name, pk, rk, json.dumps(entity)))

    def get_entity(self, partition_key, row_key):
        with _con() as con:
            r = con.execute("SELECT body FROM tables WHERE tbl=? AND pk=? AND rk=?",
                            (self.table_name, str(partition_key), str(row_key))).fetchone()
        if not r:
            raise ResourceNotFoundError(f"{self.table_name}: {partition_key}/{row_key}")
        return json.loads(r["body"])

    def delete_entity(self, partition_key, row_key):
        with _con() as con:
            con.execute("DELETE FROM tables WHERE tbl=? AND pk=? AND rk=?",
                        (self.table_name, str(partition_key), str(row_key)))

    def list_entities(self, partition_key=None):
        sql, args = "SELECT body FROM tables WHERE tbl=?", [self.table_name]
        if partition_key is not None:
            sql += " AND pk=?"
            args.append(str(partition_key))
        with _con() as con:
            return [json.loads(r["body"]) for r in con.execute(sql + " ORDER BY pk, rk", args)]


# ------------------------------------------------------------------ Queue storage
@dataclass
class QueueMessage:
    id: str
    content: str
    dequeue_count: int


class QueueClient:
    """At-least-once queue. A received message stays on the queue until delete_message
    is called; if processing fails it is delivered again (dequeue_count goes up)."""

    def __init__(self, queue_name):
        self.queue_name = queue_name

    def send_message(self, content):
        with _con() as con:
            seq = con.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM queue").fetchone()[0]
            con.execute("INSERT INTO queue VALUES (?,?,?,?,?)",
                        (str(uuid.uuid4()), self.queue_name, content, 0, seq))

    def receive_message(self):
        with _con() as con:
            r = con.execute("SELECT * FROM queue WHERE q=? ORDER BY seq LIMIT 1", (self.queue_name,)).fetchone()
            if not r:
                return None
            con.execute("UPDATE queue SET dequeue_count = dequeue_count + 1, "
                        "seq = (SELECT MAX(seq) + 1 FROM queue) WHERE id=?", (r["id"],))
        return QueueMessage(r["id"], r["content"], r["dequeue_count"] + 1)

    def delete_message(self, message):
        with _con() as con:
            con.execute("DELETE FROM queue WHERE id=?", (message.id,))

    def move_to_poison(self, message):
        with _con() as con:
            con.execute("UPDATE queue SET q=? WHERE id=?", (self.queue_name + "-poison", message.id))

    def peek_messages(self):
        with _con() as con:
            return [QueueMessage(r["id"], r["content"], r["dequeue_count"])
                    for r in con.execute("SELECT * FROM queue WHERE q=? ORDER BY seq", (self.queue_name,))]


# ------------------------------------------------------------------ Blob storage
class BlobContainer:
    def __init__(self, container_name):
        self.root = STATE / "blobs" / container_name
        self.root.mkdir(parents=True, exist_ok=True)

    def upload_blob(self, name, data, overwrite=True):
        p = self.root / name
        if p.exists() and not overwrite:
            raise FileExistsError(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data if isinstance(data, str) else json.dumps(data, indent=1))

    def download_blob(self, name):
        p = self.root / name
        if not p.exists():
            raise ResourceNotFoundError(name)
        return p.read_text()

    def list_blobs(self, prefix=""):
        return sorted(str(p.relative_to(self.root)).replace("\\", "/")
                      for p in self.root.rglob("*") if p.is_file()
                      and str(p.relative_to(self.root)).replace("\\", "/").startswith(prefix))
