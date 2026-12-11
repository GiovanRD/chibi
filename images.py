"""
Fabrication des images du bot Chibi : détourage des chibis et GIF animés des actions.
Aucune dépendance à Discord : testable seul.
"""

from __future__ import annotations

import io
import math
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

BASE_DIR = Path(__file__).resolve().parent
FOND_PERSO = BASE_DIR / "fond.png"   # facultatif : décor personnalisé (600x340 conseillé)

LARGEUR, HAUTEUR = 600, 340
TAILLE_CHIBI = 220   # hauteur d'un chibi dans l'image
LARGEUR_MAX_POSE = 330

# Poses qu'un admin peut fournir pour chaque membre. Seule « neutre » est obligatoire :
# une pose manquante est remplacée par la pose neutre.
POSES = {
    "neutre": "Neutre, debout (obligatoire)",
    "frappe": "Frappe : poing ou main tendue (punch, slap, bonk, kill)",
    "pied": "Coup de pied (kick)",
    "calin": "Bras ouverts / câlin (hug)",
    "bisou": "Bisou (kiss)",
    "caresse": "Main tendue vers le haut (pat, poke)",
    "salut": "Salut de la main (wave)",
    "moquerie": "Moqueur, qui pointe du doigt (bully)",
    "touche": "Touché, douleur (quand on le frappe)",
    "triste": "Triste, apeuré (quand on l'embête)",
}
POSE_ATTAQUANT = {"punch": "frappe", "slap": "frappe", "bonk": "frappe", "kill": "frappe", "kick": "pied",
                  "hug": "calin", "kiss": "bisou", "pat": "caresse", "poke": "caresse",
                  "wave": "salut", "bully": "moquerie"}
POSE_CIBLE = {"punch": "touche", "slap": "touche", "kick": "touche", "bonk": "touche", "kill": "touche",
              "bully": "triste", "hug": "calin", "wave": "salut"}
SOL = 310            # ligne du sol (pieds des chibis)
XA, XB = 160, 440    # centres de départ : A (à gauche) et B (à droite)

POLICES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
_polices: dict[int, ImageFont.ImageFont] = {}


def police(taille: int):
    if taille not in _polices:
        f = None
        for p in POLICES:
            if Path(p).exists():
                f = ImageFont.truetype(p, taille)
                break
        _polices[taille] = f or ImageFont.load_default(size=taille)
    return _polices[taille]


# =========================================================================== #
# Préparation des chibis (détourage automatique)
# =========================================================================== #
def _a_deja_transparence(img: Image.Image) -> bool:
    a = img.getchannel("A")
    w, h = a.size
    bord = [a.getpixel((x, 0)) for x in range(0, w, 4)] + [a.getpixel((x, h - 1)) for x in range(0, w, 4)]
    bord += [a.getpixel((0, y)) for y in range(0, h, 4)] + [a.getpixel((w - 1, y)) for y in range(0, h, 4)]
    return sum(1 for v in bord if v < 128) > len(bord) * 0.3


