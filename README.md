# XHS Cover Maker · 小红书实拍封面

[中文使用指南](#中文使用指南) · [English guide](#english-guide) · [MIT](LICENSE)

用一张舞台照、一段出游记录或两张赛场照片，做一张能在手机上看清的封面。保留照片里的主角，用短标题点出看点，再把地点和背景留给笔记标题。

Turn your own photos into Xiaohongshu (RED) covers. Pair a short Chinese headline with the scene, then check the result at phone size in a simulated two-column feed.

## 中文使用指南

### 选一种版式

| 模板 | 适合的照片 | 如何排字 |
| --- | --- | --- |
| `stage` 演出 | 一张，舞者或演员在画面中下部 | 上方用金色行楷写剧名，宋体补一句观感 |
| `outing` 出游 | 一张，展品、食物或风景清晰可见 | 粗体突出关键词，用手绘线强调，可选箭头 |
| `sport` 运动 | 一张动作照，或现场近景加赛道远景 | 在主图下沿排斜体标题，配彩色速度线 |

另有无字实拍、日记、攻略等[基础版式](templates/sample_config.json)。四套旧海报模板需要 Chrome 或 Chromium，以上三套只用 Pillow 和本机字体。

### 在 Antigravity 中使用

需要 Python 3.9+、Pillow 9.2+ 和可显示中文的字体。以下是 macOS 首次安装命令。已有同名目录时请先备份，并在原项目中更新。

```bash
git clone https://github.com/3048138228-web/xhs-cover-maker.git ~/.gemini/config/skills/xhs-cover-maker
cd ~/.gemini/config/skills/xhs-cover-maker
python3 -m pip install -r requirements.txt
```

在新对话里附上照片，试试这样说：

> 用 xhs-cover-maker 给这组雨天赛车照做一张封面。上图用维修区近景，下图用赛道抓拍。标题写“雨中看赛车”，不要遮住车头。再给我看手机缩略图。

助手按 [SKILL.md](SKILL.md) 选图和拟文案。命令行渲染器只执行你提供的排版配置。票价、时间和个人感受请按真实情况填写。

### 直接运行

在项目根目录放一张名为 `photo.jpg` 的照片，保存下方配置为 `cover.local.json`，再运行[渲染命令](#render)。照片路径相对于配置文件。完整示例见[三套模板](templates/styled.json)，请替换示例路径和裁切参数。

## English guide

### Pick a layout

| Template | Input | Typography |
| --- | --- | --- |
| `stage` | One performance photo with space above the subject | A gold brush title and a short serif caption |
| `outing` | One exhibit, food or travel photo | A bold headline with a highlighted opening phrase and an optional arrow |
| `sport` | One action shot or a close-up paired with a wide shot | Slanted type and speed stripes along the lower edge of the main photo |

The three layouts run locally with Python 3.9+, Pillow 9.2+ and a Chinese font. Only the four legacy poster layouts require a Chromium-based browser. Fonts and personal photos are not included.

### Install and use

For a first-time Antigravity installation on macOS, run the clone and install commands above. In a new conversation, attach your photos and try this prompt:

> Use xhs-cover-maker to make a cover from these race photos. Place the pit crew above the track shot. Use 雨中看赛车 as the headline, keep the front of the car visible and show a thumbnail.

The agent follows [SKILL.md](SKILL.md) to select photos and draft copy. For standalone use, clone the project into any folder, install the dependencies and provide your own images and text. The renderer reads a JSON file. It does not generate copy or post to Xiaohongshu.

### Render

Place your own `photo.jpg` in the project root and save the following as `cover.local.json` beside it. The example says “A walk by the sea” in Zhuhai. Adjust the text and crop for your photo.

```json
{
  "template": "outing",
  "output": "seaside.png",
  "hero_line1": "海边散步",
  "hero_line2": "在珠海",
  "highlight": "海边",
  "note_title": "珠海｜沿着海岸走一走",
  "photos": [{"path": "photo.jpg", "object_position": "50% 50%"}]
}
```

```bash
python3 scripts/render_cover.py --config cover.local.json --output-dir out --feed-preview
```

| 输出文件 / Output | 用途 / Purpose |
| --- | --- |
| `out/seaside.png` | 1242 × 1660 高清封面 / Full-size cover |
| `out/seaside_thumb.png` | 180 × 240 手机缩略图 / Mobile thumbnail |
| `out/xhs_feed_preview.png` | 双列模拟预览 / Simulated two-column feed |

### 调整与排错 / Fine-tuning

- 主句建议 3–6 字，最多 10 字。辅句可省略，最多 14 字。Keep the headline short. The renderer accepts up to 10 characters for the headline and 14 for the optional caption.
- `highlight` 必须是主句开头的词。For `outing`, highlight the opening word. Only enable `"arrow": true` if its fixed position points at the subject.
- 中文显示为方框时，在顶层设置 `font_path`，使用中文字体的绝对路径。If glyphs are missing, set the top-level `font_path` to an absolute CJK font path. Per-cover `fonts` accepts separate `bold`, `brush` and `serif` paths. Font substitutions change the appearance.
- 批量渲染请参考 [styled.json](templates/styled.json)。For batch jobs, use the `covers` array and unique output names. Image paths are relative to the JSON file.
- 只发布有权使用的照片和字体。Use images and fonts you have permission to publish. Check the thumbnail before sharing.
