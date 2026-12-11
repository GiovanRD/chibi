"""
CHIBI — le bot des chibis du serveur.

  /chibi <action> @membre   punch, slap, kick, bonk, kill, bully, hug, kiss, pat, wave, poke
  /chibi-admin ajouter      (admins) enregistre une pose du chibi d'un membre, fond retiré automatiquement
  /chibi-admin retirer      (admins) supprime une pose, ou tout le chibi d'un membre
  /chibi-admin voir         (admins) montre les poses enregistrées d'un membre
  /chibi-admin liste        (admins) qui a un chibi, et combien de poses ?

Chaque membre peut avoir plusieurs poses (neutre, frappe, câlin, salut...) pour des gestes naturels ;
une pose manquante est remplacée par la neutre. Un membre sans chibi est représenté par son avatar Discord.
"""

from __future__ import annotations

import asyncio
import io
import os
import random
import time
import traceback
from collections import OrderedDict
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
from PIL import Image

import images as IMG

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")
DOSSIER_CHIBIS = BASE_DIR / "chibis"
DOSSIER_CHIBIS.mkdir(exist_ok=True)

DELAI_JOUEUR = 5          # secondes entre deux actions d'un même joueur
GIFS_EN_MEME_TEMPS = 1    # la petite machine fabrique un GIF à la fois, les autres attendent
TAILLE_MAX_ENVOI = 10 * 1024 * 1024
TAILLE_CACHE = 30         # chibis gardés en mémoire (les plus utilisés récemment)

MESSAGES = {
    "punch": ["**{a}** met une patate à **{b}** !", "**{a}** envoie **{b}** au tapis !"],
    "slap": ["**{a}** colle une baffe à **{b}** !", "CLAC ! **{b}** s'est pris une gifle de **{a}**."],
    "kick": ["**{a}** envoie **{b}** en orbite !", "**{a}** fait décoller **{b}** d'un coup de pied !"],
    "bonk": ["**{a}** BONK **{b}**. Allez, au coin !", "**{a}** remet les idées en place à **{b}**."],
    "kill": ["**{a}** a éliminé **{b}**... Paix à son chibi.", "**{b}** n'a rien vu venir. Signé **{a}**."],
    "bully": ["**{a}** embête **{b}**... pauvre petit.", "**{a}** se moque de **{b}** !"],
    "hug": ["**{a}** fait un gros câlin à **{b}** !", "**{a}** serre **{b}** très fort !"],
    "kiss": ["**{a}** fait un bisou à **{b}** !", "MWAH ! **{a}** embrasse **{b}**."],
    "pat": ["**{a}** caresse la tête de **{b}**. Pat pat !", "**{a}** fait pat pat à **{b}**."],
    "wave": ["**{a}** fait coucou à **{b}** !", "**{a}** salue **{b}** !"],
    "poke": ["**{a}** embête **{b}** avec son doigt.", "Poke poke ! **{a}** réclame l'attention de **{b}**."],
}
SUR_SOI = {
    "hug": "**{a}** se fait un câlin à soi-même. On t'aime quand même !",
    "kiss": "**{a}** s'embrasse dans le miroir.",
    "kill": "**{a}** s'est auto-éliminé. Bravo.",
}
DESCRIPTIONS = {
    "punch": "Mettre un coup de poing", "slap": "Mettre une gifle", "kick": "Envoyer valser d'un coup de pied",
    "bonk": "Donner un coup de marteau", "kill": "Éliminer (pour de faux !)", "bully": "Se moquer",
    "hug": "Faire un câlin", "kiss": "Faire un bisou", "pat": "Caresser la tête",
    "wave": "Faire coucou", "poke": "Tapoter pour attirer l'attention",
}

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)
file_gif = asyncio.Semaphore(GIFS_EN_MEME_TEMPS)
derniere_action: dict[int, float] = {}
cache: "OrderedDict[str, Image.Image]" = OrderedDict()


# --------------------------------------------------------------------------- #
# Chibis : lecture avec un petit cache mémoire
# --------------------------------------------------------------------------- #
# Rangement : chibis/<id du membre>/<pose>.png   (ex. chibis/123456789/frappe.png)
def dossier_membre(membre_id: int) -> Path:
    return DOSSIER_CHIBIS / str(membre_id)


def fichier_pose(membre_id: int, pose: str) -> Path:
    return dossier_membre(membre_id) / f"{pose}.png"


