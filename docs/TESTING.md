# 测试记录

开发机实测环境：Steam 客户端 `15.10.0.13533378`（亚服），Windows 11，CPython 3.12 桌面端，
游戏内脚本用客户端自带的 Python 2.7。所有路径在仓库里已脱敏。

## 1. 游戏侧真的被加载了

安装后由 Steam 启动客户端（用回放进去的），`profile/python.log`：

```
[ModsAPI] 'PnFModsLoader.py' was found at: <游戏>\bin\13533378\bin64/../res_mods/PnFMods
[ModsAPI] 1 mods found, loading...
[ModsAPI] Find API version: API_v1.0
[ModsAPI] [RainLove] loaded
[ModsAPI] [ModsAPI_v1.0] Loading mods completed (1/1)
```

注意客户端打印的是 `bin64/../res_mods`，也就是**装到 `bin\<构建号>\res_mods`，不是游戏根目录的 `res_mods`**。
这是最容易踩的坑。

## 2. 阵容判定

真实回放：进入战斗后 `signal.txt` 从 `0 loaded END` 变成 `1 armed END`——说明读到了己方存活队友。

## 3. 无游戏自测（`selftest.bat`）

用假的事件/阵容 API 跑**正式那份 `mod/Main.py`**，再让真正的 `watcher/player.py` 读信号：

```
PASS solo, bot ally, missing snapshot, latch, result, reset
PASS stale heartbeat stops playback
PASS listen-now flag never sticks
PASS audio loop length=3496ms wrapped_position=886ms
```

覆盖：单人无队友不响、机器人队友计入、名单暂时缺员不判定、触发后 latch、
战斗结束停播、下一局复位、信号中断停播、试听标记不会永久生效、曲尾回绕。

## 4. 安装 / 卸载（在假游戏目录上跑）

用一个只有 `bin/<构建号>/{bin64,res}` 的假游戏根目录验证新一代自动检测代码：

```
PASS clean start: res_mods absent
PASS Main.py installed
PASS loader marker created
PASS startup entry
PASS watcher alive
PASS listen plays
PASS off stops
PASS mod dir removed
PASS res_mods removed because we created it
PASS startup entry removed
```

## 5. 真实试听

桌面双击 `listen.bat`，日志 `PLAY mode=playing repeat=on source=force`，持续 40 秒以上不中断；
`off.bat` 后 `STOP`。曲长 124.6 秒的真人 MP3 从尾部 0.6 秒处启动，位置回绕到 0.8 秒仍在 playing。

## 未覆盖

- 各战斗模式逐一的真实"全灭"瞬间（随机/排位/联合作战/剧情/训练房）——逻辑共用一套，但没有每模式打一局。
- 客户端大版本更新后的 ModsAPI 兼容性。