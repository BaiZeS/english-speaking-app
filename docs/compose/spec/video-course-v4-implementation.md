# 视频课 v4 实现约定（并行开发接口契约）

> 状态：实现期技术约定，2026-12-22。与 `video-course-v4-requirements.md` 配套；需求稿是产品口径，本文是前后端/管理页/内容之间必须对齐的接口与文件边界。

## 1. 总体边界

- 学习端：Android App（`android/`），主界面直接是视频课列表，旧情景对话入口全部从 App 撤出（旧代码可暂留但不可达；后端旧路由保留，避免 3.0.0 老包直接 404）。
- 管理端：FastAPI 同端口（5173）提供 `/admin` Web 页 + `/api/v1/admin/*` 接口；不做独立新服务、不开新端口。
- 后端：新增视频课相关表/接口/静态视频挂载；旧路由和旧表不动。
- 评分：复用讯飞 ISE（`XunfeiASRProvider` + `score_read_along`）；**未配置或调用失败时返回 503，绝不回 stub/假分**。
- 首个可用内容：新概念 1 Lesson 1、Lesson 3；脚本见 `backend/data/video_courses/nce1_lesson1.json`、`nce1_lesson3.json`（内容侧产出，前后端不得改这两个文件）。
- 管理端访问保护：`ADMIN_PASSWORD` 环境变量 + HttpOnly cookie；未配置时管理登录返回 503。

## 2. 数据模型（新增表，只增不改旧表）

### 2.1 `video_lessons`

| 列 | 说明 |
|---|---|
| `id` | UUID 字符串，主键 |
| `book` | 如 `nce1` |
| `lesson_no` | 整数课号 |
| `title_en` / `title_zh` | 标题 |
| `doc` | JSON：`{"roles": [...], "turns": [...], "mask": {"top": 0.78, "bottom": 1.0}}` |
| `video_path` | 相对静态路径，如 `/static/video/{id}/source.mp4`；未上传时为空串 |
| `status` | `draft` 或 `published` |
| `created_at` / `updated_at` | UTC 时间 |

`roles`：`[{"key":"mr","name_en":"MR","name_zh":"先生"}, ...]`。
`turns`：`[{"key":"t1","role_key":"mr","text_en":"Excuse me!","text_zh":"对不起。","start_ms":3500,"end_ms":4600}, ...]`，数组顺序即轮次顺序。
`mask`：相对视频高度比例，`0 <= top < bottom <= 1`；App 据此遮住 `top` 到 `bottom` 的下方区域。

### 2.2 `video_progress`

| 列 | 说明 |
|---|---|
| `id` | UUID 主键 |
| `user_id` | 关联 `users.id`（沿用 device_id 账号） |
| `lesson_id` | 关联 `video_lessons.id` |
| `turn_key` | 轮次 key |
| `mode` | `follow` / `dialogue` |
| `attempts` | 评分次数 |
| `best_score` | 最好总分（null 表示未评分过） |
| `last_score` | 最近总分 |
| `best_detail` | JSON（best 那次的分项与 word_details，可为空） |
| `hints_used` | 使用提示次数 |
| `updated_at` | UTC 时间 |
| 唯一约束 | `(user_id, lesson_id, turn_key, mode)` |

完成定义：`best_score IS NOT NULL` 即该轮该模式完成。

## 3. 学习端 API（`/api/v1/video/...`）

所有接口错误沿用统一 `{"error":{"code","message"}}`。

### 3.1 `GET /video/lessons?device_id=...`

返回所有 `published` 课程（按 `lesson_no` 升序），带该设备进度和全 App 累计：

```json
{
  "lessons": [
    {
      "id": "uuid",
      "book": "nce1",
      "lesson_no": 1,
      "title_en": "Excuse me!",
      "title_zh": "对不起！",
      "turn_count": 6,
      "roles": [{"key": "mr", "name_en": "MR", "name_zh": "先生"}],
      "progress": {
        "follow_completed": 2,
        "dialogue_completed": 0,
        "total_turns": 6,
        "follow_avg_best": 82.5,
        "dialogue_avg_best": null
      }
    }
  ],
  "totals": {"spoken_turns": 2, "completed_lessons": 0}
}
```