def poses_enregistrees(membre_id: int) -> dict[str, Path]:
    d = dossier_membre(membre_id)
    if not d.is_dir():
        return {}
    return {p.stem: p for p in d.glob("*.png") if p.stem in IMG.POSES}


def lire_chibi_fichier(chemin: Path) -> Image.Image:
    cle = f"{chemin}:{chemin.stat().st_mtime_ns}"
    if cle in cache:
        cache.move_to_end(cle)
        return cache[cle]
    img = Image.open(chemin).convert("RGBA")
    img.load()
    cache[cle] = img
    while len(cache) > TAILLE_CACHE:
        cache.popitem(last=False)
    return img


async def chibi_de(membre: discord.abc.User) -> dict[str, Image.Image]:
    """Toutes les poses d'un membre. Sans pose neutre, son avatar Discord sert de chibi."""
    poses = {nom: lire_chibi_fichier(chemin) for nom, chemin in poses_enregistrees(membre.id).items()}
    if "neutre" in poses:
        return poses
    cle = f"avatar:{membre.id}:{membre.display_avatar.key}"
    if cle not in cache:
        donnees = await membre.display_avatar.replace(size=256, format="png").read()
        cache[cle] = await asyncio.to_thread(IMG.chibi_depuis_avatar, donnees)
        while len(cache) > TAILLE_CACHE:
            cache.popitem(last=False)
    return {"neutre": cache[cle]}


# --------------------------------------------------------------------------- #
# /chibi <action>
# --------------------------------------------------------------------------- #
groupe = app_commands.Group(name="chibi", description="Fais agir ton chibi sur un autre membre")


async def jouer_action(interaction: discord.Interaction, action: str, cible: discord.Member):
    auteur = interaction.user
    maintenant = time.monotonic()
    reste = DELAI_JOUEUR - (maintenant - derniere_action.get(auteur.id, 0))
    if reste > 0:
        await interaction.response.send_message(f"Doucement ! Réessaie dans {reste:.0f} s.", ephemeral=True)
        return
    derniere_action[auteur.id] = maintenant
    await interaction.response.defer(thinking=True)

    a, b = await chibi_de(auteur), await chibi_de(cible)
    async with file_gif:
        gif = await asyncio.to_thread(IMG.animer, action, a, b)

    if cible.id == auteur.id:
        texte = SUR_SOI.get(action, "**{a}** se fait " + action + " tout seul... ça va ?")
    else:
        texte = random.choice(MESSAGES[action])
    texte = texte.format(a=auteur.display_name, b=cible.display_name)
    await interaction.followup.send(texte, file=discord.File(gif, filename=f"{action}.gif"),
                                    allowed_mentions=discord.AllowedMentions.none())


def creer_commande(action: str) -> app_commands.Command:
    @app_commands.describe(cible="Le membre visé")
    async def commande(interaction: discord.Interaction, cible: discord.Member):
        await jouer_action(interaction, action, cible)

    return app_commands.Command(name=action, description=DESCRIPTIONS[action], callback=commande)


for _action in IMG.ACTIONS:
    groupe.add_command(creer_commande(_action))


# --------------------------------------------------------------------------- #
# /chibi-admin
# --------------------------------------------------------------------------- #
admin = app_commands.Group(name="chibi-admin", description="Gérer les chibis des membres",
                           default_permissions=discord.Permissions(manage_guild=True), guild_only=True)


CHOIX_POSES = [app_commands.Choice(name=desc[:100], value=nom) for nom, desc in IMG.POSES.items()]


@admin.command(name="ajouter", description="Enregistrer (ou remplacer) une pose du chibi d'un membre")
@app_commands.describe(membre="Le membre", image="L'image du chibi (PNG, JPG ou WEBP)",
                       pose="Quelle pose ? (neutre par défaut)",
                       detourer="Retirer le fond automatiquement (oui par défaut)")
