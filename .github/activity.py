"""
Draws the contribution chart for the GitHub profile: one rounded square per day
for the last year, coloured like the scenes (river blue, leaf green, lamp amber),
with a small biplane, seen from above, crop-dusting it. The plane flies the grid
row by row (the way the old contribution snake crawled it); each day pops as the
plane passes over it and a little dust settles behind. The chart itself never
disappears, so the numbers stay readable the whole time.

Standard library only, so the profile repo's daily GitHub Action can run it
without installing anything.

Run:   gh api graphql -f query='<QUERY below>' > contrib.json
       python activity.py contrib.json <folder>
Makes: <folder>/activity.svg  and  <folder>/activity-light.svg

How the timing lines up: everything moves with CSS animations on one clock. The
plane's flight is a keyframe list whose times are proportional to distance flown
(so it holds a constant speed), and every day's pop and dust use one shared
animation started, through animation-delay, at the moment the plane is over that
day. (An SMIL <animateMotion> plane was tried first: SMIL and CSS start their
clocks at slightly different moments, and the pops trailed the plane by ~0.3 s.)
"""

import datetime
import json
import math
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
# what each level flashes to as the plane passes over it (an empty day gets a faint sprout)
FLASH = {
    "dark": ["#2e4230", "#62a0cb", "#c6e5ff", "#d6f6bd", "#fff2ca"],
    "light": ["#cde3bd", "#7aafd8", "#22609a", "#2a6a25", "#8a540a"],
}
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# the chart's grid
CELL_W = 15.4
CELL_H = 17
GRID_LEFT = 46
GRID_TOP = 34
SQUARE = 11.5
WIDTH = 880

PLANE_COLORS = {
    "dark": {
        "body": "#e5483c", "trim": "#8f2a22", "wing": "#f1ecd9", "lower": "#bdb59f",
        "edge": "none", "cockpit": "#262b33", "prop": "#f6f3ea", "shadow": "#000000",
        "shadow_opacity": ".45", "dust": "#cfe3b0",
    },
    "light": {
        "body": "#d23b2e", "trim": "#7d2119", "wing": "#fbf6e6", "lower": "#d9d1b9",
        "edge": "#8b8370", "cockpit": "#2b2f36", "prop": "#5b6470", "shadow": "#1f2328",
        "shadow_opacity": ".18", "dust": "#7f9a5a",
    },
}
# where the sun is: the shadow falls this far from the plane, in screen space
SHADOW_OFFSET = [6.0, 9.0]

PLANE_SPEED = 320.0
# each row is flown from just off the left edge to just off the right, so the plane
# turns out of sight between rows
FLY_FROM_X = -34.0
FLY_TO_X = WIDTH + 34.0
TURN_REACH = 60.0
# after the last row it goes round below the chart, out of sight, in this long
RETURN_X = WIDTH + 120.0
RETURN_LEFT_X = -130.0
RETURN_SECONDS = 2.0
TURN_SAMPLES = 16
POP_RISE = 0.18
POP_SETTLE = 0.9
DUST_SHOW = 0.12
DUST_LIFE = 1.3


def escape(text):
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    return text


def number(value):
    """A number for SVG/CSS: three decimals at most, no trailing zeros."""
    text = "%.3f" % value
    text = text.rstrip("0").rstrip(".")
    if text == "-0":
        text = "0"
    return text


def label(x, y, text, size, color):
    out = '<text x="' + str(x) + '" y="' + str(y) + '" font-size="' + str(size) + '" fill="' + color + '">'
    out = out + escape(text) + "</text>"
    return out


def square(x, y, color, glow, extra):
    out = '<rect x="' + str(x) + '" y="' + str(y) + '" width="' + str(SQUARE) + '" height="' + str(SQUARE) + '" rx="3" fill="' + color + '"'
    if glow:
        out = out + ' filter="url(#glow)"'
    return out + extra + "/>"


def load_calendar(path):
    handle = open(path, "r", encoding="utf-8")
    data = json.load(handle)
    handle.close()
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def row_y(row):
    """The middle of a row of days."""
    return GRID_TOP + row * CELL_H + SQUARE / 2.0


def cubic_point(start, control_a, control_b, end, t):
    back = 1.0 - t
    a = back * back * back
    b = 3.0 * back * back * t
    c = 3.0 * back * t * t
    d = t * t * t
    x = a * start[0] + b * control_a[0] + c * control_b[0] + d * end[0]
    y = a * start[1] + b * control_a[1] + c * control_b[1] + d * end[1]
    return [x, y]


