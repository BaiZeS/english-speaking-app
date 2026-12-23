# English Speaking Assistant · 视频课口语练习 App

**当前版本 v4.0.0（versionCode 17；已发版并部署 118 生产 `:5173`，管理页 `/admin` 同端口）**。
本版把主界面与主功能整体切换为 **视频课**：运营在后台管理页录入英语教学视频与清洗好的本课脚本，
系统按角色轮次切分并人工确认后发布；学员在 App 首页选课，逐轮做 **跟读**（听原声 → 按住话筒跟读 →
讯飞 ISE 评分）或 **角色对话**（选角色 → 其他角色播原声 → 轮到自己时画面静音等待录音 → 评分后可听原句）。
视频画面内嵌中英字幕默认用黑层遮住，每轮可按“中文意思 → 英文台词”两级提示，不限次数、不扣分；
课程/模式/轮次全部可选、不设门槛。旧微信式情景对话（场景列表、群聊、自由对话、自定义场景）已从 App 全部撤出，
后端旧路由与旧表保留以兼容 3.0.0 旧包。首版内容为新概念 1 Lesson 1（6 轮）与 Lesson 3（7 轮）。
需求与实现口径见 `docs/compose/spec/video-course-v4-requirements.md`、`video-course-v4-implementation.md`；
历史版本见 [CHANGELOG.md](CHANGELOG.md)，部署与发版 SOP 见 [docs/operations.md](docs/operations.md)。

## 项目状态

