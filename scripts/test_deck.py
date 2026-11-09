import time
from StreamDeck.DeviceManager import DeviceManager
from StreamDeck.ImageHelpers import PILHelper
from PIL import Image, ImageDraw

devices = DeviceManager().enumerate()
if not devices:
    print("NO STREAM DECK FOUND! Check USB connection / udev rules.")
    exit(1)

deck = devices[0]
deck.open()
deck.reset()

print(f"Testing device: {deck.deck_type()}")

# Determine device properties
key_w, key_h = deck.key_image_format()['size']

# Create a solid bright red key image
img_red = Image.new('RGB', (key_w, key_h), 'red')
native_red = PILHelper.to_native_format(deck, img_red)

# Create a solid bright blue key image
img_blue = Image.new('RGB', (key_w, key_h), 'blue')
native_blue = PILHelper.to_native_format(deck, img_blue)

try:
    print("Writing colors to keys... (Press Ctrl+C to stop)")
    while True:
        # Flash even keys Red, odd keys Blue
        for k in range(deck.key_count()):
            deck.set_key_image(k, native_red if k % 2 == 0 else native_blue)
        time.sleep(0.5)

        # Invert
        for k in range(deck.key_count()):
            deck.set_key_image(k, native_blue if k % 2 == 0 else native_red)
        time.sleep(0.5)

except KeyboardInterrupt:
    deck.reset()
    deck.close()
    print("Test finished.")