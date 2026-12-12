# chaoxing-ng

从头重写的超星学习通自动化工具集。三个客户端共用同一仓库：

- **CLI**（根目录，`chaoxing-ng` 命令）
- **Windows 桌面 GUI**（`src/chaoxing_ng/gui/`，`chaoxing-ng-gui` 命令）
- **Android 移动端**（[`mobile/`](mobile/README.md)，零后端，Dart 直连超星 API）

目标是在保留已修复 bug 的前提下，功能向原版 `Samueli924/chaoxing` 对齐，同时用更清晰的模块边界、类型标注、静态检查和测试来维护。

## 与原版的关系

已覆盖：

- cookie 复用、账号密码登录、cookie 失效后自动重登录
- 课程列表、章节列表、任务卡片解析
- 视频完整进度循环、倍速、文档/阅读任务点、直播时长任务
- 作业题目解析、多题库 provider、缓存、回退、覆盖率、保存/提交策略
- 提交后成绩复查、错题反馈重做
- 未开放章节 `retry/ask/continue` 策略
- 章节并发、通知、学习次数增加
- 多账号（原版本身没有原生多账号，这里是新增能力，靠独立配置/缓存/cookie 隔离）
- 明确的成功/失败/跳过汇总

有意保留的修复：

- `workid` 卡片 `job=None` 时从 `property._jobid` 取作业 ID，不再丢弃。
- 不把平台 `has_finished` 直接当完成依据；只有真实剩余任务为空才算完成。
- 真正提交时答案不完整直接拒绝提交，不用随机答案凑数。
- 未配置题库/AI 时作业记为失败，不伪装成完成。

与原版不完全相同的地方：

- 配置采用“文件 + CLI 覆盖”的合并方式，不复刻原版“传了 `-c` 就完全忽略 CLI”的行为。
- 验证码 OCR 为可选依赖；未安装 `ddddocr` 时自动降级为不处理，不会静默假装成功。
- Docker 和 PyInstaller 可用，但打包脚本不在默认依赖里。

## 安装与检查

需要 Python 3.11+ 和 uv。

```bash
cd chaoxing-ng
uv sync --no-dev   # 只装运行时依赖；网络较慢时推荐
uv run --no-dev chaoxing-ng --help

# 开发检查（需要额外下载 pytest/ruff/mypy）
uv sync
uv run pytest -q
uv run ruff check src tests
uv run mypy src/chaoxing_ng
```

## 配置

```bash
uv run chaoxing-ng init
```

生成的 `config.ini` 包含 `[common]`、`[tiku]`、`[notification]` 三段。`chaoxing-ng init` 使用的模板与仓库内 `config_template.ini` 保持一致。常用项：

```ini
[common]
cookie_file = cookies.txt
use_cookies = true
username =
password =
course_ids =
speed = 1.0
jobs = 4
notopen_action = retry
retry_interval = 1
max_tries = 5
notopen_backoff = 5
work_redo_enabled = false
work_max_retries = 3
add_learning_count = false
target_count = 100

[tiku]
provider = AI
submit = true
cover_rate = 0.8
random_fallback = false
delay = 0
cache_file = cache.json
work_record_cache_file = work_records.json
endpoint = https://api.deepseek.com/v1
model = deepseek-v4-flash
key =
```

- `random_fallback` 默认 `false`：题库没有返回答案时，程序会保留缺题并拒绝提交，不会伪造完成。显式设为 `true` 才会对单选、多选、判断题从选项中补答，填空题不会猜；这是一项明确 opt-in 的高级选项，不建议作为默认使用。若不想随机补答，可以把 `TikuManual` 放在 `provider` 链末尾，改为人工补缺题。
- `work_record_cache_file` 默认 `work_records.json`：用于缓存作业记录 ID，在平台返回 403 或提交记录暂时不完整时复查真实提交状态。该文件已加入 `.gitignore`，不要提交或公开。

cookie 文件格式：

```text
_uid=...; fid=...; UID=...; ...
```

可用环境变量：`CHAOXING_COOKIE`、`CHAOXING_USERNAME`、`CHAOXING_PASSWORD`、`CHAOXING_AI_KEY`。

provider 支持：`TikuYanxi`、`TikuGo`、`TikuLike`、`TikuAdapter`、`AI`、`SiliconFlow`、`TikuManual`，逗号分隔表示按顺序回退。

## 使用

```bash
uv run chaoxing-ng check
uv run chaoxing-ng courses
uv run chaoxing-ng chapters <courseId>
uv run chaoxing-ng run --course <courseId>
uv run chaoxing-ng run --course <courseId> --chapter <chapterId>
uv run chaoxing-ng run --no-submit
uv run chaoxing-ng multi-run --config account-a.ini --config account-b.ini
uv run chaoxing-ng multi-run --parallel --config account-a.ini --config account-b.ini
```

多账号时，每个配置必须使用独立的 `cookie_file` 和 `cache_file`。

## 图形界面（GUI）

GUI 与 CLI 共用同一套引擎层（`engine.py`），只是把输出改为实时日志面板、把人工输入改为弹窗。

安装 GUI 依赖：

```bash
uv sync --extra gui
```

启动：

```bash
uv run --extra gui chaoxing-ng-gui
```

界面包含三个标签页：

- **运行台**：勾选课程/章节、实时彩色日志、进度条、开始/停止；人工答题、未开放章节、验证码均以弹窗形式处理。
- **配置**：默认只显示**登录方式**（粘贴 Cookie 或手机号+密码）和**AI API Key** 两项；填了 Key 会自动启用 AI 题库。课程 ID 无需填写，在运行台勾选即可。并发、倍速、题库切换等高级选项收在默认折叠的「高级设置」里，需要时再展开。支持新建空白配置、打开、保存、另存为。
- **多账号**：添加多个账号配置，勾选后串行或并行运行（等价 CLI 的 `multi-run`）。

GUI 可直接读取项目根目录下已有的 `config.ini`。运行中的任务会在安全检查点响应「停止」，不会中途留下未完成状态。

## 打包运行

Docker：

```bash
docker build -t chaoxing-ng .
docker run -it -v /本地配置目录:/config chaoxing-ng
```

Windows exe：

```bash
uv sync --no-dev
uv pip install pyinstaller
uv run pyinstaller --onefile --name chaoxing-ng --paths src src/chaoxing_ng/__main__.py
```

可选验证码识别：

```bash
uv sync --extra captcha
```

未安装时验证码不会被自动处理，视频/作业失败会照实报告。

## 许可证与上游归属

本项目遵循 **GPL-3.0**，许可证全文见 [`LICENSE`](LICENSE)，与上游保持一致，未做删改。

本项目是参考并部分改写自上游项目：

- 上游仓库：https://github.com/Samueli924/chaoxing
- 上游许可证：GPL-3.0，https://github.com/Samueli924/chaoxing/blob/main/LICENSE
- 复用内容：`src/chaoxing_ng/resources/font_map_table.json` 与上游 `resource/font_map_table.json` 逐字节一致；`src/chaoxing_ng/font.py` 中的加密字体解码逻辑基于上游实现改写。

上游代码的版权归原作者所有。按 GPL-3.0 要求，本衍生项目：

- 使用与上游相同的 GPL-3.0 许可证发布；
- 保留许可证全文与上游来源说明；
- 明确标注复用与改动部分；
- 以源码形式公开，不把衍生代码作为闭源商业软件发布。

除上述明确标注的复用部分外，CLI、配置、任务调度、提交记录验证等模块为本项目重写实现。