| 阶段 | 状态 |
|---|---|
| **v4.0.0 视频课改版（主界面换成视频课）** | ✅ **已发版并部署 118 生产**：管理页 `/admin`（上传视频/导入脚本/逐轮编辑/视频预览/字幕遮挡/自动切分/发布）；学习端首页 = 视频课列表，Lesson 1/3 两课（6+7 轮）、跟读 + 角色对话、两级提示、字幕遮罩、逐轮最好成绩与小结；新增 `video_lessons`/`video_progress`（迁移 `a4c9e2f7b613`）与 `/api/v1/video/*`、`/api/v1/admin/*`；自动切分 2026-12-23 改用本地 faster-whisper tiny.en + VAD；后端 325 tests（自动切分修订后）/ Android 168 tests / ktlint 0 / detekt / 签名 release APK（versionCode 17）。⏳ 真机 UI 走查未做。 |
| 设计 | ✅ Spec 已定（见 `docs/superpowers/specs/2026-07-11-english-speaking-app-design.md`）|
| Phase 1 基建 | ✅ 后端脚手架 + CI（backend-ci 全绿）|
| Phase 2 L1 MVP（K12 + 新概念 1 跟读）| ✅ 后端 9 端点 + 真实讯飞 TTS/ISE 评分 + Android 客户端完成，APK 由 CI 构建（android-ci 全绿）；⏳ 真机联调 |
| 三模式重构 | ✅ 跟读 / 角色对话 / 自由对话 Android 流程完成；对话链路的确定性 fallback 已随下方「对话升级」删除（台词拿不到一律 503） |
| LLM 自由对话 | ✅ 后端接入百炼 OpenAI 兼容端点 + `/llm/models` 目录端点；客户端设置页可选模型。**2026-10 对话升级后**：台词在请求内实时生成（`/dialogue/turn` 一次调用出 `reply`/`reply_cn`/`suggestion`/`suggestion_cn`/`learner_cn` 五字段），判分（润色/语法/词汇/任务判定）移出请求进后台作业 `run_mission_grading_job`（响应只增 `grading_status`，客户端按水位 `GET` 回填，失败静默）；**不再有假回退**——台词拿不到（未配 LLM 凭据 / 超时 / 不合规）即 503 `TURN_GENERATION_UNAVAILABLE`，这一轮不落库不前进，剧本回放与写死兜底句全删 |
| 自动更新 | ✅ 后端 `/app/version` 元数据 + Android 启动拉取、版本对比、APK 流式下载 + FileProvider 安装（强升门槛支持）；**v2.2.4 起检查失败不再锁死 App**：弹窗可关且关闭不再触发重查、新增「进入设置」逃生门、失败文案可读化、回前台重查静默 |
| 多本书籍 | ✅ `/books` 目录端点 + Android 首页下拉切换；`/dialogue/scenes` 暴露自由对话场景 |
| Dashboard | ✅ `/stats` 汇总接口 + Android 概览页：总练习 / 平均分 / 最高分 / 连续天数 / 14 天趋势图 / 分项平均 |
| 录音可视化 | ✅ 实时声量脉冲条 `RecordingPulseMeter`（← `AudioRecorder.levelFlow` VU 包络，v2.2.1 起替换滚动波形）+ 评分反馈卡中性化（ScoreRing 分数环 / 子分进度条 / 染色逐词芯片）|
| 课前预览 + 错词高亮 | ✅ LessonDetail 加课文预览（首 3 句 + 角色分布柱）+ ScoreResult 每词按分数染色 chip |
| History 筛选 | ✅ 全部 / 练过 / 85+ / 60 以下 四种 filter chip |
| 模块化 PlayerScreen | ✅ 551 行单体拆为 Screen + Controls + ReadAlongView + DialogueView + ScorePanel 5 个文件 |
| 商务英语语料 | ✅ `data/business/` 6 课（会议/汇报/谈判/接待宴请/电话会议/风险沟通），默认书籍 |
| 多书隔离 | ✅ 路由/历史/进度按 (book, lesson) 隔离（history 表加 book 列，Alembic 迁移）；Android 全链路贯通 |
| 商务自由对话场景 | ✅ 商务会议/工作汇报/商务谈判 3 个场景（共 9 个），选择器默认商务会议；2026-10 起 9 个场景填齐英中展示对 + `persona`/`user_role`/`beats`(3-6)/`openings`(≥2)/`suggestions`(≥2)（dataclass 默认值删除以逼漏填，静态「下一句」兜底字段删除并有测试钉死不复活） |
| 评分真假可辨 | ✅ /score 与 /tts 返回 `source` 字段；未配凭据时客户端显示"占位假分/假音频"警示 |
| 影子跟读 | ✅ 整段连续影子跟读：全文音频连播 + 全程录音（AEC/VOICE_COMMUNICATION）+ 按句切片逐句评分聚合；录音保留可回放对比（听我的/对比听） |
| 自由对话真实转写 | ✅ 讯飞 IAT 听写接入 `/dialogue/turn`：识别用户实际说的话，替换占位符并喂给 LLM；`/dialogue/turn` 首次纳入时延门（求和 `IAT 8 + max(ISE 8.5, GEN 14) = 22.0 ≤ 25`，ISE 逐词分经裁决保留并与生成并行、音频不落库）。**旧「无凭据自动回退占位行为」已删除**：拿不到台词即 503，不再假回退 |
| 自定义场景 | ✅ 用户一句话描述 → 后台生成骨架（202 + 复用 `GET /scenes/jobs/{id}` 轮询）→ ready 后 `GET /dialogue/scenes`（带身份）合并入列表且**仅本人可见**（`kind="custom"`，其 `title_en`/`description_en` 设计性恒空 = 按学员语言展示）；落库新表 `dialogue_scenes`（`scene_key` 指纹唯一索引 upsert 幂等、doc JSON、ready-only 可见）+ `generation_jobs.kind`（迁移 `c3b7e5a91d24`，生产已 auto-upgrade）；未知/别人的 id 一律 404 `SCENE_NOT_FOUND`（静默回落已删）。**后端已上线，客户端待发版** |
| 对话两页双语渲染 | ✅ **后端已上线，客户端待发版**：新 `BilingualText` 次级语言空白 ⇒ 整行不渲染（不机翻）；台词「译」可展开 + 「我」气泡带中文 + 开口句默认双语 + 提示卡/清单中文透出。Android 同批：判分 pending 占位「评分生成中…」按水位 `GET` 回填（failed 静默但不停轮询）、`source=="pending"` 不触发降级横幅、503 后用户气泡保留、实战页气泡 `LazyColumn` key 改单调 id 修掉重复 key 崩溃 |
| 弱词专项训练 | ✅ 评分 <70 词自动入弱词本（Room），训练页：示范→跟读单词（ISE read_word）→≥85 毕业 |
| 评分语速修复 | ✅ 语速按真实音频时长计算（原固定 4s 窗口）；/score 支持 category=read_word |
| **v2.0 后端（P1–P4）** | ✅ 情景课内容层（8 门人工剧本 + 文件缓存读路径）、会话状态机（崩溃可恢复）、打基础四题型评分、任务制实战 + 单次 LLM 复盘报告、两级 AI 生成课（jobs 轮询）、CEFR 测评、EWMA 能力画像（stub 证据门控）、/polish、/expressions、/courses/progress |
| **v2.0 Android（P5–P7）** | ✅ 四 Tab 信息架构（首页/课程/词汇/我的）重构、情景课全流程屏（画廊→打基础→实战→复盘→生成）、测评流程、能力雷达 + 轨迹（Canvas）、表达库、今日推荐联动画像 |
| **v2.0.0 收尾（P8）** | ✅ 全链验证：alembic 空库 SQLite/PG16 双向可逆、双 CI 绿、500+ 后端测试 + 168 JVM 测试（**该口径止于 v2.0.0**，当前基线见下一行与 android/README.md）；死代码清除、协议去魔法字符串、OTA 非强更语义固化 |
| **v2.1.0 生产中继（OTA 通道）** | ✅ release 包内置地址切 `:5173`（versionCode 8）；`/static/apk` 自托管分发 + `publish_apk.sh` 一条命令完成发版收尾（GitHub 出口仅 ~10-40KB/s，自托管走服务器出口）；`:8000` 桥退役；运维护栏脚本 + 双实例日志 + 冒烟命令全套（docs/operations.md）|
| **v3.0.0 对话改版（单词练习全删 + 微信式群聊）** | ✅ **代码完成、双端四道门全绿；⚠ 未 push、未打 tag、未部署生产** —— 本盒即生产机，现网仍是 v2.3.1。后端路由面 40+ → 12（**`GET /scenes/jobs/{job_id}` 必须保留**，自定义场景骨架与已退役整课生成共用它）；新表 `dialogue_threads`（迁移 `e7a2c4f0b913`，双向可逆）**而旧表一张不删**；客户端 `AppDatabase` 的 entities/version=3 **逐字未动**（Room 身份哈希一改就崩存量安装）。时延门新增一条**正好顶格**的路：`IAT 8 + max(ISE 8.5, GEN 14) + TTS 3 = 25 ≤ 25`，零余量。基线：后端 **269**（653→269，退役功能带走 24 个测试文件，有效契约改写迁移而非删除）/ Android **160**（384→160，ktlint 0、detekt 103→23 且 `ui/chat` 零贡献、assembleDebug 成功）。⚠ **旧包（≤2.3.1）在这版后端上会 404** —— 部生产前必须先裁决强更门槛。⏳ 真机走查未做（本盒无设备）。
| **v2.3.1 签名固定 + 48kHz 修复（OTA 装不上 / 华为鸿蒙无声）** | ✅ 发布链路：长期密钥 + `assembleRelease`（`assembleDebug` 出 OTA 包的时代结束，缺凭据即构建期失败）+ CI 与 `publish_apk.sh` 双证书指纹门禁；音频链路：后端 TTS 落盘 48kHz（24k 缓存键失效重建、时长改读头，不再翻倍）、客户端录音回放整数比上采样、播放失败上屏中文原因 + Media3 错误码。基线：**后端 653 / Android 384** 全绿（ktlint 0、detekt 103=103 零新增）；⏳ 华为/鸿蒙真机复听、GitHub Secrets 配好后的 workflow 实跑待做。**⚠ 换证书 → 存量设备必须先卸载再装** |
| **v2.3.0 对话升级（实时台词+双语+判分异步+自定义场景）** | ✅ 后端已部署 :5173（实测台词路 thinking-off ≈2s，未知/别人的场景 404，自定义场景链 202→轮询→ready，判分后台作业 + `grading_status` 回填、失败静默可翻身、D5 拿不到台词 503 不再伪造）；Android 双页双语渲染 + 「+ 自定义场景」入口 + 503 保气泡 + LazyColumn 单调 id 崩溃锁修（本批发版链）。基线：**后端 644 / Android 374** 全绿（2026-10-19 实测，ktlint 0、detekt 103=100+4 体积类留档、2 条非功能观察）；⏳ 真机走查 8 项待做。
| **v2.2.4 更新检查失败不再锁死 App** | ✅ 纯 Android 加固（2026-09-28 发布，versionCode 13）：失败弹窗点「知道了」不再立刻重查（旧版服务端不可用时就是「知道了 → 再失败 → 弹窗回来」的死循环，模态框把用户锁在任何页面之外、连改服务器地址的「设置」都进不去）+ 新增「进入设置」逃生门 + 失败文案可读化（原始异常/HTML 残片不再上屏，固定中文）+ 回前台自动重查改静默（失败只记日志）。后端零改动、非强更（`APP_MIN_SUPPORTED_VERSION` 维持 2.2.0）。基线：**Android 337 / 后端 583** 全绿（2026-09-28 实测）；⏳ v2.2.0~v2.2.4 **真机验收均尚未执行** |
| **v2.2.3 Tab 恢复可见即刷新** | ✅ 修「测评完回『我的』看不到四维能力维度」：底部 Tab 用返回栈 `saveState/restoreState` 恢复、ViewModel 不重建，而「我的」/「首页」只在**首次进入**拉一次画像——本版给三屏加 `LifecycleResumeEffect` 重拉（同时让首页未测评引导卡即时消失、词汇 Tab 弱词数不再滞后；`MeViewModel` 画像兜底条件收紧）。后端零改动、非强更。基线：Android 326 JVM 单测 |
| **v2.2.2 CEFR 判级异步化** | ✅ 修「测评后只有发音维出分」（生产实锤：判级 LLM 受免费额度限速，两次都在 20s 同步硬预算处撞墙 → 落 stub 空态并被幂等回放固化）：交卷改 **202 + 轮询**（后台作业墙钟 120s），结果页新增**「重新判级」**（stub 结果与存量空态可一键翻案、**不需要重做题**），stub 文案与画像兜底同批改。**需后端同批部署**（两端各自向后兼容：老客户端不传 `async_judge` 走既有同步路径、行为零变化）。发布前冒烟揪出二阶根因——墙钟放宽了而 openai SDK 的**单次 socket 超时**仍按 20s 先斩，补 `ASSESSMENT_JUDGE_JOB_TIMEOUT_S=100` 成对放宽（**两级超时必须同扩**这条教训入 §5.5）。基线：后端 582 / Android 326（本版记录口径；生产判级链已 curl 实锤 43s 慢回复被完整接住）；⏳ 客户端判级链只有 curl 证据、待真机走查 |
| **v2.2.1 两个样式真机反馈** | ✅ 录音条改实时声量脉冲条（5 根随当前音量跳动、松手定格峰值）+ 打基础/跟读/自由对话评分反馈卡中性化重做（分数环 + 子分进度条 + 染色逐词芯片）；删除滚动波形管线（RecordingWaveform/WaveformHistory，编译器强制迁移）。非强更、后端零改动。另：debug 包默认后端切生产公网端点（与 release 同源，装在任何手机开箱即用）|
| **v2.2.0 五个真机症状 + 交付闭环** | ✅ 长按/点按两种录音手势按取句长短分派（共享件 `HoldToTalkRow`/`TapToTalkRow`）+ **真滚动波形**（`RecordingWaveform` / 纯环形缓冲 `WaveformHistory`）+ 打基础逐题**完整即时反馈**（五维子分/逐词 IPA/转写/建议，≥85 停留 5s 自动前进）+ 收工改 **202 + `review_status` 轮询**（总评不再超时）+ 复盘报告回得去（「查看上次复盘」/「最近复盘」）+ 中文错误码表。后端**零迁移**、新增同步 LLM 时延契约表与 `test_latency_budget.py`；CI 新增 **`release-gate`**：改 `android/app/src/main/**` 却不同范围 bump `versionCode` + `CHANGELOG.md` 直接红（`2fd067d` 那批修复卡在 main 上从没上过手机，就是这条要防的病）。基线：Android **328** JVM 单测（当时文档误记 327，v2.2.1 开工实测校正，见 CHANGELOG v2.2.1）/ 后端 **573** 测试全绿；⏳ **v2.2.0 真机验收尚未执行** |

