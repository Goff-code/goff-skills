# 保存、复开与验收

## 先指定对照

开工时写明对照文件来源、尺寸、指向的版本和可修改范围，保留独立文件与散列。素材、对照和导出分目录保存。`audit.json` 使用以下 `referenceKind`，它只标明对照来源，像素达标线始终为 99%。交付优先执行[逐层净度验收](clean-layers.md)。

| 对照来源 | 传给 check_release 的第一项 | 能说明什么 |
| --- | --- | --- |
| `original`（默认） | 要拆层的原始成图 | 复原与原稿的严格像素一致率 |
| `approved` | 用户确认的该版无水印目标 | 新合成与确认效果的一致率。另核对原片和用户保护区 |
| `save` | 装配器在写 PSD 前输出的 `beforeSave` | 只证明同版存盘复现率。报告的 `target_pixel_pass` 为空，不能对外声称已与目标图匹配 |

真实改稿有独立目标时必须使用该目标。仅有原照和改造意图时，原照用于验证来源，不应用更换前的像素限制授权改动。无确认图时明确缺少独立目标，不得拿最终全开图自行制造新基准。尺寸或色域不同要说明转换依据，保留原文件，不能逐次调基准去追分。

## 给同一份 layers.json 列验收表

下例与[组装清单](assembly.md)配套。`baseSource` 指向客户原片按原始尺寸用相同方式解码的无损 PNG，独立于复开导出。客户指定原片时填写，纯成图拆层时省略。`jpg` 可选，设定后用 Photoshop 质量 12 导出。

```json
{
  "referenceKind":"approved",
  "baseSource":"素材/原片.png",
  "objects":[["地面"],["商品","瓶子"]],
  "support":[["墙面修补"],["商品","接触影"],["商品","局部曲线"],["全局曲线"]],
  "reveal":[
    {"hide":[["商品"]],"rear":["地面"],"roi":"下部交叠:530,600,35,22","min_percent":50}
  ],
  "moves":[{"layer":["商品"],"dx":120,"dy":0}],
  "jpg":"交付/无水印.jpg"
}
```

- 名称路径从根组开始，使用真实图层名。`objects` 写独立主体叶层，`support` 写曲线、修补、投影等。标记为 `background` 的底层自动独显并关闭。智能对象自动导出内嵌内容。需要摄影原片核验时，同尺寸比对原文件与双击后导出的原件。
- `reveal` 每项先关闭前景，再同时关闭后件。选真正重叠处的小框，按 `名称:x,y,宽,高` 填写。两个状态的变化和原来被遮的比例都须达到 `min_percent`，`min_delta` 默认 8。无重叠时写 `"reveal":[]` 及 `no_overlap_reason`。不能用空框或无关区域代替。
- 在副本中实际移动每件可独立挪动的素材，固定底板、全局调整等记录其功能检查。脚本只检查已列移动项，须另对照实际对象清单补齐。`moves` 列出需随影子移动的整组和其他可独立移动的主体，偏移为非零整数向量，选择移后仍看得见的位置。也支持一个 `move` 对象。对齐证明用副本，保留交付 PSD 的原始状态。
- 自动计划为每个组和每个叶层各保留一次独立关闭，重复状态共用同一张图。原生脚本按复开 PSD 的实际图层树核对覆盖，用副本逐层切换并恢复后输出“逐层复原.png”。嵌套智能对象须另外打开逐层核验，不得只看外层。
- 计划会按根级层序逐步叠加，并导出全开、独显、关闭、停用蒙版、曲线开关、内嵌源件、显露和移位等实际需要的状态。自定义工程可给 `proof.json` 加 `only` 或 `hide` 状态，做只看底图、修补后、铺地后、放入主体后的逐步复查。复杂效果的实际组合由 Photoshop 导出核对，不能直接把调整层当 PNG 叠回。

## 运行

在同一新工作目录放入两份清单并预建交付目录。将 `<skill>` 换成当前技能目录，Python 需有 Pillow 与 LittleCMS。macOS 可用随附脚本，其他平台按[原生方式](assembly.md)在 Photoshop 内运行 JSX。

```text
python3 <skill>/scripts/check_assets.py layers.json --source 确认稿.png
python3 <skill>/scripts/plan_proof.py layers.json audit.json proof.json
python3 <skill>/scripts/run_photoshop.py build layers.json
python3 <skill>/scripts/run_photoshop.py proof proof.json
python3 <skill>/scripts/check_fidelity.py 确认稿.png 校样/全开.png --min-exact 99 --diff 差异.png --json 保真.json
python3 <skill>/scripts/check_release.py 确认稿.png layers.json proof.json audit.json --json 复核.json
python3 <skill>/scripts/check_clean.py 复核.json 逐层目检.json --init
# 实际查看每一张图并逐行填写，再运行下行
python3 <skill>/scripts/check_clean.py 复核.json 逐层目检.json
python3 <skill>/scripts/check_assets.py layers.json --standalone-zip 交付/完整素材.zip
```

没有确认图且使用 `save` 时，预检省略 `--source`，后两项比对的第一输入改用实际保存前输出。只有从磁盘复开后的 PNG 才能作校样。自定义大工程若超出脚本支持的图层类型，应保留原生结构，使用独立导出、`check_fidelity.py` 和 `check_reveal.py` 等完成相同核验，逐项说明覆盖范围。

## 怎么判

1. 兼容 8 位 SDR JPG、PNG，按相同显示方向、像素网格、色彩编码逐像素比。JPEG 用解码后的像素。有效 RGB 与 alpha 必须完全相同，共同透明处忽略隐藏 RGB。用整数计数判断同像素数 × 100 ≥ 总数 × 99。全画布和有效像素并集都须达标，空图失败。差异分布和颜色容差只辅助找错。
2. `check_release.py` 输出基准、PSD 和全开图的散列，记录相同与不同像素数、原件核对、移位和遮挡结果。退出码 0 表示所选自动检查通过，1 表示有不合格项，2 表示输入或运行有误。`save` 的自动通过只代表存盘与结构检查通过。结构失败或复原不符必须修复并重新导出。若仅因必要清理低于独立像素目标，保留退出码 1 与真实计数，继续净度复核，满足其余要求后交干净版。
3. 把复核 JSON、layers.json 与 proof.json 放在同一工作目录，PSD 和校样使用此目录内的相对路径。检查 structure_pass、roundtrip_changed_pixels 和 toggles。自动比较从不标记净度通过。用 check_clean.py --init 建表，按路径逐行打开 off、solo 及相关显露、移动、嵌套校样，原尺寸检查。对无变化项说明原因和额外验证。逐行记录预期、实际、移位或依赖、处理和复测后，确实无问题才填“通过”。填写遮挡与嵌套复核，像素未达时补写实测值、位置和原因。禁止用脚本批量填写通过。再次运行检查器核对本版表和证据散列。返修后用新目录重做。自定义工程按相同字段逐层留证。
4. 自动检查无法判断灌木是不是带走半堵墙，也无法单凭图像确认素材的历史来源。亲自逐件看完整原件与深浅底、停用蒙版、移走前景、关闭原片、再开后景和全开。检查接缝、发丝、反光、阴影、文字与画外部分。保留校样供复核，交付时按实测说明能改什么、还有什么限制。
