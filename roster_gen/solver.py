"""排班求解器：休息段放置 + 夜班均衡指派 + 局部改进。

两阶段求解，随机重启：
1. 逐人放置连休段（满足指定休息日与每晚岗位缺勤上限），代价函数
   惩罚晚间缺勤扎堆，优先保住晚间在岗人数。
2. 夜班按“当前次数最少优先”贪心指派，再用移位修复把次数差压到 ≤1。
3. 局部改进：尝试移动连休段，抬升晚间在岗人数的最低值。
"""

import random

from .validate import statistics, validate


class NoSolutionError(RuntimeError):
    pass


def _default_blocks(rest_days):
    """未指定连休分段时，把休息天数拆成 3/2 的段。"""
    blocks = []
    left = rest_days
    while left >= 3:
        blocks.append(3)
        left -= 3
    if left == 2:
        blocks.append(2)
    elif left == 1:
        if blocks:
            blocks[-1] += 1
        else:
            blocks.append(1)
    return blocks


def _absence_days(rest_set, days, leave_early):
    """某人晚间缺勤的日期集合：休息日 + 连休前一晚（提前离队）。"""
    out = set(rest_set)
    if leave_early:
        for d in rest_set:
            if d > 1 and (d - 1) not in rest_set:
                out.add(d - 1)
    return out


def _candidate_rests(person, days, rng, cap=60):
    """生成某人的候选休息日集合（满足连休分段与指定休息日）。"""
    blocks = person.rest_blocks or _default_blocks(person.rest_days)
    if not blocks:
        return [[]]
    pinned = set(person.pinned_rest)
    candidates = []

    def place(i, chosen):
        if len(candidates) >= cap:
            return
        if i == len(blocks):
            if pinned <= chosen:
                candidates.append(sorted(chosen))
            return
        size = blocks[i]
        starts = list(range(1, days - size + 2))
        rng.shuffle(starts)
        for start in starts:
            seg = set(range(start, start + size))
            if seg & chosen:
                continue
            if chosen and min(abs(a - b) for a in seg for b in chosen) <= 1:
                continue
            place(i + 1, chosen | seg)
            if len(candidates) >= cap:
                return

    place(0, set())
    return candidates


def _duty_present_ok(config, person, candidate):
    """全员值班日：可值夜班者当晚不得缺勤。"""
    if not config.does_night_duty(person):
        return True
    absent = _absence_days(set(candidate), config.days, config.rules.leave_early_before_rest)
    return not (absent & set(config.rules.all_on_duty_dates))


def _place_rests(config, rng):
    """逐人放置休息段；返回 rests dict 或 None（放不下）。"""
    days = config.days
    rules = config.rules
    duty_names = {p.name for p in config.people if config.does_night_duty(p)}
    rests = {}
    absent_total = [0.0] * (days + 1)   # 每晚加权缺勤（非夜班人员权重 1，夜班人员 0.25）
    role_absent = {}                    # (role, day) -> 缺勤人数

    # 先放约束紧的人：有指定休息日的、休息天数多的优先
    order = sorted(
        config.people,
        key=lambda p: (0 if p.pinned_rest else 1, -p.rest_days),
    )
    for person in order:
        weight = 0.25 if person.name in duty_names else 1.0
        limit = rules.max_absent_per_night.get(person.role)

        def cost(candidate):
            absent = _absence_days(set(candidate), days, rules.leave_early_before_rest)
            total = 0.0
            for d in range(1, days + 1):
                load = absent_total[d] + (weight if d in absent else 0.0)
                total += load * load
                if limit is not None:
                    rload = role_absent.get((person.role, d), 0) + (1 if d in absent else 0)
                    total += 2.0 * rload * rload
            return total

        def respects_cap(candidate):
            if limit is None:
                return True
            absent = _absence_days(set(candidate), days, rules.leave_early_before_rest)
            return all(
                role_absent.get((person.role, d), 0) + (1 if d in absent else 0) <= limit
                for d in range(1, days + 1)
            )

        # 候选生成带随机性：某一批里没有满足上限的，就再生成一批
        feasible = []
        for _round in range(30):
            candidates = _candidate_rests(person, days, rng)
            if not candidates:
                return None
            feasible = [c for c in candidates if respects_cap(c) and _duty_present_ok(config, person, c)]
            if feasible:
                break
        if not feasible:
            return None
        feasible.sort(key=cost)
        chosen = rng.choice(feasible[: min(6, len(feasible))])
        rests[person.name] = chosen
        absent = _absence_days(set(chosen), days, rules.leave_early_before_rest)
        for d in absent:
            absent_total[d] += weight
            role_absent[(person.role, d)] = role_absent.get((person.role, d), 0) + 1
    return rests


