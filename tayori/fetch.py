"""HTTP の取得。標準ライブラリだけで動かすため、curl を呼び出す。"""
import atexit
import os
import subprocess
import tempfile

UA = "Mozilla/5.0 (tayori)"
SYSTEM_ROOTS = "/System/Library/Keychains/SystemRootCertificates.keychain"
_ca_bundle = False  # False: まだ作っていない / None: 作れなかった / str: バンドルのパス


def ca_bundle():
    # /usr/bin/curl が見る /etc/ssl/cert.pem には GlobalSign Root R46（IPA が使用）などがないため、
    # macOS キーチェーンのルート証明書を足した CA バンドルを作る。作れなければ curl の既定に任せる
    global _ca_bundle
    if _ca_bundle is not False:
        return _ca_bundle
    try:
        roots = subprocess.run(["security", "find-certificate", "-a", "-p", SYSTEM_ROOTS],
                               check=True, capture_output=True).stdout
        with open("/etc/ssl/cert.pem", "rb") as f:
            roots += b"\n" + f.read()
    except (OSError, subprocess.CalledProcessError):
        _ca_bundle = None
        return None
    f = tempfile.NamedTemporaryFile(prefix="tayori_ca_", suffix=".pem", delete=False)
    with f:
        f.write(roots)
    atexit.register(os.unlink, f.name)
    _ca_bundle = f.name
    return _ca_bundle


def fetch(url, headers=()):
    # urllib はプロキシ経由で接続が切れることがあるため curl を使う
    cmd = ["curl", "-sSfL", "--compressed", "-m", "60", "-A", UA, url]
    if ca_bundle():
        cmd += ["--cacert", ca_bundle()]
    for h in headers:
        cmd += ["-H", h]
    try:
        return subprocess.run(cmd, check=True, capture_output=True).stdout
    except subprocess.CalledProcessError as e:
        # 既定のメッセージはコマンド全体（トークン入りのヘッダーを含む）を出すので、curl の言い分だけにする
        detail = e.stderr.decode("utf-8", "replace").strip() or f"curl exit {e.returncode}"
        raise RuntimeError(detail) from None