- `follow_avg_best`：该课已评分跟读轮次的最好成绩平均（四舍五入 1 位小数）；无已评分轮次时为 `null`。
- `spoken_turns`：该设备所有课程中有任一模式评过分的不同轮次数。
- `completed_lessons`：跟读和角色对话两种模式都全部轮次完成（有分数）的课程数。
- `device_id` 必须提供（缺失 400 `IDENTITY_REQUIRED`）；不存在时按空进度返回（读接口不建用户）。

### 3.2 `GET /video/lessons/{lesson_id}?device_id=...`

返回课程详情 + 每轮进度：

```json
{
  "id": "uuid",
  "book": "nce1",
  "lesson_no": 1,
  "title_en": "Excuse me!",
  "title_zh": "对不起！",
  "video_url": "http://host/static/video/uuid/source.mp4",
  "mask": {"top": 0.78, "bottom": 1.0},
  "roles": [{"key": "mr", "name_en": "MR", "name_zh": "先生"}],
  "turns": [
    {
      "key": "t1",
      "role_key": "mr",
      "text_en": "Excuse me!",
      "text_zh": "对不起。",
      "start_ms": 3500,
      "end_ms": 4600,
      "progress": {
        "follow": {"completed": true, "best_score": 82.0, "attempts": 1},
        "dialogue": {"completed": false, "best_score": null, "attempts": 0}
      }
    }
  ],
  "progress": {
    "follow_completed": 1,
    "dialogue_completed": 0,
    "total_turns": 6,
    "follow_avg_best": 82.0,
    "dialogue_avg_best": null
  }
}
```

- `video_url` 用绝对 URL（`request.base_url` 拼接 `/static/video/...`）。
- 不存在或未发布：404 `LESSON_NOT_FOUND`。
- `device_id` 缺失：400 `IDENTITY_REQUIRED`。

### 3.3 `POST /video/lessons/{lesson_id}/turns/{turn_key}/score`

请求：

```json
{
  "device_id": "device-uuid",
  "mode": "follow",
  "audio_b64": "<raw PCM L16 16k mono base64>",
  "hint_used": false
}
```

返回 200：

```json
{
  "source": "xunfei",
  "score": {
    "total": 82.0,
    "pronunciation": 84.0,
    "fluency": 78.0,
    "completeness": 85.0,
    "word_details": [{"word": "Excuse", "score": 80.0, "ipa": "ɪkˈskjuːz"}],
    "suggestion": "注意单词发音"
  },
  "progress": {"completed": true, "best_score": 82.0, "attempts": 1},
  "lesson_progress": {"follow_completed": 1, "dialogue_completed": 0, "total_turns": 6, "follow_avg_best": 82.0, "dialogue_avg_best": null}
}
```

- `mode` 只接受 `follow` / `dialogue`；`turn_key` 不存在 404 `TURN_NOT_FOUND`；未发布课程 404 `LESSON_NOT_FOUND`。
- 评分参考文本 = 该轮 `text_en`；调用 `XunfeiASRProvider.recognize(category="read_sentence")`，若结果 `source != "xunfei"`（未配凭据/失败/空音频）返回 503 `SCORING_UNAVAILABLE`，不写进度。
- 音频为空/过短（<0.25s）400 `BAD_AUDIO`。
- `hint_used=true` 时在本轮进度累加 `hints_used`（评分接口负责；若前端已调 hint 接口则不重复，见 3.4）。
- 成功时原子更新进度：`attempts += 1`、`last_score = total`；若 `total > best_score`（或首分）更新 `best_score` 与 `best_detail`。

### 3.4 `POST /video/lessons/{lesson_id}/turns/{turn_key}/hint`

请求 `{"device_id": "...", "mode": "follow"}`；成功返回 `{"hints_used": 2}`。用于用户打开提示时记录，不改变完成状态与分数。课程/轮次校验同上。

## 4. 管理端 API（`/api/v1/admin/...`）

鉴权：`POST /api/v1/admin/login` `{"password":"..."}` -> 200 `{"ok":true}` + `Set-Cookie: english_admin_session=<token>; HttpOnly; SameSite=Lax; Path=/; Max-Age=604800`；`POST /api/v1/admin/logout` 清 cookie；`GET /api/v1/admin/session` -> `{"authenticated": true/false}`。
所有其它 `/admin/*` 接口：未认证 401 `ADMIN_UNAUTHORIZED`；服务端也接受请求头 `X-Admin-Token: <ADMIN_PASSWORD>`（便于 curl/测试）。`ADMIN_PASSWORD` 未配置：登录 503 `ADMIN_DISABLED`，其余 401。

