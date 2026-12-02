# Changelog

版本策略见 [AGENTS.md](AGENTS.md)：只有破坏性大改才升 MAJOR；功能升 MINOR；修复升 PATCH。

## [1.5.1] — 2026-12-02

### Fixed

- 今年月均按抄表日区间归属；一月等跨年账单按天摊到今年，再除以覆盖的自然月数（不再按账期条数硬平均）

## [1.5.0] — 2026-12-02

### Added

- 今年月均气量/气费传感器（`sensor.year_avg_gas_*`），按今年已出账期平均；仪表盘 KPI 同步展示

## [1.4.3] — 2026-12-02

### Changed

- 仪表盘收紧：矮按钮、小字号；内容铺满，左右约 12px 边距
- 筛选弹窗只保留年份（倒序）/ 范围 / 主图指标
- 缴费记录气费、气量、单价后内联环比；持平不显示；去掉独立环比列
- KPI 文案改为「气量合计 / 气费合计」等，去掉多余「筛选」字样

### Added

- 本地预览脚本 `scripts/preview_dashboard.py`（用缓存模拟数据，不提交也可自测）

## [1.4.2] — 2026-12-02

### Fixed

- 将 `CHANGELOG.md` 放到 Add-on 目录（`addon/ha_wuzhong_gas/`），修复更新弹窗「No changelog found」
- `sync_addon.sh` 同步根目录 Changelog 到 Add-on 包

## [1.4.1] — 2026-12-02

### Changed

- 筛选收入弹窗（「立即抓取」旁），支持应用 / 重置；页头展示当前筛选摘要
- 图标改为内联 SVG（品牌焰标、刷新、抓取、漏斗筛选等）
- 内容区限宽并加大左右留白，减少贴边平铺感
- 去掉页面定时自动刷新（月度数据，仅手动刷新 / 抓取后回读）

## [1.4.0] — 2026-12-02

### Added

- 仪表盘多维分析：范围（全部/近12/近6）、年份、季节、指标（气量/气费/单价）筛选
- 洞察标签（气量/气费/单价极值、最近环比）可点击高亮账期
- 季节对比图、单价趋势图；KPI 增加筛选合计与环比
- `AGENTS.md` 仓库约定；本 Changelog

### Changed

- `_build_reports` 输出 `series` / `insights` / `tags` / 季节聚合 / 单价与环比

## [1.3.0] — 2026-12-02

### Added

- 启动时 Supervisor API 自动启用 `ingress_panel`（侧栏「吴中燃气」）
- 柱状图顶部数值标签（Chart.js datalabels）

### Changed

- 仪表盘改为 HA 深色黑底，报表纵向铺开

## [1.2.0] — 2026-12-02

### Added

- Ingress 仪表盘增加账期气量/气费与年度汇总图表

### Changed

- UI 按运维仪表盘方向重做（后续 1.3 起改为 HA 同色）

## [1.1.3] — 2026-12-02

### Fixed

- 去掉 `host_network`，修复 Ingress 侧栏代理
- 前端 API 使用 Ingress 安全相对路径

## [1.1.2] — 2026-12-01

### Fixed

- MQTT 清理旧 `window_gas_*`（「近窗」）残留实体
- 文案「近窗」改为「汇总」

## [1.1.x] — 2026-12

### Added

- HA Add-on Ingress 仪表盘、图标 logo、选项表单
- 抓取结果摘要日志、缓存目录兜底

## [1.0.0] — 2026-12

### Added

- 初版：微信端 HTML 抓取、MQTT Discovery / REST、Docker、HA 原生配置与 Add-on
