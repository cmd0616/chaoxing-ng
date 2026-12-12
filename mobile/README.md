# chaoxing-ng-mobile（Android 移动端）

> 本目录位于主仓库 `chaoxing-ng` 的 `mobile/` 子目录下，与 CLI/GUI 共用同一仓库。
> 下面的命令都在 `mobile/` 目录内执行。

chaoxing-ng 的 Android 移动端，零后端：直接在手机上登录、加载课程、执行任务，不依赖任何服务器。

技术栈：Flutter 3 + Dart 3，仅 Android。业务代码由 Python 版 `chaoxing-ng` 移植而来，保持同样的行为约定：网络异常不伪装成功、答案不完整不提交、视频未确认完成记为跳过。

## 功能

- 登录：Cookie 或手机号+密码（AES 加密，与桌面端一致）
- 课程列表：拉取课程并勾选；展开课程可查看章节、真实剩余任务数并逐章节勾选
- 任务执行：视频进度、文档、阅读、直播时长、作业（AI 答题 + 覆盖率检查 + 提交）
- 学习次数增加：按目标访问章节并上报 setlog / 心跳
- 验证码处理：视频上报被拒时弹窗让用户看图输入（Dart 侧无 OCR）
- 通知推送：Server 酱 / Qmsg / Bark / Telegram，运行结束推送汇总
- 多账号：保存多份独立配置，勾选后并行运行
- 结果汇总：按章节展开每个任务的成功/失败/跳过状态
- 加密字体解码：内置 `font_map_table.json`，与桌面端逐字节一致
- 实时日志与进度：按级别着色，支持中途停止
- 配置本地持久化：Cookie、账号、AI Key、倍速、提交策略等存在本机（必填项在「设置」首页，其余在「高级设置」）

## 目录

```
app/
├── android/                     # Android 工程配置
├── assets/font_map_table.json   # 加密字体映射表
└── lib/
    ├── main.dart                # 入口、导航
    ├── models/                  # Course/Chapter/Task/Question 等
    ├── providers/app_state.dart # 状态与业务流程
    ├── screens/                 # 设置、课程/日志/结果、多账号、验证码弹窗
    ├── services/
    │   ├── client.dart          # 超星 API 客户端
    │   ├── parser.dart          # HTML 与题目解析
    │   ├── font_decoder.dart    # 加密字体解码
    │   ├── crypto.dart          # AES 登录加密
    │   ├── ai.dart              # OpenAI 兼容答题
    │   ├── answer.dart          # 答案校验与转换
    │   ├── captcha.dart         # 验证码处理
    │   ├── learning.dart        # 学习次数增加
    │   ├── notification.dart    # 通知推送
    │   └── runner.dart          # 任务编排
    └── widgets/
```

## 构建

需要 Flutter 3.35+ 和 Android SDK。

```bash
cd app
flutter pub get
flutter analyze
flutter build apk --release
```

产物在 `app/build/app/outputs/flutter-apk/app-release.apk`。

Gradle 依赖的阿里云镜像已写入 `android/settings.gradle.kts` 的 `pluginManagement.repositories`。
注意不要额外创建 `~/.gradle/init.gradle`：Flutter 模板启用了 `FAIL_ON_PROJECT_REPOS` 仓库模式，
全局 init 脚本会与项目仓库声明冲突，导致构建失败。

### 缓存位置（已从 C 盘迁到 E 盘）

Gradle 与 Pub 缓存现在放在 Android Studio 安装目录下，与项目同盘，因此不存在跨盘符增量缓存告警：

- `GRADLE_USER_HOME` = `E:\AndroidStudio\android-studio-2025.2.3.9-windows\.gradle`
- `PUB_CACHE` = `E:\AndroidStudio\android-studio-2025.2.3.9-windows\.pub-cache`

两个变量已写入用户级环境变量。**新增环境变量需重新登录 Windows 后才会被新启动的程序读取**；
在重新登录前，从终端构建请显式指定：

```bash
export PUB_CACHE='E:\AndroidStudio\android-studio-2025.2.3.9-windows\.pub-cache'
export GRADLE_USER_HOME='E:\AndroidStudio\android-studio-2025.2.3.9-windows\.gradle'
flutter pub get   # 重新生成 .dart_tool/package_config.json 中的依赖路径
```

如果在 Android Studio 中构建，可在
`File → Settings → Build, Execution, Deployment → Gradle → Gradle user home`
填入上面的 `.gradle` 路径作为双保险。

## 使用

1. 打开 App，进入「设置」页
2. 选登录方式：粘贴浏览器里的完整 Cookie（推荐），或填手机号+密码
3. 填 AI API Key（留空则作业不答题、标记失败）、Endpoint、模型
4. 需要直播、学习次数、验证码、通知时展开「高级设置」
5. 点「保存并测试登录」
6. 回到「任务」页，点刷新图标加载课程，勾选课程后点「运行选中课程」；展开课程可逐章节勾选
7. 运行完切到「结果」页看每个任务的明细；「多账号」页可保存并并行运行多个账号

Cookie 登录后会自动保存到本机，后续无需重复登录。

## 验证状态

- `flutter analyze`：No issues found
- APK 编译：debug 与 release 均通过（见构建输出）

## 许可证

GPL-3.0。加密字体映射表与解码逻辑来自上游 Samueli924/chaoxing，按 GPL-3.0 使用。
