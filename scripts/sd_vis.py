#!/home/tom/sd-vis/venv/bin/python
import os, subprocess, tempfile, sys, threading, time, json, colorsys
from StreamDeck.DeviceManager import DeviceManager
from StreamDeck.ImageHelpers import PILHelper
from PIL import Image, ImageDraw

PYWAL_FILE = os.path.expanduser("~/.cache/wal/colors.json")

# Adjust saturation multiplier (1.0 = original, 1.5 = +50% saturated, 2.0 = double)
SATURATION_FACTOR = 1.6

def hex_to_rgb(hex_str, default=(0, 255, 128)):
    hex_str = hex_str.strip().lstrip('#')
    if len(hex_str) == 6:
        try:
            return (
                int(hex_str[0:2], 16),
                int(hex_str[2:4], 16),
                int(hex_str[4:6], 16)
            )
        except ValueError:
            pass
    return default

def saturate_rgb(rgb_tuple, factor=SATURATION_FACTOR):
    """Increases the saturation of an RGB tuple by the given factor."""
    r, g, b = [x / 255.0 for x in rgb_tuple]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    # Boost saturation and cap at 1.0
    s_boosted = min(1.0, max(0.0, s * factor))
    r_new, g_new, b_new = colorsys.hls_to_rgb(h, l, s_boosted)
    return (int(r_new * 255), int(g_new * 255), int(b_new * 255))

def get_current_colors():
    """Reads color1 (bottom) and color6 (top) from Pywal and boosts their saturation."""
    bottom_color = (0, 128, 255) # Fallback dominant
    top_color = (0, 255, 128)    # Fallback accent

    if os.path.exists(PYWAL_FILE):
        try:
            with open(PYWAL_FILE, "r") as f:
                data = json.load(f)
                colors = data.get("colors", {})
                
                # Dominant color for bottom (color1)
                c1 = colors.get("color1", "")
                if c1:
                    bottom_color = hex_to_rgb(c1, bottom_color)
                
                # Accent color for top (color6)
                c6 = colors.get("color6", "")
                if c6:
                    top_color = hex_to_rgb(c6, top_color)
        except Exception:
            pass

    # Apply saturation boost to both colors
    bottom_color = saturate_rgb(bottom_color)
    top_color = saturate_rgb(top_color)

    return bottom_color, top_color

def create_gradient_image(width, height, color_bottom, color_top):
    """Pre-computes a vertical gradient canvas from saturated Pywal color1 (bottom) to color6 (top)."""
    base = Image.new('RGB', (width, height))
    draw = ImageDraw.Draw(base)
    for y in range(height):
        t = y / max(height - 1, 1)
        r = int(color_top[0] * (1 - t) + color_bottom[0] * t)
        g = int(color_top[1] * (1 - t) + color_bottom[1] * t)
        b = int(color_top[2] * (1 - t) + color_bottom[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    return base

# Initialize Stream Deck
devices = DeviceManager().enumerate()
if not devices:
    print("Error: No Stream Deck found!")
    sys.exit(1)

deck = devices[0]
deck.open()
deck.reset()
deck.set_brightness(75)  # 75% brightness (0-100)

cols, rows = deck.KEY_COLS, deck.KEY_ROWS
key_w, key_h = deck.key_image_format()['size']
canvas_w, canvas_h = cols * key_w, rows * key_h

barCount = cols * 1

# CAVA Configuration
cava_config = f"""
[general]
framerate = 60
bars = {barCount}
mono_option = average
monstercat = 0
waves = 0
gravity = 100

[input]
method = pipewire
source = auto

[output]
method = raw
channels = mono
data_format = ascii
ascii_max_range = {canvas_h}
"""

with tempfile.NamedTemporaryFile('w', delete=False, suffix='.conf') as tmp:
    tmp.write(cava_config)
    config_path = tmp.name

latest_bars = [0] * barCount
running = True

def cava_reader(proc):
    global latest_bars, running
    while running and proc.poll() is None:
        line = proc.stdout.readline()
        if not line:
            continue
        line_str = line.strip()
        if not line_str:
            continue
        bars = [int(x) for x in line_str.split(';') if x.isdigit()]
        if len(bars) == barCount:
            latest_bars = bars

env = os.environ.copy()
env["PIPEWIRE_QUANTUM"] = "256/48000"
env["PULSE_LATENCY_MSEC"] = "10"

proc = subprocess.Popen(
    ["stdbuf", "-oL", "cava", "-p", config_path],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    env=env,
    text=True,
    bufsize=1
)

reader_thread = threading.Thread(target=cava_reader, args=(proc,), daemon=True)
reader_thread.start()

color_bottom, color_top = get_current_colors()
gradient_bg = create_gradient_image(canvas_w, canvas_h, color_bottom, color_top)
last_check_time = 0

try:
    while True:
        if proc.poll() is not None:
            break

        # Check color updates every 0.5s
        now = time.time()
        if now - last_check_time > 0.5:
            new_bottom, new_top = get_current_colors()
            if (new_bottom, new_top) != (color_bottom, color_top):
                color_bottom, color_top = new_bottom, new_top
                gradient_bg = create_gradient_image(canvas_w, canvas_h, color_bottom, color_top)
            last_check_time = now

        bars = list(latest_bars)

        # Create black canvas and white mask for bars
        canvas = Image.new('RGB', (canvas_w, canvas_h), 'black')
        mask = Image.new('L', (canvas_w, canvas_h), 0)
        mask_draw = ImageDraw.Draw(mask)

        bar_w = canvas_w / barCount

        for i, h in enumerate(bars):
            if h <= 0:
                continue
            bar_height = min(h, canvas_h)
            x0 = int(i * bar_w)
            x1 = int((i + 1) * bar_w) - 1
            y1 = canvas_h
            y0 = canvas_h - bar_height

            mask_draw.rectangle([x0, y0, x1, y1], fill=255)

        # Paste gradient through bar mask
        canvas.paste(gradient_bg, (0, 0), mask)

        for k in range(deck.key_count()):
            r, c = k // cols, k % cols
            crop = canvas.crop((c * key_w, r * key_h, (c + 1) * key_w, (r + 1) * key_h))
            key_image = PILHelper.to_native_format(deck, crop)
            deck.set_key_image(k, key_image)

        time.sleep(0.02)

except KeyboardInterrupt:
    pass
finally:
    running = False
    proc.terminate()
    if os.path.exists(config_path):
        os.remove(config_path)
    deck.reset()
    deck.close()