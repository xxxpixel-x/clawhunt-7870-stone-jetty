# 工程核验与重建

从全部 10 个 ZIP 合并出的 `BB2678_StoneJetty_ObliqueSwell` 目录开始。在 PowerShell 中将 `blender` 指向 Blender 4.2.23 LTS。文件名含空格时用引号。仅回放工程不需要插件或额外脚本。

## 先核验原交付目录

```powershell
blender -b --factory-startup --disable-autoexec 01_project/BB2678_stone_jetty_v01.blend --python-exit-code 11 -P scripts/verify_package.py
```

脚本仅在后台进程中打开工程，报告缺失文件，检查相对依赖、孤立数据、镜头、堤体开关、各侧 384 组原生文件、逐帧图像头和剪辑次序，抽查 8 个时点的两侧网格和密度，并核对清单内每个文件的 SHA-256。看到 `VERIFIED_PACKAGE` 才算成功。清单外层校验由仓库的 `restore.py` 和 `release.json` 提供。先验证再编辑，额外文件也会造成清单覆盖检查失败。

另可用 Python 3.12、NumPy、Pillow 和 PATH 中的 FFmpeg、FFprobe 运行媒体检查。重复渲染要求已配置的 Cycles OptiX 设备。输出路径应放在交付目录以外并事先留空。

```powershell
python -I -B 05_edit/tools/validate.py .
New-Item -ItemType Directory -Path ../proof42
blender -b --factory-startup --disable-autoexec --python-exit-code 11 -P 05_edit/tools/reopen.py -- . ../proof42
blender -b --factory-startup --disable-autoexec --python-exit-code 11 -P 05_edit/tools/metrics.py -- . ../proof42/metrics.json
```

重渲脚本抽查 A、B 各七帧，导出剪辑的第 1、192、384 帧和场景 A 的第 146 帧、B 的第 296 帧。另一个脚本读取两套工程全部 768 帧的求值网格，按同一迎浪测区输出高程和同帧差值。转码脚本直接读取 16 位 PNG，主片采用 libx264 CRF 14，预览为 CRF 25。若只需重新编码，将 `04_render` 复制到新的工作目录，再执行 `python -I -B 05_edit/encode.py 新工作目录`。

## 在副本中重新求解

用单独工作目录保存下列重建结果。先将 `05_edit/tools` 整个文件夹复制到新目录，保留 `05_edit/tools` 两层结构，并在这个新目录执行以下命令。不要在验收原件中运行烘焙。示例为 Windows，标注脚本调用系统 Segoe UI 与 Consolas 字体。模型与材质不依赖这两种字体。

```powershell
$env:BLENDER = (Get-Command blender).Source
$tools = '05_edit/tools'
$run = 'scratch/production/r42'
$destination = 'rebuild'
python -I -B "$tools/run.py" bake r42
python -I -B "$tools/stage.py" stage r42 $destination AB
python -I -B "$tools/stage.py" project r42 $destination AB
python -I -B "$tools/stage.py" check r42 $destination inspect
python -I -B "$tools/stage.py" render r42 $destination AB production
blender -b --factory-startup --disable-autoexec --python-exit-code 11 -P "$tools/edit.py" -- $destination
python -I -B "$tools/encode.py" $destination
blender -b --factory-startup --disable-autoexec --python-exit-code 11 -P "$tools/field_maps.py" -- $run
python -I -B "$tools/boards.py" $run $destination contact compare full clips field
python -I -B "$tools/routes.py" $run $destination
Copy-Item -LiteralPath "$run/scan" -Destination "$destination/03_cache/analysis" -Recurse
blender -b --factory-startup --disable-autoexec --python-exit-code 11 -P "$tools/metrics.py" -- $destination "$destination/08_preview/causal_ab_metrics.json"
blender -b --factory-startup --disable-autoexec --python-exit-code 11 -P "$tools/foam_review.py" -- $destination "$run/foam_control"
Copy-Item -LiteralPath "$run/foam_control/camera.json" -Destination "$destination/03_cache/analysis/A/foam_projection.json"
python -I -B "$tools/foam_compare.py" $destination "$run/foam_control"
python -I -B "$tools/foam_motion.py" $destination
python -I -B "$tools/validate.py" $destination
```

重建输出的 A 工程和成片名称为 `A_North_Channel.blend` 和 `North_Channel.mp4`。交付目录另有约定文件名的等字节副本。`run.py` 从配置 `r42.json` 进行两次独立求解和网格分析。`stage.py` 复制原生缓存，生成密度索引、场景和图像。B 组全尺寸渲染临时放在 `scratch/production/r42/control`。不得混用两组文件。不同的机器、构建、线程调度和渲染设备会改变数值结果，新的烘焙须配套重建密度图和测量数据。
