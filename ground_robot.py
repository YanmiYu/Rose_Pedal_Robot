#
# Licensed under 3-Clause BSD license available in the License file.
# Copyright (c) 2021-2023 iRobot Corporation.
# All rights reserved.
#

from irobot_edu_sdk.backend.bluetooth import Bluetooth
from irobot_edu_sdk.robots import event, Root
from irobot_edu_sdk.music import Note

robot = Root(Bluetooth())

# --------------------------------------------------
# Motion parameters
# --------------------------------------------------
radius_cm       = 30
speed_cm_s      = 10
direction_input = "cw"
laps            = 0

WHEEL_BASE_CM = 12.0
DT            = 0.05
STOP_WAIT_SEC = 2.0

# Each season lasts this many seconds before fading into the next.
# Full cycle (Winter → Spring → Summer → Fall → Winter) = 4 × SEASON_SEC
SEASON_SEC = 20.0

is_paused       = False
program_running = True

# --------------------------------------------------
# Input validation
# --------------------------------------------------
if direction_input not in ["cw", "ccw"]:
    raise ValueError("Direction must be 'cw' or 'ccw'.")

if speed_cm_s <= 0:
    raise ValueError("Speed must be positive.")

if radius_cm <= WHEEL_BASE_CM / 2.0 + 0.5:
    raise ValueError(f"Radius too small (min {WHEEL_BASE_CM / 2.0 + 0.5:.1f} cm).")

# --------------------------------------------------
# Season colors (R, G, B)
# --------------------------------------------------
SEASON_COLORS = [
    (180, 220, 255),  # Winter
    (120, 255, 140),  # Spring
    (255, 220,  80),  # Summer
    (255, 120,  20),  # Fall
]
SEASON_NAMES = ["Winter", "Spring", "Summer", "Fall"]

FULL_CYCLE_SEC = SEASON_SEC * len(SEASON_COLORS)   # 80 s for one full cycle


def get_season_color(elapsed_sec: float):
    """Return smoothly interpolated (R, G, B) based purely on elapsed seconds.

    One season lasts SEASON_SEC seconds, then fades into the next.
    The cycle repeats every FULL_CYCLE_SEC seconds (= 4 × SEASON_SEC = 80 s).
    Radius, speed, and laps have no effect on the color timing.
    """
    progress = (elapsed_sec % FULL_CYCLE_SEC) / FULL_CYCLE_SEC  # 0.0 → 1.0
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

    print("===== Circle Motion Settings =====")
    print(f"Radius: {radius_cm} cm  |  Speed: {speed_cm_s} cm/s  |  Direction: {direction_input}")
    print(f"Laps: {'infinite' if laps == 0 else laps}")
    print(f"Season timing: {SEASON_SEC:.0f} s per season  |  full cycle = {FULL_CYCLE_SEC:.0f} s")
    print("==================================")

    await robot.set_lights_on_rgb(128, 0, 255)
    await robot.play_note(Note.A5, 0.3)

    # --------------------------------------------------
    # Phase 1: Move straight from center to perimeter
    # --------------------------------------------------
    print(f"Phase 1: Moving forward {radius_cm} cm to perimeter...")
    await robot.move(radius_cm)
    print("Perimeter reached.")

    # --------------------------------------------------
    # Phase 2: Turn 90° to face the circle tangent
    # --------------------------------------------------
    print("Phase 2: Aligning to tangent...")
    if direction_input == "cw":
        await robot.turn_right(90)
    else:
        await robot.turn_left(90)
    print("Alignment complete.")

    # --------------------------------------------------
    # Phase 3: Circular motion — color changes every 20 s
    # --------------------------------------------------
    print("Phase 3: Starting circular motion.")
    print(f"  Color: Winter(0s) → Spring({SEASON_SEC:.0f}s) → "
          f"Summer({2*SEASON_SEC:.0f}s) → Fall({3*SEASON_SEC:.0f}s) → repeat")

    completed_laps   = 0
    elapsed_sec      = 0.0   # total seconds the robot has been moving (pauses excluded)
    last_season_idx  = -1

    while program_running:
        if laps > 0 and completed_laps >= laps:
            break

        if is_paused:
            await stop_robot(robot)
            await robot.set_lights_on_rgb(255, 0, 0)
            await robot.play_note(Note.C5, 0.2)

            while is_paused:
                print("Obstacle detected. Waiting 2 s before retrying...")
                await robot.wait(STOP_WAIT_SEC)

                is_paused = False
                await robot.set_lights_on_rgb(255, 165, 0)
                await robot.set_wheel_speeds(left_speed, right_speed)
                await robot.wait(0.2)

                if is_paused:
                    await stop_robot(robot)

            # Restore the season color for the current moment in time
            season_r, season_g, season_b = get_season_color(elapsed_sec)
            await robot.set_lights_on_rgb(season_r, season_g, season_b)
            print("Resuming circle motion.")

        await robot.set_wheel_speeds(left_speed, right_speed)
        await robot.wait(DT)
        elapsed_sec += DT

        # Update color — purely time-driven, nothing to do with radius or speed
        season_r, season_g, season_b = get_season_color(elapsed_sec)
        await robot.set_lights_on_rgb(season_r, season_g, season_b)

        # Print when a new season begins
        current_season_idx = int((elapsed_sec % FULL_CYCLE_SEC) / SEASON_SEC)
        if current_season_idx != last_season_idx:
            print(f"  [{SEASON_NAMES[current_season_idx]}]  t={elapsed_sec:.1f}s")
            last_season_idx = current_season_idx

        # Lap counting
        lap_time = (2 * 3.141592653589793 * radius_cm) / speed_cm_s
        if elapsed_sec > 0 and (elapsed_sec % lap_time) < DT:
            completed_laps += 1
            print(f"Completed lap {completed_laps}" + (f" / {laps}" if laps > 0 else ""))

    await stop_robot(robot)
    await robot.set_lights_on_rgb(0, 0, 255)
    await robot.play_note(Note.C6, 0.5)
    print("Program finished.")


robot.play()
