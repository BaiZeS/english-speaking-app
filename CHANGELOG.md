# Changelog

## 2026-12-23 — 自动切分修订（后端，不改 App 版本）

- 自动切分（`POST /api/v1/admin/lessons/{id}/align`）主路径改用 faster-whisper tiny.en 词级时间戳 + 能量 VAD 贴合：准确识别标题卡、跳过重复播放/幻觉段、把每轮边界贴到实际语音；无模型/依赖时回退原来的 VAD + 讯飞 IAT。修复 Lesson 1 第二句等短句被并进大段口播的问题。
- 生产镜像 `Dockerfile.prod` 固化 Whisper 模型到 `/app/.whisper-model`，新增 `libgomp1`、`HF_ENDPOINT` 构建参数；compose 透传 `HF_ENDPOINT`。新增配置 `WHISPER_MODEL_DIR`（默认空，镜像内已设）。
- 118 生产已将 Lesson 1/3 恢复为 `backend/data/video_courses` 中逐轮核对的时间（此前被一次自动切分结果覆盖），并验证自动切分新算法输出在第二句等边界与核对值基本一致。
- 修复 118 `backend/.env` 中 `VIDEO_DIR=static/video` 与 `APT_MIRROR=…` 粘连成一行的问题，并把两课视频重新上传到宿主 bind 目录 `backend/static/video/<lesson_id>/source.mp4`（此前视频落在容器可写层，重建容器后会 404）。
- 后端新增 Whisper 对齐单测与假模型替身；全量 **325 tests / 覆盖率 87.23%**（Python 3.12 容器），ruff/format/mypy 全过；生产 `/admin` 自动切分实测 2.27s 返回，第二句为 8800–9590ms。

## v4.0.0 — 2026-12-22 · 大改：主界面换成视频课，跟读 + 角色对话 + 分级提示

**状态：已发版并部署 118 生产（versionCode 17；API 与视频/APK 托管在 `:5173`，管理页 `/admin` 同端口；OTA 下发 `EnglishAssistant-4.0.0.apk`）。**
需求与实现口径见 `docs/compose/spec/video-course-v4-requirements.md`、`docs/compose/spec/video-course-v4-implementation.md`。

性质：产品形态切换。v3.0.0 的微信式情景对话从 App 全部撤出，首页直接是视频课列表；
后端旧路由与旧表保留（3.0.0 旧包仍可调通旧接口，避免过渡期直接不可用）。

### 用户可感知

- **首页 = 视频课列表**：课程卡展示课号/中英标题/角色、跟读与对话完成轮数与最好成绩平均分；顶部累计已开口轮数/已学完课程。旧情景对话、群聊、自由对话、自定义场景入口全部从 App 移除；设置入口保留（更新失败逃生门）。
- **两种练习模式（全部可选、不设门槛）**：课程、模式、轮次都能直接进入，不按分数或完成度解锁任何内容。
  - **跟读**：按轮次播放视频与原声（可重听），字幕被遮住；按住话筒跟读并提交讯飞 ISE 评分，可重录；显示总分、发音/流利/完整、逐词分（词+音标+分）与建议。
  - **角色对话**：先选一个角色；其他角色轮次播放原视频原声；轮到用户角色时只循环播放画面并静音（不播原声），等用户按住话筒说出这一轮，提交评分后才可点「听原句」；只给用户自己的轮次计分。
- **分级提示**：每轮（两个模式、包括其他角色的轮次）都可点提示：中文意思 → 英文台词 → 收起；显示在 App 自己的文字层，不揭开视频字幕；不限次数、不扣分，每次展开调用 `/hint` 记录，收起不记录。
- **字幕遮挡**：样片内嵌的中英字幕由 App 按课程配置的 `mask.top/bottom`（Lesson 1 top=0.75，Lesson 3 top=0.78，bottom=1.0）覆盖不透明黑层，始终启用、无关闭开关。
- **进度与成就感**：每轮/每模式保存完成状态、最好成绩（只升不降）、尝试次数；重进 App 从后端恢复；课程页有轮次列表与两模式进度；本课小结显示各模式完成轮数、平均最好成绩、累计开口与下一步引导；不设排行榜/打卡/失败惩罚。
- **首版内容**：新概念 1 Lesson 1《Excuse me!》（6 轮）与 Lesson 3《Sorry, sir.》（7 轮）；按角色一轮切分（长轮内多句合并），只保留第一遍、去掉标题卡/音乐；英文以视频实际口播为准（Lesson 3 用 `Here's your umbrella and your coat.`）。

### 管理端（Web，与 API 同端口）

- 新增 `/admin` 运营管理页（原生 HTML/CSS/JS，无构建、无 CDN）：密码登录（`ADMIN_PASSWORD` + HttpOnly cookie；也支持 `X-Admin-Token` 供脚本调用）、课程列表（草稿/已发布）、新建课程（元数据 + 脚本 JSON 粘贴/文件导入 + MP4 选择）、视频上传（原始二进制 `PUT /admin/lessons/{id}/video`）、角色与轮次表格编辑、视频预览叠加 mask、按轮次试看、字幕遮挡比例配置、自动切分、发布/下架。
- 课程脚本结构：`{book, lesson_no, title_en, title_zh, roles:[{key,name_en,name_zh}], turns:[{key,role_key,text_en,text_zh,start_ms,end_ms}], mask:{top,bottom}}`。
- 自动切分（`POST /admin/lessons/{id}/align`）：ffmpeg 抽音轨 + 能量 VAD + 重复周期裁剪 + 可选讯飞 IAT 文本相似度 DP；为**尽力建议**，无凭据或低置信度时保留/返回可人工修正的结果与 `align_warning`。两课种子脚本已带逐轮准确时间，不依赖自动切分。
- 种子导入脚本：`backend/scripts/seed_video_courses.py`（按 `book+lesson_no` 幂等创建/覆盖 + 上传视频 + 发布）。

### 后端与工程

- 新增表（只增不改旧表）：`video_lessons`（doc JSON + video_path + status）与 `video_progress`（`(user_id, lesson_id, turn_key, mode)` 唯一，attempts/best_score/last_score/best_detail/hints_used）；迁移 `a4c9e2f7b613` 接在 v3.0 `e7a2c4f0b913` 后，SQLite/PG16 双向可逆。
- 新增学习端 API：`GET /api/v1/video/lessons`、`GET /api/v1/video/lessons/{id}`、`POST .../turns/{key}/score`、`POST .../turns/{key}/hint`。评分严格走真实讯飞 ISE：`source != xunfei` / 未配凭据 / 调用失败一律 503 `SCORING_UNAVAILABLE`，不写进度、不返回占位假分（v3 旧对话链路不动）。
- 静态面：`/static/video` 挂载 `backend/static/video`（按 Range 提供源视频，App 用 Media3 ClippingConfiguration 按轮起止播放）；Dockerfile.prod 安装 `ffmpeg`；compose 增加 `./static/video:/app/static/video` 挂载与 `ADMIN_PASSWORD` 透传。
- Android：新增 Media3 `media3-ui` 依赖、VideoApi/DTO/Repository、VideoHome/VideoLesson/VideoPractice/VideoSummary 四类页面与 ViewModel、Hilt 注册；旧 chat 屏幕文件保留但导航不可达；`versionCode=17`、`versionName=4.0.0`；`settings.gradle.kts` 保持官方 `google()`/`mavenCentral()`（本机镜像仅本地注入，不入库）。
- 验证基线：后端 **303 tests passed**（Python 3.12 容器；Python 3.10 本机的 5 个 `asyncio.wait_for` 测试差异不影响 3.11 目标）；Android **168 JVM tests / 0 failures**、ktlint 0、detekt 通过、`assembleDebug` 与签名 `assembleRelease` 成功；APK `versionCode=17/versionName=4.0.0`、证书 SHA-256 `d76d7f03…0ee5532`、非 debuggable。
- 未做真机 UI 走查（本盒无设备）：视频遮罩、ExoPlayer 片段循环、录音与评分交互目前证据为源码/编译/JVM 单测与后端接口实测。

### 已知边界

- 首版只上线 Lesson 1、3 两课；72 课 docx 清洗、学员端上传视频、任意视频自动字幕/说话人识别均不在本版。
- 角色对话用户自己那一轮在本次进入页面后需提交一次才可「听原句」；重新进入历史已评分轮次同样需本次提交后才可听原声。
- 管理页自动切分是辅助建议，运营需逐轮核对/修正后发布；`mask` 为按视频高度比例遮挡底部字幕带。
## v3.0.0 — 2026-10-30 · 大改：单词练习全删，App 变成一个微信式情景对话聊天器

**状态：开发完成、双端四道门全绿；未 push、未打 tag、未部署生产。** 本盒即生产机（`:5173`），
现网仍在跑 v2.3.1 的后端与 APK，本批改动只存在于 worktree 分支 `feat/dialogue-chat-revamp`。
发版与部署需要单独授权（含 `publish_apk.sh` 与 `APP_MIN_SUPPORTED_VERSION` 的裁决）。

性质：产品形态重写。删掉全部单词/句子级重复操练，把「一次能持续推进的情景对话」变成唯一主功能，
并用微信聊天框的界面呈现。方案与全部裁决见 `docs/compose/spec/dialogue-chat-revamp.md`。

### 用户可感知

- **App 只剩两个界面**：会话列表（= 场景列表）与群聊页。底部 4 Tab（首页/课程/词汇/我的）取消，
  23 个导航目的地收缩到 4 个。设置仍从列表右上角「⋯」进 —— 它是更新检查失败时的逃生门，不能删。
- **删除的功能**：词汇 Tab 与弱词本、弱词专项训练（跟读单词）、情景课的「打基础」四题型、
  整句跟读与影子跟读、表达库、CEFR 测评、练习记录、统计与能力画像。
- **12 个生活场景，每场 2-3 个角色**：餐厅点餐、咖啡店、机场值机、酒店入住、看医生、租房看房、
  购物砍价、问路、接机、交朋友闲聊、团队会议、工作汇报。角色各有固定昵称与音色
  （Mia/Chloe/Milo/Dean），头像为首字圆形色块。自定义场景（一句话生成）保留，并同批产出角色表。
- **角色消息是语音条，不是文字**：默认只显示语音时长与波形，点击才播放并展开文字（中英对照）。
  语音条的音频在台词请求内合成（实测冷合成 1.41-1.96s、缓存命中 0s）；**合成超时只让语音条进入
  「待补」状态，客户端按需自取 `/tts`** —— 台词已经生成好了，绝不因为没声音而把这一轮判成失败。
