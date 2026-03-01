import asyncio
import pygame
import random
import csv
import button

# ── Animation frame counts (replaces os.listdir for WASM) ────────────────────
FRAME_COUNTS = {
    'player': {'Idle': 5, 'Run': 6, 'Jump': 1, 'Death': 8},
    'enemy':  {'Idle': 5, 'Run': 6, 'Jump': 1, 'Death': 8},
}

# ── Constants ─────────────────────────────────────────────────────────────────
SCREEN_WIDTH = 800
SCREEN_HEIGHT = 640
FPS = 60
GRAVITY = 0.75
SCROLL_THRESH = 200
ROWS = 16
COLS = 150
TILE_SIZE = SCREEN_HEIGHT // ROWS   # 40
TILE_TYPES = 21
MAX_LEVELS = 3

BG = (144, 201, 120)
RED = (255,   0,   0)
WHITE = (255, 255, 255)
GREEN = (0, 255,   0)
BLACK = (0,   0,   0)
PINK = (235,  65,  54)

# ── Module-level globals (assigned inside main()) ─────────────────────────────
screen = None
img_list = []
bullet_img = None
grenade_img = None
item_boxes = {}
jump_fx = None
shot_fx = None
grenade_fx = None
player = None
world = None
screen_scroll = 0
bg_scroll = 0
level = 1
start_game = False
start_intro = False
moving_left = False
moving_right = False
shoot = False
grenade = False
grenade_thrown = False
health_bar = None
game_won = False
confirm_restart = False

enemy_group = None
bullet_group = None
grenade_group = None
explosion_group = None
item_box_group = None
decoration_group = None
water_group = None
exit_group = None


# ── Helpers ───────────────────────────────────────────────────────────────────
def draw_text(text, fnt, colour, x, y):
    screen.blit(fnt.render(text, True, colour), (x, y))


def draw_bg(sky, mountain, pine1, pine2):
    screen.fill(BG)
    w = sky.get_width()
    for i in range(5):
        bx = i * w
        screen.blit(sky,      (bx - bg_scroll * 0.5, 0))
        screen.blit(mountain, (bx - bg_scroll * 0.6,
                               SCREEN_HEIGHT - mountain.get_height() - 300))
        screen.blit(pine1,    (bx - bg_scroll * 0.7,
                               SCREEN_HEIGHT - pine1.get_height() - 150))
        screen.blit(pine2,    (bx - bg_scroll * 0.8,
                               SCREEN_HEIGHT - pine2.get_height()))


def reset_level():
    enemy_group.empty()
    bullet_group.empty()
    grenade_group.empty()
    explosion_group.empty()
    item_box_group.empty()
    decoration_group.empty()
    water_group.empty()
    exit_group.empty()
    data = [[-1] * COLS for _ in range(ROWS)]
    return data


def load_level(lv):
    data = reset_level()
    with open(f'level{lv}_data.csv', newline='') as f:
        reader = csv.reader(f, delimiter=',')
        for x, row in enumerate(reader):
            for y, tile in enumerate(row):
                data[x][y] = int(tile)
    w = World()
    p, hb = w.process_data(data)
    return w, p, hb


