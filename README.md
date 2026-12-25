# Air724UG 自动换水

[WaterAE V4.0 单盘版](mechanical/TWO_MM.md) 的背板、侧壁、上盖和盖沿均为 2 mm。X2D 普通 PETG 切片预计整套约 5 小时 6 分，复用 V3.8 或 V3.9 线板时约 4 小时 42 分。

[WaterAE V3.9 单盘加强版](mechanical/REINFORCED.md) 将背板、上盖和侧壁加厚至 1.32 mm，保留 V3.8 接口和挂耳孔位。X2D 普通 PETG 切片预计整套 3 小时 47 分，复用 V3.8 线板时约 3 小时 27 分。

[WaterAE V3.8 Lite 单盘版](mechanical/SINGLE.md) 将三件平放在 X2D 的同一张打印板上，普通 PETG 切片预计 2 小时 55 分，约 102.7 g。完整背板和线板保留，挂耳改到左右，孔距调整为 214 × 80 mm。

[WaterAE V3.7 Lite 一体背板版](mechanical/LITE.md) 在 X2D 上使用普通 PETG，切片预计两盘共 3 小时 14 分。下板自带 0.76 mm 连续背板，V3.6 的上盖与线板可直接沿用。

[WaterAE V3.5 外壳与试装说明](mechanical/README.md) 对应下板、上板、线板三件。V1 排水阀为 6 V，V2 补水阀为 3 V，均用 XH2.54 2P。下板的 ABC 带耳磁吸座按约 19 mm 孔距设计，提供独立试片。

> 2026-10-03：自动挡的 **一键换水** 和 **按目标水位** 增加异常暂停与恢复续行。通信恢复后确认双路关闭和稳定心跳，仅对通信FAULT进行受控复位，再从保守剩余预算继续；服务重启保留新任务检查点。**系统关断与人工STOP分开记录，只有明确针对当前任务的人工停止才取消任务**；轮间、阶段及保护关断走系统流程，真实故障等待人工处理。网页启动和停止使用独立按钮，历史缺来源时显示未记录。水位不确定不会被恢复过程清除，详情见 [自动挡异常恢复](docs/automatic-recovery.md)。生产固件保持 **0.8.2**，无需刷板。
>
> 一键换水正常先冲水到估算0%，确认关闭并等待2秒后补水到100%；自动与手动作业每轮最多60秒，确认关闭后间隔2秒续轮。手动两路可同时运行，到估算水位边界或冻结校准用时上限时停止，断联后不自动续开。开始新作业仍需要可信水位校准，三种作业互斥。

`water_auto_exchange 0.8.2` 默认采用手动模式：FILL开启补水，DRAIN开启冲水（排水），STOP关闭。两路可同时开启；服务端从开启授权开始独立计时，补水180秒、排水300秒，重复ON和另一条开关不延期。任一路达到软上限时服务端要求全部关断并回到待机，可以直接再次开启，无需复位；未确认关断则终止会话，让固件失联保护生效。USB本地控制及自动液位模式仍保留板端180/300秒保护，避免离线调试无限开启。

上电待机，立即打印状态，之后每 5 秒打印一次。USB 支持 `STATUS`、`START`、`FILL`、`DRAIN`、`FILL_OFF`、`DRAIN_OFF`、`STOP`、`RESET`。已实现输入防抖、独立开关计时、阶段超时、故障锁存及可选超高水位输入。当前由手动命令开启/关闭对应输出，尚未设置定时计划。

**生产实板为0.8.2，本轮Web功能无需更新固件。** 补水DO2/GPIO23、排水出纸口/GPIO5，关断仍为写LOW后pins.close。WSS远程控制必须与支持软上限的服务端完成能力确认；失联保护由控制器独立计时，不被网络收发等待延长。板端不重放旧命令，自动挡恢复由服务端完成新会话检查后授权新命令。手动模式不要求传感器。

## 配置与使用

完整流程、接线条件、故障解释见 [自动换水说明](docs/water-control.md)。

