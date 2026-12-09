#pragma once

// Copier dans le dossier du sketch sous le nom ProvisioningSite.h.
// Indiquer le nom HTTPS présent dans le certificat du serveur.
// Omettre le port pour HTTPS standard (443), ou préciser le port de départ.
#define SMARTFARM_SITE_URL "https://smartfarm.local:8443"

// Remplacer le contenu par le PEM public de l'autorité approuvée du site.
// Conserver les délimiteurs et les sauts de ligne. Exclure toute clé privée.
// Les chaînes adjacentes évitent de scinder une macro sur plusieurs lignes.
#define SMARTFARM_SITE_CA \
  "-----BEGIN CERTIFICATE-----\n" \
  "REMPLACER_PAR_LE_CERTIFICAT_PUBLIC_DE_L_AUTORITE\n" \
  "-----END CERTIFICATE-----\n"

// Facultatif sur un réseau isolé : nom du serveur horaire fourni par le site.
// #define SMARTFARM_SITE_NTP "horloge.smartfarm.local"