- **可以说中文，对话照样往下走**：语音一律走讯飞 IAT `language="zh_cn"` 中英混读听写
  （实测：中文音频逐字正确；纯英文音频的转写与 `en_us` 实质等价；`en_us` 对中文音频出乱码）。
  角色听得懂中文，用英文继续推进议程，不要求学员说英文、不纠错。
  **输入栏没有「中/EN 切换」控件** —— 说哪种语言由服务端从转写文本事后判，让学员开口前先声明
  语言是把系统能自己做的事推给用户。也支持文字输入。
- **每轮评分 + 建议回答**：评分四维 = 切题度 / 信息量 / 得体度 / 任务推进；学员主动说英文时
  另附讯飞 ISE 逐词发音分，**说中文或打字时这一轴整行不出现**（不是 0 分 —— 0 分等于说「测了且很差」）。
  评分走后台作业异步回填，请求里不等它。建议回答是每轮台词一起返回的字段，落成默认折叠的
  「💡 建议回答 · 看提示」气泡，**开口前就能看，不额外花一次 LLM 调用**。
- **长按翻译**：角色台词与建议句自带中英对照，长按是客户端本地切换，不发请求；只有学员自己那句
  （典型是中文）走新增的 `POST /translate`。翻不出来给一句可读中文提示，**绝不把原文当译文显示**。

### 工程摘要

- 后端路由面从 40+ 收到 12 个：`/dialogue/*`（新增线程端点）、`/tts`、`/translate`、
  `/scenes/jobs/{job_id}`、`/llm/models`、`/app/version`、`/health`。
  **`GET /scenes/jobs/{job_id}` 必须保留** —— 它是自定义场景骨架与已退役整课生成共用的轮询地址。
- 新表 `dialogue_threads`（迁移 `e7a2c4f0b913`，SQLite/PG16 双向可逆）：一个用户一个场景一条会话，
  `doc.messages` 是客户端渲染的唯一真相。**旧表一张不删**（drop 不可逆而产品改动不需要它），
  只删代码路径。客户端 Room 的 `AppDatabase` 实体列表与 `version = 3` **逐字未动**：Room 2.6.1 的
  schema 身份哈希在 version 不变时一改就崩存量安装（`checkIdentity` 无条件 throw）。
- 时延门新增一条同步路径且**正好顶格**：`IAT 8 + max(ISE 8.5, GEN 14) + TTS 3 = 25.0`，
  门是 `25 + 5 ≤ 30`，零余量。因此求和表额外钉了一条「它必须正好等于门」的断言，
  谁放宽预算这条就红，逼他重算而不是让零余量悄悄存在。
- 服务层收缩：`mission_engine`（1311 行）改名 `turn_generation`（约 250 行），
  `drill_grader`（1044 行）收到 232 行只剩 `_judge` 收口；整删
  `course_generator`/`scene_store`/`ability_engine`/`course_progress`/`corpus_loader`/
  `assessment_engine`/`models/course`。
- 台词 schema 由五字段扩到七字段（`speaker` / `next_beat`），JSON 形状改由字段清单**派生**，
  群聊那份 = 共用的五字段 + 多问的两格，杜绝两份手写形状各自漂移。

### 实测留证（本盒真凭据，非替身）

- `backend/scripts/smoke_thread_turn.py` 真火跑完整主链路：12 场目录 → 开会话落 2 颗开场白气泡
  （各带真实 48kHz 音频 URL）→ 二次开线程幂等（同 id、不重复落开场白）→ 学员中文语音 3.5s →
  讯飞 `zh_cn` 逐字转写 `'我想要一份牛肉面，汤里不要放香菜。'` → LLM 接住中文并用英文推进
  `"Got it, beef noodles with no cilantro. Would you like a drink to go with..."`（该句亦带真实音频）
  → 建议回答气泡随台词返回 → 评分卡 `pending` 由作业翻成 `ready`（四维 + 中英点评）→
  确认说中文这一轮**没有**发音轴。
- **一个待裁决的产品发现（本批未擅自改）**：真火首轮评分给了 36 分，点评是「重复了最初的点单，
  未回应当前议程（处理错误或结账）」—— 而议程游标 `beat_index` 才 0，学员第一句就点单完全正确。
  判分 prompt 让模型自行把议程往前推再回头打学员，会系统性压低初学者首轮分数。要修得先定
  「议程游标以谁为准」，不是把分数调高。
- `backend/scripts/smoke_iat_lang.py`：`zh_cn` 与 `en_us` 对四类音频（纯英文长句/短句、纯中文、
  中英混读）的转写对照，是「一条 zh_cn 通路 + 删掉语言切换控件」的证据基础。

### 验证

- 后端四道门：`ruff check` / `ruff format --check` / `mypy app`（57 文件 strict）全过；
  `pytest` **269 passed**（基线 653；退役功能带走 24 个测试文件共 384 例，本批新增
  threads 14 + thread_turn 18 + translate 9 + 场景形状 15 等）。被删用例对应的是已从产品移除的功能，
  仍然有效的契约是**改写迁移**而非删除：「素材必须进 prompt」改守 `thread_turn.turn_messages`、
  「注册了 device 必须 commit」改守 `POST /dialogue/threads`、「客户端 model_id 在目录内被尊重」
  改守线程轮、「api 侧不许长出第二套模型解析链」改成正面断言。
- Android 四道门：`ktlint.sh` exit 0；`testDebugUnitTest` **160 passed**（基线 384，退役屏带走用例，
  新增 `ui/chat` 22 条纯函数锁）；`detekt` 从基线 103 降到 **23** 且 `ui/chat/` **零贡献**；
  `assembleDebug` 成功。
- 版本身份：`versionCode 15 → 16`、`versionName 2.3.1 → 3.0.0`，与 `android/app/src/main/**`
  同范围提交，满足 CI `release-gate`（未使用 `release-gate-skip` 逃生口）。

### ⏳ 待办（发版批）

1. **真机走查**（本盒无 Android/鸿蒙设备）：语音条播放与「点击出文字」、长按翻译、按住说话、
   中文语音听写、评分卡三态出现与消失、建议折叠展开、连发两轮不重复 key。
2. **发版与部署需单独授权**：后端大扫除后 ≤v2.3.1 的旧包调被删端点会 404 —— 部生产前必须先定
   `APP_MIN_SUPPORTED_VERSION`（强更）与发布链（tag → CI → `publish_apk.sh`）。
3. **首轮评分偏严**（见上）需要一次裁决。
4. 既有债（本批未扩大）：`ui/scenes/GeneratePollingPolicy.kt` 与 `GradingPollCadence` 节奏常量重复，
   可在下个版本合并。

## v2.3.1 — 2026-10-19 · 修「OTA 装不上（签名不一致）」与「华为/鸿蒙全部声音不出声」

性质：发布链路加固 + 音频采样率统一 + 播放失败可见性。Android 侧以 versionCode 15 / versionName 2.3.1 随本批发版；后端 48kHz 落盘已合入（生产加载在发版收口时随 restart 生效）。

### ⚠ 一次性代价（必读）

**本版更换了应用签名证书。** Android 不允许不同证书的包覆盖安装，**强更也绕不过**，所以存量设备升级 2.3.1 必须先卸载旧版再装（本机录音回放随卸载丢失；服务端已同步的进度/画像/历史不受影响）。装完之后 OTA 恢复正常。这条已写进 `APP_RELEASE_NOTES`（弹窗直接可见）与 `docs/usage-guide.md`「安装升级」。

### 用户可感知

- **修「更新包与已安装应用的签名不一致」**：下载成功但装不上是这轮 OTA 的真实表现。根因实测在案 —— `release.yml` 一直跑 `assembleDebug`，CI 临时 runner 每次**新生成一把 debug.keystore**，7 个在役包实测 **5 种证书**（2.1.0 `bc389138…` / 2.2.0 `64f4fd59…` / 2.2.1+2.2.3 `ee3842b9…`=本机 key / 2.2.2 `be86c9dd…` / 2.2.4 `b742c20c…` / 2.3.0 `ac1b92fe…`）。现改为长期密钥 + CI 从 Actions Secrets 还原 + 出包后断言证书指纹，另有 `publish_apk.sh` 发布前的第二道门（缺 `APP_APK_CERT_SHA256` 或指纹不符即拒绝翻转 OTA）。
- **修华为/鸿蒙「App 里所有声音都不出声」**：所有播放通道交给 ExoPlayer 的 PCM 都是非强制采样率（TTS 24kHz、录音回放 16kHz），而 Android 只强制设备支持 44.1k/48k 播放 —— 该机起不了 AudioTrack，表现就是全盘静音。后端 TTS 与客户端回放现统一到 **48kHz**（容器仍是 WAV，零新依赖；**采集侧仍是 16k**，讯飞 ISE 链路一字未动）。
- **播放失败不再骗人**：以前 `onPlayerError` 只写日志再走「播完」语义，屏幕什么都不出现（而 release 构建连 Timber 都没 plant，现场也没有日志）。现在 12 处播放调用点都会给出中文原因 + Media3 错误码；错误码就是下一轮定位的取证通道（5001/5002=本机放不了这规格、2001/2004/2005=网络或找不到、2007=明文被禁、3003=容器不支持）。

### 工程摘要

- `android/app/build.gradle.kts`：新增 release `signingConfig`（`RELEASE_*` 走 gradle.properties → env 两级）；**缺凭据时 `assembleRelease` 在配置期直接失败**（实测 18s 就报）。守卫只在请求 release 任务时触发，CI 的 ktlint/detekt/testDebugUnitTest/assembleDebug 与本地 debug 三连不受影响。
- `.github/workflows/release.yml`：`assembleDebug` 改 `assembleRelease`，新增 `Require release signing secrets` / `Restore release keystore` / `Assert signing certificate fingerprint` 三步；资产路径与 `Rename` 步骤随产物目录调整。
- `backend/app/services/wav.py`：`SYNTH_SAMPLE_RATE` / `PLAYBACK_SAMPLE_RATE` 双常量 + `upsample_to_playback` + `wav_duration_ms`（**时长改读 WAV 头**，否则 1s 会被算成 2s，客户端进度条与跟读节拍跟着错位）；TTS 磁盘缓存键带上采样率，24k 时代的历史音频整体失效重建。
- `backend/scripts/check_apk_cert.sh` 新增；`publish_apk.sh` 在落地文件之后、写 `.env` 之前调用它。
- `audio/PcmResample.kt`（整数比上采样，纯函数）/ `audio/AudioErrors.kt`（错误码折叠成人话）/ `audio/AudioPlayer.kt` 加 `onError` 通道（`onCompletion` 保持末位参数，既有尾随 lambda 调用点语义不变）/ `audio/RecordingStore.kt` 存盘前上采样并写 48k 头。

