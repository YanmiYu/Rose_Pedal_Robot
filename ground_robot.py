#
# Licensed under 3-Clause BSD license available in the License file.
# Copyright (c) 2021-2023 iRobot Corporation.
# All rights reserved.
#

import math

from irobot_edu_sdk.backend.bluetooth import Bluetooth
from irobot_edu_sdk.robots import event, Root
from irobot_edu_sdk.music import Note

robot = Root(Bluetooth())

# --------------------------------------------------
# Motion parameters
# --------------------------------------------------
radius_cm      = 30
speed_cm_s     = 10
direction_input = "cw"
laps           = 0

WHEEL_BASE_CM    = 12.0
DT               = 0.05
STOP_WAIT_SEC    = 2.0

# Duration of one complete Winter→Spring→Summer→Fall color cycle (seconds).
# cycles_per_lap = round(one_lap_time / SEASON_CYCLE_SEC)
# e.g. radius=30, speed=10 → lap≈18.8 s → 2 cycles per lap
#      radius=100, speed=10 → lap≈62.8 s → 6 cycles per lap
SEASON_CYCLE_SEC = 10.0

is_paused      = False
program_running = True

# --------------------------------------------------
# Input validation
# --------------------------------------------------
if direction_input not in ["cw", "ccw"]:
    raise ValueError("Direction must be 'cw' or 'ccw'.")

if speed_cm_s <= 0:
    raise ValueError("Speed must be positive.")

min_radius = WHEEL_BASE_CM / 2.0 + 0.5
if radius_cm <= min_radius:
    raise ValueError(
        f"Radius too small. Use radius > {min_radius:.1f} cm for stable circular motion."
    )

# --------------------------------------------------
# Season color palette (R, G, B)
# --------------------------------------------------
SEASON_COLORS = [
    (40, 80, 160),   # Winter – deep icy blue
    (60, 160, 80),   # Spring – fresh but slightly muted green
    (200, 140, 40),  # Summer – warm golden sunlight
    (160, 60, 20),   # Fall – earthy orange/brown
]
SEASON_NAMES = ["Winter", "Spring", "Summer", "Fall"]


def get_season_color(progress: float):
    """Return interpolated (R, G, B) for a lap progress value in [0.0, 1.0).

    The four season colors are spaced evenly around the lap:
      0.00 → Winter, 0.25 → Spring, 0.50 → Summer, 0.75 → Fall
    The color transitions smoothly between adjacent seasons.
    """
    n = len(SEASON_COLORS)
    scaled = progress * n
    idx = int(scaled) % n
    t = scaled - int(scaled)
    c0 = SEASON_COLORS[idx]
    c1 = SEASON_COLORS[(idx + 1) % n]
    r = int(c0[0] + t * (c1[0] - c0[0]))
    g = int(c0[1] + t * (c1[1] - c0[1]))
    b = int(c0[2] + t * (c1[2] - c0[2]))
    return r, g, b


# --------------------------------------------------
# Helper functions
# --------------------------------------------------
def get_wheel_speeds(radius, linear_speed, wheel_base, direction):
    v_inner = linear_speed * (radius - wheel_base / 2.0) / radius
    v_outer = linear_speed * (radius + wheel_base / 2.0) / radius

    if direction == "ccw":
        return v_inner, v_outer
    else:
        return v_outer, v_inner


def estimate_circle_time(radius, linear_speed):
    return (2 * math.pi * radius) / linear_speed


async def stop_robot(robot):
    await robot.set_wheel_speeds(0, 0)


# --------------------------------------------------
# Bumper events
# --------------------------------------------------
@event(robot.when_bumped, [True, False])
async def left_bumped(robot):
    global is_paused
    is_paused = True

@event(robot.when_bumped, [False, True])
async def right_bumped(robot):
    global is_paused
    is_paused = True

@event(robot.when_bumped, [True, True])
async def both_bumped(robot):
    global is_paused
    is_paused = True