def draw_confirm_dialog(fnt):
    """Draw the in-game restart confirmation overlay.
    Returns the Yes and No pygame.Rect objects (for hit-testing)."""
    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 160))
    screen.blit(overlay, (0, 0))

    panel_w, panel_h = 380, 160
    panel_x = SCREEN_WIDTH // 2 - panel_w // 2
    panel_y = SCREEN_HEIGHT // 2 - panel_h // 2
    pygame.draw.rect(screen, (30, 30, 50),  (panel_x, panel_y,
                     panel_w, panel_h), border_radius=12)
    pygame.draw.rect(screen, WHITE, (panel_x, panel_y,
                     panel_w, panel_h), 2, border_radius=12)

    title = fnt.render('Restart current level?', True, WHITE)
    screen.blit(title, (SCREEN_WIDTH // 2 -
                title.get_width() // 2, panel_y + 18))

    yes_rect = pygame.Rect(SCREEN_WIDTH // 2 - 115, panel_y + 90, 100, 42)
    no_rect = pygame.Rect(SCREEN_WIDTH // 2 + 15, panel_y + 90, 100, 42)
    mx, my = pygame.mouse.get_pos()

    pygame.draw.rect(screen, (60, 170, 60) if yes_rect.collidepoint(mx, my) else (40, 120, 40),
                     yes_rect, border_radius=8)
    pygame.draw.rect(screen, (190, 55, 55) if no_rect.collidepoint(mx, my) else (140, 40, 40),
                     no_rect,  border_radius=8)

    yt = fnt.render('Yes', True, WHITE)
    nt = fnt.render('No',  True, WHITE)
    screen.blit(yt, (yes_rect.centerx - yt.get_width() //
                2, yes_rect.centery - yt.get_height() // 2))
    screen.blit(nt, (no_rect.centerx - nt.get_width() //
                2, no_rect.centery - nt.get_height() // 2))

    return yes_rect, no_rect
# ── Sprite classes ────────────────────────────────────────────────────────────
# =============================================================================


class Soldier(pygame.sprite.Sprite):
    def __init__(self, char_type, x, y, scale, speed, ammo, grenades):
        pygame.sprite.Sprite.__init__(self)
        self.alive = True
        self.char_type = char_type
        self.speed = speed
        self.ammo = ammo
        self.start_ammo = ammo
        self.shoot_cooldown = 0
        self.grenades = grenades
        self.health = 100
        self.max_health = self.health
        self.direction = 1
        self.vel_y = 0
        self.jump = False
        self.in_air = True
        self.flip = False
        self.animation_list = []
        self.frame_index = 0
        self.action = 0
        self.update_time = pygame.time.get_ticks()
        self.move_counter = 0
        self.vision = pygame.Rect(0, 0, 150, 20)
        self.idling = False
        self.idling_counter = 0

        for animation in ['Idle', 'Run', 'Jump', 'Death']:
            temp_list = []
            for i in range(FRAME_COUNTS[self.char_type][animation]):
                img = pygame.image.load(
                    f'img/{self.char_type}/{animation}/{i}.png').convert_alpha()
                img = pygame.transform.scale(
                    img, (int(img.get_width() * scale),
                          int(img.get_height() * scale)))
                temp_list.append(img)
            self.animation_list.append(temp_list)

        self.image = self.animation_list[self.action][self.frame_index]
        self.rect = self.image.get_rect()
        self.rect.center = (x, y)
        self.width = self.image.get_width()
        self.height = self.image.get_height()

    def update(self):
        self.update_animation()
        self.check_alive()
        if self.shoot_cooldown > 0:
            self.shoot_cooldown -= 1

    def move(self, moving_left, moving_right):
        global screen_scroll
        dx = dy = 0
        if moving_left:
            dx = -self.speed
            self.flip = True
            self.direction = -1
        if moving_right:
            dx = self.speed
            self.flip = False
            self.direction = 1
        if self.jump and not self.in_air:
            self.vel_y = -11
            self.jump = False
            self.in_air = True
        self.vel_y += GRAVITY
        if self.vel_y > 10:
            self.vel_y = 10
        dy += self.vel_y
        for tile in world.obstacle_list:
            if tile[1].colliderect(self.rect.x + dx, self.rect.y, self.width, self.height):
                dx = 0
                if self.char_type == 'enemy':
                    self.direction *= -1
                    self.move_counter = 0
            if tile[1].colliderect(self.rect.x, self.rect.y + dy, self.width, self.height):
                if self.vel_y < 0:
                    self.vel_y = 0
                    dy = tile[1].bottom - self.rect.top
                elif self.vel_y >= 0:
                    self.vel_y = 0
                    self.in_air = False
                    dy = tile[1].top - self.rect.bottom
        if pygame.sprite.spritecollide(self, water_group, False):
            self.health = 0
        level_complete = False
        if pygame.sprite.spritecollide(self, exit_group, False):
            level_complete = True
        if self.rect.bottom > SCREEN_HEIGHT:
            self.health = 0
        if self.char_type == 'player':
            if self.rect.left + dx < 0 or self.rect.right + dx > SCREEN_WIDTH:
                dx = 0
        self.rect.x += dx
        self.rect.y += dy
        if self.char_type == 'player':
            # Only scroll right when actually moving right, left when actually moving left
            if (self.rect.right > SCREEN_WIDTH - SCROLL_THRESH and dx > 0 and
                    bg_scroll < (world.level_length * TILE_SIZE) - SCREEN_WIDTH) or \
                    (self.rect.left < SCROLL_THRESH and dx < 0 and bg_scroll > abs(dx)):
                self.rect.x -= dx
                screen_scroll = -dx
        return screen_scroll, level_complete

    def shoot(self):
        if self.shoot_cooldown == 0 and self.ammo > 0:
            self.shoot_cooldown = 20
            bullet = Bullet(
                self.rect.centerx + 0.75 * self.rect.size[0] * self.direction,
                self.rect.centery, self.direction)
            bullet_group.add(bullet)
            self.ammo -= 1
            shot_fx.play()

    def ai(self):
        if self.alive and player.alive:
            if not self.idling and random.randint(1, 200) == 1:
                self.update_action(0)
                self.idling = True
                self.idling_counter = 50
            if self.vision.colliderect(player.rect):
                self.update_action(0)
                self.shoot()
            else:
                if not self.idling:
                    ai_moving_right = self.direction == 1
                    ai_moving_left = not ai_moving_right
                    self.move(ai_moving_left, ai_moving_right)
                    self.update_action(1)
                    self.move_counter += 1
                    self.vision.center = (
                        self.rect.centerx + 75 * self.direction, self.rect.centery)
                    if self.move_counter > TILE_SIZE:
                        self.direction *= -1
                        self.move_counter *= -1
                else:
                    self.idling_counter -= 1
                    if self.idling_counter <= 0:
                        self.idling = False
        self.rect.x += screen_scroll

    def update_animation(self):
        ANIMATION_COOLDOWN = 100
        self.image = self.animation_list[self.action][self.frame_index]
        if pygame.time.get_ticks() - self.update_time > ANIMATION_COOLDOWN:
            self.update_time = pygame.time.get_ticks()
            self.frame_index += 1
        if self.frame_index >= len(self.animation_list[self.action]):
            if self.action == 3:
                self.frame_index = len(self.animation_list[self.action]) - 1
            else:
                self.frame_index = 0

    def update_action(self, new_action):
        if new_action != self.action:
            self.action = new_action
            self.frame_index = 0
            self.update_time = pygame.time.get_ticks()

    def check_alive(self):
        if self.health <= 0:
            self.health = 0
            self.speed = 0
            self.alive = False
            self.update_action(3)

    def draw(self):
        screen.blit(pygame.transform.flip(
            self.image, self.flip, False), self.rect)


class World():
    def __init__(self):
        self.obstacle_list = []

    def process_data(self, data):
        self.level_length = len(data[0])
        p = hb = None
        for y, row in enumerate(data):
            for x, tile in enumerate(row):
                if tile >= 0:
                    img = img_list[tile]
                    img_rect = img.get_rect()
                    img_rect.x = x * TILE_SIZE
                    img_rect.y = y * TILE_SIZE
                    tile_data = (img, img_rect)
                    if tile <= 8:
                        self.obstacle_list.append(tile_data)
                    elif tile <= 10:
                        water_group.add(
                            Water(img, x * TILE_SIZE, y * TILE_SIZE))
                    elif tile <= 14:
                        decoration_group.add(Decoration(
                            img, x * TILE_SIZE, y * TILE_SIZE))
                    elif tile == 15:
                        p = Soldier('player', x * TILE_SIZE, y *
                                    TILE_SIZE, 1.65, 5, 20,  5)
                        hb = HealthBar(10, 10, p.health, p.health)
                    elif tile == 16:
                        enemy_group.add(
                            Soldier('enemy', x * TILE_SIZE, y * TILE_SIZE, 1.65, 2, 20, 0))
                    elif tile == 17:
                        item_box_group.add(
                            ItemBox('Ammo',    x * TILE_SIZE, y * TILE_SIZE))
                    elif tile == 18:
                        item_box_group.add(
                            ItemBox('Grenade', x * TILE_SIZE, y * TILE_SIZE))
                    elif tile == 19:
                        item_box_group.add(
                            ItemBox('Health',  x * TILE_SIZE, y * TILE_SIZE))
                    elif tile == 20:
                        exit_group.add(Exit(img, x * TILE_SIZE, y * TILE_SIZE))
        return p, hb

    def draw(self):
        for tile in self.obstacle_list:
            tile[1].x += screen_scroll
            screen.blit(tile[0], tile[1])


class Decoration(pygame.sprite.Sprite):
    def __init__(self, img, x, y):
        pygame.sprite.Sprite.__init__(self)
        self.image = img
        self.rect = self.image.get_rect()
        self.rect.midtop = (x + TILE_SIZE // 2, y +
                            (TILE_SIZE - self.image.get_height()))

    def update(self):
        self.rect.x += screen_scroll


class Water(pygame.sprite.Sprite):
    def __init__(self, img, x, y):
        pygame.sprite.Sprite.__init__(self)
        self.image = img
        self.rect = self.image.get_rect()
        self.rect.midtop = (x + TILE_SIZE // 2, y +
                            (TILE_SIZE - self.image.get_height()))

    def update(self):
        self.rect.x += screen_scroll


class Exit(pygame.sprite.Sprite):
    def __init__(self, img, x, y):
        pygame.sprite.Sprite.__init__(self)
        self.image = img
        self.rect = self.image.get_rect()
        self.rect.midtop = (x + TILE_SIZE // 2, y +
                            (TILE_SIZE - self.image.get_height()))

    def update(self):
        self.rect.x += screen_scroll


class ItemBox(pygame.sprite.Sprite):
    def __init__(self, item_type, x, y):
        pygame.sprite.Sprite.__init__(self)
        self.item_type = item_type
        self.image = item_boxes[self.item_type]
        self.rect = self.image.get_rect()
        self.rect.midtop = (x + TILE_SIZE // 2, y +
                            (TILE_SIZE - self.image.get_height()))

    def update(self):
        self.rect.x += screen_scroll
        if pygame.sprite.collide_rect(self, player):
            if self.item_type == 'Health':
                player.health = min(player.health + 25, player.max_health)
            elif self.item_type == 'Ammo':
                player.ammo += 15
            elif self.item_type == 'Grenade':
                player.grenades += 3
            self.kill()


class HealthBar():
    def __init__(self, x, y, health, max_health):
        self.x = x
        self.y = y
        self.health = health
        self.max_health = max_health

    def draw(self, health):
        self.health = health
        ratio = self.health / self.max_health
        pygame.draw.rect(screen, BLACK, (self.x - 2, self.y - 2, 154, 24))
        pygame.draw.rect(screen, RED,   (self.x,     self.y,     150, 20))
        pygame.draw.rect(
            screen, GREEN, (self.x,     self.y,     int(150 * ratio), 20))


class Bullet(pygame.sprite.Sprite):
    def __init__(self, x, y, direction):
        pygame.sprite.Sprite.__init__(self)
        self.speed = 10
        self.image = bullet_img
        self.rect = self.image.get_rect()
        self.rect.center = (x, y)
        self.direction = direction

    def update(self):
        self.rect.x += self.direction * self.speed + screen_scroll
        if self.rect.right < 0 or self.rect.left > SCREEN_WIDTH:
            self.kill()
        for tile in world.obstacle_list:
            if tile[1].colliderect(self.rect):
                self.kill()
        if pygame.sprite.spritecollide(player, bullet_group, False):
            if player.alive:
                player.health -= 5
                self.kill()
        for enemy in enemy_group:
            if pygame.sprite.spritecollide(enemy, bullet_group, False):
                if enemy.alive:
                    enemy.health -= 25
                    self.kill()


class Grenade(pygame.sprite.Sprite):
    def __init__(self, x, y, direction):
        pygame.sprite.Sprite.__init__(self)
        self.timer = 100
        self.vel_y = -11
        self.speed = 7
        self.on_ground = False
        self.image = grenade_img
        self.rect = self.image.get_rect()
        self.rect.center = (x, y)
        self.width = self.image.get_width()
        self.height = self.image.get_height()
        self.direction = direction

    def update(self):
        if not self.on_ground:
            self.vel_y += GRAVITY
        dx = self.direction * self.speed
        dy = self.vel_y
        for tile in world.obstacle_list:
            if tile[1].colliderect(self.rect.x + dx, self.rect.y, self.width, self.height):
                self.direction *= -1
                dx = self.direction * self.speed
            if tile[1].colliderect(self.rect.x, self.rect.y + dy, self.width, self.height):
                self.speed = 0
                if self.vel_y < 0:
                    self.vel_y = 0
                    dy = tile[1].bottom - self.rect.top
                elif self.vel_y >= 0:
                    self.vel_y = 0
                    dy = tile[1].top - self.rect.bottom
                    self.on_ground = True
        self.rect.x += dx + screen_scroll
        self.rect.y += dy
        self.timer -= 1
        if self.timer <= 0:
            self.kill()
            grenade_fx.play()
            explosion_group.add(Explosion(self.rect.x, self.rect.y, 0.5))
            if abs(self.rect.centerx - player.rect.centerx) < TILE_SIZE * 2 and \
                    abs(self.rect.centery - player.rect.centery) < TILE_SIZE * 2:
                player.health -= 50
            for enemy in enemy_group:
                if abs(self.rect.centerx - enemy.rect.centerx) < TILE_SIZE * 2 and \
                        abs(self.rect.centery - enemy.rect.centery) < TILE_SIZE * 2:
                    enemy.health -= 50


class Explosion(pygame.sprite.Sprite):
    def __init__(self, x, y, scale):
        pygame.sprite.Sprite.__init__(self)
        self.images = []
        for num in range(1, 6):
            img = pygame.image.load(
                f'img/explosion/exp{num}.png').convert_alpha()
            img = pygame.transform.scale(
                img, (int(img.get_width() * scale), int(img.get_height() * scale)))
            self.images.append(img)
        self.frame_index = 0
        self.image = self.images[self.frame_index]
        self.rect = self.image.get_rect()
        self.rect.center = (x, y)
        self.counter = 0

    def update(self):
        self.rect.x += screen_scroll
        self.counter += 1
        if self.counter >= 4:
            self.counter = 0
            self.frame_index += 1
            if self.frame_index >= len(self.images):
                self.kill()
            else:
                self.image = self.images[self.frame_index]


class ScreenFade():
    def __init__(self, direction, colour, speed):
        self.direction = direction
        self.colour = colour
        self.speed = speed
        self.fade_counter = 0

    def fade(self):
        fade_complete = False
        self.fade_counter += self.speed
        if self.direction == 1:
            pygame.draw.rect(screen, self.colour,
                             (0 - self.fade_counter, 0, SCREEN_WIDTH // 2, SCREEN_HEIGHT))
            pygame.draw.rect(screen, self.colour,
                             (SCREEN_WIDTH // 2 + self.fade_counter, 0, SCREEN_WIDTH, SCREEN_HEIGHT))
            pygame.draw.rect(screen, self.colour,
                             (0, 0 - self.fade_counter, SCREEN_WIDTH, SCREEN_HEIGHT // 2))
            pygame.draw.rect(screen, self.colour,
                             (0, SCREEN_HEIGHT // 2 + self.fade_counter, SCREEN_WIDTH, SCREEN_HEIGHT))
        if self.direction == 2:
            pygame.draw.rect(screen, self.colour,
                             (0, 0, SCREEN_WIDTH, 0 + self.fade_counter))
        if self.fade_counter >= SCREEN_WIDTH:
            fade_complete = True
        return fade_complete


# ── Main ──────────────────────────────────────────────────────────────────────
async def main():
    global screen, img_list, bullet_img, grenade_img, item_boxes
    global jump_fx, shot_fx, grenade_fx, player, world, health_bar
    global screen_scroll, bg_scroll, level, game_won, confirm_restart
    global start_game, start_intro
    global moving_left, moving_right, shoot, grenade, grenade_thrown
    global enemy_group, bullet_group, grenade_group, explosion_group
    global item_box_group, decoration_group, water_group, exit_group

    pygame.init()
    pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption('Shooter')
    clock = pygame.time.Clock()
    font = pygame.font.SysFont('Futura', 30)
    font_big = pygame.font.SysFont('Futura', 72)

    # ── Audio ─────────────────────────────────────────────────────────────────
    pygame.mixer.music.load('audio/music2.ogg')
    pygame.mixer.music.set_volume(0.3)
    try:
        pygame.mixer.music.play(-1, 0.0, 5000)
    except Exception:
        pygame.mixer.music.play(-1)

    jump_fx = pygame.mixer.Sound('audio/jump.ogg')
    shot_fx = pygame.mixer.Sound('audio/shot.ogg')
    grenade_fx = pygame.mixer.Sound('audio/grenade.ogg')
    jump_fx.set_volume(0.5)
    shot_fx.set_volume(0.5)
    grenade_fx.set_volume(0.5)

    # ── Images ────────────────────────────────────────────────────────────────
    sky_img = pygame.image.load('img/background/sky_cloud.png').convert_alpha()
    mountain_img = pygame.image.load(
        'img/background/mountain.png').convert_alpha()
    pine1_img = pygame.image.load('img/background/pine1.png').convert_alpha()
    pine2_img = pygame.image.load('img/background/pine2.png').convert_alpha()

    for i in range(TILE_TYPES):
        img = pygame.image.load(f'img/tile/{i}.png').convert_alpha()
        img_list.append(pygame.transform.scale(img, (TILE_SIZE, TILE_SIZE)))

    bullet_img = pygame.image.load('img/icons/bullet.png').convert_alpha()
    grenade_img = pygame.image.load('img/icons/grenade.png').convert_alpha()
    item_boxes = {
        'Health':  pygame.image.load('img/icons/health_box.png').convert_alpha(),
        'Ammo':    pygame.image.load('img/icons/ammo_box.png').convert_alpha(),
        'Grenade': pygame.image.load('img/icons/grenade_box.png').convert_alpha(),
    }

    start_img = pygame.image.load('img/start_btn.png').convert_alpha()
    exit_img_s = pygame.image.load('img/exit_btn.png').convert_alpha()
    restart_img = pygame.image.load('img/restart_btn.png').convert_alpha()

    # ── UI ────────────────────────────────────────────────────────────────────
    # Center start button — compute position from actual image size
    _sw = int(start_img.get_width())
    _sh = int(start_img.get_height())
    start_button = button.Button(
        SCREEN_WIDTH // 2 - _sw // 2,
        SCREEN_HEIGHT // 2 - _sh // 2,
        start_img, 1)
    # exit_button  = button.Button(...)  # not needed on web
    restart_button = button.Button(
        SCREEN_WIDTH // 2 - 100, SCREEN_HEIGHT // 2 - 50, restart_img, 2)
    # Replay button shown on the You Win screen
    _rw = int(restart_img.get_width() * 2)
    _rh = int(restart_img.get_height() * 2)
    win_replay_button = button.Button(
        SCREEN_WIDTH // 2 - _rw // 2,
        SCREEN_HEIGHT // 2 + 20,
        restart_img, 2)

    intro_fade = ScreenFade(1, BLACK, 4)
    death_fade = ScreenFade(2, PINK,  4)

    # ── Sprite groups ─────────────────────────────────────────────────────────
    enemy_group = pygame.sprite.Group()
    bullet_group = pygame.sprite.Group()
    grenade_group = pygame.sprite.Group()
    explosion_group = pygame.sprite.Group()
    item_box_group = pygame.sprite.Group()
    decoration_group = pygame.sprite.Group()
    water_group = pygame.sprite.Group()
    exit_group = pygame.sprite.Group()

    # ── Load level 1 ──────────────────────────────────────────────────────────
    world, player, health_bar = load_level(level)

    # ── Game loop ─────────────────────────────────────────────────────────────
    run = True
    while run:
        clock.tick(FPS)

        if not start_game:
            screen.fill(BG)
            if game_won:
                # ── You Win screen ───────────────────────────────────────────
                win_surf = font_big.render('YOU WIN!', True, (255, 215, 0))
                screen.blit(win_surf, (
                    SCREEN_WIDTH // 2 - win_surf.get_width() // 2,
                    SCREEN_HEIGHT // 2 - win_surf.get_height() // 2 - 70))
                sub_surf = font.render(
                    'Congratulations, you completed all levels!', True, WHITE)
                screen.blit(sub_surf, (
                    SCREEN_WIDTH // 2 - sub_surf.get_width() // 2,
                    SCREEN_HEIGHT // 2 - 10))
                if win_replay_button.draw(screen):
                    game_won = False
                    level = 1
                    bg_scroll = 0
                    start_game = True
                    start_intro = True
                    world, player, health_bar = load_level(level)
            else:
                # ── Start / title screen ──────────────────────────────────────
                # draw only; click detected in event loop
                start_button.draw(screen)
                # if exit_button.draw(screen):  # not needed on web
                #     run = False
        else:
            draw_bg(sky_img, mountain_img, pine1_img, pine2_img)
            world.draw()
            health_bar.draw(player.health)
            draw_text('AMMO: ', font, WHITE, 10, 35)
            for x in range(player.ammo):
                screen.blit(bullet_img, (90 + x * 10, 40))
            draw_text('GRENADES: ', font, WHITE, 10, 60)
            for x in range(player.grenades):
                screen.blit(grenade_img, (135 + x * 15, 60))

            player.update()
            player.draw()

            for enemy in enemy_group:
                enemy.ai()
                enemy.update()
                enemy.draw()

            bullet_group.update()
            grenade_group.update()
            explosion_group.update()
            item_box_group.update()
            decoration_group.update()
            water_group.update()
            exit_group.update()

            bullet_group.draw(screen)
            grenade_group.draw(screen)
            explosion_group.draw(screen)
            item_box_group.draw(screen)
            decoration_group.draw(screen)
            water_group.draw(screen)
            exit_group.draw(screen)

            if start_intro:
                if intro_fade.fade():
                    start_intro = False
                    intro_fade.fade_counter = 0

            if player.alive:
                if not confirm_restart:
                    # ── Read keys every frame so movement stops the instant key is released
                    keys = pygame.key.get_pressed()
                    moving_left = keys[pygame.K_LEFT]
                    moving_right = keys[pygame.K_RIGHT]

                    if shoot:
                        player.shoot()
                    elif grenade and not grenade_thrown and player.grenades > 0:
                        g = Grenade(
                            player.rect.centerx + 0.5 *
                            player.rect.size[0] * player.direction,
                            player.rect.top, player.direction)
                        grenade_group.add(g)
                        player.grenades -= 1
                        grenade_thrown = True

                    if player.in_air:
                        player.update_action(2)
                    elif moving_left or moving_right:
                        player.update_action(1)
                    else:
                        player.update_action(0)

                    screen_scroll = 0  # reset once per frame before player moves
                    screen_scroll, level_complete = player.move(
                        moving_left, moving_right)
                    bg_scroll -= screen_scroll

                    if level_complete:
                        start_intro = True
                        level += 1
                        bg_scroll = 0
                        if level <= MAX_LEVELS:
                            world, player, health_bar = load_level(level)
                        else:
                            # All levels completed — show win screen
                            game_won = True
                            start_game = False
                            level = 1
                            reset_level()
                else:
                    screen_scroll = 0  # freeze world while dialog is open

                # ── In-game restart confirmation overlay ──────────────────────
                if confirm_restart:
                    draw_confirm_dialog(font)
            else:
                # Apply gravity to the corpse until it settles on a surface
                if player.in_air:
                    screen_scroll = 0
                    player.move(False, False)
                    # Also stop if corpse reaches water or the bottom of the screen
                    if pygame.sprite.spritecollide(player, water_group, False) \
                            or player.rect.top >= SCREEN_HEIGHT:
                        player.in_air = False
                        player.vel_y = 0
                screen_scroll = 0
                if death_fade.fade():
                    if restart_button.draw(screen):
                        death_fade.fade_counter = 0
                        start_intro = True
                        bg_scroll = 0
                        world, player, health_bar = load_level(level)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                run = False
            if event.type == pygame.KEYDOWN:
                # K_LEFT / K_RIGHT handled via get_pressed() above
                if event.key == pygame.K_r and start_game and player.alive and not confirm_restart:
                    confirm_restart = True
                if event.key == pygame.K_ESCAPE:
                    if confirm_restart:
                        confirm_restart = False   # cancel dialog
                    else:
                        run = False
                if not confirm_restart:
                    if event.key == pygame.K_SPACE:
                        shoot = True
                    if event.key == pygame.K_m:
                        grenade = True
                    if event.key == pygame.K_UP and player.alive:
                        player.jump = True
                        jump_fx.play()
            if event.type == pygame.KEYUP:
                # K_LEFT / K_RIGHT handled via get_pressed() above
                if not confirm_restart:
                    if event.key == pygame.K_SPACE:
                        shoot = False
                    if event.key == pygame.K_m:
                        grenade = False
                        grenade_thrown = False
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = event.pos
                # ── Start button (title screen only) ─────────────────────────
                if not start_game and not game_won:
                    if start_button.rect.collidepoint(mx, my):
                        start_game = True
                        start_intro = True
                # ── Confirm-restart dialog ────────────────────────────────────
                if confirm_restart:
                    panel_y = SCREEN_HEIGHT // 2 - 80
                    yes_rect = pygame.Rect(
                        SCREEN_WIDTH // 2 - 115, panel_y + 90, 100, 42)
                    no_rect = pygame.Rect(
                        SCREEN_WIDTH // 2 + 15, panel_y + 90, 100, 42)
                    if yes_rect.collidepoint(mx, my):
                        confirm_restart = False
                        bg_scroll = 0
                        start_intro = True
                        world, player, health_bar = load_level(level)
                    elif no_rect.collidepoint(mx, my):
                        confirm_restart = False

        pygame.display.flip()
        await asyncio.sleep(0)

    pygame.quit()


asyncio.run(main())
