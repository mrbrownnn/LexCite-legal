"""scripts/backup.sh + verify_backup.sh với lệnh ngoài giả lập (pg_dump, psql, gpg, age, rclone, aws) trong PATH."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="cần bash")

STUBS = {
    "pg_dump": 'echo "DUMPDATA"\n',
    "createdb": 'echo "createdb $*" >>"$STUB_LOG"\n',
    "dropdb": 'echo "dropdb $*" >>"$STUB_LOG"\n',
    "pg_restore": 'data="$(cat)"; echo "restore $data" >>"$STUB_LOG"; [ "$data" = "DUMPDATA" ]\n',
    "psql": """sql="${@: -1}"
case "$sql" in
  *to_regclass*) echo t ;;
  *"count(*) FROM "*) t="${sql##*FROM }"; v="ROWS_$t"; echo on; echo "${!v:-5}" ;;
esac
""",
    # gpg giả: "mã hóa" = thêm tiền tố; kiểm tra mật khẩu đọc từ fd 3.
    "gpg": """read -r pass <&3; [ "$pass" = "$STUB_PASS" ] || { echo "sai mật khẩu" >&2; exit 2; }
out=""; mode=""; prev=""
for a in "$@"; do
  [ "$prev" = "-o" ] && out="$a"
  case "$a" in --symmetric) mode=enc ;; --decrypt) mode=dec ;; esac
  prev="$a"; last="$a"
done
if [ "$mode" = enc ]; then { printf 'GPG:'; cat "$last"; } >"$out"; else sed 's/^GPG://' "$last" >"$out"; fi
""",
    "age": """out=""; mode=enc; prev=""
for a in "$@"; do
  [ "$prev" = "-o" ] && out="$a"
  [ "$a" = "-d" ] && mode=dec
  prev="$a"; last="$a"
done
if [ "$mode" = enc ]; then { printf 'AGE:'; cat "$last"; } >"$out"; else sed 's/^AGE://' "$last" >"$out"; fi
""",
    "rclone": """cmd="$1"; shift
case "$cmd" in
  copyto) if [[ "$1" == *:* ]]; then cp "$REMOTE_DIR/${1##*/}" "$2"; else cp "$1" "$REMOTE_DIR/${2##*/}"; fi ;;
  lsf) ls -1 "$REMOTE_DIR" ;;
  deletefile) rm -f "$REMOTE_DIR/${1##*/}"; echo "deleted ${1##*/}" >>"$STUB_LOG" ;;
esac
""",
    "aws": """shift; cmd="$1"; shift
[ "$1" = "--only-show-errors" ] && shift
case "$cmd" in
  cp) if [[ "$1" == s3://* ]]; then cp "$REMOTE_DIR/${1##*/}" "$2"; else cp "$1" "$REMOTE_DIR/${2##*/}"; fi ;;
  ls) for f in $(ls -1 "$REMOTE_DIR"); do echo "2026-01-01 00:00:00 10 $f"; done ;;
  rm) rm -f "$REMOTE_DIR/${1##*/}"; echo "deleted ${1##*/}" >>"$STUB_LOG" ;;