def heading(from_point, to_point):
    return math.degrees(math.atan2(to_point[1] - from_point[1], to_point[0] - from_point[0]))


def flight_plan():
    """The plane's route: waypoints [distance flown, x, y, heading in degrees], where
    each row's pass starts, the distance at which the out-of-sight return begins, and
    the total distance."""
    points = []
    passes = []
    travelled = 0.0
    for row in range(7):
        y = row_y(row)
        going_right = row % 2 == 0
        start_x = FLY_FROM_X
        end_x = FLY_TO_X
        direction = 0.0
        if not going_right:
            start_x = FLY_TO_X
            end_x = FLY_FROM_X
            direction = 180.0
        passes.append({"start": travelled, "from_x": start_x})
        points.append([travelled, start_x, y, direction])
        travelled = travelled + abs(end_x - start_x)
        points.append([travelled, end_x, y, direction])
        if row < 6:
            # a U-turn out of sight, onto the next row
            next_y = row_y(row + 1)
            reach = TURN_REACH
            if not going_right:
                reach = -TURN_REACH
            start = [end_x, y]
            control_a = [end_x + reach, y]
            control_b = [end_x + reach, next_y]
            finish = [end_x, next_y]
            previous = start
            for sample in range(1, TURN_SAMPLES + 1):
                # the distance to each sample, measured finely between samples
                sub_steps = 25
                for sub in range(1, sub_steps + 1):
                    t = (sample - 1 + sub / float(sub_steps)) / TURN_SAMPLES
                    point = cubic_point(start, control_a, control_b, finish, t)
                    travelled = travelled + math.hypot(point[0] - previous[0], point[1] - previous[1])
                    previous = point
                t = sample / float(TURN_SAMPLES)
                ahead = cubic_point(start, control_a, control_b, finish, min(t + 0.01, 1.0))
                behind = cubic_point(start, control_a, control_b, finish, max(t - 0.01, 0.0))
                points.append([travelled, previous[0], previous[1], heading(behind, ahead)])
    return_from = travelled
    # the last row ends on the right: go round below the chart and back to the start
    below = GRID_TOP + 7 * CELL_H + 36 + 60
    corners = [
        [RETURN_X, row_y(6)],
        [RETURN_X, below],
        [RETURN_LEFT_X, below],
        [RETURN_LEFT_X, row_y(0)],
        [FLY_FROM_X, row_y(0)],
    ]
    previous = [FLY_TO_X, row_y(6)]
    for corner in corners:
        direction = heading(previous, corner)
        # turn on the spot (out of sight), then fly the leg
        points.append([travelled, previous[0], previous[1], direction])
        travelled = travelled + math.hypot(corner[0] - previous[0], corner[1] - previous[1])
        points.append([travelled, corner[0], corner[1], direction])
        previous = corner
    # the last leg heads right, ready for row 0 again
    points.append([travelled, FLY_FROM_X, row_y(0), 0.0])
    # headings are unwrapped so a turn from 170 to -170 goes the short way round
    for index in range(1, len(points)):
        angle = points[index][3]
        before = points[index - 1][3]
        while angle - before > 180.0:
            angle = angle - 360.0
        while angle - before < -180.0:
            angle = angle + 360.0
        points[index][3] = angle
    return {"points": points, "passes": passes, "return_from": return_from, "length": travelled}


def seconds_at(plan, distance):
    """When the plane has flown this far: steady speed over the chart, then the
    out-of-sight return squeezed into RETURN_SECONDS."""
    if distance <= plan["return_from"]:
        return distance / PLANE_SPEED
    share = (distance - plan["return_from"]) / (plan["length"] - plan["return_from"])
    return plan["return_from"] / PLANE_SPEED + share * RETURN_SECONDS


def loop_seconds(plan):
    return plan["return_from"] / PLANE_SPEED + RETURN_SECONDS


def time_over(plan, row, x):
    """Seconds into the loop at which the plane's wing is over this x on this row."""
    one_pass = plan["passes"][row]
    along = abs(x - one_pass["from_x"])
    return (one_pass["start"] + along) / PLANE_SPEED


