# RainLove · 战舰世界「队友全灭」自定义 BGM

> 战斗中，**己方队友全部阵亡的那一刻**，开始循环播放你自己指定的那首歌，一直响到这局结束。

我给自己的《战舰世界》做了这么个小玩意：队友一个不剩的时候放《雨爱》DJ 版，打完自动停。
游戏里脚本没法直接放音频，所以它拆成了两半：**游戏内脚本只判定、只写状态文件**，**桌面上的小播放器负责真的出声**。

只在 Windows 上能用（用 MCI 放音），已实测客户端 `15.10.0.13533378`（Steam 亚服）。

## 它是怎么工作的

```
游戏进程 (Python 2.7, ModsAPI v1.0)          桌面进程 (Python 3)
┌──────────────────────────────┐            ┌───────────────────────────┐
│ mod/Main.py → res_mods\...   │  signal.txt │ watcher/player.py          │
│ 每秒读一次己方阵容 ─────────────┼───────────▶│ 每 0.4 秒读一次该文件       │
│ 全部阵亡 → 写 "N play END"    │  (文件轮询)  │ play → MCI 循环播放        │
│ 战斗结束 → 写 "N ended END"   │            │ ended/过期 → 停            │
└──────────────────────────────┘            └───────────────────────────┘
```

为什么不直接放音：客户端里没有可用的音频接口给 mod 用，硬塞播放器进游戏进程又容易崩。
文件信号是最脏但最稳的桥：**游戏崩了信号就停更新，播放器 3 秒内自动停**，不会出现音乐响一晚上的事。

## 判定规则（重要）

- 只看**己方队伍里除你以外还剩几个活的**。PvE 的机器人队友也算队友，和真人同一套计数。
- 必须先**见过队友活着**（`armed`）才允许触发。所以单人模式（没队友）永远不响——没有队友就谈不上"队友全灭"。
- 你自己死没死不影响：你先死、队友也全灭，照样响。
- 阵容数据不完整 / 读不到时**不判定**，绝不因为缺数据误触发。
- 战斗结束、退回港口、战斗异常退出 → 立刻停并复位，下一局重新判定。

## 安装

1. 装 Python 3（安装时勾上 *Add python.exe to PATH*）——**只给桌面播放器用**，游戏里那半用的是客户端自带的 Python 2.7。
2. 双击 `install.bat`。
   - 第一次运行会生成 `config.ini` 并停下，让你填音频路径（见下）。
   - 改好再双击一次 `install.bat`：它会自动从 Steam 库找到游戏，把 mod 复制到最新的构建目录，起一个无窗口播放器，并注册开机自启。
3. 正常从 Steam 开游戏。客户端日志 `profile\python.log` 里应出现：

```
[ModsAPI] [RainLove] loaded
[ModsAPI] [ModsAPI_v1.0] Loading mods completed (1/1)
```

## 配置 `config.ini`

```ini
[audio]
track = D:\Music\my-song.mp3   ; 你自己的音频，仓库不附带任何音乐
volume = 550                   ; 0-1000

[game]
dir =                          ; 可选：游戏根目录（含 bin\ 的那层）。留空则自动检测
```

改完配置**重跑一次 `install.bat`**（卸载再装）生效——播放器在启动时读配置。

## 试听 / 停止 / 自测

| 文件 | 作用 |
|---|---|
| `listen.bat` | 不进游戏直接试听：循环约 150 秒（够听完整首＋听到回绕）后自动停；播放器没在跑会自动拉起来 |
| `off.bat` | 立刻停 |
| `selftest.bat` | 用假阵容跑一遍正式 `Main.py`，检查触发、latch、战斗结束停播、断信号停播、曲尾回绕 |

`selftest.bat` 不需要游戏，输出全是 `PASS` 就是好的。

## 卸载

双击 `uninstall.bat`：停播放器、删 mod 文件、删开机自启项、清理空目录。
如果你手改过游戏里那份 `Main.py`，卸载前会自动备份到项目根目录。

## 游戏更新了怎么办

游戏每次大更会换构建号目录（`bin\<数字>\`），mod 得重新装到新目录里：
**先 `uninstall.bat`，再 `install.bat`**。检测逻辑永远选编号最大的那个完整构建。

## 排查

1. `profile\python.log` 里有没有 `[RainLove] loaded`？没有 → mod 没被加载，看是不是装错了构建目录。
2. 游戏侧状态文件 `res_mods\PnFMods\RainLove\signal.txt`，内容形如 `3 play END`：
   `waiting`（还没拿到可用阵容）→ `armed`（见过活队友）→ `play`（该响了）→ `ended`（结束）。
3. `signal.txt` 说 `play` 但没声音 → 看项目里的 `watcher.log` 里 MCI 报错，多半是音频路径不对或系统输出设备不对；先用 `listen.bat` 验证音频本身能播。
4. 响个不停 → 看 `signal.txt` 时间戳是否还在刷新；停了却还在响是 bug，提 issue 带上 `watcher.log`。

## 兼容性 / 已知限制

- Windows only（MCI + `msvcrt` 文件锁 + 注册表自启）。
- 只测过 `15.10.0.13533378`。客户端 ModsAPI 变动、或者哪天把 `PnFMods` 这套入口砍了，这 mod 就失效。
- 用的是 ModsAPI 公开接口（`battle` / `events` / `utils` / `callbacks`），**不读内存、不注入、不改游戏文件**——只往 `res_mods` 里丢自己的东西。
- `PnFModsLoader.py` 这个空文件是客户端的加载标记；已经有别的 mod 在用它会保留，不会覆盖。
- 各模式（随机/排位/联合作战/剧情/训练房）走的是同一套阵容逻辑，但我只在部分模式实战验证过。

## 项目结构

```
mod/Main.py            游戏内脚本（Python 2.7，ModsAPI v1.0）
watcher/player.py      桌面播放器（Python 3，MCI 循环，无窗口）
setup_mod.py           安装/卸载：找游戏、写 res_mods、注册自启、管进程
selftest.py            无游戏自测
config.example.ini     配置模板（config.ini 不进版本库）
*.bat                  双击入口
```

## 版权

代码 MIT。**仓库不包含任何音乐**——音频你自己准备、自己承担版权。仓库里所有截图/日志/路径都是脱敏后的占位。

---

### English

A tiny World of Warships mod: while a battle is running, once **every teammate of yours is dead**, it loops an audio track of your choice until the battle ends. No memory reading, no injection, no game file edits — only files inside `bin\<build>\res_mods`.

The in-game half (Python 2.7, ModsAPI v1.0) can't play audio, so it writes a one-line state file once a second. A standalone Python 3 watcher polls that file and drives Windows MCI. If the game crashes the file goes stale and playback stops within ~3 seconds.

Install: Python 3 → `install.bat` (fill `config.ini` on first run) → `install.bat` again → play. `listen.bat` / `off.bat` test it without the game, `selftest.bat` runs the real mod against a synthetic roster. Uninstall: `uninstall.bat`. Windows only, tested on client `15.10.0.13533378`. Bring your own audio; no music is bundled.

MIT licensed.