# --------------------------------------------------
# Main play event
# --------------------------------------------------
@event(robot.when_play)
async def play(robot):
    global is_paused, program_running

    await robot.reset_navigation()

    left_speed, right_speed = get_wheel_speeds(
        radius_cm, speed_cm_s, WHEEL_BASE_CM, direction_input
    )

    angular_speed    = speed_cm_s / radius_cm          # rad/s  (ω = v / r)
    angle_per_tick   = angular_speed * DT              # rad advanced every DT tick
    one_lap_time     = estimate_circle_time(radius_cm, speed_cm_s)

    # Number of complete season cycles per lap — scales with radius and speed.
    # A longer/faster lap fits more cycles; a shorter/slower lap fits fewer.
    cycles_per_lap   = max(1, round(one_lap_time / SEASON_CYCLE_SEC))

    # Angle that spans exactly one complete season cycle
    cycle_angle      = (2 * math.pi) / cycles_per_lap  # rad per color cycle

    print("===== Circle Motion Settings =====")
    print(f"Radius: {radius_cm:.2f} cm")
    print(f"Circle speed: {speed_cm_s:.2f} cm/s")
    print(f"Direction: {direction_input}")
    print(f"Laps: {'infinite' if laps == 0 else laps}")
    print(f"Estimated time for 1 lap: {one_lap_time:.2f} s")
    if laps > 0:
        print(f"Estimated total circle time: {one_lap_time * laps:.2f} s")
    print(f"Season cycles per lap: {cycles_per_lap}  "
          f"(one cycle = {math.degrees(cycle_angle):.1f}° of arc)")
    print("==================================")

    await robot.set_lights_on_rgb(128, 0, 255)
    await robot.play_note(Note.A5, 0.3)

    # --------------------------------------------------
    # Phase 1: Straight approach from center to perimeter
    # --------------------------------------------------
    print(f"Phase 1: Moving forward {radius_cm:.0f} cm to perimeter...")
    await robot.move(radius_cm)
    print("Perimeter reached.")

    # --------------------------------------------------
    # Phase 2: Turn 90° to face the tangent direction
    # CW circle → turn right; CCW circle → turn left
    # --------------------------------------------------
    print("Phase 2: Aligning to circle tangent...")
    if direction_input == "cw":
        await robot.turn_right(90)
    else:
        await robot.turn_left(90)
    print("Alignment complete.")

    # --------------------------------------------------
    # Phase 3: Circular motion with season color gradient
    # --------------------------------------------------
    season_r, season_g, season_b = get_season_color(0.0)
    await robot.set_lights_on_rgb(season_r, season_g, season_b)
    await robot.play_note(Note.A5, 0.3)
    print("Phase 3: Starting circular motion.")
    print("  Season colors: Winter→Spring→Summer→Fall (one full cycle per lap)")

    completed_laps  = 0
    angle_in_lap    = 0.0   # radians traversed in the current lap (0 → 2π)
    last_season_idx = -1

    while program_running:
        if laps > 0 and completed_laps >= laps:
            break

        if is_paused:
            await stop_robot(robot)
            await robot.set_lights_on_rgb(255, 0, 0)
            await robot.play_note(Note.C5, 0.2)

            while is_paused:
                print("Obstacle detected. Waiting 2 seconds before retrying...")
                await robot.wait(STOP_WAIT_SEC)

                is_paused = False
                await robot.set_lights_on_rgb(255, 165, 0)
                await robot.set_wheel_speeds(left_speed, right_speed)
                await robot.wait(0.2)

                if is_paused:
                    await stop_robot(robot)

            # Restore the correct season color for the current arc position
            color_progress = (angle_in_lap % cycle_angle) / cycle_angle
            season_r, season_g, season_b = get_season_color(color_progress)
            await robot.set_lights_on_rgb(season_r, season_g, season_b)
            print("Resuming circle motion.")

        await robot.set_wheel_speeds(left_speed, right_speed)
        await robot.wait(DT)

        angle_in_lap += angle_per_tick

        # color_progress: fraction through the current season cycle (0.0 → 1.0).
        # Resets every cycle_angle radians, so it repeats cycles_per_lap times
        # per lap regardless of radius or speed.
        color_progress = (angle_in_lap % cycle_angle) / cycle_angle
        season_r, season_g, season_b = get_season_color(color_progress)
        await robot.set_lights_on_rgb(season_r, season_g, season_b)

        # Announce when crossing into a new season within any cycle
        current_season_idx = int(color_progress * 4) % 4
        if current_season_idx != last_season_idx:
            cycle_num = int(angle_in_lap / cycle_angle) + 1
            print(f"  Cycle {cycle_num}/{cycles_per_lap}  [{SEASON_NAMES[current_season_idx]}]  "
                  f"{math.degrees(angle_in_lap):.0f}° into lap")
            last_season_idx = current_season_idx

        if angle_in_lap >= 2 * math.pi:
            completed_laps += 1
            angle_in_lap -= 2 * math.pi   # carry over any overshoot
            last_season_idx = -1
            print(f"Completed lap {completed_laps}" + (f" / {laps}" if laps > 0 else ""))

    await stop_robot(robot)
    await robot.set_lights_on_rgb(0, 0, 255)
    await robot.play_note(Note.C6, 0.5)
    print("Program finished.")


robot.play()
