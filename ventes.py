# bash

# ============================================================
#  BOT RAPPORT VENTES — Adapté au fichier ventes.csv
#  Colonnes : id_vente | id_client | id_produit | date_vente
#             quantité | montant_total | channel
#  Canaux   : Marketplace | Online | Retail
#  Période  : Jan 2024 → Mai 2025 (17 mois)
# ============================================================

import pandas as pd
import smtplib
import json
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text      import MIMEText
from datetime             import datetime
from pathlib              import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ──────────────────────────────────────────────
#  CONFIGURATION — à changer pour chaque client
# ──────────────────────────────────────────────
FICHIER_CSV    = "ventes.csv"
FICHIER_HTML   = "rapport_ventes.html"
FICHIER_LOG    = "logs/historique.json"
NOM_ENTREPRISE = "Mon Entreprise"      # ← CHANGER : nom du client
DEVISE         = ""                    # ← CHANGER : "FCFA", "€", "$", etc.
PERIODE_LABEL  = "Jan 2024 – Mai 2025" # ← CHANGER : période du fichier


# ════════════════════════════════════════════════════════════
#  CLASSE 1 : ANALYSEUR
#  ⚠ Colonnes utilisées : montant_total, channel,
#    id_produit, id_client, date_vente, quantité
# ════════════════════════════════════════════════════════════

