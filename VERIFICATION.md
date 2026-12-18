# 本地独立还原及实测

## 文件完整性

[10 个独立 ZIP](release.json) 合计 20,513,099,358 字节。单包均小于 2 GiB。在全新目录运行 [restore.py](restore.py) 后得到 4,388 个文件，共 20,514,316,389 字节。校验覆盖 ZIP、路径、清单本身及所有载荷文件。见 [还原日志](restore.log)。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| North_Channel.mp4 | 141,801,631 | `15e0d117bd2226955ce511714955d70bd45f911eaeef1586814337b62b0b3c3a` |
| manifest.json | 939,996 | `eda503535bdce3c65c0fa39b6dba85610dd4731420558ceffb8c6fe192fedad0` |
| AB_Continuous.mp4 | 62,451,928 | `89ceb6a4cc8c9a9d356ad70b8f03139553c1cbf370a5b2d1fa54f61cf8940bbb` |

## 图像、视频和场景

- [FFprobe 结果](ffprobe.log) 和 [解码检查](validate.log) 核对主片为单路 H.264，1920 × 1080，24 fps，384 帧，16.000 秒。检查了 384 张 RGB16 PNG、两套各 384 张密度索引、主片及预览与逐帧缩略图的差异。
- [4.2.23 核验](verify42.log) 和 [4.0.2 核验](verify40.log) 读取还原目录的主工程、A 副本、B 和剪辑，检查依赖、孤立数据、相对路径、镜头运动、缓存与图片次序。使用 [verify_package.py](BB2678_StoneJetty_ObliqueSwell/scripts/verify_package.py) 复核。
- [逐帧网格回读](BB2678_StoneJetty_ObliqueSwell/03_cache/analysis/logs/mesh_metrics.log) 包含 768 次网格及泡沫密度摘要匹配。独立解压后用 4.2.23 [冷启动并重渲](reopen.log)，再以 [RGB48 像素差](compare.log) 比较 A 的 F146、B 的 F296 以及剪辑的首、中、尾三帧。
- 较旧的 4.0.2 会报告新版文件和界面区域警告。另用其 CPU [渲染实测](BB2678_StoneJetty_ObliqueSwell/03_cache/analysis/logs/test40c.log)，剪辑三帧的每通道最大绝对误差为 1 个 16 位色阶，场景 F146 折算到 8 位后的平均绝对误差约为 6.86。详见[跨版本检查](BB2678_StoneJetty_ObliqueSwell/03_cache/analysis/logs/compat_compare.log)。推荐使用 4.2.23 编辑，未逐一测试所有中间版本。
- 退出时部分 Blender 进程报告少量内存未释放，日志中已保留。两套缓存、输出文件和网格摘要均另行核对。

## 物理指标的解释

迎浪区在 F149 的液面网格最高点 A 比 B 高 1.121 m。后段原测区全深南北同时向内的帧数为 A 组 13/33、B 组 0/33。内部持续性和路径差阈值均未通过，请结合[测量口径](BB2678_StoneJetty_ObliqueSwell/03_cache/README.md)和[结果边界](BB2678_StoneJetty_ObliqueSwell/DELIVERY.md)判断。此记录只涵盖本地实测，未将平台预检或买方验收计入。
