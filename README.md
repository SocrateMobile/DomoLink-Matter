# DomoLink Matter (v2.0.0)

**Supervision, pilotage direct, topologie interactive et audit santé 100 % local pour Matter & Thread dans Home Assistant.**

DomoLink Matter se connecte directement au serveur `python-matter-server` déjà installé dans votre Home Assistant (auto-détecté) **sans jamais dupliquer vos entités**, tout en enrichissant votre panneau latéral avec le pilotage, toutes vos entités HA, les pièces & étiquettes, les routeurs de bordure, les images produits et un audit santé unique sur le marché.

## Fonctionnalités v2.0.0

### 🎛️ Pilotage & Entités Live (Cartes + Topologie)
- **Switch ON/OFF direct** (relais, prises, lampes, ventilateurs, serrures, volets) directement sur les cartes **et dans les nœuds de la topologie SVG**.
- **Toutes les entités Home Assistant en direct** (température, humidité, contact, puissance, énergie, batterie, luminosité…) + sliders rapides (luminosité, consigne thermostat).
- **Pièces (`area`) & Étiquettes (`labels`)** synchronisées avec Home Assistant (y compris filtres par pièce/étiquette et affichage dans la topologie).

### 🕸️ Topologie Réseau Unifiée & Routeurs de Bordure
- **Carte SVG interactive** avec Zoom/Pan, filtres (Thread / Wi-Fi / Pièce) et toggles d'affichage (Images, Pièces & Étiquettes, Entités live, Switch ON/OFF).
- **Découverte multi-sources des Routeurs de Bordure & Répéteurs Thread** : API REST locale **OpenThread Border Router (OTBR)**, intégration **HA Thread**, **mDNS**, répéteurs Matter et routeurs parents détectés (RLOC16, canal, PAN ID, rôle Leader/Router, nombre d'enfants).

### 🖼️ Images Produits & Support Universel Matter 1.0 → 1.4
- **Catalogue universel** basé sur les Device Types Matter (éclairages, prises, capteurs, thermostats, volets, serrures, aspirateurs, électroménager, énergie/VE, ponts…).
- **Visuels produits** : icônes SVG nettes par catégorie, métadonnées officielles **CSA DCL** (en cache local 7j) et **upload / URL d'image personnalisée** par modèle ou par appareil.

### 🩺 Audit Santé, Multi-Admin, OTA & Expert
- **Score Santé `/100`** : détection automatique des nœuds fantômes en double, surcharge Multi-Admin sur batterie, micro-coupures pile, redémarrages Watchdog matériel, signal Thread/Wi-Fi faible, batterie critique et mises à jour OTA.
- **Multi-Admin en 1 clic** : ouverture de la fenêtre de partage (code manuel + PIN + QR Matter) et gestion/suppression des fabrics.
- **Mode Expert** : historique RSSI (sparkline), Ping continu (3×/5×), vérification & lancement **OTA firmware**, inspecteur complet d'endpoints/clusters et export **Diagnostic JSON anonymisé**.
- **Notifications HA (`notify.*`)** configurables en cas de passage hors ligne, batterie critique ou pic de redémarrages.

## Installation (HACS)

1. Ouvrez **HACS → Dépôts personnalisés** et ajoutez `https://github.com/SocrateMobile/DomoLink-Matter` (catégorie **Intégration**).
2. Téléchargez **DomoLink Matter** et redémarrez Home Assistant.
3. Allez dans **Paramètres → Appareils et services → Ajouter une intégration → DomoLink Matter**.