def _assign_nights(config, rests, rng):
    """夜班指派：次数最少优先 + 移位修复均衡；返回 nights 或 None。"""
    days = config.days
    rules = config.rules
    duty = [p for p in config.people if config.does_night_duty(p)]
    duty_names = [p.name for p in duty]
    if rules.night_per_night > len(duty):
        return None

    absent = {
        p.name: _absence_days(set(rests[p.name]), days, rules.leave_early_before_rest)
        for p in config.people
    }

    def eligible(day, nights):
        out = []
        for name in duty_names:
            if day in absent[name]:
                continue
            if rules.no_consecutive_nights and day > 1 and (day - 1) not in rules.all_on_duty_dates:
                if name in nights.get(day - 1, ()):
                    continue
            out.append(name)
        return out

    nights = {}
    counts = {name: 0 for name in duty_names}
    for day in range(1, days + 1):
        pool = eligible(day, nights)
        if day in rules.all_on_duty_dates:
            chosen = [n for n in duty_names if day not in absent[n]]
        else:
            if len(pool) < rules.night_per_night:
                return None
            pool.sort(key=lambda n: (counts[n], rng.random()))
            chosen = pool[: rules.night_per_night]
        nights[day] = chosen
        for name in chosen:
            counts[name] += 1

    # 移位修复：把夜班从次数多的人移到次数少的人，直到差 ≤1 或无可移
    def can_take(name, day):
        if day in absent[name] or name in nights[day]:
            return False
        if rules.no_consecutive_nights:
            if day > 1 and (day - 1) not in rules.all_on_duty_dates and name in nights.get(day - 1, ()):
                return False
            if day < days and day not in rules.all_on_duty_dates and name in nights.get(day + 1, ()):
                return False
        return True

    for _ in range(200):
        if not counts:
            break
        hi = max(counts, key=counts.get)
        lo = min(counts, key=counts.get)
        if counts[hi] - counts[lo] <= 1:
            break
        moved = False
        days_of_hi = [d for d in range(1, days + 1) if hi in nights[d] and d not in rules.all_on_duty_dates]
        rng.shuffle(days_of_hi)
        for day in days_of_hi:
            if can_take(lo, day):
                nights[day] = [lo if n == hi else n for n in nights[day]]
                counts[hi] -= 1
                counts[lo] += 1
                moved = True
                break
        if not moved:
            break
    return nights


def _evening_counts(config, rests, nights):
    days = config.days
    rules = config.rules
    absent = {
        p.name: _absence_days(set(rests[p.name]), days, rules.leave_early_before_rest)
        for p in config.people
    }
    counts = {}
    for day in range(1, days + 1):
        present = 0
        for p in config.people:
            if day in absent[p.name]:
                continue
            if config.does_night_duty(p) and p.name not in nights.get(day, ()):
                continue
            present += 1
        counts[day] = present
    return counts


def _improve_evening(config, rests, nights, rng, rounds=60):
    """局部改进：移动连休段，抬升晚间在岗人数的最低值。"""
    days = config.days
    rules = config.rules

    def score(r, n):
        ec = _evening_counts(config, r, n)
        vals = list(ec.values())
        return (min(vals), -sum((v - sum(vals) / len(vals)) ** 2 for v in vals))

    best_score = score(rests, nights)
    for _ in range(rounds):
        ec = _evening_counts(config, rests, nights)
        low_days = [d for d, v in ec.items() if v == min(ec.values())]
        improved = False
        people = [p for p in config.people if p.rest_days]
        rng.shuffle(people)
        for person in people:
            current = rests[person.name]
            for candidate in _candidate_rests(person, days, rng, cap=40):
                if candidate == current or not _duty_present_ok(config, person, candidate):
                    continue
                # 候选须让至少一个低谷日当晚该人不再缺勤
                cand_absent = _absence_days(set(candidate), days, rules.leave_early_before_rest)
                cur_absent = _absence_days(set(current), days, rules.leave_early_before_rest)
                if not any(d in cur_absent and d not in cand_absent for d in low_days):
                    continue
                trial_rests = dict(rests)
                trial_rests[person.name] = candidate
                trial_nights = _assign_nights(config, trial_rests, rng)
                if trial_nights is None:
                    continue
                trial_score = score(trial_rests, trial_nights)
                if trial_score > best_score and not validate(config, {"rests": trial_rests, "nights": trial_nights}):
                    rests, nights, best_score = trial_rests, trial_nights, trial_score
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break
    return rests, nights


def solve(config, tries=200, seed=None):
    rng = random.Random(seed)
    duty = [p for p in config.people if config.does_night_duty(p)]
    if config.rules.night_per_night > len(duty):
        raise NoSolutionError("每晚夜班人数大于可值夜班人数")

    best = None  # (score, result)，score 越小越好
    for _ in range(tries):
        rests = _place_rests(config, rng)
        if rests is None:
            continue
        nights = _assign_nights(config, rests, rng)
        if nights is None:
            continue
        rests, nights = _improve_evening(config, rests, nights, rng)
        result = {"rests": rests, "nights": nights}
        if validate(config, result):
            continue
        stats = statistics(config, result)
        counts = [stats["night_counts"][p.name] for p in duty]
        spread = (max(counts) - min(counts)) if counts else 0
        evening = list(stats["on_duty_counts"].values())
        min_evening = min(evening)
        variance = sum((v - sum(evening) / len(evening)) ** 2 for v in evening)
        score = (spread, -min_evening, variance)
        if best is None or score < best[0]:
            best = (score, result)
        # 晚间人数的理论上限：平均值向下取整；达到且夜班均衡即可提前结束
        upper = int(sum(evening) / len(evening))
        if spread <= 1 and min_evening >= upper:
            return result
    if best:
        return best[1]
    raise NoSolutionError(
        "多次尝试仍未找到满足全部约束的排班。常见原因：每晚岗位缺勤上限太严、"
        "指定休息日互相冲突、或某晚可值夜班人数不足。可尝试放宽缺勤上限、"
        "调整连休分段或指定休息日后重试。"
    )
