from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    desc,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017


def _uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    device_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    mode: Mapped[str] = mapped_column(String(16), default="k12")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        super().__init__(**kwargs)


# ============================================================ v4.0 视频课
#
# 只增不改旧表: video_lessons / video_progress 是视频课改版的全新落库面。
# doc 仍是 sqlalchemy.JSON (sqlite 测试与 PG16 生产共用同一份 DDL):
#   {"roles": [{"key","name_en","name_zh"}],
#    "turns": [{"key","role_key","text_en","text_zh","start_ms","end_ms"}],
#    "mask": {"top": 0.78, "bottom": 1.0}}


class VideoLesson(Base):
    """视频课课程: 结构化脚本 (doc) + 源视频路径 + 草稿/发布状态。"""

    __tablename__ = "video_lessons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    #: 如 nce1
    book: Mapped[str] = mapped_column(String(32), index=True)
    lesson_no: Mapped[int] = mapped_column(Integer, index=True)
    title_en: Mapped[str] = mapped_column(String(256), default="")
    title_zh: Mapped[str] = mapped_column(String(256), default="")
    #: {"roles": [...], "turns": [...], "mask": {"top": 0.78, "bottom": 1.0}}
    doc: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    #: 相对静态路径, 如 /static/video/{id}/source.mp4; 未上传时为空串。
    video_path: Mapped[str] = mapped_column(String(512), default="")
    #: draft | published
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        # 同一本书同一课号只允许一门视频课 (创建撞车 -> 409 LESSON_EXISTS)。
        Index("ix_video_lessons_book_lesson_no", "book", "lesson_no", unique=True),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        super().__init__(**kwargs)


class VideoProgress(Base):
    """视频课学习记录: 一人一课一轮一模式一行 (best_score 非空即完成)。

    hints_used 记录打开提示次数 (不影响成绩/完成); best_detail 存取得
    最好成绩那一次的分项与逐词明细。
    """

    __tablename__ = "video_progress"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    lesson_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_lessons.id"), index=True
    )
    #: 轮次 key (video_lessons.doc.turns[].key)
    turn_key: Mapped[str] = mapped_column(String(64), default="")
    #: follow | dialogue
    mode: Mapped[str] = mapped_column(String(16), default="follow")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    best_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    best_detail: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    hints_used: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        Index(
            "ix_video_progress_user_lesson_turn_mode",
            "user_id",
            "lesson_id",
            "turn_key",
            "mode",
            unique=True,
        ),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("updated_at", _utcnow())
        super().__init__(**kwargs)


class Lesson(Base):
    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book: Mapped[str] = mapped_column(String(16), index=True)
    lesson_no: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(256))
    role_count: Mapped[int] = mapped_column(Integer, default=0)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)


class History(Base):
    __tablename__ = "history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    # lesson_id 是书内课号, 跨书会重复, 聚合必须和 book 一起用.
    book: Mapped[str] = mapped_column(String(32), default="nce1", index=True)
    lesson_id: Mapped[int] = mapped_column(Integer, index=True)
    line_id: Mapped[str] = mapped_column(String(64))
    audio_path: Mapped[str] = mapped_column(String(512))
    score_total: Mapped[float] = mapped_column(Float)
    score_pronunciation: Mapped[float] = mapped_column(Float)
    score_fluency: Mapped[float] = mapped_column(Float)
    score_completeness: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        super().__init__(**kwargs)


class TtsCache(Base):
    __tablename__ = "tts_cache"

    cache_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    audio_path: Mapped[str] = mapped_column(String(512))
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ============================================================ v2.0 M1 (§5.2)
#
# 三张表都是 **add-only**: 老客户端 (1.4.0) 不读它们, 老端点也不写.
#
# ``doc`` / ``annotated_json`` 用 ``sqlalchemy.JSON`` (不是 PG 专属的 JSONB):
# 测试跑 sqlite, 生产跑 PG16, 同一份 DDL 两边都要能建 —— 计划 §5.2 明确要求.
# 代价是没有 JSONB 的表达式索引 / GIN, 但 v2.0 里没人按 JSON 内部字段查询.


