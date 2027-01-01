#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 GameHub 下载页与安装包发布到 GitHub：
  1) 新建/复用公开仓库
  2) 推送 index.html（按钮指向 Release 固定下载地址）
  3) 创建 Release 并上传 APK/EXE
  4) 开启 GitHub Pages

授权：设备流拿到的 token 存于 ~/.config/gamehub/gh_token（或环境变量 GH_TOKEN）。
用法：
  python3 deploy_github.py init      # 建仓 + 页面 + Release + Pages
  python3 deploy_github.py upload    # 上传二进制资产（较慢）
  python3 deploy_github.py all       # 全部
"""
import base64
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

OWNER = "Summy-hm"
REPO = "gamehub-download"
VERSION = "2.13.1"
TAG = "v" + VERSION
ROOT = pathlib.Path("/home/user/Doubao/chats/38460039770071554")
SITE = ROOT / "gamehub-site" / "index.html"

ASSETS = [
    ("Gamehub_v%s.apk" % VERSION, ROOT / ("Gamehub_v%s.apk" % VERSION), ""),
    ("Gamehub_v%s.exe" % VERSION,
     ROOT / "GameHubExe" / "dist" / ("Gamehub_v%s.exe" % VERSION), ""),
    ("SHA256SUMS.txt",
     ROOT / "gamehub-site" / "release-assets" / "SHA256SUMS.txt", ""),
    ("BUILD-INFO.txt",
     ROOT / "gamehub-site" / "release-assets" / "BUILD-INFO.txt", ""),
]

RELEASE_BODY = """## GameHub v{ver}

### Android（在线壳，versionCode 17）
- `Gamehub_v{ver}.apk`：本版改为 WebView 在线壳，打开直接连接线上 GameHub，绕开部分机型在本地 Node 原生初始化期的闪退；需要联网，账号与数据保存在所连接的服务端。
- 签名与旧版一致，可覆盖安装；arm64-v8a / armeabi-v7a / x86_64，Android 7.0+。
- 如需完全离线、数据只在本机：请使用 Windows EXE 或 Termux 包，或用源码 `shell/GameHubApk` 中的 `ONLINE_MODE=false` 自行构建本地 Node 版。

### Windows
- `Gamehub_v{ver}.exe`：x64 免安装，内置 Node 22 与服务端 {ver}，数据默认在 exe 旁 `data/`。

### 服务端 {ver} 变更
- 邮箱验证码登录遇到未注册邮箱时，不再用邮箱前缀（139/163 常是手机号）自动建号；改为进入注册步骤，由用户自行设置用户名和密码，避免暴露手机号。
- 「我的 → 隐私」新增修改/设置密码：已有密码验证原密码；无密码账号可用绑定邮箱验证码设置。
- 邮箱注册/登录不再要求站长或用户配置 SMTP 授权码，验证码直接在页面/接口显示；适合自用、Termux、内网与演示，公开多用户运营前请恢复真实邮箱或改为审核制。
- Pages 改为按 ID 直接读取服务端 `data/pages/<id>/`，通过 `/pages/<id>/` 链接打开；移除远程发布令牌与 `PAGES_*` 环境变量，旧 `/gameplay/...` 链接继续兼容。

### SHA-256
- APK `065ba703f6094484c2808ddfb7d2beca47b4a1e505ba040e1f0e7f9135acaa35`
- EXE `f4369ff06e8e34c04ef6e216d59f54a3b3b4676e975ba64b185be427237892c0`
- 另见附件 `SHA256SUMS.txt`、`BUILD-INFO.txt`。

