# tvbox-auto

TVBox 自用接口的自动化仓库：源清单集中维护，每天定时探活，只输出还活着的源，自动按分类排序。

## 目录

```
sources.json                 # 唯一需要手工维护的文件（源清单）
scripts/build.py             # 探活 + 生成配置，无第三方依赖
dist/tvbox.json              # 构建产物（好看版，2 空格缩进）
dist/tvbox.min.json          # 构建产物（单行版，体积小）
dist/report.md               # 本次构建的失效清单
.github/workflows/build.yml  # 每天 07:37 自动构建并提交 dist
```

## 用法

1. Fork 或新建仓库，把本目录内容推上去。
2. 仓库 Settings → Actions → General，确认 Workflow permissions 为 **Read and write**，否则自动提交会失败。
3. Actions 里手动跑一次 `build-tvbox`，`dist/` 生成后即可取地址：

   - jsDelivr（国内相对快，有缓存）：
     `https://cdn.jsdelivr.net/gh/<用户名>/<仓库名>@main/dist/tvbox.json`
   - raw：
     `https://raw.githubusercontent.com/<用户名>/<仓库名>/main/dist/tvbox.json`
   - 国内加速前缀（任选其一）：
     `https://gh-proxy.com/https://raw.githubusercontent.com/<用户名>/<仓库名>/main/dist/tvbox.json`

4. TVBox → 设置 → 配置地址，粘贴上面的链接即可。改动 `sources.json` 后推送，也会自动重建。

## 维护源清单

```json
{ "key": "haiwaikan", "name": "海外看", "type": 1, "api": "https://xxx/api.php/provide/vod" }
```

- `type`：`1` = 苹果CMS JSON 直连，`0` = XML 直连，`3` = py/jar 爬虫。
- 临时停用某个源：加 `"disabled": true`，脚本会跳过它，下次构建从产物里消失。
- `key` 必须唯一（决定播放记录归属），`api` 重复会被自动去重。
- `name` 不用写分类前缀，脚本会按关键字自动归类并加 `🎬影视｜`、`🎭短剧｜` 这类前缀。

## 探活规则

- CMS 源（type 0/1）：请求 `api + ?ac=list`，要求 HTTP 200 且返回体前 3 KB 内含 `list` / `<rss` / `<?xml`。
- py 源（type 3）：请求 `.py` 文件本身，要求 200 且内容含 `def ` 或 `class `，只证明脚本文件可下载，不保证其内部依赖的站点可用。
- 并发 8、单请求超时 12 s，失败自动重试一次；全部失效时脚本返回退出码 1，避免用空配置覆盖线上产物。
- 并发与超时可用环境变量覆盖：`WORKERS=8 TIMEOUT=12 python scripts/build.py`。并发调高会明显增加超时误判（实测同一批源 16 并发时只认出 120 个，8 并发可认出 150 个）。

## 已知限制

- 探活只覆盖"接口是否可访问"，不校验播放地址（m3u8）是否还有效。
- 部分源对 CI 机房 IP 有封禁或需要特定线路，可能被误判为失效；把这类源单独放一个 `sources-keep.json` 或直接手工加回配置更稳。
- py 源需要 Python 版客户端（takagen99/q215613905 的 python 分支、影视仓 py 版）；Java 版只能跑 CMS 源。
