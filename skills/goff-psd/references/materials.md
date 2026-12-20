# 同一版作品的独立素材

本技能自带准备和检查工具，无需另行调用其他技能。先根据真实图像、选区和编辑目的准备素材，脚本负责按清单取件、记录原位、校验和打包。脚本不会推断遮挡内容，也不会从一句话自动生成准确选区。

## 如何使用

使用带 Pillow 和 LittleCMS 的 Python 3.10 以上版本。若默认解释器没有 PIL，可检测本机 Codex 自带的 Python。需要拟合混色边缘时另需 NumPy。以下 `<skill>` 为当前技能目录，所有输入用同一版工作副本，输出目录必须尚不存在。

```sh
python3 -B <skill>/scripts/materials.py assets.json 备料-v01 --only 日轮 --zip
```

去掉 `--only 日轮` 会处理清单全部对象，可以重复该参数。只需一张时可省略 `--zip`。输入格式如下。

```json
{
  "version":"确认稿-v01","width":1600,"height":1200,
  "assets":[
    {"name":"日轮","kind":"object","file":"输入/完整日轮.png","mask":"输入/已核实选区.png",
     "padding":6,"place":[770,360,500,500],"origin":"用户单独提供的完整原件",
     "completion":"原件完整，无补画","occludes":[]},
    {"name":"天空","kind":"background","file":"输入/干净底景.png",
     "origin":"原片无前景版本","completion":"无补画","occludes":[]}
  ],
  "typeNotes":[{"text":"SOL","font":"Arial-BoldMT","baseline":[102,183]}]
}
```

- `file` 指向 8 位 JPG 或 PNG。半透明选区用同尺寸 8 位灰度 PNG，白色保留、黑色透明。源件已有透明度时一般省略 mask，多重应用会让细节消失。只对独立物体或确实无遮挡的区域使用选区。先补全、核对固有孔洞和透明边，才能列为完整素材。
- `kind` 可用 object（有透明外缘的物体）、background（完整不透明底景）、surface（连续表面）或 overlay（雾光等覆盖效果）。物件之间有前后关系时用 occludes 列出被挡住的对象。padding 可选，按可见范围裁出后留出等宽透明边。需保留原画幅时省略。
- `place` 是显示状态的可见边界，按左、上、宽、高填原画布像素。原位等大图可省略。独立图片若没有既定版面，可按本身画幅取件，注明尚未排版。多次出现的同一来源只留一张图，各次坐标保存在工程的摆放清单中。
- `素材清单.json` 记录文件校验值、原始边界、透明范围、实用尺寸、摆放与补全说明。再次使用前核对版本、散列、来源和后续人工改动。工作清单与深浅底校样都留在过程区。`独立素材.zip` 只包含完整 PNG。输出目录缺少素材清单或脚本非零退出时，勿使用部分产物。
- Photoshop 智能对象按可见边界放置。Illustrator 嵌入时按整张素材（含透明边）设置矩形。若 visibleBox 为 [l,t,r,b]、源件宽高为 W,H、place 为 [x,y,w,h]，水平方向倍率为 w/(r−l)，垂直方向同理。整图左上角分别减掉 l、t 乘以对应倍率。例中可见范围为 [6,6,506,506]，512 × 512 的完整源件应放在 [764,354,512,512]。核对缩放比例和画板坐标，防止错位。

## 原生编辑软件与交付

在有独立软件队列的工作区，真正调用前先确认持有当前软件的使用权。设计接单根目录运行 `python3 .project-tools/editor_queue.py acquire --app ps` 或将 ps 换成 ai。取得 acquired 为 true 才操作，相互独立。只操作当前任务的副本，保存并复开验证后调用 `python3 .project-tools/editor_queue.py release --app ps --saved-and-verified`，Illustrator 同理。无该机制的环境按当地规则。禁止覆盖客户原图、用户打开的文档或已有版本。