## 仓库结构

```
.
├── docs/                # 设计文档、规范
├── backend/             # Python FastAPI 后端
├── android/             # Android Kotlin 客户端
└── .github/workflows/   # CI（backend-ci + android-ci）
```

## 技术栈

- **客户端**：Kotlin 2.0 + Jetpack Compose + Hilt + Retrofit + Room
- **后端**：Python 3.11 + FastAPI + PostgreSQL 16（Redis 已随 v2.0 清理移除——TTS 走磁盘缓存）
- **AI 服务**：MiMo TTS（语音合成，已启用真合成）+ 讯飞 ISE（语音评测，逐词音素评分）+ 讯飞 IAT（英文听写）+ 阿里云百炼 OpenAI 兼容端点（LLM：实战对话/判分/课程生成/测评判级/场景骨架，本机现役模型 `qwen3.8-flash`，详见 backend README「LLM」节与 [docs/operations.md](docs/operations.md)）。**`LLM_DISABLE_THINKING`**（默认 false，本生产机 `.env` 已设 true）关掉 Qwen3 系隐藏思考 token：实测台词路 11-25s → 2-3s
- **CI**：GitHub Actions（backend-ci + android-ci + release.yml 打 tag 自动出 APK）。`android-ci` 的四个 job：`release-gate`（**改了 `android/app/src/main/**` 就必须同范围 bump `versionCode` + 写 `CHANGELOG.md`**，否则红且挡住产物构建）→ ktlint → detekt(软) → testDebugUnitTest → assembleDebug。2026-09-15 两笔加固：actions 全集迁到 Node 24（checkout v5 / setup-java v5 / cache v5 / upload-artifact v6 / setup-python v6 / action-gh-release v3 / setup-android v4），`setup-android` 显式覆盖 `packages=platform-tools`（Google 自 2026-09-15 停供 sdkmanager 的 `tools` 包，用默认值会红，action issue #537），并修掉 `release-gate` 里 `grep -c` 计数为 0 时在 `bash -eo pipefail` 下**静默中止**（不发 `::error::`）的 bug。本部署机已装 Android SDK（`~/Android/Sdk`），改 Android 前本地跑 `./android/scripts/ktlint.sh` + `./gradlew testDebugUnitTest --no-daemon` 预验，CI 为最终权威。