class SceneCourseRow(Base):
    """LLM 生成的情景课 (per-user 存储).

    curated 课走 ``backend/data/scenes/*.json`` 文件; 生成课无上限且必须归属用户,
    不能落盘, 所以进表. 读路径由 ``app.services.scene_store`` 收口 (id 冲突 DB 优先).

    ``doc`` 存完整的 ``SceneCourse`` JSON, 因此这里的行**自带可玩内容**: 生成结果
    一旦校验通过, 后续玩课不再依赖 LLM 可重放.

    P4 EXTENSION POINT (T5 负责写入路径):
      * ``status``: ``ready`` (可直接玩) / ``generating`` (job 进行中占位) /
        ``failed`` (生成失败, ``doc`` 可为空对象 + ``failure_reason``) —— 画廊只放
        ``ready``; ``scene_key`` 用于同一个学习目标去重.
      * 写完后调 ``scene_store.invalidate_cache()`` 并在
        ``scene_store.merge_courses(curated, generated)`` 里传 ``generated``.
    """

    __tablename__ = "scene_courses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: 课程去重键 (生成链路里通常是 ``<goal_text 归一化哈希>`` 或客户端幂等键).
    scene_key: Mapped[str] = mapped_column(String(64), default="")
    #: :class:`app.models.course.SceneCourse` 的完整 dump.
    doc: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    #: ready | generating | failed (P4 落地取值, 这里只定契约).
    status: Mapped[str] = mapped_column(String(16), default="ready", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        # 同一个用户同一个目标只留一行 (P4 重新生成走 upsert); 覆盖按 user_id 扫课的单列用法.
        Index("ix_scene_courses_user_scene_key", "user_id", "scene_key", unique=True),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        super().__init__(**kwargs)


class DialogueSceneRow(Base):
    """学员**自己描述**的自由对话场景 (计划 §3 C1, 数据进 DB).

    与 :class:`SceneCourseRow` 同形同纪律, 但是**另一个东西**: 那张表的 ``doc`` 是一门
    几十秒的情景课 (词汇/打基础/剧本), 这张表是自由对话的一页场景骨架
    (:class:`app.models.scene_spec.CustomDialogueScene`)。自由对话没有会话表, 场景就是
    它唯一的持久化对象。

    * ``scene_key`` = brief 指纹 (归一化哈希, 见
      :func:`app.services.scene_spec_generator.scene_key_for`): 同一个人同一段描述
      upsert 成同一行, 所以对外 id ``custom_<row.id>`` 在"重生成"时保持稳定;
    * ``status`` 三态 ``generating`` / ``ready`` / ``failed`` —— 目录列表只放 ``ready``
      (同 ``scene_courses`` 的画廊纪律): 生成中的还没内容可聊, 失败的行**不冒充可用**;
    * ``doc`` 是 ``sqlalchemy.JSON`` (**不是** PG 专属的 JSONB, 见本文件顶部那段):
      sqlite 测试与 PG16 生产共用同一份 DDL。读要 deepcopy、写要整体换对象 (T3 钉的坑).

    归属 = ``user_id``: 别人的行任何读写都当"不存在" (404, 不泄露存在性)。
    """

    __tablename__ = "dialogue_scenes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: brief 指纹 (同一个用户同一段描述只留一行).
    scene_key: Mapped[str] = mapped_column(String(64), default="")
    #: :class:`app.models.scene_spec.CustomDialogueScene` 的完整 dump.
    doc: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    #: generating | ready | failed。默认值 ``generating`` 是**历史 DDL 的一部分** (迁移
    #: ``c3b7e5a91d24`` 的 ``server_default``, 改它 = 又一次迁移, 不值当): 生产唯一的建行点
    #: (``scene_spec_generator._persist_scene``) 只写 ``ready`` —— "未就绪"这个态活在
    #: ``generation_jobs`` 那张表里 (轮询面), 这张表里根本没有生成中的行。读侧别拿这个
    #: 默认值当契约 (目录只放 ``ready`` 才是契约)。
    status: Mapped[str] = mapped_column(String(16), default="generating", index=True)
    #: generated = LLM 按 brief 生成的骨架 (预留给将来的手写/导入).
    source: Mapped[str] = mapped_column(String(16), default="generated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        # 同一个用户同一段描述只留一行 (重新生成走 upsert); 覆盖按 user_id 扫的单列用法.
        Index("ix_dialogue_scenes_user_scene_key", "user_id", "scene_key", unique=True),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        super().__init__(**kwargs)


class DialogueThread(Base):
    """v3.0 微信式情景对话的**会话线程** (per-user, 一个场景一条).

    存在的理由就是「回到这个场景接着聊」: 旧的 ``/dialogue/turn`` 无状态, 历史由客户端
    攒 ``history[]`` 回传, 卸载重装即断 (而 v2.3.1 换证书恰恰要求存量设备重装)。

    全部可变内容都在 ``doc`` 里 (见 ``app.services.thread_store`` 的 schema);
    ``turn_count`` / ``grading_status`` 是 ``doc`` 内同名字段的**冗余列**, 只让会话列表
    和评分轮询能走索引而不必解析 JSON, 由 ``thread_store`` 在同一笔 UPDATE 里写。

    乐观锁: ``revision`` 是 ``version_id_col`` —— 连点两次发送、或评分作业与台词请求
    同时回写时, 后到者拿 ``StaleDataError`` 而不是互相覆盖。

    归属 = ``user_id``: 别人的行任何读写都当"不存在" (404, 不泄露存在性), 与
    ``dialogue_scenes`` 同一口径。
    """

    __tablename__ = "dialogue_threads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: 场景 id (目录 id 或 ``custom_<row_id>``)。
    scene_key: Mapped[str] = mapped_column(String(64), default="")
    doc: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    #: 学员已提交的轮数 (会话列表展示 + 评分作业的水位判据).
    turn_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: "" | pending | ready | failed —— 顶层指针, 逐轮态在 ``doc.messages[i].grade.status``.
    grading_status: Mapped[str] = mapped_column(String(16), default="", index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __mapper_args__ = {"version_id_col": revision}  # noqa: RUF012

    __table_args__ = (
        # 一个场景一条会话; 也覆盖"按 user 扫全部会话"的列表查询。
        Index("ix_dialogue_threads_user_scene_key", "user_id", "scene_key", unique=True),
        Index("ix_dialogue_threads_user_recency", "user_id", desc("updated_at")),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        # revision 由 version_id_col 机制在 INSERT 时置 1, 不在此处给默认值.
        super().__init__(**kwargs)


class PracticeSession(Base):
    """通关会话状态机快照 (计划 §5.3「通关会话状态机」).

    **服务端是唯一事实来源**: 客户端只发音频/文本, 不回传 history. 省流量、防篡改、
    崩溃后可用 ``GET /sessions/{id}`` 恢复 (计划 §四 决策表).

    状态机的全部可变状态都在 ``doc`` 里 (见 ``app.api.v1.course_sessions`` 的 doc
    schema); ``stage`` / ``status`` 是 ``doc`` 里同名字段的**冗余列**, 只为让
    「继续学习」和列表查询能走索引而不必解析 JSON. 两者由
    ``course_sessions`` 在同一笔 UPDATE 里写, 不允许别处单独改列.

    乐观锁: ``revision`` 是 SQLAlchemy 的 ``version_id_col``. 并发 ``/step`` 后到者
    的 UPDATE 会匹配 0 行 -> ``StaleDataError`` -> 端点翻成 409
    ``SESSION_CONCURRENT_UPDATE`` (PG 侧另有 ``SELECT ... FOR UPDATE`` 兜底).
    """

    __tablename__ = "practice_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: scene_course | lesson | free_dialogue | assessment (P2 只写 scene_course)
    kind: Mapped[str] = mapped_column(String(32), default="scene_course")
    #: kind=scene_course 时的课程 id; 其它 kind 留空串 (PG 上 NULL 不参与唯一).
    scene_id: Mapped[str] = mapped_column(String(64), default="")
    #: briefing | mission | review | done
    stage: Mapped[str] = mapped_column(String(16), default="briefing")
    #: active | completed | abandoned
    status: Mapped[str] = mapped_column(String(16), default="active")
    doc: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    #: **开场那次请求的 device_id** (审计用). 归属判定看 ``user_id`` —— v2.0 一个
    #: device 就是一个账号, 所以"别人的 device 拿这个 id 来恢复" 一律 403.
    owner_device_id: Mapped[str] = mapped_column(String(128), default="")
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    # RUF012: SQLAlchemy 把 __mapper_args__ 当类级配置, 不是可变实例属性.
    __mapper_args__ = {"version_id_col": revision}  # noqa: RUF012

    __table_args__ = (
        # 「继续学习」/ 会话列表: 某用户名下按状态过滤 + 最近活跃倒序取头几条.
        Index(
            "ix_practice_sessions_user_status_recency",
            "user_id",
            "status",
            desc("last_active_at"),
        ),
        # 按课汇总通关记录 (P4 course_progress 物化视图的原料).
        Index("ix_practice_sessions_user_scene", "user_id", "scene_id"),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        kwargs.setdefault("last_active_at", _utcnow())
        # revision 由 version_id_col 机制在 INSERT 时置 1, 不在此处给默认值.
        super().__init__(**kwargs)


class PracticeStep(Base):
    """打基础 / 实战每一步的**逐条证据** (plan §5.2 M1 "per-step evidence").

    一次评分尝试 = 一行 (同 ``step_id`` 重试会追加行, ``attempt`` 递增). 现有
    ``history`` 表只留会话级聚合, 逐句明细从来没落过地 —— 复盘报告
    (P3 ReviewReport)、原话 vs 更好说法对照、P4 的弱词表都必须读这张表.

    **分数列可空 = 该维度本次没有证据** (§5.6 门控的前提): 跟读只给发音/流利/完整,
    翻译只给语法/词汇, 谁也不许拿 0 分冒充"没测". P3 画像是按"非 NULL 且有 source"
    的证据更新的.
    """

    __tablename__ = "practice_steps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("practice_sessions.id"), index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: 课程里的步骤 id (``f1..fN``), 与 ``SceneCourse.briefing[].id`` 对齐.
    step_id: Mapped[str] = mapped_column(String(32), default="")
    step_index: Mapped[int] = mapped_column(Integer, default=0)
    #: read_along | retell | translate | make_sentence
    step_type: Mapped[str] = mapped_column(String(32), default="")
    #: 第几次尝试 (1 起).
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    #: ISE 认出的文本 / IAT 转写 / 学员输入的英文.
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    score_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_pronunciation: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_fluency: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_completeness: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_grammar: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_vocabulary: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: exact_reference | transcript_anchored (§5.6: 自由产出的发音分只能拿转写当 ref)
    ise_ref_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    #: 逐词染色 / LLM mistakes / key_points_hit (复盘页原料).
    annotated_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    speech_rate_wpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: 评分引擎来源: xunfei | stub | llm | heuristic.
    source: Mapped[str] = mapped_column(String(16), default="stub")
    #: 判分 LLM 来源: 模型 id | ``stub`` (未配置或降级) | NULL (本题型没用 LLM).
    llm_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    #: 本次尝试是否达标 (score >= 60 或人工 skip). 跳过行 score 全 NULL 但 ok=True,
    #: 因为它已经不再阻塞流程 —— ``source="skip"`` 就是"别拿它当证据"的标记.
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        # 复盘报告/通关汇总按会话取全部步骤.
        Index("ix_practice_steps_session_step", "session_id", "step_index"),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        super().__init__(**kwargs)


# ============================================================ v2.0 M2 (§5.2)
#
# 能力画像两张 + 表达库两张, 全部 add-only (不动 M1 与既有表).
#
# ``ability_events`` 是**流水 (source of truth)**, ``ability_profiles`` 只是它的
# 可重建物化快照 (§5.2: "profiles is only a rebuildable materialization"):
# 任何时候按 (user, created_at) 顺序重放 events + EWMA 都能还原 profiles。轨迹视图
# (GET /ability) 也全部从 events 派生, 不读快照。


class AbilityProfile(Base):
    """能力画像快照 (计划 §5.2 M2 / §5.6).

    - 4 维分 **可空**: ``NULL`` = 该维度还没有过"未被门控"的证据 (stub/heuristic
      的 w=0 事件只进流水、不动画像 —— 本机没讯飞 key 时画像就是全 NULL)。
    - ``*_n`` 只统计真的动过画像的证据条数 (w>0), 与 ``ability_events`` 的全量
      流水行数有意不对齐: "样本数" 是给学员看的可信度, 不是审计计数。
    - CEFR 三列: ``cefr_level`` 是**权威定级**, 测评 (P4) 写 ``assessment_cefr``
      后才映射; 测评前恒 NULL (§5.3: null pre-assessment)。``band_locked`` 为真
      时画像映射出的等级只允许在锚定 band ±1 内漂移 (口径在
      ``app.services.ability_engine``)。
    """

    __tablename__ = "ability_profiles"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), primary_key=True)
    pronunciation: Mapped[float | None] = mapped_column(Float, nullable=True)
    grammar: Mapped[float | None] = mapped_column(Float, nullable=True)
    vocabulary: Mapped[float | None] = mapped_column(Float, nullable=True)
    fluency: Mapped[float | None] = mapped_column(Float, nullable=True)
    pronunciation_n: Mapped[int] = mapped_column(Integer, default=0)
    grammar_n: Mapped[int] = mapped_column(Integer, default=0)
    vocabulary_n: Mapped[int] = mapped_column(Integer, default=0)
    fluency_n: Mapped[int] = mapped_column(Integer, default=0)
    #: 权威 CEFR (测评驱动); 测评前为 NULL (雷达图照常画, 徽章位显示"未测评").
    cefr_level: Mapped[str | None] = mapped_column(String(8), nullable=True)
    #: 最近一次 CEFR 测评直接给出的等级 (P4 写). NULL = 还没测过.
    assessment_cefr: Mapped[str | None] = mapped_column(String(8), nullable=True)
    #: 锁带开关: 真 -> 派生等级只能在 assessment_cefr ±1 band 内漂移.
    band_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        kwargs.setdefault("band_locked", False)
        for name in ("pronunciation_n", "grammar_n", "vocabulary_n", "fluency_n"):
            kwargs.setdefault(name, 0)
        super().__init__(**kwargs)


class AbilityEvent(Base):
    """一条维度证据 (计划 §5.6 管线的事件流水).

    **每一次有分的尝试都写**, 包括被门控的 (``weight=0`` 的 stub/heuristic) ——
    流水是全量的 (画像被污染可以整表重建), 门控发生在"更不更新 profile"这一步。
    ``session_id`` 是**无外键**的引用: 自由对话轮次没有 practice_session, 而且会话
    将来若可清理, 审计流水不该被 FK 钉死。
    """

    __tablename__ = "ability_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: pronunciation | grammar | vocabulary | fluency (口径同 §5.6).
    dimension: Mapped[str] = mapped_column(String(16))
    score: Mapped[float] = mapped_column(Float)
    #: 0 = 被门控 (stub/heuristic/skip), 画像不动; >0 = 参与 EWMA 的实际步长权重.
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    #: 证据来源: xunfei | llm | heuristic | stub | skip.
    source_kind: Mapped[str] = mapped_column(String(16))
    #: 发音证据的参考口径 (exact_reference | transcript_anchored); 其它维度 NULL.
    ise_ref_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    #: 关联的会话 id (可为空: 自由对话轮次没有 practice_session). 无 FK, 见 docstring.
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    #: 关联的步骤/回合标识 (``f1..`` / ``m1..`` / dialogue scene id).
    step_id: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        # 轨迹视图 (GET /ability?days=) 与画像重建都按 (user, 时间) 扫流水.
        Index("ix_ability_events_user_created", "user_id", "created_at"),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("step_id", "")
        super().__init__(**kwargs)


class Expression(Base):
    """个人表达库 (计划 §5.7 / §6.4 「收藏进个人表达库」).

    润色结果 (mission 轮 / 自由对话轮 / 独立 ``POST /polish``) 可收藏; 收藏入口
    带 ``source_label`` 说明它从哪来。**去重键 ``normalized``**: 润色句归一化
    (小写 + 去标点 + 压空白) 后同一用户只存一条, ``collect`` 重试 / 多场景润出
    同一句都不会堆重复卡片。
    """

    __tablename__ = "expressions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: 更好的说法 (卡片主文案, 能直接开口用).
    polished: Mapped[str] = mapped_column(Text)
    #: 被润色的原句 (卡片小字 + 删除线展示).
    original: Mapped[str] = mapped_column(Text, default="")
    explanation_cn: Mapped[str] = mapped_column(Text, default="")
    #: polish | mission | dialogue | manual (来源标签, §5.7).
    source_label: Mapped[str] = mapped_column(String(32), default="manual")
    #: 出处标注 (§5.7: 支持 source_text/scene_id 标注).
    scene_id: Mapped[str] = mapped_column(String(64), default="")
    session_id: Mapped[str] = mapped_column(String(36), default="")
    #: 去重键 (由服务端从 polished 归一化, 客户端不传).
    normalized: Mapped[str] = mapped_column(String(512), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        Index("ix_expressions_user_normalized", "user_id", "normalized", unique=True),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        super().__init__(**kwargs)


class GenerationJob(Base):
    """后台生成任务 (计划 §5.2 M3 / §5.3 ``POST /scenes/generate``; §3 C3 起两个 kind).

    生成走 ``asyncio.create_task`` 后台任务, 客户端轮询本表的 ``progress`` /
    ``stage_text``; 两段式生成 (先骨架后细节, 见 ``app.services.course_generator``)
    每推进一段就更新一次行 —— 所以 job 行的每次状态变化都**立即 commit**, 不和
    别的写操作共享事务 (轮询读的是别的会话)。

    §3 C3: 自定义自由对话场景的骨架生成 (``app.services.scene_spec_generator``) **复用
    同一张表与同一个轮询端点**, 靠 ``kind`` 区分 —— 否则 ``GET /scenes/jobs/{id}`` 会把
    两种任务混成一种 (客户端按 kind 选文案与后续动作)。``goal_text`` 对 scene_brief 任务
    存的是学员那句场景描述 (列非空, 也是最自然的审计字段)。
    """

    __tablename__ = "generation_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: course = 整课生成 (POST /scenes/generate) | scene_brief = 自定义对话场景
    #: (POST /dialogue/scenes/custom)。两种任务共用本表, 但**不许混着读**.
    kind: Mapped[str] = mapped_column(String(32), default="course")
    #: 学习目标原文 (用户输入的那句话, 4..200 字); kind=scene_brief 时是场景描述.
    goal_text: Mapped[str] = mapped_column(Text)
    #: 请求里的可选约束; 空串 = 交给 LLM 按目标自选.
    category: Mapped[str] = mapped_column(String(16), default="")
    level: Mapped[str] = mapped_column(String(8), default="")
    #: running | ready | failed
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    #: 0..1 (轮询进度条).
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    #: 当前阶段的中文文案 (生成中页面直接显示).
    stage_text: Mapped[str] = mapped_column(String(256), default="")
    #: 成功时 = 生成的课程 id (scene_courses.doc["id"]).
    scene_id: Mapped[str] = mapped_column(String(64), default="")
    #: 失败原因 (诚实给到客户端, 可重试).
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        # 「我的生成任务」按用户倒序扫.
        Index("ix_generation_jobs_user_created", "user_id", "created_at"),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        super().__init__(**kwargs)


class AssessmentAttempt(Base):
    """一次 CEFR 测评 (计划 §5.2 M3): start 建行, complete 写 ``result``.

    ``result`` 存 complete 的完整响应 JSON (含 source/llm_source 的诚实标注);
    逐题作答在 ``assessment_answers``。重复 complete 幂等返回已存的 result。
    """

    __tablename__ = "assessment_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    #: running | completed
    status: Mapped[str] = mapped_column(String(16), default="running")
    #: 已作答题数 (answer 端点维护, complete 时校验用).
    answers_count: Mapped[int] = mapped_column(Integer, default=0)
    #: complete 的结果 JSON (stub 判级时也存, 带 source 标注); running 时为 NULL.
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("started_at", _utcnow())
        super().__init__(**kwargs)


class AssessmentAnswer(Base):
    """测评单题作答 (计划 §5.2 M3). ``(attempt_id, question_no)`` 唯一: 重答覆盖.

    ``ise_score`` 只存**真实 ISE** 的分数 (stub 恒 95 是占位, 存进去就和真证据无法
    区分 —— 没配凭据时保持 NULL, 发音维度宁缺勿滥); ``transcript`` 存文本作答或
    IAT 转写 (stub ISE 的回声不存)。
    """

    __tablename__ = "assessment_answers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    attempt_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("assessment_attempts.id"), index=True
    )
    question_no: Mapped[int] = mapped_column(Integer)
    #: 文本作答原文 / IAT 转写; 真实 ISE 的识别结果.
    transcript: Mapped[str] = mapped_column(Text, default="")
    #: 真实 ISE 的发音分 (跟读题且讯飞已配置才有值).
    ise_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    speech_rate_wpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        Index("ux_assessment_answers_attempt_question", "attempt_id", "question_no", unique=True),
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        super().__init__(**kwargs)


class CourseProgressRow(Base):
    """通关进度物化 (计划 §5.2 M3): 一人一课一行, 画廊/今日推荐直读, 不做 GROUP BY.

    名字带 ``Row`` 后缀: scene_store 的 pydantic ``CourseProgress`` 是它的读模型
    (三字段: cleared/best_total/attempts), 两者刻意不同名。

    **upsert 纪律**: 写侧 (``app.services.course_progress``) 用方言原生的
    ``INSERT .. ON CONFLICT DO UPDATE`` 一条语句落库 —— ``best_total`` 取单调
    GREATEST、``cleared`` 取或、``attempts`` 自增, 读写竞争时后到者不回退先到者。
    """

    __tablename__ = "course_progress"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), primary_key=True)
    scene_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    cleared: Mapped[bool] = mapped_column(Boolean, default=False)
    best_total: Mapped[float] = mapped_column(Float, default=0.0)
    #: 最近一场会话推进到的阶段 (briefing/mission/review; 「继续学习」副文案).
    last_stage: Mapped[str] = mapped_column(String(16), default="")
    last_session_id: Mapped[str] = mapped_column(String(36), default="")
    #: 累计投入秒数 (实战阶段开始 -> 收工的时长求和).
    estimated_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("created_at", _utcnow())
        kwargs.setdefault("updated_at", _utcnow())
        super().__init__(**kwargs)


class AnnotatedDiff(Base):
    """逐条润色对照流水 (计划 §5.2 M4 表, 由 P3/T4 随 M2 一并落地).

    每一次真的产出过 polish 的动作都追加一行 (mission 轮 / 自由对话轮 / 独立
    /polish)。它是"原话 vs 更好说法"的**跨会话**审计: 复盘报告读会话 doc 里的
    标注即可成形, 这张表让同一份标注在会话之外也可追溯 (表达库收藏可回链)。
    """

    __tablename__ = "annotated_diffs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    original: Mapped[str] = mapped_column(Text)
    polished: Mapped[str] = mapped_column(Text)
    explanation_cn: Mapped[str] = mapped_column(Text, default="")
    #: mission | dialogue | polish (产出场景).
    origin: Mapped[str] = mapped_column(String(32), default="polish")
    #: 无外键引用 (同 AbilityEvent.session_id 的理由).
    session_id: Mapped[str] = mapped_column(String(36), default="")
    step_id: Mapped[str] = mapped_column(String(32), default="")
    scene_id: Mapped[str] = mapped_column(String(64), default="")
    #: 润色 LLM 的 provenance: 模型 id | "stub".
    llm_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("id", _uuid())
        kwargs.setdefault("created_at", _utcnow())
        super().__init__(**kwargs)
