# NCE1 Lesson 1 / Lesson 3 清洗说明与核对表

产出文件：
- `backend/data/video_courses/nce1_lesson1.json`（Lesson 1《Excuse me!》，6 轮）
- `backend/data/video_courses/nce1_lesson3.json`（Lesson 3《Sorry, sir.》，7 轮）
- `data/clean/verify_video_courses.py`（结构/时间校验 + 可选音频能量核对脚本）

验证命令：
```bash
python3 data/clean/verify_video_courses.py --audio-dir .dsh/scratch/fd06175d/probe
```
（`l1.wav` / `l3.wav` 为从 `data/lesson-1-1.mp4`、`data/lesson1-3.mp4` 抽出的 16k mono 音轨。）

## 1. 样片结构（实际核对）

- `data/lesson-1-1.mp4`：55.80s，852x480，25fps。第一遍：0-5.5s 标题卡（含标题配音）；6.0s 起进入场景；口播对话 6.86-26.42s；随后收场。第二遍约 28.8s 起（第二遍字幕只有英文）。只保留第一遍。
- `data/lesson1-3.mp4`：101.56s，640x480，25fps。第一遍：0-5.3s 标题卡；口播对话 5.85-46.18s；46.2-49.5s 收场。第二遍与第一遍音画精确相差 50.46s。只保留第一遍。
- 轮次边界取实际口播起止（不取字幕条出现/消失时间，字幕通常早于口播 0.5-1.2s 出现）。

## 2. 台词核对（视频实际口播 vs 课本 docx）

英文以视频实际口播/内嵌字幕为准，并用讯飞 IAT（en_us）按轮转写确认；中文采用视频字幕与课本译文整理。

### Lesson 1（6 轮，角色 mr / lady）

| key | role | start_ms | end_ms | text_en | text_zh |
|---|---|---|---|---|---|
| t1 | mr | 6860 | 7900 | Excuse me! | 打扰一下。 |
| t2 | lady | 8800 | 9660 | Yes? | 什么事？ |
| t3 | mr | 10630 | 12590 | Is this your handbag? | 这是您的手提包吗？ |
| t4 | lady | 13490 | 14350 | Pardon? | 对不起，请再说一遍。 |
| t5 | mr | 15710 | 18080 | Is this your handbag? | 这是您的手提包吗？ |
| t6 | lady | 19470 | 26420 | Yes, it is. Thank you very much. | 是的，是我的。非常感谢！ |

说明：
- docx 把 `Yes, it is. Thank you very much.` 合并在 LADY 名下；视频字幕将它分成两条、中间有约 2.9s 的画面停顿，但说话人仍是 LADY（课本角色 + 声纹/音高核对），按角色一轮合并为一轮 t6。
- t4 `Pardon?` 口播短而轻，IAT 单轮返回空/近似，结合内嵌字幕与课本确认；区间 13.49-14.35s。

### Lesson 3（7 轮，角色 mr / attendant）

| key | role | start_ms | end_ms | text_en | text_zh |
|---|---|---|---|---|---|
| t1 | mr | 5850 | 11710 | My coat and my umbrella please. Here is my ticket. | 请把我的大衣和伞拿给我，这是我的牌子。 |
| t2 | attendant | 12870 | 23140 | Thank you, sir. Number five. Here's your umbrella and your coat. | 谢谢，先生。是5号。这是您的伞和大衣。 |
| t3 | mr | 24740 | 26960 | This is not my umbrella. | 这不是我的伞。 |
| t4 | attendant | 28040 | 32980 | Sorry, sir. Is this your umbrella? | 对不起，先生。这把伞是您的吗？ |
| t5 | mr | 34800 | 36480 | No, it isn't. | 不，不是。 |
| t6 | attendant | 38970 | 39820 | Is this it? | 是这把吗？ |
| t7 | mr | 41840 | 46180 | Yes, it is. Thank you very much. | 是的，是这把。非常感谢。 |

说明：
- 视频口播 t2 为 `Here's your umbrella and your coat.`（docx 为 `Here is your...`）；t1 为 `Here is my ticket.`。
- 视频字幕把长轮拆成多个短句（如 `Number five.` / `Is this your umbrella?`），但相邻同角色短句按“角色的一轮台词”合并回一轮；t2 内包含 `Number five.` 与 `Here's...` 之间的画面停顿，整轮时长 10.27s。
- t9（原拆分编号）`No, it isn't.` 中间有约 0.6s 停顿，一轮完整覆盖。

## 3. 字幕遮罩（mask）

按原视频像素实测（两课字幕均为画面内烧录）：
- Lesson 1（480 高）：黄色中文条 y=366-413，英文字幕 y=415-449 → `top=0.75`，`bottom=1.0`。
- Lesson 3（480 高）：黄色中文条 y=386-419，英文字幕 y=428-453 → `top=0.78`，`bottom=1.0`。
两课 bottom 均为 1.0，保证字幕最底行完全被遮住。

## 4. 核对方式

- 结构：ffmpeg 逐帧（25fps）检测字幕带变化 + 关键帧抽帧目视对照（标题卡、每轮字幕文字与说话人画面）。
- 时间：16k mono 音频 20ms 能量包络 + 高频带 + 频谱图，取口播起止的声能突变点；轮间无重叠。
- 文本：逐轮送讯飞 IAT（en_us）转写确认；IAT 不认识的短句以字幕 + 课本确认。
- 不确定处（±50ms 内）：如 L1 t2 起点含 /j/ 滑音、L3 t2 起点含 /h/ 气声等。
