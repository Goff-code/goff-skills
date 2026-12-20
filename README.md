# Goff Skills

在 Codex 中使用 `$goff-skill` 打开菜单，也可以直接点名所需技能。

## 图像制作

[goff-image](skills/goff-image/SKILL.md) 用于照片改造、画面拆层和 Photoshop 合成。用客户原片保留主体，独立准备新增素材，再按修图、调色、环境、前后物件、阴影和文字的实际编辑顺序制作 PSD。交付前复开检查独显、关层、移位、蒙版与内嵌来源。

- 使用示例　`$goff-image 保留原照中的建筑，清理杂物，更换地面。地面和花草要能分别隐藏。`
- 默认交付完整独立 PNG 素材包、分层 PSD 和从重开工程导出的无水印高清 JPG。
- 严格像素一致率要求至少 **99%**。还原用原始成图，有意改稿用独立确认的目标。未确定目标时只能报告同版存盘复现率。每张图实测，未达标或图层不能独立编辑时须标为待修。
- 查看[制作顺序](skills/goff-image/references/photoshop-workflow.md)、[Photoshop 装配](skills/goff-image/references/assembly.md)与[验收方法](skills/goff-image/references/release-audit.md)。本地原生工程需要 Photoshop，检查脚本使用 Python 3 和 Pillow，部分修边工具另需 NumPy。

## 思考方式

- `$goff-think-1` · 第一性原理
- `$goff-think-2` · 先问再做
- `$goff-think-3` · 跨领域借鉴
- `$goff-think-4` · 反方检验

用 `$goff-skill 1+4` 组合使用。打开菜单后也可以说“看第 3 条原文”。

## 安装

只安装图像技能

```sh
npx -y skills add Goff-code/goff-skills -a codex -g -s goff-image -y
```

安装整套技能

```sh
npx -y skills add Goff-code/goff-skills -a codex -g -s goff-skill -s goff-think-1 -s goff-think-2 -s goff-think-3 -s goff-think-4 -s goff-image -y
```

升级已有安装时同步更新总菜单。若本机仍有旧的分档入口，先备份自定义内容，把旧目录移出技能扫描路径，再刷新技能列表。图像制作只需调用 `$goff-image`。