## 快速开始

### 1. 克隆仓库
```bash
git clone git@github.com:BaiZeS/english-speaking-app.git
cd english-speaking-app
```

### 2. 后端
详见 [`backend/README.md`](backend/README.md)。简要：
```bash
cd backend
docker compose up -d postgres          # 起 Postgres（唯一外部依赖）
uv sync --frozen --extra dev           # 装依赖（用锁定的 uv.lock）
uv run alembic upgrade head            # 跑数据库迁移
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
> `--host 0.0.0.0` 必须加，模拟器（`10.0.2.2`）/ 真机（局域网 IP）才能连上。
> **仅限本机开发机**：这样的裸 uvicorn 不要在服务器（生产机）上跑——那台机器唯一的后端跑法是
> 发布栈容器（见下与 `docs/operations.md` §1；`deploy.sh` 的 legacy 裸进程子命令已于 2026-09-11
> 退役），宿主 `ps` 里"看起来像裸跑的 uvicorn"先按 §6.1 判别归属再动手。
> 另注意 dev compose 栈的宿主 8000/5432 已收紧为 `127.0.0.1:` 绑定，真机局域网直连只在
> 这条裸跑路上可用（见 backend/README）。
> MiMo TTS + 讯飞 ISE 已接入：配 `.env` 凭据后走真实合成 + 逐词评分；未配则自动 fallback 到 stub，仍可跑通跟读闭环。
>
> **发布版（任意服务器一键起）**：`cd backend && cp .env.example .env`（填口令/密钥）
> `&& mkdir -p static/tts static/apk && docker compose -f docker-compose.prod.yml up -d --build`
> ——api + postgres 全栈、空库自动全链迁移。详见 [`backend/README.md`](backend/README.md)「生产部署」与
> [`docs/operations.md`](docs/operations.md)。

### 3. Android 客户端

发布通道（诚实版，v2.0.0 起）：

- **正式 OTA**：push `v*` tag → `release.yml` 自动构建并发布 GitHub Release
  （`EnglishAssistant-<ver>.apk`，如 v2.2.4）。**发布后必须再在部署机跑一次
  `backend/scripts/publish_apk.sh <tag>`**：把 APK 拉到服务器 `static/apk/` 自托管
  并写 `.env` 的 `APP_LATEST_VERSION`/`APP_APK_URL`（`/app/version` 优先级 1）——
  服务器到 GitHub 资源站实测仅 ~10-40KB/s，不切自托管时手机 OTA 下载这 20 余 MB
  要约 10-30 分钟。旧客户端打开 App 即可检测到新版本并下载安装；
  提示可「稍后再说」，**不强制**（仅当显式配置 `APP_MIN_SUPPORTED_VERSION`
  才进入不可跳过分支）。
- **v2.2.0 是一次强制升级**：`POST /sessions/{id}/finish-mission` 在本版改成了
  **202 + `review_status`**、响应里的 `report` 字段**移除**（刻意不为旧包做兼容，见
  CHANGELOG v2.2.0）。因此发版时 `publish_apk.sh` 之外**还要**在 `backend/.env` 里
  显式设 `APP_MIN_SUPPORTED_VERSION=2.2.0`（`publish_apk.sh` 不写它，而 `/app/version`
  默认把 `min_supported_version` 停在 `0.0.0` 哨兵），否则未升级的 v2.1.0 包在新后端上
  收工会拿到空 `review`、要再点一次吃 409 才进复盘页。回滚 APK 时**必须同步**把它降回
  `0.0.0`。步骤与门禁见 [docs/operations.md](docs/operations.md) 第 3 节。
- **生产后端部署**：主实例公网 `http://118.89.58.84:5173/api/v1/`，运行于
  `backend/docker-compose.prod.yml` 发布栈（容器 `english-api-prod` +
  `english-postgres-prod`，库 `english_prod_5173`@独立卷 `english-prod-pgdata`；
  起停/迁移/日志见 `backend/scripts/deploy.sh`）。v2.1.0 起 release 包内置 URL
  即指 :5173，真机开箱即用。
  `:8000` 桥接已停止（云防火墙未映射公网，旧包外网不可达、也无必要）——
  （史实备查：当年真正绑宿主 8000 的是裸进程实例；今天的宿主 8000 只属 dev 栈的
  `127.0.0.1` 发布口，与公网、与生产容器都无关——证据与来龙去脉见 CHANGELOG 2026-09-11
  「运维拓扑收敛」条与 docs/operations.md §6.1。）
  旧包（≤2.0.0，内置 :8000）过渡 = 从 GitHub Release 直链手动安装 v2.1.0
  一次，此后其自身经 :5173 全自动 OTA：
  `https://github.com/BaiZeS/english-speaking-app/releases/download/v2.1.0/EnglishAssistant-2.1.0.apk`