def detourer(img: Image.Image, tolerance: int = 38) -> Image.Image:
    """Efface le fond uni (ou le faux damier) touchant les bords de l'image."""
    img = img.convert("RGBA")
    if _a_deja_transparence(img):
        return img
    rgb = img.convert("RGB")
    w, h = rgb.size
    bord = [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)] + \
           [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)]
    couleurs = Counter(tuple(c // 16 * 16 + 8 for c in rgb.getpixel(p)) for p in bord)
    fonds = [c for c, n in couleurs.most_common(3) if n > len(bord) * 0.12][:2] or [couleurs.most_common(1)[0][0]]

    proche = Image.new("L", (w, h), 0)
    for c in fonds:
        diff = ImageChops.difference(rgb, Image.new("RGB", (w, h), c)).convert("L")
        proche = ImageChops.lighter(proche, diff.point(lambda v: 255 if v < tolerance else 0))

    # on ne retire que le fond relié aux bords (pas le blanc des yeux !)
    for i, p in enumerate(bord):
        if i % 3 == 0 and proche.getpixel(p) == 255:
            ImageDraw.floodfill(proche, p, 128)
    fond_masque = proche.point(lambda v: 255 if v == 128 else 0)
    alpha = ImageChops.invert(fond_masque).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    alpha = ImageChops.multiply(alpha, img.getchannel("A"))
    img.putalpha(alpha)
    return img


def preparer_chibi(donnees: bytes, detourage: bool = True) -> Image.Image:
    """Image envoyée par l'admin -> chibi prêt à l'emploi (fond retiré, recadré, redimensionné)."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(donnees))).convert("RGBA")
    img.thumbnail((800, 800), Image.LANCZOS)          # le détourage reste rapide
    if detourage:
        img = detourer(img)
    boite = img.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    if boite:
        img = img.crop(boite)
    # même hauteur pour toutes les poses : un bras tendu élargit l'image sans rapetisser le perso
    echelle = min(TAILLE_CHIBI / img.height, LARGEUR_MAX_POSE / img.width)
    return img.resize((max(1, round(img.width * echelle)), max(1, round(img.height * echelle))), Image.LANCZOS)


def planche_poses(poses: dict) -> io.BytesIO:
    """Toutes les poses d'un membre côte à côte, avec leur nom."""
    noms = [p for p in POSES if p in poses]
    l = sum(poses[p].width + 30 for p in noms) + 10
    h = TAILLE_CHIBI + 60
    img = Image.new("RGBA", (l, h), (0, 0, 0, 0))
    x = 20
    for p in noms:
        img.alpha_composite(poses[p], (x, 10))
        ImageDraw.Draw(img).text((x + poses[p].width / 2, h - 18), p, font=police(18),
                                 fill=(40, 30, 60), anchor="mm")
        x += poses[p].width + 30
    return apercu(img)


def apercu(chibi: Image.Image) -> io.BytesIO:
    """Le chibi posé sur un damier, pour vérifier le détourage."""
    w, h = chibi.width + 40, chibi.height + 40
    fond_img = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    d = ImageDraw.Draw(fond_img)
    for y in range(0, h, 16):
        for x in range(0, w, 16):
            if (x // 16 + y // 16) % 2:
                d.rectangle((x, y, x + 15, y + 15), fill=(205, 205, 215, 255))
    fond_img.alpha_composite(chibi, (20, 20))
    sortie = io.BytesIO()
    fond_img.save(sortie, "PNG")
    sortie.seek(0)
    return sortie


def chibi_depuis_avatar(donnees: bytes) -> Image.Image:
    """Chibi de secours : l'avatar Discord en rond, posé sur un petit corps."""
    t = 130
    av = Image.open(io.BytesIO(donnees)).convert("RGBA").resize((t, t), Image.LANCZOS)
    masque = Image.new("L", (t, t), 0)
    ImageDraw.Draw(masque).ellipse((0, 0, t - 1, t - 1), fill=255)
    av.putalpha(masque)
    img = Image.new("RGBA", (150, 215), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    noir, bleu = (40, 40, 55, 255), (90, 110, 200, 255)
    d.rounded_rectangle((38, 120, 112, 195), radius=25, fill=bleu, outline=noir, width=4)
    d.ellipse((45, 185, 70, 213), fill=noir)
    d.ellipse((80, 185, 105, 213), fill=noir)
    d.ellipse((100, 135, 132, 165), fill=(250, 215, 180, 255), outline=noir, width=4)
    img.alpha_composite(av, (10, 0))
    d.ellipse((10, 0, 10 + t - 1, t - 1), outline=noir, width=4)
    return img


# =========================================================================== #
# Décor et petits effets
# =========================================================================== #
_decor: Image.Image | None = None


def decor() -> Image.Image:
    global _decor
    if _decor is None:
        if FOND_PERSO.exists():
            _decor = ImageOps.fit(Image.open(FOND_PERSO).convert("RGBA"), (LARGEUR, HAUTEUR))
        else:
            img = Image.new("RGBA", (LARGEUR, HAUTEUR))
            d = ImageDraw.Draw(img)
            haut, bas = (255, 200, 225), (160, 205, 255)
            for y in range(HAUTEUR):
                t = y / HAUTEUR
                d.line([(0, y), (LARGEUR, y)], fill=tuple(int(haut[i] * (1 - t) + bas[i] * t) for i in range(3)))
            rayons = Image.new("RGBA", img.size, (0, 0, 0, 0))
            dr = ImageDraw.Draw(rayons)
            cx, cy = LARGEUR // 2, 150
            for i in range(0, 24, 2):
                a1, a2 = i * math.pi / 12, i * math.pi / 12 + math.pi / 24
                dr.polygon([(cx, cy), (cx + 900 * math.cos(a1), cy + 900 * math.sin(a1)),
                            (cx + 900 * math.cos(a2), cy + 900 * math.sin(a2))], fill=(255, 255, 255, 55))
            img.alpha_composite(rayons)
            d.rectangle((0, SOL, LARGEUR, HAUTEUR), fill=(125, 95, 145))
            d.line([(0, SOL), (LARGEUR, SOL)], fill=(75, 55, 95), width=4)
            _decor = img
    return _decor.copy()


def calque(c: Image.Image) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    l = Image.new("RGBA", c.size, (0, 0, 0, 0))
    return l, ImageDraw.Draw(l)


def teinter(img: Image.Image, couleur, force: float) -> Image.Image:
    if force <= 0:
        return img
    m = Image.blend(img, Image.new("RGBA", img.size, couleur + (255,)), min(force, 1))
    m.putalpha(img.getchannel("A"))
    return m


def perso(c, img, cx, dy=0, angle=0, sx=1.0, sy=1.0, teinte=None, opacite=1.0, ombre=True):
    """Dessine un perso : centre horizontal cx, pieds au sol (+dy), pivot aux pieds."""
    p = img
    if sx != 1 or sy != 1:
        p = p.resize((max(1, int(p.width * sx)), max(1, int(p.height * sy))), Image.BILINEAR)
    if teinte:
        p = teinter(p, *teinte)
    if opacite < 1:
        p = p.copy()
        p.putalpha(p.getchannel("A").point(lambda v: int(v * opacite)))
    if ombre:
        l, d = calque(c)
        lw = p.width * max(0.4, 1 - abs(min(dy, 0)) / 200)
        d.ellipse((cx - lw * 0.4, SOL - 7, cx + lw * 0.4, SOL + 7), fill=(40, 20, 50, int(90 * opacite)))
        c.alpha_composite(l)
    if angle:
        toile = Image.new("RGBA", (p.width, p.height * 2), (0, 0, 0, 0))
        toile.paste(p, (0, 0))
        r = toile.rotate(angle, resample=Image.BICUBIC, expand=True)
        c.alpha_composite(r, (int(cx - r.width / 2), int(SOL + dy - r.height / 2)))
    else:
        c.alpha_composite(p, (int(cx - p.width / 2), int(SOL + dy - p.height)))


def texte(c, xy, txt, taille, couleur=(255, 255, 255)):
    ImageDraw.Draw(c).text(xy, txt, font=police(taille), fill=couleur, anchor="mm",
                           stroke_width=max(3, taille // 9), stroke_fill=(35, 20, 45))


def etoile(c, cx, cy, rayon, branches=12, interieur=(255, 230, 0), bord=(230, 40, 40), txt=None, taille_txt=36):
    d = ImageDraw.Draw(c)
    pts = []
    for i in range(branches * 2):
        r = rayon if i % 2 == 0 else rayon * 0.58
        a = i * math.pi / branches - math.pi / 2
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(pts, fill=bord)
    d.polygon([(cx + (x - cx) * 0.8, cy + (y - cy) * 0.8) for x, y in pts], fill=interieur)
    if txt:
        texte(c, (cx, cy), txt, taille_txt)


def coeur(c, cx, cy, t, couleur=(255, 70, 130), opacite=1.0):
    l, d = calque(c)
    col = couleur + (int(255 * opacite),)
    r = t * 0.3
    d.ellipse((cx - 2 * r, cy - r, cx, cy + r), fill=col)
    d.ellipse((cx, cy - r, cx + 2 * r, cy + r), fill=col)
    d.polygon([(cx - 2 * r + 1, cy + r * 0.3), (cx + 2 * r - 1, cy + r * 0.3), (cx, cy + t * 0.75)], fill=col)
    c.alpha_composite(l)


def bulle(c, cx, cy, txt, taille=26):
    d = ImageDraw.Draw(c)
    f = police(taille)
    x0, y0, x1, y1 = d.textbbox((cx, cy), txt, font=f, anchor="mm")
    x0, y0, x1, y1 = x0 - 14, y0 - 10, x1 + 14, y1 + 10
    if x0 < 5:
        cx, x1, x0 = cx + 5 - x0, x1 + 5 - x0, 5
    if x1 > LARGEUR - 5:
        cx, x0, x1 = cx - (x1 - LARGEUR + 5), x0 - (x1 - LARGEUR + 5), LARGEUR - 5
    noir = (35, 20, 45)
    d.polygon([(cx - 10, y1 - 2), (cx + 8, y1 - 2), (cx - 4, y1 + 16)], fill=noir)
    d.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=(255, 255, 255), outline=noir, width=3)
    d.polygon([(cx - 7, y1 - 4), (cx + 5, y1 - 4), (cx - 4, y1 + 10)], fill=(255, 255, 255))
    d.text((cx, (y0 + y1) / 2), txt, font=f, fill=noir, anchor="mm")


def vitesse(c, x, haut, bas, sens=1):
    l, d = calque(c)
    for k in range(4):
        y = haut + (bas - haut) * (0.2 + 0.2 * k)
        d.line([(x - sens * (70 + 18 * k), y), (x - sens * 12, y)], fill=(255, 255, 255, 210), width=5)
    c.alpha_composite(l)


def etoiles_tournantes(c, cx, cy, phase):
    for k in range(3):
        a = phase + k * 2 * math.pi / 3
        etoile(c, cx + 45 * math.cos(a), cy + 12 * math.sin(a), 12, 5, (255, 240, 120), (200, 140, 0))


def goutte(c, x, y, t=14):
    d = ImageDraw.Draw(c)
    d.polygon([(x, y - t), (x - t * 0.55, y + t * 0.1), (x + t * 0.55, y + t * 0.1)], fill=(110, 190, 255))
    d.ellipse((x - t * 0.55, y - t * 0.4, x + t * 0.55, y + t * 0.65), fill=(110, 190, 255), outline=(40, 90, 160), width=2)


def flash(c, force=0.55, couleur=(255, 255, 255)):
    return Image.blend(c, Image.new("RGBA", c.size, couleur + (255,)), force)


def banniere(c, txt, couleur=(255, 220, 60), taille=40):
    texte(c, (LARGEUR // 2, 38), txt, taille, couleur)


def ease(t):
    return 1 - (1 - t) ** 2


# =========================================================================== #
# Les animations
# =========================================================================== #
class Scene:
    """A (à gauche, regarde à droite) agit sur B (à droite, regarde à gauche).
    Chaque perso a une pose neutre et, si l'admin l'a fournie, une pose d'action :
    on bascule sur la pose d'action au moment du geste, et on penche alors beaucoup
    moins le dessin (c'est la pose qui fait le mouvement, plus besoin de tricher)."""

    def __init__(self, action: str, poses_a: dict, poses_b: dict):
        self.a = poses_a["neutre"]
        self.b = ImageOps.mirror(poses_b["neutre"])
        pa = poses_a.get(POSE_ATTAQUANT.get(action, ""))
        pb = poses_b.get(POSE_CIBLE.get(action, ""))
        self.a_act = pa
        self.b_act = ImageOps.mirror(pb) if pb is not None else None
        self.cadres: list[tuple[Image.Image, int]] = []

    # largeur de la pose d'action (ou neutre si absente)
    @property
    def wa(self):
        return (self.a_act or self.a).width

    @property
    def wb(self):
        return (self.b_act or self.b).width

    def da(self, c, cx, actif=False, dy=0, angle=0, attenue=0.3, **kw):
        """Dessine A ; cx = centre de sa pose neutre. Le dos reste en place quand on change de pose."""
        img = self.a
        if actif and self.a_act is not None:
            img = self.a_act
            cx = cx - self.a.width / 2 + img.width / 2
            angle *= attenue
        perso(c, img, cx, dy, angle, **kw)

    def db(self, c, cx, actif=False, dy=0, angle=0, attenue=0.6, **kw):
        img = self.b
        if actif and self.b_act is not None:
            img = self.b_act
            cx = cx + self.b.width / 2 - img.width / 2
            angle *= attenue
        perso(c, img, cx, dy, angle, **kw)

    def contact(self, recouvrement=20, bx=XB):
        """Centre (neutre) de A pour que sa main en pose d'action touche B."""
        bord_b = bx + self.b.width / 2 - self.wb          # avant de B
        return bord_b + recouvrement - self.wa + self.a.width / 2

    def ajout(self, c, ms):
        self.cadres.append((c, ms))

    def tete_b(self, bx, dy=0):
        return bx - self.b.width * 0.15, SOL + dy - self.b.height * 0.72

    def haut_b(self, bx, dy=0):
        return bx, SOL + dy - self.b.height - 18

    def haut_a(self, ax, dy=0):
        return ax, SOL + dy - self.a.height - 18

    def face_a_face(self, n=3):
        for i in range(n):
            c = decor()
            self.da(c, XA, dy=-8 if i % 2 else 0)
            self.db(c, XB, dy=0 if i % 2 else -8)
            self.ajout(c, 120)

    def approche(self, x_fin, etapes=3, dy_saut=0, angle=0):
        for i in range(1, etapes + 1):
            t = ease(i / etapes)
            x = XA + (x_fin - XA) * t
            c = decor()
            if angle:
                vitesse(c, x - self.a.width / 2, SOL - self.a.height, SOL)
            self.da(c, x, dy=-dy_saut * math.sin(math.pi * t), angle=angle * t)
            self.db(c, XB)
            self.ajout(c, 70)


def anim_punch(s: Scene):
    s.face_a_face()
    xc = s.contact(25)
    s.approche(xc - 30, 2, angle=-8)
    for recul, ang, r, fl in [(25, -14, 95, True), (45, -24, 80, False)]:
        c = decor()
        s.da(c, xc, True, angle=-10)
        s.db(c, XB + recul, True, dy=-8, angle=ang, teinte=((255, 40, 40), 0.4))
        tx, ty = s.tete_b(XB)
        if fl:
            c = flash(c)
        etoile(c, tx, ty, r, txt="POW!", taille_txt=44 if fl else 38)
        s.ajout(c, 90 if fl else 160)
    for i in range(6):
        c = decor()
        s.da(c, xc - 20 - 6 * i, i < 2)
        bx = min(XB + 40 + 4 * i, LARGEUR - s.wb * 0.75)
        s.db(c, bx, True, angle=-26 + 2 * i, teinte=((255, 40, 40), max(0, 0.3 - 0.06 * i)))
        etoiles_tournantes(c, *s.haut_b(bx, 10), i * 0.9)
        if i >= 2:
            banniere(c, "K.O. !")
        s.ajout(c, 900 if i == 5 else 130)


def anim_slap(s: Scene):
    s.face_a_face(2)
    xc = s.contact(10)
    s.approche(xc - 20, 3)
    for ang in (12, 18):                                 # on arme
        c = decor()
        s.da(c, xc - 20, angle=ang)
        s.db(c, XB)
        s.ajout(c, 110)
    c = decor()
    s.da(c, xc, True, angle=-18)
    s.db(c, XB + 20, True, angle=-18, teinte=((255, 60, 60), 0.35))
    c = flash(c, 0.45)
    etoile(c, *s.tete_b(XB), 70, 10, txt="CLAC!", taille_txt=34)
    s.ajout(c, 110)
    for i in range(6):
        c = decor()
        s.da(c, xc - 6 * i - 10, i < 2, angle=-6 + i)
        s.db(c, XB + 25, True, angle=-12 + 2 * i)
        tx, ty = s.tete_b(XB + 25)
        l, d = calque(c)                                 # joue rouge
        d.ellipse((tx - 22, ty - 14, tx + 22, ty + 14), fill=(255, 50, 50, 150))
        c.alpha_composite(l)
        if i >= 2:
            bulle(c, *s.haut_b(XB + 25), "Aïe !")
        s.ajout(c, 900 if i == 5 else 130)


def anim_kick(s: Scene):
    s.face_a_face(2)
    xc = s.contact(20)
    s.approche(xc - 20, 3, dy_saut=60, angle=-20)
    c = decor()
    s.da(c, xc, True, dy=-30, angle=-25)
    s.db(c, XB + 20, True, dy=-20, angle=-20, teinte=((255, 40, 40), 0.4))
    c = flash(c)
    etoile(c, *s.tete_b(XB, 40), 90, txt="BAM!", taille_txt=44)
    s.ajout(c, 120)
    for i in range(1, 7):                                # B s'envole en tournoyant
        c = decor()
        s.da(c, xc - 10 * i, i < 3)
        bx = XB + 70 * i
        if bx - s.b.width / 2 < LARGEUR:
            s.db(c, bx, True, dy=-40 * i + 4 * i * i, angle=-60 * i, attenue=1, ombre=False)
        s.ajout(c, 80)
    c = decor()
    s.da(c, xc - 70)
    etoile(c, LARGEUR - 60, 70, 18, 4, (255, 255, 255), (255, 230, 120))
    banniere(c, "Bye bye !")
    s.ajout(c, 1000)


def anim_bonk(s: Scene):
    s.face_a_face(2)
    xc = s.contact(-10)
    s.approche(xc, 3)
    hx, hy = s.haut_b(XB)

    def marteau(c, angle):
        m = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        d = ImageDraw.Draw(m)
        d.rectangle((74, 40, 86, 150), fill=(150, 95, 50), outline=(60, 35, 20), width=3)
        d.rounded_rectangle((30, 10, 130, 55), radius=12, fill=(220, 60, 70), outline=(60, 20, 30), width=4)
        m = m.rotate(angle, resample=Image.BICUBIC, center=(80, 150))
        c.alpha_composite(m, (int(hx - 140), int(hy - 110)))

    for ang in (60, 70):
        c = decor()
        s.da(c, xc)
        s.db(c, XB)
        marteau(c, ang)
        s.ajout(c, 140)
    c = decor()
    s.da(c, xc, True)
    s.db(c, XB, True, sx=1.3, sy=0.6)
    hx, hy = s.haut_b(XB)
    marteau(c, -25)
    etoile(c, hx + 30, hy + 60, 70, txt="BONK!", taille_txt=34)
    s.ajout(c, 220)
    for i, (sx, sy) in enumerate([(0.85, 1.2), (1.1, 0.9), (0.97, 1.03), (1, 1), (1, 1)]):
        c = decor()
        s.da(c, xc, i < 2)
        s.db(c, XB, True, sx=sx, sy=sy)
        etoiles_tournantes(c, *s.haut_b(XB, 10), i)
        s.ajout(c, 900 if i == 4 else 110)


def anim_kill(s: Scene):
    s.face_a_face(2)
    xc = s.contact(-30)
    s.approche(xc, 2, angle=-10)
    c = decor()
    s.db(c, XB)
    s.da(c, xc, True, angle=-12)
    c = flash(c, 0.7, (255, 230, 230))
    l, d = calque(c)
    d.line([(XB - 120, SOL - 190), (XB + 120, SOL - 40)], fill=(255, 255, 255, 255), width=8)
    c.alpha_composite(l)
    s.ajout(c, 140)
    c = decor()
    s.db(c, XB, True)
    s.da(c, xc, True)
    banniere(c, "...", taille=50)
    s.ajout(c, 500)

    def bx_chute(deg):                                   # la cible recule pour tomber dans le cadre
        return min(XB, LARGEUR - 15 - s.b.height * math.sin(math.radians(deg)))

    for i in range(1, 6):                                # B tombe et devient gris
        c = decor()
        s.da(c, xc)
        s.db(c, bx_chute(18 * i), True, angle=-18 * i, attenue=1, teinte=((120, 120, 130), 0.15 * i))
        s.ajout(c, 90)
    bx = bx_chute(90)
    fantome = teinter(s.b, (255, 255, 255), 0.6)
    for i in range(6):                                   # le fantôme s'envole
        c = decor()
        s.da(c, xc)
        s.db(c, bx, True, angle=-90, attenue=1, teinte=((120, 120, 130), 0.75))
        perso(c, fantome, bx + s.b.height / 2, -30 - 22 * i, math.sin(i) * 8, sx=0.7, sy=0.7,
              opacite=0.55, ombre=False)
        if i >= 1:
            banniere(c, "R.I.P.", (230, 230, 240), 46)
        s.ajout(c, 1000 if i == 5 else 140)


def anim_bully(s: Scene):
    s.face_a_face(2)
    xc = s.contact(-40)
    s.approche(xc, 3)
    repliques = ["Haha, t'es nul !", "Haha, t'es nul !", "Petit chibi !", "Petit chibi !"]
    for i in range(8):
        c = decor()
        grand = 1 + min(i, 3) * 0.06
        petit = 1 - min(i, 3) * 0.06
        s.da(c, xc - 20, True, dy=-10 if i % 2 else 0, angle=4 if i % 2 else -4, sx=grand, sy=grand)
        bx = XB + 15 + (3 if i % 2 else -3)
        s.db(c, bx, True, sx=petit, sy=petit, teinte=((80, 120, 255), 0.2))
        goutte(c, bx + s.b.width * petit / 2 - 5, SOL - s.b.height * petit + 10 + (i % 3) * 8)
        bulle(c, xc - 40, SOL - s.a.height * grand - 30, repliques[i // 2])
        if i >= 6:
            bulle(c, *s.haut_b(XB + 40, int(s.b.height * (1 - petit))), "snif...", 20)
        s.ajout(c, 900 if i == 7 else 160)


def anim_hug(s: Scene):
    s.face_a_face(2)
    xc = s.contact(s.wb * 0.45)
    s.approche(xc - 20, 4, dy_saut=25)
    for i in range(8):
        c = decor()
        balance = 5 * math.sin(i * 1.2)
        s.db(c, XB, True, angle=balance, attenue=1)
        s.da(c, xc, True, angle=balance - 4, attenue=1)
        for k in range(3):
            hy = SOL - s.a.height - 10 - ((i * 14 + k * 30) % 90)
            coeur(c, (xc + XB) / 2 + (k - 1) * 45, hy, 26, opacite=1 - ((i * 14 + k * 30) % 90) / 110)
        if i >= 3:
            banniere(c, "Câlin !", (255, 120, 170))
        s.ajout(c, 900 if i == 7 else 140)


def anim_kiss(s: Scene):
    s.face_a_face(2)
    xc = s.contact(25)
    s.approche(xc - 15, 3)
    c = decor()
    s.da(c, xc - 8, dy=-8)
    s.db(c, XB)
    s.ajout(c, 140)
    c = decor()
    s.da(c, xc, True, dy=-12, angle=-14)
    s.db(c, XB, teinte=((255, 120, 160), 0.25))
    tx, ty = s.tete_b(XB)
    coeur(c, tx, ty - 10, 60)
    texte(c, (tx, ty - 70), "MWAH !", 36, (255, 150, 190))
    s.ajout(c, 300)
    for i in range(6):
        c = decor()
        s.da(c, xc - 10, i < 2)
        s.db(c, XB, dy=-6 if i % 2 else 0, teinte=((255, 120, 160), 0.3))
        tx, ty = s.tete_b(XB)
        l, d = calque(c)                                  # rougissement
        d.ellipse((tx - 20, ty + 5, tx + 18, ty + 25), fill=(255, 90, 130, 140))
        c.alpha_composite(l)
        for k in range(3):
            coeur(c, XB - 60 + k * 50, ty - 50 - 12 * i - k * 10, 20, opacite=max(0.2, 1 - i / 7))
        s.ajout(c, 900 if i == 5 else 140)


def anim_pat(s: Scene):
    s.face_a_face(2)
    xc = s.contact(25)
    s.approche(xc - 10, 3)
    for i in range(10):
        c = decor()
        bas = i % 2 == 0
        s.da(c, xc, True, dy=-8 if bas else 0, angle=-8 if bas else 0, attenue=1)
        s.db(c, XB, sx=1.05 if bas else 1, sy=0.92 if bas else 1)
        hx, hy = s.haut_b(XB, 18 if bas else 0)
        if bas:
            texte(c, (hx + 30, hy - 14), "pat", 28, (255, 240, 150))
        if i >= 4:
            coeur(c, hx + 60, hy + 20 - (i - 4) * 6, 22)
        s.ajout(c, 900 if i == 9 else 130)


def anim_wave(s: Scene):
    for i in range(8):
        c = decor()
        s.da(c, XA, True, dy=-10 if i % 2 else 0, angle=10 if i % 2 else -10)
        s.db(c, XB, i >= 5, dy=-12 if i >= 5 and i % 2 else 0, angle=(-8 if i % 2 else 8) if i >= 5 else 0)
        bulle(c, *s.haut_a(XA), "Coucou !")
        if i >= 5:
            bulle(c, *s.haut_b(XB), "Salut !")
        s.ajout(c, 900 if i == 7 else 170)


def anim_poke(s: Scene):
    s.face_a_face(2)
    xc = s.contact(10)
    s.approche(xc - 15, 3)
    for k in range(3):
        c = decor()
        s.da(c, xc, True, angle=-10)
        s.db(c, XB + 6, dy=-16, angle=-5)
        hx, hy = s.haut_b(XB + 6, -16)
        texte(c, (hx - 40, hy), "poke !", 26, (255, 255, 200))
        s.ajout(c, 140)
        c = decor()
        s.da(c, xc - 12)
        s.db(c, XB)
        s.ajout(c, 140)
    c = decor()
    s.da(c, xc - 20, dy=-6)
    s.db(c, XB)
    bulle(c, *s.haut_b(XB), "Quoi ?!")
    s.ajout(c, 1000)


ACTIONS = {
    "punch": anim_punch,
    "slap": anim_slap,
    "kick": anim_kick,
    "bonk": anim_bonk,
    "kill": anim_kill,
    "bully": anim_bully,
    "hug": anim_hug,
    "kiss": anim_kiss,
    "pat": anim_pat,
    "wave": anim_wave,
    "poke": anim_poke,
}


def animer(action: str, poses_a: dict, poses_b: dict) -> io.BytesIO:
    """poses_a / poses_b : {"neutre": Image, "frappe": Image, ...}, chibis tournés vers la droite.
    Renvoie un GIF animé."""
    s = Scene(action, poses_a, poses_b)
    ACTIONS[action](s)
    images = [c.convert("RGB") for c, _ in s.cadres]
    sortie = io.BytesIO()
    images[0].save(sortie, format="GIF", save_all=True, append_images=images[1:],
                   duration=[ms for _, ms in s.cadres], loop=0, optimize=True)
    sortie.seek(0)
    return sortie
