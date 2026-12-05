#!/usr/bin/env python3
"""Rhino MCP 的 slot 登記表：一個 agent 一個 slot，同一個專案可以同時有好幾個 agent。

身分是（專案、owner、router、role）：主 agent 的 role 是 main，它分給子 agent 的 slot 用 sub-1、sub-2…。
真正不能重複的是 Rhino 的 PID 和 port；slot 的名稱（aardvark、armadillo）每個 router 各自從頭取，不同 agent 會同名，不拿來比。
同一個專案的每個 lease 要寫各自的 write_scope（負責的圖層或範圍），兩個一樣就拒絕。
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone


SCHEMA_VERSION = 1
POLICY = "one-slot-per-agent"
MAX_SLOTS_PER_OWNER = 3  # 主 agent 1 個、子 agent 2 個；更多要使用者同意


class LeaseError(RuntimeError):
    pass


class LeaseConflict(LeaseError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def find_repo_root(start: Path) -> Path:
    for candidate in (start, *start.parents):
        if (candidate / "workspace.json").is_file():
            return candidate
    raise LeaseError("找不到 workspace.json；請用 --repo-root 指定工作框架根目錄。")


class FileLock:
    def __init__(self, path: Path, timeout_seconds: float = 5.0):
        self.path = path
        self.timeout_seconds = timeout_seconds
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+b")
        self.handle.seek(0, os.SEEK_END)
        if self.handle.tell() == 0:
            self.handle.write(b"0")
            self.handle.flush()
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            try:
                self.handle.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    self.handle.close()
                    self.handle = None
                    raise LeaseError("lease ledger 正由另一個工作階段更新，5 秒內無法取得鎖。")
                time.sleep(0.05)

    def __exit__(self, exc_type, exc_value, traceback):
        if self.handle is None:
            return
        self.handle.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        self.handle.close()


class LeaseLedger:
    def __init__(self, repo_root: Path):
        self.repo_root = repo_root.resolve()
        self.state_dir = self.repo_root / ".runtime" / "rhino-mcp"
        self.state_path = self.state_dir / "leases.json"
        self.lock_path = self.state_dir / "leases.lock"

    @staticmethod
    def empty_state() -> dict:
        return {"schema_version": SCHEMA_VERSION, "policy": POLICY, "leases": []}

    def _read(self) -> dict:
        if not self.state_path.exists():
            return self.empty_state()
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise LeaseError(f"無法讀取 lease ledger：{exc}") from exc
        if state.get("schema_version") != SCHEMA_VERSION or not isinstance(state.get("leases"), list):
            raise LeaseError("lease ledger schema 不相容；停止操作，不自動改寫。")
        return state

    def _write(self, state: dict) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix="leases-", suffix=".tmp", dir=self.state_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.state_path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def list_leases(self) -> list[dict]:
        with FileLock(self.lock_path):
            return list(self._read()["leases"])

    def claim(self, candidate: dict) -> dict:
        with FileLock(self.lock_path):
            state = self._read()
            leases = state["leases"]
            identity = (candidate["project"], candidate["owner"], candidate["router_id"], candidate["role"])
            for lease in leases:
                existing_identity = (lease["project"], lease["owner"], lease["router_id"], lease["role"])
                if existing_identity == identity:
                    resources = ("slot_id", "rhino_pid", "port")
                    if all(lease[key] == candidate[key] for key in resources):
                        return lease
                    raise LeaseConflict(
                        f"同一個 agent（owner/router/role）已經有 lease {lease['lease_id']}：一個 agent 用同一個 slot，"
                        f"要換 slot 先 release；要多一個 slot 給子 agent 就用不同的 role（sub-1、sub-2…）。"
                    )
                collisions = [key for key in ("rhino_pid", "port") if lease[key] == candidate[key]]
                if collisions:
                    joined = ", ".join(collisions)
                    raise LeaseConflict(
                        f"資源衝突（{joined}）：這個 Rhino 已經是 lease {lease['lease_id']} 的"
                        f"（專案 {lease['project']}、owner {lease['owner']}、role {lease['role']}）。"
                    )
                if lease["project"] == candidate["project"] and lease["write_scope"] == candidate["write_scope"]:
                    raise LeaseConflict(
                        f"專案 {candidate['project']} 已經有 lease {lease['lease_id']} 的寫入範圍是「{lease['write_scope']}」："
                        f"同一個專案的每個 agent 要寫各自負責的範圍（--write-scope，例如圖層或樓層），不能一樣。"
                    )
            same_owner = sum(1 for item in leases if item["owner"] == candidate["owner"])
            allowed = max(MAX_SLOTS_PER_OWNER, int(candidate.get("approved_slots") or 0))
            if same_owner + 1 > allowed:
                raise LeaseConflict(
                    f"這個工作階段（owner {candidate['owner']}）已經有 {same_owner} 個 slot，預設最多 {MAX_SLOTS_PER_OWNER} 個。"
                    f"要再開先問使用者；使用者同意後加 --user-approved-slots <同意的總數>。"
                )
            lease = {
                "lease_id": str(uuid.uuid4()),
                "project": candidate["project"],
                "owner": candidate["owner"],
                "client": candidate["client"],
                "router_id": candidate["router_id"],
                "role": candidate["role"],
                "slot_id": candidate["slot_id"],
                "rhino_pid": candidate["rhino_pid"],
                "port": candidate["port"],
                "document": candidate["document"],
                "write_scope": candidate["write_scope"],
                "claimed_at": utc_now(),
                "verified_at": None,
            }
            leases.append(lease)
            self._write(state)
            return lease

    def verify(self, lease_id: str, owner: str, actual: dict) -> dict:
        with FileLock(self.lock_path):
            state = self._read()
            lease = next((item for item in state["leases"] if item["lease_id"] == lease_id), None)
            if lease is None:
                raise LeaseError(f"找不到 lease：{lease_id}")
            if lease["owner"] != owner:
                raise LeaseConflict("owner 不符；不得驗證或接管其他工作階段的 lease。")
            mismatches = [
                key for key in ("slot_id", "rhino_pid", "port") if lease[key] != actual[key]
            ]
            if mismatches:
                raise LeaseConflict("實際 Rhino 與 lease 不符：" + ", ".join(mismatches))
            lease["verified_at"] = utc_now()
            self._write(state)
            return lease

    def release(self, lease_id: str, owner: str) -> dict:
        with FileLock(self.lock_path):
            state = self._read()
            index = next(
                (index for index, item in enumerate(state["leases"]) if item["lease_id"] == lease_id),
                None,
            )
            if index is None:
                raise LeaseError(f"找不到 lease：{lease_id}")
            lease = state["leases"][index]
            if lease["owner"] != owner:
                raise LeaseConflict("owner 不符；不得釋放其他工作階段的 lease。")
            state["leases"].pop(index)
            self._write(state)
            return lease


def pid_alive(pid: int):
    """Rhino 程序還在不在。查不出來回傳 None。不用 os.kill：Windows 上它會結束程序。"""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except OSError:
            return None
    try:
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))     # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259                                    # STILL_ACTIVE
    except Exception:
        return None


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("必須是正整數")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Rhino MCP 的 slot 登記：一個 agent 一個 slot。")
    parser.add_argument("--repo-root", type=Path, help="工作框架根目錄；預設向上尋找 workspace.json。")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="列出目前 lease。")
    list_parser.add_argument("--json", action="store_true", help="輸出 JSON。")

    claim = subparsers.add_parser("claim", help="登記這個 agent 的 slot。")
    claim.add_argument("--project", required=True)
    claim.add_argument("--owner", required=True, help="工作階段識別，例如 codex:<session>。")
    claim.add_argument("--client", required=True, choices=("codex", "claude", "other"))
    claim.add_argument("--router-id", required=True, help="原生 router 的本工作階段識別。")
    claim.add_argument("--role", default="main", help="主 agent 是 main；分給子 agent 的 slot 用 sub-1、sub-2…")
    claim.add_argument("--slot", dest="slot_id", required=True)
    claim.add_argument("--rhino-pid", type=positive_int, required=True)
    claim.add_argument("--port", type=positive_int, required=True)
    claim.add_argument("--document", default="")
    claim.add_argument("--user-approved-slots", dest="approved_slots", type=positive_int, default=0,
                       help="使用者同意這個工作階段同時開的 slot 總數；預設上限是 3，超過才需要給")
    claim.add_argument("--write-scope", default="document", help="這個 agent 負責的範圍（圖層、樓層）；同一個專案不能重複")

    verify = subparsers.add_parser("verify", help="用 list_slots 的實際值驗證 lease。")
    verify.add_argument("--lease-id", required=True)
    verify.add_argument("--owner", required=True)
    verify.add_argument("--slot", dest="slot_id", required=True)
    verify.add_argument("--rhino-pid", type=positive_int, required=True)
    verify.add_argument("--port", type=positive_int, required=True)

    release = subparsers.add_parser("release", help="釋放自己持有的 lease。")
    release.add_argument("--lease-id", required=True)
    release.add_argument("--owner", required=True)
    return parser


def print_lease(lease: dict) -> None:
    print(json.dumps(lease, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        root = args.repo_root.resolve() if args.repo_root else find_repo_root(Path.cwd().resolve())
        ledger = LeaseLedger(root)
        if args.command == "list":
            leases = ledger.list_leases()
            if args.json:
                for lease in leases:
                    lease["rhino_alive"] = pid_alive(lease["rhino_pid"])
                print(json.dumps({"schema_version": SCHEMA_VERSION, "policy": POLICY, "leases": leases}, ensure_ascii=False, indent=2))
            elif not leases:
                print("目前沒有 Rhino MCP lease。")
            else:
                for lease in leases:
                    alive = pid_alive(lease["rhino_pid"])
                    note = "" if alive else ("  ← Rhino 程序已經不在，問過使用者後 release" if alive is False else "  （查不出程序在不在）")
                    print(
                        f"{lease['lease_id']}  project={lease['project']}  role={lease['role']}  "
                        f"slot={lease['slot_id']}  pid={lease['rhino_pid']}  port={lease['port']}  owner={lease['owner']}  "
                        f"scope={lease['write_scope']}{note}"
                    )
        elif args.command == "claim":
            print_lease(ledger.claim(vars(args)))
        elif args.command == "verify":
            print_lease(
                ledger.verify(
                    args.lease_id,
                    args.owner,
                    {"slot_id": args.slot_id, "rhino_pid": args.rhino_pid, "port": args.port},
                )
            )
        elif args.command == "release":
            print_lease(ledger.release(args.lease_id, args.owner))
        return 0
    except LeaseError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