def wrap_delay(moment, period):
    """An animation-delay (negative, inside one period) that makes a looping animation
    start its cycle at `moment`, already mid-loop when the page opens."""
    delay = moment % period
    return delay - period


def flight_keyframes(plan, name, offset):
    period = loop_seconds(plan)
    css = "@keyframes " + name + "{"
    for point in plan["points"]:
        percent = 100.0 * seconds_at(plan, point[0]) / period
        x = point[1] + offset[0]
        y = point[2] + offset[1]
        css = css + number(percent) + "%{transform:translate(" + number(x) + "px," + number(y) + "px) rotate(" + number(point[3]) + "deg)}"
    return css + "}"


def biplane(colors, shadow):
    """The biplane from above, flying right, centred on its upper wing. As a shadow it is
    the same outline in one flat colour."""
    body = colors["body"]
    trim = colors["trim"]
    wing = colors["wing"]
    lower = colors["lower"]
    edge = colors["edge"]
    cockpit = colors["cockpit"]
    if shadow:
        body = colors["shadow"]
        trim = colors["shadow"]
        wing = colors["shadow"]
        lower = colors["shadow"]
        edge = "none"
        cockpit = colors["shadow"]
    stroke = ""
    if edge != "none":
        stroke = ' stroke="' + edge + '" stroke-width=".6"'
    out = ""
    # the lower wing sits a little behind the upper one, so its trailing edge shows
    out = out + '<rect x="-10" y="-23" width="12" height="46" rx="3" fill="' + lower + '"' + stroke + "/>"
    # tailplane and fin
    out = out + '<rect x="-27" y="-10" width="7" height="20" rx="2.5" fill="' + wing + '"' + stroke + "/>"
    # fuselage: narrow at the tail, round at the nose
    out = out + '<path d="M-29 -1.6 L-29 1.6 L8 5 Q20 5 21 0 Q20 -5 8 -5 Z" fill="' + body + '"/>'
    out = out + '<rect x="-29" y="-.7" width="9" height="1.4" rx=".7" fill="' + trim + '"/>'
    # cockpit, behind the upper wing
    out = out + '<ellipse cx="-12" cy="0" rx="4" ry="3" fill="' + cockpit + '"/>'
    # upper wing, red bands at the tips
    out = out + '<rect x="-4" y="-27" width="11" height="54" rx="3" fill="' + wing + '"' + stroke + "/>"
    out = out + '<rect x="-4" y="-27" width="11" height="6" rx="2.5" fill="' + body + '"/>'
    out = out + '<rect x="-4" y="21" width="11" height="6" rx="2.5" fill="' + body + '"/>'
    # engine cowling
    out = out + '<rect x="14" y="-4.2" width="5" height="8.4" rx="2" fill="' + trim + '"/>'
    if not shadow:
        # the propeller: a faint spinning disc with a blade that flickers across it
        out = out + '<ellipse cx="22" cy="0" rx="1.6" ry="10" fill="' + colors["prop"] + '" opacity=".28"/>'
        out = out + '<rect class="pa" x="21.2" y="-10" width="1.6" height="20" rx=".8" fill="' + colors["prop"] + '" opacity=".75"/>'
        out = out + '<rect class="pb" x="21.2" y="-6" width="1.6" height="12" rx=".8" fill="' + colors["prop"] + '" opacity=".75"/>'
    return out


def motion_style(theme, plan):
    shades = SHADES[theme]
    flash = FLASH[theme]
    period = loop_seconds(plan)
    rise = number(100.0 * POP_RISE / period)
    settle = number(100.0 * POP_SETTLE / period)
    dust_show = number(100.0 * DUST_SHOW / period)
    dust_gone = number(100.0 * DUST_LIFE / period)
    css = ".c{transform-box:fill-box;transform-origin:center;animation-duration:" + number(period) + "s;"
    css = css + "animation-iteration-count:infinite;animation-timing-function:ease-out}"
    for level in range(5):
        css = css + ".l" + str(level) + "{animation-name:f" + str(level) + "}"
        css = css + "@keyframes f" + str(level) + "{0%," + settle + "%,100%{fill:" + shades[level] + ";transform:none}"
        css = css + rise + "%{fill:" + flash[level] + ";transform:scale(1.45)}}"
    css = css + ".d{opacity:0;animation:dust " + number(period) + "s linear infinite}"
    css = css + "@keyframes dust{0%{opacity:0;transform:none}" + dust_show + "%{opacity:.85}"
    css = css + dust_gone + "%{opacity:0;transform:translate(0,5px)}100%{opacity:0}}"
    css = css + "#plane{animation:fly " + number(period) + "s linear infinite}"
    css = css + "#shadow{animation:flyshadow " + number(period) + "s linear infinite}"
    css = css + flight_keyframes(plan, "fly", [0.0, 0.0])
    css = css + flight_keyframes(plan, "flyshadow", SHADOW_OFFSET)
    css = css + ".pa,.pb{animation:spin .12s steps(1) infinite}.pb{animation-delay:-.06s}"
    css = css + "@keyframes spin{0%{opacity:.75}50%{opacity:0}}"
    css = css + "@media (prefers-reduced-motion:reduce){.c,.d,.pa,.pb{animation:none}#plane,#shadow{display:none}}"
    return css


