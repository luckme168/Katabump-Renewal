# Katabump-Renewal

基于 GitHub Actions + SeleniumBase 的 Katabump 自动续期脚本，支持多账号、可选代理与 Telegram 通知。

## 1. 仓库结构

- `/home/runner/work/Katabump-Renewal/Katabump-Renewal/main.py`：登录、验证、续期主逻辑
- `/home/runner/work/Katabump-Renewal/Katabump-Renewal/proxy_handler.py`：解析 `PROXY_URL` 并生成 sing-box `config.json`
- `/home/runner/work/Katabump-Renewal/Katabump-Renewal/.github/workflows/renew.yml`：定时/手动运行的工作流
- `/home/runner/work/Katabump-Renewal/Katabump-Renewal/login.json.template`：账号 JSON 示例

---

## 2. 环境变量

### 2.1 必填：账号配置（二选一）

#### 方式 A：`USERS_JSON`（推荐，多账号）

- 变量名：`USERS_JSON`
- 类型：JSON 字符串数组
- 支持字段：`username` 或 `email`，以及 `password`

示例：

```json
[{"username": "your_email@example.com", "password": "your_password"}, {"username": "another@example.com", "password": "pwd"}]
```

#### 方式 B：单账号

- `KATABUMP_EMAIL`
- `KATABUMP_PASSWORD`

> 脚本会优先读取 `USERS_JSON`；若未配置，再回退到 `KATABUMP_EMAIL` / `KATABUMP_PASSWORD`。

### 2.2 可选变量

- `PROXY_URL`：代理节点分享链接；配置后工作流会启动 sing-box，并通过 `http://127.0.0.1:8080` 出站
- `格式示例:
- `vmess：vmess://base64EncodedJSON
- `vless：vless://uuid@host:port?security=tls&type=ws&...#name
- `hy2：hy2://password@host:port?sni=xxx
- `sock5：socks5://user:pass@host:port
- 
- `TG_BOT_TOKEN`：Telegram Bot Token（通知可选）
- `TG_CHAT_ID`：Telegram Chat ID（通知可选）
- `NODE_ATTEMPTS`：每个账号的最大节点重试次数，默认 `3`

### 2.3 工作流内部变量（无需手动配置）

以下变量由工作流自动注入给脚本，不需要在 Secrets 中手动添加：

- `IS_PROXY`
- `PROXY_SERVER`

---

## 3. GitHub 部署教程（详细步骤）

### 步骤 1：Fork 并启用 Actions

1. Fork 本仓库到你的 GitHub 账号。
2. 进入你自己的仓库页面，确认 `Actions` 功能已启用。

### 步骤 2：配置 Secrets

1. 打开：`Settings -> Secrets and variables -> Actions`
2. 点击 `New repository secret`，逐个添加：
   - 必填（二选一）：
     - `USERS_JSON`，或
     - `KATABUMP_EMAIL` + `KATABUMP_PASSWORD`
   - 可选：
     - `PROXY_URL`
     - `TG_BOT_TOKEN`
     - `TG_CHAT_ID`
     - `NODE_ATTEMPTS`（不填默认 3）

### 步骤 3：Windows 桌面人工验证（推荐）

不需要 Linux 图形桌面。手动运行会自动分配到 `[self-hosted, windows, x64]` Runner，并开启人工验证；不需要额外勾选选项。仓库没有匹配的 Runner 时，任务会保持等待状态，不会退回云端无界面 Runner。

1. 在你的 Windows 10/11 电脑上安装 Google Chrome，并保持 Windows 用户已登录。
2. 打开仓库 `Settings -> Actions -> Runners -> New self-hosted runner`，选择 `Windows` 和 `x64`。
3. 按 GitHub 页面提示下载并解压 Runner，例如放在 `C:\\actions-runner`。在 PowerShell 中进入该目录，运行 GitHub 页面提供的 `config.cmd` 命令注册 Runner。
4. **不要安装为 Windows 服务。** 在当前已登录的桌面会话中打开 PowerShell，进入 Runner 目录，前台运行 `\\.\\run.cmd`（保持窗口开启）。Windows 不要锁屏或注销，以便看到 Chrome 窗口。
5. 回到仓库 `Actions -> Katabump Auto Renew -> Run workflow`。任务会在这台 Windows 电脑上运行，Chrome 会可见地打开；由账号所有者亲自完成 Cloudflare 验证，通过后脚本继续登录与续期。
6. 人工验证最多等待 180 秒；超时或 Cloudflare 明确拒绝时，任务会停止，不会自动点击或绕过挑战。

> 手动任务只使用 Windows 桌面 Runner；定时任务仍运行在 GitHub-hosted Ubuntu Runner。Windows 手动验证默认每个账号只尝试一次，避免在同一代理节点上重复重试。

### 步骤 4：定时运行

- 当前默认定时：每天 UTC `00:00`（北京时间 `08:00`）。
- 如需调整，编辑文件：
  `/home/runner/work/Katabump-Renewal/Katabump-Renewal/.github/workflows/renew.yml`
  中的 `cron` 表达式。

### 步骤 5：查看结果与排错文件

工作流会上传 `renew-artifacts`，常见文件包括：

- `screenshots/` 与 `*.png`：页面截图
- `singbox.log`：代理日志（启用代理时）
- `config.json`：代理生成配置（启用代理时）

---

## 4. 本地部署与运行

### 4.1 环境准备

- Python 3.12（建议）
- Chrome 浏览器
- GitHub-hosted 定时运行使用 Ubuntu + Xvfb；人工验证使用已登录、未锁屏的 Windows 桌面 Self-hosted Runner

### 4.2 安装依赖

```bash
pip install seleniumbase requests
seleniumbase install chromedriver
```

### 4.3 设置环境变量并运行

#### 多账号示例

```bash
export USERS_JSON='[{"username":"user@example.com","password":"your_password"}]'
python3 /home/runner/work/Katabump-Renewal/Katabump-Renewal/main.py
```

#### 单账号示例

```bash
export KATABUMP_EMAIL='user@example.com'
export KATABUMP_PASSWORD='your_password'
python3 /home/runner/work/Katabump-Renewal/Katabump-Renewal/main.py
```

#### 启用代理（可选）

```bash
export PROXY_URL='你的代理链接'
python3 /home/runner/work/Katabump-Renewal/Katabump-Renewal/proxy_handler.py
```

---

## 5. 常见问题

### Q1：日志提示“未配置 USERS_JSON 或 KATABUMP_EMAIL/KATABUMP_PASSWORD”

- 原因：账号变量未配置，或 JSON 格式错误。
- 处理：优先检查 `USERS_JSON` 是否为合法 JSON 数组，且每项包含账号和密码。

### Q2：代理启动失败或连通性失败

- 检查 `PROXY_URL` 是否有效。
- 在 Actions Artifact 中下载 `singbox.log` 查看失败原因。

### Q3：没有收到 Telegram 通知

- 检查 `TG_BOT_TOKEN` 与 `TG_CHAT_ID` 是否正确。
- 未配置这两个变量时，脚本会跳过通知，但不影响续期。

---

## 6. 安全建议

- 所有账号和令牌仅放在 GitHub Secrets，不要写入仓库文件。
- 建议先用测试账号验证流程，再切换正式账号。


### Cloudflare 人工验证说明

Cloudflare Turnstile 的交互式挑战需要真实用户在网站页面中完成。GitHub-hosted Runner 的虚拟显示器不能接收用户点击，因此不能保证无人值守地通过交互式挑战。manual_verification 模式只等待页面返回有效验证状态，不会自动点击、伪造或绕过验证。