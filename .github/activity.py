"""
Draws the contribution chart for the GitHub profile: one rounded square per day
for the last year, coloured like the scenes (river blue, leaf green, lamp amber).

Standard library only, so the profile repo's daily GitHub Action can run it
without installing anything.

Run:   gh api graphql -f query='<QUERY below>' > contrib.json
       python activity.py contrib.json <folder>
Makes: <folder>/activity.svg  and  <folder>/activity-light.svg
"""

import datetime
import json
import os
import sys

QUERY = (
    'query{user(login:"jiacheng-fu"){contributionsCollection{contributionCalendar{'
    "totalContributions weeks{contributionDays{date contributionLevel}}}}}}"
)

FONT_STACK = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MUTED = {"dark": "#9198a1", "light": "#59636e"}
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
SHADES = {
    "dark": ["#1a222c", "#2f5a75", "#7db7e8", "#9bd67a", "#f2c46d"],
    "light": ["#e6eaef", "#a9c8dd", "#3d7fb5", "#3f8f3a", "#b8791a"],
}
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def escape(text):
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    return text


def label(x, y, text, size, color):
    out = '<text x="' + str(x) + '" y="' + str(y) + '" font-size="' + str(size) + '" fill="' + color + '">'
    out = out + escape(text) + "</text>"
    return out


def square(x, y, color, glow):
    out = '<rect x="' + str(x) + '" y="' + str(y) + '" width="11.5" height="11.5" rx="3" fill="' + color + '"'
    if glow:
        out = out + ' filter="url(#glow)"'
    return out + "/>"


def load_calendar(path):
    handle = open(path, "r", encoding="utf-8")
    data = json.load(handle)
    handle.close()
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def build_activity(theme, calendar):
    shades = SHADES[theme]
    muted = MUTED[theme]
    weeks = calendar["weeks"]
    total = str(calendar["totalContributions"]) + " contributions in the last year"
    cell_w = 15.4
    cell_h = 17
    left = 46
    top = 34
    width = 880
    height = top + 7 * cell_h + 36
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + str(width) + " " + str(height) + '" '
    svg = svg + 'width="' + str(width) + '" height="' + str(height) + '" role="img" aria-label="' + escape(total) + '">'
    svg = svg + "<style>text{font-family:" + FONT_STACK + "}</style>"
    if theme == "dark":
        # a soft halo on the busiest days, like the bloom on the scenes
        svg = svg + '<defs><filter id="glow" x="-60%" y="-60%" width="220%" height="220%">'
        svg = svg + '<feGaussianBlur stdDeviation="3.2" result="blur"/>'
        svg = svg + '<feColorMatrix in="blur" type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 0.55 0"/>'
        svg = svg + '<feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>'
    day_labels = [[1, "Mon"], [3, "Wed"], [5, "Fri"]]
    for day_label in day_labels:
        svg = svg + label(6, top + day_label[0] * cell_h + 10, day_label[1], 11, muted)
    last_month = -1
    for week_index in range(len(weeks)):
        days = weeks[week_index]["contributionDays"]
        x = round(left + week_index * cell_w, 1)
        first_date = datetime.date.fromisoformat(days[0]["date"])
        if first_date.month != last_month and first_date.day <= 7:
            svg = svg + label(x, 16, MONTH_NAMES[first_date.month - 1], 11, muted)
            last_month = first_date.month
        for day in days:
            weekday = (datetime.date.fromisoformat(day["date"]).weekday() + 1) % 7
            level = LEVELS.index(day["contributionLevel"])
            glow = theme == "dark" and level >= 3
            svg = svg + square(x, top + weekday * cell_h, shades[level], glow)
    foot_y = top + 7 * cell_h + 22
    svg = svg + label(left, foot_y, total, 12, muted)
    key_x = width - 150
    svg = svg + label(key_x - 38, foot_y, "less", 11, muted)
    for level in range(5):
        svg = svg + square(key_x + level * 15, foot_y - 10, shades[level], False)
    svg = svg + label(key_x + 82, foot_y, "more", 11, muted)
    svg = svg + "</svg>"
    return svg


def write_both(calendar, folder):
    for theme in ["dark", "light"]:
        name = "activity.svg"
        if theme == "light":
            name = "activity-light.svg"
        handle = open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n")
        handle.write(build_activity(theme, calendar))
        handle.close()


def main():
    if len(sys.argv) != 3:
        print("usage: python activity.py contrib.json <folder>")
        sys.exit(2)
    calendar = load_calendar(sys.argv[1])
    write_both(calendar, sys.argv[2])
    print("activity chart written: " + str(calendar["totalContributions"]) + " contributions")


if __name__ == "__main__":
    main()