def build_activity(theme, calendar):
    shades = SHADES[theme]
    muted = MUTED[theme]
    colors = PLANE_COLORS[theme]
    weeks = calendar["weeks"]
    total = str(calendar["totalContributions"]) + " contributions in the last year"
    plan = flight_plan()
    period = loop_seconds(plan)
    height = GRID_TOP + 7 * CELL_H + 36
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + str(WIDTH) + " " + str(height) + '" '
    svg = svg + 'width="' + str(WIDTH) + '" height="' + str(height) + '" role="img" aria-label="' + escape(total) + '">'
    svg = svg + "<style>text{font-family:" + FONT_STACK + "}" + motion_style(theme, plan) + "</style>"
    if theme == "dark":
        # a soft halo on the busiest days, like the bloom on the scenes
        svg = svg + '<defs><filter id="glow" x="-60%" y="-60%" width="220%" height="220%">'
        svg = svg + '<feGaussianBlur stdDeviation="3.2" result="blur"/>'
        svg = svg + '<feColorMatrix in="blur" type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 0.55 0"/>'
        svg = svg + '<feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>'
    day_labels = [[1, "Mon"], [3, "Wed"], [5, "Fri"]]
    for day_label in day_labels:
        svg = svg + label(6, GRID_TOP + day_label[0] * CELL_H + 10, day_label[1], 11, muted)
    last_month = -1
    dust = ""
    dust_index = 0
    for week_index in range(len(weeks)):
        days = weeks[week_index]["contributionDays"]
        x = round(GRID_LEFT + week_index * CELL_W, 1)
        first_date = datetime.date.fromisoformat(days[0]["date"])
        if first_date.month != last_month and first_date.day <= 7:
            svg = svg + label(x, 16, MONTH_NAMES[first_date.month - 1], 11, muted)
            last_month = first_date.month
        for day in days:
            weekday = (datetime.date.fromisoformat(day["date"]).weekday() + 1) % 7
            level = LEVELS.index(day["contributionLevel"])
            glow = theme == "dark" and level >= 3
            middle_x = x + SQUARE / 2.0
            moment = time_over(plan, weekday, middle_x)
            pop = ' class="c l' + str(level) + '" style="animation-delay:' + number(wrap_delay(moment - 0.08, period)) + 's"'
            svg = svg + square(x, GRID_TOP + weekday * CELL_H, shades[level], glow, pop)
            # dust settles where the wings just passed, spread across the wingspan
            spread = ((dust_index * 7919) % 41) - 20
            dust = dust + '<circle class="d" cx="' + number(middle_x) + '" cy="' + number(row_y(weekday) + spread) + '" r="1.6"'
            dust = dust + ' fill="' + colors["dust"] + '" style="animation-delay:' + number(wrap_delay(moment + 0.12, period)) + 's"/>'
            dust_index = dust_index + 1
    svg = svg + dust
    # the plane and its shadow, last so they fly over everything
    svg = svg + '<g id="shadow" opacity="' + colors["shadow_opacity"] + '">' + biplane(colors, True) + "</g>"
    svg = svg + '<g id="plane">' + biplane(colors, False) + "</g>"
    foot_y = GRID_TOP + 7 * CELL_H + 22
    svg = svg + label(GRID_LEFT, foot_y, total, 12, muted)
    key_x = WIDTH - 150
    svg = svg + label(key_x - 38, foot_y, "less", 11, muted)
    for level in range(5):
        svg = svg + square(key_x + level * 15, foot_y - 10, shades[level], False, "")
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