### 验证（实测留证）

- 后端四门：`ruff check` / `ruff format --check` 全过；`mypy app`（清缓存后）65 文件无问题；`pytest` **653 passed**（新增 9 条采样率/上采样/时长换算/缓存键回归）。
- Android 三门：`ktlint.sh` exit 0；`testDebugUnitTest` **384 passed / 0 failed**（基线 374 增 10 条，只增不减）；detekt 与基线**逐条一致零新增**（103 → 103，唯一差异是 3 条既有 `LargeClass` 的行数量度漂移）。
- 签名链路：`assembleRelease` 连续两次（gradle.properties 通道 / env 通道且带 `clean`）证书 SHA-256 均为 **`d76d7f035b4243af9da97363ab0101382fc37af34d4659a032d0cff00eef5532`**，与长期密钥逐位一致；产物 `android:debuggable` 已消失（此前的 OTA 包是 `true`）；`check_apk_cert.sh` 对线上 2.3.0 包如实拒绝（`actual=ac1b92fe…`，exit 1）、对新签包放行（exit 0）。
- ✅ **OTA 已上线 2.3.1**（restart 后公网实测）：`/app/version` = `latest=2.3.1 / min=2.2.0 / source=env`，`release_notes` 内含「必须先卸载再装」那句；服务端 APK 全量下载 sha256 前缀 `4f0032ed`（与本机产物逐字节一致）、`aapt2` = `versionCode=15 / versionName=2.3.1`、证书 SHA-256 = `d76d7f03…`、`debuggable` 计数 0。
- ✅ **线上 TTS 已是 48kHz**：同一条 text+voice 的缓存键从 `cf390dde30d2cabe.wav`（24k 时代）变成 `00606e2dfa6fc341.wav`，证明历史缓存整体失效不命中；响应头 `rate=48000 / byteRate=96000`，`dataSize/96 == duration_ms == 3360`（时长没翻倍），RMS 5922 是真语音。`docker logs` 同窗口出现 1 条 `mimo tts ok`（确系新合成而非读旧盘）。
- ⏳ **待办**：① ~~GitHub Secrets 配好后重推 tag 补出 `Release APK` 资产~~ **已结（2026-10-20）**：Secrets/Variable 配齐后 run#22 十六步全绿，GitHub Release `v2.3.1` 资产由 `github-actions[bot]` 产出（14,703,259 B，asset digest `sha256:fc0923a1…`，与本机那份 `4f0032ed…` 同大小不同字节 —— zip 时间戳差异，签名以 CI 自身 `Assert signing certificate fingerprint` 通过为准）。随后 `publish_apk.sh v2.3.1` 把该资产拉回自托管，落地 sha256 与 GitHub asset digest 逐位相同（`fc0923a1…`），门禁 `cert ok`、公网整份回下同 sha、`debuggable` 计数 0 —— 「CI 签名 → GitHub → 自托管 → 手机」四段同证书闭合。过程中踩了两个坑并修在流水线里：断言步原先取 runner 自带的更新版 apksigner，其输出措辞与 sed 模式不符而误报「没签名」；以及 **tag 会钉住 workflow 版本**（tag-push 用的是 tag 提交里的 release.yml），故把 `v2.3.1` 从 `83f8841` 移到含修复的 `6aac174`（差异只含 workflow/.gitignore/docs，`android/**`+`backend/app/**` 一字未动，versionCode 仍 15）。**已实跑一次并有结论**：run#19（tag `v2.3.1`）恰好在新增的 `Require release signing secrets` 步骤失败、下游四步全部 skipped —— 即「缺 Secrets 就拒绝跑出一条可能换证书的流水线」按设计生效，这是门在咬合，不是回归；本盒无 `gh`，Secrets 需网页配置。本版 OTA 走 §3.1.1 登记的本机签名旁路上线；② 华为/鸿蒙真机复听（示范音 / AI 朗读 / 录音回放 / 影子跟读）与「卸载→装 2.3.1→此后 OTA 直接装」走查 —— **本盒没有该设备，48kHz 是基于「该机所有播放通道都是非强制采样率 + 用户回报全盘无声」的推断，不是真机结论**。若更新后仍无声，屏幕会直接给出错误码，按码归因，不再靠猜。

## v2.3.0 — 2026-10-19 · 对话升级：LLM 实时台词 + 双语参考 + 判分异步 + 自定义场景

后端已部署生产 `:5173` 并通过线上冒烟；Android 侧本批以 versionCode 14 / versionName 2.3.0 随发版批推送 CI，**GitHub Release 与 `publish_apk.sh` 收口（OTA 切 v2.3.0）在 CI 绿后另行执行**；真机走查 8 项仍未做（清单见 `docs/compose/reports/dialogue-live-generation.md`）。

### 用户可感知

- **实战 / 自由对话的台词改为请求内实时生成**：一次 LLM 调用产出五个字段（`reply` / `reply_cn` / `suggestion` / `suggestion_cn` / `learner_cn`），中文为空则该行不渲染。
- **判分（润色 / 语法 / 词汇 / 任务判定）不再占这条请求**，交后台作业；响应新增只增字段 `grading_status`，客户端按水位重新 `GET` 回填。
- **台词拿不到就是错误、不再假装**：503 `TURN_GENERATION_UNAVAILABLE`，这一轮不落库、不前进；剧本回放与写死兜底句全部删除。
- **修「自由对话越聊越重复」**：最近 10 轮台词进禁复写清单，加 `shown_suggestions`（≤8），场景 `description`/`persona`/`beats` 进 prompt。
- **自由对话 `/dialogue/turn` 首次纳入时延门**：求和 `IAT 8 + max(ISE 8.5, GEN 14) = 22.0 ≤ 25`；ISE 逐词分经裁决保留并与生成并行（音频不落库）。
- **双语参考上屏**（Android，v2.3.0）：台词可展开「译」；开口句默认双语；「我」气泡带中文；提示卡 / 任务清单中文透出。
- **自定义场景**（Android，v2.3.0）：用户一句话描述 → 后台生成骨架 → ready 后自动入列表并选中，仅本人可见。
- **未知或别人的场景 id 一律 404 `SCENE_NOT_FOUND`**，不再静默回落到内置场景。
- **场景目录 9 个场景填齐英中展示对** + `persona`/`user_role`/`beats`(3-6)/`openings`(≥2)/`suggestions`(≥2)。

### 工程摘要

- **请求内只剩一次台词生成调用**：新 `TurnGeneration` 五字段模型（全默认 `""`、上限 500）；`generate_turn` 走 `_judge` 唯一收口；socket 10s < 墙钟 14s；`temperature=0.7`；`extra_body=no_thinking_body()`。
- **判分移出请求**：`run_mission_grading_job` —— 逐轮 `grading` 态 + 顶层指针、在途门、终态 CAS 防画像双计、重启水位重派、失败静默。
- **新设置 `llm_disable_thinking`**（默认 false）；本生产机 `.env` 已设 true 并 restart 生效——实测台词路 thinking-on 11-25s → 关闭后 2-3s。
- **新表 `dialogue_scenes`**（`scene_key` 指纹唯一索引 upsert 幂等、doc JSON、ready-only 可见）+ `generation_jobs.kind`（迁移 `c3b7e5a91d24`，**生产已 auto-upgrade**）。
- **新端点**：`POST /dialogue/scenes/custom` → 202 并复用 `GET /scenes/jobs/{id}` 轮询；ready 后 `GET /dialogue/scenes`（带身份）合并返回（`kind="custom"`，其 `title_en`/`description_en` 设计性恒空 = 按学员语言展示）。
- **`/dialogue/generate` 设备身份注册补 commit**（审查修复）。
- **场景目录 dataclass 默认值删掉**以逼漏填；静态「下一句」兜底字段删除，并有测试钉死**不得复活**（「每轮同一句」的根因）。
- **Android（v2.3.0）**：新 `BilingualText`（次级语言空白 ⇒ 整行不渲染）；判分异步 UI（pending 占位「评分生成中…」按水位 `GET` 回填、failed 静默但不停轮询、老数据不渲染、`source=="pending"` 不触发降级横幅）；「+ 自定义场景」弹层 → 202 → 轮询 → ready 自动入列表并选中；三条对话请求带 `device_id`；503 后用户气泡保留；错误码表加两中文条目；**实战页气泡 `LazyColumn` key 改单调 id** 修掉重复 key 崩溃；DTO 全 add-only + 默认值。
- **后端四道门**：`pytest` **644 passed**（586→644）/ `ruff check` / `ruff format --check` / `mypy` 全绿。
- **Android 门**：ktlint 0 + JVM 单测 **374/374**（337→374）；detekt 103（100→103），新增 4 条全是 300 行体积阈值的 `LargeClass`/`LongMethod` 存量口径，留待独立整理批。

### 验证与边界

- **生产 `:5173` 冒烟已过**：新链路真实 LLM 两轮对话 / 生成 / 自定义场景 404 面，`gen_ms` 打点 ~2s。
- **未做（发版前人工验收）**：真机 Compose 走查（无设备）——双语 / 判分第三态 / 503 后气泡保留等渲染面只能真机确认。
- **未做**：push。
- **由发版批决定**：versionCode / versionName 与本节由「Unreleased」转为定版（release-gate 届时要求 bump + 定稿 CHANGELOG）。

## v2.2.4 — 2026-09-28 · 修「更新检查失败弹窗锁死整个 App」+ 失败信息可读化

versionCode 13 / versionName 2.2.4。**纯 Android 客户端加固**：后端零改动；非强更（`APP_MIN_SUPPORTED_VERSION` 维持 2.2.0）。

### 用户可感知

