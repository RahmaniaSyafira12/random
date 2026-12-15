"""
Hand Gesture Catching Game (with sprite assets)
Move your hand left/right in front of the webcam to move the basket.
Catch the fruits, avoid the bombs.

Windows:
  "Catch Game"  -> the game itself
  "Camera"      -> your webcam with hand tracking (small preview)

Controls: q = quit, r = restart, c = show/hide camera window, m = mute/unmute

Folder layout (keep the assets folder next to this file):
  catch_game.py
  assets/  apple.png orange.png lemon.png strawberry.png bomb.png basket.png background.png
           catch.wav bomb.wav gameover.wav music.wav

Install: python -m pip install mediapipe==0.10.21 opencv-python pygame
"""

import os
import random
import time

import cv2
import numpy as np
import mediapipe as mp

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
try:
    import pygame
    AUDIO_OK = True
except ImportError:
    AUDIO_OK = False

# Game window size
WIDTH, HEIGHT = 720, 480
BASKET_W, BASKET_H = 130, 22       # catch area (invisible), top of the basket
START_LIVES = 3

# Camera preview size
CAM_W, CAM_H = 320, 240

# Sprite sizes (pixels)
ITEM_SIZE = 48
ITEM_RADIUS = 18                   # collision radius
BASKET_SPRITE_W, BASKET_SPRITE_H = 150, 70

SFX_VOLUME = 0.7
MUSIC_VOLUME = 0.35

FRUITS = ["apple", "orange", "lemon", "strawberry"]

ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils


# ---------------------------------------------------------------- assets
def load_sprite(name, size=None):
    """Load assets/<name>.png as BGRA. Returns None if the file is missing."""
    path = os.path.join(ASSET_DIR, name + ".png")
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        return None
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    if size is not None:
        img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
    return img


def load_all_assets():
    assets = {"fruits": {}, "bomb": None, "basket": None, "background": None}
    for f in FRUITS:
        assets["fruits"][f] = load_sprite(f, (ITEM_SIZE, ITEM_SIZE))
    assets["bomb"] = load_sprite("bomb", (ITEM_SIZE, ITEM_SIZE))
    assets["basket"] = load_sprite("basket", (BASKET_SPRITE_W, BASKET_SPRITE_H))

    bg = load_sprite("background", (WIDTH, HEIGHT))
    if bg is None:
        bg = make_gradient_background()
    else:
        bg = bg[:, :, :3].copy()
    assets["background"] = bg

    missing = [k for k, v in assets["fruits"].items() if v is None]
    if assets["bomb"] is None:
        missing.append("bomb")
    if assets["basket"] is None:
        missing.append("basket")
    if missing:
        print("Missing sprites (using simple shapes instead):", ", ".join(missing))
        print("Looked in:", ASSET_DIR)
    return assets


def make_gradient_background():
    bg = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    for y in range(HEIGHT):
        shade = int(25 + 35 * y / HEIGHT)
        bg[y, :] = (shade + 15, shade, max(shade - 10, 0))
    return bg


def overlay(canvas, sprite, x, y):
    """Alpha blend a BGRA sprite onto canvas with its top-left at (x, y)."""
    h, w = sprite.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, WIDTH), min(y + h, HEIGHT)
    if x0 >= x1 or y0 >= y1:
        return
    part = sprite[y0 - y:y1 - y, x0 - x:x1 - x]
    alpha = part[:, :, 3:4].astype(np.float32) / 255.0
    region = canvas[y0:y1, x0:x1].astype(np.float32)
    blended = part[:, :, :3].astype(np.float32) * alpha + region * (1 - alpha)
    canvas[y0:y1, x0:x1] = blended.astype(np.uint8)


