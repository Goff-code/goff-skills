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

## 怎样验收素材和源文件

**先把素材处理干净，再看像素一致率。** 例如把海报里的花束移走，原地应该露出连续的墙面，花束的影子也要跟着走。即使全图有 99.9% 的像素与原稿一致，只要墙上还留着花瓣轮廓，就要修好再交。

| 检查项 | 首次交付前要做什么 |
| --- | --- |
| 单件素材 | 在深底、浅底和透明网格上分别查看，查找杂边、缺角、粘连和被遮挡处的缺口。只提取素材时，检查限定在指定对象和相关底景。 |
| 分层工程 | 保存后从磁盘复开，在副本里每次只关一层，再单独关每个组。展开嵌套内容，检查文字、细线、投影、倒影和调整层。整组关闭不能代替子层检查。 |
| 移位与复原 | 移开每件可独立移动的素材，查看原位置、新位置和被遮挡的后景。恢复后与本次复开画面对比，另测改字、改色和替换。 |
| 目检与返修 | 按 100% 原尺寸查看受影响区域和外围，细边放大到 200%–400%。逐项记录观察结果。发现残影、拼接痕迹或悬空部件，修好后重新保存、复开和检查。 |

### 如何看待 99%

复原任务使用原始成图，改稿或新作用独立确认的效果图。对齐尺寸、方向和色彩编码后，分别计算全画布和两图可见区域并集的严格像素一致率。两项都达到 **99%** 才算像素达标。没有独立对照图时，只报告存盘复现率。

先修正可避免的偏差。如果仅因清理残影、补齐遮挡等必要处理而低于 99%，其他要求都已满足，就交付干净的版本，并说明实测值、差异位置和原因，明确标注“像素目标未达”。

### 两种源文件怎样检查

- **Photoshop** 的[校样与验收流程](skills/goff-psd/references/release-audit.md)会核对实际图层树、单层和整组的关闭校样及复原结果。[目检表脚本](skills/goff-psd/scripts/check_clean.py)检查记录是否齐全、证据是否对应当前版本。画面是否自然仍须逐张查看。自定义工程和嵌套内容需补做同等检查。
- **Illustrator** 逐画板检查图层、组和独立对象。优先保留矢量，局部重绘差异过大时才用独立高清像素图替换，再复开、复测。交付说明列出画板、位置、图层、素材尺寸和替换原因。未导入像素图时也会明确说明。

| 详细说明 | 操作与核验 |
| --- | --- |
| 共同标准 | [逐层净度验收与返修](skills/goff-psd/references/clean-layers.md) |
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
