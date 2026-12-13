# roster-gen 月度排班表生成器

![排班表示例](docs/screenshot.png)


用简单的 YAML 配置人员、岗位和休息规则，自动生成满足硬性规则的月度排班表 Excel。适合消防队、保安、物业和医院科室等小团队。

## 安装与快速开始

需要 Python 3.10 或更新版本。安装后运行：

```bash
pip install .
roster-gen examples/fire-team-dec.yaml
```

默认在当前目录生成“2026年12月排班表.xlsx”。也可指定 `-o 文件.xlsx`，并用 `--seed 123 --tries 200` 控制随机种子和尝试次数。

## 配置

复制 `examples/fire-team-dec.yaml` 并按实际情况修改。`month` 为年月；`people` 是人员列表；`rules` 是共同规则。

|字段|含义|
|---|---|
|name / role|姓名与岗位|
|rest_days|当月休息总天数|
|rest_blocks|连休段长度，省略时由程序安排|
|pinned_rest|必须休息的日期|
|night_duty|是否轮值夜班，省略时按岗位判断|
|night_roles|参加夜班的岗位|
|night_per_night|每晚夜班人数|
|no_consecutive_nights|是否禁止连续夜班|
|max_absent_per_night|每晚各岗位最多缺勤数|
|all_on_duty_dates|这些日期可值夜班者全员在岗值班（不得安排休息）|
|leave_early_before_rest|连休首日前晚提前离队|

标记包括在岗、值班、白班、休息，可在 `marks` 中自定义。休息日和提前离队者当晚缺勤；轮值人员未值夜班时标为白班。

## 求解方式与常见问题

程序分两步求解：先逐人放置连休段（满足指定休息日与每晚岗位缺勤上限，代价函数避免晚间缺勤扎堆），再按“夜班次数最少优先”指派夜班并用移位修复均衡次数，最后局部移动连休段抬升晚间在岗人数的最低值。结果会通过独立校验器逐条核对全部硬约束后才导出。随机种子可固定，同一配置可复现同一张表。

如果提示无解，可检查岗位缺勤上限是否过严、休息段是否难以摆放，以及夜班人数是否超过可轮值人数。适当放宽缺勤上限或调整连休分段后重试。

本项目采用 MIT 许可证，详见 LICENSE。
