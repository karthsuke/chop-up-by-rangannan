import sys
import time
import math
import os
import random
import mediapipe as mp
import cv2
import pygame

# ---------------- INIT ----------------
pygame.init()
pygame.mixer.init()

WIDTH = 900
HEIGHT = 650
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("rangannan - Nose Edition")
clock = pygame.time.Clock()

pygame.mouse.set_visible(False)

# ---------------- MEDIAPIPE (delayed init) ----------------
mp_face_mesh = None
face_mesh = None
cap = None

# ---------------- ASSETS ----------------
base_path = os.path.dirname(__file__)
assets_path = os.path.join(base_path, "assets")


def load_img(name):
    img = pygame.image.load(os.path.join(assets_path, name)).convert_alpha()
    return pygame.transform.scale(img, (100, 100))


mango_img = load_img("mango.png")
apple_img = load_img("apple.png")
banana_img = load_img("banana.png")
bomb_img = load_img("bomb.png")

background_img = pygame.image.load(
    os.path.join(assets_path, "background.png")
).convert()
background_img = pygame.transform.scale(background_img, (WIDTH, HEIGHT))

# Home screen image
homescreen_img = pygame.image.load(
    os.path.join(assets_path, "homescreen.png")
).convert()
homescreen_img = pygame.transform.scale(homescreen_img, (WIDTH, HEIGHT))

# Optional sounds (put inside assets folder)
slice_sound = pygame.mixer.Sound(os.path.join(assets_path, "slice.wav"))
bomb_sound = pygame.mixer.Sound(os.path.join(assets_path, "bomb.wav"))
win_sound = pygame.mixer.Sound(os.path.join(assets_path, "win.wav"))

# Adjust sound volumes
slice_sound.set_volume(0.2)  # Decreased by 80%
# Already at max (increased by 80% would exceed 1.0)
bomb_sound.set_volume(1.0)

# Background music for gameplay
pygame.mixer.music.load(os.path.join(assets_path, "gamesong.wav"))
pygame.mixer.music.set_volume(0.5)  # 50% volume

# ---------------- GAME VARIABLES ----------------
gravity = 0.45
fruits = []
spawn_timer = 0
score = 0
level = 1

font = pygame.font.SysFont(None, 40)
large_font = pygame.font.SysFont(None, 60)

game_state = "home"  # Can be: "home", "intro", "playing"
game_over = False
game_win = False
slice_flash = 0
slice_timer = 0
game_over_timer = 0  # Timer to delay game over screen
blink_timer = 0  # For blinking text
intro_video = None
video_finished = False

# ---------------- NOSE CONTROL ----------------
cursor_x = WIDTH // 2
cursor_y = HEIGHT // 2
prev_nose_x, prev_nose_y = None, None
blink_cooldown = 0

sensitivity_x = 12
sensitivity_y = 18
smooth_factor = 0.6

blink_detected = False


def eye_aspect_ratio(landmarks, eye_points, w, h):
    pts = []
    for p in eye_points:
        x = int(landmarks[p].x * w)
        y = int(landmarks[p].y * h)
        pts.append((x, y))

    v1 = math.dist(pts[1], pts[5])
    v2 = math.dist(pts[2], pts[4])
    h_dist = math.dist(pts[0], pts[3])
    return (v1 + v2) / (2.0 * h_dist)


# ---------------- RECIPES ----------------
recipes = [
    {"mango": 2, "apple": 1},
    {"mango": 1, "apple": 1, "banana": 2},
    {"banana": 3, "apple": 2},
]

required_recipe = recipes[level - 1]
cut_fruits = {k: 0 for k in required_recipe}

# ---------------- FRUIT CLASS ----------------