### 4.1 `GET /admin`（HTML）与 `/admin/static/*`
- `GET /admin` 和 `/admin/` 返回 `backend/app/admin/index.html`；静态资源挂载 `/admin/static` -> `backend/app/admin/static`。
- 管理页文件归 `admin-ui` 任务所有；后端负责路由/挂载及登录/接口。

### 4.2 管理接口

- `GET /admin/lessons` -> `{"lessons": [{"id","book","lesson_no","title_en","title_zh","status","turn_count","role_count","updated_at"}]}`（含草稿）。
- `POST /admin/lessons` body JSON：完整脚本 `{"book","lesson_no","title_en","title_zh","roles":[...],"turns":[...],"mask":{...}}`（turns 可带或不带 start/end）。创建 draft；若同 `book+lesson_no` 已存在返回 409 `LESSON_EXISTS`；返回完整课程详情（含 `video_url` 为空串）。
- `PUT /admin/lessons/{id}/video?filename=...` body 为原始视频二进制（`application/octet-stream`），保存到 `backend/static/video/{id}/source.mp4`（容器内 `static/video`），更新 `video_path`，返回完整课程详情。空 body 400。
- `PUT /admin/lessons/{id}` body JSON：可含 `title_en`, `title_zh`, `roles`, `turns`, `mask` 中任意项；整体覆盖；返回更新后完整课程详情。校验 role_key 必须在 roles 内、时间 `0 <= start_ms < end_ms`、轮次 key 唯一、mask 合法；不合法 422/400。
- `POST /admin/lessons/{id}/align`：对该课视频 + 当前 turns 自动对齐并回写 start/end；返回更新后完整课程详情。视频缺失 400 `VIDEO_REQUIRED`。无凭据/对齐失败时保留原时间并返回 `aligned: false`? 契约：始终 200，响应同详情但新增 `"align_warning": "..."` 可选。
- `POST /admin/lessons/{id}/publish` / `POST /admin/lessons/{id}/unpublish`：切换状态，返回详情。发布前必须已有 video_path 且每轮 `text_en` 非空、`end_ms > start_ms`、role 合法，否则 400 `LESSON_INVALID`。
- `DELETE /admin/lessons/{id}` -> `{"deleted": true}`（可选实现；管理页暂不需要）。
- 完整课程详情（管理端）：与 3.2 类似，但含 draft、`video_url` 可为空串、每轮无 `progress`，并返回 `align_warning` 可选。

## 5. 自动对齐（`app/services/video_alignment.py`）

- 输入：视频绝对路径 + turns（含文本）。输出：每轮的 `start_ms`/`end_ms`（升序、不重叠，落在视频时长内）。
- 主路径：ffmpeg 抽 16k 单声道 PCM -> 本地 **faster-whisper tiny.en**（`word_timestamps=True`，词级精确时间戳）转写整段 -> 过滤含 `lesson` 的标题卡播报 -> 按 `text_en` 与 Whisper 片段的文本相似度做动态规划分组（允许跳段并按时间空档扣分，优先选第一遍）-> 用能量 VAD（高阈值 0.35×高分位）把每轮起止贴合到实际语音，前后留 40/150ms 余量 -> 整体夹紧到视频时长并保证轮间 100ms 间隙。
- 回退路径：模型不可用（目录不存在 / 未安装依赖）时退回能量 VAD + 可选讯飞 IAT 相似度 DP；再无凭据时按语音段/轮次数顺序分配。重复两遍的视频会裁掉第二遍。
- 模型在镜像构建期固化到 `/app/.whisper-model`（约 75MB），运行时无需联网；`Dockerfile.prod` 必须带 `ffmpeg` 与 `libgomp1`，构建参数 `HF_ENDPOINT` 支持国内镜像（`.env` 填 `HF_ENDPOINT=https://hf-mirror.com`）。本地/测试通过 `WHISPER_MODEL_DIR` 指向模型目录，默认留空走回退。
- 自动对齐始终是**尽力建议**：短句边界仍可能有 ±0.1–0.6s 误差，管理页保存前必须逐轮试看核对；种子脚本里的两课时间为逐轮核对值，不依赖自动对齐。

