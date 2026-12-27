# DomoLink Matter

Superviseur **100 % local** pour vos réseaux **Matter & Thread** dans Home Assistant, compagnon de l'intégration officielle Matter (zéro doublon d'entités, zéro dépendance externe).

## Fonctionnalités
- **Auto-détection** de l'URL WebSocket de votre Matter Server Home Assistant.
- **Audit Santé Matter & Thread (`/100`)** :
  - Détection automatique des **nœuds fantômes / doublons de numéro de série** (`*_2`).
  - Alerte **surcharge Multi-Admin** (≥ 3 fabrics sur capteur sur batterie ICD).
  - Alerte **signal Thread faible** (`RSSI ≤ -85 dBm` ou `LQI ≤ 1`).
  - Alerte **micro-coupures pile / reboots répétés** (`BootReason = PowerOn`) et batterie faible (`%`, `V`, type `AAA`/`CR2032`).
- **Topologie Thread interactive (SVG)** : Border Router → Routeurs → Enfants avec RSSI et LQI colorés.
- **Actions 1-clic** : **💡 Identifier (LED)**, **🔄 Ré-interviewer**, **🏓 Ping**, **📋 Diagnostic anonymisé**, **🗑 Supprimer nœud fantôme**.

## Installation (HACS)
Ajoutez `https://github.com/SocrateMobile/DomoLink-Matter` comme dépôt personnalisé (catégorie **Intégration**) dans HACS, installez, redémarrez Home Assistant, puis ajoutez **DomoLink Matter**.
