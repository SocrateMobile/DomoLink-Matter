"""Automated Matter & Thread network health audit engine (v2.0)."""
from __future__ import annotations

from .models import MatterAuditIssue, MatterNodeSummary


def run_matter_health_audit(
    nodes: list[MatterNodeSummary],
) -> tuple[int, list[MatterAuditIssue]]:
    """Analyze Matter/Thread/Wi-Fi nodes for ghost duplicates, RF weakness, fabric overload, reboots, OTA, and battery."""
    issues: list[MatterAuditIssue] = []
    score = 100

    # 1. Detect ghost duplicates (same serial_number or same ha_device_id shared by an offline & online node)
    by_serial: dict[str, list[MatterNodeSummary]] = {}
    by_ha_dev: dict[str, list[MatterNodeSummary]] = {}
    for n in nodes:
        if n.serial_number:
            by_serial.setdefault(n.serial_number, []).append(n)
        if n.ha_device_id:
            by_ha_dev.setdefault(n.ha_device_id, []).append(n)

    def _mark_ghosts(group: list[MatterNodeSummary]) -> None:
        if len(group) < 2:
            return
        online = [x for x in group if x.available]
        offline = [x for x in group if not x.available]
        if not online or not offline:
            return
        keeper = max(online, key=lambda x: x.node_id)
        for ghost in offline:
            if ghost.is_ghost_duplicate:
                continue
            ghost.is_ghost_duplicate = True
            ghost.duplicate_of_node_id = keeper.node_id
            ghost.health_status = "critical"
            issues.append(
                MatterAuditIssue(
                    severity="critical",
                    code="ghost_duplicate",
                    title=f"Nœud fantôme détecté (#{ghost.node_id})",
                    detail=(
                        f"Le nœud #{ghost.node_id} ({ghost.name}) est hors ligne et partage le même appareil "
                        f"que le nœud actif #{keeper.node_id} (génère des entités en double *_2)."
                    ),
                    recommendation=f"Supprimez le nœud fantôme #{ghost.node_id} depuis ce panneau puis rechargez Matter.",
                    node_id=ghost.node_id,
                    node_name=ghost.name,
                )
            )

    for grp in by_serial.values():
        _mark_ghosts(grp)
    for grp in by_ha_dev.values():
        _mark_ghosts(grp)

    for n in nodes:
        if n.is_ghost_duplicate:
            score -= 15
            continue

        node_severity = "ok"

        # 2. Offline node (distinguish ICD sleep hint vs hard offline)
        if not n.available:
            node_severity = "offline"
            if n.is_icd:
                idle_min = round((n.icd_idle_seconds or 1800) / 60)
                issues.append(
                    MatterAuditIssue(
                        severity="warning",
                        code="offline_icd",
                        title=f"Capteur sur pile hors ligne (#{n.node_id})",
                        detail=(
                            f"{n.name} est indisponible. S'il s'agit d'un redémarrage récent, "
                            f"un capteur ICD peut mettre jusqu'à {idle_min} min à se réveiller."
                        ),
                        recommendation="Déclenchez le capteur (ouvert/fermé) ou vérifiez sa pile / son maillage Thread.",
                        node_id=n.node_id,
                        node_name=n.name,
                    )
                )
                score -= 8
            else:
                issues.append(
                    MatterAuditIssue(
                        severity="critical",
                        code="offline_mains",
                        title=f"Appareil Matter hors ligne (#{n.node_id})",
                        detail=f"{n.name} ({n.model}) ne répond plus sur le réseau {n.transport.upper()}.",
                        recommendation="Vérifiez son alimentation électrique ou lancez un Ping / Ré-interview.",
                        node_id=n.node_id,
                        node_name=n.name,
                    )
                )
                score -= 12

        # 3. Multi-Admin fabric overload on battery ICD devices
        if (n.is_battery_powered or n.is_icd) and n.commissioned_fabrics >= 3:
            if node_severity == "ok":
                node_severity = "warning"
            issues.append(
                MatterAuditIssue(
                    severity="warning",
                    code="fabric_overload",
                    title=f"Surcharge Multi-Admin ({n.commissioned_fabrics} fabrics) sur #{n.node_id}",
                    detail=(
                        f"{n.name} maintient {n.commissioned_fabrics} contrôleurs simultanés sur batterie "
                        "(fenêtre d'éveil ICD très courte), ce qui provoque des décrochages fréquents."
                    ),
                    recommendation="Supprimez les fabrics inutilisés (via Détails → Multi-Admin) ou faites un reset usine.",
                    node_id=n.node_id,
                    node_name=n.name,
                )
            )
            score -= 6

        # 4. Weak Thread RF signal (RSSI / LQI)
        if n.thread is not None:
            rssi = n.thread.rssi_avg_dbm
            lqi_out = n.thread.lqi_out
            if (rssi is not None and rssi <= -85) or (lqi_out is not None and lqi_out <= 1):
                sev = "critical" if (rssi is not None and rssi <= -88) else "warning"
                if node_severity in ("ok", "warning") and sev == "critical":
                    node_severity = "critical"
                elif node_severity == "ok":
                    node_severity = "warning"
                issues.append(
                    MatterAuditIssue(
                        severity=sev,  # type: ignore[arg-type]
                        code="weak_thread_signal",
                        title=f"Signal Thread faible sur #{n.node_id} ({rssi} dBm)",
                        detail=(
                            f"{n.name} a un signal Thread limite (RSSI moyen {rssi} dBm"
                            + (f", LQI sortant {lqi_out}/3" if lqi_out is not None else "")
                            + ")."
                        ),
                        recommendation="Ajoutez un routeur Thread sur secteur (prise ou ampoule Thread) à mi-chemin.",
                        node_id=n.node_id,
                        node_name=n.name,
                    )
                )
                score -= 10 if sev == "critical" else 5

        # 5. Weak Wi-Fi RF signal
        if n.wifi_rssi_dbm is not None and n.wifi_rssi_dbm <= -78:
            sev = "critical" if n.wifi_rssi_dbm <= -85 else "warning"
            if node_severity == "ok":
                node_severity = sev
            issues.append(
                MatterAuditIssue(
                    severity=sev,  # type: ignore[arg-type]
                    code="weak_wifi_signal",
                    title=f"Signal Wi-Fi faible sur #{n.node_id} ({n.wifi_rssi_dbm} dBm)",
                    detail=f"{n.name} ({n.model}) capte un signal Wi-Fi faible ({n.wifi_rssi_dbm} dBm).",
                    recommendation="Rapprochez un point d'accès / répéteur Wi-Fi 2,4 GHz.",
                    node_id=n.node_id,
                    node_name=n.name,
                )
            )
            score -= 6 if sev == "critical" else 3

        # 6. Repeated power-on reboots on battery devices (loose battery contact)
        if (
            n.is_battery_powered
            and n.reboot_count is not None
            and n.reboot_count >= 5
            and n.boot_reason_code in (1, 2)
        ):
            if node_severity == "ok":
                node_severity = "warning"
            issues.append(
                MatterAuditIssue(
                    severity="warning",
                    code="battery_power_reboots",
                    title=f"Micro-coupures pile détectées sur #{n.node_id} ({n.reboot_count} reboots)",
                    detail=(
                        f"{n.name} a redémarré {n.reboot_count} fois (dernière cause : {n.boot_reason}). "
                        "Typique d'une pile qui bouge légèrement à la fermeture de la porte/fenêtre."
                    ),
                    recommendation="Vérifiez le contact du ressort de la pile ou remplacez la pile.",
                    node_id=n.node_id,
                    node_name=n.name,
                )
            )
            score -= 5

        # 7. Repeated Watchdog reboots on mains-powered devices (e.g. Shelly / Wi-Fi firmware crash)
        if (
            not n.is_battery_powered
            and n.reboot_count is not None
            and n.reboot_count >= 15
            and n.boot_reason_code in (4, 5)
        ):
            if node_severity == "ok":
                node_severity = "warning"
            issues.append(
                MatterAuditIssue(
                    severity="warning",
                    code="mains_watchdog_reboots",
                    title=f"Redémarrages Watchdog fréquents sur #{n.node_id} ({n.reboot_count} reboots)",
                    detail=(
                        f"{n.name} ({n.model}) cumule {n.reboot_count} redémarrages avec pour dernière cause "
                        f"« {n.boot_reason} »."
                    ),
                    recommendation="Vérifiez si une mise à jour firmware OTA est disponible ou contrôlez la stabilité Wi-Fi / alimentation.",
                    node_id=n.node_id,
                    node_name=n.name,
                )
            )
            score -= 4

        # 8. Low battery
        if n.battery_pct is not None and n.battery_pct <= 20:
            sev = "critical" if n.battery_pct <= 10 else "warning"
            if node_severity == "ok":
                node_severity = sev
            issues.append(
                MatterAuditIssue(
                    severity=sev,  # type: ignore[arg-type]
                    code="low_battery",
                    title=f"Batterie faible sur #{n.node_id} ({n.battery_pct} %)",
                    detail=f"{n.name} ({n.battery_type or 'pile'}) approche de la décharge ({n.battery_voltage_v or '?'} V).",
                    recommendation=f"Prévoyez le remplacement ({n.battery_qty or 1}× {n.battery_type or 'pile'}).",
                    node_id=n.node_id,
                    node_name=n.name,
                )
            )
            score -= 8 if sev == "critical" else 4

        # 9. OTA Update available
        if n.ota_update_available:
            issues.append(
                MatterAuditIssue(
                    severity="info",
                    code="ota_update_available",
                    title=f"Mise à jour firmware disponible sur #{n.node_id}",
                    detail=f"{n.name} ({n.software_version or '?'}) peut être mis à jour vers {n.ota_target_version or 'nouvelle version'}.",
                    recommendation="Ouvrez la fiche Détails de l'appareil pour lancer la mise à jour OTA.",
                    node_id=n.node_id,
                    node_name=n.name,
                )
            )

        n.health_status = node_severity  # type: ignore[assignment]

    return max(0, min(100, score)), issues