class AnalyseurVentes:

    def __init__(self, chemin):
        self.chemin = chemin
        self.df     = None
        self.kpis   = {}

    def charger(self):
        try:
            # ← ADAPTER : changer "utf-8" en "latin-1" si erreur d'encodage
            self.df = pd.read_csv(self.chemin, encoding="utf-8")
            print(f"  ✓ {len(self.df):,} lignes chargées")
            return True
        except FileNotFoundError:
            print(f"  ✗ Fichier '{self.chemin}' introuvable")
            return False
        except Exception as e:
            print(f"  ✗ Erreur lecture : {e}")
            return False

    def nettoyer(self):
        df = self.df.copy()

        # Supprimer doublons et lignes vides
        avant = len(df)
        df = df.dropna().drop_duplicates()
        if avant != len(df):
            print(f"  ✓ {avant - len(df)} ligne(s) supprimée(s)")

        # ← ADAPTER : changer le format de date si différent
        # Format actuel : "2024-01-15" (ISO)
        # Autres formats possibles : "%d/%m/%Y", "%m/%d/%Y"
        df["date_vente"] = pd.to_datetime(df["date_vente"], errors="coerce")
        df = df.dropna(subset=["date_vente"])

        df["mois"]     = df["date_vente"].dt.to_period("M")
        df["annee"]    = df["date_vente"].dt.year
        df["trimestre"]= df["date_vente"].dt.quarter

        print(f"  ✓ Dataset propre : {len(df):,} lignes")
        self.df = df
        return self

    def analyser(self):
        df = self.df

        # ── KPIs globaux
        # ← ADAPTER : "montant_total" = colonne du chiffre d'affaires
        ca_total    = df["montant_total"].sum()
        nb_ventes   = len(df)
        panier_moy  = df["montant_total"].mean()
        # ← ADAPTER : "quantité" = colonne des quantités vendues
        qte_totale  = df["quantité"].sum()

        # ── Par canal
        # ← ADAPTER : "channel" = colonne du canal de vente
        # Si pas de canal → supprimer ce bloc et mettre par_channel = {}
        par_channel = df.groupby("channel").agg(
            ca    =("montant_total", "sum"),
            nb    =("montant_total", "count"),
            panier=("montant_total", "mean")
        ).sort_values("ca", ascending=False)

        top_channel    = par_channel.index[0]
        top_channel_ca = int(par_channel["ca"].iloc[0])

        # ── Top produits
        # ← ADAPTER : "id_produit" = colonne des produits
        # Si tu as les vrais noms : changer "id_produit" par "nom_produit"
        top_produits = df.groupby("id_produit").agg(
            ca =("montant_total", "sum"),
            nb =("montant_total", "count"),
            qte=("quantité",      "sum")
        ).sort_values("ca", ascending=False).head(10)

        # ── Top clients
        # ← ADAPTER : "id_client" = colonne des clients
        top_clients = df.groupby("id_client").agg(
            ca=("montant_total", "sum"),
            nb=("montant_total", "count")
        ).sort_values("ca", ascending=False).head(10)

        # ── Évolution mensuelle
        mensuel      = df.groupby("mois")["montant_total"].sum()
        meilleur     = str(mensuel.idxmax())
        meilleur_ca  = int(mensuel.max())
        pire         = str(mensuel.idxmin())
        pire_ca      = int(mensuel.min())

        # ── Par année
        par_annee = df.groupby("annee").agg(
            ca=("montant_total", "sum"),
            nb=("montant_total", "count")
        )

        # ── Tendance : 1ère moitié vs 2ème moitié
        vals = list(mensuel.values)
        if len(vals) >= 2:
            mi      = len(vals) // 2
            ca_dep  = sum(vals[:mi])
            ca_fin  = sum(vals[mi:])
            tendance= ((ca_fin - ca_dep) / ca_dep * 100) if ca_dep else 0
        else:
            tendance = 0

        self.kpis = {
            "ca_total"        : int(ca_total),
            "nb_ventes"       : int(nb_ventes),
            "panier_moyen"    : round(float(panier_moy), 0),
            "qte_totale"      : int(qte_totale),
            "top_channel"     : top_channel,
            "top_channel_ca"  : top_channel_ca,
            "top_produit_id"  : int(top_produits.index[0]),
            "top_produit_ca"  : int(top_produits["ca"].iloc[0]),
            "top_client_id"   : int(top_clients.index[0]),
            "top_client_ca"   : int(top_clients["ca"].iloc[0]),
            "meilleur_mois"   : meilleur,
            "meilleur_mois_ca": meilleur_ca,
            "pire_mois"       : pire,
            "pire_mois_ca"    : pire_ca,
            "tendance_pct"    : round(tendance, 1),
            "par_channel"     : {
                k: {"ca": int(v["ca"]), "nb": int(v["nb"]),
                    "panier": int(v["panier"])}
                for k, v in par_channel.iterrows()
            },
            "top_produits": {
                str(idx): {"ca": int(r["ca"]), "nb": int(r["nb"]),
                            "qte": int(r["qte"])}
                for idx, r in top_produits.iterrows()
            },
            "top_clients": {
                str(idx): {"ca": int(r["ca"]), "nb": int(r["nb"])}
                for idx, r in top_clients.iterrows()
            },
            "mensuel"   : {str(k): int(v) for k, v in mensuel.items()},
            "par_annee" : {
                int(k): {"ca": int(v["ca"]), "nb": int(v["nb"])}
                for k, v in par_annee.iterrows()
            },
            "genere_le" : datetime.now().strftime("%d/%m/%Y à %H:%M"),
            "nom_entreprise": NOM_ENTREPRISE,
            "devise"        : DEVISE,
            "periode"       : PERIODE_LABEL,
        }

        print(f"  ✓ KPIs calculés — CA total : {ca_total:,.0f} {DEVISE}")
        return self


# ════════════════════════════════════════════════════════════
#  CLASSE 2 : GÉNÉRATEUR HTML
# ════════════════════════════════════════════════════════════

