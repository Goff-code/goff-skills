# Goff Skills

在 ChatGPT 桌面端输入 `@` 搜索技能，在 Codex CLI 或 IDE 扩展中输入 `$` 搜索。用 [`$goff-skill`](skills/goff-skill/SKILL.md) 打开菜单，或直接点名需要的技能。设计工具可以单独提取素材、制作分层 PSD 或绘制可编辑的 Illustrator 文件。五种思考方式可以单独用，也可以组合。

> **旧版用户请注意**　以前用 `$goff-image` 做 PSD 的任务，现在改用 `$goff-psd`。新版 `$goff-image` 专门提取独立素材，`$goff-ai` 负责制作 Illustrator 源文件。

## 选一个设计技能

| 想拿到什么 | 在 Codex 中调用 | 会得到什么 |
| --- | --- | --- |
| 一件或多件独立素材 | [`$goff-image`](skills/goff-image/SKILL.md) | 按后续用途拆分或保留整件，检查透明边缘和遮挡，导出独立 PNG。 |
| 分层 Photoshop 文件 | [`$goff-psd`](skills/goff-psd/SKILL.md) | 按真实制作顺序组织原片、修补、主体、光影、文字和调整层，交付可编辑的 `.psd`、高清图片和独立素材包。 |
| 分层 Illustrator 文件 | [`$goff-ai`](skills/goff-ai/SKILL.md) | 图形优先用矢量路径绘制，文字保留可编辑性，交付 `.ai`、高清图片和像素图使用说明。 |

直接调用 `$goff-psd` 或 `$goff-ai` 即可完成备料和制作。同一版已有的完整素材会优先复用，缺少的素材在本次任务中准备，无需先运行 `$goff-image`。

### 同一张海报的三种用法

把原图、确认稿或源文件附在对话里，按需要选用其中一条。

```text
$goff-image 只取出花束，保留花瓣之间的透明孔隙，补齐被标题挡住的部分。
```

```text
$goff-psd 按确认稿制作分层海报。标题能改字，花束和影子一起移动，移走后背景要完整。
```

```text
$goff-ai 按确认稿绘制海报。文字能改，花束尽量画成矢量。列出最后用了高清像素图的位置和图层。
```

## 安装与升级

以下命令需要 Node.js 和 npx。选择一种安装范围即可。

**安装三个设计技能和总入口**

```sh
npx -y skills add Goff-code/goff-skills -a codex -g -s goff-image goff-psd goff-ai goff-skill -y
```

**安装整套技能，包含五种思考方式**

```sh
npx -y skills add Goff-code/goff-skills -a codex -g -s goff-skill goff-image goff-psd goff-ai goff-think-1 goff-think-2 goff-think-3 goff-think-4 goff-think-5 -y
```

**只安装一个技能**，例如 Illustrator。也可以把命令里的 `goff-ai` 换成 `goff-image` 或 `goff-psd`。

```sh
npx -y skills add Goff-code/goff-skills -a codex -g -s goff-ai -y
```

升级前先备份自己的改动。使用旧版菜单时，选包含 `goff-skill` 的命令一起更新。若还保留早期按还原度分档的旧目录，备份后将它们移出技能扫描目录。刷新 Codex 技能列表，检查新名称。总入口中的思考方式需要安装对应的 `goff-think` 技能。

### 运行环境

- 制作和复查原生工程需要安装对应的 Adobe Photoshop 或 Illustrator。随附的自动化脚本适用于 macOS，需要允许控制对应应用。
- 素材与像素检查脚本使用 Python 3.10 或更高版本，以及带 LittleCMS 的 Pillow。部分修边工具还需 NumPy。
- 只有平面成图时，被遮挡的内容需要根据可见线索补全。推测补画的部分会单独说明。

## 怎样验收源文件

**画面还原和可编辑性分别检查。** 保存后从磁盘重开工程，逐画板导出无损 PNG。复原任务用原始成图作对照，改稿或新作使用独立确认的效果图。在相同尺寸、方向和色彩编码下，全画布与两图可见区域的并集都须达到 **99% 严格像素一致率**。同时测试改字、改色、隐藏、移动和替换，检查物体移走后的背景。

**Illustrator 优先保留矢量。** 重绘后局部差异仍过大时，只把对应的独立对象换成高清像素图，再复开、复测。交付说明会列出所在画板、位置、图层、素材尺寸和替换原因。未导入像素图时也会明确说明。

99% 是每份工程的验收门槛。未达标会列出差异和待修位置。没有独立对照图时，只能验证保存前后的画面能否复现。

| 详细说明 | 操作与核验 |
| --- | --- |
| 独立素材 | [从已有工程取层](skills/goff-image/references/layers.md) · [判断如何拆件](skills/goff-image/references/material-decisions.md) · [素材清单与复用](skills/goff-image/references/materials.md) |
| Photoshop | [制作顺序](skills/goff-psd/references/photoshop-workflow.md) · [分层装配](skills/goff-psd/references/assembly.md) · [复开与验收](skills/goff-psd/references/release-audit.md) |
| Illustrator | [制作顺序](skills/goff-ai/references/workflow.md) · [原生绘制与清单](skills/goff-ai/references/native.md) · [验收与像素图说明](skills/goff-ai/references/acceptance.md) |

## 五种思考方式

| 技能 | 什么时候用 |
| --- | --- |
| [`$goff-think-1` · 第一性原理](skills/goff-think-1/SKILL.md) | 拆出真实需求，检查前提，寻找二选一之外的办法。 |
| [`$goff-think-2` · 先问再做](skills/goff-think-2/SKILL.md) | 先澄清会改变方向的问题，再比较三种方案。 |
| [`$goff-think-3` · 跨领域借鉴](skills/goff-think-3/SKILL.md) | 从其他行业寻找解决过同类问题的做法。 |
| [`$goff-think-4` · 反方检验](skills/goff-think-4/SKILL.md) | 找出方案最容易失败的假设，判断是否值得继续。 |
| [`$goff-think-5` · 多方法探索](skills/goff-think-5/SKILL.md) | 不预设尝试次数。只要还有值得探索的不同方法，就继续尝试并验证结果。 |

输入 `$goff-skill 1+4` 可以先拆解问题，再从反方检验结论。打开菜单后也可以说“看第 3 条原文”。

用 `$goff-skill 4+5` 可以先找出方案的关键弱点，再用不同方法逐一验证。也可以直接选择 `goff-think-5` 并附上任务。
