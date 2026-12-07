"""HTTP の取得。標準ライブラリだけで動かすため、curl を呼び出す。"""
import atexit
import os
import subprocess
import tempfile

UA = "Mozilla/5.0 (tayori)"
SYSTEM_ROOTS = "/System/Library/Keychains/SystemRootCertificates.keychain"
MAX_BYTES = 20 * 1024 * 1024  # いちばん大きい CISA KEV でも 2 MB ほど
_ca_bundle = False # False: まだ作っていない / None: 作れなかった / str: バンドルのパス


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


def curl_command(url, with_headers=False):
    """curl の引数を組み立てる。ヘッダーの中身は引数に入れず、標準入力から渡す。"""
    if not url.startswith("https://"):
        raise ValueError(f"https 以外の URL は取得しない: {url}")
    # https だけを許し、リダイレクト先も https に限る。大きすぎる応答は途中で打ち切る
    cmd = ["curl", "-sSf", "--compressed", "-m", "60", "-A", UA,
           "--proto", "=https", "--proto-redir", "=https", "--max-filesize", str(MAX_BYTES)]
    if with_headers:
        # トークンを ps から見えないようにする。別のホストに送らないよう、リダイレクトも追わない
        cmd += ["-H", "@-"]
    else:
        cmd += ["-L", "--max-redirs", "5"]
    if ca_bundle():
        cmd += ["--cacert", ca_bundle()]
    return cmd + ["--url", url]


def fetch(url, headers=()):
    # urllib はプロキシ経由で接続が切れることがあるため curl を使う
    cmd = curl_command(url, bool(headers))
    try:
        data = subprocess.run(cmd, check=True, capture_output=True,
                              input="\n".join(headers).encode("utf-8") if headers else None).stdout
    except subprocess.CalledProcessError as e:
        detail = e.stderr.decode("utf-8", "replace").strip() or f"curl exit {e.returncode}"
        raise RuntimeError(detail) from None
    if len(data) > MAX_BYTES:  # 圧縮された応答は、展開後の大きさでも確かめる
        raise RuntimeError(f"応答が大きすぎる（{len(data)} バイト）")
    return data
