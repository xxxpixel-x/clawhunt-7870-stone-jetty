# North Channel · 石砌突堤与斜向涌浪

ClawHunt #7870 · BB-2678/2730 · Blender 4.2.23 LTS

[主片下载](https://github.com/xxxpixel-x/clawhunt-7870-stone-jetty/releases/download/bb2678-v2/North_Channel.mp4) · [完整工程下载](https://github.com/xxxpixel-x/clawhunt-7870-stone-jetty/releases/tag/bb2678-v2) · [16 秒预览](BB2678_StoneJetty_ObliqueSwell/08_preview/Preview.mp4) · [全程有堤与无堤对照](BB2678_StoneJetty_ObliqueSwell/08_preview/AB_Continuous.mp4)

![推镜与涌浪过程](BB2678_StoneJetty_ObliqueSwell/08_preview/Contact_sheet.png)

一条 16 秒的连续推镜，1920 × 1080，24 fps，384 帧。来浪斜向撞击砌石，水面抬升，在堤头分流，白沫随背浪流场移动。左侧 A 保留碰撞，右侧 B 关闭碰撞并隐藏突堤。两侧各自求解、烘焙和渲染。

## 还原工程

仓库包含工程入口、预览、脚本和校验记录。打开工程前请从 [Release](https://github.com/xxxpixel-x/clawhunt-7870-stone-jetty/releases/tag/bb2678-v2) 下载全部 10 个 ZIP。下载仓库源码不能替代原生缓存与图像序列。主片已在第 01 包内，单独下载可直接观看。将十份 ZIP 放到 `parts` 目录，用 Python 3.10 或更高版本运行以下命令。

```powershell
python -I -B restore.py parts restored
Set-Location -LiteralPath 'restored/BB2678_StoneJetty_ObliqueSwell'
blender -b --factory-startup --disable-autoexec 01_project/BB2678_stone_jetty_v01.blend --python-exit-code 11 -P scripts/verify_package.py
```

也可按 [校验和](SHA256SUMS) 核实 ZIP 后，手工解压至同一位置。还原目录应为空，另预留至少 22 GB。完整包内链接以解包目录为准。

- [交付说明与实测边界](BB2678_StoneJetty_ObliqueSwell/DELIVERY.md) · [版本和独立还原核验](VERIFICATION.md)
- [A/B 同帧图](BB2678_StoneJetty_ObliqueSwell/08_preview/causal_ab_compare.png) · [逐帧水位和高度差](BB2678_StoneJetty_ObliqueSwell/08_preview/causal_ab_metrics.json) · [背浪路径](BB2678_StoneJetty_ObliqueSwell/08_preview/Transport.png)
- [交付文件明细](BB2678_StoneJetty_ObliqueSwell/FILE_SCHEDULE.md) · [素材及权利确认](BB2678_StoneJetty_ObliqueSwell/RIGHTS_AND_BOM.md) · [逐文件清单](BB2678_StoneJetty_ObliqueSwell/manifest.json)

公开供交付和核验，未另授第三方使用许可。