# ---------------------------------------------------------------- audio
def init_audio():
    """Returns an audio dict, or None if sound is unavailable."""
    if not AUDIO_OK:
        print("pygame is not installed, so the game runs without sound.")
        print("To enable sound: python -m pip install pygame")
        return None
    try:
        pygame.mixer.init()
    except pygame.error as e:
        print("Could not open the audio device, running without sound:", e)
        return None

    audio = {"sfx": {}, "music": False, "muted": False}
    for name in ("catch", "bomb", "gameover"):
        path = os.path.join(ASSET_DIR, name + ".wav")
        if os.path.exists(path):
            snd = pygame.mixer.Sound(path)
            snd.set_volume(SFX_VOLUME)
            audio["sfx"][name] = snd
        else:
            print("Missing sound:", path)

    music_path = os.path.join(ASSET_DIR, "music.wav")
    if os.path.exists(music_path):
        pygame.mixer.music.load(music_path)
        pygame.mixer.music.set_volume(MUSIC_VOLUME)
        audio["music"] = True
    else:
        print("Missing music:", music_path)
    return audio


def play_sfx(audio, name):
    if audio and not audio["muted"] and name in audio["sfx"]:
        audio["sfx"][name].play()


def start_music(audio):
    if audio and audio["music"]:
        pygame.mixer.music.play(-1)  # -1 = loop forever


def stop_music(audio, fade_ms=0):
    if audio and audio["music"]:
        if fade_ms:
            pygame.mixer.music.fadeout(fade_ms)
        else:
            pygame.mixer.music.stop()


def toggle_mute(audio):
    if not audio:
        return
    audio["muted"] = not audio["muted"]
    if audio["music"]:
        pygame.mixer.music.set_volume(0.0 if audio["muted"] else MUSIC_VOLUME)


# ---------------------------------------------------------------- game
def new_game():
    return {
        "score": 0,
        "lives": START_LIVES,
        "items": [],
        "last_spawn": time.time(),
        "start": time.time(),
        "basket_x": WIDTH // 2,
        "over": False,
    }


def spawn_item(elapsed):
    # Bombs become more common and items fall faster as time goes on
    bomb_chance = min(0.15 + elapsed / 200, 0.4)
    is_bomb = random.random() < bomb_chance
    return {
        "x": random.randint(40, WIDTH - 40),
        "y": -30,
        "vy": random.uniform(4, 7) + min(elapsed / 15, 8),
        "kind": "bomb" if is_bomb else "fruit",
        "fruit": random.choice(FRUITS),
    }