- **「检查更新失败」弹窗终于能关掉了**（本版主修复，2026-09-14~26 生产端口被占事故的客户端侧根治）：旧版关掉失败弹窗会**立刻重新检查**，服务端不可用时就是「知道了 → 再失败 → 弹窗回来」的死循环，模态框把用户锁在任何页面之外——连「设置」（改服务器地址的唯一入口）都进不去。本版起关闭只关弹窗，不再触发任何请求。
- **失败弹窗新增「进入设置」逃生门**：一键跳到服务器地址设置页，服务端迁移/换端口时用户可自助改址。
- **失败信息不再是天书**：旧版把原始异常文本（内嵌整段 HTML/JSON 响应体）直接上屏；本版固定为「无法连接更新服务，请检查网络后重试」，只有本来就是给人看的中文提示才原样保留。
- **切后台回来不再被弹窗打断**：回前台的自动重查改为静默——失败只记日志；冷启动首查仍会弹一次告知。

### 工程摘要

- **`AppUpdateManager.checkForUpdate(force, silent)`**：`silent=true` 失败不外露（归位 `Idle`，仅 `Timber.e`）。三个纯函数钉行为（与 `decideUpdate` 同一套「剥出 Android 类、JVM 可测」口径）：`sanitizeUpdateFailureMessage`（≤80 字、无 `<>{} ` 残片、含中文才放行，否则回落固定文案）、`collapseSilentFailure`、`dismissedFailureState`。
- **`MainActivity`**：`onDismissFailure` 由 `check(force = true)` 改为 `dismissFailure()`；`onResume` 改调 `check(silent = true)`；`navController` 提升到 Activity 层——`UpdateHost` 是 `AppNavHost` 的兄弟节点，失败弹窗的「进入设置」需要它。
- **`AppNavHost.openSettingsScreen()`**：栈语义与底部栏切 Tab 一致（先回「我的」再进「设置」，返回键落「我的」不吐回深层页）；`AppNavHost(navController)` 保留默认参数，老调用方零改动。
- **`UpdateDialog` 拆出 `FailureDialog`**：知道了 / 进入设置双出口，点弹窗外与返回键同「知道了」。
- **detekt**：新增 `UpdateDialog` 8 参触发 `LongParameterList`，按仓库既有处置加 `@Suppress` + 理由注释（口径同 `BriefingViewModel`）；全量报告与 HEAD 基线逐条一致（100 条存量、零新增）。
- **测试基线**：Android JVM 单测 **337 passed** 全绿（326 + 11 新增：`AppUpdateFailureHandlingTest` 行为锁——dismiss 折叠 Failed→Idle 且不吞升级提示、静默失败不外露/非静默仍弹、序列化与 HTML 残片文案不上屏、纯中文 App 级消息保留、超长拒绝、端到端组合）；ktlint 清零（CI 同版 1.3.1 CLI 口径）。
- ⏳ **真机验收**：断网冷启动 → 失败弹窗出现一次 → 点「知道了」不再回弹 → 「进入设置」落到设置页；后端恢复后冷启动无失败弹窗、OTA 正常。

## v2.2.3 — 2026-09-14 · 修「测评完回『我的』页看不到四维能力维度」+ Tab 数据陈旧

versionCode 12 / versionName 2.2.3。**纯 Android 客户端修复**：后端零改动、无需部署；非强更（`APP_MIN_SUPPORTED_VERSION` 维持 2.2.0）。

### 用户可感知

- **修「完成能力测评后，个人中心不显示能力维度」**（本版主修复）：根因是「我的」/「首页」Tab 只在**首次进入**时拉一次画像与统计，而底部 Tab 切换用返回栈 `saveState/restoreState` 恢复、ViewModel 不重建——从「我的」点「去测评」→ 完成 → 回「我的」，看到的仍是测评前快照（雷达空白）。本版起两个 Tab 每次**恢复可见**（测评/练习返回、切回本 Tab、App 回前台）都会重新拉取：测评完立即看到四维雷达 + CEFR 徽章。
- **首页「未测评引导」卡即时消失**：测评完成后回到首页，「5 分钟测出你的英语水平」引导卡不再残留（同因：画像在返回时重拉）。
- **词汇 Tab 弱词数不再滞后**：做完「弱词训练」毕业一个词后回到词汇 Tab，弱词徽章即时更新（同 bug 类：本地 Room 数只在首次进入时读）。
- **空态文案更诚实**：「我的」画像卡按是否已测评区分文案——已测评的学员不再看到「先完成一次跟读或情景课」「完成一次测评即可补全画像」这类与实况矛盾的提示（判级/画像没写入时改说「继续练习即可点亮」）。

### 工程摘要

- **`MeScreen` / `HomeScreen` / `VocabHubScreen` 加 `LifecycleResumeEffect(Unit)`**：恢复可见即调 `viewModel.refresh()`（lifecycle-runtime-compose 2.8.7 稳定 API；NavHost 只组合栈顶目的地，返回/Tab 切回必触发）。幂等 GET/Room 读，刷新期间旧数据保持不闪烁；一次改动覆盖「测评返回 / 练习后返回 / 切 Tab / App 回前台」全部陈旧场景。
- **`MeViewModel` 降级条件收紧**：去掉 `|| current.assessed` 子句（git blame 溯源为 P7 首版引入）。当前后端下「已测评但四维全空」不可达（真判级必写 ≥3 维证据），删除后行为等价；口径更自洽——画像有真证据才不被 `GET /stats` 兜底覆盖，无证据一律允许兜底画「不完整」雷达。
- **`AssessmentResultHolder` KDoc 对齐实现**：删掉「holder 为空时自读 `GET /ability` 兜底」的过期描述——实际行为是错误态并提示去「我的-能力画像」查看；行为未改。
- **刻意不改（核查后记录）**：① `deviceId` 随系统备份/恢复＝「换机不丢进度」，是既有身份续档行为，未加提取规则排除（双设备同身份为低频低害场景，待账号体系引入再解）；② `AbilityProfile.userFound` 为 API 契约标记且被 DTO/单测钉住，保留。
- **测试基线**：Android JVM 单测 **326 passed** 全绿（本版为刷新时机与文案调整，纯逻辑未变，无新增用例）；ktlint 清零（CI 同版 1.3.1 CLI 口径）。
- ⏳ **真机验收**：我的 → 去测评 → 完成测评 → 回「我的」：雷达四维 + CEFR 徽章出现；首页引导卡消失；词汇 Tab 做完弱词训练返回徽章减少；断网切回 Tab 旧数据保留不白屏。

## v2.2.2 — 2026-09-13 · CEFR 测评判级异步化: 三维空白的根治 + 「重新判级」翻案入口

versionCode 11 / versionName 2.2.2。**需要后端同步部署**（两端各自向后兼容，可独立发布，见下）。

### 用户可感知

- **修「测评完只有发音维有分，其余三维全空」**（生产实锤根因）：判级 LLM 调用受免费额度限速，两次都在 20s 同步硬预算处撞墙 → 走 stub 诚实空态（只回真实 ISE 发音分）→ 幂等回放又把这份空结果固化。本版把判级整体移出请求：交卷立即返回「判级中」，后台作业用 **120s** 预算慢慢判，客户端每 3s（退避到 9s）轮询，上限 150s——限速下的判级不再被砍成空态。
- **结果页新增「重新判级」**：stub 结果（含本版之前被固化的存量测评）一键重判，**不需要重做题**；判级结果就位后四维雷达 + CEFR 徽章直接翻案，画像只写一次。
- **空态文案不再误导**：stub 场景下三维不再显示「补一次练习或测评就会点亮」（缺的是判级可用度，不是练习量），改说「AI 判级未完成，可重新判级」；后端 stub 说明同步修正「分维度都为空」与实际带发音分的自相矛盾。
- **画像兜底**：判级未完成且你的日常练习已积累该维证据时，结果页以画像分补位并标注「来自日常练习画像，仅供参考」；证据不足的维仍诚实显示「待补」。轮询超时（>150s）诚实告知「判级仍在后台，完成后可在『我的-能力画像』查看」，不报错。

### 工程摘要

- **后端（`assessment.py`，照 §P6 总评作业标准件）**：`POST /assessment/{id}/complete` 新增 opt-in 字段 `async_judge`——老客户端不传走既有同步路径（20s 预算，**行为零变化**）；新客户端传 true 得 202 `{"status":"judging"}` + 后台作业 `run_assessment_judge_job`（`ASSESSMENT_JUDGE_JOB_BUDGET_S=120`，自建会话，失败/超时必落 stub 终态）。新增 `GET /assessment/{attempt_id}/result` 轮询端点（completed 回放、judging 且作业不在飞重派——进程重启的孤儿自救、running 409）。`attempt.status` 新增 `judging` 态（String(16) 自由串，无迁移；judging 期间 answer 自动 409）。**防双计门**：`record_step_evidence` 不按 step_id 去重，作业落库走 `UPDATE … WHERE status='judging'` 条件写回，并发双跑输家整事务回滚，画像/事件只写一次。
- **Android**：`JudgePollingPolicy`（3s→9s 退避、150s 上限，纯函数 JVM 锁）+ `pollJudgeResult` 共享轮询循环（收卷与重判同一节奏）；`AssessmentCompleteResponseDto` 以 `status` 区分联合形状（judging→null 终态→域模型），旧后端同步返回完整结果时天然短路轮询（滚动发布兼容，pydantic 忽略未知字段已核实）。`AssessmentFlow.dimensionAdvice` 增加 `isStub`/`profile` 参数。
- **时延契约登记**：`test_latency_budget.py` 静态锁同步——judge_level 签名默认值=sync 预算、作业调用点点名 `ASSESSMENT_JUDGE_JOB_BUDGET_S`、新增「作业预算必须大于同步预算」与「async 分支不许 await judge_level」AST 看门狗（总评 R2 复发防护的测评版）。
- **发布前冒烟揪出的二阶根因（同版修复）**：异步化部署后对生产 attempt 的判级冒烟 **24s 即落 stub**，日志 `LLM 调用失败: Request timed out.`——上一轮只放宽了**墙钟**（`hard_budget_s`→120s），而 `_judge` 传给 openai SDK 的**单次 socket 超时**仍是 `LLM_TIMEOUT_S=20s`（`max_retries=0`），先到先斩，作业预算形同虚设。教训入档：**墙钟与 socket 两级超时必须同扩**。新增 `ASSESSMENT_JUDGE_JOB_TIMEOUT_S=100.0`（介于同步 20s 与墙钟 120s 之间），`judge_level` 加 `timeout_s` 参数透传，作业调用点点名；**同步路径缺省不动（老客户端 30s 契约零变化）**。补 2 把静态锁 + provider 桩行为测试各钉住"缺省=20 / 覆写=100 真透传到 chat"。
- **测试基线**：后端 **582 passed**（573 + 9 新增：202 契约/作业终态/写入门/条件写回门/重判翻案/在途幂等/归属门 + 预算静态锁 2 条）；Android JVM 单测 **326 passed**（318 + 8 新增：联合形状反序列化 ×3、轮询节奏 ×3、stub 文案与画像兜底 ×2）。ktlint 清零（CI 同版 1.3.1 CLI 口径）；detekt 维持 main 既有基线（本就 continue-on-error，本次拆分重构把 `dimensionAdviceCn` 复杂度从 24 降到 ≤21，无新增违规类别）。
- **部署与兼容**：后端先行部署对老客户端零影响（不传标志走原路径）；新客户端打旧后端时判级仍同步（但不再有重判入口），两端都更新才是完整体验。存量 stub 测评在老客户端上仍会回放空态（可接受，升级后可「重新判级」救回）。
- ⏳ **真机验收**：生产部署后真机交卷一次，`docker logs -f english-api-prod` 应依次出现 `assessment judging accepted` → `assessment judge job published | source=llm` → 轮询 GET 200，结果页四维雷达全亮。

