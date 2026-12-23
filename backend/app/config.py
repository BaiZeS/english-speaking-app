"""应用配置。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ====== 应用 ======
    env: str = Field(default="development")
    debug: bool = Field(default=True)
    api_v1_prefix: str = "/api/v1"
    # 管理页访问保护: ADMIN_PASSWORD 为空时登录接口 503 ADMIN_DISABLED
    admin_password: str = Field(default="")
    # 管理页静态文件目录 (admin-ui 产出; 可能晚于后端启动出现)
    admin_dir: str = Field(default=str(Path(__file__).resolve().parent / "admin"))

    # ====== 数据库 ======
    # 真实串放 backend/.env (gitignored); 默认值是占位符, 不带可用凭据.
    database_url: str = Field(
        default="postgresql+asyncpg://english:CHANGE_ME@localhost:5432/english_dev"
    )

    # ====== 讯飞 ISE (语音评测, 保留) ======
    xunfei_app_id: str = Field(default="")
    xunfei_api_key: str = Field(default="")
    xunfei_api_secret: str = Field(default="")
    # ISE/IAT 单次调用硬上限 (秒): 快速节奏 3200B/10ms 下 18s 音频 ≈2.6s 发完,
    # 冒烟实测终帧 ~1s 内返回; 上限必须远小于移动端 30s readTimeout,
    # 让失败在服务层兜住而不是拖死整个 HTTP 请求 (见 docs/operations.md §6)。
    xunfei_ise_timeout_s: float = Field(default=8.0)
    xunfei_iat_timeout_s: float = Field(default=8.0)

    # ====== MiMo TTS ======
    mimo_api_key: str = Field(default="")
    mimo_tts_base_url: str = Field(default="https://api.xiaomimimo.com/v1")
    mimo_tts_model: str = Field(default="mimo-v2.5-tts")
    mimo_tts_default_voice: str = Field(default="Mia")
    mimo_tts_voices: str = Field(default="Mia,Chloe,Milo,Dean")
    # 合成音频文件的存放目录, 挂载到 /static
    tts_audio_dir: str = Field(default="static/tts")
    # 自托管 APK 发布目录, 挂载到 /static/apk。服务器到 GitHub release-assets
    # 实测仅 ~10-40KB/s (国际出口), 手机走 GitHub 下 21MB OTA 不可用; 配合
    # APP_APK_URL/APP_LATEST_VERSION env (resolver 优先级 1) 让 OTA 走服务器
    # 自己的高速公网直链。发布动作见 scripts/publish_apk.sh。
    apk_dir: str = Field(default="static/apk")
    # 视频课源视频目录, 挂载到 /static/video; URL 形如 /static/video/{lesson_id}/source.mp4
    video_dir: str = Field(default="static/video")
    # 视频课自动切分用的 faster-whisper 模型目录 (生产镜像内 /app/.whisper-model)。
    # 目录为空/不存在或依赖未装时自动回退到 VAD + 讯飞 IAT 对齐。
    whisper_model_dir: str = Field(default="")

    # ====== OpenAI / 阿里 (备选) ======
    openai_api_key: str = Field(default="")
    openai_base_url: str = Field(default="https://api.openai.com/v1")
    aliyun_dashscope_key: str = Field(default="")

    # ====== LLM (自由对话) ======
    # OpenAI 兼容端点 (阿里云百炼 Maas / OpenAI / 其它第三方代理都行).
    # 留空时 ``/dialogue/*`` 自动回退到内置 deterministic fallback.
    llm_base_url: str = Field(default="")
    llm_api_key: str = Field(default="")
    # 服务端默认模型 (判分/生成/实战对话恒用它). **默认留空**: 未配置的环境里
    # 解析链走 "首个 LLM_ALLOWED_MODELS -> 内置目录第一项" 的确定性回退
    # (见 ``llm_provider.resolve_server_default_model``), 不再藏一个可能已配额
    # 耗尽的具体模型 id (2026-08-31 实测 qwen-plus 系全 403; 本机 .env 配 qwen3.8-max).
    llm_default_model: str = Field(default="")
    # 逗号分隔的模型白名单, 限制客户端可选范围 **并** 作为服务端默认的回退第一项;
    # 留空则用代码内置的百炼目录.
    llm_allowed_models: str = Field(default="")
    # JSON 数组, 给企业自建代理场景追加自定义模型:
    #   '[{"id":"my-gpt","display_name":"My GPT","provider":"custom","description":"内网代理"}]'
    llm_extra_models_json: str = Field(default="")
    # 关掉 Qwen3 系的隐藏思考 token (``extra_body={"enable_thinking": False}``)。
    # 实测 (scripts/smoke_split_latency.py, qwen3.8-flash): 同一条 prompt 开着思考
    # 4031ms/191 完成 token (其中 reasoning_tokens≈106), 关掉 1240-2405ms/69 token ——
    # 生产那条台词路 (§A/D1: 墙钟 ``drill_grader.GEN_TURN_BUDGET_S=14``, 旧形状 15)
    # 有一半烧在学员看不到的推理上。
    # **默认 False**: 未知 body 参数有的网关直接 400 (同网关 ``thinking_budget=0``
    # 实测就回 ``invalid_parameter_error``), 所以按部署显式打开; 本次对话链路依赖它。
    llm_disable_thinking: bool = Field(default=False)

    # ====== App 版本 (自动更新) ======
    # 客户端启动时拉取 ``GET /api/v1/app/version`` 比较, 大于当前版本就弹更新.
    app_latest_version: str = Field(default="1.0.0")
    app_apk_url: str = Field(default="")
    app_release_notes: str = Field(default="")
    # 是否强制升级 (``min_supported_version`` 大于此值的客户端必须升级才能进)
    app_min_supported_version: str = Field(default="")

    # ====== App 版本 (GitHub Releases 自动回源) ======
    # APP_GITHUB_REPO 设为 "owner/name" 后, GET /api/v1/app/version 会去
    # GitHub Releases API 拿 latest release 的 tag + APK asset URL. 走 TTL 缓存
    # (5 分钟) 避免触发 60 req/h 限流. 显式设置的 app_apk_url /
    # app_latest_version 始终覆盖 GitHub 回源, 方便自托管或灰度.
    app_github_repo: str = Field(default="")
    app_github_token: str = Field(default="")
    app_github_asset_name: str = Field(default="app-debug.apk")
    # 当一个 release 带多个 .apk asset 时, 按这个 glob 优先匹配.
    app_github_asset_glob: str = Field(default="EnglishAssistant-*.apk")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