## 6. 内容侧产出（`backend/data/video_courses/`）

- `nce1_lesson1.json`、`nce1_lesson3.json`：遵循上面脚本结构，**必须带准确的 start_ms/end_ms**（首次上传时直接沿用，不依赖自动对齐）。
- 角色 key 用小写英文（`mr`, `lady`, `attendant` 等），`name_en` 用课本标签（`MR`, `LADY`, `ATTENDANT`），`name_zh` 用中文（`先生`, `女士`, `服务员`）。
- 英文以视频**实际口播**为准（如 `Here's your umbrella and your coat.`），中文用课本译文并按口语自然整理；完整保留每一轮；视频里重复两遍只保留第一遍。
- `mask` 默认 `{"top": 0.78, "bottom": 1.0}`，若样片字幕区域更高则按实际调整（两课分别给值）。
- 内容侧另提供 `data/clean/` 下的清洗说明/核对表（可选，不入库也可）。

## 7. Android 端约定（`android/`）

- 启动页/主界面：视频课列表（`GET /video/lessons?device_id=`），卡片含标题/课号/进度；右上角保留设置入口（逃生门）；不再有情景对话入口。
- 课程页：展示标题、角色、轮次数、两个模式入口（始终可点，无锁、无门槛）、轮次列表（每轮显示完成状态与最好成绩，可点任意轮次直接进入对应模式）。
- 跟读页：按轮次；视频+原声播放，字幕遮罩；可重听；提示分两级（中文 -> 英文）；录音上送 `/score`（`mode=follow`）；显示分数、分项、逐词；可重录/下一轮/上一轮；可跳轮；完成后可看本课小结。
- 角色对话页：先选角色（本课 roles）；其他角色轮次播放原视频原声；用户角色轮次视频画面静音播放（或停帧/循环由实现定，但不能出声、不能提前播原句），等待录音；录音后评分；已评分后可“听原句”（播该轮原声）；继续下一轮；可换角色/跳轮；完成后本课小结。只给用户自己的轮次评分。
- 提示按钮两级（中文意思 -> 英文台词），显示在 App 自己的文字层，不揭开视频内嵌字幕；每次打开调用 `/hint` 记录；不扣分、不限次数。
- 字幕遮罩：视频画面内嵌字幕默认始终遮住（用 lesson.mask 的 top/bottom 比例，在视频容器上覆盖不透明层），不提供关闭开关；管理页也按同一比例预览。
- 进度：重进 App/课程后从后端拉取；首页显示每课完成轮次/总轮次；本课小结显示跟读/对话完成轮数、平均最好成绩、累计已开口轮数；无任何分数/完成度门槛。
- 录音：沿用现有 `AudioRecorder` + `AudioEncoder` + 脉冲条组件；Android 权限处理沿用 Accompanist。网络 base URL 取 `SettingsStore.getBaseUrl()`（Retrofit 已有）。
- 视频播放：Media3 ExoPlayer（新增 `media3-ui` 依赖或自绘 Surface）；按轮次 start/end 播放（ClippingConfiguration 或 seek+监听位置）；静音=`player.volume=0`；字幕遮罩在 Compose 层。
- 旧情景对话屏幕/路由全部从导航移除；旧文件可暂留编译（也可清理，但不要破坏现有单测）。设置/关于/OTA 更新保留。
- 版本：`versionCode=17`、`versionName="4.0.0"`；CHANGELOG 由 lead 写。新增 DTO 均带默认值 + `ignoreUnknownKeys`。

## 8. 文件归属（并行写入边界）

- `backend-dev`：`backend/app/**`（除 `backend/app/admin/**`）、`backend/tests/**`、`backend/pyproject.toml`、`backend/requirements-docker.txt`、`backend/Dockerfile.prod`、`backend/docker-compose.prod.yml`、`backend/.env.example`、`backend/app/db/migrations/versions/**`。
- `admin-ui`：仅 `backend/app/admin/**`。
- `android-dev`：`android/**`（含 `android/app/build.gradle.kts` versionCode/versionName、`CHANGELOG.md` 除外）。
- `content-dev`：`backend/data/video_courses/**`、`data/clean/**`（不改其他目录）。
- `lead`：设计文档、`CHANGELOG.md`、`README.md`、`docs/**`、构建、部署、验证、Git 提交推送。