## v2.2.1 — 2026-09-12 · 录音条改实时声量脉冲 + 评分反馈卡重做

versionCode 10 / versionName 2.2.1。**样式补丁版**：无 API 契约变更、后端代码零改动。强更语义本版**补设**：随发布把 `APP_MIN_SUPPORTED_VERSION` 提到 **2.2.0**（补上 v2.2.0 拖欠的那次强更）——低于 2.2.0 的旧包收到**不可跳过**的升级提示；v2.2.0 及以上照常可「稍后再说」（对 2.2.1 本身仍是非强更）。

### 用户可感知

- **录音条从"滚过去的波形"改成"当下的声量"**：v2.2.0 的滚动波形（40 根细条、≈1.6s 历史、松手定格形状）换成**实时声量脉冲条**（`RecordingPulseMeter`）——5 根中心高两端低的条跟着当前音量跳动（数据源是 `AudioRecorder.levelFlow` 的 VU 包络，快起慢落）；松手后整组**定格在本条峰值**并变淡，直到评分回来；空闲时画一条淡底轨。
- **评分反馈卡统一重做为中性卡**：打基础 `DrillFeedbackCard` / 跟读与角色对话 `ScorePanel` / 自由对话 `FreeScoreCard` 收敛到同一形状——**中性卡 + `ScoreRing` 分数环（分数带染色）+ 五维/三维子分进度条（`SubScorePill` 原地重样式）+ 逐词染色芯片（`WordChip`：色底，词 + 音标 + 分数）+ 建议/引擎转写引用块**；打基础评分卡新增入场动画。弱词训练卡经共用件自动受益。逐轮气泡条、影子跟读行内分、复盘页、成绩页、CEFR 一律不动。

### 工程摘要

- **滚动波形管线整体退役**：删除 `RecordingWaveform.kt` / `WaveformGeometry.kt` / `WaveformHistory.kt` 及两个对应测试文件——沿用 v2.2.0 删 `RecordingLevelIndicator` 的「编译器强制迁移」先例。「收工保留波形历史」的决策随缓冲区一起退役：定格峰值改由 UI 端捕获（`nextPeak` 纯函数 + JVM 单测钉住「`finalizeTake` 先清零、`isBusy` 后翻转」的竞态）。`AudioLevelMapping` 及其 **8** 个单测未动（此前文档写 9 个，是错的）。
- **无障碍文案诚实规则随组件迁移**：LIVE 态不提滚动/波形，FROZEN 态不说「正在录音」。
- **debug 包默认后端切到生产公网端点**：`BACKEND_BASE_URL`（debug）从模拟器回环 `http://10.0.2.2:8000/api/v1/` 改为 `http://118.89.58.84:5173/api/v1/`，与 release 同源——debug APK 装在任何手机上都开箱即用，不再指向"只有开发机模拟器才连得到"的地址（这是"模拟主机"反馈的根治）。本地联调走 App「设置」页覆盖 Base URL（设置页的默认值提示文案同步更新）。设置页覆盖逻辑、cleartext 许可、release 端点均未动。
- **强更补设（服务端配置，非代码）**：`backend/.env` 设 `APP_MIN_SUPPORTED_VERSION=2.2.0` 并 `deploy.sh restart`——v2.2.0 发布时按 SOP 应设而实测从未生效（OTA 一直返回哨兵 `0.0.0`/`force=false`），旧 v2.1.0 包在 finish-mission 202 契约下收工拿空 `review` 的暴露面就此关闭。**回滚 APK 时必须同步把它改回 `0.0.0` 哨兵**，否则用户被钉死在一个已下架的版本要求上（operations.md §3.2 的既有警示）。
- **测试基线**：Android JVM 单测 **318 passed**（预期 328 − 23（波形两测） + 13 = 318，实测全绿）；⚠️ 诚实口径：**开工时实测基线是 328**，旧文档写的 327 在开工前就已过期。后端 **573** 未动（零改动）。ktlint 干净。
- **已知边界**：`AssessmentScreens` 的 `isBusy=false` 硬编码保持原样——该页与 v2.2.0 行为一致（永不显示定格态），记为已知边界而非疏漏。
- ⏳ **v2.2.1 真机验收尚未执行**（与 v2.2.0 同款诚实口径）：脉冲条手感与评分卡观感目前只有源码 + JVM 单测作证据；发版状态以 `docs/operations.md`「发版状态与验收状态」节为准。

## 运维拓扑收敛 — 2026-09-11（无客户端版本变更，真机无需重新下载）

### 工程摘要（代码/脚本侧改动已落在 `8757dda`；本条记录它 + 同批文档对账；**未发生任何部署**）

- **退役 legacy 裸进程回滚路径（决定性实测）**：`backend/scripts/deploy.sh` 删除 `start-legacy` / `stop-legacy` / `legacy_alive()` 与旧 `status` 里那条只认 5173 的 WARN，usage 收敛为 `{start|stop|restart|status|migrate|logs [n]}`。这不是顺手清理——`docs/operations.md` 一直把 `start-legacy` 写成「回滚逃生口」，而实测它依赖的 `.deploy.env` 里 `PROD_DB_URL` 指向 `postgresql+asyncpg://…@127.0.0.1:5432/english_prod_5173`，即 **dev postgres 容器（`english-postgres`）里的同名库**，内容实测 **1 user / 0 sessions / 0 history**；真生产库（`english-postgres-prod` 内、卷 `english-prod-pgdata`、不发布宿主端口）为 **4 users / 2 sessions / 1 history**（最新会话 2026-09-10 00:20:54+00）。照旧文案「回滚」过去等于把生产切到空库，学员进度、历史、能力画像全失——**它是数据丢失陷阱，不是安全网**。
- **后端回滚改为源码口径**：`git checkout v<上一版> -- backend/ && backend/scripts/deploy.sh restart`（compose 从工作树重建，用**真**生产库）。⚠️ 同批写进 operations.md 的警示：`scripts/docker-entrypoint.sh` 每次启动跑 `alembic upgrade head`，**跨迁移边界的源码回滚会失败**——库已在更新的 revision 上，旧代码的 `backend/app/db/migrations/versions/` 不认识它，alembic 报 `Can't locate revision identified by …`；回滚前先 `git diff --name-only v<上一版>..HEAD -- backend/app/db/migrations/`，非空就必须先有 downgrade 方案（本轮核实 `v2.1.0..v2.2.0` **未改任何迁移文件**，故 2.2.0→2.1.0 安全）。一并入账的已知缺口：`RELEASE_TAG` 没有任何脚本会设置，镜像恒为 `english-assistant-api:local`、每次 rebuild 覆盖——**今天没有基于镜像的后端回滚**。
- **删除的文件**：`backend/scripts/cutover_to_compose.sh`（其 :89 的 `pkill -f "uvicorn app.main:app…"` 是仓库最后一处按模式杀 uvicorn 的代码；且陈旧库 drop 后它的第一步 `pg_dump` 必然失败、脚本永久失效——git 历史即记录）；`backend/.deploy.env`（gitignored，唯一键 `PROD_DB_URL`——明文 DSN 指向陈旧库，唯一消费者是 `start-legacy`；`.gitignore` / `backend/.dockerignore` 条目同步清除）；`backend/logs/english-backend-5173.log` 与 `english-backend-8000.log`（按精确文件名删）。**刻意保留**：`backend/logs/pre-compose-cutover-20260907T111032Z.dump`——已验为有效的 `PostgreSQL custom database dump v1.15-0`、35357 字节、Sep 7 19:10，是那份陈旧库内容的**唯一既存备份**。**留档史实**：被删的 `english-backend-8000.log` 里含 `Uvicorn running on http://0.0.0.0:8000`，是旧裸进程曾绑宿主 8000 的实证（今天的宿主 8000 属 dev 栈）。
- **`deploy.sh status` 现在正面回答归属**：用 `docker inspect -f '{{.State.Pid}}' english-api-prod` 打印生产容器的宿主 PID，并注明「这是容器进程，勿 kill/pkill/fuser，权威判据 `docker top english-api-prod`」；保留的唯一 WARN 是真正要紧的那一种——**API_PORT 有应答而容器没在跑**（应答方是别的东西）。旧实现只 pgrep `--port 5173` 的裸进程，对容器的 `--port 8000` argv 完全盲，两头都不准。动因见下条与 operations.md §6.1。
- **进程归属判别入档（operations.md 新增 §6.1，含三种 uvicorn 指纹表）**：生产容器的 uvicorn 在宿主 `ps` 里是 root 所有的 `/usr/local/bin/python3.11 /usr/local/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000`、cwd `/app`、**没有任何宿主监听**（宿主端口的监听在 docker-proxy 上）——形状与"滞留的裸进程"无法肉眼区分。实测校准：非 root 对它 `kill -0` 得 **EPERM**，`pkill -f uvicorn` 杀不掉生产（但那是**静默无效**，不是安全），真实杀向量只有**免密 sudo**（本盒有）与 **docker 组**；权威归属判据 = `docker top <容器>` 或 `.State.Pid` 配 `/proc/<pid>/cgroup`（`docker-<id>.scope`）与父进程 `containerd-shim-runc-v2` 双证。**史案更正**：项目记忆里那个「root 僵尸 uvicorn app:app，无监听，杀不动」的 **PID 2117 不是本项目的**——它的宿主 PID 与 `docker inspect -f '{{.State.Pid}}' bill-recognition-bill-recognition-1` 完全一致、cgroup 与该容器的 shim（PPID 2024）吻合、State 是 `S`（10 线程）**不是 Z**；它是另一项目（bill-recognition）健康的容器 init 进程，`app:app` 与 `--port 8000` 是那个项目自己的模块路径与容器内端口，杀它会打掉别的项目。
- **dev 栈绑定收紧（`backend/docker-compose.yml`，纯定义改动，下次显式起 dev 栈才生效）**：两个发布端口改 `127.0.0.1:8000:8000` + `127.0.0.1:5432:5432`（`docker compose config` 已核两条均渲染 `host_ip: 127.0.0.1`；**生产栈 `docker-compose.prod.yml` 未动**）。影响：Android **模拟器不受影响**（debug 包内置 `http://10.0.2.2:8000/api/v1/`，`android/app/build.gradle.kts:39`，`10.0.2.2` NAT 到宿主 loopback，照常可达）；**真机局域网调试 dev 栈失效**——改 SSH 隧道 / `adb reverse` 或用模拟器（开发机上裸跑 `uv run uvicorn --host 0.0.0.0` 仍是局域网直连的唯一路径，该跑法本条保留但边界钉死为「仅开发机，生产机禁止」）。收益：彻底消除「在生产机上误起 dev 栈 = 抢占 `0.0.0.0:8000` + 多出一个与生产容器 argv 只差 `--reload` 的进程」这第三重歧义，并关掉 5432 的局域网暴露。
- **修正危险指引（operations.md 原 :203）**：旧条目「`pkill -f` 一律 `zcode[-]cli`/`uvicorn.*` 方括号自匹配免疫写法」里的 `uvicorn.*` 模式，sudo 下命中的正是生产容器。已改写为：**本项目不再存在任何按模式杀 uvicorn 的合法场景**，要停 API 只有 `deploy.sh stop` 或 `docker stop english-api-prod`；方括号自匹配规则保留但限定于非 uvicorn 模式（如 `zcode[-]cli`），`nohup … </dev/null & disown` 对宿主长跑任务的纪律照旧。
- **文档对账**：`docs/operations.md` §1 三行表格（进程方式/生产库/密钥）换成上述真实口径并记明 loopback 绑定后果；§2 cheatsheet 与新 usage 对齐、注明 `status` 打印容器宿主 PID；§6 的 start-legacy 提及与 pkill 指引改写；**§6.1 新增加为 §6 的子节，未重编号任何既有章节**（`backend/app/config.py`、`backend/README.md`、CHANGELOG 引用的 "operations.md §6" 锚点保持原指向）。`backend/README.md`：legacy 逃生口句删除、cutover 脚本条目改史实、日志条目改写、真机连机地址按 loopback 绑定改写、裸机 `uv run uvicorn` 指引**保留**但加"仅开发机"边界注（其 `--host 0.0.0.0` 必须的理由属裸进程，容器侧的理由属 DNAT，两条不许互换——见 §6.1）。`backend/.env.example` :74 的 `cutover_to_compose.sh` 改过去时；**:91「上方 `DATABASE_URL` 仅裸进程开发时用」保留**——退役的是服务器上那条指向空库的回滚路径，不是本机裸跑开发。README :101-102 的 `:8000` 桥退役史实保留并补"曾绑宿主 8000 的是裸进程、今天宿主 8000 只属 dev 栈"一句以防再次对号错位。
- **验证边界（诚实）**：本条为文档改动，未跑测试套件（无产品代码改动；运行时收敛由另一会话另行推进）；自身只做了 `bash -n backend/scripts/deploy.sh` 与全文 grep 对账。**未部署**：生产容器 `english-api-prod` 未动、未重启，仍 healthy 服务 v2.2.0。

