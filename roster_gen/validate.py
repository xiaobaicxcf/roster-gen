"""独立约束校验器：逐条核查排班结果是否满足全部硬约束。

与求解器相互独立实现，只依据配置与排班结果本身判断，
用于在导出前兜底检查，也可单独用来核查手工排班。
"""


def _absent(config, person, day, rests):
    """某人某晚是否缺勤：当天休息，或连休前一晚提前离队。"""
    rd = set(rests.get(person.name, []))
    if day in rd:
        return True
    if config.rules.leave_early_before_rest and day < config.days:
        return (day + 1) in rd and day not in rd
    return False


def validate(config, roster):
    """返回违规信息列表；空列表表示全部通过。"""
    errors = []
    days = config.days
    rests = roster.get("rests", {})
    nights = roster.get("nights", {})
    duty = [p for p in config.people if config.does_night_duty(p)]
    duty_names = {p.name for p in duty}

    # 休息天数、指定休息日、连休分段
    for p in config.people:
        rd = set(rests.get(p.name, []))
        if len(rd) != p.rest_days:
            errors.append(f"{p.name} 休息天数为 {len(rd)}，应为 {p.rest_days}")
        if not set(p.pinned_rest) <= rd:
            errors.append(f"{p.name} 未满足指定休息日 {sorted(set(p.pinned_rest) - rd)}")
        if p.rest_blocks is not None:
            runs = []
            n = 0
            for d in range(1, days + 2):
                if d in rd:
                    n += 1
                elif n:
                    runs.append(n)
                    n = 0
            if sorted(runs) != sorted(p.rest_blocks):
                errors.append(f"{p.name} 休息段 {sorted(runs)} 与连休分段 {sorted(p.rest_blocks)} 不符")

    for d in range(1, days + 1):
        # 每晚岗位缺勤上限
        for role, limit in config.rules.max_absent_per_night.items():
            count = sum(1 for p in config.people if p.role == role and _absent(config, p, d, rests))
            if count > limit:
                errors.append(f"{d}日{role}缺勤 {count} 人，超过上限 {limit}")

        assigned = set(nights.get(d, []))
        if d in config.rules.all_on_duty_dates:
            # 全员值班日：可值夜班者必须全员在岗并值班
            for p in duty:
                if _absent(config, p, d, rests):
                    errors.append(f"{d}日为全员值班日，但 {p.name} 当晚缺勤")
            if assigned != duty_names:
                errors.append(f"{d}日全员值班安排错误，应为 {sorted(duty_names)}")
        elif len(assigned) != config.rules.night_per_night:
            errors.append(f"{d}日夜班人数为 {len(assigned)}，应为 {config.rules.night_per_night}")

        for name in assigned:
            if name not in duty_names:
                errors.append(f"{d}日夜班人员 {name} 不可值夜班")
            else:
                person = next(p for p in duty if p.name == name)
                if _absent(config, person, d, rests):
                    errors.append(f"{d}日缺勤者 {name} 被安排夜班")

        # 连值检查（涉及全员值班日的相邻对豁免）
        if (
            config.rules.no_consecutive_nights
            and d > 1
            and d not in config.rules.all_on_duty_dates
            and (d - 1) not in config.rules.all_on_duty_dates
            and assigned & set(nights.get(d - 1, []))
        ):
            errors.append(f"{d}日出现连续夜班：{sorted(assigned & set(nights.get(d - 1, [])))}")

    return errors


def statistics(config, roster):
    """统计：每人夜班次数、休息天数、各晚晚间在岗人数。"""
    rests = roster.get("rests", {})
    nights = roster.get("nights", {})
    night_counts = {
        p.name: sum(1 for d in range(1, config.days + 1) if p.name in nights.get(d, []))
        for p in config.people
    }
    rest_counts = {p.name: len(rests.get(p.name, [])) for p in config.people}
    on_duty_counts = {}
    for d in range(1, config.days + 1):
        present = 0
        for p in config.people:
            if _absent(config, p, d, rests):
                continue
            if config.does_night_duty(p) and p.name not in nights.get(d, []):
                continue
            present += 1
        on_duty_counts[d] = present
    return {
        "night_counts": night_counts,
        "rest_counts": rest_counts,
        "on_duty_counts": on_duty_counts,
    }
