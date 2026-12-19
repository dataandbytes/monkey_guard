"""
Calibration helper — run on the Pi to find servo-to-screen mapping.
Aim the cannon at 4 corners of the camera frame and note the servo
angles; the script calculates the linear mapping.
"""

import sys
import serial
import time

import cv2


def prompt_angle(label):
    while True:
        try:
            val = int(input(f"  {label} servo angle (0-180): "))
            if 0 <= val <= 180:
                return val
        except ValueError:
            pass
        print("  Enter a number 0-180")


def main():
    port = input("Serial port (e.g. COM3 or /dev/ttyACM0): ").strip() or "/dev/ttyACM0"
    baud = 115200

    try:
        ser = serial.Serial(port, baud, timeout=2)
        time.sleep(2)
    except Exception as e:
        print(f"Could not open {port}: {e}")
        sys.exit(1)

    print("\nAim the cannon at the CENTRE of the camera frame.")
    input("Press Enter when ready ...")
    ser.write(b"H\n")
    time.sleep(0.5)

    pan_c = prompt_angle("Pan")
    tilt_c = prompt_angle("Tilt")
    ser.write(f"T{pan_c},{tilt_c}\n".encode())
    time.sleep(0.5)

    print("\nNow aim at TOP-LEFT corner of frame.")
    input("Press Enter when ready ...")
    pan_tl = prompt_angle("Pan")
    tilt_tl = prompt_angle("Tilt")

    print("\nNow aim at BOTTOM-RIGHT corner of frame.")
    input("Press Enter when ready ...")
    pan_br = prompt_angle("Pan")
    tilt_br = prompt_angle("Tilt")

    # Compute linear mapping
    # pan goes from pan_tl (left) to pan_br (right) across 640 px
    # tilt goes from tilt_tl (top) to tilt_br (bottom) across 480 px
    pan_per_px = (pan_br - pan_tl) / 640.0
    tilt_per_px = (tilt_br - tilt_tl) / 480.0

    print("\n=== CALIBRATION RESULT ===")
    print(f"Add to your config.json:")
    print(f'  "servo_pan_min": {min(pan_tl, pan_br)},')
    print(f'  "servo_pan_max": {max(pan_tl, pan_br)},')
    print(f'  "servo_tilt_min": {min(tilt_tl, tilt_br)},')
    print(f'  "servo_tilt_max": {max(tilt_tl, tilt_br)},')
    print(f'  "cannon_home_pan": {pan_c},')
    print(f'  "cannon_home_tilt": {tilt_c}')

    ser.write(b"H\n")
    ser.close()


if __name__ == "__main__":
    main()