def draw_item(canvas, it, assets):
    sprite = assets["bomb"] if it["kind"] == "bomb" else assets["fruits"][it["fruit"]]
    cx, cy = int(it["x"]), int(it["y"])

    if sprite is not None:
        overlay(canvas, sprite, cx - ITEM_SIZE // 2, cy - ITEM_SIZE // 2)
        return

    # Fallback shapes when the sprite file is missing
    if it["kind"] == "fruit":
        cv2.circle(canvas, (cx, cy), ITEM_RADIUS, (60, 220, 90), -1)
        cv2.circle(canvas, (cx, cy), ITEM_RADIUS, (20, 120, 40), 3)
    else:
        cv2.circle(canvas, (cx, cy), ITEM_RADIUS, (40, 40, 220), -1)
        cv2.circle(canvas, (cx, cy), ITEM_RADIUS, (10, 10, 120), 3)


def draw_basket(canvas, bx, basket_y, assets):
    sprite = assets["basket"]
    if sprite is not None:
        overlay(canvas, sprite, bx - BASKET_SPRITE_W // 2, basket_y - 12)
    else:
        cv2.rectangle(canvas,
                      (bx - BASKET_W // 2, basket_y),
                      (bx + BASKET_W // 2, basket_y + BASKET_H),
                      (255, 180, 50), -1)


def put_text(canvas, text, org, scale, color, thickness=2):
    """Text with a dark outline so it stays readable on a bright background."""
    cv2.putText(canvas, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale,
                (30, 30, 30), thickness + 3, cv2.LINE_AA)
    cv2.putText(canvas, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale,
                color, thickness, cv2.LINE_AA)


def main():
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    assets = load_all_assets()
    audio = init_audio()
    start_music(audio)
    cv2.namedWindow("Catch Game", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Catch Game", WIDTH, HEIGHT)

    game = new_game()
    basket_y = HEIGHT - 60
    show_camera = True
    cam_open = False

    with mp_hands.Hands(
        max_num_hands=1,
        min_detection_confidence=0.6,
        min_tracking_confidence=0.6,
    ) as hands:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break

            frame = cv2.flip(frame, 1)  # mirror so it feels natural

            # Detect hand
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = hands.process(rgb)
            hand_found = False

            if result.multi_hand_landmarks:
                hand_found = True
                lm = result.multi_hand_landmarks[0]
                mp_draw.draw_landmarks(frame, lm, mp_hands.HAND_CONNECTIONS)

                # Landmark 9 = base of middle finger, a stable "palm center"
                target_x = lm.landmark[9].x * WIDTH
                # Smooth the movement so the basket does not jitter
                game["basket_x"] += (target_x - game["basket_x"]) * 0.35

            # Game logic
            if not game["over"]:
                now = time.time()
                elapsed = now - game["start"]

                interval = max(1.2 - elapsed / 120, 0.45)
                if now - game["last_spawn"] > interval:
                    game["items"].append(spawn_item(elapsed))
                    game["last_spawn"] = now

                left = game["basket_x"] - BASKET_W / 2
                right = game["basket_x"] + BASKET_W / 2

                remaining = []
                for it in game["items"]:
                    it["y"] += it["vy"]

                    caught = (
                        it["y"] + ITEM_RADIUS >= basket_y
                        and it["y"] - ITEM_RADIUS <= basket_y + BASKET_H
                        and left <= it["x"] <= right
                    )

                    if caught:
                        if it["kind"] == "fruit":
                            game["score"] += 1
                            play_sfx(audio, "catch")
                        else:
                            game["lives"] -= 1
                            play_sfx(audio, "bomb")
                        continue

                    if it["y"] - ITEM_SIZE > HEIGHT:
                        continue  # fell off screen

                    remaining.append(it)
                game["items"] = remaining

                if game["lives"] <= 0:
                    game["over"] = True
                    stop_music(audio, 600)
                    play_sfx(audio, "gameover")

            # Draw the game on its own canvas
            canvas = assets["background"].copy()

            for it in game["items"]:
                draw_item(canvas, it, assets)

            draw_basket(canvas, int(game["basket_x"]), basket_y, assets)

            put_text(canvas, f"Score: {game['score']}", (15, 35), 0.9, (255, 255, 255))
            put_text(canvas, f"Lives: {max(game['lives'], 0)}", (15, 70), 0.8, (90, 90, 255))

            if not hand_found and not game["over"]:
                put_text(canvas, "Show your hand to the camera",
                         (WIDTH // 2 - 200, 40), 0.75, (0, 255, 255))

            if game["over"]:
                dim = canvas.copy()
                cv2.rectangle(dim, (0, 0), (WIDTH, HEIGHT), (0, 0, 0), -1)
                canvas = cv2.addWeighted(dim, 0.45, canvas, 0.55, 0)
                put_text(canvas, "GAME OVER",
                         (WIDTH // 2 - 140, HEIGHT // 2 - 15), 1.6, (60, 60, 255), 4)
                put_text(canvas, "Press R to restart, Q to quit",
                         (WIDTH // 2 - 190, HEIGHT // 2 + 30), 0.75, (255, 255, 255))

            cv2.imshow("Catch Game", canvas)

            # Separate camera window
            if show_camera:
                cam_view = cv2.resize(frame, (CAM_W, CAM_H))
                if not cam_open:
                    cv2.namedWindow("Camera", cv2.WINDOW_NORMAL)
                    cv2.resizeWindow("Camera", CAM_W, CAM_H)
                    cam_open = True
                cv2.imshow("Camera", cam_view)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("r"):
                game = new_game()
                stop_music(audio)
                start_music(audio)
            if key == ord("m"):
                toggle_mute(audio)
            if key == ord("c"):
                show_camera = not show_camera
                if not show_camera:
                    cv2.destroyWindow("Camera")
                    cam_open = False

    cap.release()
    cv2.destroyAllWindows()
    if audio:
        pygame.mixer.quit()


if __name__ == "__main__":
    main()