- **调试包**：Actions → 最新绿色 `Android CI` run → Artifacts → `app-debug`
  （仅 debug 签名，过期 90 天，别当分发渠道）。
- 仓库里的 `apk/` 目录只是本机临时副本位（`*.apk` 已 gitignore、**无提交内容**），
  不是下载入口。

装机后：debug 与 release 包**自 v2.2.1 起都默认内置** `http://118.89.58.84:5173/api/v1/`（生产，开箱即用）；**本地联调**在 App「设置」页把 Base URL 改成开发机地址（模拟器 `http://10.0.2.2:8000/api/v1/`——dev 栈绑 `127.0.0.1` 也照样可达；真机仅在开发机裸跑 `uv run uvicorn --host 0.0.0.0` 时用局域网 IP，dev compose 栈的 8000 已只绑 `127.0.0.1`，见 backend/README）。客户端直接录 PCM L16 16kHz，提交后端走真实 ISE 逐词评分（未配凭据时返回带 `source=stub` 的占位分并在界面警示）。

## 文档

- [**v4.0.0 需求稿**（视频课：用户诉求 / 页面流 / 管理页 / 验收标准）](docs/compose/spec/video-course-v4-requirements.md) · [实现约定（接口契约 / 数据对象 / 并行边界）](docs/compose/spec/video-course-v4-implementation.md)
- **管理页**：`http://118.89.58.84:5173/admin`，登录口令在 118 服务器 `backend/.env` 的 `ADMIN_PASSWORD`
- [**用户使用指南**（领导向：测评→日常练习循环→生成课→表达库）](docs/usage-guide.md)
- [**运维与发版 SOP**（部署拓扑 / deploy 脚本 / tag+publish 流程 / 密钥启用 / 冒烟命令）](docs/operations.md)
- [CHANGELOG](CHANGELOG.md) · [后端 README](backend/README.md) · [Android README](android/README.md)
- [设计文档（2026-07-11 历史稿，文末附 v2.1.0 实现增补）](docs/superpowers/specs/2026-07-11-english-speaking-app-design.md)
- [L1 MVP 实施计划（已归档）](docs/superpowers/plans/2026-07-11-backend-l1-mvp.md) · [MiMo-TTS 迁移交付报告](docs/compose/spec/mimo-tts-migration.md)
- v2.0 大版本计划与九阶段执行纪要：`.mimocode/plans/1788164431817-eager-cactus.md` + `.mimocode/tasks/`（本仓开发过程中的计划/报告留档，gitignored，不随仓库分发）