## v2.2.0 — 2026-09-11 · 五个真机症状，外加把「发版」从人的记忆里取出来

versionCode 9 / versionName 2.2.0。**与旧版不兼容**（`finish-mission` 契约变更），本版按强制升级发布，见下「发版与升级」。

> **本版第一件该说的事**：commit `2fd067d`（长按录音 + 实时麦克风音量表，改了 `android/app/src/main/` 下 **20 个文件**，其中 17 个是实质改动）自 2026-09-09 起就躺在 `main` 上、双 CI 全绿，但它没动 `versionCode`——于是 OTA 通道上那份 APK 仍是 v2.1.0 的树（`25d05a3`，`2fd067d` 的**祖先**）。用户报告的 5 个症状里有两个（「还是点按、不是长按」「录音条固定不动」）源码早就动过了，学员手机上一次都没拿到。**这两项修复随本版第一次到达设备。**
> v2.1.0 之后 `CHANGELOG.md` 确有三个新章节，但它们都显式标注「无客户端版本变更」——所以「v2.1.0 起没有任何客户端改动上过手机」这句话是准确的。真正的缺陷不是"忘了 bump"，而是系统里没有任何东西在问「HEAD 可发布吗」；本版把这个问题交给机器（见工程摘要第一条）。

### 用户可感知（这一版打开 App 能看到什么不一样）

- **长按就是长按**：打基础、实战对话、跟读练课、角色对话、弱词本、测评朗读题——短句面一律**按住说话 · 松开发送**，按住即录（键变红 + Stop 图标），松手即停并提交；按住期间不松手不会出现"既已开始又已结束"的错乱。
- **点按的面不再谎称长按**：影子跟读（整篇连读，没人能按住不松手几十秒、且它没有 30 秒上限）与自由对话（一轮回答可以很长，30 秒到点自动发送）**保留点按开关**，但文案改口成「点一下开始 / 点一下结束并发送」，并且旁边给出**已录 `mm:ss` 计时**——自由对话在离上限 5 秒时追加「即将自动发送」。全 App 不再有"文案承诺长按、控件其实是点按"的屏幕。
- **录音条真的会滚了**：说话时波形从右往左推，每根条按自己那一帧的音量取高（不再是整块等高、也不再是阈值电平表），约 1.6 秒的历史在屏上滚过；**松手后这一条的形状会留在屏上**直到评分回来，不再是"一松手界面就空了"。自由对话与 CEFR 测评页此前**根本没有**录音条，现在也有了。
- **评分环节不再骗人**：松手进入评分时，屏幕底部显示「评分中…」，而不是"跳过额度已用完"（此前同一个布尔把"额度用完 / 没有待做步 / 请求在途"三件事压成一句话，于是评分那 8–30 秒里底部一直在喊额度用完了，而同屏右上角还印着"跳过额度 2/2"）。额度真的用完才说用完（并报出每场几次），全部步骤做完说做完，没有清单可跳时这一行整个不出现；快照加载失败给的是**可重试**的错误页，而不是永远亮着的"正在恢复会话…"。
- **每个环节练完立刻有反馈**：跟读/复述/翻译/造句每一题答完就直接看到反馈卡——总分 + **五个维度子分**（发音/流利/完整/语法/词汇；服务端说"这一维没有证据"的那些**不画**，不会被算成 0 分）+ **逐词芯片带音标** + 引擎实际听到的转写原文 + 中文建议 + 要点与错误。打到 **85 分以上**停留 5 秒后自动进下一题（小字低透明度倒计时），**滚一下或点一下就取消**，改成你自己掌握节奏；85 分以下必须手动点「继续」，因为那正是最该把中文建议读完的分数带。退出重进这节课，已答步骤的反馈**还在**（服务端一直在下发每步的最近评分，此前被客户端丢掉了）；进度点上也直接印分数。
- **每日练习收工不再超时**：点「收工」后**立刻**进复盘页——总分圆环、四维条、任务清单、逐句对照、生词，这些数字在收工那一刻就已经算完落库；只有那两句 AI 评语的位置写着「AI 正在写总评…」，几十秒后补齐，不用干等一个转圈的进度条，也不会再看到裸英文红字 `timeout`。**聊到轮次上限自动收工**（每日练习最常见的结束方式）走完全一样的路径。
- **复盘报告回得去了**：练完退出后重进课程详情，会看到明确的「**查看上次复盘**」（另一颗键、另一句话），直达复盘页；首页也有「**最近复盘**」。修好之前这里只有一颗「开始学习」，而它查不到已完成的会话，于是点下去是**新开一局并悄悄丢掉刚写好的那份报告**。现在那颗主按钮在这种场合自己写「再练一次（新开一局）」。
- **失败与降级都用人话说**：后端错误码走一张共享中文表（含此前**完全没有映射**的 `SKIP_LIMIT_REACHED`），表里没有就采纳后端已经写了中文的消息，**绝不把英文原文递到学员眼前**；读超时的文案也老实说明"服务器可能仍在处理，稍后从最近复盘或历史里看结果"，而不是只喊一句失败让人反复重发。
- **总分不许是"—"**：一场练习没有任何可信评分证据时（外部评测与 LLM 判分都没参与），复盘页给一句解释——「本场没有可信评分证据 (外部评测 / LLM 判分未参与), 总分与四维留空 —— 不是练得差」，不再用一个破折号让人以为自己考了零分。
- **杀进程不再丢成绩页**：课本练课的成绩聚合页以前只存在内存里，进程被回收就全没了；现在落一份 JSON 在应用私有目录，重开还在。

### 工程摘要