esac
""",
}


OLD = "legal-20200101-000000.dump.gpg"


def new_remote(env: dict) -> list[Path]:
    return sorted(p for p in Path(env["REMOTE_DIR"]).glob("legal-*") if p.name != OLD)


@pytest.fixture
def env(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in STUBS.items():
        p = bin_dir / name
        p.write_text("#!/usr/bin/env bash\n" + body)
        p.chmod(0o755)
    remote = tmp_path / "remote"
    remote.mkdir()
    (remote / OLD).write_text("old")
    (remote / "notes.txt").write_text("không phải bản sao lưu")
    return {
        "PATH": f"{bin_dir}:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(tmp_path), "PG_MODE": "local",
        "BACKUP_DIR": str(tmp_path / "backups"), "STUB_LOG": str(tmp_path / "stub.log"), "REMOTE_DIR": str(remote),
        "STUB_PASS": "s3cret",
    }


def run(script: str, env: dict, *args: str, **extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([BASH, str(ROOT / "scripts" / script), *args], check=False, env={**env, **extra},
                          cwd=ROOT, capture_output=True, text=True, timeout=60)


def test_backup_encrypts_uploads_and_prunes_remote(env):
    r = run("backup.sh", env, BACKUP_REMOTE="r2:legal/prod", BACKUP_PASSPHRASE="s3cret")
    assert r.returncode == 0, r.stderr
    backups = Path(env["BACKUP_DIR"])
    local = list(backups.glob("legal-*.dump"))
    assert len(local) == 1 and local[0].read_text() == "DUMPDATA\n"
    remote = Path(env["REMOTE_DIR"])
    uploaded = new_remote(env)
    assert len(uploaded) == 1 and uploaded[0].name.endswith(".dump.gpg")
    assert uploaded[0].read_text().startswith("GPG:")
    assert not (remote / OLD).exists()                                   # quá BACKUP_REMOTE_KEEP_DAYS
    assert (remote / "notes.txt").exists()                               # file lạ không bị đụng
    assert not list(backups.glob("*.gpg"))                               # bản mã hóa tạm đã xóa
    assert (backups / ".last_backup").read_text().strip().isdigit()


def test_backup_refuses_plaintext_offsite(env):
    r = run("backup.sh", env, BACKUP_REMOTE="r2:legal/prod")
    assert r.returncode == 1 and "mã hóa" in r.stderr
    assert not new_remote(env)


def test_verify_from_remote_with_age(env):
    r = run("backup.sh", env, BACKUP_REMOTE="s3://bucket/prod", BACKUP_AGE_RECIPIENTS="age1abc,age1def",
            BACKUP_REMOTE_KEEP_DAYS="0")
    assert r.returncode == 0, r.stderr
    assert (Path(env["REMOTE_DIR"]) / OLD).exists()                      # KEEP_DAYS=0: không xóa
    assert new_remote(env)[0].name.endswith(".dump.age")
    shutil.rmtree(env["BACKUP_DIR"])
    r = run("verify_backup.sh", env, VERIFY_FROM_REMOTE="1", BACKUP_REMOTE="s3://bucket/prod",
            BACKUP_AGE_IDENTITY="/dev/null")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "restore DUMPDATA" in Path(env["STUB_LOG"]).read_text()
    assert "legal_chunks" in r.stdout
    assert (Path(env["BACKUP_DIR"]) / ".last_verify_ok").exists()
    assert "dropdb --if-exists verify_" in Path(env["STUB_LOG"]).read_text()


def test_verify_fails_below_min_rows(env):
    assert run("backup.sh", env).returncode == 0
    r = run("verify_backup.sh", env, VERIFY_MIN_ROWS="legal_chunks=10", ROWS_legal_chunks="3")
    assert r.returncode == 1
    assert "< 10" in r.stdout
    assert not (Path(env["BACKUP_DIR"]) / ".last_verify_ok").exists()


def test_verify_wrong_passphrase_fails(env):
    assert run("backup.sh", env, BACKUP_REMOTE="r2:x", BACKUP_PASSPHRASE="s3cret").returncode == 0
    name = new_remote(env)[0]
    r = run("verify_backup.sh", env, str(name), BACKUP_PASSPHRASE="wrong", STUB_PASS="s3cret")
    assert r.returncode != 0


@pytest.mark.skipif(os.name == "nt", reason="bash")
def test_restore_script_untouched_mode(env):
    # restore.sh vẫn dùng _pg.sh: chế độ dry-run khôi phục vào <db>_restore rồi dừng.
    assert run("backup.sh", env).returncode == 0
    dump = next(Path(env["BACKUP_DIR"]).glob("legal-*.dump"))
    r = run("restore.sh", env, str(dump), "--dry-run")
    assert r.returncode == 0, r.stderr
    assert "createdb legal_restore" in Path(env["STUB_LOG"]).read_text()
