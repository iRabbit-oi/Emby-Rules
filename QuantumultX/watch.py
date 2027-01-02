"""Read-only check of the public upstream. No device profile or access token is used."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import urllib.request

SOURCE = "https://ddgksf2013.top/Profile/QuantumultX.conf"
ROOT = Path(__file__).resolve().parent
REMOTE = ("filter_remote", "rewrite_remote")
OTHER = ("general", "dns", "policy", "filter_local", "rewrite_local", "mitm", "task_local", "http_backend")


def digest(rows):
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()


def snapshot(content):
    """Store only public URL metadata and checksums. Never mirror an upstream script."""
    text = content.decode("utf-8-sig").replace("\r\n", "\n")
    version = re.search(r"(?m)^//\s*@ConfigVersion\s+.*?\((V\d+)\)", text)
    if not version or not re.search(r"(?m)^//\s*@Author\s+@ddgksf2013\s*$", text):
        raise ValueError("Unrecognized upstream")
    parts = {}
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";", "//")):
            continue
        header = re.fullmatch(r"\[([\w-]+)\]", line)
        if header:
            section = header[1].lower()
            if section in parts:
                raise ValueError("Duplicate section")
            parts[section] = []
        elif section:
            parts[section].append(line)
    if not all(k in parts for k in REMOTE + OTHER) or not any(
            s.lower().startswith("final,") for s in parts["filter_local"]):
        raise ValueError("Missing sections or final rule")
    data = {"source": SOURCE, "version": version[1]}
    for kind in REMOTE:
        rows = []
        for line in parts[kind]:
            url = line.split(",", 1)[0].strip()
            opt = re.search(r"(?:^|,)\s*opt-parser\s*=\s*(true|false)\s*(?:,|$)", line)
            if not re.fullmatch(r"https://[A-Za-z0-9.-]+/[A-Za-z0-9./_-]+", url) or not opt:
                raise ValueError("Resource format changed. Review manually")
            rows.append([url, opt[1] == "true"])
        if not rows or len(rows) != len({x[0] for x in rows}):
            raise ValueError("Empty or duplicate resource list")
        data[kind] = rows
    data["checksums"] = {k: digest(parts[k]) for k in REMOTE + OTHER}
    return data


def fetch():
    class LocalRedirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not newurl.startswith("https://ddgksf2013.top/"):
                raise ValueError("Unexpected redirect")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    handler = urllib.request.HTTPSHandler(context=ssl.create_default_context())
    request = urllib.request.Request(SOURCE, headers={"User-Agent": "QuantumultX-update-check/1", "Cache-Control": "no-cache"})
    with urllib.request.build_opener(LocalRedirects(), handler).open(request, timeout=25) as response:
        body = response.read(512001)
        if response.status != 200 or len(body) > 512000:
            raise ValueError("Unexpected response")
    return snapshot(body)


def compare(old, new):
    notes = []
    for key in REMOTE + OTHER:
        if old["checksums"][key] == new["checksums"][key]:
            continue
        if key in REMOTE:
            before, after = dict(old[key]), dict(new[key])
            changed = sum(before[k] != after[k] for k in before.keys() & after.keys())
            notes.append(f"{key}  新增地址 {len(after.keys()-before.keys())}，移除地址 {len(before.keys()-after.keys())}，解析开关变化 {changed}，其余参数或顺序请核对原文。")
        else:
            notes.append(f"{key}  有变化，保留本地设置。")
    if old["version"] != new["version"] and not notes:
        notes.append("版本号变化，未检测到受监测配置段变化。")
    return notes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--show-public", action="store_true", help="print the public baseline for review")
    args = parser.parse_args()
    current = fetch()
    if args.show_public:
        print(json.dumps(current, indent=2))
        return
    base = json.loads((ROOT / "baseline.json").read_text(encoding="utf-8"))
    notes = compare(base, current)
    status = "需核对" if notes else "无变化"
    message = f"墨鱼 {base['version']} → {current['version']} · {status}\n\n" + "\n\n".join(notes)
    print(message)
    if notes:
        print("::notice::Upstream configuration changed. Review required.")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(message + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        raise SystemExit("Public check failed. Last known settings retained. " + type(err).__name__) from None