- **R1 交付闭环：把版本号递增变成机器门（本版真正想根治的东西）**。`.github/workflows/android-ci.yml` 新增 `release-gate` job：一个 push/PR 的**整个事件范围**（`github.event.before..after`，PR 用 base..head，而不是只看 HEAD commit）改了 `android/app/src/main/**`，就必须同时 (a) 让 `android/app/build.gradle.kts` 的 `versionCode` 严格递增、(b) 让 `CHANGELOG.md` 增加内容，否则**红**——不是 warning（warning 就是那条已经失败过一次的人记 SOP：`docs/operations.md` 第 3 节写着"versionCode 永远严格递增"）。`build-debug-apk` 也 `needs` 它。一条受控例外：尚未发布的"版本列车"（HEAD 的 versionCode 高于最近可达 tag、且 CHANGELOG 已有该版本章节）允许不重复 bump，否则 P0 先 bump、P1–P6 继续叠在同一版上的发版方式会被逼着给同一轮发布刷多个版本号。逃生口是 commit message 里的 `[release-gate-skip: <理由>]`（空理由不生效，命中行进日志与 step summary）。
- **文档对账（同一病灶的另一处表现）**：`android/README.md` 一直写着"168 个 JVM 单测"，本次开工前实清点是 176，现在是 **327**；`README.md` 把课文位置进度条列为"录音可视化"（录音期间它按定义不可能动——这正是"录音条固定显示"观感的一半来源），已改口并给进度条加了语义标签。
- **问题 2 为什么"结构上不可能滚动"**：发版构建里电平是写死的常量（`level = if (isRecording) 0.7f else 0f`），而振幅高度画在透明盒子上、可见盒子恒满高；即便在 HEAD 上，旧组件也是无状态阈值电平表（28 个固定槽位、所有点亮条共用一个高度），无历史缓冲、无动画。现在是真滚动波形：`ui/components/RecordingWaveform.kt`（Canvas + **一个** `Animatable` 驱动子条滑移，不做 N 个值的动画）← `AudioRecorder.waveformFlow` ← 纯环形缓冲 `audio/WaveformHistory.kt`（40 条 ≈ 1.6 s @ 录音机 ~25 Hz 帧率）。喂的是**平滑前**的逐帧峰值：`AudioLevelMapping.smooth` 的 DECAY=0.25/帧需要约 440 ms 才能从 1.0 落到 0.05，用它画波形会把 3–5 音节/秒糊成一片（该映射及其 9 个单测**一律未动**）。`finalizeTake()` 刻意**保留**历史而不是清空，于是评分期间形状仍在。旧组件 `RecordingLevelIndicator.kt` 被**删除**，让编译器强制 5 个调用点在同一提交内迁移。
- **问题 4 的根因不是"没做卡片"，是渲染门键在自我作废的身份上**：卡片门在 `answeredStepId == spec.id`，而 `Graded` 事件**在同一次归约里**重算 `currentIndex` → 产生评分的事件同时销毁了卡片要读的键，过关时卡片永不组合；最后一步过关时 `|| currentStep == null` 那半句又是死代码（提前 return 到不了）。现在门只读独立槽位 `pendingGrade`，并区分 `displayedStepId`（屏上是哪题）与 `answerableStepId`（服务端还允许答哪题）——反馈停留期间这两个问题不再是同一个答案。新组件 `ui/scenes/DrillFeedbackCard.kt`；`step.last_grade` 开始被映射（崩溃恢复后逐题反馈不丢）；实战气泡补了逐轮紧凑发音条。
- **问题 5 的根因不是"LLM 太慢"，是同步 HTTP 里挂了一次没有预算的 LLM 调用**：生产日志（session `719833d1-6e30-4499-896f-6ed18d1501a8`，2026-09-10）显示 `finish-mission` 烧了 ~68 s 才降级，而 `200 OK` 那行从未打印——手机的 30 s `readTimeout` 早就把 socket 关了；报告其实已落库，学员随后猛点四次「收工」收四次 409。现在 `ReviewReport` 只有 `highlights` / `improvements` / `source` / `llm_source` 四个字段来自 LLM，其余全是确定性聚合：请求内算完并 commit 数值骨架、置 `doc["review_status"]="generating"`、**释放行锁**、返回 **202**；后台任务 `run_review_copy_job` 只补文案。客户端立刻跳转并按 `ReviewPollingPolicy`（2 s 起、6 s 封顶、5 min 放弃）轮**已有的** `GET /sessions/{id}`。
- **时延契约（R2，防复发的另一半）**：不变量是「同步 HTTP handler 里的每一次 LLM 调用都必须有显式硬预算，且 `budget ≤ 30s − 同请求内其它 await − 5s 余量`」。权威表在 `backend/app/services/drill_grader.py` 的硬预算块注释里，并由 `backend/tests/test_latency_budget.py` 钉死（含"新增 `_judge` 调用点不写预算就直接红"的 AST 扫描）；文档口径见 `docs/operations.md`「时延预算表」。两个静默放大机制被关掉：`AsyncOpenAI(max_retries=2)` 会把每次"20 s 超时"变成 ~62 s（`with_options(timeout=...)` **保留**构造期的 `max_retries`），现改为 `max_retries=0`；`_judge` 坏 JSON 的第二次尝试现在落在同一堵 `asyncio.wait_for` 墙内。`_judge` 内部把 `TimeoutError` 翻成 `LlmUnavailableError` 是承重的——四个调用点只 `except LlmUnavailableError`，逃逸就是 500。**还有一行明知超预算并在测试里钉了上限**：音频作答的 `/step` 若讯飞 IAT 挂死是 33 s 天花板（该调用点只有服务层 8 s + `open_timeout` 5 s，没有调用点预算），闭合办法写在那段注释里。
- **额外发现的 4 个同区域缺陷（复核时顺手，全部本次修掉）**：**E2**「收工」可重复提交——`finishAndReview` 只守卫 `finished` 不守卫在途位，每次重 tap 再发一个 ~60 s 请求（就是那 4 连 409 的直接成因）；现在守卫在 `launch` **之前同步**翻在途位（在协程内翻是同一帧竞态，两次点按都过得去），收工弹窗确认键在途禁用，失败给显式重试出口。**E3** 打基础页把"加载 / 失败 / 已完成"三态混成一个 `steps.isEmpty()`，与症状 3 同形状，单拆 `canSkip` 修不掉。**E4** 测评页从来就没有录音条（新增，不是修复）。**E5** `ScoreSessionHolder` 无持久化——改成 `filesDir` 里一份 JSON（编解码抽成纯 Kotlin `ScoreSessionCodec`）；**确认过无法从后端重建**：`history` 表每行只有逐句 total/pronunciation/fluency/completeness，没有逐词分、没有建议、没有角色名、也没有 `session_id`。刻意**不用 Room**：`5556851` 是故意删掉 `HistoryCacheDao` 的，而 `history_cache` 至今仍作为**冻结实体**留在 `AppDatabase` 里，只为钉住 Room 2.6.1 的 v3 身份哈希（不 bump 版本就删 `@Entity` 会让存量装在 `checkIdentity` 崩）——那个冻结实体不许动。
- **一条初判缺陷经复核不成立，记录以免被人"顺手修好"**：所谓 `PlayerShadowView` 里 `state.micLevel / 2f` 把电平砍半——全仓 grep 找不到任何电平缩放，命中的 `/ 2f` 全在雷达图与统计卡的几何计算里。**没有这个 bug。**
- **可测试性沿用既有约定**：仍然**没有** `androidTest` 源集，仍不引 Robolectric/Compose 测试栈；判定逻辑一律抽成纯 Kotlin 再 JVM 单测。本次新增的接缝：`audio/WaveformHistory`、`audio/RecordingTakeClock`、`data/remote/BackendErrorText`、`ui/components/WaveformGeometry`、`ui/scenes/ReviewPollingPolicy`、`ui/scenes/FeedbackAdvancePolicy`、`ui/scenes/ReviewStateMachine`、`ui/scenes/MissionFinishGuard`、`ui/scenes/ReviewEntryPolicy`、`ui/scenes/SubScoreReadout`、`ui/score/ScoreSessionCodec`（每个都有对应 JVM 测试）。
- **自动前进阈值取 85 不是 60**：60 是通过线（`MIN_SCORE_TO_ADVANCE`，语义只是"不拦"），85 是本 App 已有的优秀线（`ScoreColorMapper.GREEN_THRESHOLD`、弱词毕业线同值）。60–84 恰是最需要读中文建议的分数带。取消语义：滚动 + 点按任意处即取消（「继续」「再试一次」两颗动作键除外，它们本来就前进）；倒计时自然到期不算"取消"。
- **API 契约变更（breaking，刻意为之）**：`POST /sessions/{id}/finish-mission` 由 200 改 **202**，响应体变成 `{session_id, revision, stage, status, review_status}`，**`report` 字段直接移除**（不是置 nullable）——本次发布按强更走，不同旧客户端做兼容。`SessionView`（`GET /sessions/{id}`）与 mission 轮响应新增 `review_status: str | None`（`generating` / `ready` / `failed`；从未收工为 null）。它**故意**不写成 Literal：值住在 JSON 列里，一条脏的旧数据应当降级成"不可知"而不是让 GET 500。`ReviewReport` 新增 `evidence_note_cn: str = ""`。`doc` JSON 列新增 `review_status` / `review_facts` 两个键——**零 alembic 迁移、零新表、零新端点**。语义坑值得写清：判断"AI 文案到了没有"要读 `review_status`，**不要**读 `report.source`——作业正常跑完而 LLM 挂着时的终态就是 `ready` + `source="heuristic"`，那已是诚实的最终答案。
- **测试基线**：Android JVM 单测 **327 passed / 0 failed**（本轮开工时 176；文档写的 168 在开工前就已过期）；后端 **573 passed / 0 failed**（开工时 528），`ruff check` / `ruff format --check`（110 个文件）/ `mypy app`（61 个文件）全干净，整轮覆盖率 89.89%，稳在 CI `--cov-fail-under=85` 门内。`assembleDebug` 产物 22.1 MB，ktlint 干净，detekt 维持既有的 ~99 findings 软门画像。
- **发版与升级**：本版按**强制升级**发布，这需要**另行**在 `backend/.env` 设 `APP_MIN_SUPPORTED_VERSION=2.2.0` 并 `deploy.sh restart`——`publish_apk.sh` 不写它，而 `/app/version` 的 `min_supported_version` 默认是个 `0.0.0` 哨兵，只有显式配置才产生 `force=true`。回滚 APK 时必须同步把它降回 `0.0.0`，否则会把用户钉在一个已下架的版本要求上。
- **本版没有做、也没有声称做过的事**：**真机验收尚未执行**（`docs/operations.md` 记的是历次发布的真机结果，本版暂无新条目）——上面所有客户端行为都以"源码 + JVM 单测 + 后端集成测试"为据，屏幕上的观感待按验收脚本逐条走一遍。也要诚实说明：现在这台机器现役的是免费额度的模型，一次 500 token 的总评调用**常常仍会**落到确定性文案（`source="heuristic"` + 降级横幅），本次换来的是"在预算内落地"而不是"晚 68 秒再落地"。

## 测试基线归零 — 2026-09-08（无客户端版本变更，真机无需重新下载）

