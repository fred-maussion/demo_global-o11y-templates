# Opérations Incendie & Secours — Script de démonstration de bout en bout

Elastic Observability + réponse aux incidents assistée par l'IA sur une plateforme de gestion des secours

| | |
| --- | --- |
| Panne principale (HITL) | CH-01 : Timeout de la passerelle SMS — code d'erreur `FIRE-SMS-GW-TIMEOUT` |
| Panne en arrière-plan (Auto) | CH-18 : OOMKill du pod de géolocalisation — code d'erreur `FIRE-GEOLOC-OOMKILL` |
| Durée | ~12 minutes |

Avant de commencer : vérifier que le tableau de bord **Fire & Rescue · Command centre** est provisionné (voir `README.md`, `provision.sh --feed` sur une démo verrouillée), puis injecter **CH-01 (Timeout passerelle SMS)** depuis la Chaos Console (`/chaos`). Injecter aussi **CH-18 (OOMKill géolocalisation)** : elle s'auto-remédie en arrière-plan et sera révélée à la fin.

> Note pour le présentateur : le tableau de bord, les logs, les requêtes ES|QL et le comportement des pannes ci-dessous ont été vérifiés sur ce scénario. Les étapes assistant IA, cas, runbook et validation par e-mail (actes 3 à 5) suivent le parcours standard de la plateforme — les rejouer une fois sur la démo cible avant de présenter.

---

## Acte 1 — L'impact métier

Tableau de bord Command centre

Une plateforme de gestion des secours est une chaîne : appels, régulation, alerte des équipages, radio, géolocalisation des engins — répartie sur plusieurs clouds et plusieurs casernes. Tout observer au même endroit, et relier les signaux techniques au **délai de départ** que le public ressent réellement, est le défi. \
\
Elastic ingère tout type de donnée dans une même base Search AI, ce qui en fait le socle d'une vision à 360 degrés. \
\
Ouvrons **Fire & Rescue · Command centre**. L'en-tête affiche la bannière d'alertes critiques et les indicateurs clés : disponibilité du SI et consommation du budget SLO, engins en intervention, **délai de départ face à l'objectif de 72 s**, disponibilité du site, latence APM. Le délai de départ dépasse maintenant la cible et le SLO se consomme plus vite que prévu. La tuile « météo » du service **alert-sms** est passée en Critique. \
\
En tant que SRE, notre rôle est d'analyser l'incident, d'exécuter la remédiation et de livrer une analyse de cause racine — pendant que la direction des opérations suit le délai de départ en temps réel.

À montrer : la bannière (`alert-sms`), l'indicateur **Délai de départ** au-dessus de 72 s, la tuile **météo des services** d'alert-sms, le panneau SLO (la ligne « SMS delivery » très au-dessus de 400 ms) et la **carte des engins** en direct — les opérations continuent, mais les équipages sont alertés en retard.

---

## Acte 2 — Trouver l'aiguille

Discover

Cliquer sur la pastille **Discover ↗** du panneau *Active alerts* (ou sur **Logs (Discover)** dans la ligne de navigation). Dans l'éditeur ES|QL, utiliser les requêtes ci-dessous.

Onglet 1 — Source de données

Onglet 2 — Catégorisation ML

```
FROM logs.otel.fire, logs.otel.fire.*, logs.ecs.fire, logs.ecs.fire.*
// Focus on ERROR log messages
```

```
FROM logs.otel.fire, logs.otel.fire.*, logs.ecs.fire, logs.ecs.fire.*
| WHERE severity_text == "ERROR"
| STATS count=COUNT() BY category=CATEGORIZE(body.text)
| SORT count DESC
```

Le parcours d'un SRE peut démarrer de n'importe où dans Elastic. Voyons comment trouver l'aiguille dans la botte de foin des logs de neuf services répartis sur AWS, GCP et Azure. Elastic offre une exploration approfondie des signaux via Kibana et ES|QL, et ses capacités agentiques abaissent la courbe d'apprentissage en traduisant le langage naturel en requêtes. \
\
Avec l'**onglet 1**, je me limite au périmètre des sapeurs-pompiers, en écartant tout autre scénario présent sur la plateforme. Je vois immédiatement un pic soudain du volume de logs.