@app_commands.choices(pose=CHOIX_POSES)
async def ajouter(interaction: discord.Interaction, membre: discord.Member, image: discord.Attachment,
                  pose: str = "neutre", detourer: bool = True):
    if not (image.content_type or "").startswith("image/"):
        await interaction.response.send_message("Ce fichier n'est pas une image.", ephemeral=True)
        return
    if image.size > TAILLE_MAX_ENVOI:
        await interaction.response.send_message("Image trop lourde (10 Mo maximum).", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        donnees = await image.read()
        chibi = await asyncio.to_thread(IMG.preparer_chibi, donnees, detourer)
    except Exception:
        traceback.print_exc()
        await interaction.followup.send("Impossible de lire cette image.", ephemeral=True)
        return
    dossier_membre(membre.id).mkdir(exist_ok=True)
    chibi.save(fichier_pose(membre.id, pose), "PNG", optimize=True)
    poses = {nom: lire_chibi_fichier(ch) for nom, ch in poses_enregistrees(membre.id).items()}
    manquantes = [p for p in IMG.POSES if p not in poses]
    texte = (f"Pose **{pose}** de **{membre.display_name}** enregistrée. Voici toutes ses poses "
             f"(le damier = transparent).\nRappel : le chibi doit regarder **vers la droite**.")
    if "neutre" not in poses:
        texte += "\n⚠️ Il manque la pose **neutre** : sans elle, c'est l'avatar Discord qui est utilisé."
    if manquantes:
        texte += "\nPoses pas encore fournies (remplacées par la neutre) : " + ", ".join(manquantes)
    if detourer:
        texte += ("\nSi le détourage n'est pas bon, renvoie une image sur fond uni, "
                  "ou mets `detourer: False` si elle est déjà transparente.")
    await interaction.followup.send(texte, file=discord.File(IMG.planche_poses(poses), filename="poses.png"),
                                    ephemeral=True)


@admin.command(name="retirer", description="Supprimer une pose (ou tout le chibi) d'un membre")
@app_commands.describe(pose="Laisser vide pour supprimer toutes ses poses")
@app_commands.choices(pose=CHOIX_POSES)
async def retirer(interaction: discord.Interaction, membre: discord.Member, pose: str | None = None):
    poses = poses_enregistrees(membre.id)
    cibles = [poses[pose]] if pose and pose in poses else ([] if pose else list(poses.values()))
    if not cibles:
        await interaction.response.send_message("Rien à supprimer.", ephemeral=True)
        return
    for chemin in cibles:
        chemin.unlink()
    quoi = f"La pose **{pose}**" if pose else "Toutes les poses"
    await interaction.response.send_message(f"{quoi} de **{membre.display_name}** supprimée(s).", ephemeral=True)


@admin.command(name="voir", description="Voir les poses enregistrées d'un membre")
async def voir(interaction: discord.Interaction, membre: discord.Member):
    poses = {nom: lire_chibi_fichier(ch) for nom, ch in poses_enregistrees(membre.id).items()}
    if not poses:
        await interaction.response.send_message(f"**{membre.display_name}** n'a pas de chibi.", ephemeral=True)
        return
    await interaction.response.send_message(
        file=discord.File(IMG.planche_poses(poses), filename="poses.png"), ephemeral=True)


@admin.command(name="liste", description="Qui a un chibi, et combien de poses ?")
async def liste(interaction: discord.Interaction):
    lignes = []
    for d in sorted(DOSSIER_CHIBIS.iterdir()):
        if d.is_dir() and d.name.isdigit():
            n = len(poses_enregistrees(int(d.name)))
            if n:
                lignes.append(f"<@{d.name}> : {n}/{len(IMG.POSES)} poses")
    texte = f"**{len(lignes)} chibi(s) enregistré(s).**\n" + "\n".join(lignes)
    await interaction.response.send_message(texte[:1900], ephemeral=True,
                                            allowed_mentions=discord.AllowedMentions.none())


# --------------------------------------------------------------------------- #
# Démarrage
# --------------------------------------------------------------------------- #
@bot.tree.error
async def erreur(interaction: discord.Interaction, err: app_commands.AppCommandError):
    traceback.print_exception(err)
    msg = "Oups, mon chibi a trébuché. Réessaie !"
    try:
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)
    except discord.HTTPException:
        pass


@bot.event
async def setup_hook():
    bot.tree.add_command(groupe)
    bot.tree.add_command(admin)
    if GUILD_ID:
        serveur = discord.Object(id=int(GUILD_ID))
        bot.tree.copy_global_to(guild=serveur)
        await bot.tree.sync(guild=serveur)       # commandes disponibles tout de suite sur ce serveur
    else:
        await bot.tree.sync()                    # global : peut mettre jusqu'à 1 h à apparaître


@bot.event
async def on_ready():
    print(f"Connecté en tant que {bot.user} — {sum(1 for d in DOSSIER_CHIBIS.iterdir() if d.is_dir())} chibis.")


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("DISCORD_TOKEN manquant dans le fichier .env")
    bot.run(TOKEN)
