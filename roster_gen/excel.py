"""把排班结果导出为 Excel：排班表 + 统计两张工作表。"""

from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .validate import statistics

WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"]

THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center")

FILL_HEADER = PatternFill("solid", fgColor="D9E2F3")
FILL_WEEKEND = PatternFill("solid", fgColor="F2F2F2")
FILL_NIGHT = PatternFill("solid", fgColor="FFF2CC")
FILL_REST = PatternFill("solid", fgColor="E7E6E6")


def _mark(config, person, day, rests, nights):
    rd = set(rests[person.name])
    if day in rd:
        return config.marks["rest"]
    leave_early = (
        config.rules.leave_early_before_rest
        and day < config.days
        and (day + 1) in rd
    )
    if leave_early:
        return config.marks["day_only"]
    if config.does_night_duty(person):
        if person.name in nights.get(day, []):
            return config.marks["night"]
        return config.marks["day_only"]
    return config.marks["on_duty"]


def export_excel(config, roster, path):
    stats = statistics(config, roster)
    rests = roster["rests"]
    nights = roster["nights"]
    n = config.days
    last_col = n + 4

    wb = Workbook()
    ws = wb.active
    ws.title = "排班表"

    # 标题
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)
    title = ws.cell(1, 1, f"{config.year}年{config.month}月排班表")
    title.font = Font(bold=True, size=14)
    title.alignment = CENTER
    ws.row_dimensions[1].height = 24

    # 表头：日期行 + 星期行
    headers = ["姓名", "岗位"] + list(range(1, n + 1)) + ["夜班次数", "休息天数"]
    for j, h in enumerate(headers, 1):
        c = ws.cell(2, j, h)
        c.font = Font(bold=True)
        c.alignment = CENTER
        c.fill = FILL_HEADER
        c.border = BORDER
    ws.merge_cells(start_row=2, start_column=1, end_row=3, end_column=1)
    ws.merge_cells(start_row=2, start_column=2, end_row=3, end_column=2)
    ws.merge_cells(start_row=2, start_column=n + 3, end_row=3, end_column=n + 3)
    ws.merge_cells(start_row=2, start_column=n + 4, end_row=3, end_column=n + 4)
    for d in range(1, n + 1):
        wd = date(config.year, config.month, d).weekday()
        c = ws.cell(3, d + 2, WEEKDAYS[wd])
        c.font = Font(size=9, color="595959")
        c.alignment = CENTER
        c.fill = FILL_HEADER
        c.border = BORDER

    # 每人一行
    for i, p in enumerate(config.people, 4):
        ws.cell(i, 1, p.name).alignment = CENTER
        ws.cell(i, 2, p.role).alignment = CENTER
        for d in range(1, n + 1):
            mark = _mark(config, p, d, rests, nights)
            cell = ws.cell(i, d + 2, mark)
            cell.alignment = CENTER
            cell.border = BORDER
            if mark == config.marks["night"]:
                cell.font = Font(bold=True)
                cell.fill = FILL_NIGHT
            elif mark == config.marks["rest"]:
                cell.font = Font(color="808080")
                cell.fill = FILL_REST
        ws.cell(i, n + 3, stats["night_counts"][p.name]).alignment = CENTER
        ws.cell(i, n + 4, stats["rest_counts"][p.name]).alignment = CENTER
        for j in (1, 2, n + 3, n + 4):
            ws.cell(i, j).border = BORDER

    # 周末列底色（表头已单独着色，只染数据行与星期行下方）
    for d in range(1, n + 1):
        if date(config.year, config.month, d).weekday() >= 5:
            col = d + 2
            for row in range(4, len(config.people) + 4):
                cell = ws.cell(row, col)
                if cell.fill == PatternFill():
                    cell.fill = FILL_WEEKEND

    ws.column_dimensions["A"].width = 10
    ws.column_dimensions["B"].width = 8
    for d in range(1, n + 1):
        ws.column_dimensions[get_column_letter(d + 2)].width = 5.5
    ws.column_dimensions[get_column_letter(n + 3)].width = 9
    ws.column_dimensions[get_column_letter(n + 4)].width = 9
    ws.freeze_panes = "C4"
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:3"

    # 统计表
    st = wb.create_sheet("统计")
    st.append(["姓名", "岗位", "夜班次数", "休息天数"])
    for p in config.people:
        st.append([p.name, p.role, stats["night_counts"][p.name], stats["rest_counts"][p.name]])
    st.append([])
    st.append(["日期", "星期", "晚间在岗人数"])
    for d, count in stats["on_duty_counts"].items():
        st.append([d, WEEKDAYS[date(config.year, config.month, d).weekday()], count])
    for row in st.iter_rows():
        for cell in row:
            cell.alignment = CENTER
            cell.border = BORDER
    for cell in st[1]:
        cell.font = Font(bold=True)
        cell.fill = FILL_HEADER
    st.column_dimensions["A"].width = 10
    st.column_dimensions["B"].width = 8
    st.column_dimensions["C"].width = 11
    st.column_dimensions["D"].width = 11

    wb.save(path)
