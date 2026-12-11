# Bot Chibi — mise en ligne

Le bot tourne sur la **même machine Google Cloud que Méphisto** (`mephisto`, zone `us-central1-a`),
dans son propre dossier `~/chibi` et son propre service `chibi`. Méphisto n'est pas touché.

## 1. Créer le bot sur Discord (5 min)

1. Ouvre https://discord.com/developers/applications, puis clique sur **New Application** et nomme-la « Chibi ».
2. Dans l'onglet **Bot**, clique sur **Reset Token** et copie le token. Garde-le pour l'étape 2 et ne le partage pas.
3. Dans l'onglet **OAuth2 → URL Generator** :
   - pour les *Scopes*, coche `bot` et `applications.commands` ;
   - pour les *Bot Permissions*, coche `Send Messages`, `Attach Files` et `Use Slash Commands`.
   - Ouvre l'URL générée et invite le bot sur ton serveur.
4. Récupère l'ID du serveur : dans Discord, va dans *Paramètres → Avancés* et active le *Mode développeur*.
   Ensuite, fais un clic droit sur le serveur et choisis **Copier l'identifiant**.

## 2. Installer sur la machine (depuis Cloud Shell, comme pour Méphisto)

Envoie dans Cloud Shell (menu ⋮ → *Importer*) `chibi.zip` et `installer_chibi.sh`, puis :

```bash
gcloud compute scp chibi.zip installer_chibi.sh mephisto:~ --zone=us-central1-a
gcloud compute ssh mephisto --zone=us-central1-a -- -t 'bash ~/installer_chibi.sh'
```

Le script demande le token puis l'ID du serveur. À la fin, la ligne « Connecté en tant que Chibi… » doit s'afficher.

## 3. Mettre à jour le code plus tard

Refais l'étape 2 avec le nouveau `chibi.zip`. Le token et les chibis déjà enregistrés sont **conservés**.

## Utilisation

| Commande | Qui | Effet |
|---|---|---|
| `/chibi punch @membre` (et aussi slap, kick, bonk, kill, bully, hug, kiss, pat, wave, poke) | tout le monde | GIF animé de ton chibi qui fait l'action sur l'autre |
| `/chibi-admin ajouter @membre image pose:…` | admins | enregistre une pose (neutre par défaut), fond retiré automatiquement, avec un aperçu de toutes ses poses |
| `/chibi-admin ajouter … detourer:False` | admins | si l'image est déjà transparente ou si le détourage abîme le dessin |
| `/chibi-admin voir @membre` / `retirer @membre [pose]` / `liste` | admins | gérer les chibis |

### Les poses : pour des bras qui bougent naturellement

Une seule image ne permet pas de faire bouger un bras proprement. Chaque membre peut donc avoir **plusieurs images du même chibi**,
et le bot passe de la pose neutre à la pose d'action au moment du geste. Seule la pose **neutre** est obligatoire :
une pose manquante est remplacée par la neutre, et l'animation reste celle d'un dessin qu'on fait pencher.

| Pose | Utilisée pour | À dessiner |
|---|---|---|
| `neutre` | tout (obligatoire) | debout, bras le long du corps |
| `frappe` | punch, slap, bonk, kill | bras tendu vers l'avant, poing ou main ouverte |
| `pied` | kick | jambe tendue vers l'avant |
| `calin` | hug (celui qui fait le câlin, et celui qui le reçoit) | bras ouverts vers l'avant |
| `bisou` | kiss | penché, lèvres en avant |
| `caresse` | pat, poke | main tendue vers l'avant et vers le haut |
| `salut` | wave (les deux persos) | main levée qui fait coucou |
| `moquerie` | bully | bras tendu, doigt pointé, air moqueur |
| `touche` | quand on reçoit punch, slap, kick, bonk ou kill | grimace de douleur, yeux fermés ou en croix |
| `triste` | quand on se fait embêter (bully) | air triste ou apeuré |

**Pour que ce soit naturel** :
- Toutes les poses doivent être dans **le même style, la même taille de perso**, et cadrées **en pied, de la tête aux pieds**.
  Le bot met chaque pose à la même hauteur et garde le dos du perso à la même place.
- Le chibi regarde toujours **vers la droite**. Le bot retourne lui-même celui qui reçoit l'action.
- Le fond doit être **uni** (blanc, couleur unie, ou le faux damier gris et blanc des images d'IA). Un fond détaillé ne peut pas être retiré.
- Astuce : avec un générateur d'images, garde la même image de référence et ne change que la pose dans la consigne.

Un membre sans chibi apparaît avec son avatar Discord sur un petit corps.

**Décor** : dépose un `fond.png` (600×340) dans `~/chibi` pour remplacer le fond rose et bleu, puis redémarre le bot avec
`sudo systemctl restart chibi`.

## Et quand il y a beaucoup de joueurs ?

- **Stockage** : une pose pèse environ 30 Ko. Avec 500 membres et 10 poses chacun, ça fait environ 150 Mo, ce qui passe sans problème.
- **Mémoire** : seuls les 30 chibis utilisés le plus récemment restent en mémoire. Le service est plafonné à 250 Mo
  pour ne jamais gêner Méphisto.
- **Calcul** : un GIF prend 0,2 à 0,5 s. Les GIF sont fabriqués **un par un** dans une file d'attente. Si 10 personnes
  lancent une commande en même temps, la dernière attend quelques secondes, mais le bot ne plante pas.
- **Anti-spam** : 5 s minimum entre deux actions d'un même joueur.

## Commandes utiles sur la machine

```bash
sudo journalctl -u chibi -f          # voir ce que fait le bot (Ctrl+C pour quitter)
sudo systemctl restart chibi         # redémarrer
ls ~/chibi/chibis/*                  # les poses enregistrées (un dossier par ID Discord)
```