### 工程摘要
- 既有 14 个「基线红」（`test_app_version_resolver`×9 / `test_llm_provider`×2 / `test_llm_endpoints`×2 / `test_dialogue_polish`×1）确诊为**部署配置泄漏**，非代码缺陷：生产机 `backend/.env` 经 `Settings(env_file=".env")` 把 env-first OTA 与 LLM 白名单/目录等调优字段灌进测试共享的 settings 单例（同码在无 .env 的 CI 全绿、stash 隔离前后同红为证）。
- 修复 = `tests/conftest.py` 清盒 fixture 升级为 `_hermetic_settings`：凭据之外，再把 12 个调优字段逐用例强制回代码默认值（清单只增不减，见文件内注释约定）。零产品代码改动。
- 基线：**528 passed / 0 failed**——本机带 .env、shell 故意投毒（`APP_LATEST_VERSION=9.9.9` + LLM 白名单全量注入）均全绿；operations.md「基线 526 测试」口径同步更新。

## 讯飞发音评测链路上线 — 2026-09-08（无客户端版本变更，真机无需重新下载）

### 用户可感知
- **发音评测真分上线**：实战/自由对话语音轮不再「超时」或发音被跳过——ISE 语音评测与 IAT 听写全链路真火冒烟通过（日志硬证 `xunfei ise ok` / `xunfei iat ok`）。单词重练（弱词，read_word）此前因协议节点头缺失被引擎 48195 静默拒掉，本次一并修复。

### 工程摘要（真火证据 `/tmp/ise-smoke-*`；冒烟脚本 `backend/scripts/smoke_xunfei_ise.py`）
- **根因（全部实测定位）**：① ISE/IAT 按 40ms/1280B 实时节奏发音频 → 整链 ≈ 语音时长×2 + LLM（最坏 2×20s 重试）> 手机 30s readTimeout（=「超时」）；② `read_word` 裸文本报 48195 SRecWrite，需 `ent=en_vip/tte=utf-8/'\uFEFF'+[content]|[word] 节点头`（流式版新口径）；③ 参考文本含 `( ) [ ] {` 引擎不出终帧挂到超时；④ 失败静默回退 stub → 发音证据丢弃（=「跳过」）。
- 修复：3200B/10ms 快速节奏（18s 音频 19.1s→2.4s）；`settings.xunfei_{ise,iat}_timeout_s`（8s）服务层硬顶 + `recv_task` finally 收口；单帧音频 `aus=8`（旧代码永不结束的真 bug）；`sanitize_ref_text` 剔括号；回退日志带上讯飞 code/message/category/字节数。
- 端点预算：mission 轮 ISE(证据)∥LLM(判分) 并行 gather + `judge_turn(hard_timeout_s=15)`（超时走既有 heuristic 降级）；dialogue 轮 anchored ISE 与 chat 并行、chat 25→12s；mission 每轮 `mission turn perf iat_ms=/pair_ms=/anchored=` 一行业绩日志。最坏 8+15 < 30s。
- 分制澄清：实测 word 分 1-5（×20 映射**正确**，流式版仍是 5 分制，`ise_xml.py` 不动）。
- 测试 +3（节点包装/括号剔除/单帧收口）；全量 514 passed；仅剩 14 个既有无关失败（app_version 9 / llm 4 / dialogue_polish 模型环境 1，改动前后一致红，另案处理）。

## 运维与凭据变更 — 2026-09-07（无客户端版本变更，真机无需重新下载）

### 用户可感知
- **TTS 真声上线**：示范朗读走 MiMo-V2.5-TTS 真合成（此前为 stub 占位/静音链路）；LLM 现役模型为 `qwen3.8-flash`（服务端默认）+ `deepseek-v4-flash-0731`，App 设置页模型下拉框已恢复可选（经 `/llm/models` 动态下发，重装无需）。
- 讯飞 ISE/IAT key 已配置；真机逐词评分冒烟待验收（未过门前仍走诚实占位分，不入画像）。

### 工程摘要
- 运维脚本 `~/english-backend-deploy.sh` → **`backend/scripts/deploy.sh`**（docs 全量改口）；日志迁 `backend/logs/`；修相对 `$0` 内部 `cd` 后 restart 必炸的 bug。
- **环境消毒**：deploy.sh 启动前剥离与 `.env` 同名的进程环境变量——pydantic-settings 优先级为 进程 env > `.env`，`~/.bashrc` 的陈旧 `MIMO_API_KEY` export 曾静默遮蔽用户换好的 key 1h+。
- **安全轮换**：postgres `english` 角色口令已换并全链路验证；tracked 文件默认凭证清除（config 默认值 / compose / `.env.example` / 归档计划文档 → `CHANGE_ME` 占位）；生产 DSN 移入 gitignored `backend/.deploy.env`。git 历史中旧口令保持不动（已失效）。
- MiMo key 线路教训入档：`tp-`/`sk-` 两线路域名不互换；401 排查用假 key 对照（docs/operations.md §5/§6）。

## v2.1.0 — 2026-09-06 · 生产 :5173 通道 + 自托管 OTA

### 用户视角
- 直连新部署的生产后端（端口 5173）：v2.1.0 起安装即用，不再需要在设置里手工改服务器地址。
- App 内更新的下载安装改走服务器自托管直链（GitHub 资源站在国内实测仅 ~10-40KB/s，21MB 更新包等不起），OTA 速度到服务器公网出口水平。

### 工程摘要（生产链 commit `25d05a3` + 运维链 `0444e47`，均双 CI 绿）
- `BACKEND_BASE_URL`（release）→ `http://118.89.58.84:5173/api/v1/`；debug 仍指模拟器回环 `10.0.2.2:8000`。
- 版本号 → versionCode 8 / versionName 2.1.0；`:8000` 桥接退役（云防火墙仅映射 5173，旧包过渡 = 一次性 GitHub 直链装 v2.1.0，见 README「发布通道」）。
- `release.yml` 保持 `GITHUB_REF_NAME` 纯 tag 派生 asset 名（防提交标题污染资产命名——本次发版实锤的竞态教训见 docs/operations.md「发版 SOP」）。
- `/static/apk` 挂载 + `backend/scripts/publish_apk.sh <tag>`：拉 GitHub asset → 自托管 → 写 `.env` 的 `APP_LATEST_VERSION`/`APP_APK_URL`（resolver 优先级 1）→ 重启 → source=env 自检。
- 运维护栏脚本 `~/english-backend-deploy.sh {start|stop|restart|status|migrate}`（生产库 `english_prod_5173`，与 dev 库隔离）。

## v2.0.0 — 2026-09-06 · 大版本：对标可栗口语的情景实战闭环

### 用户视角（这次更新你能玩到什么）

- **情景实战课**：从「咖啡店点单」到「英文项目汇报」，先过打基础四题型
  （跟读 / 复述 / 翻译 / 造句），再进入任务制实战对话——聊天气泡、任务清单逐项
  打勾、随时「要提示」，通关后生成复盘报告：总分 + 语法/词汇/流利/发音四维 +
  本轮能力增量。
- **AI 生成专属课**：输入一句你的真实场景需求，后端两级生成（大纲→剧本），
  几分钟后画廊里出现一门只属于你的课（仅本人可见，可删除）。
- **CEFR 能力测评**：约 5 分钟、7 题（跟读题要录真音），得到 A1–C2 定级与
  四维雷达；定级会锁进能力画像，画像只允许 ±1 档漂移，逐步练习再验证。
- **能力画像与轨迹**：「我的」页四维雷达 + 近 7/30/90 天曲线。没配 AI 凭据的
  机器会自动降级为占位评分——占位分**不会**被算进画像，图表诚实留空。
- **句子润色 + 表达库**：任何一句英语都能一键「原句 vs 更地道说法」对照；
  实战对话里的润色金句可收进表达库，随时翻阅复习。
- **练课四模式仍在且更顺**：跟读 / 角色对话 / 影子跟读 / 自由对话，多本书
  （新概念一/二册、商务英语）全部按书隔离；自由对话没有参考回答也能直接开口。
- **弱词专项训练**照旧：低于 70 分的词自动入本，示范→跟读单词→≥85 分毕业。
- **历史页更认得路**：情景课的收工记录显示中文课名（如「点一杯拿铁 · 实战对话」），
  不再是一串内部行号；复习建议卡同样给出「书 · 第 N 课」人读标题。
- **升级说明**：v2.0.0 通过应用内 OTA 检查提示更新（GitHub Releases 下载），
  提示可「稍后再说」，不强制；1.4.x 老用户升级后练习历史与弱词本完好保留。

### Engineering notes (EN)

- Backend: scene-course content layer (8 curated JSON courses, `scene_store` with
  60s file cache), practice-session state machine with crash-resume, 4 drill
  graders (deterministic + LLM-judged), mission engine with single-call LLM
  review report, two-stage course generation jobs (`/scenes/generate` + polling),
  CEFR assessment bank & grading, EWMA ability-profile pipeline with `stub`
  evidence gating, `/polish`, `/expressions` CRUD (normalized dedupe),
  `/courses/progress`, `GET /history` add-only `kind`/`label`, `/stats` readable
  weakest-lesson labels, deterministic `duration_s` estimation.
- Protocol: free-dialogue user turns are structural (trailing empty user turn +
  server-side IAT backfill); legacy Chinese placeholder kept server-side for
  old clients only, never produced by the v2.0 client.
- Releases: `/app/version` defaults `min_supported_version` to a `0.0.0`
  sentinel — forced-update semantics only when `APP_MIN_SUPPORTED_VERSION` is
  explicitly configured; Android `decideUpdate` respects "skip this version".
- Migrations: full alembic chain round-trips on both SQLite (batch mode) and
  PostgreSQL 16; in-process migration runs no longer silence app loggers.
- Android: Jetpack Compose 4-tab IA (Home / Courses / Vocabulary / Me), scene
  gallery + briefing + mission + review + generate screens, assessment flow,
  Canvas radar + trajectory chart, expression library, OTA update UI;
  versionCode 6 / versionName 2.0.0.
- Cleanup: removed dead `LineCard`, Room history-cache entity/DAO, backend
  `tts_cache` service surface + Redis config/dependency; stub TTS now emits a
  real (silent) WAV so clients never decode garbage bytes.

## v1.4.x 及更早

历史版本无独立 changelog：跟读/角色/影子/自由对话、多书语料、讯飞 ISE 评分、
MiMo TTS、统计与弱词训练在 1.x 迭代中陆续上线，详见 git 历史。
