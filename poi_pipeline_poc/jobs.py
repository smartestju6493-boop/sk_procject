"""
단일 워커 작업 큐.
OCR + LLM 은 GPU/메모리를 많이 써서 동시에 여러 개 돌리면 OOM 이 나므로, 작업을 한 줄로 세워 하나씩 처리한다.
작업 상태는 메모리에 보관 (POC). 서버 재시작 시 사라짐.
"""
from __future__ import annotations

import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime


class JobManager:
    def __init__(self, max_keep: int = 500):
        self._tasks: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="menu-worker")
        self._max_keep = max_keep

    def submit(self, kind: str, fn, *args, **meta) -> str:
        task_id = str(uuid.uuid4())
        with self._lock:
            self._tasks[task_id] = {
                "task_id": task_id,
                "kind": kind,
                "status": "pending",
                "progress": {"done": 0, "total": 0, "message": "대기 중"},
                "result": None,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                **meta,
            }
            self._trim()

        def progress(done: int, total: int, message: str = ""):
            self.update(task_id, status="processing", progress={"done": done, "total": total, "message": message})

        def runner():
            self.update(task_id, status="processing")
            try:
                result = fn(*args, progress=progress)
                status = "error" if isinstance(result, dict) and result.get("error") else "completed"
                self.update(task_id, status=status, result=result)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self.update(task_id, status="error", result={"error": str(e)})

        self._pool.submit(runner)
        return task_id

    def update(self, task_id: str, **fields):
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id].update(fields)
                self._tasks[task_id]["updated_at"] = datetime.now().isoformat(timespec="seconds")

    def get(self, task_id: str) -> dict | None:
        with self._lock:
            t = self._tasks.get(task_id)
            return dict(t) if t else None

    def active_for(self, poi_id: str) -> list[dict]:
        with self._lock:
            return [dict(t) for t in self._tasks.values() if t.get("poi_id") == poi_id and t["status"] in ("pending", "processing")]

    def _trim(self):
        if len(self._tasks) > self._max_keep:
            done = [k for k, v in self._tasks.items() if v["status"] in ("completed", "error")]
            for k in done[: len(self._tasks) - self._max_keep]:
                self._tasks.pop(k, None)


jobs = JobManager()
