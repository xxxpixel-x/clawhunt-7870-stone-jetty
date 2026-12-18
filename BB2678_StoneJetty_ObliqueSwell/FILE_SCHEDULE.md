# 交付文件明细附件 · North Channel

ClawHunt #7870 · BB-2678/2730 · 石砌突堤与斜向涌浪 · 镜头 01

本附件标识交付物及其技术范围。逐文件明细以同目录 [manifest.json](manifest.json) 中的相对路径、长度和 SHA-256 为准。清单本身的摘要另列在发行索引中。授权依据见 [来源与权利确认](RIGHTS_AND_BOM.md)。

| 交付物 | 核对位置 | 范围 |
| --- | --- | --- |
| 正式工程与对照工程 | [A 有堤](01_project/BB2678_stone_jetty_v01.blend)、[B 关闭堤体碰撞](01_project/B_North_Channel.blend) | Blender 4.2.23 LTS，模型、相机、材质、波板动画与流体设置可编辑 |
| 资源 | `02_assets/Density_A`、`02_assets/Density_B`、`02_assets/Masonry_contact.npz` | 本镜头产生的逐帧泡沫密度与砌石接触数据 |
| 两组独立原生缓存 | `03_cache/A`、`03_cache/B` | 每组 384 帧，均含配置、流体、网格及粒子 |
| 模拟及渲染记录 | [缓存说明](03_cache/README.md)、[测量结果](03_cache/analysis/scorecard.json)、[逐帧记录](03_cache/analysis/renders.csv) | 碰撞开关、求解输入、速度场、路径与渲染日志 |
| 镜头 01 母版 | `04_render/shot_01/jetty_0001.png` 至 `jetty_0384.png` | F1–384 连续 PNG，1920 × 1080，RGB 每通道 16 位 |
| 剪辑与重建 | [VSE 时间线](05_edit/North_Channel_Edit.blend)、[操作说明](05_edit/README.md) | 一条图像序列轨道，含重建、编码与检查脚本 |
| 音频 | [无音轨声明](06_audio/README.md) | 原作无音乐、配音和音效 |
| 最终成片 | `07_output/BB2678_final_16s_24fps.mp4` | 16.000 秒，24 fps，384 帧，H.264，BT.709 |
| 验收预览 | [小样](08_preview/Preview.mp4)、[首中尾联系表](08_preview/Contact_sheet.png)、[同帧核对图](08_preview/Same_frame_AB.jpg)、[连续对照](08_preview/AB_Continuous.mp4) | 小样、图表与对照落实到同一镜头帧号。预览和对照不计入成片时长 |
| 制作来源和权属 | [来源及 BOM](RIGHTS_AND_BOM.md)、[分镜](shotlist.csv)、[交付说明](DELIVERY.md) | 含依赖、来源、证据范围和已知局限 |


## 入口与核验

`A_North_Channel.blend` 与 `BB2678_stone_jetty_v01.blend` 是同一工程的逐字节副本。`North_Channel.mp4` 与 `BB2678_final_16s_24fps.mp4` 也逐字节相同，按一条 16 秒成片计。`08_preview/B_checks` 提供 15 张无堤原分辨率核对帧，完整 B 组由原生缓存和 384 帧同步对照片提供。`08_preview/Density_off` 提供两张关闭表面泡沫密度的控制帧。`scripts/verify_package.py` 核对依赖、序列、缓存和清单。详见[同帧对照图](08_preview/causal_ab_compare.png)与[逐帧水位数据](08_preview/causal_ab_metrics.json)。