class GenerateurRapport:

    def __init__(self, kpis):
        self.kpis = kpis

    def _tendance_badge(self):
        t = self.kpis["tendance_pct"]
        if t > 0:
            return (f'<span style="background:#064E3B;color:#34D399;'
                    f'padding:4px 12px;border-radius:20px;font-size:12px;'
                    f'font-weight:600">▲ +{t:.1f}%</span>')
        elif t < 0:
            return (f'<span style="background:#450A0A;color:#F87171;'
                    f'padding:4px 12px;border-radius:20px;font-size:12px;'
                    f'font-weight:600">▼ {t:.1f}%</span>')
        return (f'<span style="background:#1E293B;color:#94A3B8;'
                f'padding:4px 12px;border-radius:20px;font-size:12px">'
                f'→ Stable</span>')

    def _channel_bars(self):
        k   = self.kpis
        d   = DEVISE
        html= ""
        colors = {
            "Marketplace": "#3B82F6",
            "Online"     : "#10B981",
            "Retail"     : "#F59E0B",
        }
        ca_t = k["ca_total"]
        for ch, info in k["par_channel"].items():
            pct = info["ca"] / ca_t * 100 if ca_t else 0
            col = colors.get(ch, "#6B7280")
            html += f"""
            <div style="margin-bottom:16px">
              <div style="display:flex;justify-content:space-between;
                          margin-bottom:6px">
                <div style="display:flex;align-items:center;gap:8px">
                  <div style="width:10px;height:10px;border-radius:50%;
                              background:{col}"></div>
                  <span style="color:#CBD5E1;font-size:13px">{ch}</span>
                </div>
                <div style="text-align:right">
                  <span style="color:#F1F5F9;font-weight:600;
                               font-size:13px">{info['ca']:,} {d}</span>
                  <span style="color:#64748B;font-size:11px;
                               margin-left:8px">{info['nb']:,} ventes</span>
                </div>
              </div>
              <div style="background:#0F172A;border-radius:4px;height:8px">
                <div style="background:{col};width:{pct:.1f}%;
                            height:8px;border-radius:4px"></div>
              </div>
              <div style="font-size:11px;color:#64748B;margin-top:3px">
                Panier moy. : {info['panier']:,} {d}
              </div>
            </div>"""
        return html

    def _produit_rows(self):
        medals = ["🥇","🥈","🥉","4","5","6","7","8","9","10"]
        html   = ""
        ca_t   = self.kpis["ca_total"]
        d      = DEVISE
        for i, (pid, info) in enumerate(self.kpis["top_produits"].items()):
            pct = info["ca"] / ca_t * 100 if ca_t else 0
            html += f"""
            <tr style="border-bottom:1px solid #1E293B">
              <td style="padding:10px 8px;font-size:16px">{medals[i]}</td>
              <td style="padding:10px 12px;font-family:monospace;
                         font-size:12px;color:#94A3B8">
                Produit #{pid}</td>
              <td style="padding:10px 12px;font-weight:600;
                         color:#F1F5F9;text-align:right">
                {info['ca']:,} {d}</td>
              <td style="padding:10px 12px;color:#64748B;text-align:right">
                {info['nb']:,}</td>
              <td style="padding:10px 12px;width:100px">
                <div style="background:#0F172A;border-radius:3px;height:5px">
                  <div style="background:#3B82F6;width:{pct:.1f}%;
                              height:5px;border-radius:3px"></div>
                </div>
                <span style="font-size:10px;color:#64748B">{pct:.1f}%</span>
              </td>
            </tr>"""
        return html

    def _client_rows(self):
        medals = ["🥇","🥈","🥉","4","5","6","7","8","9","10"]
        html   = ""
        d      = DEVISE
        for i, (cid, info) in enumerate(self.kpis["top_clients"].items()):
            html += f"""
            <tr style="border-bottom:1px solid #1E293B">
              <td style="padding:10px 8px;font-size:16px">{medals[i]}</td>
              <td style="padding:10px 12px;font-family:monospace;
                         font-size:12px;color:#94A3B8">
                Client #{cid}</td>
              <td style="padding:10px 12px;font-weight:600;
                         color:#F1F5F9;text-align:right">
                {info['ca']:,} {d}</td>
              <td style="padding:10px 12px;color:#64748B;text-align:right">
                {info['nb']}</td>
            </tr>"""
        return html

    def _sparkline(self):
        vals   = list(self.kpis["mensuel"].values())
        labels = list(self.kpis["mensuel"].keys())
        if len(vals) < 2:
            return "", "", ""
        w, h   = 680, 100
        mn, mx = min(vals), max(vals)
        rng    = mx - mn if mx != mn else 1
        pts    = []
        for i, v in enumerate(vals):
            x = int(i / (len(vals) - 1) * w)
            y = int(h - (v - mn) / rng * (h - 16) - 8)
            pts.append(f"{x},{y}")
        poly  = " ".join(pts)
        area  = f"0,{h} {poly} {w},{h}"
        ticks = ""
        for i, lbl in enumerate(labels):
            if i % 2 == 0:
                x     = int(i / (len(labels) - 1) * w)
                short = lbl[5:] + "/" + lbl[2:4]
                ticks += (f'<text x="{x}" y="{h+14}" text-anchor="middle" '
                          f'font-size="9" fill="#64748B">{short}</text>')
        return poly, area, ticks

    def generer_html(self):
        k    = self.kpis
        d    = DEVISE
        spark= self._sparkline()
        poly = spark[0] if spark else ""
        area = spark[1] if spark else ""
        ticks= spark[2] if spark else ""

        annee_html = ""
        for yr, info in k["par_annee"].items():
            note = " *" if yr == max(k["par_annee"].keys()) else ""
            annee_html += f"""
            <div style="background:#0F172A;border-radius:8px;padding:20px">
              <div style="font-size:11px;color:#64748B;margin-bottom:6px">
                Année {yr}{note}</div>
              <div style="font-family:monospace;font-size:26px;
                          font-weight:600;color:#F8FAFC">
                {info['ca']//1000:,}K</div>
              <div style="font-size:12px;color:#64748B;margin-top:4px">
                {info['nb']:,} transactions</div>
            </div>"""

        return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rapport — {k['nom_entreprise']}</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@300;400;500;600&display=swap');
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{font-family:'IBM Plex Sans',sans-serif;background:#0F172A;
       color:#E2E8F0;min-height:100vh;padding:28px 16px}}
  .wrap{{max-width:820px;margin:0 auto}}
  table{{width:100%;border-collapse:collapse}}
  th{{padding:8px 12px;text-align:right;font-size:10px;color:#64748B;
      font-weight:500;text-transform:uppercase;letter-spacing:.06em;
      border-bottom:1px solid #334155}}
  th:nth-child(1),th:nth-child(2){{text-align:left}}
</style>
</head>
<body>
<div class="wrap">

  <!-- HEADER -->
  <div style="margin-bottom:28px">
    <div style="display:flex;justify-content:space-between;
                align-items:flex-start;flex-wrap:wrap;gap:12px">
      <div>
        <div style="font-family:'IBM Plex Mono',monospace;font-size:10px;
                    letter-spacing:.12em;color:#475569;text-transform:uppercase;
                    margin-bottom:6px">Rapport automatique · v1.0</div>
        <h1 style="font-size:28px;font-weight:600;color:#F8FAFC;
                   letter-spacing:-.02em">{k['nom_entreprise']}</h1>
        <div style="font-size:13px;color:#64748B;margin-top:5px">
          {k['periode']} · {k['nb_ventes']:,} transactions</div>
      </div>
      <div style="text-align:right">
        {self._tendance_badge()}
        <div style="font-family:'IBM Plex Mono',monospace;font-size:10px;
                    color:#334155;margin-top:6px">
          Généré le {k['genere_le']}</div>
      </div>
    </div>
  </div>

  <!-- KPI CARDS -->
  <div style="display:grid;grid-template-columns:repeat(4,1fr);
              gap:10px;margin-bottom:20px">
    <div style="background:#1E293B;border:1px solid #334155;
                border-radius:8px;padding:18px 14px">
      <div style="font-size:10px;color:#64748B;text-transform:uppercase;
                  letter-spacing:.08em;margin-bottom:8px">CA Total</div>
      <div style="font-family:'IBM Plex Mono',monospace;font-size:22px;
                  font-weight:600;color:#F8FAFC">
        {k['ca_total']//1000:,}K</div>
      <div style="font-size:10px;color:#64748B;margin-top:3px">
        {d if d else 'unités monétaires'}</div>
    </div>
    <div style="background:#1E293B;border:1px solid #334155;
                border-radius:8px;padding:18px 14px">
      <div style="font-size:10px;color:#64748B;text-transform:uppercase;
                  letter-spacing:.08em;margin-bottom:8px">Transactions</div>
      <div style="font-family:'IBM Plex Mono',monospace;font-size:22px;
                  font-weight:600;color:#F8FAFC">
        {k['nb_ventes']:,}</div>
      <div style="font-size:10px;color:#64748B;margin-top:3px">
        ventes enregistrées</div>
    </div>
    <div style="background:#1E293B;border:1px solid #334155;
                border-radius:8px;padding:18px 14px">
      <div style="font-size:10px;color:#64748B;text-transform:uppercase;
                  letter-spacing:.08em;margin-bottom:8px">Panier moyen</div>
      <div style="font-family:'IBM Plex Mono',monospace;font-size:22px;
                  font-weight:600;color:#F8FAFC">
        {int(k['panier_moyen']):,}</div>
      <div style="font-size:10px;color:#64748B;margin-top:3px">
        par transaction</div>
    </div>
    <div style="background:#1E293B;border:1px solid #334155;
                border-radius:8px;padding:18px 14px">
      <div style="font-size:10px;color:#64748B;text-transform:uppercase;
                  letter-spacing:.08em;margin-bottom:8px">Qté vendue</div>
      <div style="font-family:'IBM Plex Mono',monospace;font-size:22px;
                  font-weight:600;color:#F8FAFC">
        {k['qte_totale']//1000:,}K</div>
      <div style="font-size:10px;color:#64748B;margin-top:3px">
        unités totales</div>
    </div>
  </div>

  <!-- FAITS MARQUANTS -->
  <div style="background:#1E293B;border:1px solid #334155;
              border-radius:8px;padding:22px;margin-bottom:14px">
    <div style="font-size:11px;color:#94A3B8;text-transform:uppercase;
                letter-spacing:.09em;margin-bottom:18px;padding-bottom:10px;
                border-bottom:1px solid #334155">Faits marquants</div>
    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px">
      <div style="background:#0F172A;border-radius:6px;padding:14px">
        <div style="font-size:10px;color:#64748B;margin-bottom:4px">
          Meilleur mois</div>
        <div style="font-family:'IBM Plex Mono',monospace;font-size:15px;
                    font-weight:600;color:#F1F5F9">{k['meilleur_mois']}</div>
        <div style="font-size:11px;color:#64748B;margin-top:2px">
          {k['meilleur_mois_ca']:,} {d}</div>
      </div>
      <div style="background:#0F172A;border-radius:6px;padding:14px">
        <div style="font-size:10px;color:#64748B;margin-bottom:4px">
          Top produit</div>
        <div style="font-family:'IBM Plex Mono',monospace;font-size:15px;
                    font-weight:600;color:#F1F5F9">
          #{k['top_produit_id']}</div>
        <div style="font-size:11px;color:#64748B;margin-top:2px">
          {k['top_produit_ca']:,} {d} de CA</div>
      </div>
      <div style="background:#0F172A;border-radius:6px;padding:14px">
        <div style="font-size:10px;color:#64748B;margin-bottom:4px">
          Top client</div>
        <div style="font-family:'IBM Plex Mono',monospace;font-size:15px;
                    font-weight:600;color:#F1F5F9">
          #{k['top_client_id']}</div>
        <div style="font-size:11px;color:#64748B;margin-top:2px">
          {k['top_client_ca']:,} {d} dépensés</div>
      </div>
    </div>
  </div>

  <!-- ÉVOLUTION MENSUELLE -->
  <div style="background:#1E293B;border:1px solid #334155;
              border-radius:8px;padding:22px;margin-bottom:14px">
    <div style="font-size:11px;color:#94A3B8;text-transform:uppercase;
                letter-spacing:.09em;margin-bottom:18px;padding-bottom:10px;
                border-bottom:1px solid #334155">Évolution mensuelle du CA</div>
    <div style="overflow-x:auto">
      <svg viewBox="0 0 700 118" xmlns="http://www.w3.org/2000/svg"
           style="width:100%;display:block">
        <defs>
          <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#3B82F6" stop-opacity=".2"/>
            <stop offset="100%" stop-color="#3B82F6" stop-opacity="0"/>
          </linearGradient>
        </defs>
        <polygon points="{area}" fill="url(#g)"/>
        <polyline points="{poly}" fill="none" stroke="#3B82F6"
                  stroke-width="2.2" stroke-linejoin="round"/>
        {ticks}
      </svg>
    </div>
    <div style="display:flex;justify-content:space-between;
                font-size:11px;color:#64748B;margin-top:8px">
      <span>Jan 2024</span>
      <span style="font-family:'IBM Plex Mono',monospace;color:#34D399">
        Pic : {k['meilleur_mois']} — {k['meilleur_mois_ca']:,} {d}</span>
      <span>Mai 2025</span>
    </div>
  </div>

  <!-- CANAUX -->
  <div style="background:#1E293B;border:1px solid #334155;
              border-radius:8px;padding:22px;margin-bottom:14px">
    <div style="font-size:11px;color:#94A3B8;text-transform:uppercase;
                letter-spacing:.09em;margin-bottom:18px;padding-bottom:10px;
                border-bottom:1px solid #334155">CA par canal de vente</div>
    {self._channel_bars()}
  </div>

  <!-- TOP PRODUITS -->
  <div style="background:#1E293B;border:1px solid #334155;
              border-radius:8px;padding:22px;margin-bottom:14px">
    <div style="font-size:11px;color:#94A3B8;text-transform:uppercase;
                letter-spacing:.09em;margin-bottom:18px;padding-bottom:10px;
                border-bottom:1px solid #334155">Top 10 produits par CA</div>
    <table>
      <tr>
        <th></th><th>Produit</th>
        <th>CA</th><th>Ventes</th><th>Part</th>
      </tr>
      {self._produit_rows()}
    </table>
  </div>

  <!-- TOP CLIENTS -->
  <div style="background:#1E293B;border:1px solid #334155;
              border-radius:8px;padding:22px;margin-bottom:14px">
    <div style="font-size:11px;color:#94A3B8;text-transform:uppercase;
                letter-spacing:.09em;margin-bottom:18px;padding-bottom:10px;
                border-bottom:1px solid #334155">Top 10 clients par CA</div>
    <table>
      <tr>
        <th></th><th>Client</th>
        <th>CA total</th><th>Commandes</th>
      </tr>
      {self._client_rows()}
    </table>
  </div>

  <!-- ANNÉES -->
  <div style="background:#1E293B;border:1px solid #334155;
              border-radius:8px;padding:22px;margin-bottom:14px">
    <div style="font-size:11px;color:#94A3B8;text-transform:uppercase;
                letter-spacing:.09em;margin-bottom:18px;padding-bottom:10px;
                border-bottom:1px solid #334155">Vue par année</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));
                gap:10px">{annee_html}</div>
    <div style="font-size:10px;color:#475569;margin-top:10px">
      * Année en cours — données partielles</div>
  </div>

  <!-- FOOTER -->
  <div style="text-align:center;padding:20px 0;font-family:'IBM Plex Mono',monospace;
              font-size:10px;color:#1E293B">
    BotRapport v1.0 · {k['nom_entreprise']} · {k['genere_le']}
  </div>

</div>
</body>
</html>"""

    def sauvegarder(self, chemin=FICHIER_HTML):
        html = self.generer_html()
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"  ✓ Rapport HTML → {chemin}")
        return html


# ════════════════════════════════════════════════════════════
#  CLASSE 3 : EXPÉDITEUR EMAIL
# ════════════════════════════════════════════════════════════

class ExpéditeurEmail:

    def __init__(self):
        self.expediteur   = os.getenv("EMAIL_EXPEDITEUR")
        self.mot_de_passe = os.getenv("EMAIL_MOT_DE_PASSE")
        self.destinataire = os.getenv("EMAIL_DESTINATAIRE")

    def envoyer(self, sujet, corps_html):
        if not all([self.expediteur, self.mot_de_passe, self.destinataire]):
            print("  ⚠ Email ignoré — configurer .env")
            return False
        try:
            msg            = MIMEMultipart("alternative")
            msg["Subject"] = sujet
            msg["From"]    = self.expediteur
            msg["To"]      = self.destinataire
            msg.attach(MIMEText("Rapport disponible.", "plain", "utf-8"))
            msg.attach(MIMEText(corps_html, "html", "utf-8"))
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
                s.login(self.expediteur, self.mot_de_passe)
                s.sendmail(self.expediteur, [self.destinataire], msg.as_string())
            print(f"  ✓ Email envoyé → {self.destinataire}")
            return True
        except smtplib.SMTPAuthenticationError:
            print("  ✗ Auth Gmail échouée — vérifier .env")
            return False
        except Exception as e:
            print(f"  ✗ Erreur email : {e}")
            return False


# ════════════════════════════════════════════════════════════
#  CLASSE 4 : LOGGER JSON
# ════════════════════════════════════════════════════════════

class LoggerJSON:

    def enregistrer(self, kpis, email_ok, rapport_ok):
        Path("logs").mkdir(exist_ok=True)
        historique = []
        p = Path(FICHIER_LOG)
        if p.exists():
            try:
                with open(p, encoding="utf-8") as f:
                    historique = json.load(f)
            except Exception:
                historique = []

        historique.append({
            "timestamp"   : datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "ca_total"    : kpis.get("ca_total"),
            "nb_ventes"   : kpis.get("nb_ventes"),
            "top_channel" : kpis.get("top_channel"),
            "top_produit" : kpis.get("top_produit_id"),
            "tendance"    : kpis.get("tendance_pct"),
            "email_envoye": email_ok,
            "rapport_html": rapport_ok,
            "statut"      : "succès" if rapport_ok else "echec"
        })
        historique = historique[-100:]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(historique, f, ensure_ascii=False, indent=2)
        print(f"  ✓ Log sauvegardé ({len(historique)} entrée(s))")

    def afficher(self, n=3):
        p = Path(FICHIER_LOG)
        if not p.exists():
            return
        with open(p, encoding="utf-8") as f:
            logs = json.load(f)
        print(f"\n  Dernières {min(n, len(logs))} exécution(s) :")
        for l in logs[-n:]:
            ok = "✓" if l["email_envoye"] else "–"
            print(f"    [{ok}] {l['timestamp']} | "
                  f"CA: {l['ca_total']:,} | "
                  f"Email: {'oui' if l['email_envoye'] else 'non'}")


# ════════════════════════════════════════════════════════════
#  ORCHESTRATEUR
# ════════════════════════════════════════════════════════════

def executer_bot(chemin_csv=FICHIER_CSV):
    email_ok = rapport_ok = False
    kpis     = {}
    sep      = "═" * 54

    print(f"\n{sep}")
    print(f"  BOT RAPPORT VENTES — DÉMARRAGE")
    print(f"  {datetime.now().strftime('%d/%m/%Y à %H:%M:%S')}")
    print(sep)

    try:
        print("\n[1/4] Analyse des données...")
        a = AnalyseurVentes(chemin_csv)
        if not a.charger():
            return False
        a.nettoyer().analyser()
        kpis = a.kpis

        print("\n[2/4] Génération du rapport HTML...")
        g    = GenerateurRapport(kpis)
        html = g.sauvegarder(FICHIER_HTML)
        rapport_ok = True

        print("\n[3/4] Envoi de l'email...")
        sujet = (f"Rapport {kpis['nom_entreprise']} — "
                 f"{datetime.now().strftime('%d/%m/%Y')} | "
                 f"CA: {kpis['ca_total']:,} {DEVISE}")
        email_ok = ExpéditeurEmail().envoyer(sujet, html)

        print("\n[4/4] Sauvegarde du log...")
        logger = LoggerJSON()
        logger.enregistrer(kpis, email_ok, rapport_ok)
        logger.afficher()

    except Exception as e:
        print(f"\n  ✗ Erreur : {e}")
        return False

    print(f"\n{sep}")
    print("  RÉSUMÉ")
    print(sep)
    print(f"  CA Total       : {kpis.get('ca_total',0):,} {DEVISE}")
    print(f"  Transactions   : {kpis.get('nb_ventes',0):,}")
    print(f"  Panier moyen   : {kpis.get('panier_moyen',0):,} {DEVISE}")
    print(f"  Top canal      : {kpis.get('top_channel','')}")
    print(f"  Tendance       : {kpis.get('tendance_pct',0):+.1f}%")
    print(f"  Rapport HTML   : {'✓' if rapport_ok else '✗'}")
    print(f"  Email          : {'✓ Envoyé' if email_ok else '– Non envoyé'}")
    print(sep)
    return rapport_ok


if __name__ == "__main__":
    succes = executer_bot()
    if succes:
        print("\n✅ Bot terminé avec succès !\n")
    else:
        print("\n⚠️  Vérifier les erreurs ci-dessus.\n")