### 签名与源码
- 安装包尚未做商业代码签名，Windows SmartScreen 可能提示“未知发布者”；SignPath 开源签名申请审核中，签名版将在后续 Release 提供。
- 源码（MIT）：https://gitee.com/tot130/oh ，APK/EXE 壳工程见 `shell/` 目录；GitHub 镜像 https://github.com/Summy-hm/oh 。
""".format(ver=VERSION)


def token():
    t = os.environ.get("GH_TOKEN", "").strip()
    if t:
        return t
    p = pathlib.Path.home() / ".config" / "gamehub" / "gh_token"
    return p.read_text(encoding="utf-8").strip()


TOK = token()


def _req(method, url, body=None, raw=None, ctype="application/json", timeout=60):
    headers = {
        "Authorization": "Bearer " + TOK,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "gamehub-deploy",
    }
    data = None
    if raw is not None:
        data = raw
        headers["Content-Type"] = ctype
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode("utf-8")
            return r.status, (json.loads(txt) if txt else {})
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        try:
            j = json.loads(txt)
        except Exception:
            j = {"raw": txt}
        j["_http"] = e.code
        return e.code, j


def api(method, path, **kw):
    return _req(method, "https://api.github.com" + path, **kw)


def render_index():
    # 下载页中的 Release 链接已按 VERSION 直接写死，这里仅读取并做旧 CDN 占位替换。
    html = SITE.read_text(encoding="utf-8")
    base = "https://github.com/%s/%s/releases/download/%s/" % (OWNER, REPO, TAG)
    for name, _path, old_cdn in ASSETS:
        if old_cdn:
            html = html.replace(old_cdn, base + name)
    if "__APK_SHA256__" in html or "__APK_BYTES__" in html or "__APK_MB__" in html:
        raise RuntimeError("下载页仍有 APK 占位符未回填（SHA/大小），请先完成 APK 构建与校验")
    return html


def ensure_repo():
    st, r = api("POST", "/user/repos", body={
        "name": REPO,
        "description": "GameHub 官方下载页（Android APK / Windows EXE）",
        "private": False,
        "has_issues": False,
        "has_wiki": False,
        "has_projects": False,
        "auto_init": False,
    })
    if st in (200, 201):
        print("[repo] 已创建:", r["html_url"], "默认分支:", r["default_branch"])
        return r
    if st == 422:
        st, r = api("GET", "/repos/%s/%s" % (OWNER, REPO))
        if st == 200:
            print("[repo] 已存在:", r["html_url"], "默认分支:", r["default_branch"])
            return r
    raise RuntimeError("建仓失败: %s %s" % (st, r))


def push_index(default_branch):
    content = base64.b64encode(render_index().encode("utf-8")).decode("ascii")
    path = "/repos/%s/%s/contents/index.html" % (OWNER, REPO)
    st, cur = api("GET", path + "?ref=" + urllib.parse.quote(default_branch))
    body = {"message": "发布 GameHub %s 下载页" % VERSION,
            "content": content, "branch": default_branch}
    if st == 200 and isinstance(cur, dict) and cur.get("sha"):
        body["sha"] = cur["sha"]
    st, r = api("PUT", path, body=body)
    if st in (200, 201):
        print("[pages] index.html 已推送到", default_branch)
    else:
        raise RuntimeError("推送 index.html 失败: %s %s" % (st, r))


def ensure_tag_ref():
    """tag 不存在时，先用 Git Data API 指向默认分支 HEAD，避免建 Release 时
    GitHub 自动建 tag 返回 HTML 400/500。"""
    ref_path = "/repos/%s/%s/git/ref/tags/%s" % (OWNER, REPO, TAG)
    st, _ = api("GET", ref_path)
    if st == 200:
        print("[tag] 已存在:", TAG)
        return True
    st, repo = api("GET", "/repos/%s/%s" % (OWNER, REPO))
    branch = (repo or {}).get("default_branch", "main") if st == 200 else "main"
    st, head = api("GET", "/repos/%s/%s/git/ref/heads/%s" % (OWNER, REPO, branch))
    sha = (head or {}).get("object", {}).get("sha") if st == 200 else None
    if not sha:
        print("[tag] 无法取得分支 HEAD:", st, str(head)[:200])
        return False
    st, created = api("POST", "/repos/%s/%s/git/refs" % (OWNER, REPO), body={
        "ref": "refs/tags/%s" % TAG, "sha": sha})
    if st in (200, 201):
        print("[tag] 已创建轻量标签 %s -> %s" % (TAG, sha[:8]))
        return True
    if st == 422:  # 已存在
        print("[tag] 标签已存在(422):", TAG)
        return True
    print("[tag] 创建失败:", st, str(created)[:300])
    return False


def ensure_release():
    # 既往经验：带 target_commitish/name/body 的完整 POST 曾返回 HTML 400。
    # 先显式建好 git tag，再用最小 {"tag_name": ...} 建 Release，最后 PATCH 说明。
    ensure_tag_ref()
    st, rel = api("GET", "/repos/%s/%s/releases/tags/%s" % (OWNER, REPO, TAG))
    if st == 200 and isinstance(rel, dict) and rel.get("id"):
        rid = rel["id"]
        st2, upd = api("PATCH", "/repos/%s/%s/releases/%s" % (OWNER, REPO, rid),
                       body={"name": "GameHub %s" % VERSION, "body": RELEASE_BODY})
        if st2 == 200:
            print("[release] 已存在并更新说明:", upd.get("html_url"))
            return upd
        print("[release] 已存在（说明更新返回 %s）:" % st2, rel.get("html_url"))
        return rel

    st, rel = api("POST", "/repos/%s/%s/releases", body={"tag_name": TAG})
    if st not in (200, 201) or not isinstance(rel, dict) or not rel.get("id"):
        raise RuntimeError("创建 Release 失败: %s %s" % (st, rel))
    rid = rel["id"]
    st2, patched = api("PATCH", "/repos/%s/%s/releases/%s" % (OWNER, REPO, rid),
                       body={
                           "name": "GameHub %s" % VERSION,
                           "body": RELEASE_BODY,
                           "draft": False,
                           "prerelease": False,
                       })
    if st2 == 200:
        print("[release] 已创建并补充说明:", patched.get("html_url"))
        return patched
    print("[release] 已创建（PATCH 说明返回 %s）:" % st2, rel.get("html_url"))
    return rel


def enable_pages(default_branch):
    st, pg = api("POST", "/repos/%s/%s/pages" % (OWNER, REPO), body={
        "source": {"branch": default_branch, "path": "/"},
        "build_type": "workflow" if False else "legacy",
    })
    if st in (200, 201):
        print("[pages] 已开启:", pg.get("html_url"))
        return pg
    if st == 409 or (isinstance(pg, dict) and "already" in json.dumps(pg).lower()):
        st, pg = api("GET", "/repos/%s/%s/pages")
        print("[pages] 此前已开启:", pg.get("html_url"))
        return pg
    # 某些账号 legacy 字段不接受，退回最小参数
    st2, pg2 = api("POST", "/repos/%s/%s/pages", body={
        "source": {"branch": default_branch, "path": "/"}})
    if st2 in (200, 201):
        print("[pages] 已开启(重试):", pg2.get("html_url"))
        return pg2
    print("[pages] 开启返回:", st, json.dumps(pg, ensure_ascii=False)[:300],
          "| 重试:", st2, json.dumps(pg2, ensure_ascii=False)[:300])
    st3, pg3 = api("GET", "/repos/%s/%s/pages")
    if st3 == 200:
        print("[pages] 查询到:", pg3.get("html_url"))
        return pg3
    raise RuntimeError("开启 Pages 失败")


def upload_assets(rel):
    rel_id = rel["id"]
    existing = {a["name"]: a["id"] for a in rel.get("assets", [])}
    for name, fpath, _old in ASSETS:
        if not fpath.exists():
            raise RuntimeError("缺少文件: %s" % fpath)
        size = fpath.stat().st_size
        print("[upload] %s (%.1f MB) ..." % (name, size / 1048576), flush=True)
        if name in existing:
            st, _ = api("DELETE", "/repos/%s/%s/releases/assets/%s"
                        % (OWNER, REPO, existing[name]))
            print("  删除旧资产:", st)
        url = ("https://uploads.github.com/repos/%s/%s/releases/%s/assets?name=%s"
               % (OWNER, REPO, rel_id, urllib.parse.quote(name)))
        data = fpath.read_bytes()
        st, r = _req("POST", url, raw=data,
                     ctype="application/octet-stream", timeout=600)
        if st in (200, 201):
            print("  OK:", r.get("browser_download_url"),
                  "state=", r.get("state"), "size=", r.get("size"))
        else:
            raise RuntimeError("上传 %s 失败: %s %s"
                               % (name, st, json.dumps(r, ensure_ascii=False)[:500]))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    repo = ensure_repo()
    branch = repo.get("default_branch") or "main"
    if cmd in ("init", "all"):
        push_index(branch)
        rel = ensure_release()
        enable_pages(branch)
        print("\n=== 链接 ===")
        print("Pages: https://%s.github.io/%s/" % (OWNER.lower(), REPO))
        print("Release: https://github.com/%s/%s/releases/tag/%s"
              % (OWNER, REPO, TAG))
    if cmd in ("upload", "all"):
        rel = ensure_release()
        upload_assets(rel)


if __name__ == "__main__":
    main()
