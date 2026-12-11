#!/bin/bash
# Installe le bot Chibi sur la machine Google Cloud (à côté de Méphisto, sans y toucher)
# et le lance comme service (redémarrage automatique).
# Les chibis déjà enregistrés (dossier ~/chibi/chibis) sont conservés.
set -e
echo "== Installation des paquets =="
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv unzip fonts-dejavu-core > /dev/null
mkdir -p ~/chibi/chibis
cd ~/chibi
unzip -o -q ~/chibi.zip
python3 -m venv .venv
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt

sudo tee /etc/systemd/system/chibi.service > /dev/null <<EOF
[Unit]
Description=Bot Discord Chibi
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$HOME/chibi
ExecStart=$HOME/chibi/.venv/bin/python -u bot.py
Restart=always
RestartSec=10
MemoryMax=250M

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable chibi > /dev/null 2>&1

if [ ! -f ~/chibi/.env ]; then
  echo
  echo "=================================================================="
  echo " Collez le TOKEN du bot Chibi puis appuyez sur Entree."
  echo " (rien ne s'affiche pendant le collage, c'est normal)"
  echo "=================================================================="
  read -rsp "Token : " T
  echo
  read -rp "ID du serveur Discord (Entree pour passer) : " G
  printf 'DISCORD_TOKEN=%s\nGUILD_ID=%s\n' "$T" "$G" > ~/chibi/.env
  chmod 600 ~/chibi/.env
  unset T
fi
sudo systemctl restart chibi
sleep 12
sudo journalctl -u chibi -n 5 --no-pager --output=cat | grep -E "Connect|Error|error" || true
echo "INSTALL_CHIBI_TERMINEE"
