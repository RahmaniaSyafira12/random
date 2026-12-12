import turtle
import colorsys
import math
import random

random.seed(7)
TILT = 0.45
BG = (3 / 255, 3 / 255, 11 / 255)

screen = turtle.Screen()
screen.setup(780, 480)
screen.bgcolor("#03030b")
screen.colormode(1.0)
screen.tracer(0)

t = turtle.Turtle()
t.hideturtle()
t.speed(0)
t.penup()

star_t = turtle.Turtle()
star_t.hideturtle()
star_t.speed(0)
star_t.penup()


def glow(h, v=1.0):
    return colorsys.hsv_to_rgb(h % 1, 0.7, v)


def mix(color, k):
    """Campur warna dengan latar belakang. k=0 hilang, k=1 warna penuh."""
    k = max(0.0, min(1.0, k))
    return tuple(BG[i] + (color[i] - BG[i]) * k for i in range(3))


def place(x, y):
    y *= 0.55
    c, s = math.cos(TILT), math.sin(TILT)
    t.goto(x * c - y * s, x * s + y * c)


def dust():
    for _ in range(700):
        r = random.gauss(0, 120)
        a = random.uniform(0, 6.283)
        place(r * math.cos(a), r * math.sin(a))
        t.dot(random.randint(2, 4), glow(0.7, 0.3))


def arms(count):
    for i in range(count):
        for k in range(4):
            d = i / count
            a = k * math.pi / 2 + d * 5.5
            r = 10 + d * 290
            s = 4 + d * 26
            x = r * math.cos(a) + random.gauss(0, s)
            y = r * math.sin(a) + random.gauss(0, s)
            place(x, y)
            hue = 0.13 - d * 0.55
            v = random.uniform(0.6, 1)
            size = random.randint(2, 4)
            t.dot(size, glow(hue, v))


def core():
    for _ in range(260):
        r = random.gauss(0, 26)
        a = random.uniform(0, 6.283)
        place(r * math.cos(a), r * math.sin(a))
        t.dot(random.randint(2, 5), glow(0.12))

def di_galaksi(x, y):
    c, s = math.cos(-TILT), math.sin(-TILT)
    xr = x * c - y * s
    yr = x * s + y * c
    return (xr / 190) ** 2 + (yr / 105) ** 2 < 1

star_data = []
while len(star_data) < 110:
    x = random.randint(-385, 385)
    y = random.randint(-235, 235)
    if di_galaksi(x, y):
        continue  

    hue = random.choice([0.60, 0.58, 0.12, 0.08, 0.0])  
    sat = random.uniform(0.08, 0.45)
    size = random.uniform(1.5, 4.2)
    star_data.append({
        "x": x,
        "y": y,
        "size": size,
        "color": colorsys.hsv_to_rgb(hue, sat, 1.0),
        "speed": random.uniform(0.05, 0.22),
        "phase": random.uniform(0, 6.283),
        "big": size > 3.3,
    })

frame = 0

def animate_stars():
    global frame
    frame += 1
    star_t.clear()

    for s in star_data:
        b = 0.5 + 0.5 * math.sin(frame * s["speed"] + s["phase"])
        b = 0.1 + 0.9 * (b ** 2)

        x, y, col, size = s["x"], s["y"], s["color"], s["size"]
        star_t.goto(x, y)

        for scale, k in ((4.5, 0.07), (3.0, 0.18), (1.8, 0.40)):
            d = max(1, int(size * scale * (0.6 + 0.4 * b)))
            star_t.dot(d, mix(col, k * b))

        # inti bintang
        star_t.dot(max(1, int(size)), mix(col, 0.4 + 0.6 * b))

        if s["big"]:
            L = 14 * b
            star_t.pensize(1)
            star_t.pencolor(mix(col, 0.7 * b))
            for dx, dy in ((L, 0), (0, L)):
                star_t.penup()
                star_t.goto(x - dx, y - dy)
                star_t.pendown()
                star_t.goto(x + dx, y + dy)
            star_t.penup()

    screen.update()
    screen.ontimer(animate_stars, 40)

dust()
arms(900)
core()
t.goto(0, 0)
t.dot(26, "#fff3c4")

animate_stars()
turtle.done()