- [water_config.lua](src/water_config.lua)：补水GPIO23、排水GPIO5，均采用off_mode="release"；液位输入默认不启用。
- [water_cycle.lua](src/water_cycle.lua)：不依赖硬件的换水状态机。
- [water_control.lua](src/water_control.lua)：旧版 LuatOS-Air GPIO、采样、定时和故障清理。
- [water_usb.lua](src/water_usb.lua)、[main.lua](src/main.lua)：USB 命令、启动与每 5 秒状态日志。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\water-command.ps1 -Port COM4 -Command STATUS
```

| 命令 | 行为 |
| --- | --- |
| `START` | 手动模式拒绝；自动液位模式可启动完整换水 |
| `FILL` | 手动模式开启补水，STOP关闭或超时停止 |
| `DRAIN` | 手动模式开启冲水（排水），STOP关闭或超时停止 |
| `FILL_OFF` | 只关闭补水，放水保持原状态 |
| `DRAIN_OFF` | 只关闭放水，补水保持原状态 |
| `STOP` | 尝试关断进排水；已锁存的故障继续保留 |
| `RESET` | 原因解除、输入稳定后清除故障，回到待机 |

软件输出记录不能代替电压或流量反馈。`outputs_known=0` 表示未初始化或输出写入结果不确定。液位板的一路继电器也不能报告连续水深，不能仅凭无补水请求断定水已到高位。

## 下载

已投入生产的0.8.2继续使用，更新网页与服务端即可获得本轮功能。源码与生成包已恢复至已发布的0.8.2，以下下载说明供恢复或重新准备同版本时使用。

在 LuaTools `water-online-0.8.2` 项目中保留 `LuatOS-Air_V4035_RDA8910_TTS_NOLVGL_FLOAT` CORE 和默认 LuaTask V2.4.4 库。项目配置已改为下载包清单中的 8 个 Lua 文件和 1 个 CA 证书；若界面仍显示旧清单，重新载入项目核对后，由用户点击“下载脚本”：

```text
build/firmware/main.lua
build/firmware/water_config.lua
build/firmware/water_cycle.lua
build/firmware/water_control.lua
build/firmware/water_usb.lua
build/firmware/water_network.lua
build/firmware/water_network_config.lua
build/firmware/water_ws_transport.lua
build/firmware/water-ca.crt
```

4G 上板使用同一生成目录中的整包文件，操作步骤见 [Web 与 4G 接入](docs/web-console.md)，避免把已含密钥的配置提交到 src。

下载后通过 `STATUS` 确认 `project=water_auto_exchange version=0.8.2`。默认应为 `state=IDLE reason=ready ready=1 outputs_known=1 control_mode=manual`、两路输出为0（字段顺序可不同）。旧 `motor-command.ps1` 和 `gpio-probe.ps1` 用于历史诊断，不操作新版。

## 本地验证

本地验证覆盖独立5秒失联关断、网络发送等待、有效心跳续期、服务端180/300秒软上限、重复ON不延期、超时全关后直接重开、真实故障保留锁存。网页按设备能力展示保护倒计时，水位与水量估算独立显示。Web多轮作业及0.8.2心跳估算使用本地模拟设备协议测试，不替代真实水流验收。

## 硬件依据与记录

[GK21 六处实测电压与接口定位图](docs/gk21-voltage-map.md) 记录了 2026-12-23 实板照片的读数。右上两个电源座的方向待核，出纸电机口的 6 V 与 DRAIN 泵的 12 V 分开记录。

板卡为工科物联 `GK21-SPTM_rev0.3`，模组 `Air724UG-NFM`，使用旧版 LuatOS-Air / Lua 5.1 FLOAT API。运行态曾枚举 COM3/4/5/6，其中 COM4 为应用 USB 端口；端口可能随连接变化。

| GPIO / 模块物理脚 | 用户已报告的观察 | 仍需确认 |
| --- | --- | --- |
| 5 / 49 | HIGH 时出纸端约 6.1V；用户补充切换GPIO后无电压 | 配置为排水；关断用LOW后release，新版实物操作待验证 |
| 12 / 53 | HIGH 阶段对应板上灯 | 0.8.2工作常亮，在线待机随心跳短闪，离线网络闪烁；保持生产固件行为 |
| 23 / 8 | DO2 HIGH/LOW 均约 12V，STOP/切换后近 0V | 配置为补水；关断用LOW后release，不据此声称单独LOW有效 |

两路已按用户确认的用途和完整关断流程配置；运行就绪不等于实际水流验证。液位板反馈必须是已确认隔离且不带外来电压的触点，或匹配 1.8V 的隔离接口；不能把探针或 12V 直接接 GPIO。具体约束见自动换水说明。

历史诊断源码与测试保留，不在新版启动路径中。快速接续见 [项目记忆](MEMORY.md)，完整记录见 [AGENTS.md](AGENTS.md)、[连接与诊断历史](docs/diagnostic-history.md)、[板级控制分析](docs/board-control-analysis.md)。

## 六针 LED 接口、显示屏供电与纸巾余量 3V 测试

**[定位图 E 点](docs/gk21-voltage-map.md)的六针 LED 口标为常驻约 4 V。** 最外两针间从上电起空载约 3.9 V，历次测试未观察到通断。停止排查，不用作可控电源。

[独立测试脚本 1.6.0](diagnostics/led/main.lua) 默认 `BASE` 每 3 秒读取模组主供电 VBAT，不驱动测试引脚或切换电压域。COM14 连续 6 次上报 4019 mV，采样后已发送 `STOP`。该数值只针对模组输入，无法据此确认六针口与 VBAT 直连。

### 1.5.0 分组排查记录

`FIND` 模式仅在空载测试板上使用，只接电源和 USB。每次驱动一脚，每组 12 秒，三组共 36 秒，自动循环。跳过补排水 GPIO23、5 和板载灯 GPIO12。

| 组号 | 前 6 秒 | 后 6 秒 | 每脚的两个 3 秒阶段 |
| --- | --- | --- | --- |
| 1/3 | GPIO20 | GPIO21 | HIGH → LOW |
| 2/3 | GPIO14 | GPIO15 | HIGH → RELEASED |
| 3/3 | GPIO26 | GPIO25 | HIGH → RELEASED |

第 1 组补测本次六针口排查尚未覆盖的两个脚。按[合宙引脚表](https://docs.openluat.com/air724ug/product/file/Air724UG_%E7%A1%AC%E4%BB%B6%E8%AE%BE%E8%AE%A1%E6%89%8B%E5%86%8C_V3.7.pdf#page=12)，物理脚 3、4 与 UART2 复用。启动先关闭物理 UART2，保留 USB 用户口。第 2、3 组按照片中模组下缘物理脚 29–32 附近的走线选取，过孔后的连接尚未核实。`RELEASED` 表示拉低后立即释放引脚并等待 3 秒，日志保留该脚编号。第 3 组期间共享电源 VMMC 保持开启，离组关闭，“纸巾余量”旁 3V 可能同步变化。

### 屏幕供电与背光

1.4.0 的 `LCD` 联动测试在六针口未观察到效果。发送 `LCD AUTO` 可以复测。先开启 VLCD，再将 RGB_IB0 背光设为最低非零档，关闭时顺序相反。若底层缺少独立的背光控制编号，禁用 `LCD` 和 `IB0` 命令，仍可单测 `VLCD`。测试不初始化屏幕或发送显示数据。

```lua
pmd.ldoset(2, pmd.LDO_VLCD)         -- 开屏幕供电，标称约 1.83 V
pmd.ldoset(1, pmd.LDO_VBACKLIGHT_R) -- 开 RGB_IB0 背光
-- 保持 3 秒
pmd.ldoset(0, pmd.LDO_VBACKLIGHT_R) -- 关背光
pmd.ldoset(0, pmd.LDO_VLCD)         -- 关屏幕供电，保持 3 秒后重复
```

[合宙 Air724UG 硬件设计手册第 42–43 页](https://docs.openluat.com/air724ug/product/file/Air724UG_%E7%A1%AC%E4%BB%B6%E8%AE%BE%E8%AE%A1%E6%89%8B%E5%86%8C_V3.7.pdf#page=42) 的背光示例使用 RGB_IB0 控制电流，正端可常接 VBAT。日志中的 `phase` 表示软件操作，不能据此确定插座电压或带载能力。

1.3.0 只切换 VMMC 时，用户空载实测“纸巾余量”旁的测点在约 3V 和 0V 间切换，跨六针“LED接口”最外侧两针始终约 3.9V。用 `VMMC AUTO` 可复测。

```lua
pmd.ldoset(13, pmd.LDO_VMMC) -- 开启，标称 3.054 V
pmd.ldoset(0, pmd.LDO_VMMC)  -- 关闭
```

### USB 用户口命令

命令以换行结尾，重启后恢复 `BASE` 采样。

| 命令 | 作用 |
| --- | --- |
| `STATUS` | 查询模式、阶段和循环次数 |
| `BASE` | 退出驱动测试，每 3 秒读取一次模组 VBAT |
| `FIND` | 从 GPIO20 开始三组循环 |
| `LCD AUTO` | 同时测试屏幕供电和背光，开 3 秒、关 3 秒 |
| `VLCD AUTO` / `IB0 AUTO` / `VMMC AUTO` | 仅循环测试指定一路，开 3 秒、关 3 秒 |
| 将 `AUTO` 换成 `ON` 或 `OFF` | 保持指定模式开启或关闭，停止自动计时 |
| `SCAN` | 切换到下表的五组扫描 |
| `PIN 24` | 仅测试指定 GPIO，高低各 3 秒，限 FIND 或 SCAN 表中的编号 |
| `STOP` | 停止测试，释放活动引脚并关闭测试供电，重启后才可再次运行 |

### 早期排查与可选 GPIO 扫描

现场用 1.0.0 切换 GPIO12 时，板载灯亮灭正常，万用表跨外接 LED 插座最外侧两针测得亮、灭时都约 3.7 V。

1.1.0 扫描 GPIO9、10、11、17、15、14、19、18、13、22，现场反馈插座电压未见变化。下一批跳过这些脚、板载灯 GPIO12 和补排水 GPIO23、5。

1.2.0 的默认扫描在 1.3.0 中改为发送 `SCAN` 后启动。依次对每个候选脚输出高电平 3 秒、低电平 3 秒，释放后再换脚。每组 12 秒，5 组共 60 秒。

| 日志组号 | 前 6 秒 | 后 6 秒 |
| --- | --- | --- |
| 1/5 | GPIO0 | GPIO1 |
| 2/5 | GPIO2 | GPIO3 |
| 3/5 | GPIO4 | GPIO24 |
| 4/5 | GPIO25 | GPIO26 |
| 5/5 | GPIO27 | GPIO28 |

GPIO0–4 使用 VLCD 档位 2，GPIO24–28 使用 VMMC 档位 13。按 [合宙 GPIO 说明](https://docs.openluat.com/luatos_air/pins/) 和本机 LuaTask V2.4.4 的 `pins.lua` 配置。程序在换域时先释放引脚，再关闭上一域并启用下一域。如果电压只在 GPIO0、24 开始时变化，应单脚复测，区分整组供电变化与该脚高低电平的影响。

- 在 LuaTools 独立项目中匹配实板 CORE，勾选默认扩展库，脚本列表仅添加上面的 `main.lua`。选择“下载脚本”会替换当前应用。测试板使用 `Luat_V3037_RDA8910_TTS_NOVOLTE_FLOAT` 和 LuaTask V2.4.4，生产项目仍用原来的 V4035 和换水固件 0.8.2。
- 接回负载前应先恢复对应的业务固件。

## 网站入口

项目入口：https://bytegallop.com/water/ 。现已实现带鉴权的控制台、状态/故障展示、命令与回执记录，以及 Air724UG 4G 独立接入。生产保持0.8.2，后续优先通过网页和服务端演进。部署脚本、Nginx 片段及操作说明见 [网站部署](docs/deployment.md)。本地仓库位于 `E:\water-auto-exchange`。

## 4G 与 Web

完整操作见 [Web 与 4G 接入](docs/web-console.md)。板端独立联网，USB 网关作为调试工具保留。设备使用 WSS 长连接，空闲每30秒、补水/冲水期间每1秒心跳，状态变化立即上报，流量估算每5分钟上报。网页每2秒向服务器自动刷新，不追加设备请求。后端使用 Python、wsproto 和 SQLite，通过 Docker 启动，部署目录统一为 `/apps/water-auto-exchange`，绑定服务器 127.0.0.1:8790；Nginx 代理 /water/api/。设备密钥与管理密钥分开保存。GPIO23补水和GPIO5排水已配置，定时计划仍待用户明确规则。