class Fruit:
    def __init__(self):
        self.x = random.randint(100, WIDTH - 100)
        self.y = HEIGHT + 50
        self.speed_x = random.uniform(-4, 4)
        self.speed_y = random.uniform(-20, -15)
        self.type = random.choice(["mango", "apple", "banana", "bomb"])

    def update(self):
        self.speed_y += gravity
        self.x += self.speed_x
        self.y += self.speed_y

    def draw(self):
        img = {
            "mango": mango_img,
            "apple": apple_img,
            "banana": banana_img,
            "bomb": bomb_img,
        }[self.type]
        screen.blit(img, (int(self.x), int(self.y)))

    def off_screen(self):
        return self.y > HEIGHT + 60

    def sliced(self, cursor, radius):
        return math.dist((self.x, self.y), cursor) < radius


# ---------------- MAIN LOOP ----------------
running = True
while running:
    dt = clock.tick(60)
    blink_timer += dt

    # -------- Events --------
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    # -------- HOME SCREEN --------
    if game_state == "home":
        screen.blit(homescreen_img, (0, 0))

        # Blinking "Press ENTER to Start" text
        if (blink_timer // 500) % 2 == 0:  # Blink every 500ms
            enter_text = large_font.render(
                "Press ENTER to Start", True, (255, 255, 255))
            text_rect = enter_text.get_rect(center=(WIDTH // 2, HEIGHT - 100))
            screen.blit(enter_text, text_rect)

        keys = pygame.key.get_pressed()
        if keys[pygame.K_RETURN]:
            game_state = "intro"
            # Load and start intro video
            intro_video = cv2.VideoCapture(
                os.path.join(assets_path, "intro.mp4"))

        pygame.display.flip()
        continue

    # -------- INTRO VIDEO --------
    elif game_state == "intro":
        ret, frame = intro_video.read()

        if not ret or frame is None:
            # Video finished
            intro_video.release()
            game_state = "playing"

            # Initialize mediapipe and camera NOW
            mp_face_mesh = mp.solutions.face_mesh
            face_mesh = mp_face_mesh.FaceMesh(refine_landmarks=True)
            cap = cv2.VideoCapture(0)

            # Start background music
            pygame.mixer.music.play(-1)  # -1 means loop forever

            pygame.display.flip()
            continue

        # Display video frame
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        frame = cv2.resize(frame, (WIDTH, HEIGHT))
        frame = pygame.surfarray.make_surface(frame.swapaxes(0, 1))
        screen.blit(frame, (0, 0))

        pygame.display.flip()
        continue

    # -------- GAMEPLAY (existing code) --------
    spawn_timer += dt
    blink_detected = False

    # -------- Webcam Processing --------
    ret, frame = cap.read()
    if not ret:
        print("Camera not detected")
        break

    frame = cv2.flip(frame, 1)
    h, w, _ = frame.shape
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = face_mesh.process(rgb)

    if results.multi_face_landmarks:
        landmarks = results.multi_face_landmarks[0].landmark

        nose = landmarks[1]
        nose_x = nose.x * w
        nose_y = nose.y * h

        if prev_nose_x is not None:
            dx = (nose_x - prev_nose_x) * sensitivity_x * smooth_factor
            dy = (nose_y - prev_nose_y) * sensitivity_y * smooth_factor

            cursor_x += dx
            cursor_y += dy

            cursor_x = max(0, min(WIDTH, cursor_x))
            cursor_y = max(0, min(HEIGHT, cursor_y))

        prev_nose_x, prev_nose_y = nose_x, nose_y

        left_eye = [33, 160, 158, 133, 153, 144]
        ear = eye_aspect_ratio(landmarks, left_eye, w, h)

        if ear < 0.20 and time.time() - blink_cooldown > 0.8:
            blink_detected = True
            blink_cooldown = time.time()

    if slice_timer > 0:
        slice_timer -= dt

    # Only play slice sound when game is active
    if blink_detected and not game_over and not game_win:
        slice_timer = 150
        slice_sound.play()

    slice_radius = 70 if slice_timer > 0 else 30

    # -------- GAME LOGIC --------
    if not game_over and not game_win:

        if spawn_timer > max(800 - level * 100, 400):
            fruits.append(Fruit())
            spawn_timer = 0

        screen.blit(background_img, (0, 0))

        for fruit in fruits[:]:
            fruit.update()
            fruit.draw()

            if fruit.off_screen():
                fruits.remove(fruit)

            elif slice_timer > 0 and fruit.sliced((cursor_x, cursor_y), slice_radius):
                slice_flash = 6

                if fruit.type == "bomb":
                    # Play bomb sound and ensure enough time for it to play
                    bomb_sound.play()
                    game_over = True
                    # Get sound length and add buffer time (minimum 2 seconds)
                    try:
                        sound_length_ms = bomb_sound.get_length() * 1000
                        game_over_timer = max(sound_length_ms + 500, 2000)
                    except:
                        game_over_timer = 2000  # Fallback to 2 seconds
                elif fruit.type not in required_recipe:
                    # Play bomb sound for wrong fruit too
                    bomb_sound.play()
                    game_over = True
                    try:
                        sound_length_ms = bomb_sound.get_length() * 1000
                        game_over_timer = max(sound_length_ms + 500, 2000)
                    except:
                        game_over_timer = 2000
                else:
                    cut_fruits[fruit.type] += 1
                    score += 1

                fruits.remove(fruit)

        if all(cut_fruits[k] >= required_recipe[k] for k in required_recipe):
            win_sound.play()
            game_win = True

        # UI
        score_text = font.render(f"Score: {score}", True, (255, 255, 255))
        level_text = font.render(f"Level: {level}", True, (255, 255, 255))
        screen.blit(score_text, (20, 20))
        screen.blit(level_text, (20, 60))

        y_offset = 120
        for item, amount in required_recipe.items():
            txt = font.render(
                f"{item}: {cut_fruits[item]}/{amount}", True, (255, 255, 255))
            screen.blit(txt, (20, y_offset))
            y_offset += 40

        # Cursor
        pygame.draw.circle(screen, (255, 255, 255),
                           (int(cursor_x), int(cursor_y)), 10)

        if slice_flash > 0:
            pygame.draw.circle(screen, (255, 255, 255),
                               (int(cursor_x), int(cursor_y)), 100, 3)
            slice_flash -= 1

    elif game_over:
        # Countdown the timer
        if game_over_timer > 0:
            game_over_timer -= dt
            # Continue showing game screen during delay
            screen.blit(background_img, (0, 0))
            for fruit in fruits:
                fruit.draw()

            # UI
            score_text = font.render(f"Score: {score}", True, (255, 255, 255))
            level_text = font.render(f"Level: {level}", True, (255, 255, 255))
            screen.blit(score_text, (20, 20))
            screen.blit(level_text, (20, 60))

            y_offset = 120
            for item, amount in required_recipe.items():
                txt = font.render(
                    f"{item}: {cut_fruits[item]}/{amount}", True, (255, 255, 255))
                screen.blit(txt, (20, y_offset))
                y_offset += 40
        else:
            # Show game over screen
            screen.fill((150, 0, 0))
            over = font.render("GAME OVER - Press R", True, (255, 255, 255))
            screen.blit(over, (WIDTH//2 - 150, HEIGHT//2))

            keys = pygame.key.get_pressed()
            if keys[pygame.K_r]:
                fruits.clear()
                score = 0
                game_over = False
                game_over_timer = 0
                cut_fruits = {k: 0 for k in required_recipe}

    elif game_win:
        screen.fill((0, 120, 0))
        win = font.render("LEVEL COMPLETE! Press N", True, (255, 255, 255))
        screen.blit(win, (WIDTH//2 - 200, HEIGHT//2))

        keys = pygame.key.get_pressed()
        if keys[pygame.K_n]:
            level += 1
            if level > len(recipes):
                level = 1
            required_recipe = recipes[level - 1]
            cut_fruits = {k: 0 for k in required_recipe}
            fruits.clear()
            game_win = False

    pygame.display.flip()

# -------- CLEANUP --------
pygame.mixer.music.stop()
if cap is not None:
    cap.release()
if intro_video is not None:
    intro_video.release()
cv2.destroyAllWindows()
pygame.quit()
sys.exit()