Focus sur les messages de log ERROR

J'exprime mon intention et l'assistant la traduit en filtre ES|QL. Les messages ERROR augmentent fortement — mais lequel est à l'origine du pic ? \
\
La catégorisation de logs par Machine Learning répond à cette question. Avec l'**onglet 2**, `CATEGORIZE()` regroupe les erreurs par motif et les trie par volume, ce qui isole la catégorie responsable. Le panneau **ML · log anomalies** du tableau de bord montre ce même pic sous forme d'anomalie.

Ouvrir un log de la première catégorie avec le bouton **développer** ; `body.text` contient le message non structuré.

`FIRE-SMS-GW-TIMEOUT` est la cause du pic. Le log indique que la passerelle de l'opérateur SMS expire sur une route (par exemple `operator-route-b`) pour une caserne donnée, avec un p95 au-dessus du seuil de 400 ms, une file qui grossit et des relances. \
\
Mais que cela signifie-t-il pour les engins, et d'où cela vient-il ? La réponse est dans les traces et la carte des services : ouvrir la section **APM · service map** — alert-sms est mis en évidence et ses appelants en subissent les effets. \
\
Et si nous demandions à notre agent une première analyse ?

---

## Acte 3 — Analyse assistée par l'IA

Assistant IA

Cliquer sur **« Explain this log entry »**.

Grâce à l'Elastic AI Context Engine, l'agent dispose du contexte et des compétences pour déterminer une cause racine initiale à partir de l'erreur non structurée, évaluer l'impact et proposer les prochaines étapes. \
\
Il identifie que `FIRE-SMS-GW-TIMEOUT` provient d'une route d'opérateur SMS dégradée : les messages d'alerte des équipages s'accumulent et sont relancés, les accusés de réception arrivent tard, et **cad-dispatch** affiche donc un délai de départ plus long pour les VSAV et les FPT — la cascade d'une alerte lente vers un départ d'engin tardif. \
\
Transformons cela en cas officiel.

Cliquer sur **« Start conversation »**.

Nous entrons en conversation avec l'agent **Fire & Rescue Operations Analyst**, qui reprend le contexte de l'analyse. Nous voulons un tableau de bord qui suit précisément cette erreur, pour disposer d'une preuve claire une fois le problème résolu.

Create a dashboard to track progress of this FIRE-SMS-GW-TIMEOUT issue

Une fois créé, cliquer sur l'**aperçu du tableau de bord** — taux d'erreur dans le temps, casernes et routes touchées, latence p95 des SMS et délai de départ. Enregistrer le tableau de bord.

---

## Acte 4 — Création du cas et runbook

Human-in-the-Loop

Transformons ce contexte et ce tableau de bord en un cas exploitable, avec la remédiation issue du runbook interne.

Create an observability case and link the dashboard to track the resolution. Find the appropriate remediation actions from the internal runbook.

Cliquer sur **« Go to case »**.

Le cas consolide l'investigation et les étapes de remédiation exactes du runbook : confirmer la route dégradée et sa version de configuration, vérifier la profondeur de file SMS et les relances, corréler l'attente d'accusé dans cad-dispatch, puis **basculer sur la route SMS secondaire** et vérifier que le p95 repasse sous 400 ms. \
\
Le runbook exige une **validation manuelle** : l'alerte des équipages est vitale, le réacheminement du trafic opérateur doit donc être validé par un SRE.

---

## Acte 5 — La révélation : l'auto-remédiation tournait déjà

Auto-remédiation

Jusqu'ici, nous avons vu comment l'IA d'Elastic réduit les délais de détection et de résolution. Et si le système pouvait se soigner lui-même ? \
\
En arrière-plan, un second incident — `FIRE-GEOLOC-OOMKILL` — a été détecté, trié et analysé automatiquement, avec une cause racine et un score de confiance appuyé sur des preuves. Les pods **geoloc-engins** ont manqué de mémoire (code de sortie 137) car le tampon de positions a dépassé la limite du conteneur ; les positions des engins se figent brièvement à chaque redémarrage (visible sur la **carte des engins** et dans le panneau *Kubernetes · pods*). Le runbook de cette situation autorise l'automatisation : redémarrer le pod et vider le tampon, sans perdre aucune intervention. \
\
Tout cela était regroupé dans un cas, en attente de la validation du SRE pour la remédiation SMS principale. Trop beau pour être vrai ? Regardons.

Cliquer sur la **notification e-mail** → ouvrir le **cas** (le montrer brièvement) → cliquer sur **« conversation »** → **valider la remédiation**.

Le workflow exécute le plan du runbook et tient le cas à jour jusqu'à la résolution ; la validation humaine est imposée avant la bascule de la route SMS. \
\
Retourner sur le **cas ou le Command centre** et observer le retour à la normale : le p95 SMS repasse sous 400 ms, le délai de départ repasse sous 72 s, la bannière disparaît et la tuile météo redevient Nominale.

---

## Acte 6 — Conclusion

Vous avez vu comment les capacités agentiques natives d'Elastic mènent les SRE de l'aiguille dans les logs jusqu'à la résolution complète d'un incident sur une plateforme de gestion des secours — tout en gardant le contrôle humain sur les remédiations critiques. \
\
De la régulation CAD et de l'alerte des équipages à la radio, à la géolocalisation des engins, aux liaisons WAN des casernes et au site de recrutement public — avec en plus la supervision synthétique de chaque service — Elastic observe l'ensemble sur une seule plateforme, corrèle les signaux entre services et clouds, et utilise l'IA pour accélérer chaque étape du cycle de vie de l'incident. Tout est accessible depuis le tableau de bord : ouvrir n'importe quel panneau dans Discover, ou passer à APM, aux SLO, à Synthetics et au Machine Learning.

---

## Annexe — Chronologie de la démonstration

**T-0:00** — Injecter CH-01 (Timeout passerelle SMS, HITL) + CH-18 (OOMKill géolocalisation, Auto) depuis la Chaos Console

**T+0:30** — Ouvrir le Command centre, montrer le délai de départ, la consommation du SLO et la météo des services

**T+1:30** — Aller dans Discover (pastille du panneau d'alertes), lancer la requête ES|QL de l'onglet 1, montrer le pic de logs

**T+3:00** — Lancer la requête ES|QL de l'onglet 2 (CATEGORIZE) → identifier FIRE-SMS-GW-TIMEOUT ; montrer le panneau d'anomalies ML

**T+4:00** — Développer le log, montrer body.text, cliquer sur « Explain this log entry »

**T+5:30** — Analyse IA : cause racine, cascade vers le délai de départ, prochaines étapes

**T+6:30** — Start conversation → demander à l'agent de créer un tableau de bord de suivi

**T+8:00** — Demander à l'agent de créer un cas avec la remédiation du runbook

**T+9:30** — Révélation : l'auto-remédiation de CH-18 tournait en arrière-plan

**T+10:30** — Notification e-mail → valider la remédiation HITL de CH-01

**T+11:30** — Observer la résolution sur le Command centre : p95 et délai de départ reviennent à la normale, la bannière disparaît

**T+12:00** — Conclusion

---

## Annexe — Points clés pour les présentateurs

| Élément | Valeur |
| --- | --- |
| Panne principale | `FIRE-SMS-GW-TIMEOUT` — route d'opérateur SMS dégradée (p95 au-dessus de 400 ms, file et relances en hausse) |
| Auto-remédiation | CH-18 `FIRE-GEOLOC-OOMKILL` — redémarrer le pod de géolocalisation et vider le tampon de positions |
| Cause racine | Route d'opérateur dégradée sur alert-sms ; tampon de positions non borné sur geoloc-engins |
| Action du runbook | Bascule sur la route SMS secondaire (HITL) ; redémarrage du pod geoloc (auto) |
| Impact KPI | Délai de départ au-dessus de l'objectif de 72 s, p95 SMS au-dessus de 400 ms, taux de consommation du SLO |
| Cascade | alert-sms → cad-dispatch → départ des engins |
| Agent IA | Fire & Rescue Operations Analyst |
| Déclenchement rapide | Chaos Console sur `/chaos`, ou `POST /api/chaos/trigger` avec le numéro de canal |
